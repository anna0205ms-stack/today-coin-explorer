import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scanner"))
import krx_close
import ojutam_krx_daily as app
import ojutam_krx_source as krx_source
import ojutam_home as home
import ojutam_skin
import ojutam_session as session
import release_footer
import oco_home


class RegularCloseTests(unittest.TestCase):
    BARS = [["20260911", 100, 105, 95, 100, 1], ["20260914", 100, 105, 95, 104, 1], ["20260915", 100, 105, 95, 99, 1]]

    def test_after_hours_close_becomes_regular_close(self):
        got = krx_close.fix(self.BARS, {"20260911": 90, "20260914": 103, "20260915": 106})
        self.assertEqual([b[4] for b in got], [100, 103, 106])
        self.assertEqual(got[2][2], 106)

    def test_other_price_scale_is_left_alone(self):
        self.assertEqual(krx_close.fix(self.BARS, {"20260914": 52, "20260915": 49}), self.BARS)
        self.assertEqual(krx_close.fix(self.BARS, {}), self.BARS)

    def test_tracking_prices_are_corrected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "prices.json"
            path.write_text(json.dumps({"market_date": "2026-09-15", "prices": {"000001": [["2026-09-15", 105, 95, 99]], "000002": [["2026-09-15", 9, 7, 8]]}}))
            with mock.patch.object(krx_close, "fetch", return_value={"000001.KQ": {"20260915": 100}}):
                krx_close.patch(path, {"000001": "KOSDAQ"})
            self.assertEqual(json.loads(path.read_text())["prices"], {"000001": [["2026-09-15", 105, 95, 100]], "000002": [["2026-09-15", 9, 7, 8]]})

    def test_preferred_share_does_not_take_common_share_code(self):
        raw = pd.DataFrame({"Code": ["00680K", "000680"], "Name": ["가", "나"], "Market": "KOSPI", "Marcap": 1, "Amount": 1, "Close": [8800, 2430]})
        got = krx_source._normalize_snapshot(raw)
        self.assertEqual(list(zip(got.Code, got.Close)), [("000680", 2430)])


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


class FilterTests(unittest.TestCase):
    def test_paper_sells_next_open_after_closing_below_ma20(self):
        import ojutam_picks as picks
        days = [d.strftime("%Y%m%d") for d in pd.bdate_range("2026-10-01", periods=40)]
        price = [100 + i for i in range(32)] + [90] * 8
        rows = [[d, p, p + 1, p - 1, p, 1] for d, p in zip(days, price)]
        r = picks.simulate({days[25]: [{"c": "A", "n": "가", "p": 125, "stop": 50, "s": 1}]}, {"A": rows}, rows, days[25])
        self.assertEqual([(d["from"], d["to"], d["why"]) for d in r["done"]], [(days[26], days[33], "20일선 아래 마감")])
        gap = picks.simulate({days[25]: [{"c": "A", "n": "가", "p": 125, "stop": 120, "s": 1}]}, {"A": rows}, rows, days[25])
        self.assertEqual((gap["done"][0]["sell"], gap["done"][0]["why"]), (90, "손절가"))

    def test_buys_only_when_room_to_high_is_at_least_the_loss(self):
        import ojutam_picks as picks
        self.assertEqual((picks.room(100, 90, 110), picks.room(100, 90, 105), picks.room(90, 90, 110)), (1, .5, 0))
        days = [d.strftime("%Y%m%d") for d in pd.bdate_range("2026-10-01", periods=30)]
        rows = [[d, 100, 101, 99, 100, 1] for d in days]
        run = lambda hi: len(picks.simulate({days[25]: [{"c": "A", "n": "가", "p": 100, "stop": 90, "s": 1, "hi": hi}]}, {"A": rows}, rows, days[25])["hold"])
        self.assertEqual((run(110), run(109)), (1, 0))

    def test_dip_day_needs_many_strong_stocks_down_together(self):
        import ojutam_picks as picks
        table = lambda low: pd.DataFrame({"s": [.9] * 10 + [.1] * 5, "price": 100., "ma200": 90., "rsi2": [2.] * low + [50.] * (10 - low) + [1.] * 5})
        self.assertEqual([picks.dip(table(n))["on"] for n in (0, 1, 2)], [False, False, True])
        self.assertEqual(picks.dip(table(2))["low"], 2)

    def test_dip_paper_sells_next_open_after_closing_above_ma5(self):
        import ojutam_picks as picks
        days = [d.strftime("%Y%m%d") for d in pd.bdate_range("2026-10-01", periods=40)]
        run = lambda price: picks.simulate({days[10]: [{"c": "A", "n": "가", "p": 90, "stop": 0, "s": 98}]}, {"A": [[d, p, p, p, p, 1] for d, p in zip(days, price)]}, [[d, 1, 1, 1, 1, 1] for d in days], days[10], dip=True)["done"][0]
        up = run([100] * 10 + [90, 90, 89, 99] + [100] * 26)
        self.assertEqual((up["from"], up["to"], up["why"]), (days[11], days[14], "5일선 위 마감"))
        self.assertEqual(run([100 - i for i in range(40)])["to"], days[21])  # 계속 내리면 10거래일 뒤

    def test_ma20_rule_waits_three_sessions(self):
        h = '{rule:"ma20",buy:100,stop:90,target:null,boughtAt:"2026-12-21T01:00:00Z"}'
        run = lambda expr: json.loads(subprocess.run(["node", "-e", f"const OH=require({json.dumps(str(HOLD_JS))});console.log(JSON.stringify({expr}))"], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
        three, four = '["20261221","20261222","20261223"]', '["20261221","20261222","20261223","20261224"]'
        self.assertEqual(run(f'[OH.verdict({h},95,98,{three}),OH.verdict({h},95,98,{four}),OH.verdict({h},99,98,{four}),OH.verdict({h},89,98,{three})]'), ["ok", "ma", "ok", "stop"])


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


class CoinHoldingTests(unittest.TestCase):
    def test_coin_prices_keep_decimals_and_currency_unit(self):
        out = run_node("[OH.won(63.3,'ukrw'),OH.won(389000,'ukrw'),OH.won(0.0251,'usdt'),OH.won(64500,false),OH.won(31.64,true)]")
        self.assertEqual(out, ["63.3원", "389,000원", "0.0251 USDT", "64,500원", "$31.64"])

    def test_agent_text_uses_each_holdings_own_currency(self):
        text = run_node("OH.agentText([{code:'KRW-ERA',name:'칼데라',buy:63.3,stop:57.4,target:67,cur:'ukrw'},{code:'JOEUSDT',name:'JOE',buy:0.0251,stop:0.0217,target:0.0302,cur:'usdt'}],'2026-12-16','ukrw')")
        self.assertIn("칼데라 KRW-ERA · 매수 63.3원 · 손절 57.4원 · 목표 67원", text)
        self.assertIn("JOE JOEUSDT · 매수 0.0251 USDT", text)


class AppNameTests(unittest.TestCase):
    def test_agent_text_title_names_the_app(self):
        coin = run_node("OH.agentText([{code:'A',name:'가',buy:1,stop:1,target:2}],'d','ukrw','오코탐')")
        stock = run_node("OH.agentText([{code:'A',name:'가',buy:1,stop:1,target:2}],'d',false)")
        self.assertTrue(coin.startswith("[오코탐 보유 d]"))
        self.assertTrue(stock.startswith("[오주탐 보유 d]"))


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
        self.assertIn('data-st="관찰"', html)
        self.assertIn(">관찰<", html)
        self.assertNotIn('oh-chip">진입 검토', html)

    def test_stock_list_shows_ten_cards_and_says_ten(self):
        data, best, row = self.fixture()
        rows = [dict(row, code=f"{i:06d}") for i in range(1, 13)]
        data["candidates"] = rows
        page = home.home_html(data, {"kospi": {"D": {"rows": [{"time": "2026-12-15", "close": 100}, {"time": "2026-12-16", "close": 101}]}}}, {"days": {}, "summary": {}}, "kr", {"A": "눌림"})
        self.assertIn("오늘 볼 10개", page)
        self.assertEqual(page.count('<details class="oh-card"'), 10)
        self.assertIn("10위와 같은 점수인 종목이 2개 더", page)

    def test_watch_list_hides_buy_words_and_drops_below_one_r(self):
        data, best, row = self.fixture()
        weak = dict(row, code="000099", name="앱클론", score=99, trade_plan={**row["trade_plan"], "rr1": 0.63, "status": "확인 대기"})
        data["candidates"] = [row, weak]
        page = home.home_html(data, {"kospi": {"D": {"rows": [{"time": "2026-12-15", "close": 100}, {"time": "2026-12-16", "close": 101}]}}}, {"days": {}, "summary": {}}, "kr", {"A": "눌림"})
        self.assertNotIn("앱클론", page.split('id="oh-today"', 1)[1].split('id="oh-tools"', 1)[0])
        self.assertIn("손익비 1:1에 못 미치는 1종목", page)
        self.assertIn('href="#oh-market"', page)
        self.assertLess(page.index('id="oh-market"'), page.index('id="oh-today"'))
        self.assertLess(page.index('id="oh-today"'), page.index('id="oh-tools"'))
        self.assertLess(page.index('id="oh-tools"'), page.index('id="oh-record"'))
        self.assertIn("관찰", page)

    def test_screen_hides_trial_score_and_shows_what_each_shape_did(self):
        data, best, row = self.fixture()
        page = home.home_html(data, {"kospi": {"D": {"rows": [{"time": "2026-12-15", "close": 100}, {"time": "2026-12-16", "close": 101}]}}}, {"days": {}, "summary": {}}, "kr", {"A": "눌림"})
        self.assertNotIn("실험", page)
        self.assertNotIn("data-home-list", page)
        self.assertIn("A형 과거, 10일 뒤 평균", page)
        self.assertIn("100번 중 43번 올랐어요", page)
        self.assertIn("모양마다 과거 성적", page)
        signals = {"days": {}}
        home.record(signals, "2026-12-16", best)
        self.assertIn("70", json.dumps(signals))  # 화면에서만 뺐고 기록은 이어 간다

    def test_scan_page_uses_the_same_shape_results_as_home(self):
        js = (Path(__file__).resolve().parents[1] / "outputs" / "ojutam" / "scan_v6.js").read_text(encoding="utf-8")
        self.assertNotIn("trial", js)
        shown = json.loads(re.search(r"const TYPE_PAST=(\{.*?\});", js).group(1))
        for market, past in home.TYPE_PAST.items():
            self.assertEqual(shown[market], {"base": past["base"], **{k: list(v) for k, v in past["types"].items()}})

    def test_page_carries_prices_for_holding_check_and_keeps_the_cat(self):
        data, best, row = self.fixture()
        page = home.home_html(data, {"kospi": {"D": {"rows": [{"time": "2026-12-15", "close": 100}, {"time": "2026-12-16", "close": 101}]}}}, {"days": {}, "summary": {}}, "kr", {"A": "눌림"})
        self.assertIn("data-prices=", page)
        self.assertIn('id="oh-hold"', page)
        self.assertIn('<img class="oh-cat"', page)
        self.assertIn("ojutamHoldingsKR", page)


class SkinTests(unittest.TestCase):
    def test_every_page_gets_the_same_skin_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("scan.html", "type_a.html", "history.html"):
                (Path(tmp) / name).write_text("<html><head></head><body></body></html>", encoding="utf-8")
            self.assertEqual([ojutam_skin.apply(Path(tmp)) for _ in range(2)], [3, 3])
            pages = [p.read_text(encoding="utf-8") for p in Path(tmp).glob("*.html")]
            self.assertEqual(len(set(pages)), 1)
            self.assertEqual(pages[0].count('id="ojutam-skin"'), 1)


class ReleaseFooterTests(unittest.TestCase):
    def test_oju_history_records_this_update_as_the_newest_revision(self):
        cfg = release_footer.HISTORY["oju"]
        newest = cfg["entries"][0]
        self.assertEqual(cfg["revision"], 16)
        self.assertEqual((newest[0], newest[1]), ("2026-12-30", "R16"))
        self.assertIn("판단 알림", newest[2])
        self.assertIn("R15", [e[1] for e in cfg["entries"]])
        self.assertIn("Revision 16", release_footer.block("oju"))

    def test_oco_history_records_the_main_screen_update(self):
        cfg = release_footer.HISTORY["oco"]
        self.assertEqual(cfg["revision"], 15)
        self.assertEqual(cfg["entries"][0][:2], ("2026-12-30", "R15"))
        self.assertIn("판단 알림", cfg["entries"][0][2])


flat = lambda closes: dict.fromkeys(closes, 100.0)


class MoneyVoteTests(unittest.TestCase):
    def rows(self, k_step, u_step, n=330):
        import datetime as dt
        days = [d for i in range(n * 2) if (d := dt.date(2025, 1, 1) + dt.timedelta(i)).weekday() < 5][:n]
        ds = [d.strftime("%Y%m%d") for d in days]
        return [[d, 0, 0, 0, 100 * k_step ** i, 0] for i, d in enumerate(ds)], {d: 100 * u_step ** i for i, d in enumerate(ds)}, {d: 1000.0 for d in ds}, ds

    def test_calm_market_keeps_full_stock_share_for_the_stronger_side(self):
        import ojutam_money as om
        for steps, side in (((1.0, 1.001), "us"), ((1.001, 1.0), "kospi")):
            index, spx, fx, ds = self.rows(*steps, n=420)
            w = om.plan(om.align(index, {"us": spx, "ndx": flat(spx)}, fx))
            last = w[max(w)]
            self.assertAlmostEqual(last[side], 0.6)
            self.assertAlmostEqual(last["cash"], 0)
            self.assertLess(max(w)[:6], ds[-1][:6])  # 끝나지 않은 달로는 정하지 않는다

    def test_wild_market_moves_stock_money_to_cash(self):
        import ojutam_money as om
        index, spx, fx, ds = self.rows(1.0, 1.001, n=420)
        spx = {d: v * (1.03 if i % 2 else 1) for i, (d, v) in enumerate(spx.items())}
        w = om.plan(om.align(index, {"us": spx, "ndx": flat(spx)}, fx))
        last = w[max(w)]
        self.assertLess(last["us"], 0.3)
        self.assertAlmostEqual(sum(last[k] for k in ("us", "ndx", "kospi", "gold", "bond", "cash")), 1)

    def test_ledger_buys_after_start_and_charges_cost(self):
        import ojutam_money as om
        w = {"20260130": {"us": .6, "ndx": 0, "kospi": 0, "gold": .2, "bond": .2, "cash": 0}}
        days = ["20260202", "20260203", "20260204"]
        flat = [[d, 0, 0, 0, 100.0] for d in days]
        up = [[d, 0, 0, 0, p] for d, p in zip(days, (50.0, 100.0, 110.0))]
        curve = om.ledger(w, {"us": up, "ndx": flat, "kospi": flat, "gold": flat, "bond": flat}, days, "20260202")
        self.assertEqual([c[0] for c in curve], days)
        self.assertAlmostEqual(curve[1][1], 1 - om.COST)  # 시작 전에 오른 것은 세지 않는다
        self.assertAlmostEqual(curve[2][1], 1 - om.COST + .06)

    def test_us_close_of_the_same_day_is_not_used(self):
        import ojutam_money as om
        rows = om.align([["20260105", 0, 0, 0, 50.0, 0]], {"us": {"20260102": 10.0, "20260105": 99.0}, "ndx": {"20260102": 5.0}}, {"20260105": 2.0})
        self.assertEqual(rows, [["20260105", 50.0, 20.0, 10.0]])

    def test_block_shows_split_and_warning(self):
        import ojutam_money as om
        text = om.money_block({"date": "20261130", "swing": 39.0, "parts": {"us": 11, "ndx": 6, "kospi": 6, "gold": 20, "bond": 20, "cash": 37}, "ret": 0, "votes": [{"m": m, "win": "us" if m < 9 else "ndx" if m < 12 else "kospi"} for m in (3, 6, 9, 12)]})
        self.assertIn("11% · 110만 원", text)
        self.assertIn("코스피 1표 · 미국 S&P500 2표 · 나스닥100 1표", text)
        self.assertIn("보장하지 않아요", text)
        self.assertEqual(text.count("<output"), 6)
        self.assertIn("얼마나 들고 있으면 이득이었나", text)
        self.assertIn("약속은 아니에요", text)

    def test_nasdaq_wins_when_it_rises_most(self):
        import ojutam_money as om
        index, spx, fx, ds = self.rows(1.0, 1.0005, n=420)
        w = om.plan(om.align(index, {"us": spx, "ndx": {d: 100 * 1.001 ** i for i, d in enumerate(ds)}}, fx))
        self.assertAlmostEqual(w[max(w)]["ndx"], 0.6)

    def test_together_moves_a_fifth_only_while_the_dip_book_moves(self):
        import ojutam_money as om
        days = ["a", "b", "c", "d"]
        got = om.together(list(zip(days, (1.0, 1.1, 1.1, 1.1))), list(zip(days, (100, 100, 110, 110))))
        cost = om.DIP * om.COST / 2
        self.assertAlmostEqual(got, 1.1 * (1 + .1 * om.DIP - cost) * (1 - cost))


class UsPageTests(unittest.TestCase):
    def test_trend_says_above_or_below_the_200_day_line(self):
        import ojutam_filter_ui as ui
        frame = lambda last: {"us100": {"D": {"rows": [{"close": 100}] * 219 + [{"close": last}]}}}
        up, down = ui.trend(frame(120))["us100"], ui.trend(frame(80))["us100"]
        for words in ("오르는 흐름", "19.9% 위예요", 'class="green on"'):
            self.assertIn(words, up)
        for words in ("서두르지 않는 자리", "아래예요", 'class="yellow on"'):
            self.assertIn(words, down)
        self.assertEqual(ui.trend({}), {})

    def test_chart_goes_first_and_running_twice_changes_nothing(self):
        import ojutam_filter_ui as ui
        page = '<main><p>x</p><section class="cockpit oh-chart"><article><h2>a</h2><div class="sub">b</div><section class="index-chart"><div id="us100Chart"></div></section><section class="index-chart"><div id="dxyChart"></div></section><p class="sub market-help">h</p></article></section></main>'
        once = ui.chart_first(page, {"us100": "마크"})
        self.assertLess(once.index("us100Chart"), once.index("<p>x</p>"))
        self.assertEqual(once.count("마크"), 1)
        self.assertEqual(ui.chart_first(once, {"us100": "마크"}).count("마크"), 1)

    def test_kr_lights_show_lamp_and_levels_and_wrap_the_chart(self):
        import ojutam_filter_ui as ui
        light = {"KOSPI": {"code": "NORMAL", "color": "green", "box": {"bottom": 1000, "top": 2000, "pos": .1}}, "KOSDAQ": {"code": "NONE", "color": "yellow", "box": None}}
        got = ui.lights({"light": light})
        for words in ("코스피 신호등", 'class="green on"', "1,150 아래", "1,700 위", "left:10%"):
            self.assertIn(words, got["kospi"])
        self.assertIn("판단 보류", got["kosdaq"])
        self.assertNotIn("gd-bar", got["kosdaq"])
        page = '<main><section class="cockpit oh-chart"><section class="index-chart"><div id="kospiChart"></div></section><section class="index-chart"><div id="kosdaqChart"></div></section><p class="sub market-help">h</p></section></main>'
        once = ui.chart_first(page, got)
        self.assertEqual(once.count("<div"), once.count("</div>"))
        self.assertEqual(ui.chart_first(once, got), once)

    def test_chart_lines_follow_the_light_box_from_4h_to_weekly(self):
        import ojutam_filter_ui as ui
        old = {"high": 9, "center": 5, "low": 1}
        frames = {"kospi": {t: {"rows": [], "levels": old} for t in ("15", "60", "240", "D", "W")}}
        light = {"KOSPI": {"box": {"bottom": 1000, "top": 1200, "pos": .5}}, "KOSDAQ": {"box": None}}
        got = ui.box_levels(frames, {"light": light})["kospi"]
        for t in ("240", "D", "W"):
            self.assertEqual(got[t]["levels"], {"high": 1200, "center": 1100, "low": 1000})
        self.assertEqual(got["15"]["levels"], old)
        self.assertEqual(got["60"]["levels"], old)

    def test_calculator_warns_when_a_market_is_red(self):
        import ojutam_filter_ui as ui
        light = {"KOSPI": {"color": "green"}, "KOSDAQ": {"color": "red"}}
        self.assertIn('data-warn="코스닥 신호등이 빨간불', ui.calc_block(False, light))
        self.assertIn('data-warn=""', ui.calc_block(True))
        self.assertEqual(ui.calc_button("a", "1", "", "5", "연습용"), "")

    def test_us_block_shows_share_and_works_without_money(self):
        import ojutam_filter_ui as ui
        text = ui.us_block({"parts": {"us": 11, "ndx": 5}})
        self.assertIn("미국 몫 16%", text)
        self.assertIn("나스닥100에 50만 원", text)
        self.assertNotIn("미국 몫", ui.us_block(None))


UPBIT_ROW = {"종목명": "칼데라", "코드": "KRW-ERA", "점수": 5.5, "위치분류": "매수존·확인대기", "실전진입판정": "관망", "현재가": 63.3,
             "24시간등락률_pct": 5.32, "손절가": 57.4, "일차익절_35pct": 67.0, "1차익절손익비": 1.74, "진입구간하단": 59.2, "진입구간상단": 62.59,
             "흐름근거": "매수존 내부 — 지지 캔들 확인 전 선매수 금지", "진입금지사유": "완성 일봉 종가 대비 +5.3% 급등 — 추격 금지 / 양봉 전환 미확인", "데이터기준일": "2026-12-14"}
BINANCE_ROW = {"market": "ZROUSDT", "type": "E", "stage": "E2", "score": 10.0, "action": "조건부 진입", "price": 0.609, "entry": [0.601, 0.642],
               "stop": 0.577, "targets": [0.792], "rr": 3.83, "reason": "눌림 후 재진입", "spark": [0.6, 0.61, 0.609]}


class OcoHomeTests(unittest.TestCase):
    def test_upbit_row_is_normalised_with_status_unit_and_tradingview_symbol(self):
        r = oco_home.from_upbit(UPBIT_ROW)
        self.assertEqual((r["code"], r["name"], r["cur"], r["tv"]), ("KRW-ERA", "칼데라", "ukrw", "UPBIT:ERAKRW"))
        self.assertEqual(r["st"], "추격 금지")
        self.assertEqual((r["stop"], r["t1"]), (57.4, 67.0))

    def test_binance_row_is_normalised(self):
        r = oco_home.from_binance(BINANCE_ROW)
        self.assertEqual((r["code"], r["name"], r["cur"], r["tv"], r["st"]), ("ZROUSDT", "ZRO", "usdt", "BINANCE:ZROUSDT", "진입 검토"))

    def test_top_ten_is_deterministic_and_counts_ties_with_last_place(self):
        rows = [dict(oco_home.from_binance(BINANCE_ROW), code=f"C{i:02d}", name=f"C{i}", rr=float(i)) for i in range(14)]
        top, more = oco_home.top_list(rows)
        self.assertEqual(len(top), 10)
        self.assertEqual(more, 4)
        self.assertEqual([r["code"] for r in top], [r["code"] for r in oco_home.top_list(list(reversed(rows)))[0]])

    def test_coin_block_title_and_tie_note_say_ten(self):
        rows = [dict(oco_home.from_binance(BINANCE_ROW), code=f"C{i:02d}", name=f"C{i}") for i in range(14)]
        block = oco_home.block([oco_home.from_upbit(UPBIT_ROW)], rows, "2026-12-16")
        self.assertIn("오늘 볼 코인 10개", block)
        self.assertIn("10위와 같은 점수인 코인이 4개 더", block)
        self.assertNotIn("오늘 볼 코인 5개", block)

    def test_card_opens_and_offers_buy_with_currency(self):
        html = oco_home.card(oco_home.from_upbit(UPBIT_ROW))
        self.assertTrue(html.startswith("<details"))
        self.assertIn('data-buy="KRW-ERA"', html)
        self.assertIn('data-cur="ukrw"', html)
        self.assertLess(html.index("</summary>"), html.index("buy"))

    def test_block_lists_both_exchanges_and_hold_area_and_is_placed_once(self):
        block = oco_home.block([oco_home.from_upbit(UPBIT_ROW)], [oco_home.from_binance(BINANCE_ROW)], "2026-12-16")
        self.assertIn('id="ocStage"', block)
        for part in ('id="oh-hold"', 'data-hold-key="ojutamHoldingsCoin"', "UPBIT:ERAKRW", "BINANCE:ZROUSDT", "오늘 볼 코인"):
            self.assertIn(part, block)
        base = '<body><nav class="nav"></nav><main class="content-grid"><p>본문</p></main></body>'
        once = oco_home.place(base, block)
        twice = oco_home.place(once, block)
        self.assertEqual(once.count('id="oh-hold"'), 1)
        self.assertEqual(twice.count('id="oh-hold"'), 1)
        self.assertLess(once.index('id="oh-hold"'), once.index('<main class="content-grid">'))


if __name__ == "__main__":
    unittest.main()
