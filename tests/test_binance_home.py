"""바이낸스 메인과 전체 스캔 화면이 신호등과 같은 말을 하는지 확인한다."""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from scanner import apply_space_header, oco_home, unified_dashboard as up
from scanner_binance import render_dashboard as bn

GATE = {"code": "PROTECT", "reason": "비트코인 신호등: 대부분 정리할 자리"}
LOCKED = {"stage": "M2", "name": "알트 준비", "alt_entry_limit_pct": 0, "center_gate": GATE, "gates": {k: {"code": "PROTECT", "label": "익절 우선"} for k in "ABCDEGH"}}


def scan(regime, candidates=()):
    return up.main_page({"snapshot_at": "2026-12-25T21:00:00+09:00", "market_regime": regime, "candidates": list(candidates)}, {})


class BinanceHome(unittest.TestCase):
    def test_stage_label_is_not_fixed_to_m0(self):
        page = scan(LOCKED)
        self.assertNotIn("시장 M0 · 신규진입 금지", page)
        self.assertIn("비트코인 신호등: 대부분 정리할 자리 · 새로 사지 않기", page)
        self.assertIn("시장 M0 위험 · 새로 사지 않기", scan({"stage": "M0", "name": "위험", "alt_entry_limit_pct": 0}))
        self.assertNotIn("새로 사지 않기", scan({"stage": "M3", "name": "알트 시작", "alt_entry_limit_pct": 50}))

    def test_every_type_shows_the_reason(self):
        panel = up.market_gate_panel(LOCKED)
        self.assertEqual(panel.count(GATE["reason"]), 8)
        self.assertNotIn("판정 없음", panel)
        self.assertIn("판정 없음", up.market_gate_panel({}))

    def test_scan_script_is_complete(self):
        scripts = re.findall(r"<script>(.*?)</script>", scan(LOCKED), re.S)
        script = next(x for x in scripts if "priorityOnly=true" in x)
        self.assertTrue(script.endswith('getElementById("noPriority").hidden=false}})'))
        if shutil.which("node"):
            subprocess.run(["node", "--check", "-"], input=script.encode(), check=True)

    def test_binance_home_opens_the_shared_main(self):
        self.assertIn('location.replace("../index.html?x=bn")', bn.home_page())
        self.assertIn('href="../index.html?x=bn">메인 대시보드', bn.binance_main_page({"candidates": []}, {}))
        self.assertIn("?x=bn", Path(apply_space_header.__file__).read_text(encoding="utf-8"))
        self.assertIn("get('x')==='bn'", oco_home.OC_JS)

    def test_validation_page_says_there_are_no_results(self):
        page = bn.validation_page({})
        self.assertIn("아직 채점하지 않아요", page)
        self.assertNotIn("해결 승률", page)


if __name__ == "__main__":
    unittest.main()
