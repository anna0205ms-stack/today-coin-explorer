"""돈 나누기: 주식 60, 금 20, 미국 국채 20에서 시작해 한 달에 한 번만 다시 맞춘다.

주식 60은 최근 3·6·9·12개월 동안 코스피, 미국 S&P500, 나스닥100(둘 다 원화) 중 가장 센 하나에 한 표씩 줘서 나누고,
그 묶음이 최근 60거래일 동안 연 15%보다 크게 흔들렸으면 그만큼 줄여 현금으로 둔다.
성적(PAST)은 research/us-test/final3.py에서 계산한 값(2005~2026, 세금 전, 주식 배당 제외, 현금은 3개월 금리에서 0.2%p 뺀 이자)이다.
"""
from __future__ import annotations

import html
import json
import statistics
import time
from bisect import bisect_left, bisect_right
from pathlib import Path

import requests

RACE = ("kospi", "us", "ndx")  # 주식 자리를 놓고 겨루는 셋
US_INDEX = {"us": ".INX", "ndx": ".NDX"}
LOOKBACK = {3: 61, 6: 123, 9: 184, 12: 246}  # 개월: 거래일
COST = 0.002  # 옮긴 금액에 대한 비용
STOCK, GOLD, BOND = 0.6, 0.2, 0.2
DIP = 0.2  # 급락 되돌림이 종목을 들고 있는 날에는 전체 돈의 이만큼을 그쪽에 둔다
CALM, CALM_DAYS = 0.15, 60  # 주식 묶음이 1년에 이만큼 넘게 흔들리면 줄인다
FUNDS = {"us": ("360750", "미국 S&P500"), "ndx": ("133690", "미국 나스닥100"), "kospi": ("069500", "코스피200"), "gold": ("411060", "금"), "bond": ("305080", "미국 국채"), "cash": ("357870", "CD금리")}  # 모의 장부가 값을 가져오는 상장 상품
CRASH = 83  # 나스닥100이 2000~2002년에 빠진 폭(달러)
PAST = {"이 나누기": (9.6, -18, 0), "나스닥100만": (22.3, -32, 1), "미국 S&P500만": (7.9, -32, 11), "코스피만": (5.9, -55, 25)}  # 몇 배, 가장 크게 빠진 폭, 3년 들고 손해 볼 확률

# 아무 날에나 시작해서 들고 있었을 때 이득이었던 비율(%). 돈 나누기와 코스피, 2005~2026년 일별, 세금 전. PAST와 같은 계산이다.
HOLD = (("1개월", 64, 57), ("6개월", 82, 60), ("1년", 91, 64), ("2년", 98, 67), ("3년", 100, 75))


def get(url: str, **params) -> list:
    for attempt in range(3):
        try:
            res = requests.get(url, params=params, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            res.raise_for_status()
            return res.json()
        except (requests.RequestException, ValueError):
            time.sleep(1 + attempt)
    raise RuntimeError(f"자료를 받지 못했습니다: {url}")


def fetch_us(start: str, end: str) -> tuple[dict, dict]:
    """미국 지수 종가 {us: {YYYYMMDD: 값}, ndx: {...}}와 원/달러 환율."""
    closes = {k: {r["localDate"]: float(r["closePrice"]) for r in get(f"https://api.stock.naver.com/chart/foreign/index/{code}/day", startDateTime=start + "0000", endDateTime=end + "0000")} for k, code in US_INDEX.items()}
    fx: dict = {}
    for page in range(1, 40):
        rows = get("https://api.stock.naver.com/marketindex/exchange/FX_USDKRW/prices", page=page, pageSize=60)
        fx |= {r["localTradedAt"][:10].replace("-", ""): float(r["closePrice"].replace(",", "")) for r in rows}
        if not rows or min(fx) <= start:
            break
    return closes, fx


def align(index: list, closes: dict, fx: dict) -> list:
    """한국 거래일마다 [날짜, 코스피, S&P500 원화, 나스닥100 원화]. 미국 종가는 한국 장이 끝났을 때 이미 나와 있던 전날 것까지만 쓴다."""
    days, fx_days, out = {k: sorted(closes[k]) for k in US_INDEX}, sorted(fx), []
    for row in index:
        at, j = {k: bisect_left(d, row[0]) for k, d in days.items()}, bisect_right(fx_days, row[0])
        if j and all(at.values()):
            out.append([row[0], row[4], *(closes[k][days[k][at[k] - 1]] * fx[fx_days[j - 1]] for k in US_INDEX)])
    return out


def vote_at(rows: list, i: int) -> list | None:
    """기간마다 가장 많이 오른 하나가 한 표를 받는다."""
    if i < max(LOOKBACK.values()):
        return None
    out = []
    for month, n in LOOKBACK.items():
        ret = {k: (rows[i][c] / rows[i - n][c] - 1) * 100 for c, k in enumerate(RACE, 1)}
        out.append({"m": month, **{k: round(v, 1) for k, v in ret.items()}, "win": max(ret, key=ret.get)})
    return out


def plan(rows: list) -> dict:
    """마지막으로 끝난 달까지의 월말별 비중. {날짜: {kospi, us, ndx, gold, bond, cash, votes, scale}}"""
    ends = {i for i in range(len(rows) - 1) if rows[i][0][:6] != rows[i + 1][0][:6]}
    out, daily, split, pending = {}, [], None, None
    for i in range(1, len(rows)):
        if split:
            daily.append(sum(split[k] * (rows[i][c] / rows[i - 1][c] - 1) for c, k in enumerate(RACE, 1)))
        if pending:  # 월말에 정하고 다음 거래일 종가에 옮긴다
            split, pending = pending, None
        if i in ends and (votes := vote_at(rows, i)):
            pending = {k: sum(v["win"] == k for v in votes) / len(votes) for k in RACE}
            if len(daily) < CALM_DAYS:
                continue
            swing = statistics.stdev(daily[-CALM_DAYS:]) * 246 ** .5
            scale = min(1.0, CALM / swing) if swing else 1.0
            stock = STOCK * scale
            out[rows[i][0]] = {**{k: stock * pending[k] for k in RACE}, "gold": GOLD, "bond": BOND, "cash": STOCK - stock, "votes": votes, "scale": scale, "swing": swing * 100}
    return out


def ledger(weights: dict, funds: dict, days: list, start: str) -> list:
    """start 다음 거래일 종가에 처음 사고, 달이 바뀌면 첫 거래일 종가에 다시 맞춘다. [[날짜, 1에서 시작한 돈]]"""
    held, cash, total, used, curve = {}, 1.0, 1.0, None, [[start, 1.0]]
    price = {k: dict((r[0], r[4]) for r in b) for k, b in funds.items()}
    last: dict = {}
    for day in days:
        now = {k: price[k].get(day, last.get(k)) for k in price}
        if day > start and all(now.values()):
            total = cash + sum(q * now[k] for k, q in held.items())
            key = max((d for d in weights if d < day), default=None)
            if key and key != used:
                target = {k: total * weights[key][k] for k in now}
                fee = COST * sum(abs(target[k] - held.get(k, 0) * now[k]) for k in now)
                held, used = {k: target[k] / now[k] for k in now}, key
                cash = total - sum(target.values()) - fee
                total -= fee
            curve.append([day, total])
        last = {k: v for k, v in now.items() if v}
    return curve


def together(curve: list, dip: list) -> float:
    """돈 나누기에 급락 되돌림을 얹은 돈(1에서 시작). 급락 장부가 움직인 날만 DIP만큼 섞고, 옮길 때마다 비용을 뺀다."""
    book, total, was = dict(dip), 1.0, False
    for (before, a), (day, b) in zip(curve, curve[1:]):
        move = book[day] / book[before] - 1 if day in book and before in book else 0.0
        on = move != 0
        total *= 1 + (b / a - 1) * (1 - DIP * on) + DIP * move - (DIP * COST / 2 if on != was else 0)
        was = on
    return total


def money(index: list, closes: dict, fx: dict, funds: dict, start: str, dip: list | None = None) -> dict:
    rows = align(index, closes, fx)
    weights = plan(rows)
    if not weights:
        raise RuntimeError("비중을 정할 자료가 모자랍니다")
    curve = ledger(weights, funds, [r[0] for r in rows], start)
    last = max(weights)
    parts = {k: round(weights[last][k] * 100) for k in (*RACE, "gold", "bond")}
    return {"date": last, "votes": weights[last]["votes"], "swing": round(weights[last]["swing"], 1), "parts": {**parts, "cash": 100 - sum(parts.values())}, "ret": (curve[-1][1] - 1) * 100, "both": (together(curve, dip or []) - 1) * 100, "curve": curve[-250:]}


CSS = """<style>.om{padding:18px;border:2px solid var(--sun);border-radius:18px;background:var(--card);margin-bottom:18px}.om h2{margin:0}.om p{margin:6px 0;font-size:14px;line-height:1.6;color:var(--mute)}.om b{color:var(--ink)}
.om-list{display:grid;gap:7px;margin:14px 0}.om-list div{display:grid;grid-template-columns:96px 1fr 128px;gap:8px;align-items:center;font-size:14px;font-weight:700}.om-list i{display:block;height:16px;border-radius:6px;min-width:3px}.om-list span:last-child{text-align:right;white-space:nowrap}
.om table{width:100%;border-collapse:collapse;font-size:13.5px;margin:10px 0}.om td,.om th{padding:6px 4px;border-top:1px solid var(--line);text-align:right}.om td:first-child,.om th:first-child{text-align:left}.om .om-warn{color:var(--ink)}
.om-hold{margin-top:18px;padding-top:16px;border-top:2px dashed var(--line)}.om-hold h3{margin:0;font-size:17px}.om-hold em{white-space:nowrap;font-style:normal;font-weight:800;color:#4df5ae;margin-left:4px}.om-hold em::before{content:"";display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:4px;background:#4df5ae}.om-hold em.k{color:#a9bdb4}.om-hold em.k::before{background:#6f877c}.om-hold div{display:grid;grid-template-columns:52px 1fr;gap:3px 8px;align-items:center;margin-top:10px;font-size:14px}.om-hold div b{grid-row:span 2}.om-hold div span{display:flex;align-items:center;gap:8px;font-weight:800}.om-hold div i{display:block;height:14px;border-radius:5px;background:#4df5ae}.om-hold div .k{color:#a9bdb4;font-size:12.5px}.om-hold div .k i{height:8px;background:#6f877c}
.om-calc{margin:14px 0;padding:12px 14px;border:1.5px solid var(--line);border-radius:14px}.om-calc summary{cursor:pointer;font-weight:800;min-height:32px;line-height:32px}.om-calc label{display:grid;grid-template-columns:96px minmax(0,1fr) 128px;gap:8px;align-items:center;margin-top:8px;font-size:14px;font-weight:700}.om-calc input{width:100%;box-sizing:border-box;min-height:42px;padding:0 10px;border:1.5px solid var(--line);border-radius:10px;background:transparent;color:var(--ink);font:700 16px inherit;font-family:inherit}.om-calc output{text-align:right}@media(max-width:760px){.om-calc label{grid-template-columns:82px minmax(0,1fr) 104px;gap:6px;font-size:13px}.om-calc input{padding:0 8px;appearance:textfield;-moz-appearance:textfield}.om-calc input::-webkit-inner-spin-button{display:none}}</style>"""
JS = "<script>" + (Path(__file__).parent / "ojutam_money.js").read_text(encoding="utf-8") + "</script>"
LOOK = {"us": ("미국 S&P500", "#8fb8ff"), "ndx": ("나스닥100", "#66cbff"), "kospi": ("코스피", "#4df5ae"), "gold": ("금", "#ffd23f"), "bond": ("미국 국채", "#d9a7ff"), "cash": ("현금", "#a9bdb4")}


def hold_block() -> str:
    """얼마나 오래 들고 있어야 이득이었는지."""
    rows = "".join(f'<div><b>{n}</b><span><i style="width:{a * .8:.0f}%"></i>{a}%</span><span class="k"><i style="width:{b * .8:.0f}%"></i>{b}%</span></div>' for n, a, b in HOLD)
    return f'''<div class="om-hold"><h3>얼마나 들고 있으면 이득이었나</h3><p>아무 날에나 시작했을 때 이득으로 끝난 비율이에요. <em>돈 나누기</em> <em class="k">코스피</em></p>{rows}<p class="om-warn"><b>한 달만 보면 세 번에 한 번은 손해였어요. 3년을 채운 경우는 모두 이득이었고</b>, 가장 나쁜 때가 +1%였어요. 코스피는 3년을 들고도 -32%인 때가 있었어요.</p><p>2005~26년 기록이라 겹치지 않는 3년은 일곱 번뿐이에요. 중간에는 -18%까지 빠진 적도 있어요. 앞으로도 꼭 이득이라는 약속은 아니에요. 1년 안에 쓸 돈은 넣지 마세요.</p></div>'''


def money_block(m: dict) -> str:
    p, d, top = m["parts"], m["date"], max(m["parts"].values())
    bars = "".join(f'<div><span>{LOOK[k][0]}</span><i style="width:{p[k] / top * 100:.0f}%;background:{LOOK[k][1]}"></i><span>{p[k]}% · {p[k] * 10}만 원</span></div>' for k in LOOK if p[k])
    won = " · ".join(f"{LOOK[k][0]} {n}표" for k in RACE if (n := sum(v["win"] == k for v in m["votes"])))
    calm = f"주식이 평소보다 크게 흔들려서(1년에 {m['swing']:.0f}% 폭) 주식을 줄이고 현금을 늘렸어요." if p["cash"] else "주식이 잔잔해서 줄이지 않았어요."
    row = lambda k, name, out: f'<label><span>{name}</span><input type="number" min="0" inputmode="numeric" name="{k}" placeholder="만 원">{out}</label>'
    rows = "".join(row(k, LOOK[k][0], f'<output data-k="{k}">-</output>') for k in LOOK) + row("add", "새로 넣을 돈", "<span></span>")
    calc = f'<details class="om-calc" id="om-calc" data-parts="{html.escape(json.dumps(p))}" open><summary>내 돈 맞추기</summary><p>지금 가진 금액을 만 원 단위로 적으면 사고팔 금액이 나와요. 이 기기에만 저장돼요.</p>{rows}</details>'
    table = "".join(f"<tr><td>{html.escape(n)}</td><td>{x}배</td><td>{w}%</td><td>{r}%</td></tr>" for n, (x, w, r) in PAST.items())
    return f'''{CSS}<section class="om"><h2>이번 달 돈 나누기 <span class="oh-tag buy">돈 넣을 곳은 여기</span></h2><p>1,000만 원이라면 이렇게예요. 한 달에 한 번만 바꿔요. ({int(d[4:6])}/{int(d[6:])} 종가 기준)</p><div class="om-list">{bars}</div>
<p><b>주식 자리:</b> 3·6·9·12개월 힘겨루기에서 {won}. {calm}</p>{calc}
<table><tr><th>2005~2026년</th><th>돈이 몇 배</th><th>가장 크게<br>빠졌을 때</th><th>3년 뒤 손해<br>였던 비율</th></tr>{table}</table><p class="om-warn">세금 전 과거 성적이고 앞으로를 보장하지 않아요. 나스닥100은 지나고 보니 가장 많이 올랐지만, 2000~02년에는 달러로 {CRASH}% 빠졌어요. 그래서 하나에 다 걸지 않고 나눠요.</p>{hold_block()}</section>{JS}'''
