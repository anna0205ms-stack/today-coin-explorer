"""오코탐 모든 화면이 업비트와 바이낸스에서 같은 틀을 쓰는지 확인한다."""
import re
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scanner")]
import oco_frame as f  # noqa: E402
from scanner import unified_dashboard as u  # noqa: E402
from scanner_binance import render_dashboard as bn  # noqa: E402

OLD = ('<html><head><title>t</title><style id="oktam-space-header-style">.a{}</style></head><body><div id="explorer-switcher"><div><a>1</a></div></div>'
       '<header class="oktam-space-header"><div>옛 머리글</div></header><main><nav><details class="nav-drop">옛 메뉴</details></nav>'
       '<section class="system-bar" id="systemBar" data-last="2026-12-25T21:00:00+09:00"></section><h1>본문</h1></main></body></html>')
MAIN = '<html><head></head><body><div class="dashboard"><header class="masthead"><b>옛</b></header><nav class="nav" aria-label="x"><a href="index.html">옛</a></nav><p>본문</p></div></body></html>'


def menu(t):
    return re.sub(r'href="[^"]*"| class="selected" aria-current="page"', "", re.search(r'<nav class="nav".*?</nav>', t, re.S)[0])


class FrameTest(unittest.TestCase):
    def test_one_frame_and_same_menu_everywhere(self):
        pages = [f.render(OLD if n != "index.html" else MAIN, n, b) for b in (False, True) for _, n in f.MENU + f.P_TABS + f.T_TABS]
        for t in pages:
            self.assertEqual((t.count('<header class="masthead">'), len(re.findall("<nav", t)), t.count('class="ocf"')), (1, 1, 1))
            self.assertNotIn("옛", t)
            self.assertIn("본문", t)
        self.assertEqual(len({menu(t) for t in pages}), 1)

    def test_running_twice_changes_nothing(self):
        once = f.render(OLD, "type_a.html", True)
        self.assertEqual(f.render(once, "type_a.html", True), once)

    def test_exchange_buttons_keep_the_same_page(self):
        self.assertIn('<a class="exchange binance" href="binance/type_g.html">', f.render(OLD, "type_g.html", False))
        self.assertIn('<a class="exchange" href="../type_g.html">', f.render(OLD, "g.html", True))

    def test_folder_run_leaves_other_exchange_alone(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d); (out / "binance").mkdir()
            for p in (out / "scan.html", out / "binance" / "scan.html"):
                p.write_text(OLD, encoding="utf-8")
            (out / "upbit_market_breadth.json").write_text('{"generated_at":"2026-12-25T22:31:26+09:00"}', encoding="utf-8")
            f.apply(False, out)
            self.assertIn("2026-12-25 22:31 KST", (out / "scan.html").read_text(encoding="utf-8"))
            self.assertIn('class="ocf"', (out / "scan.html").read_text(encoding="utf-8"))
            self.assertEqual((out / "binance" / "scan.html").read_text(encoding="utf-8"), OLD)

    def test_rows_without_plan_use_scanner_values_only(self):
        row = {"targets": [2, 3], "reason": "저점 방어"}
        self.assertEqual(u.plan_of(row), {"target1": 2, "target2": 3, "extension": None, "reason": "저점 방어"})
        self.assertEqual(u.sub_line(("평균", None)), "")
        self.assertEqual(u.rr_text({"rr": None}), "-")

    def test_korean_name_only_when_the_price_matches(self):
        won = [{"symbol": s, "name": n, "price": p} for s, n, p in [("A1", "가", 1350), ("B1", "나", 2700), ("C1", "다", 1300), ("D1", "라", 1400), ("E1", "마", 1360), ("SAME", "다른코인", 9000)]]
        with mock.patch.object(bn, "read_json", side_effect=lambda p, d: {"coins": won} if p.name.startswith("rotation") else {}):
            got = bn.korean_names([{"market": f"{s}USDT", "price": p} for s, p in [("A1", 1), ("B1", 2), ("C1", 1), ("D1", 1), ("E1", 1), ("SAME", 1)]])
        self.assertEqual(got["B1"]["korean_name"], "나")
        self.assertNotIn("SAME", got)


if __name__ == "__main__":
    unittest.main()
