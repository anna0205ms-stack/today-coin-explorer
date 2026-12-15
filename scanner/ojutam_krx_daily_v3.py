from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd
import yfinance as yf
import ojutam_krx_daily as app
import ojutam_krx_daily_v2 as base
import ojutam_session as session

KST = timezone(timedelta(hours=9))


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


def load_latest():
    """장중에 실행되면 오늘의 미완성 일봉을 버리고 직전 거래일을 기준일로 쓴다."""
    universe,frames,_=_load_latest()
    frames={c:session.drop_open_session(f,"Asia/Seoul","16:00") for c,f in frames.items() if f is not None and not f.empty}
    latest=max(f.index.max() for f in frames.values() if not f.empty)
    return universe,frames,pd.Timestamp(latest).date().isoformat()


def _load_latest():
    universe,frames,date=base.load_marcap_fixed()
    # 대체 원천(yfinance 2년 일봉)이 이미 당일 봉을 포함하면 14일 보강을 건너뛴다.
    if str(date)==datetime.now(KST).date().isoformat():
        print("최근 일봉 이미 최신 · yfinance 보강 생략",date,len(frames))
        return universe,frames,date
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
