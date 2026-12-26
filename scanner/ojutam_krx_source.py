"""KRX 유니버스·일봉 데이터 원천 (FinanceData/marcap 대체).

기존 원천이던 `https://raw.githubusercontent.com/FinanceData/marcap/master/data/marcap-YYYY.*`
저장소가 2026-12-15 현재 404(삭제·비공개)로 내려가 `RuntimeError: marcap 2025 unavailable`
장애가 발생했다. 이 모듈은 같은 스키마(universe / frames / date)를 아래 순서로 다시 채운다.

유니버스(시총·거래대금 스냅샷)
 1) FinanceData/fdr_krx_data_cache 의 일별 listing CSV (KOSPI·KOSDAQ 전 종목 시세/시총/거래대금)
    - requests 만으로 받을 수 있어 GitHub Actions에서 별도 패키지가 필요 없다.
 2) FinanceDataReader `StockListing('KRX')` (설치되어 있고 KRX 접속이 살아 있을 때)
 3) 네이버 금융 모바일 시세 API

일봉 이력(종목별 OHLCV)
 1) yfinance (`.KS` / `.KQ`) — 2년 일봉
 2) 네이버 금융 siseJson 일봉 API
 3) listing CSV 누적분(최근 약 9개월) — 마지막 보루

필터는 기존 `load_marcap_fixed()`와 동일하게 유지한다.
KOSPI/KOSDAQ · 시총 3,000억 이상 · 거래대금 30억 이상 · 스팩/리츠/ETF/우선주 제외.
"""
from __future__ import annotations

import io
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd
import requests

KST = timezone(timedelta(hours=9))
UA = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
}
CACHE_LISTING_URL = (
    "https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/master"
    "/data/listing/{market}/{day}.csv"
)

MIN_MARCAP = 300_000_000_000   # 시가총액 3,000억 원
MIN_AMOUNT = 3_000_000_000     # 일 거래대금 30억 원
EXCLUDE_PATTERN = re.compile(
    r"스팩|SPAC|리츠|REIT|ETF|ETN|인프라|선물|인버스|레버리지|우$|우B$|우C$|우선주",
    re.I,
)

OHLCV_COLUMNS = ["Open", "High", "Low", "Close", "Volume", "Amount"]


# ---------------------------------------------------------------- helpers
def _log(msg: str) -> None:
    print(msg, flush=True)


def _get(url: str, *, timeout: int = 30, attempts: int = 3) -> requests.Response:
    last: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            res = requests.get(url, headers=UA, timeout=timeout)
            res.raise_for_status()
            return res
        except Exception as exc:  # noqa: BLE001
            last = exc
            if attempt < attempts:
                time.sleep(attempt * 2)
    raise RuntimeError(f"요청 실패: {url} ({last})")


def _read_listing_csv(url: str) -> pd.DataFrame:
    res = _get(url, timeout=60, attempts=3)
    df = pd.read_csv(io.BytesIO(res.content), dtype={"Code": str}, encoding="utf-8-sig")
    return df


# ---------------------------------------------------------------- universe
def _normalize_snapshot(raw: pd.DataFrame) -> pd.DataFrame:
    if raw is None or raw.empty:
        raise RuntimeError("listing 스냅샷이 비어 있습니다")
    required = {"Code", "Name", "Market", "Marcap", "Amount"}
    missing = required - set(raw.columns)
    if missing:
        raise RuntimeError(f"listing 스냅샷 필수 컬럼 누락: {sorted(missing)}")
    df = raw.copy()
    # 글자가 섞인 코드(00680K 같은 우선주)는 뺀다. 숫자만 뽑으면 보통주 코드와 같아져 남의 가격이 들어간다.
    df["Code"] = df["Code"].astype(str).str.strip()
    df = df[df["Code"].str.fullmatch(r"\d{1,6}")].copy()
    df["Code"] = df["Code"].str.zfill(6)
    df["Name"] = df["Name"].astype(str).str.strip()
    df["Market"] = df["Market"].astype(str).str.upper()
    df.loc[df["Market"].str.startswith("KOSPI", na=False), "Market"] = "KOSPI"
    df.loc[df["Market"].str.startswith("KOSDAQ", na=False), "Market"] = "KOSDAQ"
    for col in ("Open", "High", "Low", "Close", "Volume", "Amount", "Marcap", "Stocks"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        else:
            df[col] = pd.NA
    df["Amount"] = pd.to_numeric(df["Amount"], errors="coerce").fillna(0)
    df["Marcap"] = pd.to_numeric(df["Marcap"], errors="coerce").fillna(0)
    df = df[df["Market"].isin(["KOSPI", "KOSDAQ"])]
    df = df.drop_duplicates("Code").reset_index(drop=True)
    return df


def fetch_listing_snapshot(max_lookback_days: int = 14) -> Tuple[pd.DataFrame, str]:
    """가장 최근 거래일의 전 종목 시세/시총 스냅샷을 가져온다.

    반환: (정규화된 스냅샷 DataFrame, 'YYYY-MM-DD')
    """
    today = datetime.now(KST).date()
    errors: List[str] = []
    for back in range(max_lookback_days):
        day = today - timedelta(days=back)
        if day.weekday() >= 5:  # 주말 파일은 직전 거래일 복사본이라 건너뛴다
            continue
        frames: List[pd.DataFrame] = []
        ok = True
        for market in ("krx", "kosdaq"):
            url = CACHE_LISTING_URL.format(market=market, day=day.isoformat())
            try:
                frames.append(_read_listing_csv(url))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{market} {day.isoformat()}: {exc}")
                ok = False
                break
        if not ok:
            continue
        snap = _normalize_snapshot(pd.concat(frames, ignore_index=True))
        if snap.empty:
            errors.append(f"{day.isoformat()}: 정규화 결과 없음")
            continue
        _log(f"listing snapshot {day.isoformat()} ({len(snap)}종목) · fdr_krx_data_cache")
        return snap, day.isoformat()
    raise RuntimeError("listing 스냅샷 확보 실패: " + " | ".join(errors[-4:]))


def _snapshot_from_fdr() -> Tuple[pd.DataFrame, str]:
    import FinanceDataReader as fdr  # noqa: PLC0415

    raw = fdr.StockListing("KRX")
    snap = _normalize_snapshot(raw)
    day = datetime.now(KST).date().isoformat()
    _log(f"listing snapshot {day} ({len(snap)}종목) · FinanceDataReader")
    return snap, day


def _snapshot_from_naver() -> Tuple[pd.DataFrame, str]:
    rows: List[dict] = []
    for market in ("KOSPI", "KOSDAQ"):
        page = 1
        while page <= 30:
            url = (
                "https://m.stock.naver.com/api/stocks/marketValue/"
                f"{market}?page={page}&pageSize=100"
            )
            payload = json.loads(_get(url, timeout=30).text)
            stocks = payload.get("stocks") or []
            if not stocks:
                break
            for s in stocks:
                rows.append(
                    {
                        "Code": str(s.get("itemCode") or s.get("stockCode") or ""),
                        "Name": s.get("stockName") or s.get("itemName"),
                        "Market": market,
                        "Close": s.get("closePrice"),
                        "Marcap": s.get("marketValue"),
                        "Amount": s.get("accumulatedTradingValue"),
                        "Volume": s.get("accumulatedTradingVolume"),
                    }
                )
            total = payload.get("totalCount") or 0
            if len(rows) >= total:
                break
            page += 1
    snap = _normalize_snapshot(pd.DataFrame(rows))
    day = datetime.now(KST).date().isoformat()
    _log(f"listing snapshot {day} ({len(snap)}종목) · naver")
    return snap, day


def fetch_listing_any() -> Tuple[pd.DataFrame, str]:
    providers = (
        ("fdr_krx_data_cache", fetch_listing_snapshot),
        ("FinanceDataReader", _snapshot_from_fdr),
        ("naver", _snapshot_from_naver),
    )
    errors: List[str] = []
    for name, fn in providers:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{name}: {exc}")
            _log(f"listing 원천 실패({name}): {exc}")
    raise RuntimeError("KRX 종목 스냅샷 확보 실패: " + " | ".join(errors))


def filter_universe(snapshot: pd.DataFrame) -> pd.DataFrame:
    """기존 load_marcap_fixed()와 동일한 유니버스 필터."""
    df = snapshot.copy()
    df = df[(df["Marcap"] >= MIN_MARCAP) & (df["Amount"] >= MIN_AMOUNT)]
    df = df[
        ~df["Name"].astype(str).str.contains(EXCLUDE_PATTERN, regex=True, na=False)
    ]
    df = df.drop_duplicates("Code").reset_index(drop=True)
    keep = [
        c
        for c in ("Code", "Name", "Market", "Open", "High", "Low", "Close", "Volume", "Amount", "Marcap", "Stocks")
        if c in df.columns
    ]
    return df[keep].reset_index(drop=True)


# ---------------------------------------------------------------- history
def yahoo_ticker(code: str, market: str) -> str:
    return f"{str(code).zfill(6)}{'.KS' if str(market).upper() == 'KOSPI' else '.KQ'}"


def _normalize_history(df: pd.DataFrame, code: str) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=OHLCV_COLUMNS)
    q = df.copy()
    if isinstance(q.columns, pd.MultiIndex):
        q.columns = q.columns.get_level_values(0)
    rename = {str(c).strip().title(): c for c in q.columns}
    q = q.rename(columns=rename)
    need = ["Open", "High", "Low", "Close"]
    if any(c not in q.columns for c in need):
        return pd.DataFrame(columns=OHLCV_COLUMNS)
    if "Volume" not in q.columns:
        q["Volume"] = 0.0
    idx = pd.to_datetime(q.index, errors="coerce")
    try:
        idx = idx.tz_localize(None)
    except (TypeError, AttributeError):
        pass
    q.index = idx
    q = q[~q.index.isna()]
    for col in ("Open", "High", "Low", "Close", "Volume"):
        q[col] = pd.to_numeric(q[col], errors="coerce")
    q = q.dropna(subset=need)
    q = q[(q[need] > 0).all(axis=1)]
    q["Volume"] = q["Volume"].fillna(0.0)
    q["Amount"] = (q["Close"] * q["Volume"]).fillna(0.0)
    q.index = q.index.normalize()
    q = q[~q.index.duplicated(keep="last")].sort_index()
    return q[OHLCV_COLUMNS]


def fetch_history_yfinance(
    universe: pd.DataFrame,
    *,
    years: float = 2.0,
    chunk_size: int = 40,
    pause: float = 0.6,
) -> Dict[str, pd.DataFrame]:
    """yfinance 로 종목별 2년 일봉을 받아 {code: DataFrame} 으로 돌려준다."""
    try:
        import yfinance as yf  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001
        _log(f"yfinance 미사용: {exc}")
        return {}

    end = datetime.now(KST).date() + timedelta(days=1)
    start = end - timedelta(days=int(365 * years) + 5)
    rows = list(universe[["Code", "Market"]].itertuples(index=False, name=None))
    out: Dict[str, pd.DataFrame] = {}
    for begin in range(0, len(rows), chunk_size):
        batch = rows[begin : begin + chunk_size]
        tickers = [yahoo_ticker(code, market) for code, market in batch]
        raw = None
        for attempt in range(1, 4):
            try:
                raw = yf.download(
                    tickers,
                    start=start.isoformat(),
                    end=end.isoformat(),
                    interval="1d",
                    group_by="ticker",
                    auto_adjust=False,
                    progress=False,
                    threads=True,
                    timeout=40,
                )
                if raw is not None and not raw.empty:
                    break
            except Exception as exc:  # noqa: BLE001
                _log(f"yfinance 묶음 실패 {begin + 1}번째 {attempt}/3: {exc}")
            time.sleep(2 * attempt)
        if raw is None or raw.empty:
            _log(f"yfinance 묶음 전체 실패: {tickers[:3]} …")
            continue
        multi = isinstance(raw.columns, pd.MultiIndex)
        for (code, market), ticker in zip(batch, tickers):
            try:
                if multi:
                    lvl0 = raw.columns.get_level_values(0)
                    if ticker in lvl0:
                        sub = raw[ticker]
                    else:
                        sub = pd.DataFrame()
                else:
                    sub = raw if len(batch) == 1 else pd.DataFrame()
                frame = _normalize_history(sub, str(code))
                if not frame.empty:
                    out[str(code).zfill(6)] = frame
            except Exception:  # noqa: BLE001
                continue
        if begin + chunk_size < len(rows):
            time.sleep(pause)
    _log(f"yfinance 일봉 {len(out)}/{len(rows)}종목")
    return out


_NAVER_ROW = re.compile(
    r'\["(\d{8})"\s*,\s*([\-\d.]+)\s*,\s*([\-\d.]+)\s*,\s*([\-\d.]+)\s*,'
    r'\s*([\-\d.]+)\s*,\s*(\d+)'
)


def fetch_history_naver(code: str, *, years: float = 2.0) -> pd.DataFrame:
    end = datetime.now(KST).date()
    start = end - timedelta(days=int(365 * years) + 5)
    url = (
        "https://api.finance.naver.com/siseJson.naver"
        f"?symbol={str(code).zfill(6)}&requestType=1"
        f"&startTime={start.strftime('%Y%m%d')}&endTime={end.strftime('%Y%m%d')}"
        "&timeframe=day"
    )
    try:
        text = _get(url, timeout=30, attempts=2).text
    except Exception:  # noqa: BLE001
        return pd.DataFrame(columns=OHLCV_COLUMNS)
    rows = []
    for m in _NAVER_ROW.finditer(text):
        day, o, h, l, c, v = m.groups()
        rows.append((day, float(o), float(h), float(l), float(c), float(v)))
    if not rows:
        return pd.DataFrame(columns=OHLCV_COLUMNS)
    df = pd.DataFrame(rows, columns=["Date", "Open", "High", "Low", "Close", "Volume"])
    df["Date"] = pd.to_datetime(df["Date"], format="%Y%m%d")
    df = df.set_index("Date")
    return _normalize_history(df, code)


# ---------------------------------------------------------------- entry point
def load_krx_universe(
    *,
    years: float = 2.0,
    min_bars: int = 140,
    naver_limit: int = 80,
) -> Tuple[pd.DataFrame, Dict[str, pd.DataFrame], str]:
    """marcap 대체 로더. (universe, frames, date) 를 기존 스키마대로 돌려준다."""
    snapshot, snapshot_day = fetch_listing_any()
    universe = filter_universe(snapshot)
    if universe.empty:
        raise RuntimeError("필터 후 유니버스가 비어 있습니다")

    frames = fetch_history_yfinance(universe, years=years)

    # 유동성 필터를 통과할 만큼 봉이 없는 종목만 네이버 일봉으로 보충한다.
    short = [
        code
        for code in universe["Code"]
        if len(frames.get(str(code), pd.DataFrame())) < min_bars
    ]
    if short:
        _log(f"yfinance 봉 부족 {len(short)}종목 → 네이버 일봉 보충")
        for code in short[:naver_limit]:
            frame = fetch_history_naver(code, years=years)
            if len(frame) > len(frames.get(str(code), pd.DataFrame())):
                frames[str(code)] = frame
            time.sleep(0.15)

    # 마지막 거래일 봉을 스냅샷(당일 시세)으로 덮어써 종가·거래대금을 맞춘다.
    snap_idx = pd.Timestamp(snapshot_day)
    patch = 0
    for _, row in universe.iterrows():
        code = str(row["Code"])
        frame = frames.get(code)
        ohlc = [row.get("Open"), row.get("High"), row.get("Low"), row.get("Close")]
        try:
            values = [float(v) for v in ohlc]
        except (TypeError, ValueError):
            continue
        if any(pd.isna(v) or v <= 0 for v in values):
            continue
        open_, high, low, close = values
        volume = float(row.get("Volume") or 0)
        amount = float(row.get("Amount") or 0) or close * volume
        bar = pd.DataFrame(
            [[open_, high, low, close, volume, amount]],
            index=[snap_idx],
            columns=OHLCV_COLUMNS,
        )
        if frame is None or frame.empty:
            frames[code] = bar
            patch += 1
            continue
        if snap_idx >= frame.index.max():
            merged = pd.concat([frame[frame.index < snap_idx], bar]).sort_index()
            frames[code] = merged
            patch += 1
    if patch:
        _log(f"스냅샷 기준일 봉 반영 {patch}종목 ({snapshot_day})")

    frames = {
        code: frame
        for code, frame in frames.items()
        if frame is not None and not frame.empty
    }
    if not frames:
        raise RuntimeError("KRX 일봉을 하나도 확보하지 못했습니다")

    last_date = max(frame.index.max() for frame in frames.values())
    usable = sum(1 for frame in frames.values() if len(frame) >= min_bars)
    _log(
        f"KRX 원천 준비 완료 · 기준일 {last_date.date().isoformat()} · "
        f"유니버스 {len(universe)}종목 · 일봉 {len(frames)}종목(사용 가능 {usable})"
    )
    if usable < max(30, int(len(universe) * 0.3)):
        raise RuntimeError(
            f"일봉 확보 종목 부족: {usable}/{len(universe)} (marcap 대체 원천)"
        )
    return universe, frames, last_date.date().isoformat()
