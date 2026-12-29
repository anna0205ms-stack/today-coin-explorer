"""판단 알림 화면. 기본은 짧게 보여 주고, 자세한 조건은 접어 둔다."""
from __future__ import annotations

import html
import json
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE.parent / "outputs"
esc = lambda v: html.escape(str(v), quote=True)

CORE_ORDER = [
    ("level", "지지선·저항선", "박스 상단·하단과 예전 지지·저항 자리를 봐요."),
    ("trendline", "추세선", "상승·하락 추세선을 지키거나 다시 시험하는지 봐요."),
    ("candle", "캔들", "지지 자리 반전 캔들과 다음 봉 확인이 기본 방아쇠예요."),
    ("rsi", "RSI", "과매도·과매수와 다이버전스를 봐요."),
]
ENTRY_ORDER = [
    ("box_rebound", "박스 하단 이탈 뒤 반등 확인", "이탈 다음 첫 봉이 반등 모양이고 다음 봉이 확인해야 해요."),
    ("rsi_retest", "일봉 과매도 저점 재확인 후 회복 반전 봉 진입", "과매도 저점을 다시 시험한 뒤 회복 반전 봉과 다음 봉 확인이 필요해요."),
]
FILTER_ORDER = [
    ("slide", "미끄러지면 매수 금지", "아직 미끄러지는 중이면 등급과 상관없이 매수 금지예요."),
    ("regime", "시장 신호등", "보조 거름망. 신호등이 막으면 알림을 내지 않아요."),
    ("rr", "손익비 1:1", "보조 거름망."),
    ("low", "3번째 저점 아님", "보조 거름망."),
]


def load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def price(v, cur: str) -> str:
    if v is None:
        return "-"
    if cur == "$":
        return f"${v:,.2f}" if v < 1000 else f"${v:,.0f}"
    if cur == "원":
        return f"{v:,.0f}원" if v >= 100 else f"{v:.4g}원"
    return f"{v:.4g} {cur}"


def grade_line(stats: dict | None, grade: str) -> str:
    if not stats or not stats.get("grades"):
        return f"{grade}등급 과거 성적은 아직 다시 계산하지 않았어요."
    s = stats["grades"].get(grade) or {}
    if not s.get("done"):
        return f"{grade}등급은 끝난 과거 기록이 없어요."
    avg = s.get("avg")
    avg_txt = "-" if avg is None else f"{avg * 100:+.1f}%"
    edge = (stats.get("edge") or {}).get(grade)
    extra = " 이 등급은 과거 시험에서 이점이 없었어요." if edge is False else " 표본이 적어 이점이 있다고 말하지 않아요." if edge is None else ""
    if s["done"] and s["good"] * 2 < s["done"]:
        extra += " 이긴 횟수는 절반이 안 돼요."
    return f"{grade}등급 과거: {s['done']}번 중 {s['good']}번 벌었어요. 한 번에 평균 {avg_txt}.{extra}"


def backtest_block(stats: dict | None) -> str:
    if not stats:
        return "<p class='ja-sub'>과거 성적은 스캔 때 다시 계산해요.</p>"
    rows = "".join(f"<li>{esc(grade_line(stats, g))}</li>" for g in ("A", "B", "C"))
    off = stats.get("withoutGate")
    gate = f"<p class='ja-sub'>이탈 관문 끔 {off.get('n', 0)}건 · 켬 {stats.get('n', 0)}건</p>" if off else ""
    rules = stats.get("rules") or {}
    bits = []
    for key, label in (("box_rebound", "박스 하단 이탈 뒤 반등"), ("rsi_retest", "과매도 저점 재확인"), ("level_candle", "지지 자리 반전 캔들")):
        s = rules.get(key) or {}
        if s.get("done"):
            avg = "-" if s.get("avg") is None else f"{s['avg'] * 100:+.1f}%"
            bits.append(f"<li>{esc(label)}: {s['done']}번 중 {s['good']}번, 평균 {avg}</li>")
    rule_html = f"<ul>{''.join(bits)}</ul>" if bits else ""
    return f"<ul>{rows}</ul>{gate}{rule_html}<p class='ja-sub'>{esc(stats.get('note') or '')}</p>"


def check_icon(pack: dict | None, label: str) -> str:
    if not pack or not pack.get("show"):
        return ""
    items = "".join(f"<li class='{'ok' if x.get('ok') else 'no'}'>{esc(x.get('name'))}</li>" for x in pack.get("items") or [])
    return (f'<details class="ja-mini"><summary aria-label="{esc(label)} {pack.get("n", 0)}/6">'
            f'<span class="ja-ico">☑</span>{pack.get("n", 0)}/6</summary><ul>{items}</ul></details>')


def card(a: dict, prefix: str = "") -> str:
    cur = a.get("currency") or ""
    zone = a.get("entry_zone") or [a.get("entry"), a.get("entry")]
    src = f"{prefix}alerts/cards/{(a.get('id') or '').replace(':', '_')}.png"
    checks = a.get("checklist") or []
    cond = "".join(f"<li class='{'ok' if c.get('ok') else 'no'}'>{esc(c.get('name'))}</li>" for c in checks)
    os_icon = check_icon(a.get("oversold"), "과매도")
    ob_icon = check_icon(a.get("overbought"), "과매수")
    return f'''<article class="ja-card" id="alert-{esc(a["id"])}" data-alert="{esc(a["id"])}" data-grade="{esc(a.get("grade") or "")}" data-entry="{a.get("entry") or ""}" data-stop="{a.get("stop") or ""}">
<header><b>{esc(a.get("name") or a.get("symbol"))}</b><span class="ja-grade">{esc(a.get("grade") or "-")}</span>{os_icon}{ob_icon}</header>
<p class="ja-say">{esc(a.get("response") or "")}</p>
<dl><div><dt>진입</dt><dd>{esc(price(zone[0], cur))}~{esc(price(zone[1], cur))}</dd></div>
<div><dt>틀린 가격</dt><dd>{esc(price(a.get("stop"), cur))}</dd></div>
<div><dt>1차 목표</dt><dd>{esc(price(a.get("target"), cur))}</dd></div></dl>
<div class="ja-act">
<button type="button" data-ja="enter">진입함</button><button type="button" data-ja="pass">패스</button>
<button type="button" data-ja="take">익절</button><button type="button" data-ja="stop">손절</button>
<button type="button" data-ja="hold">보유 중</button>
</div>
<details class="ja-more"><summary>자세히</summary>
<img src="{esc(src)}" alt="">
<p class="ja-sub">어떤 조건이 맞았나</p>
<ul class="ja-cond">{cond}</ul>
<p class="ja-sub">{esc(a.get("size_rule") or "")}</p>
<p class="ja-size" data-size></p>
</details></article>'''


def watch_row(w: dict) -> str:
    icons = check_icon(w.get("oversold"), "과매도") + check_icon(w.get("overbought"), "과매수")
    if not icons:
        return ""
    return f'<div class="ja-watch"><b>{esc(w.get("name") or w.get("symbol"))}</b>{icons}</div>'


def block(site: str, market: str | None = None) -> str:
    if site == "oco":
        data = load(OUT / "alerts" / "latest.json")
        stats = (data or {}).get("backtest")
        prefix, key, calc, strip = "", "ocotamAlertLog", "ocotamCalc", "alerts/market.png"
    else:
        data = load(OUT / "ojutam" / "alerts" / "latest.json")
        stats = ((data or {}).get("backtest") or {}).get(market or "kr")
        prefix = "../" if market == "us" else ""
        key = "ojutamAlertLogUS" if market == "us" else "ojutamAlertLogKRX"
        calc = "ojutamCalcUS" if market == "us" else "ojutamCalc"
        strip = f"{prefix}alerts/market.png"
    css = f'<style id="alert-home-style">{(HERE / "alert_home.css").read_text(encoding="utf-8")}</style>'
    js = (HERE / "alert_home.js").read_text(encoding="utf-8")
    if not data:
        return f'{css}<section class="ja" id="oh-alerts"><h2>판단 알림</h2><p>다음 스캔 뒤에 생겨요.</p></section>'
    alerts = data.get("alerts") or []
    watch = data.get("watch") or []
    blocked = data.get("blocked") or []
    if site == "oju" and market:
        alerts = [a for a in alerts if a.get("market") == market]
        watch = [w for w in watch if w.get("market") == market]
        blocked = [b for b in blocked if b.get("market") == market]
    cards = "".join(card(a, prefix) for a in alerts) or "<p class='ja-sub'>지금은 판단 알림이 없어요.</p>"
    watches = "".join(watch_row(w) for w in watch[:20])
    forbid = "".join(f"<li><b>{esc(b.get('name') or b.get('symbol'))}</b> 매수 금지</li>" for b in blocked[:8])
    core = "".join(f"<li><b>{esc(n)}</b> {esc(t)}</li>" for _, n, t in CORE_ORDER)
    entry = "".join(f"<li><b>{esc(n)}</b> {esc(t)}</li>" for _, n, t in ENTRY_ORDER)
    filt = "".join(f"<li><b>{esc(n)}</b> {esc(t)}</li>" for _, n, t in FILTER_ORDER)
    return f'''{css}<section class="ja" id="oh-alerts" data-store="{key}" data-calc="{calc}" data-site="{site}">
<div class="ja-head"><h2>판단 알림</h2>
<label>잃어도 되는 비율 <input id="jaRisk" type="text" inputmode="decimal" value="1">%</label></div>
<details class="ja-fold"><summary>시장 3종</summary><img class="ja-strip" src="{esc(strip)}" alt="코스피, 나스닥, 비트코인"></details>
<details class="ja-fold"><summary>조건</summary>
<p class="ja-sub">핵심</p><ol>{core}</ol>
<p class="ja-sub">진입 규칙</p><ol>{entry}</ol>
<p class="ja-sub">보조 거름망</p><ol>{filt}</ol>
<p class="ja-sub">20·50일선과 거래량은 등급에만 반영해요.</p></details>
<details class="ja-fold"><summary>과거 성적</summary>{backtest_block(stats)}</details>
<div class="ja-grid">{cards}</div>
{f"<details class='ja-fold'><summary>과매도·과매수</summary><div class='ja-watchs'>{watches}</div></details>" if watches else ""}
{f"<details class='ja-fold'><summary>매수 금지</summary><ul>{forbid}</ul></details>" if forbid else ""}
<details class="ja-fold ja-log"><summary>내가 누른 기록</summary>
<div class="ja-tally" id="jaTally"></div>
<button type="button" id="jaCsv">기록 CSV 받기</button></details>
</section><script>{js}</script>'''
