"""오주탐 첫 화면(국장·미장)을 만들고, 매일의 후보를 기록해 점수별 성적을 쌓는다.

스캔이 끝난 뒤 실행한다. 입력: scan_data.json, prices.json, index_timeframes.json
기록: history/ojutam_signals.json, history/ojutam_us_signals.json
"""
from __future__ import annotations

import html
import json
import re
from datetime import date as Date
from pathlib import Path

import alert_home
import ojutam_filter_ui as filter_ui
import ojutam_skin  # noqa: E402
import ojutam_money

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "ojutam"
HORIZON = 10        # 성적을 재는 거래일 수
TOP_N = 10          # 점수별 상위 몇 종목을 비교할지
SHOW_N = 10         # 첫 화면 '오늘 볼 N개'에 보여줄 종목 수
MIN_RR = 1.0        # 목록에 올리려면 1차 목표까지 손익비가 1:1 이상이어야 한다
WATCH = {"진입 검토": "관찰", "진입가 대기": "자리 대기"}  # 구경용 목록에서는 매수처럼 읽히지 않게 부른다
KEEP_DAYS = 16      # 종목별 기록을 남기는 날 수. 더 오래된 날은 평균만 남긴다.
DESIGN = ("2026-10-29", "2026-12-11")  # 실험 점수를 만들 때 쓴 국장 기간. 성적 비교에서 뺀다.
START, END = "<!-- OJUTAM-HOME:START -->", "<!-- OJUTAM-HOME:END -->"
ENTRY = "진입 검토"
MARKETS = {
    "kr": {"dir": OUT, "signals": ROOT / "history" / "ojutam_signals.json",
           "indices": (("kospi", "코스피"), ("kosdaq", "코스닥"))},
    "us": {"dir": OUT / "us", "signals": ROOT / "history" / "ojutam_us_signals.json",
           "indices": (("us100", "나스닥100"), ("dxy", "달러지수"))},
}


def esc(value) -> str:
    return html.escape(str(value))


def load(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


# ---------- 기록과 성적 ----------

def best_by_code(candidates: list) -> dict:
    """한 종목이 여러 유형에 걸리면 기존 점수가 가장 높은 유형 하나만 쓴다."""
    best = {}
    for row in candidates:
        if row["code"] not in best or row["score"] > best[row["code"]]["score"]:
            best[row["code"]] = row
    return best


def record(signals: dict, day: str, best: dict) -> None:
    """그날의 판단을 남긴다. 같은 날 다시 스캔하면 마지막 값으로 바꾼다."""
    signals["days"][day] = {
        code: {"t": r["type"], "s": r["score"], "n": r.get("trial_score"), "st": r["trade_plan"]["status"]}
        for code, r in best.items()
    }


def settle(signals: dict, prices: dict) -> None:
    """HORIZON 거래일이 지난 기록에 수익률(%)을 채우고, 오래된 날은 평균으로 줄인다."""
    for day, rows in signals["days"].items():
        for code, row in rows.items():
            if "r" in row:
                continue
            bars = prices.get(code) or []
            at = next((i for i, bar in enumerate(bars) if bar[0] == day), None)
            if at is not None and at + HORIZON < len(bars) and bars[at][3]:
                row["r"] = round((bars[at + HORIZON][3] / bars[at][3] - 1) * 100, 2)
        result = summarize(rows)
        if result:
            signals["summary"][day] = result
    for old in sorted(signals["days"])[:-KEEP_DAYS]:
        del signals["days"][old]


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def top_mean(rows: list, key: str):
    ranked = sorted((r for r in rows if r.get(key) is not None), key=lambda r: -r[key])[:TOP_N]
    return mean(r["r"] for r in ranked)


def summarize(rows: dict) -> dict | None:
    done = [r for r in rows.values() if "r" in r]
    if not done or len(done) < len(rows) * 0.5:
        return None
    result = {"all": mean(r["r"] for r in done), "old": top_mean(done, "s"), "new": top_mean(done, "n")}
    return {k: None if v is None else round(v, 2) for k, v in result.items()}


def performance(signals: dict, market: str) -> dict:
    """날마다 평균을 낸 뒤 날짜끼리 평균한다. 후보가 많은 날에 성적이 쏠리지 않게 한다."""
    every = [v for v in signals["summary"].values() if v["old"] is not None]
    fair = [v for d, v in signals["summary"].items()
            if v["new"] is not None and v["old"] is not None and not (market == "kr" and DESIGN[0] <= d <= DESIGN[1])]
    pick = lambda items, key: mean(i[key] for i in items)
    return {"days": len(every), "all": pick(every, "all"), "old": pick(every, "old"),
            "fair_days": len(fair), "fair_all": pick(fair, "all"), "fair_old": pick(fair, "old"), "fair_new": pick(fair, "new")}


def changes(signals: dict, day: str) -> dict | None:
    before = [d for d in sorted(signals["days"]) if d < day]
    if not before:
        return None
    prev, now = signals["days"][before[-1]], signals["days"][day]
    both = prev.keys() & now.keys()
    return {"date": before[-1], "prev": prev,
            "up": sum(now[c]["st"] == ENTRY != prev[c]["st"] for c in both),
            "down": sum(prev[c]["st"] == ENTRY != now[c]["st"] for c in both),
            "new": len(now.keys() - prev.keys()), "out": len(prev.keys() - now.keys())}


# ---------- 화면 ----------

def money(value, us: bool) -> str:
    if value is None:
        return "-"
    return f"${value:,.2f}" if us else f"{value:,.0f}"


def signed(value) -> str:
    return "-" if value is None else f"{value:+.1f}%"


def day_label(day: str) -> str:
    d = Date.fromisoformat(day)
    return f"{d.month}/{d.day}({'월화수목금토일'[d.weekday()]})"


def market_block(data: dict, frames: dict, names, market: str) -> str:
    facts = []
    for key, label in names:
        rows = (frames.get(key) or {}).get("D", {}).get("rows") or []
        if len(rows) >= 2:
            facts.append((label, rows[-1]["close"], (rows[-1]["close"] / rows[-2]["close"] - 1) * 100, str(rows[-1]["time"])[:10]))
    if not facts:
        return ""
    label, _, change, _ = facts[0]
    tone, title = "calm", f"{label} {change:+.2f}%"
    if change <= -2:
        tone, title = "warn", f"{label} {change:+.2f}%, 크게 내린 날이에요"
    elif change >= 2:
        tone, title = "hot", f"{label} {change:+.2f}%, 크게 오른 날이에요"
    note = {"warn": "아래 후보는 다음 거래일에 지지를 확인한 뒤 보세요.", "hot": "급하게 따라가기보다 매수구간을 먼저 확인하세요.", "calm": "시장 흐름을 먼저 보고 후보를 살펴보세요."}[tone]
    line = " · ".join(f"{n} {v:,.2f} ({c:+.2f}%)" for n, v, c, _ in facts)
    cat = "sukdol-caution.webp" if tone == "warn" else "sukdol-plain-up.webp"  # 숙돌이는 첫 화면에서 빼지 않는다
    base = "../../assets/" if market == "us" else "../assets/"
    liq = data.get("liquidity_filter") or {}
    scanned = liq.get("eligible") or data.get("universe_count") or 0
    skipped = liq.get("excluded")
    where = "NASDAQ" if market == "us" else "KRX"
    scan = f"{where} {scanned:,}종목을 일봉으로 훑었어요" + (f" · 거래가 적은 {skipped}종목 제외" if skipped else "")
    line = " · ".join(f"{n} {v:,.2f} ({c:+.2f}%)" for n, v, c, _ in facts)
    return (f'<section id="oh-market" class="oh-hero {tone}"><img class="oh-cat" src="{base}{cat}" alt="숙돌이"><div class="oh-hero-text">'
            f'<p class="oh-day">{day_label(facts[0][3])} 시장</p><h2>{esc(title)}</h2><p>{esc(line)}</p><p>{note}</p></div>'
            f'<div class="oh-count"><b>{len(data["candidates"])}</b><span>개 차트 후보 발견</span><small>{esc(scan)}</small></div></section>')


def spark(row: dict) -> str:
    plan = row["trade_plan"]
    closes = [float(b[4]) for b in row["charts"]["day"][-60:]]
    lines = [(plan.get("target1"), "t"), (plan.get("stop"), "s")]
    values = closes + [v for v, _ in lines if v]
    low, high = min(values), max(values)
    y = lambda v: round(4 + (high - v) / max(high - low, 1e-9) * 56, 1)
    path = " ".join(f"{'M' if i == 0 else 'L'}{i * 120 / max(len(closes) - 1, 1):.1f} {y(v)}" for i, v in enumerate(closes))
    guides = "".join(f'<line class="{c}" x1="0" x2="120" y1="{y(v)}" y2="{y(v)}"/>' for v, c in lines if v)
    return f'<svg class="oh-spark" viewBox="0 0 120 64" preserveAspectRatio="none" role="img" aria-label="최근 60일 종가와 손절·1차 목표선">{guides}<path d="{path}"/></svg>'


def star_snapshot(row: dict, data: dict) -> str:
    """별표를 누른 순간의 계획. trade_tracker.js의 snapOf와 같은 모양이어야 한다."""
    p = row["trade_plan"]
    plan = {"current": p.get("current"), "status": p["status"], "remain": p.get("remain") or "현재 구조 확인", "reason": p.get("reason") or row["reason"],
            "average": p.get("average_entry"), "stop": p.get("stop"), "t1": p.get("target1"), "t2": p.get("target2"), "t3": p.get("extension"), "rr": p.get("rr1")}
    return esc(json.dumps({"code": row["code"], "name": row["name"], "type": row["type"], "score": row["score"],
                           "marketDate": data["market_date"], "generatedAt": data["generated_at"], "plan": plan}, ensure_ascii=False))


# 모양별 과거 성적: (10거래일 뒤 평균 %, 오른 비율 %, 사례 수). 앱과 같은 판정을 과거에 돌려 다음 날 시가에 사고 10거래일째 종가에 판 값.
# scan_v6.js의 TYPE_PAST와 같아야 한다(tests/test_ojutam_home.py가 확인).
TYPE_PAST = {
    "kr": {"from": "2019~26년, 거래대금 상위 300종목", "base": -0.2, "note": "같은 날 아무 종목이나 산 것보다 뚜렷하게 나은 모양은 없었어요.",
           "types": {"A": (-0.2, 43, 27761), "B": (-0.2, 45, 6076), "C": (0.0, 45, 3082), "D": (-0.1, 44, 2794), "E": (0.9, 50, 5028), "F": (0.4, 44, 9862), "G": (-4.1, 37, 265)}},
    "us": {"from": "2019~26년, S&amp;P500 큰 종목 300개", "base": 0.7, "note": "E가 높아 보여도 장 전체가 튀어 오른 때라, 같은 날 아무 종목이나 산 것과 비슷했어요.",
           "types": {"A": (1.1, 54, 6091), "B": (0.9, 56, 2409), "C": (0.3, 54, 8445), "D": (0.3, 51, 1237), "E": (2.7, 64, 1761), "F": (0.4, 52, 4855), "G": (2.2, 67, 141)}},
}


def watch_label(status: str) -> str:
    return WATCH.get(status, status)


def room_ok(row: dict) -> bool:
    rr = (row.get("trade_plan") or {}).get("rr1")
    return rr is not None and rr >= MIN_RR


def card(row: dict, data: dict, prev: dict | None, us: bool, names: dict) -> str:
    plan, code = row["trade_plan"], row["code"]
    status = watch_label(plan["status"])
    raw = plan["status"]
    if prev is None:
        diff, fresh = status, False
    elif code not in prev:
        diff, fresh = f"새로 발견 · {status}", True
    elif prev[code]["st"] != raw:
        diff, fresh = f"{watch_label(prev[code]['st'])} → {status}", True
    else:
        diff, fresh = f"직전과 같음 · {status}", False
    bars = row["charts"]["day"]
    change = (float(bars[-1][4]) / float(bars[-2][4]) - 1) * 100
    past = TYPE_PAST["us" if us else "kr"]["types"].get(row["type"])
    rr = plan.get("rr1")
    rr_txt = "-" if rr is None else f"{rr:.2f}R" + ("" if rr >= MIN_RR else " · 1:1 미만")
    symbol = f"{'NASDAQ' if us else 'KRX'}%3A{esc(code)}"
    unit = "" if us else "원"
    new = '<span class="oh-new">변화</span>' if fresh else ""
    summary = (f'<summary><span class="oh-chip">{esc(status)}</span><span class="oh-nm"><b>{esc(row["name"])}</b><i>{esc(code)} · {row["type"]}형 {esc(names[row["type"]])}</i></span>'
               f'<span class="oh-pxl"><b>{money(plan.get("current"), us)}{unit}</b><em class="{"up" if change >= 0 else "dn"}">{change:+.1f}%</em></span>'
               f'<span class="oh-tg"><i class="dn">손절 {money(plan.get("stop"), us)}</i><i class="up">목표 {money(plan.get("target1"), us)}</i></span>'
               f'<span class="oh-pt"><b>{row["score"]}</b><small>점</small></span>{new}</summary>')
    num = lambda v: "" if not v else (f"{v:.2f}" if us else str(round(v)))
    buy = (f'data-buy="{esc(code)}" data-name="{esc(row["name"])}" data-px="{num(plan.get("current"))}" '
           f'data-stop="{num(plan.get("stop"))}" data-target="{num(plan.get("target1"))}"')
    was = f'<div class="exp"><small>{row["type"]}형 과거, 10일 뒤 평균</small><b>{signed(past[0])}</b><small>100번 중 {past[1]}번 올랐어요</small></div>' if past else ""
    return f'''<details class="oh-card" data-st="{esc(status)}">{summary}<div class="oh-body"><p class="oh-diff1 {'fresh' if fresh else ''}">{esc(diff)}</p>
{spark(row)}<p>{esc(row["reason"])}</p>
<dl><div><dt>손절</dt><dd class="dn">{money(plan.get("stop"), us)}</dd></div><div><dt>1차 목표</dt><dd class="up">{money(plan.get("target1"), us)}</dd></div><div><dt>손익비</dt><dd>{rr_txt}</dd></div></dl>
<div class="oh-sc"><div><small>모양 점수</small><b>{row["score"]}</b></div>{was}</div>
<div class="oh-act">{filter_ui.calc_button(row["name"], code, num(plan.get("current")), num(plan.get("stop")), "구경용")}<button type="button" data-home-star="{esc(code)}" data-snap="{star_snapshot(row, data)}" aria-pressed="false">☆ 추적하기</button><button type="button" class="buy" {buy}>샀어요</button><a href="https://www.tradingview.com/chart/?symbol={symbol}" target="_blank" rel="noopener">트레이딩뷰</a></div></div></details>'''


def five_block(best: dict, data: dict, change: dict | None, us: bool, names: dict, perf: dict | None = None) -> str:
    prev = change["prev"] if change else None
    kept = {c: r for c, r in best.items() if room_ok(r)}
    skipped = len(best) - len(kept)
    rows = sorted(kept.values(), key=lambda r: (-r["score"], r["code"]))
    cards = "".join(card(r, data, prev, us, names) for r in rows[:SHOW_N]) or '<p class="oh-empty">오늘은 손익비 1:1 이상인 종목이 없어요.</p>'
    lost = f'<p><b class="dn">지금까지는 따라 샀으면 손해였어요.</b> {perf["days"]}일치 기록에서 {HORIZON}거래일 뒤 평균 {signed(perf["old"])}. 구경용으로만 보세요.</p>' if perf and perf["days"] and perf["old"] < 0 else ""
    extra = sum(1 for r in rows[SHOW_N:] if rows and rows[min(SHOW_N, len(rows)) - 1]["score"] == r["score"]) if len(rows) >= SHOW_N else 0
    tie = f'<p class="oh-more">{SHOW_N}위와 같은 점수인 종목이 {extra}개 더 있어요. <a href="scan.html">전체 후보에서 보기</a></p>' if extra else ""
    skip = f'<p class="oh-more">손익비 1:1에 못 미치는 {skipped}종목은 이 목록에서 뺐어요. <a href="scan.html">전체 후보에서 보기</a></p>' if skipped else ""
    return f'''<section class="oh-five" id="oh-today"><div class="oh-head"><div><h2>오늘 볼 {SHOW_N}개 <span class="oh-tag">구경용</span></h2><p>차트 모양이 또렷한 순서예요. 줄을 누르면 차트와 계획이 펼쳐져요. 매수 신호가 아니에요. 이름표는 모양 상태이고, 사라는 뜻이 아니에요.</p>{lost}</div></div><div class="oh-grid">{cards}</div>{tie}{skip}</section>'''


def change_block(change: dict | None) -> str:
    if not change:
        return ""
    cells = ((change["up"], "관찰로 올라옴", "up"), (change["down"], "관찰에서 내려감", "dn"), (change["new"], "새로 발견", ""), (change["out"], "후보에서 빠짐", "mute"))
    body = "".join(f'<div><b class="{c}">{n}</b><span>{t}</span></div>' for n, t, c in cells)
    return f'<section><h2>직전 기록과 달라진 점</h2><p class="oh-note">{day_label(change["date"])} 스캔과 비교했어요.</p><div class="oh-diff">{body}</div></section>'


def bars_html(items) -> str:
    peak = max([abs(v) for _, v in items if v is not None] + [1])
    out = []
    for label, value in items:
        if value is None:
            continue
        width = abs(value) / peak * 50
        left = 50 if value >= 0 else 50 - width
        tone = "up" if value >= 0 else "dn"
        out.append(f'<div class="oh-bar"><span>{label}</span><i><em class="{tone}" style="left:{left:.1f}%;width:{width:.1f}%"></em></i><b class="{tone}">{signed(value)}</b></div>')
    return "".join(out)


def score_block(perf: dict, market: str = "kr", names: dict | None = None) -> str:
    if perf["days"]:
        now = f'<p class="oh-note">{perf["days"]}일치 기록의 {HORIZON}거래일 뒤 평균 수익률</p>' + bars_html((("전체 후보", perf["all"]), (f"점수 상위 {TOP_N}", perf["old"])))
    else:
        now = f'<p class="oh-note">{HORIZON}거래일이 지난 기록이 생기면 여기에 성적이 나와요.</p>'
    past = TYPE_PAST[market]
    rows = "".join(f'<tr><td><b>{k}</b> {esc((names or {}).get(k, ""))}</td><td class="{"up" if r > 0 else "dn" if r < 0 else ""}">{signed(r)}</td><td>{w}%</td></tr>' for k, (r, w, _) in past["types"].items())
    return f'''<section class="oh-perf"><h2>신호 성적표</h2>{now}<h3>모양마다 과거 성적</h3><p class="oh-note">{past["from"]}</p><table class="oh-types"><tr><th>다음 날 사서 10일 뒤</th><th>평균</th><th>오른 비율</th></tr>{rows}<tr class="all"><td>아무거나 샀을 때</td><td>{signed(past["base"])}</td><td></td></tr></table><p class="oh-note">{past["note"]} 그래서 A~G는 사라는 뜻이 아니라 모양 이름표예요. G는 사례가 적어요.</p><p class="oh-note">수수료·세금 제외. 과거 성적이 앞으로의 수익을 보장하지 않아요.</p></section>'''


CSS = """<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css"><style id="ojutam-home-style">
body{background:radial-gradient(circle at 8% -8%,#15694d 0,transparent 36%),radial-gradient(circle at 96% 0,#0f5568 0,transparent 32%),#06241b}
.oh{--card:#0f3b2e;--line:#2c7259;--ink:#f4fff8;--mute:#bddccd;--mint:#4df5ae;--sun:#ffd23f;--coral:#ff7468;--sky:#66cbff;font-family:"Pretendard Variable",Pretendard,system-ui,"Noto Sans KR",sans-serif;display:flex;flex-wrap:wrap;gap:24px;align-items:flex-start;margin-bottom:24px;word-break:keep-all;color:var(--ink)}
.oh-main{flex:999 1 560px;min-width:0;display:grid;gap:20px}.oh-side{flex:1 1 300px;min-width:0;display:grid;gap:20px}.oh h2{margin:0;font-size:20px;line-height:1.35}.oh p{margin:0}.oh .up{color:var(--mint)}.oh .dn{color:var(--coral)}.oh .mute,.oh-note{color:var(--mute)}
.oh-hero{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:22px;align-items:center;padding:20px 24px;border-radius:24px;background:#fff3d1;color:#0b2a20;box-shadow:0 10px 0 #0a2a20,0 18px 40px #0007}.oh-hero.warn{background:#ffd9c2}.oh-hero.hot{background:#d3fbe6}
.oh-cat{width:132px;height:132px;object-fit:contain;filter:drop-shadow(0 6px 0 #0b2a2022)}.oh-hero-text{display:grid;gap:5px;font-size:15px;line-height:1.5}.oh-hero-text h2{font-size:24px;color:#0b2a20}.oh-day{font-weight:800;font-size:13px;color:#8a4b00}.oh-hero.hot .oh-day{color:#006b45}
.oh-count{display:grid;justify-items:end;text-align:right;padding-left:22px;border-left:2px dashed #0b2a2044}.oh-count b{font-size:64px;line-height:1;font-weight:900;color:#0b2a20;letter-spacing:-.03em}.oh-count span{font-weight:800;font-size:15px}.oh-count small{margin-top:4px;font-size:12px;color:#3d5a4d;max-width:200px}
.oh-head{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px}.oh-head p{color:var(--mute);font-size:14px;margin-top:4px}.oh-switch{display:flex;gap:4px;padding:4px;border:2px solid var(--line);border-radius:14px;background:#0a2c22}.oh-switch button{min-height:44px;padding:0 16px;border:0;border-radius:10px;background:transparent;color:var(--mute);font-weight:700;font-size:14px;font-family:inherit;cursor:pointer}.oh-switch button[aria-pressed=true]{background:var(--mint);color:#06241b}.oh-switch small{color:#ffe08a;font-size:12px}
.oh-grid{display:grid;gap:10px}.oh-grid[hidden]{display:none}
.oh-card{--c:var(--mint);position:relative;border:2px solid var(--line);border-left:8px solid var(--c);border-radius:16px;background:var(--card);min-width:0}.oh-card[open]{border-color:var(--c);box-shadow:0 8px 24px #0006}
.oh-card>summary{display:grid;grid-template-columns:auto minmax(0,1.7fr) auto auto auto 20px;gap:6px 14px;align-items:center;padding:12px 14px;min-height:60px;cursor:pointer;list-style:none}.oh-card>summary::-webkit-details-marker{display:none}.oh-card>summary::after{content:"";width:9px;height:9px;border-right:2.5px solid var(--mute);border-bottom:2.5px solid var(--mute);transform:rotate(45deg);justify-self:center;transition:transform .15s}.oh-card[open]>summary::after{transform:rotate(-135deg)}.oh-card>summary:focus-visible{outline:3px solid var(--sun);outline-offset:2px;border-radius:12px}
.oh-chip{padding:4px 11px;border-radius:999px;background:var(--c);color:#06241b;font-size:12.5px;font-weight:800;white-space:nowrap}.oh-nm{display:grid;min-width:0}.oh-nm b{font-size:17px;line-height:1.3;overflow-wrap:anywhere}.oh-nm i{font-style:normal;font-size:12.5px;color:var(--mute)}.oh-pxl{display:grid;justify-items:end;white-space:nowrap}.oh-pxl b{font-size:16px}.oh-pxl em{font-style:normal;font-size:13px;font-weight:700}.oh-tg{display:grid;white-space:nowrap;font-size:13px}.oh-tg i{font-style:normal;font-weight:700}.oh-pt{display:flex;align-items:baseline;gap:2px;justify-content:end}.oh-pt b{font-size:22px;font-weight:900}.oh-pt small{color:var(--mute);font-size:12px}.oh-new{position:absolute;top:-9px;left:16px;padding:1px 9px;border-radius:999px;background:var(--sun);color:#2a2200;font-size:11px;font-weight:900}
.oh-body{display:grid;gap:12px;padding:0 16px 16px}.oh-diff1{font-size:13px;color:var(--mute)}.oh-diff1.fresh{color:var(--sun);font-weight:700}
.oh-card[data-st="확인 대기"]{--c:var(--sun)}.oh-card[data-st="진입가 대기"],.oh-card[data-st="자리 대기"]{--c:var(--sky)}.oh-card[data-st="관찰"]{--c:var(--mint)}.oh-card[data-st="추격 금지"],.oh-card[data-st="구조 무효"]{--c:var(--coral)}.oh-card[data-st="새 구조 대기"]{--c:#c9a6ff}
.oh-jump{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 4px}.oh-jump a{min-height:36px;display:inline-flex;align-items:center;padding:0 12px;border:1.5px solid var(--line);border-radius:999px;color:var(--mute);font-size:13px;font-weight:700;text-decoration:none}.oh-jump a:hover{color:var(--ink);border-color:var(--mint)}
.oh-fold{border:2px solid var(--line);border-radius:18px;background:var(--card);padding:0 16px 4px}.oh-fold>summary{cursor:pointer;min-height:48px;display:flex;align-items:center;font-weight:800;font-size:16px;list-style:none}.oh-fold>summary::-webkit-details-marker{display:none}.oh-fold>summary::after{content:"펼치기";margin-left:auto;color:var(--mute);font-size:12px;font-weight:700}.oh-fold[open]>summary::after{content:"접기"}.oh-fold>.om,.oh-fold>section,.oh-fold>.oh-perf{border:0;padding-left:0;padding-right:0;background:transparent}
.oh-tools,.oh-record{display:grid;gap:12px}
.oh-spark{display:block;width:100%;height:76px;border-radius:12px;background:#0a2c22}.oh-spark path{fill:none;stroke:#f4fff8;stroke-width:2;vector-effect:non-scaling-stroke}.oh-spark line{stroke-dasharray:3 3;vector-effect:non-scaling-stroke}.oh-spark .t{stroke:var(--mint)}.oh-spark .s{stroke:var(--coral)}.oh-body>p{font-size:14px;line-height:1.5;color:#e2f5ea}
.oh dl{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px 8px;margin:auto 0 0}.oh dt{font-size:12px;color:var(--mute)}.oh dd{margin:0;font-size:16px;font-weight:800}
.oh-sc{display:grid;grid-template-columns:1fr 1fr;gap:8px}.oh-sc div{padding:10px 12px;border-radius:14px;background:var(--c);color:#06241b}.oh-sc small{display:block;font-size:12px;font-weight:700;opacity:.8}.oh-sc b{font-size:26px;line-height:1.1;font-weight:900}.oh-sc .exp{background:transparent;color:var(--ink);border:2px dashed var(--line)}
.oh-act{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.oh-act button,.oh-act a{min-height:46px;display:flex;align-items:center;justify-content:center;border:2px solid var(--line);border-radius:12px;background:transparent;color:var(--ink);font-family:inherit;font-size:14px;font-weight:700;cursor:pointer}.oh-act .buy{border-color:var(--sun);color:var(--sun)}.oh-act button[aria-pressed=true]{border-color:var(--sun);background:#3a3410;color:var(--sun)}
.oh-diff{display:grid;grid-template-columns:1fr 1fr;gap:8px}.oh-diff div{padding:12px;border:2px solid var(--line);border-radius:16px;background:var(--card)}.oh-diff b{display:block;font-size:26px;line-height:1.1}.oh-diff span{font-size:13px;color:var(--mute)}.oh-perf{padding:18px;border:2px solid var(--line);border-radius:20px;background:var(--card)}.oh-perf h3{margin:18px 0 0;font-size:15px}.oh-perf h3 small{color:#ffe08a;font-size:13px}.oh-perf>p:last-child{margin:14px 0 0!important}.oh-bar{display:grid;grid-template-columns:108px 1fr 56px;gap:8px;align-items:center;margin-top:9px;font-size:13px}.oh-bar i{position:relative;height:14px;border-radius:5px;background:#0a2c22}.oh-bar em{position:absolute;top:0;bottom:0;border-radius:5px}.oh-bar em.up{background:var(--mint)}.oh-bar em.dn{background:var(--coral)}.oh-bar b{text-align:right}
.oh-cta{min-height:52px;display:flex;align-items:center;justify-content:center;border-radius:14px;background:var(--sun);color:#2a2200!important;font-size:16px;font-weight:900;box-shadow:0 5px 0 #a98a00}.oh-tv{display:flex;min-height:46px;align-items:center;justify-content:center;margin-top:12px;border:2px solid var(--line);border-radius:14px;font-size:14px;font-weight:700}.oh-foot{color:var(--mute);font-size:13px;line-height:1.5}.oh-empty{color:var(--mute)}.oh button:focus-visible,.oh a:focus-visible{outline:3px solid var(--sun);outline-offset:2px}
.oh-tag{display:inline-block;vertical-align:3px;margin-left:4px;padding:2px 10px;border-radius:999px;border:1.5px solid var(--line);color:var(--mute);font-size:12px;font-weight:800;white-space:nowrap}.oh-tag.buy{border-color:var(--sun);background:var(--sun);color:#2a2200}
.oh-types{width:100%;border-collapse:collapse;margin:10px 0;font-size:13px}.oh-types td,.oh-types th{padding:6px 2px;border-top:1px solid var(--line);text-align:right;white-space:nowrap}.oh-types td:first-child,.oh-types th:first-child{text-align:left;white-space:normal}.oh-types .all td{color:var(--mute);font-weight:700}
.oh-more{margin-top:10px!important;color:var(--mute);font-size:13px}.oh-more a{color:var(--sun);font-weight:700;text-decoration:underline}
.oh-hold[hidden]{display:none}.oh-hold{display:grid;gap:10px;padding:16px;border:2px solid var(--sun);border-radius:20px;background:#2b2a0c}.oh-hold .oh-head{margin:0}.oh-all{min-height:44px;padding:0 16px;border:2px solid var(--sun);border-radius:12px;background:transparent;color:var(--sun);font-weight:800;font-size:14px;font-family:inherit;cursor:pointer}
.oh-h{display:grid;gap:10px;padding:14px;border:2px solid var(--line);border-radius:16px;background:var(--card)}.oh-h.target{border-color:var(--mint)}.oh-h.stop{border-color:var(--coral)}.oh-h1{display:flex;justify-content:space-between;gap:12px}.oh-h h3{margin:0;font-size:18px}.oh-h1 span{font-size:13px;color:var(--mute)}.oh-px{text-align:right;white-space:nowrap}.oh-px b{display:block;font-size:17px}.oh-plan{display:flex;gap:14px;flex-wrap:wrap;font-weight:800;font-size:15px}
.oh-bn{padding:12px 14px;border-radius:12px;font-size:15px;line-height:1.5;color:#06241b}.oh-bn.t{background:var(--mint)}.oh-bn.s{background:var(--coral)}.oh-hb{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.oh-hb button{min-height:46px;border:2px solid var(--line);border-radius:12px;background:transparent;color:var(--ink);font-weight:700;font-size:14px;font-family:inherit;cursor:pointer}
.oh-log,.oh-hist{font-size:13px;color:var(--mute)}.oh-log summary,.oh-hist summary{cursor:pointer;min-height:32px}.oh-log p,.oh-hist p{margin-top:6px;line-height:1.5}
.oh-dlg{--ink:#f4fff8;--mute:#bddccd;--line:#2c7259;--sun:#ffd23f;--coral:#ff7468;width:min(92vw,420px);padding:20px;border:2px solid var(--sun);border-radius:20px;background:#0f3b2e;color:var(--ink);font-family:"Pretendard Variable",Pretendard,system-ui,sans-serif}.oh-dlg::backdrop{background:#000a}.oh-dlg h3{margin:0 0 6px;font-size:19px}.oh-dlg p{margin:0 0 10px;font-size:14px;line-height:1.5;color:var(--mute)}.oh-dlg label{display:grid;gap:4px;margin-bottom:10px;font-size:13px;font-weight:700}.oh-dlg input{min-height:46px;padding:0 12px;border:2px solid var(--line);border-radius:12px;background:#0a2c22;color:var(--ink);font-weight:600;font-size:16px;font-family:inherit}#oh-de{color:var(--coral);font-weight:700;min-height:1.2em}.oh-dbtn{display:grid;grid-template-columns:1fr 1fr;gap:8px}.oh-dbtn button{min-height:48px;border:2px solid var(--line);border-radius:12px;background:transparent;color:var(--ink);font-weight:800;font-size:15px;font-family:inherit;cursor:pointer}.oh-dbtn #oh-do{background:var(--sun);border-color:var(--sun);color:#2a2200}
#oh-toast{position:fixed;left:50%;bottom:24px;transform:translate(-50%,20px);padding:12px 18px;border-radius:999px;background:var(--sun,#ffd23f);color:#2a2200;font:800 14px sans-serif;opacity:0;pointer-events:none;transition:.2s;z-index:99}#oh-toast.on{opacity:1;transform:translate(-50%,0)}
.cockpit.oh-chart{grid-template-columns:minmax(0,1fr)}
@media(max-width:760px){.oh-card>summary{grid-template-columns:auto minmax(0,1fr) auto 20px;grid-template-areas:"nm nm pxl chev" "chip tg pt pt";padding:12px}.oh-nm{grid-area:nm}.oh-pxl{grid-area:pxl}.oh-chip{grid-area:chip;justify-self:start}.oh-tg{grid-area:tg;grid-auto-flow:column;gap:10px;justify-content:start}.oh-pt{grid-area:pt}.oh-card>summary::after{grid-area:chev}.oh-act{grid-template-columns:1fr 1fr}.oh-act a{grid-column:1/-1}.oh-hb{grid-template-columns:1fr 1fr}.oh-hb [data-h-copy]{grid-column:1/-1}.mast{gap:10px}.brand{gap:9px}.brand img{width:44px;height:44px}.brand h1{font-size:20px;white-space:nowrap}.brand .sub{display:none}.time{font-size:11px;line-height:1.35;white-space:nowrap}.oh-switch{width:100%}.oh-switch button{flex:1}.oh-hero{grid-template-columns:96px minmax(0,1fr);gap:14px;padding:16px}.oh-cat{width:96px;height:96px}.oh-hero-text h2{font-size:19px}.oh-count{grid-column:1/-1;grid-template-columns:auto 1fr;gap:4px 12px;justify-items:start;text-align:left;padding:12px 0 0;border-left:0;border-top:2px dashed #0b2a2044;align-items:center}.oh-count b{font-size:44px;grid-row:span 2}.oh-count small{margin:0;max-width:none}}
@media(prefers-reduced-motion:no-preference){.oh-cat{animation:oh-bob 3.2s ease-in-out infinite}}@keyframes oh-bob{50%{transform:translateY(-5px)}}
</style>"""

JS = """<script>(()=>{const root=document.querySelector('.oh');if(!root)return;const us=location.pathname.includes('/ojutam/us/'),PIN=us?'ojutamPinsUS':'ojutamPins',TRACK=us?'ojutamTradeTrackerUS':'ojutamTradeTrackerKRX';const track=(b,on)=>{let t={};try{t=JSON.parse(localStorage.getItem(TRACK)||'{}')||{}}catch(e){}const c=b.dataset.homeStar;if(on&&!t[c])t[c]={snapshot:{...JSON.parse(b.dataset.snap),savedAt:new Date().toISOString()},active:true,bought:false,events:[]};else if(t[c])t[c].active=on;localStorage.setItem(TRACK,JSON.stringify(t))};const read=()=>{try{return JSON.parse(localStorage.getItem(PIN)||'[]')}catch(e){return[]}},paint=()=>{const p=read();root.querySelectorAll('[data-home-star]').forEach(b=>{const on=p.includes(b.dataset.homeStar);b.setAttribute('aria-pressed',on);b.textContent=on?'★ 추적 중':'☆ 추적하기'})};
root.addEventListener('click',e=>{const star=e.target.closest('[data-home-star]');if(star){const c=star.dataset.homeStar,p=read(),on=!p.includes(c);localStorage.setItem(PIN,JSON.stringify(on?[...p,c]:p.filter(x=>x!==c)));track(star,on);paint()}});paint()})()</script>"""

HOLD_JS = "<script>" + (Path(__file__).parent / "ojutam_home_hold.js").read_text(encoding="utf-8") + "</script>"


def fold(title: str, body: str, open_: bool = False) -> str:
    if not body:
        return ""
    return f'<details class="oh-fold"{" open" if open_ else ""}><summary>{title}</summary>{body}</details>'


def home_html(data: dict, frames: dict, signals: dict, market: str, names: dict, picks: dict | None = None, split: dict | None = None) -> str:
    us = market == "us"
    best = best_by_code(data["candidates"])
    change = changes(signals, data["market_date"])
    entries = [r for r in best.values() if r["trade_plan"]["status"] == ENTRY and room_ok(r)]
    prices = {c: {"n": r["name"], "p": r["trade_plan"].get("current")} for c, r in best.items()}
    if picks:
        prices.update(picks["prices"])
    days = f' data-days="{",".join(picks["days"])}"' if picks else ""
    attrs = f'data-day="{esc(data["market_date"])}" data-prices="{esc(json.dumps(prices, ensure_ascii=False, separators=(",", ":")))}"{days}'
    nav = '<nav class="oh-jump" aria-label="화면 바로가기"><a href="#oh-market">시장</a><a href="#oh-today">오늘 후보</a><a href="#oh-tools">도구</a><a href="#oh-record">기록</a></nav>'
    money = ojutam_money.money_block(picks["money"]) if picks and picks.get("money") else ""
    dip = filter_ui.dip_block(picks["dip"]) if picks and picks.get("dip") else ""
    picks_html = filter_ui.picks_block(picks) if picks else ""
    us_html = filter_ui.us_block(split) if us else ""
    paper = filter_ui.paper_block(picks["paper"], picks.get("money")) if picks else ""
    tools = f'<div class="oh-tools" id="oh-tools">{fold("이번 달 돈 나누기", money)}{fold("급락 되돌림", dip)}{filter_ui.calc_block(us, picks["light"] if picks else None)}</div>'
    record = f'<div class="oh-record" id="oh-record">{fold("모의 매매 성적", paper)}{fold("직전 기록과 달라진 점", change_block(change))}{fold("신호 성적표", score_block(performance(signals, market), market, names))}</div>'
    side = f'<aside class="oh-side"><div><a class="oh-cta" href="scan.html">전체 후보 {len(best)}종목 보기</a><a class="oh-tv" href="tv_watchlist.txt" download="ojutam_{market}_{data["market_date"]}.txt">관찰 {len(entries)}종목 트레이딩뷰 목록 받기</a></div><p class="oh-foot">차트 모양을 골라주는 탐색 도구예요. 매수·매도 추천이 아니며 투자 판단과 책임은 본인에게 있어요.</p></aside>'
    alerts = alert_home.block("oju", market)
    return f'''{START}{CSS}<div class="oh" {attrs}><div class="oh-main">{nav}{market_block(data, frames, MARKETS[market]["indices"], market)}{alerts}<section id="oh-hold" class="oh-hold" hidden></section>{five_block(best, data, change, us, names, performance(signals, market))}{picks_html}{us_html}{tools}{record}</div>{side}</div>{JS}{HOLD_JS}{END}'''


def place(text: str, block: str) -> str:
    """새 첫 화면을 맨 위에 넣고, 겹치는 옛 요약 상자는 걷어낸다. 시장 차트와 유형 카드는 남긴다."""
    text = re.sub(re.escape(START) + r".*?" + re.escape(END), "", text, flags=re.S)
    text = re.sub(r'<article class="panel status">.*?</article>', "", text, count=1, flags=re.S)
    text = re.sub(r'<aside class="panel guide">.*?</aside>', "", text, count=1, flags=re.S)
    text = re.sub(r'<section class="bottom">.*?</section>(?=</main>)', "", text, count=1, flags=re.S)
    text = text.replace('<section class="cockpit">', '<section class="cockpit oh-chart">', 1)
    if "<main>" not in text:
        raise RuntimeError("첫 화면의 <main>을 찾지 못했습니다")
    return text.replace("<main>", "<main>" + block, 1)


def tv_watchlist(best: dict, us: bool) -> str:
    rows = sorted((r for r in best.values() if r["trade_plan"]["status"] == ENTRY and room_ok(r)), key=lambda r: -r["score"])
    return ",".join(f"{'NASDAQ' if us else 'KRX'}:{r['code']}" for r in rows)


def build(market: str) -> None:
    from ojutam_krx_daily import INFO

    cfg = MARKETS[market]
    folder = cfg["dir"]
    data = load(folder / "scan_data.json", None)
    if not data or not (folder / "index.html").exists():
        print("OJUTAM home skipped", market)
        return
    signals = load(cfg["signals"], {"days": {}, "summary": {}})
    best = best_by_code(data["candidates"])
    if any("trial_score" in r for r in data["candidates"]):  # 새 스캐너가 만든 결과만 기록한다.
        record(signals, data["market_date"], best)
    if data["market_date"] not in signals["days"]:
        print("OJUTAM home skipped: 새 스캔 결과가 아님", market)
        return
    settle(signals, load(folder / "prices.json", {}).get("prices", {}))
    cfg["signals"].write_text(json.dumps(signals, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    names = {k: v[1] for k, v in INFO.items()}
    page = folder / "index.html"
    frames = load(folder / "index_timeframes.json", {})
    picks = load(folder / "picks.json", None) if market == "kr" else None
    split = (load(OUT / "picks.json", {}) or {}).get("money") if market == "us" else None  # 한 달에 한 번 바뀌는 값이라 국장 것을 그대로 쓴다
    if picks and picks["date"] != data["market_date"]:  # 거름망이 오늘 것이 아니면 보여주지 않는다
        print("OJUTAM picks skipped: 날짜가 다름", picks["date"], data["market_date"])
        picks = None
    text = place(page.read_text(encoding="utf-8"), home_html(data, frames, signals, market, names, picks, split))
    if market == "us":
        text = filter_ui.chart_first(text, filter_ui.trend(frames), "나스닥100이 오르는 흐름인지 먼저 보세요.")
    if picks:
        text = filter_ui.chart_first(text, filter_ui.lights(picks, frames))
        (folder / "index_timeframes.json").write_text(json.dumps(filter_ui.box_levels(frames, picks), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    page.write_text(text, encoding="utf-8")
    (folder / "tv_watchlist.txt").write_text(tv_watchlist(best, market == "us"), encoding="utf-8")
    print("OJUTAM home", market, data["market_date"], performance(signals, market))


if __name__ == "__main__":
    for name in MARKETS:
        build(name)
        print("OJUTAM skin", name, ojutam_skin.apply(MARKETS[name]["dir"]))
