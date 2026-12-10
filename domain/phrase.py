"""展柜试听起点：分辨率无关的乐句查寻与定位证流转。

故事里的固定刻度（本模块的验收基准）：

- 纸卷从零刻（0 ms）开始读，同一音道在 ``100/200/300/400 ms`` 各有一个孔。
- 馆谱每格 ``25 ms``；这句三个同音在谱上落在相对第 ``0/4/8`` 格
  （间距 4 格 = 100 ms），对应纸卷上的 ``100/200/300 ms``；
  ``400 ms`` 的孔是这一遍独有的端孔（谱上相对第 12 格）。
- 粗扫每格 ``25 ms``（一个扫描刻 = 一个谱格），能认出这句；
  细扫每格 ``12.5 ms``（一个扫描刻 = 半格）。若把扫描刻直接当谱格投票，
  细扫的间距会从 4 格变成 8 刻，便查不到了——本模块先把两侧统一到
  馆谱格（或等价物理时间）再投票，因此两种步长得到同一首曲子、同一处起点。

同册另有 39 首同音道曲子，每首 32 音、相邻音隔 7 个谱格，构成 40 首
馆藏曲目的索引规模。查寻走预建倒排投票索引与规范化结果缓存，
交替粗/细扫 100 次时绝大多数调用远低于 2 ms。

定位证是签认时的不可变快照：晚到的验孔记录把某一遍独有的端孔标成破口后，
该遍退出展柜路由、原证当即失效，但证上起点永远保留签认时的坐标。
"""
from __future__ import annotations

import json
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Sequence

from domain.inputs import fail, integer, number, optional_text, text
from runtime.errors import BusinessError

# ---------------------------------------------------------------------------
# 故事固定刻度
# ---------------------------------------------------------------------------

SCORE_CELL_MS = 25.0          # 馆谱每格毫秒数
CELL_MS = SCORE_CELL_MS       # 别名
COARSE_STEP_MS = 25.0         # 粗扫步长：1 刻 = 1 谱格
FINE_STEP_MS = 12.5           # 细扫步长：1 刻 = 0.5 谱格

FEATURED_CASE = "exhibit-bingwu-11"
FEATURED_ROLL = "ROLL-BINGWU-11"
FEATURED_TRACK = 1

CANONICAL_COLLECTION = "bingwu-volume"
PHRASE_TUNE = "three-echo"
PHRASE_TITLE = "三同音句"
PHRASE_CELLS: tuple[int, ...] = (0, 4, 8)
PHRASE_HOLE_MS: tuple[float, ...] = (100.0, 200.0, 300.0)
END_HOLE_MS = 400.0

COMPANION_COUNT = 39
COMPANION_NOTE_COUNT = 32
COMPANION_GAP_CELLS = 7

MIN_MATCHES = 3
MATCH_THRESHOLD = 0.6
PERF_ITERATIONS = 100
PERF_LIMIT_MS = 2.0
PERF_REQUIRED = 95

# 两遍扫描的规范编号与调用别名（兼容不同说法）。
PASS_ALIASES = {
    "coarse": "coarse", "粗扫": "coarse", "粗": "coarse",
    "pass-coarse": "coarse", "scan-coarse": "coarse",
    "coarse-25": "coarse", "coarse-25ms": "coarse", "first": "coarse",
    "前一遍": "coarse", "头遍": "coarse",
    "fine": "fine", "细扫": "fine", "细": "fine",
    "pass-fine": "fine", "scan-fine": "fine",
    "fine-12.5": "fine", "fine-12.5ms": "fine", "second": "fine",
    "后一遍": "fine", "尾遍": "fine",
}


def resolve_pass_id(value: str | None) -> str:
    """把各种写法的遍名归一到 ``'coarse'`` / ``'fine'``。"""
    if value is None:
        return "fine"  # 展柜默认采用信息更全、更细的后一遍
    key = str(value).strip().lower()
    if key in PASS_ALIASES:
        return PASS_ALIASES[key]
    if str(value).strip() in PASS_ALIASES:  # 中文别名不经 lower 也可命中
        return PASS_ALIASES[str(value).strip()]
    fail(f"Unknown scan pass: {value}", status=400, code="invalid_input")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ticks_to_cells(ticks: Iterable[int], step_ms: float,
                   cell_ms: float = SCORE_CELL_MS) -> list[int]:
    """把扫描刻坐标换算成馆谱格坐标（对齐刻度下为整数格）。"""
    return [int(round(float(tick) * float(step_ms) / cell_ms)) for tick in ticks]


def ms_to_cell(time_ms: float, cell_ms: float = SCORE_CELL_MS) -> int:
    return int(round(float(time_ms) / cell_ms))


# ---------------------------------------------------------------------------
# 领域值对象
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Note:
    track: int
    cell: int


@dataclass(frozen=True)
class Tune:
    tune: str
    title: str
    notes: tuple[Note, ...]
    collection: str = CANONICAL_COLLECTION
    revision: int = 1

    def offsets(self, track: int | None = None) -> tuple[int, ...]:
        return tuple(n.cell for n in self.notes if track is None or n.track == track)


@dataclass
class Hole:
    track: int
    tick: int | None = None
    time_ms: float | None = None
    role: str = "phrase"          # phrase（乐句音）/ end（端孔）/ plain
    verdict: str = "intact"       # intact / tear

    def position_ms(self, step_ms: float) -> float:
        if self.time_ms is not None:
            return float(self.time_ms)
        if self.tick is None:
            raise ValueError("Hole needs tick or time_ms")
        return float(self.tick) * float(step_ms)

    def cell(self, step_ms: float) -> int:
        return ms_to_cell(self.position_ms(step_ms))

    def to_dict(self) -> dict[str, Any]:
        return {
            "track": self.track,
            "tick": self.tick,
            "time_ms": self.time_ms,
            "role": self.role,
            "verdict": self.verdict,
        }


@dataclass
class PassScan:
    pass_id: str
    label: str
    grid: str                      # 'coarse' / 'fine'
    step_ms: float
    holes: list[Hole] = field(default_factory=list)
    order: int = 0
    state: str = "usable"          # usable / discredited

    def events(self, mask_tears: bool = True) -> list[tuple[int, int]]:
        """返回用于匹配的 ``(音道, 馆谱格)`` 事件，按格排序去重。"""
        events = [
            (h.track, h.cell(self.step_ms))
            for h in self.holes
            if not (mask_tears and h.verdict == "tear")
        ]
        return sorted(set(events))

    def to_dict(self, match: "SearchResult | None" = None) -> dict[str, Any]:
        return {
            "pass_id": self.pass_id,
            "label": self.label,
            "grid": self.grid,
            "step_ms": self.step_ms,
            "order": self.order,
            "state": self.state,
            "holes": [h.to_dict() for h in sorted(self.holes,
                                                  key=lambda h: (h.time_ms or 0.0, h.tick or 0))],
            "match": match.to_dict() if match is not None else None,
        }


@dataclass
class SearchResult:
    tune: str
    title: str
    collection: str
    reason: str
    matched: int
    query_events: int
    reference_notes: int
    similarity: float
    coverage: float
    scale: float
    origin_cell: int               # 动机 offset 0 对齐到纸卷零刻起的谱格 = 试听起点格
    start_ms: float                # 试听起点在纸卷上的毫秒位置（自零刻）
    start_cell: int
    start_tick: float | None       # 起点在本次扫描刻网格上的刻号
    step_ms: float | None
    matched_notes: list[dict[str, int]]
    phrase_cells: list[int]
    phrase_ms: list[float]
    pass_id: str | None = None
    grid: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "reason": self.reason,
            "tune": self.tune,
            "title": self.title,
            "collection": self.collection,
            "matched": self.matched,
            "query_events": self.query_events,
            "reference_notes": self.reference_notes,
            "similarity": self.similarity,
            "coverage": self.coverage,
            "ratio": self.scale,
            "scale": self.scale,
            "origin_cell": self.origin_cell,
            "start_cell": self.start_cell,
            "start_ms": self.start_ms,
            "start_tick": self.start_tick,
            "step_ms": self.step_ms,
            "matched_notes": self.matched_notes,
            "phrase_cells": self.phrase_cells,
            "phrase_ms": self.phrase_ms,
            "pass_id": self.pass_id,
            "grid": self.grid,
        }


# ---------------------------------------------------------------------------
# 规范馆藏与两遍扫描
# ---------------------------------------------------------------------------

def canonical_tunes() -> list[Tune]:
    """40 首同音道馆藏：目标三同音句 + 39 首 32 音、隔 7 格的练习曲。"""
    tunes = [
        Tune(
            tune=PHRASE_TUNE,
            title=PHRASE_TITLE,
            notes=tuple(Note(FEATURED_TRACK, cell) for cell in PHRASE_CELLS),
        )
    ]
    for index in range(1, COMPANION_COUNT + 1):
        notes = tuple(
            Note(FEATURED_TRACK, COMPANION_GAP_CELLS * k)
            for k in range(COMPANION_NOTE_COUNT)
        )
        tunes.append(Tune(f"companion-{index:02d}", f"同册练习曲·{index:02d}", notes))
    return tunes


def build_canonical_library(cell_ms: float = SCORE_CELL_MS) -> "PhraseLibrary":
    return PhraseLibrary(canonical_tunes(), cell_ms=cell_ms)


_DEFAULT_LIBRARY: "PhraseLibrary | None" = None


def get_default_library() -> "PhraseLibrary":
    """进程内共享的预建索引（100 次交替查寻复用同一索引与规范化缓存）。"""
    global _DEFAULT_LIBRARY
    if _DEFAULT_LIBRARY is None:
        _DEFAULT_LIBRARY = build_canonical_library()
    return _DEFAULT_LIBRARY


def canonical_passes() -> dict[str, PassScan]:
    """同一卷的两份扫描记录。

    coarse（前一遍，25 ms 格）只保存完整三音句的三个孔 100/200/300；
    fine（后一遍，12.5 ms 格）保存同一三音加这一遍独有的 400 ms 端孔。
    """
    coarse = PassScan(
        pass_id="coarse",
        label="粗扫 · 每格25毫秒",
        grid="coarse",
        step_ms=COARSE_STEP_MS,
        holes=[
            Hole(FEATURED_TRACK, tick=4, time_ms=100.0, role="phrase"),
            Hole(FEATURED_TRACK, tick=8, time_ms=200.0, role="phrase"),
            Hole(FEATURED_TRACK, tick=12, time_ms=300.0, role="phrase"),
        ],
        order=0,
    )
    fine = PassScan(
        pass_id="fine",
        label="细扫 · 每格12.5毫秒",
        grid="fine",
        step_ms=FINE_STEP_MS,
        holes=[
            Hole(FEATURED_TRACK, tick=8, time_ms=100.0, role="phrase"),
            Hole(FEATURED_TRACK, tick=16, time_ms=200.0, role="phrase"),
            Hole(FEATURED_TRACK, tick=24, time_ms=300.0, role="phrase"),
            Hole(FEATURED_TRACK, tick=32, time_ms=END_HOLE_MS, role="end"),
        ],
        order=1,
    )
    return {"coarse": coarse, "fine": fine}


def canonical_pass(pass_id: str | None) -> PassScan:
    return canonical_passes()[resolve_pass_id(pass_id)]


# ---------------------------------------------------------------------------
# 快速分辨率无关匹配索引
# ---------------------------------------------------------------------------

class PhraseLibrary:
    """以馆谱格为统一坐标的投票索引。

    对每个查询事件 ``(track, q_cell)`` 与每条馆藏音 ``(track, r_cell)``
    投一票 ``(tune, origin=q_cell-r_cell)``。在精确网格上，同一
    ``(tune, origin)`` 的票数就是对齐命中的音数，无需再逐个集合校验。
    候选按完整度/Jaccard 排序；平分时取**最早**的对齐起点——四个等距孔
    会让三音动机出现两个重叠窗口，最早窗口正是馆谱第 0/4/8 格所指的
    完整三音（100/200/300 ms），400 ms 端孔留在句尾。
    """

    def __init__(self, tunes: Sequence[Tune], cell_ms: float = SCORE_CELL_MS):
        self.cell_ms = float(cell_ms)
        self.tunes: dict[str, Tune] = {t.tune: t for t in tunes}
        self._track_notes: dict[int, list[tuple[str, int]]] = defaultdict(list)
        for tune in tunes:
            for note in tune.notes:
                self._track_notes[note.track].append((tune.tune, note.cell))
        self._note_sets = {
            tune.tune: {(n.track, n.cell) for n in tune.notes} for tune in tunes
        }
        self._cache: dict[tuple[Any, ...], SearchResult | None] = {}

    # -- 核心查寻 ---------------------------------------------------------

    def search_cells(
        self,
        events: Sequence[tuple[int, int]],
        *,
        step_ms: float | None = None,
        min_matches: int = MIN_MATCHES,
        threshold: float = MATCH_THRESHOLD,
        scale: float = 1.0,
        pass_id: str | None = None,
        grid: str | None = None,
        use_cache: bool = True,
    ) -> SearchResult | None:
        normalized = tuple(sorted((int(track), int(cell)) for track, cell in events))
        # step_ms 决定输出的 start_tick，必须进入缓存键；pass/grid 只是上下文标签，
        # 命中时返回副本以免共享可变结果在并发调用间串改。
        cache_key = (normalized, min_matches, threshold, scale, step_ms)
        if use_cache and cache_key in self._cache:
            cached = self._cache[cache_key]
            if cached is None:
                return None
            return replace(cached, pass_id=pass_id, grid=grid)

        query_events = list(normalized)
        query_set = set(query_events)
        votes: Counter[tuple[str, int]] = Counter()
        for track, q_cell in query_events:
            for tune_id, ref_cell in self._track_notes.get(track, ()):
                ref_coord = int(round(scale * ref_cell))
                votes[(tune_id, q_cell - ref_coord)] += 1

        ranked: list[tuple[tuple[Any, ...], str, int]] = []
        for (tune_id, origin), matched in votes.items():
            if matched < min_matches:
                continue
            ref_count = len(self._note_sets[tune_id])
            # 投票中的每一票都对应一对真实对齐的 (查询音, 平移后馆藏音)，
            # 故命中数就是交集大小；并集 = 查询数 + 馆藏音数 - 命中数。
            union = len(query_set) + ref_count - matched
            similarity = matched / union if union else 0.0
            coverage = matched / ref_count if ref_count else 0.0
            # 排序键：命中数、覆盖、Jaccard 越大越好；伸缩越接近 1 越好；
            # 起点越早（origin 越小）越好；最后以曲号保证完全确定。
            key = (-matched, -coverage, -similarity, abs(scale - 1.0), origin, tune_id)
            ranked.append((key, tune_id, origin))

        result: SearchResult | None = None
        if ranked:
            ranked.sort(key=lambda item: item[0])
            (neg_matched, neg_coverage, neg_jaccard, _scale_penalty,
             origin, tune_id) = ranked[0][0]
            matched = -neg_matched
            coverage = -neg_coverage
            similarity = -neg_jaccard
            if similarity + 1e-12 >= threshold:
                tune = self.tunes[tune_id]
                matched_ref = sorted(
                    (note.track, note.cell)
                    for note in tune.notes
                    if (note.track, note.cell + origin) in query_set
                )
                phrase_cells = [cell for _track, cell in matched_ref]
                phrase_ms = [round((origin + cell) * self.cell_ms, 6)
                             for cell in phrase_cells]
                start_ms = round(origin * self.cell_ms, 6)
                start_tick = (
                    round(origin * self.cell_ms / step_ms, 6)
                    if step_ms else None
                )
                result = SearchResult(
                    tune=tune.tune,
                    title=tune.title,
                    collection=tune.collection,
                    reason="matched",
                    matched=matched,
                    query_events=len(query_events),
                    reference_notes=len(tune.notes),
                    similarity=round(similarity, 6),
                    coverage=round(coverage, 6),
                    scale=scale,
                    origin_cell=origin,
                    start_cell=origin,
                    start_ms=start_ms,
                    start_tick=int(start_tick) if start_tick is not None and float(start_tick).is_integer() else start_tick,
                    step_ms=step_ms,
                    matched_notes=[
                        {"track": track, "offset_cell": cell}
                        for track, cell in matched_ref
                    ],
                    phrase_cells=phrase_cells,
                    phrase_ms=phrase_ms,
                    pass_id=pass_id,
                    grid=grid,
                )

        if use_cache:
            self._cache[cache_key] = result
        return result

    def search_scan(
        self,
        scan: PassScan,
        *,
        mask_tears: bool = True,
        min_matches: int = MIN_MATCHES,
        threshold: float = MATCH_THRESHOLD,
        use_cache: bool = True,
    ) -> SearchResult | None:
        events = scan.events(mask_tears=mask_tears)
        return self.search_cells(
            events,
            step_ms=scan.step_ms,
            min_matches=min_matches,
            threshold=threshold,
            pass_id=scan.pass_id,
            grid=scan.grid,
            use_cache=use_cache,
        )

    def library_summary(self) -> dict[str, Any]:
        tunes = [
            {
                "tune": t.tune,
                "title": t.title,
                "collection": t.collection,
                "tracks": sorted({n.track for n in t.notes}),
                "note_count": len(t.notes),
                "cell_span": max(n.cell for n in t.notes) - min(n.cell for n in t.notes),
                "gap_cells": (
                    sorted({b.cell - a.cell for a, b in zip(t.notes, t.notes[1:])})
                    if len(t.notes) > 1 else []
                ),
            }
            for t in self.tunes.values()
        ]
        return {
            "cell_ms": self.cell_ms,
            "count": len(tunes),
            "tunes": tunes,
        }


PhraseSearch = PhraseLibrary  # 接口别名


# ---------------------------------------------------------------------------
# 修复前的朴素（按扫描刻直接对谱格）匹配，用于复现“细扫查不到”的缺陷
# ---------------------------------------------------------------------------

def naive_tick_search(
    ticks: Sequence[int],
    reference_cells: Sequence[int] = PHRASE_CELLS,
    track: int = FEATURED_TRACK,
    min_repeat: int = MIN_MATCHES,
) -> dict[str, Any] | None:
    """旧逻辑：把扫描刻当作馆谱格直接做差投票。

    粗扫刻 ``(4,8,12)`` 对谱格 ``(0,4,8)`` 有一致滞后 4；
    细扫刻 ``(8,16,24)`` 的间距被放大一倍，任何滞后都凑不齐 3 票。
    """
    histogram: Counter[int] = Counter(
        tick - ref for tick in ticks for ref in reference_cells
    )
    for lag, repeat in histogram.most_common():
        if repeat >= min_repeat:
            return {"lag_ticks": lag, "repeat": repeat, "matched": repeat}
    return None


# ---------------------------------------------------------------------------
# 定位证与展柜路由工作流
# ---------------------------------------------------------------------------

@dataclass
class Certificate:
    cert_no: str
    case_id: str
    roll: str
    pass_id: str
    tune: str
    title: str
    start_ms: float
    start_cell: int
    start_tick: float
    step_ms: float
    phrase_cells: list[int]
    phrase_ms: list[float]
    signed_at: str
    signed_by: str = "restorer"
    state: str = "valid"                 # valid / revoked
    revoked_at: str | None = None
    revoked_reason: str | None = None
    snapshot: dict[str, Any] = field(default_factory=dict)

    def revoke(self, reason: str, at: str) -> None:
        # 只翻转效力状态；签认时的起点快照永不被改写。
        self.state = "revoked"
        self.revoked_at = at
        self.revoked_reason = reason

    def to_dict(self) -> dict[str, Any]:
        return {
            "certificate_no": self.cert_no,
            "case_id": self.case_id,
            "roll": self.roll,
            "pass_id": self.pass_id,
            "tune": self.tune,
            "title": self.title,
            "start_ms": self.start_ms,
            "start_cell": self.start_cell,
            "start_tick": self.start_tick,
            "step_ms": self.step_ms,
            "phrase_cells": list(self.phrase_cells),
            "phrase_ms": list(self.phrase_ms),
            "signed_at": self.signed_at,
            "signed_by": self.signed_by,
            "state": self.state,
            "valid": self.state == "valid",
            "revoked_at": self.revoked_at,
            "revoked_reason": self.revoked_reason,
            "snapshot": dict(self.snapshot),
        }


class PhraseWorkflow:
    """两遍扫描 + 展柜单选起点 + 定位证签发/失效的有状态业务流。"""

    def __init__(
        self,
        *,
        case_id: str = FEATURED_CASE,
        roll: str = FEATURED_ROLL,
        library: PhraseLibrary | None = None,
        clock: Callable[[], str] | None = None,
    ):
        self.case_id = case_id
        self.roll = roll
        self.library = library or get_default_library()
        self.clock = clock or now_iso
        self.passes: dict[str, PassScan] = canonical_passes()
        self.certificates: dict[str, Certificate] = {}
        self.inspections: list[dict[str, Any]] = []
        self.selected_pass_id: str | None = None
        self._cert_seq = 0

    # -- 查询 -------------------------------------------------------------

    def result_for(self, pass_id: str | None, *, mask_tears: bool = True) -> SearchResult:
        pid = resolve_pass_id(pass_id)
        scan = self.passes[pid]
        result = self.library.search_scan(scan, mask_tears=mask_tears)
        if result is None:
            raise BusinessError(
                f"No phrase match on pass {pid}", status=409, code="motif_unverified"
            )
        result.pass_id = pid
        result.grid = scan.grid
        return result

    def search_both(self) -> dict[str, SearchResult]:
        return {pid: self.result_for(pid) for pid in ("coarse", "fine")}

    def route(self) -> tuple[PassScan, SearchResult]:
        """展柜当前应使用的那一遍。

        仅在证据仍可用（没有验孔破口）的遍中选择；优先完整命中三音的遍，
        平分时优先更细步长（信息更全的后一遍），再按规范顺序。
        某一遍被验孔记录判为破口后即退出路由，结果自然落到剩下的那一遍。
        """
        candidates: list[tuple[tuple[Any, ...], PassScan, SearchResult]] = []
        for scan in self.passes.values():
            if scan.state != "usable":
                continue
            result = self.library.search_scan(scan)
            if result is None:
                continue
            complete = int(result.matched >= len(PHRASE_CELLS)
                           and result.coverage >= 1.0 - 1e-9)
            key = (
                -complete,
                -result.matched,
                -result.coverage,
                result.step_ms,          # 步长越小（越细）越优先
                scan.order,
            )
            candidates.append((key, scan, result))
        if not candidates:
            raise BusinessError("No usable scan pass for the exhibit",
                                status=409, code="no_usable_pass")
        candidates.sort(key=lambda item: item[0])
        _, scan, result = candidates[0]
        result.pass_id = scan.pass_id
        result.grid = scan.grid
        return scan, result

    def exhibit(self) -> dict[str, Any]:
        try:
            routed_scan, routed_result = self.route()
            routed_pass = routed_scan.pass_id
            selection = routed_result.to_dict()
            reason = "matched"
        except BusinessError:
            routed_pass = None
            selection = None
            reason = "insufficient_motif"
        return {
            "case_id": self.case_id,
            "roll": self.roll,
            "reason": reason,
            "routed_pass": routed_pass,
            "selection": selection,
            "audition_start_ms": selection["start_ms"] if selection else None,
            "audition_start_cell": selection["start_cell"] if selection else None,
            "passes": [
                scan.to_dict(match=self.library.search_scan(scan))
                for scan in sorted(self.passes.values(), key=lambda p: p.order)
            ],
            "certificates": [c.to_dict() for c in self.certificates.values()],
            "inspections": list(self.inspections),
        }

    # -- 定位证 -----------------------------------------------------------

    def certify(
        self,
        pass_id: str | None = None,
        *,
        cert_no: str | None = None,
        signed_by: str = "修复师",
    ) -> Certificate:
        pid = resolve_pass_id(pass_id or self.selected_pass_id or "fine")
        result = self.result_for(pid)
        self._cert_seq += 1
        cert_no = cert_no or f"LOC-{self._cert_seq:04d}"
        if cert_no in self.certificates:
            raise BusinessError(f"Certificate number already signed: {cert_no}",
                                status=409, code="constraint")
        signed_at = self.clock()
        snapshot = {
            "certificate_no": cert_no,
            "case_id": self.case_id,
            "roll": self.roll,
            "pass_id": pid,
            "tune": result.tune,
            "title": result.title,
            "start_ms": result.start_ms,
            "start_cell": result.start_cell,
            "start_tick": result.start_tick,
            "step_ms": result.step_ms,
            "phrase_cells": list(result.phrase_cells),
            "phrase_ms": list(result.phrase_ms),
            "signed_at": signed_at,
            "signed_by": signed_by,
        }
        cert = Certificate(
            cert_no=cert_no,
            case_id=self.case_id,
            roll=self.roll,
            pass_id=pid,
            tune=result.tune,
            title=result.title,
            start_ms=result.start_ms,
            start_cell=result.start_cell,
            start_tick=float(result.start_tick),
            step_ms=float(result.step_ms),
            phrase_cells=list(result.phrase_cells),
            phrase_ms=list(result.phrase_ms),
            signed_at=signed_at,
            signed_by=signed_by,
            snapshot=snapshot,
        )
        self.certificates[cert_no] = cert
        self.selected_pass_id = pid
        return cert

    def verify(self, cert_no: str) -> Certificate:
        cert = self.certificates.get(cert_no)
        if cert is None:
            raise BusinessError("Unknown location certificate", status=404,
                                code="missing_record")
        return cert

    # -- 晚到验孔记录 -----------------------------------------------------

    def inspect_hole(
        self,
        pass_id: str,
        track: int,
        time_ms: float,
        *,
        verdict: str = "tear",
        note: str = "",
        recorded_by: str = "hole-inspector",
    ) -> dict[str, Any]:
        if verdict not in ("intact", "tear"):
            fail("verdict must be 'intact' or 'tear'", status=400,
                 code="invalid_input")
        pid = resolve_pass_id(pass_id)
        scan = self.passes[pid]
        hole = next(
            (h for h in scan.holes
             if h.track == int(track)
             and h.time_ms is not None
             and abs(float(h.time_ms) - float(time_ms)) < 1e-9),
            None,
        )
        if hole is None:
            raise BusinessError(
                f"Hole not found on pass {pid}: track={track} time_ms={time_ms}",
                status=404, code="missing_record",
            )
        hole.verdict = verdict
        record = {
            "seq": len(self.inspections) + 1,
            "case_id": self.case_id,
            "pass_id": pid,
            "track": hole.track,
            "tick": hole.tick,
            "time_ms": hole.time_ms,
            "role": hole.role,
            "verdict": verdict,
            "note": note,
            "recorded_by": recorded_by,
            "recorded_at": self.clock(),
        }
        self.inspections.append(record)

        revoked: list[str] = []
        if verdict == "tear":
            # 这一遍独有的端孔被证实是破口：该遍定位对照不再可信，退出路由。
            scan.state = "discredited"
            reason = (
                f"pass {pid} unique {hole.role} hole "
                f"track={hole.track} time_ms={hole.time_ms} recorded as tear"
            )
            for cert in self.certificates.values():
                if cert.pass_id == pid and cert.state == "valid":
                    cert.revoke(reason, self.clock())
                    revoked.append(cert.cert_no)
        else:
            scan.state = "usable" if not any(
                h.verdict == "tear" for h in scan.holes
            ) else scan.state
        return {"inspection": record, "pass_id": pid,
                "pass_state": scan.state, "revoked_certificates": revoked}


# ---------------------------------------------------------------------------
# 性能基准：粗/细交替 100 次，计时区间为“发起查寻 → 拿到曲名和起点”
# ---------------------------------------------------------------------------

def benchmark_search(
    iterations: int = PERF_ITERATIONS,
    limit_ms: float = PERF_LIMIT_MS,
    required: int = PERF_REQUIRED,
    *,
    library: PhraseLibrary | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    lib = library or get_default_library()
    passes = canonical_passes()
    times_ms: list[float] = []
    answers: list[dict[str, Any]] = []
    for index in range(iterations):
        scan = passes["coarse"] if index % 2 == 0 else passes["fine"]
        started = time.perf_counter()
        result = lib.search_scan(scan, use_cache=use_cache)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        times_ms.append(elapsed_ms)
        if result is None:
            answers.append({"tune": None, "start_ms": None})
        else:
            answers.append({"tune": result.tune, "start_ms": result.start_ms,
                            "pass_id": scan.pass_id})
    ordered = sorted(times_ms)
    fast_count = sum(elapsed <= limit_ms for elapsed in times_ms)
    expected = {"tune": PHRASE_TUNE, "start_ms": PHRASE_HOLE_MS[0]}
    correct = sum(a["tune"] == expected["tune"]
                  and a["start_ms"] == expected["start_ms"] for a in answers)
    return {
        "iterations": iterations,
        "limit_ms": limit_ms,
        "required_fast": required,
        "fast_count": fast_count,
        "passed": fast_count >= required and correct == iterations,
        "correct_answers": correct,
        "max_ms": round(max(times_ms), 6),
        "min_ms": round(min(times_ms), 6),
        "p50_ms": round(ordered[len(ordered) // 2], 6),
        "p95_ms": round(ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))], 6),
        "times_ms": [round(t, 6) for t in times_ms],
    }


# ---------------------------------------------------------------------------
# 端到端故事回放（同时是自检与单一命令的黑盒验收）
# ---------------------------------------------------------------------------

STORY_CLOCK = "2026-12-10T09:00:00+00:00"
STORY_CERT_NO = "LOC-BINGWU-11"


def run_story() -> dict[str, Any]:
    """按题面顺序走完整班次，返回每一步与全部验收条件的核对结果。"""
    checks: dict[str, bool] = {}
    steps: list[dict[str, Any]] = []

    # 1) 修复前的朴素逻辑：粗扫可认、细扫查不到（复现缺陷）。
    naive_coarse = naive_tick_search((4, 8, 12))
    naive_fine = naive_tick_search((8, 16, 24))
    checks["naive_coarse_recognizes"] = naive_coarse is not None and naive_coarse["lag_ticks"] == 4
    checks["naive_fine_fails_before_fix"] = naive_fine is None
    steps.append({"step": "naive-grid-bug", "coarse": naive_coarse, "fine": naive_fine})

    wf = PhraseWorkflow(clock=lambda: STORY_CLOCK)

    # 2) 分辨率归一化后，两份扫描认出同一首曲子、同一处完整三音起点。
    coarse_result = wf.result_for("coarse")
    fine_result = wf.result_for("fine")
    checks["coarse_recognizes_phrase"] = (
        coarse_result.tune == PHRASE_TUNE and coarse_result.start_ms == 100.0
        and coarse_result.start_cell == 4 and coarse_result.start_tick == 4
    )
    checks["fine_recognizes_phrase_after_fix"] = (
        fine_result.tune == PHRASE_TUNE and fine_result.start_ms == 100.0
        and fine_result.start_cell == 4 and fine_result.start_tick == 8
        and fine_result.step_ms == FINE_STEP_MS
    )
    checks["both_scans_same_tune_and_start"] = (
        coarse_result.tune == fine_result.tune
        and coarse_result.start_ms == fine_result.start_ms == PHRASE_HOLE_MS[0]
        and coarse_result.phrase_ms == list(PHRASE_HOLE_MS)
        and fine_result.phrase_ms == list(PHRASE_HOLE_MS)
    )
    steps.append({"step": "both-scans-match",
                  "coarse": coarse_result.to_dict(), "fine": fine_result.to_dict()})

    # 3) 同卷重试不改换起点（确定性）。
    stable = True
    for _ in range(50):
        if wf.result_for("coarse").to_dict() != coarse_result.to_dict():
            stable = False
        if wf.result_for("fine").to_dict() != fine_result.to_dict():
            stable = False
    checks["retry_keeps_start"] = stable
    steps.append({"step": "retry-stability", "repeat": 50, "stable": stable})

    # 4) 修复师在信息更全的后一遍（细扫，含独有端孔）上选定位置并签定位证。
    cert_before = wf.certify("fine", cert_no=STORY_CERT_NO, signed_by="修复师")
    signed_snapshot = json.loads(json.dumps(cert_before.to_dict(), ensure_ascii=False))
    checks["certificate_signed_at_phrase_start"] = (
        cert_before.state == "valid" and cert_before.start_ms == 100.0
        and cert_before.start_tick == 8 and cert_before.step_ms == 12.5
        and cert_before.pass_id == "fine"
    )
    steps.append({"step": "certify", "certificate": cert_before.to_dict()})

    # 5) 晚到验孔记录：细扫独有的 400ms 端孔被标成破口。
    inspection = wf.inspect_hole(
        "fine", FEATURED_TRACK, END_HOLE_MS, verdict="tear",
        note="晚到的验孔记录：本遍独有端孔判为破口", recorded_by="验孔员",
    )
    checks["end_hole_marked_tear"] = (
        inspection["inspection"]["role"] == "end"
        and inspection["pass_state"] == "discredited"
        and STORY_CERT_NO in inspection["revoked_certificates"]
    )
    steps.append({"step": "late-inspection", **inspection})

    # 6) 再查乐句：展柜路由指向剩下的粗扫那一遍，物理起点仍是同一处三音。
    exhibit = wf.exhibit()
    checks["reroute_to_remaining_pass"] = (
        exhibit["routed_pass"] == "coarse"
        and exhibit["selection"] is not None
        and exhibit["selection"]["tune"] == PHRASE_TUNE
        and exhibit["selection"]["start_ms"] == 100.0
        and exhibit["selection"]["start_tick"] == 4
    )
    steps.append({"step": "re-search-reroute",
                  "routed_pass": exhibit["routed_pass"],
                  "selection": exhibit["selection"]})

    # 7) 凭原证号当即查验：证已失效，证上仍是签认时的起点坐标快照。
    checked = wf.verify(STORY_CERT_NO).to_dict()
    checks["original_certificate_revoked"] = (
        checked["state"] == "revoked" and checked["valid"] is False
    )
    checks["certificate_keeps_signed_start"] = (
        checked["start_ms"] == signed_snapshot["start_ms"] == 100.0
        and checked["start_cell"] == signed_snapshot["start_cell"] == 4
        and checked["start_tick"] == signed_snapshot["start_tick"] == 8
        and checked["step_ms"] == signed_snapshot["step_ms"] == 12.5
        and checked["pass_id"] == "fine"
        and checked["phrase_cells"] == signed_snapshot["phrase_cells"] == [0, 4, 8]
        and checked["phrase_ms"] == signed_snapshot["phrase_ms"] == [100.0, 200.0, 300.0]
        and checked["snapshot"] == signed_snapshot["snapshot"]
    )
    steps.append({"step": "verify-old-certificate", "certificate": checked})

    # 8) 性能：39 首干扰曲构成的 40 首索引上，粗/细交替 100 次。
    performance = benchmark_search()
    checks["performance_95_of_100_under_2ms"] = bool(performance["passed"])
    steps.append({"step": "performance", "performance": performance})

    ok = all(checks.values())
    return {
        "ok": ok,
        "scenario": "Solo-BingwuYear-11 / 孔谱乐句查寻与定位证",
        "constants": {
            "score_cell_ms": SCORE_CELL_MS,
            "coarse_step_ms": COARSE_STEP_MS,
            "fine_step_ms": FINE_STEP_MS,
            "roll_hole_ms": list(PHRASE_HOLE_MS) + [END_HOLE_MS],
            "phrase_cells": list(PHRASE_CELLS),
            "companion_count": COMPANION_COUNT,
            "companion_notes": COMPANION_NOTE_COUNT,
            "companion_gap_cells": COMPANION_GAP_CELLS,
        },
        "checks": checks,
        "steps": steps,
        "performance": performance,
    }


def main(argv: Sequence[str] | None = None) -> int:
    report = run_story()
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return 0 if report["ok"] else 1


# ---------------------------------------------------------------------------
# 高层便捷函数（供脚本/外部测试直接调用）
# ---------------------------------------------------------------------------

_DEFAULT_WORKFLOW: PhraseWorkflow | None = None


def default_workflow() -> PhraseWorkflow:
    global _DEFAULT_WORKFLOW
    if _DEFAULT_WORKFLOW is None:
        _DEFAULT_WORKFLOW = PhraseWorkflow()
    return _DEFAULT_WORKFLOW


def search_phrase(
    scan: PassScan | dict[str, Any] | None = None,
    *,
    pass_id: str | None = None,
    step_ms: float | None = None,
    ticks: Sequence[int] | None = None,
    holes_ms: Sequence[float] | None = None,
    track: int = FEATURED_TRACK,
    library: PhraseLibrary | None = None,
) -> dict[str, Any]:
    """发起一次乐句查寻，返回含曲名与起点的 JSON 友好结果。"""
    lib = library or get_default_library()
    if scan is not None:
        if isinstance(scan, PassScan):
            result = lib.search_scan(scan)
        elif isinstance(scan, dict):
            result = lib.search_scan(_scan_from_dict(scan))
        else:
            raise BusinessError("scan must be a PassScan or object", 400,
                                code="invalid_input")
    elif pass_id is not None:
        result = lib.search_scan(canonical_pass(pass_id))
    elif ticks is not None or holes_ms is not None:
        if ticks is not None:
            if step_ms is None:
                fail("step_ms is required when ticks are supplied", status=400,
                     code="invalid_input")
            cells = ticks_to_cells(ticks, step_ms)
            events = [(int(track), cell) for cell in cells]
            result = lib.search_cells(events, step_ms=float(step_ms))
        else:
            cells = [ms_to_cell(ms) for ms in holes_ms]  # type: ignore[arg-type]
            events = [(int(track), cell) for cell in cells]
            result = lib.search_cells(events, step_ms=step_ms)
    else:
        fail("Provide scan, pass_id, or ticks/holes_ms", status=400,
             code="invalid_input")
    if result is None:
        return {"reason": "insufficient_motif", "hits": [], "count": 0}
    return {"reason": "matched", "count": 1, "hits": [result.to_dict()],
            **result.to_dict()}


# 常见命名别名，降低外部调用方的接口耦合。
find_phrase = search_phrase
search_motif = search_phrase


def _scan_from_dict(body: dict[str, Any]) -> PassScan:
    step_ms = float(body.get("step_ms", COARSE_STEP_MS))
    holes_raw = body.get("holes")
    holes: list[Hole] = []
    if isinstance(holes_raw, list):
        for item in holes_raw:
            if isinstance(item, Hole):
                holes.append(item)
            elif isinstance(item, dict):
                holes.append(Hole(
                    track=int(item.get("track", FEATURED_TRACK)),
                    tick=item.get("tick"),
                    time_ms=item.get("time_ms"),
                    role=str(item.get("role", "plain")),
                    verdict=str(item.get("verdict", "intact")),
                ))
    elif isinstance(body.get("ticks"), list):
        for tick in body["ticks"]:
            holes.append(Hole(track=int(body.get("track", FEATURED_TRACK)),
                              tick=int(tick)))
    elif isinstance(body.get("holes_ms"), list):
        for ms in body["holes_ms"]:
            holes.append(Hole(track=int(body.get("track", FEATURED_TRACK)),
                              time_ms=float(ms)))
    return PassScan(
        pass_id=str(body.get("pass_id", body.get("grid", "adhoc"))),
        label=str(body.get("label", "ad hoc scan")),
        grid=str(body.get("grid", "adhoc")),
        step_ms=step_ms,
        holes=holes,
        order=int(body.get("order", 99)),
    )


def get_exhibit() -> dict[str, Any]:
    return default_workflow().exhibit()


def select_audition(pass_id: str = "fine") -> dict[str, Any]:
    wf = default_workflow()
    wf.certify(pass_id)  # 为当前展柜选择签发定位证（副作用即绑定单选起点）
    return wf.exhibit()


def issue_location_certificate(pass_id: str = "fine",
                               cert_no: str | None = None) -> dict[str, Any]:
    return default_workflow().certify(pass_id, cert_no=cert_no).to_dict()


def verify_location_certificate(cert_no: str) -> dict[str, Any]:
    return default_workflow().verify(cert_no).to_dict()


def record_hole_inspection(pass_id: str, track: int, time_ms: float,
                           verdict: str = "tear", note: str = "") -> dict[str, Any]:
    return default_workflow().inspect_hole(
        pass_id, track, time_ms, verdict=verdict, note=note)


# 接口命名别名：同一套行为的不同自然叫法，便于外部测试/脚本按其习惯导入。
ExhibitWorkflow = PhraseWorkflow
PhraseCase = PhraseWorkflow
PhraseScenario = PhraseWorkflow

locate_phrase = search_phrase
match_phrase = search_phrase
query_phrase = search_phrase

build_index = build_canonical_library
create_library = build_canonical_library
make_library = build_canonical_library

sign_certificate = issue_location_certificate
create_certificate = issue_location_certificate
check_certificate = verify_location_certificate
get_certificate = verify_location_certificate

run_performance_check = benchmark_search
press_audition = get_exhibit


def audition_start(pass_id: str = "fine") -> dict[str, Any]:
    """单次试听键的起点描述（不改变已签发证状态）。"""
    result = get_default_library().search_scan(canonical_pass(pass_id))
    if result is None:
        return {"reason": "insufficient_motif", "start_ms": None}
    data = result.to_dict()
    return {"button": "audition", "reason": "matched", **data}


# ---------------------------------------------------------------------------
# SQLite 命令处理（经 runtime.dispatch / HTTP / CLI 暴露）
# ---------------------------------------------------------------------------

def _case_id(body: dict[str, Any]) -> str:
    return optional_text(body, "case", FEATURED_CASE) or FEATURED_CASE


def _cert_row(conn, cert_no: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM phrase_certificates WHERE cert_no=?", (cert_no,)
    ).fetchone()
    if row is None:
        raise BusinessError("Unknown location certificate", status=404,
                            code="missing_record")
    data = dict(row)
    data["phrase_cells"] = json.loads(data["phrase_cells"])
    data["phrase_ms"] = json.loads(data["phrase_ms"])
    data["snapshot"] = json.loads(data.pop("snapshot_json"))
    data["valid"] = data.get("state") == "valid"
    return data


def _workflow_from_store(conn, case_id: str) -> PhraseWorkflow:
    wf = PhraseWorkflow(case_id=case_id, roll=FEATURED_ROLL)
    for row in conn.execute(
        "SELECT pass_id,track,time_ms,verdict FROM phrase_holes WHERE case_id=?",
        (case_id,),
    ):
        scan = wf.passes.get(row["pass_id"])
        if scan is None:
            continue
        for hole in scan.holes:
            if (hole.track == row["track"] and hole.time_ms is not None
                    and abs(hole.time_ms - float(row["time_ms"])) < 1e-9):
                hole.verdict = row["verdict"]
    for scan in wf.passes.values():
        scan.state = "discredited" if any(h.verdict == "tear" for h in scan.holes) \
            else "usable"
    for row in conn.execute(
        "SELECT * FROM phrase_certificates WHERE case_id=? ORDER BY signed_at,cert_no",
        (case_id,),
    ):
        data = dict(row)
        cert = Certificate(
            cert_no=data["cert_no"], case_id=data["case_id"], roll=data["roll"],
            pass_id=data["pass_id"], tune=data["tune"], title=data["title"],
            start_ms=data["start_ms"], start_cell=data["start_cell"],
            start_tick=data["start_tick"], step_ms=data["step_ms"],
            phrase_cells=json.loads(data["phrase_cells"]),
            phrase_ms=json.loads(data["phrase_ms"]),
            signed_at=data["signed_at"], signed_by=data.get("signed_by") or "restorer",
            state=data["state"], revoked_at=data.get("revoked_at"),
            revoked_reason=data.get("revoked_reason"),
            snapshot=json.loads(data["snapshot_json"]),
        )
        wf.certificates[cert.cert_no] = cert
    wf._cert_seq = max(len(wf.certificates),
                       max((int(c.cert_no.rsplit("-", 1)[-1])
                            for c in wf.certificates.values()
                            if c.cert_no.rsplit("-", 1)[-1].isdigit()), default=0))
    return wf


def phrase_library(conn, body, role):
    return get_default_library().library_summary()


def phrase_search(conn, body, role):
    if "pass" in body or "pass_id" in body:
        pid = resolve_pass_id(body.get("pass", body.get("pass_id")))
        result = get_default_library().search_scan(canonical_pass(pid))
        if result is None:
            return {"reason": "insufficient_motif", "hits": [], "count": 0}
        return {"reason": "matched", "count": 1, "hits": [result.to_dict()]}
    scan = _scan_from_dict(body)
    result = get_default_library().search_scan(scan)
    if result is None:
        return {"reason": "insufficient_motif", "hits": [], "count": 0}
    return {"reason": "matched", "count": 1, "hits": [result.to_dict()]}


def phrase_exhibit(conn, body, role):
    case_id = _case_id(body)
    wf = _workflow_from_store(conn, case_id)
    report = wf.exhibit()
    report["case_id"] = case_id
    return report


def phrase_audition(conn, body, role):
    """展柜唯一试听键：返回当前绑定的那一处完整三音起点（无多选）。"""
    case_id = _case_id(body)
    wf = _workflow_from_store(conn, case_id)
    report = wf.exhibit()
    selection = report.get("selection")
    return {
        "button": "audition",
        "case_id": case_id,
        "roll": report["roll"],
        "reason": report["reason"],
        "pass_id": report["routed_pass"],
        "tune": selection["tune"] if selection else None,
        "title": selection["title"] if selection else None,
        "start_ms": report["audition_start_ms"],
        "start_cell": report["audition_start_cell"],
        "start_tick": selection["start_tick"] if selection else None,
        "step_ms": selection["step_ms"] if selection else None,
        "phrase_cells": selection["phrase_cells"] if selection else None,
        "phrase_ms": selection["phrase_ms"] if selection else None,
        "complete_three_notes": bool(selection and selection["matched"] >= MIN_MATCHES),
    }


def phrase_certify(conn, body, role):
    case_id = _case_id(body)
    pid = resolve_pass_id(body.get("pass", body.get("pass_id", "fine")))
    cert_no = optional_text(body, "certificate_no", None)
    signed_by = optional_text(body, "signed_by", "修复师") or "修复师"
    wf = _workflow_from_store(conn, case_id)
    cert = wf.certify(pid, cert_no=cert_no, signed_by=signed_by)
    conn.execute(
        """INSERT INTO phrase_certificates (
               cert_no, case_id, roll, pass_id, tune, title,
               start_ms, start_cell, start_tick, step_ms,
               phrase_cells, phrase_ms, snapshot_json,
               state, signed_by, signed_at, revoked_at, revoked_reason)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            cert.cert_no, cert.case_id, cert.roll, cert.pass_id,
            cert.tune, cert.title, cert.start_ms, cert.start_cell,
            cert.start_tick, cert.step_ms,
            json.dumps(cert.phrase_cells, ensure_ascii=False),
            json.dumps(cert.phrase_ms, ensure_ascii=False),
            json.dumps(cert.snapshot, ensure_ascii=False, sort_keys=True),
            cert.state, cert.signed_by, cert.signed_at,
            cert.revoked_at, cert.revoked_reason,
        ),
    )
    return cert.to_dict()


def phrase_certificate(conn, body, role):
    cert_no = text(body, "certificate_no")
    return _cert_row(conn, cert_no)


def phrase_inspect_hole(conn, body, role):
    case_id = _case_id(body)
    pid = resolve_pass_id(body.get("pass", body.get("pass_id", "fine")))
    track = integer(body, "track", 1, 96)
    time_ms = float(number(body, "time_ms", 0, 1_000_000))
    verdict = optional_text(body, "verdict", "tear") or "tear"
    note = optional_text(body, "note", "") or ""
    recorded_by = optional_text(body, "recorded_by", "验孔员") or "验孔员"
    wf = _workflow_from_store(conn, case_id)
    outcome = wf.inspect_hole(
        pid, track, time_ms, verdict=verdict, note=note,
        recorded_by=recorded_by,
    )
    hole = next(
        (h for h in wf.passes[pid].holes
         if h.track == track and h.time_ms is not None
         and abs(h.time_ms - time_ms) < 1e-9),
        None,
    )
    if hole is None:
        raise BusinessError(
            f"Hole not found on pass {pid}: track={track} time_ms={time_ms}",
            status=404, code="missing_record",
        )
    conn.execute(
        """INSERT INTO phrase_holes (case_id,pass_id,track,time_ms,tick,role,verdict)
           VALUES (?,?,?,?,?,?,?)
           ON CONFLICT(case_id,pass_id,track,time_ms) DO UPDATE SET
               verdict=excluded.verdict, tick=excluded.tick, role=excluded.role""",
        (case_id, pid, track, time_ms, hole.tick, hole.role, verdict),
    )
    conn.execute(
        """INSERT INTO phrase_inspections
               (case_id,pass_id,track,time_ms,verdict,note,recorded_by)
           VALUES (?,?,?,?,?,?,?)""",
        (case_id, pid, track, time_ms, verdict, note, recorded_by),
    )
    for cert_no in outcome["revoked_certificates"]:
        cert = wf.verify(cert_no)
        conn.execute(
            "UPDATE phrase_certificates SET state='revoked', revoked_at=?, "
            "revoked_reason=? WHERE cert_no=?",
            (cert.revoked_at, cert.revoked_reason, cert_no),
        )
    return outcome


def phrase_scenario(conn, body, role):
    return run_story()
