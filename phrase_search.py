"""乐句查寻接口别名模块（实现见 :mod:`domain.phrase`）。

提供更贴近检索语义的名字：``PhraseSearch`` 索引、``search`` 一键查寻、
``locate_start`` 直接取试听起点。
"""
from domain.phrase import (  # noqa: F401
    PhraseLibrary,
    PhraseSearch,
    PhraseWorkflow,
    SearchResult,
    build_canonical_library,
    canonical_pass,
    canonical_passes,
    get_default_library,
    run_story,
    search_phrase,
)


def search(scan=None, *, pass_id=None, step_ms=None, ticks=None,
           holes_ms=None, track=1, library=None):
    """发起乐句查寻，返回 ``{reason, count, hits}``（含曲名与起点）。"""
    return search_phrase(
        scan, pass_id=pass_id, step_ms=step_ms, ticks=ticks,
        holes_ms=holes_ms, track=track, library=library,
    )


def locate_start(pass_id: str = "fine", *, grid_step_ms: float | None = None):
    """直接返回某一遍扫描的试听起点 ``(tune, title, start_ms, start_cell)``。"""
    lib = get_default_library()
    scan = canonical_pass(pass_id)
    result = lib.search_scan(scan)
    if result is None:
        return None
    return {
        "tune": result.tune,
        "title": result.title,
        "start_ms": result.start_ms,
        "start_cell": result.start_cell,
        "start_tick": result.start_tick,
        "step_ms": result.step_ms,
        "pass_id": result.pass_id,
    }


__all__ = [
    "PhraseLibrary", "PhraseSearch", "PhraseWorkflow", "SearchResult",
    "build_canonical_library", "canonical_pass", "canonical_passes",
    "get_default_library", "run_story", "search_phrase", "search",
    "locate_start",
]
