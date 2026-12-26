"""오주탐 내 종목: 국장과 미장 화면의 같은 자리에 들어가는지."""
import json
import re
import sys
import unittest
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scanner")]
import ojutam_my as my  # noqa: E402
import unified_dashboard as u  # noqa: E402

WATCH = ('<nav><a class="on" href="watchlist.html">내 매매 추적 목록</a></nav><section class="panel intro"><h2>내 매매 추적 목록</h2><p class="sub">설명</p></section>'
         '<div id="watch" class="gallery"></div><script>const rows=[{"code":"000120"}];function renderWatch(){let p=pins()}document.addEventListener("DOMContentLoaded",renderWatch)</script><script>function pins(){}</script>')
SCAN = '<div class="search-bar"><input id="stockSearch" type="search"><span id="searchCount"></span></div><p id="typePast"></p>'


class OjutamMyTest(unittest.TestCase):
    def test_watchlist_same_in_both_markets_and_only_once(self):
        for market, src in (("kr", 'src="my/my.mjs?v='), ("us", 'src="../my/my.mjs?v=')):
            page = my.patch(WATCH, "watchlist.html", market)
            self.assertEqual(my.patch(page, "watchlist.html", market), page)
            self.assertEqual((page.count('id="myCoins"'), page.count(src)), (1, 1))
            self.assertLess(page.index('id="myCoins"'), page.index('id="watch"'))
            self.assertIn(">관심종목<", page)
            self.assertNotIn("const rows", page)
            self.assertIn("function pins(){}", page)

    def test_same_layout_as_coins(self):
        shape = lambda t: re.sub(r'\s(?:data-\w+|placeholder|aria-label)="[^"]*"', "", t[t.index('<section class="my"'):t.index("</section>")])
        self.assertEqual(shape(my.section("us")), shape(u.my_section()))

    def test_search_page(self):
        page = my.patch(SCAN, "scan.html", "us")
        self.assertEqual(my.patch(page, "scan.html", "us"), page)
        self.assertLess(page.index("searchCount"), page.index('id="myFind"'))
        self.assertTrue(all(s.endswith("/us/") for s in re.search(r'data-src="([^"]*)"', page)[1].split()))

    def test_untested_buy_signal_is_called_practice(self):
        names = json.loads(unescape(re.search(r'data-names="([^"]*)"', my.section("kr"))[1]))
        self.assertIn("연습", names["buy"][0])
        self.assertFalse([v for v in names.values() if "비트" in v[0]])

    def test_typed_search_ignores_type_filter(self):
        for folder in ("", "us/"):
            text = (ROOT / "outputs" / "ojutam" / folder / "scan_v6.js").read_text(encoding="utf-8")
            self.assertIn("if(!query)return filter==='ALL'||r.type===filter;", text)

    def test_jobs(self):
        flows = ROOT / ".github" / "workflows"
        pages = (flows / "ojutam-krx-pages.yml").read_text(encoding="utf-8")
        self.assertLess(pages.index("python scanner/ojutam_trade_tracker_ui.py"), pages.index("python scanner/ojutam_my.py"))
        stocks = (flows / "ojutam-stocks.yml").read_text(encoding="utf-8")
        self.assertIn("HEAD:stock-data", stocks)
        self.assertNotIn("HEAD:main", stocks)


if __name__ == "__main__":
    unittest.main()
