"""네이버 일봉의 종가를 정규장(15:30) 마감 가격으로 바로잡는다.

2026-09-14부터 네이버 일봉의 종가는 시간외 거래까지 끝난 가격이다. 그 전과 뒤가 섞이면 20일선, 지지선, 판정이 어긋난다.
야후의 정규장 종가로 그날부터의 종가만 바꾼다. 야후에 없거나 가격 단위가 다른 종목은 네이버 값을 그대로 둔다.
같은 일을 하는 자바스크립트는 guide/krx_close.mjs에 있다.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests

SINCE = "20260914"
BATCH = 20
URL = "https://query1.finance.yahoo.com/v7/finance/spark"


def span(now: datetime | None = None) -> str:
    days = ((now or datetime.now()) - datetime.strptime(SINCE, "%Y%m%d")).days
    return next((r for r, n in (("6mo", 150), ("1y", 330), ("2y", 700), ("5y", 1800)) if days < n), "10y")


def fetch(symbols: list) -> dict:
    """{야후 종목코드: {YYYYMMDD: 정규장 종가}}. 못 받은 묶음은 빠진다."""
    def one(group):
        for attempt in range(3):
            try:
                res = requests.get(URL, params={"symbols": ",".join(group), "range": span(), "interval": "1d"}, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
                res.raise_for_status()
                out = {}
                for item in res.json()["spark"]["result"] or []:
                    r = item["response"][0]
                    close = (r.get("indicators", {}).get("quote") or [{}])[0].get("close") or []
                    out[item["symbol"]] = {time.strftime("%Y%m%d", time.gmtime(t + 32400)): c for t, c in zip(r.get("timestamp") or [], close) if c}
                return out
            except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
                time.sleep(2 * (attempt + 1))
        return {}

    groups = [symbols[i:i + BATCH] for i in range(0, len(symbols), BATCH)]
    with ThreadPoolExecutor(4) as pool:
        return {k: v for part in pool.map(one, groups) for k, v in part.items()}


def fix(bars: list, closes: dict) -> list:
    """bars: [[날짜, 시, 고, 저, 종, 거래량], ...]. 단위가 같을 때만 종가를 바꾸고, 하루 가격 제한폭(30%)을 넘는 차이는 믿지 않는다."""
    ratio = sorted(b[4] / closes[b[0]] for b in bars if b[0] >= SINCE and closes.get(b[0]))
    if not ratio or abs(ratio[len(ratio) // 2] - 1) > .02:
        return bars
    out = []
    for b in bars:
        c = closes.get(b[0]) if b[0] >= SINCE else None
        out.append([b[0], b[1], max(b[2], c), min(b[3], c), c, *b[5:]] if c and .7 < b[4] / c < 1.3 else b)
    return out


def regular(bars: dict, market: dict) -> dict:
    """{종목코드: 일봉}을 바로잡는다. market은 {종목코드: 'KOSDAQ' 등}, 없으면 코스피로 본다."""
    symbol = {c: f"{c}.{'KQ' if market.get(c) == 'KOSDAQ' else 'KS'}" for c, b in bars.items() if b}
    got = fetch(list(symbol.values()))
    if len(got) < len(symbol) * .8:
        print(f"::warning::정규장 마감 가격을 받지 못한 종목이 많아 시간외 가격이 섞일 수 있어요: {len(symbol) - len(got)}/{len(symbol)}")
    return {c: fix(b, got.get(symbol.get(c), {})) for c, b in bars.items()}


def patch(path: Path, market: dict) -> None:
    """prices.json의 [날짜, 고가, 저가, 종가]도 같은 방법으로 바로잡는다. 시장을 모르는 종목은 그대로 둔다."""
    data = json.loads(path.read_text(encoding="utf-8"))
    bars = {c: [[b[0].replace("-", ""), None, *b[1:], None] for b in data["prices"][c]] for c in market if data["prices"].get(c)}
    for code, rows in regular(bars, market).items():
        data["prices"][code] = [[f"{b[0][:4]}-{b[0][4:6]}-{b[0][6:]}", *b[2:5]] for b in rows]
    path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
