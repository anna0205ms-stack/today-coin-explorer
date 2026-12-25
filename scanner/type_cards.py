#!/usr/bin/env python3
"""유형 화면(A~H, P1~P4)의 차트 카드. 그림 모양과 색은 메인 화면(guide/picture.mjs)과 같게 맞춘다."""
from __future__ import annotations

import html
import math
from datetime import datetime, timedelta, timezone

GREEN, RED, NOW, STOP, GOAL, WALL, MUTED = "#4df5ae", "#ff7468", "#ffd23f", "#c7a6ff", "#ff9d94", "#66cbff", "#bddccd"
BARS = 60
W, H, R, T, B = 440, 262, 118, 8, 20
TONE = {"진입 검토": "g", "조건부 진입": "y", "확인 대기": "y", "재탈환 확인": "y", "재지지 확인 대기": "y", "추격 금지": "r", "구조 무효": "r", "목표 접근·익절 우선": "p", "익절 우선": "p"}
# 유형별 "이런 모양을 찾아요" 예시 그림: 가격 흐름(왼쪽 → 오른쪽, 0~100), 노리는 점, 색칠할 구간. 실제 시세가 아니다.
SHAPES = {
    "A": ([(0, 14), (14, 24), (22, 20), (48, 90), (62, 62), (70, 68), (78, 58), (100, 92)], 6, (52, 66)),
    "B": ([(0, 95), (28, 26), (38, 42), (48, 22), (58, 38), (68, 24), (100, 66)], 5, (17, 30)),
    "C": ([(0, 30), (12, 56), (24, 32), (36, 56), (48, 36), (64, 84), (78, 60), (100, 94)], 6, (54, 64)),
    "D": ([(0, 95), (24, 24), (36, 34), (48, 26), (60, 36), (72, 54), (82, 45), (100, 80)], 6, (40, 50)),
    "E": ([(0, 88), (18, 82), (44, 14), (54, 28), (64, 19), (100, 44)], 4, (10, 24)),
    "F": ([(0, 12), (28, 40), (42, 34), (64, 74), (78, 62), (100, 92)], 4, (58, 76)),
    "G": ([(0, 34), (14, 20), (28, 30), (42, 16), (62, 60), (74, 52), (100, 76)], 5, (50, 82)),
    "H": ([(0, 28), (22, 54), (38, 32), (60, 76), (74, 66), (100, 88)], 4, (46, 64)),
    "P1": ([(0, 46), (15, 56), (30, 44), (45, 56), (60, 45), (78, 55), (100, 47)], None, (40, 60)),
    "P2": ([(0, 86), (22, 78), (46, 18), (62, 26), (74, 20), (100, 54)], None, (12, 90)),
    "P3": ([(0, 18), (30, 24), (55, 30), (72, 60), (82, 56), (100, 92)], None, None),
    "P4": ([(0, 24), (18, 86), (38, 14), (58, 88), (78, 18), (100, 60)], None, (10, 92)),
}


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def num(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def show(value) -> str:
    """가격을 짧게. 1000 이상은 정수, 그 아래는 유효숫자 4자리."""
    v = num(value)
    if v is None:
        return "-"
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    if v == 0:
        return "0"
    text = f"{v:.{max(0, 3 - math.floor(math.log10(abs(v))))}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def show_range(values) -> str:
    v = sorted(x for x in map(num, values or []) if x is not None)
    return "-" if not v else show(v[0]) if show(v[0]) == show(v[-1]) else f"{show(v[0])} ~ {show(v[-1])}"


def day_label(stamp, hours: int) -> str:
    """업비트는 한국 시각 문자열, 바이낸스는 봉이 끝나는 시각(ms)이다. 둘 다 봉이 시작한 날로 적는다."""
    if isinstance(stamp, (int, float)):
        zone = timezone.utc if hours == 24 else timezone(timedelta(hours=9))
        d = datetime.fromtimestamp((stamp + 1) / 1000, zone) - timedelta(hours=hours)
        return f"{d.month}/{d.day}"
    try:
        return f"{int(str(stamp)[5:7])}/{int(str(stamp)[8:10])}"
    except ValueError:
        return ""


def marks(row: dict, pattern: str = "") -> tuple[list, list]:
    """(선 목록, 색칠할 구간 목록). 값이 없으면 그리지 않는다."""
    lines, zones = [], []
    entry = sorted(x for x in map(num, row.get("entry") or []) if x is not None)
    if entry:
        zones.append((entry[-1], entry[0], GREEN + "33"))
        lines.append((entry[-1], "살 구간", "#8dfbcb"))
        if entry[0] != entry[-1]:
            lines.append((entry[0], "", "#8dfbcb"))
    kind = row.get("type")
    if pattern.startswith("P"):
        day = (row.get("charts") or {}).get("day") or []
        if len(day) >= 20:
            lines.append((max(float(x[2]) for x in (day[-21:-1] if len(day) >= 21 else day[-20:])), "20일 고점", WALL))
            lines.append((min(float(x[3]) for x in day[-7:]), "7일 저점", WALL))
    else:
        wall = (row.get("g_supply_low"), row.get("g_supply_high")) if kind == "G" else (row.get("h_zone_low"), row.get("h_zone_high")) if kind == "H" else (None, None)
        if kind == "F" and not str(row.get("market") or "").startswith("KRW-"):  # 업비트 F형의 글로벌 매물대는 달러라 원화 차트에 그리지 않는다
            wall = ((row.get("global_zone") or {}).get("lower"), (row.get("global_zone") or {}).get("upper"))
        low, high = map(num, wall)
        if low is not None and high is not None:
            zones.append((high, low, WALL + "2b"))
            lines += [(high, "", WALL), (low, "", WALL)]
    targets = row.get("targets") or []
    lines += [(num(row.get("stop")), "손절", STOP), (num(targets[0]) if targets else None, "목표", GOAL), (num(row.get("price")), "지금", NOW)]
    return [x for x in lines if x[0] is not None], zones


def picture(name: str, rows: list, lines: list, zones: list, hours: int = 24) -> str:
    """캔들 60개와 가격선. 캔들 범위에서 너무 먼 선은 그림이 납작해지므로 빼고, 숫자 칸에서만 보여준다."""
    rows = [r for r in (rows or [])[-BARS:] if all(num(v) is not None for v in r[1:5])]
    if len(rows) < 5:
        return '<div class="tc-none">차트를 아직 받지 못했어요</div>'
    lo, hi = min(r[3] for r in rows), max(r[2] for r in rows)
    span = (hi - lo) or hi * .01 or 1
    lines = [x for x in lines if lo - span * .4 <= x[0] <= hi + span * .4]
    lo, hi = min([lo, *(x[0] for x in lines)]), max([hi, *(x[0] for x in lines)])
    gap = ((hi - lo) or span) * .03
    lo, hi = lo - gap, hi + gap
    y = lambda p: round(T + (hi - p) / (hi - lo) * (H - T - B), 1)
    plot, n = W - R, len(rows)
    step = plot / n
    w = round(max(1.5, step * .64), 1)
    path = {True: [], False: []}
    for i, (_, o, h, l, c, *_rest) in enumerate(rows):
        x = round((i + .5) * step, 1)
        top = y(max(o, c))
        path[c >= o].append(f"M{x} {y(h)}V{y(l)}M{round(x - w / 2, 1)} {top}h{w}V{max(round(top + .8, 1), y(min(o, c)))}h-{w}z")
    body, wall = [], None
    for high, low, color in zones:
        high, low = min(high, hi), max(low, lo)
        if high > low:
            body.append(f'<rect width="{plot}" y="{y(high)}" height="{max(2, round(y(low) - y(high), 1))}" fill="{color}"/>')
            if color.startswith(WALL):
                wall = min(H - B - 4, max(T + 12, y(high) + 14))
    for up, color in ((True, GREEN), (False, RED)):
        if path[up]:
            body.append(f'<path d="{"".join(path[up])}" stroke="{color}" fill="{color}" stroke-width=".9"/>')
    for p, text, color in lines:
        if not text:
            body.append(f'<path d="M0 {y(p)}H{plot}" fill="none" stroke="{color}" stroke-dasharray="4 3"/>')
    if wall:
        body.append(f'<text x="5" y="{wall:.1f}" fill="{WALL}" stroke="#04150f" stroke-width="4" paint-order="stroke">매물대</text>')
    named = sorted(([y(p), p, text, color] for p, text, color in lines if text), key=lambda x: x[0])
    at = []
    for item in named:
        at.append(max(item[0], at[-1] + 16 if at else T + 6))
    limit = H - 6
    for i in range(len(at) - 1, -1, -1):
        at[i] = min(at[i], limit)
        limit = at[i] - 16
    for (yy, p, text, color), pos in zip(named, at):
        now = text == "지금"
        dash = "" if now else ' stroke-dasharray="4 3"'
        fit = f' textLength="{R - 10}" lengthAdjust="spacingAndGlyphs"' if len(f"{text} {show(p)}") > 14 else ""
        body.append(f'<path d="M0 {yy}H{plot}L{plot + 6} {pos:.1f}" fill="none" stroke="{color}" stroke-width="{1.7 if now else 1.1}"{dash}/><text x="{plot + 8}" y="{pos + 4:.1f}" fill="{color}"{fit}>{text} {show(p)}</text>')
    for i, x, anchor in ((0, 2, "start"), (n // 2, round((n // 2 + .5) * step, 1), "middle"), (n - 1, plot - 2, "end")):
        body.append(f'<text x="{x}" y="{H - 5}" text-anchor="{anchor}" fill="{MUTED}">{day_label(rows[i][0], hours)}</text>')
    return f'<svg class="tc-pic" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(name)} {"일봉" if hours == 24 else "4시간봉"} 차트" font-size="12.5" font-weight="700">{"".join(body)}</svg>'


def shape(key: str, color: str) -> str:
    points, buy, band = SHAPES[key]
    xy = lambda p: (round(10 + p[0] * 2.2, 1), round(106 - p[1], 1))
    parts = []
    if band:
        parts.append(f'<rect x="4" width="232" y="{106 - band[1]}" height="{band[1] - band[0]}" rx="4" fill="{color}" opacity=".2"/>')
    parts.append(f'<polyline points="{" ".join(f"{a},{b}" for a, b in map(xy, points))}" fill="none" stroke="{color}" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>')
    if buy is not None:
        a, b = xy(points[buy])
        parts.append(f'<circle cx="{a}" cy="{b}" r="7" fill="{NOW}" stroke="#04150f" stroke-width="3"/>')
    return f'<svg viewBox="0 0 240 112" role="img" aria-label="{key}형 예시 모양">{"".join(parts)}</svg>'


def ruler(row: dict) -> str:
    """손절과 목표 사이에서 지금 가격이 어디쯤인지. 둘 중 하나라도 없으면 그리지 않는다."""
    stop, price = num(row.get("stop")), num(row.get("price"))
    goal = num((row.get("targets") or [None])[0])
    if stop is None or goal is None or not price or goal <= stop:
        return ""
    at = lambda v: round(min(1, max(0, (v - stop) / (goal - stop))) * 100, 1)
    entry = sorted(x for x in map(num, row.get("entry") or []) if x is not None)
    zone = f'<em style="left:{min(98, at(entry[0]))}%;width:{max(2, round(at(entry[-1]) - at(entry[0]), 1))}%"></em>' if entry else ""
    left = f"손절까지 {(stop / price - 1) * 100:.1f}%" if price > stop else "손절 가격 아래"
    right = f"목표까지 +{(goal / price - 1) * 100:.1f}%" if price < goal else "목표 가격 도착"
    return f'<div class="tc-ruler"><div>{zone}<i style="left:{at(price)}%"></i></div><p><span>{left}</span><span>{right}</span></p></div>'


CSS = """
.tc-stop{display:flex;align-items:center;gap:12px;margin:0 0 14px;padding:10px 16px;border:2px solid #ff7468;border-radius:16px;background:#3a1512;color:#ffe3df}.tc-stop b{margin-right:10px;font-size:18px;color:#ff9d94}.tc-stop i{flex:none;width:22px;height:22px;border-radius:50%;background:#ff7468}
.tc-hero{display:grid;grid-template-columns:270px minmax(0,1fr) 120px;gap:20px;align-items:center;padding:14px 18px!important;margin:0 0 14px!important}.tc-shape{padding:8px;border-radius:12px;background:#04150f}.tc-shape svg{display:block;width:100%}.tc-shape small{display:block;text-align:center;color:#bddccd;font-size:12px}
.tc-hero h2{margin:0 0 4px;font-size:21px}.tc-hero .tc-flow{margin:0 0 10px;color:#f4fff8;font-size:15px}.tc-hero dl{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:0}.tc-hero dl div{padding:8px 11px;border-radius:10px;background:#04150f80}.tc-hero dt{font-size:12.5px;font-weight:700;color:var(--accent)}.tc-hero dd{margin:2px 0 0;font-size:13.5px;line-height:1.45}.tc-hero>img{width:120px;height:120px;object-fit:contain}
.tc-tools{padding:14px 16px!important;margin:0 0 14px!important;display:grid;gap:10px}.tc-tools .filters,.tc-tools .search-bar{margin:0}.tc-tools .filter{min-height:40px;font-size:14px}.tc-tools .toolbar{gap:10px 14px}.tc-tools .toolbar>.filters{flex:1 1 auto}.tc-tools .search-bar{flex:0 1 380px}.tc-switch{display:flex;gap:4px;padding:4px;border-radius:999px;background:#04150f}.tc-switch button{min-height:36px;padding:0 16px;border:0;border-radius:999px;background:none;color:#bddccd;font:inherit;font-weight:700;cursor:pointer}.tc-switch button.active{background:#4df5ae;color:#06241b}
.tc-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,400px),1fr));gap:14px;align-items:start}.tc-grid>.empty{grid-column:1/-1;padding:46px 14px;border:2px dashed #2c7259;border-radius:16px;text-align:center;font-size:16px;color:#bddccd}
.tc-card{display:grid;gap:10px;min-width:0;padding:14px;border:2px solid #2c7259;border-radius:16px;background:#0f3b2e}.tc-card.g{border-color:#4df5ae}.tc-card header{display:flex;align-items:center;justify-content:flex-start;gap:8px;min-width:0}.tc-card header>div{min-width:0;flex:1}.tc-card header b{display:block;font-size:18px;line-height:1.25;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.tc-card header small{display:block;color:#bddccd;font-size:12.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tc-card .star{flex:none;width:40px;height:40px;margin:-4px 0 -4px -8px;font-size:25px;color:#bddccd}.tc-card .star.on{color:#ffd23f}
.tc-chip{flex:none;padding:4px 11px;border-radius:20px;background:#2c7259;color:#f4fff8;font-size:13px;font-weight:700;white-space:nowrap}.tc-chip.g{background:#4df5ae;color:#06241b}.tc-chip.y{background:#ffd23f;color:#2b2200}.tc-chip.r{background:#ff7468;color:#2a0703}.tc-chip.p{background:#c7a6ff;color:#1d0b38}.tc-chip.off{background:none;color:#4df5ae;box-shadow:inset 0 0 0 1px #4df5ae}
.tc-chart{display:block;width:100%;padding:0;border:0;border-radius:10px;background:#04150f;color:inherit;font:inherit;cursor:zoom-in}.tc-pic{display:block;width:100%;height:auto;border-radius:10px;background:#04150f}.tc-none{display:grid;place-items:center;aspect-ratio:440/262;color:#bddccd}.tc-chart [data-tf="4h"]{display:none}.tc-h4 .tc-chart [data-tf="4h"]{display:block}.tc-h4 .tc-chart [data-tf="day"]{display:none}
.tc-ruler>div{position:relative;height:10px;border-radius:6px;background:linear-gradient(90deg,#c7a6ff88,#ffffff1c 30% 70%,#ff9d9488)}.tc-ruler em{position:absolute;top:0;bottom:0;border-radius:4px;background:#4df5ae}.tc-ruler i{position:absolute;top:-4px;bottom:-4px;width:5px;margin-left:-2px;border-radius:3px;background:#ffd23f;box-shadow:0 0 0 2px #0f3b2e}.tc-ruler p{display:flex;justify-content:space-between;margin:6px 0 0;font-size:13px;font-weight:700}.tc-ruler span:first-child{color:#d6bfff}.tc-ruler span:last-child{color:#ff9d94}
.tc-nums{display:flex;flex-wrap:wrap;gap:6px;margin:0}.tc-nums div{flex:1 1 auto;min-width:0;padding:6px 9px;border-radius:9px;background:#04150f80}.tc-nums dt{font-size:12px;color:#bddccd}.tc-nums dd{margin:0;font-size:14px;font-weight:700;overflow-wrap:anywhere}.tc-nums .g dd{color:#4df5ae}.tc-nums .p dd{color:#d6bfff}.tc-nums .r dd{color:#ff9d94}
.tc-next{margin:0;font-size:14px;line-height:1.5}.tc-next b{color:#ffd23f}.tc-more summary{min-height:40px;display:flex;align-items:center;justify-content:center;border-radius:10px;background:#1d6a50;font-size:14px;font-weight:700;cursor:pointer;list-style:none}.tc-more summary::-webkit-details-marker{display:none}.tc-more[open] summary{margin-bottom:10px}.tc-more .reason{margin:0;font-size:13.5px;line-height:1.65}
.tc-big{width:min(1240px,96vw);max-width:none;max-height:94vh;padding:16px;border:2px solid #2c7259;border-radius:18px;background:#0f3b2e;color:#f4fff8;overflow:auto}.tc-big::backdrop{background:#020b08d9}.tc-big header{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px}.tc-big header b{font-size:21px}.tc-big header button{min-height:42px;padding:0 18px;border:0;border-radius:11px;background:#4df5ae;color:#06241b;font:inherit;font-weight:700;cursor:pointer}#tcBigBody{display:grid;grid-template-columns:1fr 1fr;gap:14px}#tcBigBody h3{margin:0 0 6px;font-size:15px}
.tc-help{margin:18px 0 0}
@media(max-width:1000px){.tc-hero{grid-template-columns:220px minmax(0,1fr)}.tc-hero>img{display:none}.tc-hero dl{grid-template-columns:1fr}}
@media(max-width:700px){.tc-card header{flex-direction:row;align-items:center;text-align:left}.tc-hero{display:block;padding:12px!important}.tc-hero::after{content:"";display:block;clear:both}.tc-shape{float:left;width:112px;box-sizing:border-box;margin:0 11px 6px 0;padding:5px}.tc-shape small{display:none}.tc-hero h2{font-size:18px}.tc-hero .tc-flow{font-size:13.5px;margin:0 0 8px}.tc-hero dl{clear:both;gap:4px}.tc-hero dl div{display:flex;gap:9px;padding:5px 9px}.tc-hero dt{flex:none;width:50px}.tc-hero dd{margin:0;font-size:13px}.tc-tools{padding:10px!important}.tc-tools .search-bar{flex:1 1 100%}.tc-tools .toolbar>.filters{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;width:100%}.tc-tools .filter{flex:none}.tc-card{padding:11px}.tc-nums div{flex-basis:40%}#tcBigBody{grid-template-columns:1fr}}
"""

DIALOG = '<dialog class="tc-big" id="tcBig"><header><b id="tcBigName"></b><button type="button" onclick="document.getElementById(\'tcBig\').close()">닫기</button></header><div id="tcBigBody"></div></dialog>'
SCRIPT = """<script>
function setFrame(tf,b){document.getElementById("typeTable").classList.toggle("tc-h4",tf==="4h");document.querySelectorAll(".tc-switch button").forEach(x=>{x.classList.toggle("active",x===b);x.setAttribute("aria-pressed",x===b)})}
function openBig(b){const d=document.getElementById("tcBig"),body=document.getElementById("tcBigBody");document.getElementById("tcBigName").textContent=b.dataset.name;body.textContent="";[["day","일봉 · 큰 흐름"],["4h","4시간봉 · 가까운 흐름"]].forEach(([k,t])=>{const s=document.createElement("section"),h=document.createElement("h3"),c=b.querySelector('[data-tf="'+k+'"]').cloneNode(true);h.textContent=t;s.append(h,c);body.append(s)});d.showModal()}
document.getElementById("tcBig").addEventListener("click",e=>{if(e.target.id==="tcBig")e.target.close()});
</script>"""


def banner(gate) -> str:
    """비트코인 신호등이 막고 있을 때만 맨 위에 알린다. 후보의 차트 판정은 바꾸지 않는다."""
    if not gate or not gate.get("reason"):
        return ""
    return f'<section class="tc-stop"><i aria-hidden="true"></i><div><b>지금은 새로 사지 않기</b>{esc(gate["reason"])}. 아래는 모양을 비교하는 용도로만 보세요.</div></section>'


def card(row: dict, key: str, stage: str, tags: str, remain: str, detail: str, blocked: bool, search: str) -> str:
    action = str(row.get("action") or "진입가 대기")
    tone = TONE.get(action, "")
    if tone == "g" and blocked:
        tone = "off"
    market, name = str(row.get("market") or ""), str(row.get("name") or row.get("market") or "")
    lines, zones = marks(row, key)
    charts = row.get("charts") or {}
    pics = "".join(f'<span data-tf="{tf}">{picture(name, charts.get(tf), lines, zones, hours)}</span>' for tf, hours in (("day", 24), ("4h", 4)))
    goal = (row.get("targets") or [None])[0]
    rr = num(row.get("rr"))
    figures = "".join(f'<div class="{c}"><dt>{n}</dt><dd>{v}</dd></div>' for n, v, c in (
        ("살 구간", show_range(row.get("entry")), "g"), ("손절", show(row.get("stop")), "p"), ("1차 목표", show(goal), "r"), ("손익비", f"{rr:g}배" if rr is not None and rr > 0 else "-", "")) if v != "-")
    sub = " · ".join(x for x in (esc(market) if market != name else "", stage, tags) if x)
    return (f'<article class="tc-card {tone}" data-stage="{esc(row.get("d_stage") or "-")}" data-action="{esc(action)}" data-search="{search}">'
            f'<header><button type="button" class="star" data-market="{esc(market)}" data-type="{esc(row.get("type") or "")}" aria-label="{esc(name)} 관심 등록" onclick="togglePin(this.dataset.market,this)">☆</button>'
            f'<div><b>{esc(name)}</b><small>{sub}</small></div><span class="tc-chip {tone}">{esc(action)}</span></header>'
            f'<button type="button" class="tc-chart" data-name="{esc(name)}" aria-label="{esc(name)} 차트 크게 보기" onclick="openBig(this)">{pics}</button>'
            f'{ruler(row)}<dl class="tc-nums">{figures}</dl><p class="tc-next"><b>다음 확인</b> {remain}</p>'
            f'<details class="tc-more"><summary>자세히</summary>{detail}</details></article>')
