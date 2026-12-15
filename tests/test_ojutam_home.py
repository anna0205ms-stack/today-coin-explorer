import json
import subprocess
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
import release_footer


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


HOLD_JS = Path(__file__).resolve().parents[1] / "scanner" / "ojutam_home_hold.js"


def run_node(expr: str):
    code = f"const OH=require({json.dumps(str(HOLD_JS))});console.log(JSON.stringify({expr}))"
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)


class HoldingTests(unittest.TestCase):
    def test_verdict_follows_the_locked_plan(self):
        h = '{stop:100,target:120}'
        self.assertEqual(run_node(f"[OH.verdict({h},120),OH.verdict({h},100),OH.verdict({h},110),OH.verdict({h},null),OH.verdict({{stop:100,target:120,sold:{{px:1}}}},130)]"), ["target", "stop", "ok", "none", "none"])

    def test_plan_change_needs_a_reason_and_is_logged(self):
        out = run_node("(()=>{const h={stop:100,target:120,changes:[]};return [OH.changePlan(h,{stop:90},'  ',1),OH.changePlan(h,{stop:90},'눌림 확인',2),h.stop,h.changes.length,h.changes[0].reason]})()")
        self.assertEqual(out, [False, True, 90, 1, "눌림 확인"])

    def test_loosened_stop_is_flagged_against_the_original(self):
        out = run_node("(()=>{const h={stop:100,target:120,planStop:100,planTarget:120,changes:[]};OH.changePlan(h,{stop:90},'r',1);return OH.drift(h)})()")
        self.assertEqual(out, ["손절을 내렸어요"])

    def test_sale_records_plan_versus_actual(self):
        out = run_node("[OH.sellKind({stop:100,target:120},121),OH.sellKind({stop:100,target:120},99),OH.sellKind({stop:100,target:120},110)]")
        self.assertEqual(out, ["목표에서 팔았어요", "손절에서 팔았어요", "계획 밖에서 팔았어요"])

    def test_agent_text_lists_every_holding_and_keeps_plan_fixed(self):
        text = run_node("OH.agentText([{code:'028050',name:'삼성E&A',buy:64500,stop:62045,target:67700},{code:'005930',name:'삼성전자',buy:70000,stop:66500,target:77000}],'2026-12-16',false)")
        for part in ("[오주탐 보유 2026-12-16]", "삼성E&A 028050", "62,045원", "67,700원", "삼성전자 005930", "손절·목표는 바꾸지 마", "팔았음"):
            self.assertIn(part, text)

    def test_sold_holdings_are_left_out_of_agent_text(self):
        text = run_node("OH.agentText([{code:'A',name:'가',buy:1,stop:1,target:2,sold:{px:2}}],'2026-12-16',false)")
        self.assertEqual(text, "")


class HomePageTests(unittest.TestCase):
    def fixture(self):
        bars = [[f"2026-12-{d:02d}", 100, 101, 99, 100 + d % 3, 1000] for d in range(1, 31)]
        row = {"code": "000001", "name": "테스트", "type": "A", "score": 80, "trial_score": 70, "reason": "r",
               "trade_plan": {"status": "진입 검토", "current": 100.0, "stop": 95.0, "target1": 110.0, "rr1": 2.0}, "charts": {"day": bars}}
        data = {"candidates": [row], "market_date": "2026-12-16", "generated_at": "x"}
        return data, home.best_by_code(data["candidates"]), row

    def test_card_is_a_one_line_summary_that_opens(self):
        data, best, row = self.fixture()
        html = home.card(row, data, None, False, {"A": "눌림"})
        self.assertTrue(html.startswith("<details"))
        self.assertIn("<summary", html)
        self.assertIn('data-buy="000001"', html)
        self.assertLess(html.index("</summary>"), html.index("oh-spark"))

    def test_page_carries_prices_for_holding_check_and_keeps_the_cat(self):
        data, best, row = self.fixture()
        page = home.home_html(data, {"kospi": {"D": {"rows": [{"time": "2026-12-15", "close": 100}, {"time": "2026-12-16", "close": 101}]}}}, {"days": {}, "summary": {}}, "kr", {"A": "눌림"})
        self.assertIn("data-prices=", page)
        self.assertIn('id="oh-hold"', page)
        self.assertIn('<img class="oh-cat"', page)
        self.assertIn("ojutamHoldingsKR", page)


class ReleaseFooterTests(unittest.TestCase):
    def test_oju_history_records_this_update_as_the_newest_revision(self):
        cfg = release_footer.HISTORY["oju"]
        newest = cfg["entries"][0]
        self.assertEqual(cfg["revision"], 13)
        self.assertEqual((newest[0], newest[1]), ("2026-12-16", "R13"))
        self.assertIn("샀어요", newest[2])
        self.assertIn("Revision 13", release_footer.block("oju"))


if __name__ == "__main__":
    unittest.main()
