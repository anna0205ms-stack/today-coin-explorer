"""장 마감 여부와 별표 추적용 가격 파일을 다루는 공통 도구(국장·미장)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

KEEP_BARS = 30


def drop_open_session(df: pd.DataFrame, tz: str, close_hhmm: str, now=None) -> pd.DataFrame:
    """장이 끝나기 전에 실행되면 오늘의 미완성 일봉을 버린다."""
    now = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz=tz)
    now = now.tz_convert(tz) if now.tzinfo else now.tz_localize(tz)
    if now.strftime("%H:%M") >= close_hhmm:
        return df
    return df[df.index.strftime("%Y-%m-%d") < now.strftime("%Y-%m-%d")]


def krx_listing_frames(min_marcap: float = 100_000_000_000) -> dict:
    """스캔 대상에서 빠진 종목도 추적이 이어지도록 전 종목 스냅샷에서 하루치 봉을 얻는다. 실패해도 스캔은 계속한다."""
    try:
        import ojutam_krx_source as krx

        snapshot, day = krx.fetch_listing_any()
    except Exception as exc:
        print("추적용 전 종목 시세 생략:", exc)
        return {}
    q = snapshot[(snapshot["Marcap"] >= min_marcap) & (snapshot["Low"] > 0)]
    index = [pd.Timestamp(day)]
    frames = {str(r.Code): pd.DataFrame({"High": [float(r.High)], "Low": [float(r.Low)], "Close": [float(r.Close)]}, index=index) for r in q.itertuples()}
    for r in q.itertuples():
        frames[str(r.Code)].attrs["market"] = str(r.Market)
    return {c: f for c, f in frames.items() if not drop_open_session(f, "Asia/Seoul", "16:00").empty}


def write_prices(path: Path, previous: Path, frames: dict, extra: dict, date: str) -> None:
    """prices.json: {종목코드: [[날짜, 고가, 저가, 종가], ...]}. 스캔 대상은 새 일봉으로 바꾸고, 나머지는 이전 파일에 이어 붙인다."""
    prices = {}
    if previous.exists():
        prices = json.loads(previous.read_text(encoding="utf-8")).get("prices", {})

    def bars(frame):
        q = frame[["High", "Low", "Close"]].tail(KEEP_BARS).dropna()
        return [[d.strftime("%Y-%m-%d"), round(float(h), 4), round(float(l), 4), round(float(c), 4)] for d, h, l, c in q.itertuples()]

    for code, frame in extra.items():
        merged = {b[0]: b for b in prices.get(str(code), [])}
        merged.update({b[0]: b for b in bars(frame)})
        prices[str(code)] = [merged[d] for d in sorted(merged)][-KEEP_BARS:]
    for code, frame in frames.items():
        if frame is not None and not frame.empty:
            prices[str(code)] = bars(frame)
    path.write_text(json.dumps({"market_date": date, "prices": prices}, separators=(",", ":")), encoding="utf-8")
