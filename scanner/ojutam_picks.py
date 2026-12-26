"""오주탐 거름망: 시장 신호등 → 튼튼한 종목 → 자기 지지선 도착 → 반전 확인 → 1:1 자리. 그리고 같은 규칙의 모의 매매 장부.

실제 주문은 하지 않는다. 장부에는 날마다 고른 종목만 적고, 성적은 그때그때 일봉으로 처음부터 다시 계산한다.
결과: outputs/ojutam/picks.json (화면용), history/ojutam_paper.json (고른 기록)
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

import krx_close

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "ojutam"
PAPER = ROOT / "history" / "ojutam_paper.json"
KST = timezone(timedelta(hours=9))
STRONG = 0.70        # 튼튼함 상위 30%
SLOTS = 10           # 모의 매매는 돈을 10칸으로 나눈다
START_MONEY = 10_000_000
FEE = 0.0015         # 한 번 사거나 팔 때 드는 비용(수수료·세금·미끄러짐)
MA = 20              # 이 평균선 아래로 마감하면 다음 날 시가에 판다
GRACE = 3            # 산 날을 1일째로 셀 때, 3일째까지는 손절가만 본다
MAX_HOLD = 60
ROOM = 1.0           # 1:1 자리: 전고점까지 남은 폭이 손절까지 잃을 폭보다 작으면 사지 않는다
HIGH_DAYS = 60       # 전고점 = 최근 60거래일 최고가
# 급락 되돌림: 튼튼하고 200일선 위인 종목이 같은 날 한꺼번에 눌리면 사고, 5일선 위로 마감하면 다음 날 시가에 판다
DIP_RSI = 5          # RSI(2)가 이보다 낮으면 눌린 종목
DIP_SHARE = 0.20     # 눌린 종목이 이 비율을 넘는 날에만 산다
DIP_MA = 5
DIP_HOLD = 10
DIP_FEE = 0.0025     # 급락한 다음 날 아침이라 비용을 더 크게 잡는다


def room(price: float, stop: float, high: float) -> float:
    """먹을 폭 ÷ 잃을 폭. 1이면 1:1."""
    return (high - price) / (price - stop) if price > stop else 0.0


def fetch_bars(symbol: str, start: str, end: str) -> list:
    for attempt in range(3):
        try:
            res = requests.get("https://api.finance.naver.com/siseJson.naver", timeout=30, headers={"User-Agent": "Mozilla/5.0"},
                               params={"symbol": symbol, "requestType": 1, "startTime": start, "endTime": end, "timeframe": "day"})
            res.raise_for_status()
            rows = re.findall(r'\["(\d{8})", ([\d.]+), ([\d.]+), ([\d.]+), ([\d.]+), ([\d.]+)', res.text)
            return [[d, *map(float, r)] for d, *r in rows if float(r[0]) > 0 and float(r[1]) > 0 and float(r[2]) > 0]
        except requests.RequestException:
            time.sleep(1 + attempt)
    return []


def factors(bars: list, last: str) -> dict | None:
    """튼튼함 재료. 거래가 적거나, 1년 치가 없거나, 최근 1년에 하루 32% 넘게 튄 종목은 뺀다."""
    if len(bars) < 200 or bars[-1][0] != last:
        return None
    f = pd.DataFrame(bars[-251:], columns=["d", "o", "h", "l", "c", "v"])
    c, r = f.c, f.c.pct_change()
    if (f.c * f.v).tail(20).median() < 3e9 or c.iloc[-1] < 1000 or r.tail(250).abs().max() > .32 or f.v.iloc[-1] <= 0:
        return None
    move = c.diff()
    gain, loss = (m.ewm(alpha=.5, min_periods=2).mean().iloc[-1] for m in (move.clip(lower=0), -move.clip(upper=0)))
    return {"rsi2": 100 * gain / (gain + loss) if gain + loss else 50, "ma5": c.tail(DIP_MA).mean(), "ma200": c.tail(200).mean(), "up": c.iloc[-6] / c.iloc[-126] - 1, "calm": -r.tail(60).std(), "price": c.iloc[-1], "chg": r.iloc[-1] * 100, "ma": c.tail(MA).mean()}


def strength(table: pd.DataFrame) -> pd.Series:
    """6개월 상승 순위 + 덜 출렁이는 순위. 1에 가까울수록 튼튼하다."""
    return (table.up.rank(pct=True) + table.calm.rank(pct=True)).rank(pct=True)


def dip(table: pd.DataFrame) -> dict:
    """튼튼하고 200일선 위인 종목 가운데 몇 %가 한꺼번에 눌렸는지."""
    pool = table[(table.s >= STRONG) & (table.price > table.ma200)]
    low = pool[pool.rsi2 < DIP_RSI].sort_values("rsi2")
    share = len(low) / len(pool) if len(pool) else 0
    return {"pool": len(pool), "low": len(low), "share": share, "on": share >= DIP_SHARE, "codes": list(low.index)}


def simulate(signals: dict, bars: dict, index: list, start: str, dip: bool = False) -> dict:
    """고른 다음 날 시가에 사고, 손절가에 닿으면 그날, 20일선 아래로 마감하면 다음 날 시가에 판다.
    dip이면 손절가 없이 5일선 위로 마감한 다음 날 시가에 판다."""
    MA, GRACE, MAX_HOLD, FEE = (DIP_MA, 0, DIP_HOLD, DIP_FEE) if dip else (globals()[k] for k in ("MA", "GRACE", "MAX_HOLD", "FEE"))
    days = [r[0] for r in index if r[0] >= start]
    at = {c: {r[0]: r for r in b} for c, b in bars.items()}
    ma = {c: dict(zip((r[0] for r in b), pd.Series([r[4] for r in b]).rolling(MA).mean())) for c, b in bars.items()}
    cash, pos, done, curve = float(START_MONEY), {}, [], []

    def sell(code, price, day, why):
        nonlocal cash
        p = pos.pop(code)
        cash += p["qty"] * price * (1 - FEE)
        done.append({"code": code, "name": p["name"], "buy": p["buy"], "sell": price, "from": p["day"], "to": day, "why": why,
                     "ret": (price * (1 - FEE) / (p["buy"] * (1 + FEE)) - 1) * 100})

    for n, day in enumerate(days):
        for code, p in list(pos.items()):  # 어제 마감 때 팔기로 한 것
            row = at[code].get(day)
            if row and p["exit"]:
                sell(code, row[1], day, p["exit"])
        if n:
            equity = cash + sum(p["qty"] * p["last"] for p in pos.values())
            for s in sorted(signals.get(days[n - 1], []), key=lambda s: -s["s"]):
                row, prev = at.get(s["c"], {}).get(day), at.get(s["c"], {}).get(days[n - 1])
                if s["c"] in pos or len(pos) >= SLOTS or not row or not prev:
                    continue
                stop = s["stop"] * prev[4] / s["p"]  # 액면분할로 과거 가격이 바뀌어도 비율은 그대로다
                money = min(cash, equity / SLOTS)
                if stop >= row[1] or money <= 0:
                    continue
                if "hi" in s and room(row[1], stop, s["hi"] * prev[4] / s["p"]) < ROOM:  # 아침 시가가 높게 떠서 자리가 나빠지면 사지 않는다
                    continue
                cash -= money
                pos[s["c"]] = {"name": s["n"], "buy": row[1], "qty": money / (row[1] * (1 + FEE)), "stop": stop, "day": day, "held": 0, "last": row[1], "exit": ""}
        for code, p in list(pos.items()):
            row = at[code].get(day)
            if not row:
                continue
            p["held"] += 1
            if row[3] <= p["stop"]:
                sell(code, min(row[1], p["stop"]), day, "손절가")
                continue
            p["last"] = row[4]
            if p["held"] > GRACE and (row[4] > ma[code][day] if dip else row[4] < ma[code][day]):
                p["exit"] = "5일선 위 마감" if dip else "20일선 아래 마감"
            elif p["held"] >= MAX_HOLD:
                p["exit"] = f"{MAX_HOLD}일 지남"
        curve.append([day, cash + sum(p["qty"] * p["last"] for p in pos.values())])
    base = next((r[4] for r in index if r[0] == days[0]), None) if days else None
    money = curve[-1][1] if curve else START_MONEY
    return {"start": start, "days": max(0, len(days) - 1), "money": money, "ret": (money / START_MONEY - 1) * 100,
            "kospi": (index[-1][4] / base - 1) * 100 if base else 0, "trades": len(done), "wins": sum(d["ret"] > 0 for d in done), "done": done[-20:],
            "hold": [{"code": c, **{k: p[k] for k in ("name", "buy", "stop", "day", "last", "exit")}} for c, p in pos.items()], "curve": curve}


def vote(start: str, end: str, dip: list | None = None) -> dict | None:
    """이번 달 돈 나누기. 해외 자료를 못 받아도 거름망은 그대로 나오게 한다."""
    import ojutam_money
    try:
        begin = (datetime.strptime(start, "%Y%m%d") - timedelta(days=620)).strftime("%Y%m%d")
        index = [r for r in fetch_bars("KOSPI", begin, end) if r[0] <= end]
        funds = {k: [r for r in fetch_bars(code, start, end) if r[0] <= end] for k, (code, _) in ojutam_money.FUNDS.items()}
        funds = {k: krx_close.regular({code: funds[k]}, {})[code] for k, (code, _) in ojutam_money.FUNDS.items()}
        return ojutam_money.money(index, *ojutam_money.fetch_us(begin, end), funds, start, dip)
    except Exception as e:
        print("OJUTAM money skipped:", e)
        return None


def build() -> None:
    from ojutam_krx_source import EXCLUDE_PATTERN, fetch_listing_any

    now = datetime.now(KST)
    start, end = (now - timedelta(days=1100)).strftime("%Y%m%d"), now.strftime("%Y%m%d")
    closed = lambda b: [r for r in b if r[0] < end or now.hour >= 16]
    index = {m: closed(fetch_bars(m, start, end)) for m in ("KOSPI", "KOSDAQ")}
    if min(map(len, index.values())) < 400:
        raise RuntimeError("지수 일봉을 받지 못했습니다")
    last = index["KOSPI"][-1][0]
    snap, _ = fetch_listing_any()
    market = dict(zip(snap.Code, snap.Market))
    snap = snap[~snap.Name.str.contains(EXCLUDE_PATTERN)].sort_values("Amount", ascending=False)
    snap = snap[snap.Amount >= 5e8]  # 하루만 거래가 준 종목까지 넉넉히 받고, 20일 중앙값 30억은 아래에서 거른다
    paper = json.loads(PAPER.read_text(encoding="utf-8")) if PAPER.exists() else {"start": last, "signals": {}}
    paper.setdefault("dip", {"start": last, "signals": {}})
    traded = {s["c"] for book in (paper, paper["dip"]) for v in book["signals"].values() for s in v}
    codes = list(dict.fromkeys([*snap.Code, *traded]))
    with ThreadPoolExecutor(12) as pool:
        bars = dict(zip(codes, map(closed, pool.map(lambda c: fetch_bars(c, start, end), codes))))
    empty = sum(not b for b in bars.values())
    if empty > len(codes) * .1:
        raise RuntimeError(f"일봉을 못 받은 종목이 너무 많습니다: {empty}/{len(codes)}")
    bars = krx_close.regular(bars, market)
    info = snap.set_index("Code")[["Name", "Market"]].to_dict("index")
    table = pd.DataFrame({c: f for c in snap.Code if (f := factors(bars[c], last))}).T.astype(float)
    table["s"] = strength(table)
    strong = table[table.s >= STRONG]
    run = subprocess.run(["node", str(Path(__file__).parent / "guide" / "oju_support.mjs")], capture_output=True, text=True, encoding="utf-8", check=True,
                         input=json.dumps({"index": index, "stocks": {c: bars[c] for c in strong.index}}))
    found = json.loads(run.stdout)
    light = found["light"]

    def item(code, z):
        row = table.loc[code]
        high = max(r[2] for r in bars[code][-HIGH_DAYS:])
        return {"c": code, "n": info[code]["Name"], "m": info[code]["Market"], "p": row.price, "chg": row.chg, "ma": row.ma, "s": round(row.s, 3), **z,
                "hi": high, "rr": round(room(row.price, z["stop"], high), 3) if z.get("stop") else 0, "bars": [r[:5] for r in bars[code][-60:]]}

    open_ = lambda c: light[info[c]["Market"]]["color"] != "red"
    ranked = lambda d: sorted((item(c, z) for c, z in d.items()), key=lambda x: -x["s"])
    ready = [x for x in ranked(found["hits"]) if open_(x["c"]) and x["stop"] < x["p"]]
    picks = [x for x in ready if x["rr"] >= ROOM]
    paper["signals"][last] = [{k: x[k] for k in ("c", "n", "p", "stop", "s", "hi")} for x in picks]
    result = simulate(paper["signals"], {c: bars[c] for c in traded | {x["c"] for x in picks}}, index["KOSPI"], paper["start"])
    fall = dip(table)
    row = lambda c: {"c": c, "n": info[c]["Name"], "p": table.price[c], "chg": round(table.chg[c], 2), "rsi": round(table.rsi2[c], 1), "ma5": round(table.ma5[c], 1), "stop": 0, "s": round(100 - table.rsi2[c], 2)}
    fall["list"] = [row(c) for c in fall.pop("codes")[:SLOTS]] if fall["on"] else []
    paper["dip"]["signals"].pop(last, None)
    if fall["on"]:
        paper["dip"]["signals"][last] = [{k: x[k] for k in ("c", "n", "p", "stop", "s")} for x in fall["list"]]
    fall["paper"] = simulate(paper["dip"]["signals"], {c: bars[c] for c in traded | {x["c"] for x in fall["list"]}}, index["KOSPI"], paper["dip"]["start"], dip=True)
    PAPER.write_text(json.dumps(paper, ensure_ascii=False, indent=1), encoding="utf-8")
    out = {"date": f"{last[:4]}-{last[4:6]}-{last[6:]}", "light": light, "picks": picks, "tight": [{k: x[k] for k in ("c", "n", "p", "stop", "hi", "rr")} for x in ready if x["rr"] < ROOM], "wait": [x for x in ranked(found["wait"]) if open_(x["c"])],
           "steps": [len(table), len(strong), len(found["hits"]) + len(found["wait"]), len(ready), len(picks)], "paper": result, "dip": fall, "money": vote(paper["start"], last, fall["paper"]["curve"]),
           "days": [r[0] for r in index["KOSPI"][-90:]], "prices": {c: {"n": info[c]["Name"], "p": r.price, "m": round(r.ma, 1)} for c, r in table.iterrows()}}
    (OUT / "picks.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("OJUTAM picks", out["date"], out["steps"], [x["n"] for x in picks], {m: v["color"] for m, v in light.items()}, f"빈 종목 {empty}")


if __name__ == "__main__":
    build()
