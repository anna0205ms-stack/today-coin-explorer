import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scanner"))
import ojutam_krx_daily as app
import ojutam_home as home
import ojutam_session as session


class SessionTests(unittest.TestCase):
    def test_open_session_bar_is_dropped(self):
        f = pd.DataFrame({"Close": [1, 2]}, index=pd.to_datetime(["2026-12-07", "2026-12-08"]))
        for now, bars in (("2026-12-08 09:28", 1), ("2026-12-08 16:17", 2), ("2026-12-09 02:00", 2)):
            self.assertEqual(len(session.drop_open_session(f, "Asia/Seoul", "16:00", now=now)), bars)

    def test_prices_continue_after_leaving_the_universe(self):
        bar = lambda day, p: pd.DataFrame({"High": [p], "Low": [p], "Close": [p]}, index=[pd.Timestamp(day)])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            session.write_prices(path, path, {"000001": bar("2026-12-10", 10)}, {}, "2026-12-10")
            session.write_prices(path, path, {}, {"000001": bar("2026-12-11", 9)}, "2026-12-11")
            self.assertEqual([b[0] for b in json.loads(path.read_text())["prices"]["000001"]], ["2026-12-10", "2026-12-11"])


class HomeTests(unittest.TestCase):
    def test_settles_after_ten_sessions_and_keeps_summary(self):
        days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-12-14", periods=12)]
        signals = {"days": {days[0]: {"A": {"t": "A", "s": 9, "n": 1, "st": "x"}, "B": {"t": "A", "s": 1, "n": None, "st": "x"}}}, "summary": {}}
        prices = {"A": [[d, 0, 0, 100 + i] for i, d in enumerate(days)], "B": [[d, 0, 0, 100 - i] for i, d in enumerate(days)]}
        home.settle(signals, {k: v[:10] for k, v in prices.items()})
        self.assertEqual(signals["summary"], {})
        home.settle(signals, prices)
        self.assertEqual(signals["summary"][days[0]], {"all": 0.0, "old": 0.0, "new": 10.0})

    def test_design_period_is_excluded_only_for_korea(self):
        signals = {"summary": {"2026-11-02": {"all": 1, "old": 1, "new": 9}, "2026-12-14": {"all": 1, "old": 2, "new": 1}}}
        self.assertEqual(home.performance(signals, "kr")["fair_days"], 1)
        self.assertEqual(home.performance(signals, "us")["fair_days"], 2)


class PatternGTests(unittest.TestCase):
    def test_weekly_ema50_first_touch_is_detectable(self):
        # 2년 상승 뒤 마지막 주에 주봉 EMA50까지 내려온다.
        idx = pd.bdate_range(end="2026-12-11", periods=500)
        close = np.linspace(100, 300, 500)
        wk = pd.Series(close, idx).resample("W-FRI").last().ewm(span=50, adjust=False).mean().iloc[-1]
        close[-5:] = np.linspace(close[-6], wk, 6)[1:]
        df = pd.DataFrame({"Open": close, "High": close * 1.005, "Low": close * .995, "Close": close, "Volume": 1e6, "Amount": 1e10}, idx)
        self.assertIn("G", [x["type"] for x in app.analyze_one("000001", "t", "KOSPI", df)])


if __name__ == "__main__":
    unittest.main()


class KakaoMessage(unittest.TestCase):
    def test_top5_dedupes_and_fits_limit(self):
        import sys
        sys.path.insert(0, str(ROOT / "scanner")) if "ROOT" in globals() else None
        import ojutam_kakao as k
        rows = [{"code": str(i % 7), "name": "가나다라마바", "type": "A", "score": 9 - i * 0.1, "trade_plan": {"status": "진입 검토"}} for i in range(12)]
        top = k.top5(rows)
        self.assertEqual(len(top), 5)
        self.assertEqual(len({r["code"] for r in top}), 5)
        self.assertLessEqual(len(k.message("국장", {"market_date": "2026-12-15"}, top)), 200)
