"""내 종목: 스캔 후보가 아닌 코인도 찾고 저장하는 자리가 두 거래소에 똑같이 있는지."""
import json
import re
import sys
import unittest
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scanner"), str(ROOT / "scanner_binance")]
import guide_home  # noqa: E402
import unified_dashboard as u  # noqa: E402
from scanner_binance import render_dashboard as bn  # noqa: E402

BASIS = {"snapshot_at": "2026-12-26T09:00:00+09:00", "candidates": []}


class MyCoinsTest(unittest.TestCase):
    def test_same_place_in_both_exchanges(self):
        for page, spot in ((u.watchlist_page({"items": {}}, BASIS), 'id="myCoins"'), (u.main_page(BASIS, {}), 'id="myFind"')):
            two = bn.binanceize(page)
            for text, src in ((page, 'src="coins/my.mjs?v='), (two, 'src="../coins/my.mjs?v=')):
                self.assertEqual((text.count(spot), text.count(src)), (1, 1))
                names = json.loads(unescape(re.search(r'id="my(?:Coins|Find)" data-names="([^"]*)"', text)[1]))
                self.assertEqual(names, {k: list(v[:2]) for k, v in guide_home.VERDICT.items()})

    def test_my_coins_come_before_scan_history(self):
        page = u.watchlist_page({"items": {}}, BASIS)
        self.assertLess(page.index('id="myCoins"'), page.index('id="watchRoot"'))

    def test_search_ignores_type_and_priority_filters(self):
        self.assertIn('show=searchOk&&(q||typeOk&&', u.main_page(BASIS, {}))

    def test_both_jobs_refresh_the_list_without_blocking_the_site(self):
        for name, ex, page in (("scan-and-pages.yml", "up", "unified_dashboard.py"), ("binance-scan-and-pages.yml", "bn", "scanner_binance/render_dashboard.py")):
            text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
            self.assertRegex(text, rf"timeout \d+ node scanner/guide/coins\.mjs {ex} \|\| echo")
            self.assertLess(text.index("coins.mjs"), text.index("python " + ("scanner/" if ex == "up" else "") + page))


if __name__ == "__main__":
    unittest.main()
