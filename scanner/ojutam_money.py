"""돈 나누기: 주식 60, 금 20, 미국 국채 20에서 시작해 한 달에 한 번만 다시 맞춘다.

주식 60은 최근 3·6·9·12개월 동안 코스피와 미국 S&P500(원화) 중 더 센 쪽에 한 표씩 줘서 나누고,
그 묶음이 최근 60거래일 동안 연 15%보다 크게 흔들렸으면 그만큼 줄여 현금으로 둔다.
성적(PAST)은 research/oju-test/div2.py, world.py에서 계산한 값(2005~2026, 세금 전, 주식 배당 제외, 현금은 3개월 금리에서 0.2%p 뺀 이자)이다.
"""
from __future__ import annotations

import html
import json
import statistics
import time
from pathlib import Path

import requests

LOOKBACK = {3: 61, 6: 123, 9: 184, 12: 246}  # 개월: 거래일
COST = 0.002  # 옮긴 금액에 대한 비용
STOCK, GOLD, BOND = 0.6, 0.2, 0.2
CALM, CALM_DAYS = 0.15, 60  # 주식 묶음이 1년에 이만큼 넘게 흔들리면 줄인다
FUNDS = {"us": ("360750", "미국 S&P500"), "kospi": ("069500", "코스피200"), "gold": ("411060", "금"), "bond": ("305080", "미국 국채"), "cash": ("357870", "CD금리")}  # 모의 장부가 값을 가져오는 상장 상품
PAST = {"이 나누기": (8.4, -18, 0), "미국 S&P500만": (7.9, -32, 11), "코스피만": (5.9, -55, 24)}  # 몇 배, 가장 크게 빠진 폭, 3년 들고 손해 볼 확률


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
    """S&P500 종가와 원/달러 환율. {YYYYMMDD: 값}"""
    spx = {r["localDate"]: float(r["closePrice"]) for r in get("https://api.stock.naver.com/chart/foreign/index/.INX/day", startDateTime=start + "0000", endDateTime=end + "0000")}
    fx: dict = {}
    for page in range(1, 40):
        rows = get("https://api.stock.naver.com/marketindex/exchange/FX_USDKRW/prices", page=page, pageSize=60)
        fx |= {r["localTradedAt"][:10].replace("-", ""): float(r["closePrice"].replace(",", "")) for r in rows}
        if not rows or min(fx) <= start:
            break
    return spx, fx


def align(index: list, spx: dict, fx: dict) -> list:
    """한국 거래일마다 [날짜, 코스피, S&P500 원화]. 미국 종가는 한국 장이 끝났을 때 이미 나와 있던 전날 것까지만 쓴다."""
    us_days, fx_days, out, i, j = sorted(spx), sorted(fx), [], 0, 0
    for row in index:
        while i < len(us_days) and us_days[i] < row[0]:
            i += 1
        while j < len(fx_days) and fx_days[j] <= row[0]:
            j += 1
        if i and j:
            out.append([row[0], row[4], spx[us_days[i - 1]] * fx[fx_days[j - 1]]])
    return out


def vote_at(rows: list, i: int) -> list | None:
    if i < max(LOOKBACK.values()):
        return None
    out = []
    for month, n in LOOKBACK.items():
        k, u = ((rows[i][c] / rows[i - n][c] - 1) * 100 for c in (1, 2))
        out.append({"m": month, "kospi": round(k, 1), "us": round(u, 1), "win": "us" if u > k else "kospi"})
    return out


def plan(rows: list) -> dict:
    """마지막으로 끝난 달까지의 월말별 비중. {날짜: {us, kospi, gold, bond, cash, votes, scale}}"""
    ends = {i for i in range(len(rows) - 1) if rows[i][0][:6] != rows[i + 1][0][:6]}
    out, daily, stock_us, pending = {}, [], None, None
    for i in range(1, len(rows)):
        if stock_us is not None:
            daily.append(stock_us * (rows[i][2] / rows[i - 1][2] - 1) + (1 - stock_us) * (rows[i][1] / rows[i - 1][1] - 1))
        if pending is not None:  # 월말에 정하고 다음 거래일 종가에 옮긴다
            stock_us, pending = pending, None
        if i in ends and (votes := vote_at(rows, i)):
            pending = sum(v["win"] == "us" for v in votes) / len(votes)
            if len(daily) < CALM_DAYS:
                continue
            swing = statistics.stdev(daily[-CALM_DAYS:]) * 246 ** .5
            scale = min(1.0, CALM / swing) if swing else 1.0
            stock = STOCK * scale
            out[rows[i][0]] = {"us": stock * pending, "kospi": stock * (1 - pending), "gold": GOLD, "bond": BOND, "cash": STOCK - stock, "votes": votes, "scale": scale, "swing": swing * 100}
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


def money(index: list, spx: dict, fx: dict, funds: dict, start: str) -> dict:
    rows = align(index, spx, fx)
    weights = plan(rows)
    if not weights:
        raise RuntimeError("비중을 정할 자료가 모자랍니다")
    curve = ledger(weights, funds, [r[0] for r in rows], start)
    last = max(weights)
    parts = {k: round(weights[last][k] * 100) for k in ("us", "kospi", "gold", "bond")}
    return {"date": last, "votes": weights[last]["votes"], "swing": round(weights[last]["swing"], 1), "parts": {**parts, "cash": 100 - sum(parts.values())}, "ret": (curve[-1][1] - 1) * 100, "curve": curve[-250:]}


CSS = """<style>.om{padding:18px;border:2px solid var(--sun);border-radius:18px;background:var(--card);margin-bottom:18px}.om h2{margin:0}.om p{margin:6px 0;font-size:14px;line-height:1.6;color:var(--mute)}.om b{color:var(--ink)}
.om-list{display:grid;gap:7px;margin:14px 0}.om-list div{display:grid;grid-template-columns:96px 1fr 128px;gap:8px;align-items:center;font-size:14px;font-weight:700}.om-list i{display:block;height:16px;border-radius:6px;min-width:3px}.om-list span:last-child{text-align:right;white-space:nowrap}
.om table{width:100%;border-collapse:collapse;font-size:13.5px;margin:10px 0}.om td,.om th{padding:6px 4px;border-top:1px solid var(--line);text-align:right}.om td:first-child,.om th:first-child{text-align:left}.om .om-warn{color:var(--ink)}
.om-calc{margin:14px 0;padding:12px 14px;border:1.5px solid var(--line);border-radius:14px}.om-calc summary{cursor:pointer;font-weight:800;min-height:32px;line-height:32px}.om-calc label{display:grid;grid-template-columns:96px minmax(0,1fr) 128px;gap:8px;align-items:center;margin-top:8px;font-size:14px;font-weight:700}.om-calc input{width:100%;box-sizing:border-box;min-height:42px;padding:0 10px;border:1.5px solid var(--line);border-radius:10px;background:transparent;color:var(--ink);font:700 16px inherit;font-family:inherit}.om-calc output{text-align:right}@media(max-width:760px){.om-calc label{grid-template-columns:82px minmax(0,1fr) 104px;gap:6px;font-size:13px}.om-calc input{padding:0 8px;appearance:textfield;-moz-appearance:textfield}.om-calc input::-webkit-inner-spin-button{display:none}}</style>"""
JS = "<script>" + (Path(__file__).parent / "ojutam_money.js").read_text(encoding="utf-8") + "</script>"
LOOK = {"us": ("미국 S&P500", "#8fb8ff"), "kospi": ("코스피", "#4df5ae"), "gold": ("금", "#ffd23f"), "bond": ("미국 국채", "#d9a7ff"), "cash": ("현금", "#a9bdb4")}


def money_block(m: dict) -> str:
    p, d, top = m["parts"], m["date"], max(m["parts"].values())
    bars = "".join(f'<div><span>{LOOK[k][0]}</span><i style="width:{p[k] / top * 100:.0f}%;background:{LOOK[k][1]}"></i><span>{p[k]}% · {p[k] * 10}만 원</span></div>' for k in LOOK if p[k])
    us = sum(v["win"] == "us" for v in m["votes"])
    calm = f"주식이 평소보다 크게 흔들려서(1년에 {m['swing']:.0f}% 폭) 주식을 줄이고 현금을 늘렸어요." if p["cash"] else "주식이 잔잔해서 줄이지 않았어요."
    row = lambda k, name, out: f'<label><span>{name}</span><input type="number" min="0" inputmode="numeric" name="{k}" placeholder="만 원">{out}</label>'
    rows = "".join(row(k, LOOK[k][0], f'<output data-k="{k}">-</output>') for k in LOOK) + row("add", "새로 넣을 돈", "<span></span>")
    calc = f'<details class="om-calc" id="om-calc" data-parts="{html.escape(json.dumps(p))}" open><summary>내 돈 맞추기</summary><p>지금 가진 금액을 만 원 단위로 적으면 사고팔 금액이 나와요. 이 기기에만 저장돼요.</p>{rows}</details>'
    table = "".join(f"<tr><td>{html.escape(n)}</td><td>{x}배</td><td>{w}%</td><td>{r}%</td></tr>" for n, (x, w, r) in PAST.items())
    return f'''{CSS}<section class="om"><h2>이번 달 돈 나누기</h2><p>1,000만 원이라면 이렇게예요. 한 달에 한 번만 바꿔요. ({int(d[4:6])}/{int(d[6:])} 종가 기준)</p><div class="om-list">{bars}</div>
<p><b>주식 자리:</b> 3·6·9·12개월 힘겨루기에서 미국 {us}표, 코스피 {4 - us}표. {calm}</p>{calc}
<table><tr><th>2005~2026년</th><th>돈이 몇 배</th><th>가장 크게<br>빠졌을 때</th><th>3년 뒤 손해<br>였던 비율</th></tr>{table}</table><p class="om-warn">세금 전 과거 성적이고 앞으로를 보장하지 않아요. 코스피가 크게 오르는 해에는 덜 벌어요.</p></section>{JS}'''
