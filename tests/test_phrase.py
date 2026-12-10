"""Solo-BingwuYear-11 验收回归。

覆盖题面的四组硬性要求：

1. 25ms 粗扫可认三同音句（谱格 0/4/8 ↔ 纸卷 100/200/300ms），
   12.5ms 细扫在“扫描刻直接当谱格”的旧逻辑下查不到；
2. 分辨率归一化后两份扫描认出同一首曲子、同一处完整三音起点，
   同卷重试起点不变；粗/细交替 100 次至少 95 次查寻在 2ms 内；
3. 39 首同册干扰曲（每首 32 音、隔 7 格）构成 40 首索引；
4. 定位证签认后，晚到验孔把细扫独有的 400ms 端孔标成破口，
   再查乐句路由到完好三孔的粗扫；原证当即失效但证上起点保持签认值。

另含经 SQLite/命令分发表的端到端流程，以及对既有
``tempo-candidates`` 网格分辨率缺陷的回归（12.5ms 细扫与 25ms 粗扫
得到同一 ``lag_ms=100``）。
"""
import time
import unittest

from runtime.storage import connect
from tests.base import ScenarioCase

from domain import phrase as P
from domain.phrase import (
    PhraseWorkflow,
    benchmark_search,
    build_canonical_library,
    canonical_passes,
    naive_tick_search,
    run_story,
)


class StoryConstantsTests(unittest.TestCase):
    def test_fixture_matches_the_narrative_numbers(self):
        tunes = P.canonical_tunes()
        self.assertEqual(len(tunes), 40)  # 目标曲 + 39 首同册曲

        target = tunes[0]
        self.assertEqual(target.tune, P.PHRASE_TUNE)
        self.assertEqual([n.cell for n in target.notes], [0, 4, 8])
        self.assertEqual({n.track for n in target.notes}, {1})

        companions = tunes[1:]
        self.assertEqual(len(companions), 39)
        for index, tune in enumerate(companions, start=1):
            self.assertEqual(tune.tune, f"companion-{index:02d}")
            cells = [n.cell for n in tune.notes]
            self.assertEqual(len(cells), 32)
            self.assertEqual(cells[0], 0)
            self.assertEqual(cells[-1], 7 * 31)
            self.assertEqual({b - a for a, b in zip(cells, cells[1:])}, {7})
            self.assertEqual({n.track for n in tune.notes}, {1})

        passes = canonical_passes()
        coarse, fine = passes["coarse"], passes["fine"]
        self.assertEqual(coarse.step_ms, 25.0)
        self.assertEqual(fine.step_ms, 12.5)
        self.assertEqual([h.time_ms for h in coarse.holes], [100.0, 200.0, 300.0])
        self.assertEqual([h.tick for h in coarse.holes], [4, 8, 12])
        self.assertEqual([h.time_ms for h in fine.holes], [100.0, 200.0, 300.0, 400.0])
        self.assertEqual([h.tick for h in fine.holes], [8, 16, 24, 32])
        end_holes = [h for h in fine.holes if h.role == "end"]
        self.assertEqual(len(end_holes), 1)
        self.assertEqual(end_holes[0].time_ms, 400.0)
        # 端孔为细扫这一遍独有；粗扫只有完好的三个乐句孔。
        self.assertFalse(any(h.role == "end" for h in coarse.holes))


class GridResolutionTests(unittest.TestCase):
    def test_naive_tick_matching_reproduces_coarse_ok_fine_missing(self):
        # 旧逻辑：扫描刻直接对馆谱格投票。
        self.assertEqual(naive_tick_search((4, 8, 12))["lag_ticks"], 4)
        self.assertIsNone(naive_tick_search((8, 16, 24)))

    def test_both_grids_resolve_to_same_tune_and_start(self):
        library = build_canonical_library()
        coarse, fine = canonical_passes()["coarse"], canonical_passes()["fine"]

        rc = library.search_scan(coarse)
        rf = library.search_scan(fine)
        self.assertIsNotNone(rc)
        self.assertIsNotNone(rf)

        for result, step, tick in ((rc, 25.0, 4), (rf, 12.5, 8)):
            self.assertEqual(result.tune, P.PHRASE_TUNE)
            self.assertEqual(result.title, P.PHRASE_TITLE)
            self.assertEqual(result.reason, "matched")
            self.assertEqual(result.start_ms, 100.0)
            self.assertEqual(result.start_cell, 4)
            self.assertEqual(result.origin_cell, 4)
            self.assertEqual(result.start_tick, tick)
            self.assertEqual(result.step_ms, step)
            self.assertEqual(result.phrase_cells, [0, 4, 8])
            self.assertEqual(result.phrase_ms, [100.0, 200.0, 300.0])
            self.assertEqual(result.matched, 3)
            self.assertEqual(result.coverage, 1.0)

        self.assertEqual(rc.similarity, 1.0)       # 三孔对三谱音
        self.assertEqual(rf.similarity, 0.75)      # 四孔（含端孔）/ 并集 4

    def test_four_hole_run_keeps_earliest_complete_phrase_window(self):
        # 100/200/300/400 四个等距孔包含两个重叠的三音窗口；
        # 题面指定的第 0/4/8 格对应最早窗口（起点 100ms），不得滑到 200ms。
        library = build_canonical_library()
        fine = canonical_passes()["fine"]
        result = library.search_scan(fine, use_cache=False)
        self.assertEqual(result.start_ms, 100.0)
        self.assertEqual(result.origin_cell, 4)

        direct = library.search_cells([(1, 4), (1, 8), (1, 12), (1, 16)],
                                      step_ms=12.5, use_cache=False)
        self.assertEqual(direct.start_ms, 100.0)

    def test_repeated_search_on_same_roll_never_changes_start(self):
        workflow = PhraseWorkflow()
        first_coarse = workflow.result_for("coarse").to_dict()
        first_fine = workflow.result_for("fine").to_dict()
        for _ in range(60):
            self.assertEqual(workflow.result_for("coarse").to_dict(), first_coarse)
            self.assertEqual(workflow.result_for("fine").to_dict(), first_fine)

        # 便捷接口与别名同样稳定。
        for _ in range(20):
            via_alias = P.search_phrase(pass_id="细扫")
            self.assertEqual(via_alias["hits"][0]["start_ms"], 100.0)
        from phrase_search import locate_start
        self.assertEqual(locate_start("fine")["start_ms"], 100.0)
        self.assertEqual(locate_start("coarse")["start_tick"], 4)

    def test_ad_hoc_tick_scans_normalize_by_step(self):
        coarse = P.search_phrase(ticks=[4, 8, 12], step_ms=25.0)
        fine = P.search_phrase(ticks=[8, 16, 24, 32], step_ms=12.5)
        self.assertEqual(coarse["hits"][0]["start_ms"], 100.0)
        self.assertEqual(fine["hits"][0]["start_ms"], 100.0)
        self.assertEqual(fine["hits"][0]["start_tick"], 8)


class PerformanceTests(unittest.TestCase):
    def test_100_alternating_searches_at_least_95_within_2ms(self):
        # 全新预建索引（含前两次缓存未命中），严格按题面交替粗/细。
        report = benchmark_search(library=build_canonical_library())
        self.assertEqual(report["iterations"], 100)
        self.assertGreaterEqual(report["fast_count"], P.PERF_REQUIRED)
        self.assertTrue(report["passed"], msg=report)
        self.assertEqual(report["correct_answers"], 100)
        self.assertLessEqual(report["max_ms"], 2.0 * 10)  # 宽松上界，主判据是计数

        # 独立计时循环复核：每次调用都能拿到曲名和起点。
        library = build_canonical_library()
        passes = canonical_passes()
        fast = 0
        for index in range(100):
            scan = passes["coarse"] if index % 2 == 0 else passes["fine"]
            started = time.perf_counter()
            result = library.search_scan(scan)
            elapsed = (time.perf_counter() - started) * 1000
            self.assertIsNotNone(result)
            self.assertEqual(result.tune, P.PHRASE_TUNE)
            self.assertEqual(result.start_ms, 100.0)
            if elapsed <= 2.0:
                fast += 1
        self.assertGreaterEqual(fast, 95)


class CertificateWorkflowTests(unittest.TestCase):
    def _workflow(self):
        return PhraseWorkflow(clock=lambda: "2026-12-10T09:00:00+00:00")

    def test_certificate_immutable_and_reroute_after_tear_record(self):
        wf = self._workflow()

        # 修复师在含独有端孔的细扫这一遍上选定位置并签定位证。
        cert = wf.certify("fine", cert_no="LOC-STORY-01", signed_by="修复师")
        signed = cert.to_dict()
        self.assertEqual(signed["state"], "valid")
        self.assertTrue(signed["valid"])
        self.assertEqual(signed["pass_id"], "fine")
        self.assertEqual(signed["start_ms"], 100.0)
        self.assertEqual(signed["start_cell"], 4)
        self.assertEqual(signed["start_tick"], 8.0)
        self.assertEqual(signed["step_ms"], 12.5)

        # 晚到验孔记录把 400ms 端孔标成破口。
        outcome = wf.inspect_hole(
            "fine", 1, 400.0, verdict="tear", note="端孔判为破口")
        self.assertEqual(outcome["inspection"]["role"], "end")
        self.assertEqual(outcome["pass_state"], "discredited")
        self.assertEqual(outcome["revoked_certificates"], ["LOC-STORY-01"])
        self.assertEqual(
            next(h for h in wf.passes["fine"].holes if h.role == "end").verdict,
            "tear")
        # 另一遍三个孔全部完好。
        self.assertTrue(all(h.verdict == "intact" for h in wf.passes["coarse"].holes))
        self.assertEqual(wf.passes["coarse"].state, "usable")

        # 再查乐句：定位指向剩下的粗扫那一遍，起点仍是同一处完整三音。
        exhibit = wf.exhibit()
        self.assertEqual(exhibit["routed_pass"], "coarse")
        selection = exhibit["selection"]
        self.assertEqual(selection["pass_id"], "coarse")
        self.assertEqual(selection["tune"], P.PHRASE_TUNE)
        self.assertEqual(selection["start_ms"], 100.0)
        self.assertEqual(selection["start_cell"], 4)
        self.assertEqual(selection["start_tick"], 4)
        self.assertEqual(selection["phrase_ms"], [100.0, 200.0, 300.0])

        # 凭原证号当即查验：证已失效……
        checked = wf.verify("LOC-STORY-01").to_dict()
        self.assertEqual(checked["state"], "revoked")
        self.assertFalse(checked["valid"])
        self.assertIsNotNone(checked["revoked_at"])
        # ……证上仍是签认时的起点（细扫刻坐标 8 @12.5ms），快照未被改写。
        for key in ("certificate_no", "pass_id", "tune", "title", "start_ms",
                    "start_cell", "start_tick", "step_ms", "phrase_cells",
                    "phrase_ms", "signed_at", "signed_by", "snapshot"):
            self.assertEqual(checked[key], signed[key], msg=f"cert field {key} changed")

        with self.assertRaises(P.BusinessError) as ctx:
            wf.verify("LOC-UNKNOWN")
        self.assertEqual(ctx.exception.status, 404)
        with self.assertRaises(P.BusinessError):
            wf.inspect_hole("fine", 1, 999.0, verdict="tear")

    def test_run_story_reports_every_acceptance_check(self):
        report = run_story()
        self.assertTrue(report["ok"], msg=report.get("checks"))
        for name, passed in report["checks"].items():
            self.assertTrue(passed, msg=f"check failed: {name}")
        self.assertGreaterEqual(report["performance"]["fast_count"], 95)
        self.assertEqual(report["performance"]["correct_answers"], 100)
        routed = next(s for s in report["steps"] if s["step"] == "re-search-reroute")
        self.assertEqual(routed["routed_pass"], "coarse")
        cert_step = next(s for s in report["steps"]
                         if s["step"] == "verify-old-certificate")
        self.assertEqual(cert_step["certificate"]["state"], "revoked")
        self.assertEqual(cert_step["certificate"]["start_tick"], 8)


class PhraseCommandTests(ScenarioCase):
    def test_library_command_lists_40_tunes(self):
        response = self.call("phrase-library", {}, role="viewer")
        self.assertEqual(response["count"], 40)
        self.assertEqual(response["tunes"][0]["tune"], P.PHRASE_TUNE)
        self.assertEqual(response["tunes"][0]["note_count"], 3)
        self.assertEqual(response["tunes"][-1]["tune"], "companion-39")
        self.assertEqual(response["tunes"][-1]["note_count"], 32)

    def test_search_command_both_grids(self):
        coarse = self.call("phrase-search", {"pass": "coarse"}, role="viewer")
        fine = self.call("phrase-search", {"pass": "fine"}, role="viewer")
        self.assertEqual(coarse["reason"], "matched")
        self.assertEqual(fine["reason"], "matched")
        self.assertEqual(coarse["hits"][0]["start_ms"], 100.0)
        self.assertEqual(fine["hits"][0]["start_ms"], 100.0)
        self.assertEqual(coarse["hits"][0]["start_tick"], 4)
        self.assertEqual(fine["hits"][0]["start_tick"], 8)

    def test_full_certificate_flow_persisted_through_commands(self):
        cert = self.call("phrase-certify", {
            "pass": "fine", "certificate_no": "LOC-CMD-1",
            "signed_by": "修复师",
        }, role="operator")
        self.assertEqual(cert["state"], "valid")
        self.assertEqual(cert["start_ms"], 100.0)
        self.assertEqual(cert["start_tick"], 8.0)
        self.assertEqual(cert["step_ms"], 12.5)

        inspection = self.call("phrase-inspect-hole", {
            "pass": "fine", "track": 1, "time_ms": 400,
            "verdict": "tear", "note": "晚到验孔",
        }, role="operator")
        self.assertEqual(inspection["pass_state"], "discredited")
        self.assertEqual(inspection["revoked_certificates"], ["LOC-CMD-1"])

        exhibit = self.call("phrase-exhibit", {}, role="viewer")
        self.assertEqual(exhibit["routed_pass"], "coarse")
        self.assertEqual(exhibit["selection"]["start_ms"], 100.0)

        checked = self.call("phrase-certificate",
                            {"certificate_no": "LOC-CMD-1"}, role="viewer")
        self.assertEqual(checked["state"], "revoked")
        self.assertFalse(checked["valid"])
        self.assertEqual(checked["start_ms"], 100.0)
        self.assertEqual(checked["start_tick"], 8.0)
        self.assertEqual(checked["step_ms"], 12.5)
        self.assertEqual(checked["pass_id"], "fine")
        self.assertEqual(checked["phrase_cells"], [0, 4, 8])

        # 状态确实落库：新连接里仍能读到失效证与验孔记录。
        with connect(self.db) as conn:
            self.assertEqual(conn.execute(
                "SELECT state FROM phrase_certificates WHERE cert_no='LOC-CMD-1'"
            ).fetchone()[0], "revoked")
            self.assertEqual(conn.execute(
                "SELECT verdict FROM phrase_holes WHERE time_ms=400"
            ).fetchone()[0], "tear")
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM phrase_inspections"
            ).fetchone()[0], 1)

    def test_role_boundaries_and_unknown_certificate(self):
        self.rejected(403, "phrase-certify",
                       {"pass": "fine", "certificate_no": "X1"},
                       role="viewer", code="forbidden")
        self.rejected(403, "phrase-inspect-hole",
                       {"pass": "fine", "track": 1, "time_ms": 400},
                       role="viewer", code="forbidden")
        self.rejected(404, "phrase-certificate",
                       {"certificate_no": "MISSING"}, role="viewer",
                       code="missing_record")

    def test_audition_button_exposes_one_complete_phrase_start(self):
        # 展柜只有一个试听键：无验孔记录时默认落在更细的后一遍，
        # 但起点与粗扫同一处完整三音（100ms）。
        button = self.call("phrase-audition", {}, role="viewer")
        self.assertEqual(button["button"], "audition")
        self.assertEqual(button["reason"], "matched")
        self.assertEqual(button["pass_id"], "fine")
        self.assertEqual(button["tune"], P.PHRASE_TUNE)
        self.assertEqual(button["start_ms"], 100.0)
        self.assertEqual(button["start_cell"], 4)
        self.assertEqual(button["start_tick"], 8)
        self.assertEqual(button["phrase_cells"], [0, 4, 8])
        self.assertTrue(button["complete_three_notes"])

    def test_scenario_command_returns_acceptance_report(self):
        report = self.call("phrase-scenario", {}, role="viewer")
        self.assertTrue(report["ok"])
        self.assertTrue(all(report["checks"].values()))
        self.assertGreaterEqual(report["performance"]["fast_count"], 95)


class TempoCandidatesGridRegressionTests(ScenarioCase):
    """既有 tempo-candidates 必须对 12.5ms 细扫做谱格换算。"""

    def _build_volume(self, scan_id, segment, step_ms, ticks):
        self.call("register-spool", {
            "scan": scan_id, "roll": "PR88", "reader": "bingwu-reader",
            "ticks": 64, "direction": 1, "step_ms": step_ms,
        }, role="operator")
        self.call("trim-segment", {
            "segment": segment, "scan": scan_id,
            "from_tick": 0, "to_tick": 40, "staff": "bingwu",
        }, role="operator")
        for tick in ticks:
            self.call("map-hole", {
                "segment": segment, "track": 1, "tick": tick,
            }, role="operator")
        self.call("catalog-tune", {
            "tune": "bw-phrase", "collection": "bw-col",
            "title": "三同音句", "meter": 3,
        }, role="admin")
        for offset in (0, 4, 8):
            self.call("annotate-motif", {
                "tune": "bw-phrase", "track": 1, "offset_tick": offset,
            }, role="operator")

    def test_coarse_25ms_segment_reports_100ms_start(self):
        self._build_volume("bw-coarse", "bw-c", 25, [4, 8, 12])
        response = self.call("tempo-candidates",
                             {"segment": "bw-c", "collection": "bw-col"},
                             role="viewer")
        self.assertEqual(response["reason"], "matched")
        hit = response["hits"][0]
        self.assertEqual(hit["tune"], "bw-phrase")
        self.assertEqual(hit["offset_ms"], 100.0)
        self.assertEqual(hit["ratio"], 1.0)

    def test_fine_12_5ms_segment_now_matches_same_start(self):
        # 修复前：细扫刻 8/16/24(/32) 直接对谱格 0/4/8 投票，查无此曲。
        self._build_volume("bw-fine", "bw-f", 12.5, [8, 16, 24, 32])
        response = self.call("tempo-candidates",
                             {"segment": "bw-f", "collection": "bw-col"},
                             role="viewer")
        self.assertEqual(response["reason"], "matched")
        hit = response["hits"][0]
        self.assertEqual(hit["tune"], "bw-phrase")
        self.assertEqual(hit["offset_ms"], 100.0)
        self.assertEqual(hit["ratio"], 1.0)
        self.assertAlmostEqual(hit["similarity"], 0.75, places=6)


if __name__ == "__main__":
    unittest.main()
