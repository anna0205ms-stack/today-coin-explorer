from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pandas as pd
import requests
import yfinance as yf
import krx_close
import ojutam_krx_daily as app
import ojutam_krx_daily_v2 as base
import ojutam_krx_source as krx_source
import ojutam_session as session


def _norm_yf(x: pd.DataFrame) -> pd.DataFrame:
    if x is None or x.empty:
        return pd.DataFrame()
    q=x.copy()
    rename={c:str(c).title() for c in q.columns}
    q=q.rename(columns=rename)
    keep=[c for c in ["Open","High","Low","Close","Volume"] if c in q.columns]
    if len(keep)<5:return pd.DataFrame()
    q=q[keep].dropna(subset=["Open","High","Low","Close"])
    q.index=pd.to_datetime(q.index).tz_localize(None)
    q["Amount"]=q["Close"]*q["Volume"]
    return q[["Open","High","Low","Close","Volume","Amount"]]


def _naver_index_days(symbol: str = "KOSPI") -> list[str]:
    """네이버 지수 일봉의 완료된 거래일. 16시 전 당일 봉은 아직 마감 전으로 본다."""
    now = datetime.now(krx_source.KST)
    end = now.strftime("%Y%m%d")
    url = (
        "https://api.finance.naver.com/siseJson.naver"
        f"?symbol={symbol}&requestType=1&startTime=20260101&endTime={end}&timeframe=day"
    )
    text = requests.get(url, timeout=30, headers=krx_source.UA).text
    days = [m.group(1) for m in krx_source._NAVER_ROW.finditer(text)]
    if now.strftime("%H:%M") < "16:00":
        days = [day for day in days if day < end]
    return days


def completed_session_day() -> str | None:
    """가장 최근에 끝난 국장 거래일. 지수 일봉을 기준으로 한다."""
    try:
        days = _naver_index_days("KOSPI")
    except Exception as exc:  # noqa: BLE001
        print("국장 최근 거래일 확인 실패:", exc)
        return None
    if not days:
        return None
    day = days[-1]
    return f"{day[:4]}-{day[4:6]}-{day[6:]}"


def _majority_date(frames: dict) -> str:
    dates = [
        pd.Timestamp(frame.index.max()).date().isoformat()
        for frame in frames.values()
        if frame is not None and not frame.empty and len(frame) >= 140
    ]
    if not dates:
        dates = [
            pd.Timestamp(frame.index.max()).date().isoformat()
            for frame in frames.values()
            if frame is not None and not frame.empty
        ]
    return Counter(dates).most_common(1)[0][0]


def _regular_close(frame: pd.DataFrame, code: str, market: str, session_day: str) -> pd.DataFrame:
    """새로 붙인 기준일 봉만 정규장 종가로 맞춘다. 이전 봉과 점수 입력은 그대로 둔다."""
    target = pd.Timestamp(session_day)
    if frame is None or frame.empty or target not in frame.index:
        return frame
    symbol = krx_source.yahoo_ticker(code, market)
    closes = krx_close.fetch([symbol]).get(symbol) or {}
    day = session_day.replace("-", "")
    close = closes.get(day)
    if not close:
        return frame
    row = frame.loc[target]
    if not (0.7 < float(row.Close) / float(close) < 1.3):
        return frame
    out = frame.copy()
    out.loc[target, "Close"] = float(close)
    out.loc[target, "High"] = max(float(row.High), float(close))
    out.loc[target, "Low"] = min(float(row.Low), float(close))
    out.loc[target, "Amount"] = float(close) * float(row.Volume or 0)
    return out


def _fill_missing_session(universe: pd.DataFrame, frames: dict, session_day: str) -> dict:
    """marcap·야후가 최근 거래일을 빠뜨리면 네이버 일봉으로 그 하루만 채운다."""
    target = pd.Timestamp(session_day)
    missing = []
    for _, row in universe.iterrows():
        code = str(row.Code).zfill(6)
        frame = frames.get(code)
        if frame is None or frame.empty or pd.Timestamp(frame.index.max()) < target:
            missing.append((code, str(row.Market)))
    if not missing:
        return frames

    def one(item):
        code, market = item
        fresh = krx_source.fetch_history_naver(code, years=0.08)
        return code, market, fresh

    filled = 0
    with ThreadPoolExecutor(8) as pool:
        for code, market, fresh in pool.map(one, missing):
            if fresh is None or fresh.empty or target not in fresh.index:
                continue
            bar = fresh.loc[[target]].copy()
            old = frames.get(code, pd.DataFrame())
            merged = bar if old is None or old.empty else pd.concat([old[old.index < target], bar])
            frames[code] = _regular_close(merged.sort_index(), code, market, session_day)
            filled += 1
    print(f"최근 거래일 봉 보충 {filled}/{len(missing)} ({session_day})")
    return frames


def load_latest():
    """장중에 실행되면 오늘의 미완성 일봉을 버리고 직전 거래일을 기준일로 쓴다."""
    universe,frames,_=_load_latest()
    session_day = completed_session_day()
    if session_day:
        frames = _fill_missing_session(universe, frames, session_day)
    frames={c:session.drop_open_session(f,"Asia/Seoul","16:00") for c,f in frames.items() if f is not None and not f.empty}
    # 한 종목만 앞선 날짜가 있어도 화면 기준일이 실제 차트보다 하루 앞서지 않게 다수결로 정한다.
    date = _majority_date(frames)
    if session_day and date < session_day:
        raise RuntimeError(f"KRX 일봉이 최근 거래일 {session_day}까지 없습니다: 스캔 기준일 {date}")
    return universe,frames,date


def _load_latest():
    universe,frames,date=base.load_marcap_fixed()
    # 당일 스냅샷은 장중이나 시간외 가격일 수 있다. 그날 봉이 이미 있어도 정규장 일봉으로 항상 덮는다.
    items=[]
    ticker_to_code={}
    for _,r in universe.iterrows():
        code=str(r.Code).zfill(6); ticker=code+(".KS" if str(r.Market)=="KOSPI" else ".KQ")
        items.append(ticker);ticker_to_code[ticker]=code
    for start in range(0,len(items),50):
        chunk=items[start:start+50]
        try:
            raw=yf.download(chunk,period="14d",interval="1d",group_by="ticker",auto_adjust=False,threads=True,progress=False,timeout=25)
        except Exception as e:
            print("daily refresh chunk failed",start,e);continue
        for ticker in chunk:
            code=ticker_to_code[ticker]
            try:
                if isinstance(raw.columns,pd.MultiIndex):
                    if ticker in raw.columns.get_level_values(0): sub=raw[ticker]
                    elif ticker in raw.columns.get_level_values(1): sub=raw.xs(ticker,axis=1,level=1)
                    else: continue
                else:
                    if len(chunk)!=1: continue
                    sub=raw
                q=_norm_yf(sub)
                if q.empty: continue
                old=frames.get(code,pd.DataFrame())
                merged=pd.concat([old,q]).sort_index()
                merged=merged[~merged.index.duplicated(keep="last")]
                frames[code]=merged
            except Exception:
                continue
    latest=max((f.index.max() for f in frames.values() if f is not None and not f.empty),default=pd.Timestamp(date))
    return universe,frames,pd.Timestamp(latest).date().isoformat()


app.load_marcap=load_latest

if __name__=="__main__":
    app.main()
    # IMPORTANT: v3 is the actual workflow entry point. Patch the generated
    # dashboard here so the public HTML replaces the representative stock hero
    # with KOSPI and KOSDAQ market-index charts.
    base.patch_market_indices()
