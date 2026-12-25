"""유형 화면의 차트 카드와 업비트 차트 수집."""
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "scanner")]
import chart_cache
import type_cards
from scanner.unified_dashboard import type_page
from scanner_binance.render_dashboard import binanceize

DAY = [[f"2026-11-{i + 1:02d}T09:00:00", 100 + i, 104 + i, 98 + i, 102 + i, 10.0] for i in range(30)]


def row(**extra):
    return {"market": "KRW-XRP", "name": '리플 "R"', "type": "B", "score": 7, "price": 130, "entry": [118, 122], "stop": 110, "targets": [150],
            "rr": 2.5, "action": "익절 우선", "pattern_action": "진입 검토", "charts": {"day": DAY, "4h": DAY}, **extra}


def page(key="B", gate=None, **extra):
    return type_page(key, {"candidates": [row(**extra)], "market_regime": {"center_gate": gate} if gate else {}})


class TypeCards(unittest.TestCase):
    def test_every_type_shows_chart_cards(self):
        for key in "ABCDEFGH":
            for text in (page(key, type=key), binanceize(page(key, type=key, market="XRPUSDT"))):
                self.assertEqual(text.count('<article class="tc-card'), 1, key)
                self.assertEqual(text.count('class="tc-pic"'), 2, key)
                self.assertIn("예시 모양", text)

    def test_signal_banner_only_when_blocked_and_keeps_chart_judgement(self):
        blocked = page(gate={"code": "PROTECT", "reason": "비트코인 신호등: 대부분 정리할 자리"})
        self.assertIn("지금은 새로 사지 않기", blocked)
        self.assertIn('<span class="tc-chip off">진입 검토</span>', blocked)
        free = page()
        self.assertNotIn("지금은 새로 사지 않기", free)
        self.assertIn('<span class="tc-chip g">진입 검토</span>', free)

    def test_missing_values_are_not_invented(self):
        text = page("H", type="H", targets=[], rr=None, charts={})
        self.assertNotIn('class="tc-ruler"', text)
        self.assertNotIn("<dt>1차 목표</dt>", text)
        self.assertNotIn("<dt>손익비</dt>", text)
        self.assertIn("차트를 아직 받지 못했어요", text)

    def test_far_price_does_not_flatten_the_chart(self):
        lines, _ = type_cards.marks(row(targets=[9000]))
        self.assertNotIn("9,000", type_cards.picture("x", DAY, lines, []))

    def test_dollar_zone_is_not_drawn_on_won_chart(self):
        zone = {"lower": 105, "upper": 120}
        self.assertEqual(len(type_cards.marks(row(type="F", global_zone=zone))[1]), 1)
        self.assertEqual(len(type_cards.marks(row(type="F", global_zone=zone, market="XRPUSDT"))[1]), 2)

    def test_ruler_and_prices(self):
        self.assertIn("목표까지 +15.4%", type_cards.ruler(row()))
        self.assertIn("손절 가격 아래", type_cards.ruler(row(price=100)))
        self.assertEqual([type_cards.show(x) for x in (45110, 0.00006811, 143.0, 0, None)], ["45,110", "0.00006811", "143", "0", "-"])

    def test_dates_are_the_day_the_candle_opened(self):
        self.assertEqual(type_cards.day_label("2026-12-24T09:00:00", 24), "12/24")
        self.assertEqual(type_cards.day_label(1798156799999, 24), "12/24")

    def test_chart_download_retries_when_limited(self):
        busy = HTTPError("u", 429, "Too Many Requests", {}, io.BytesIO())
        ok = mock.MagicMock()
        ok.__enter__.return_value.read.return_value = json.dumps([1]).encode()
        with mock.patch.object(chart_cache, "urlopen", side_effect=[busy, busy, ok]) as call, mock.patch.object(chart_cache.time, "sleep"), mock.patch.object(chart_cache, "wait_for_request_slot"):
            self.assertEqual(chart_cache.request_json("https://example.com"), [1])
        self.assertEqual(call.call_count, 3)


if __name__ == "__main__":
    unittest.main()
