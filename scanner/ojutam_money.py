"""큰돈 자리 표결: 최근 3·6·9·12개월 동안 코스피와 미국 S&P500(원화) 중 더 센 쪽에 한 표씩. 표는 매달 마지막 거래일 종가로 한 번만 정한다.

기간 하나를 고르지 않고 네 개를 똑같이 쓴다. 성적(PAST)은 research/oju-test/mom3.py에서 계산한 값이고 배당은 양쪽 다 뺐다.
"""
from __future__ import annotations

import html
import time

import requests

LOOKBACK = {3: 61, 6: 123, 9: 184, 12: 246}  # 개월: 거래일
COST = 0.002  # 옮긴 금액에 대한 비용
PAST = {"표결": (13.1, 10.7, -46), "미국 S&P500만": (7.9, 6.8, -32), "코스피만": (5.9, None, -55)}  # 2005~2026 몇 배, 세금 뺀 뒤, 가장 크게 빠진 폭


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


def money(index: list, spx: dict, fx: dict, start: str) -> dict:
    """마지막으로 끝난 달의 표결과, start 이후 표결대로 옮겼을 때의 수익률."""
    rows = align(index, spx, fx)
    ends = [i for i in range(len(rows) - 1) if rows[i][0][:6] != rows[i + 1][0][:6]]
    votes = {i: v for i in ends if (v := vote_at(rows, i))}
    if not votes:
        raise RuntimeError("표결에 쓸 12개월 자료가 모자랍니다")
    share = lambda v: sum(x["win"] == "us" for x in v) / len(v)
    value, weight = 1.0, None
    for i in range(1, len(rows)):
        if rows[i - 1][0] >= start and weight is not None:
            value *= 1 + weight * (rows[i][2] / rows[i - 1][2] - 1) + (1 - weight) * (rows[i][1] / rows[i - 1][1] - 1)
        if i - 1 in votes:  # 월말에 정하고 다음 달 첫 거래일 종가에 옮긴다
            new = share(votes[i - 1])
            if weight is not None and rows[i][0] > start:
                value *= 1 - COST * 2 * abs(new - weight)
            weight = new
    last = max(votes)
    return {"date": rows[last][0], "votes": votes[last], "us": round(share(votes[last]) * 4), "ret": (value - 1) * 100}


CSS = """<style>.om{padding:18px;border:2px solid var(--sun);border-radius:18px;background:var(--card);margin-bottom:18px}.om h2{margin:0}.om p{margin:6px 0;font-size:14px;line-height:1.6;color:var(--mute)}
.om-bar{display:flex;gap:4px;margin:12px 0 8px}.om-bar span{flex:1;min-width:0;padding:9px 4px;border-radius:10px;text-align:center;font-size:13px;line-height:1.4;font-weight:800;color:#06241b;background:#8fb8ff}.om-bar .k{background:#4df5ae}.om-bar small{display:block;font-weight:600}
.om table{width:100%;border-collapse:collapse;font-size:14px;margin:8px 0}.om td,.om th{padding:6px 4px;border-top:1px solid var(--line);text-align:right}.om td:first-child,.om th:first-child{text-align:left}.om .om-warn{color:var(--ink)}</style>"""


def money_block(m: dict) -> str:
    us, k = m["us"], 4 - m["us"]
    bar = "".join(f'<span class="{"k" if v["win"] == "kospi" else "u"}">{"코스피" if v["win"] == "kospi" else "미국"}<small>{v["m"]}개월</small></span>' for v in m["votes"])
    parts = " · ".join(f"{n} {c * 25}%" for n, c in (("미국 S&P500", us), ("코스피", k)) if c)
    table = "".join(f"<tr><td>{html.escape(n)}</td><td>{x}배{f' (세금 빼면 {t}배)' if t else ''}</td><td>{d}%</td></tr>" for n, (x, t, d) in PAST.items())
    d = m["date"]
    return f'''{CSS}<section class="om"><h2>큰돈 자리 표결: {parts}</h2><p>3·6·9·12개월 동안 더 센 시장에 한 표씩 줘요. 한 달에 한 번만 봐요. ({int(d[4:6])}/{int(d[6:])} 종가 기준)</p><div class="om-bar">{bar}</div>
<table><tr><th>2005~2026년</th><th>돈이 몇 배</th><th>가장 크게 빠졌을 때</th></tr>{table}</table><p class="om-warn">폭락을 피해 주는 규칙은 아니에요. 과거에 반 가까이 빠진 적이 있으니 오래 안 쓸 돈만 해당돼요.</p></section>'''
