"""첫 화면에 얹는 거름망 화면: 맨 위 지수 차트와 신호등, 거름망 통과 종목, 모의 매매 성적. picks.json이 없으면 아무것도 바꾸지 않는다."""
from __future__ import annotations

import html
import re

LIGHT = {
    "CLEAR": "새로 사지 않기 · 대부분 정리할 자리", "TRIM": "새로 사지 않기 · 나눠서 정리할 자리", "RISK": "새로 사지 않기 · 박스가 아래로 깨졌어요",
    "BREAK": "쫓아 사지 않기 · 박스 위로 나갔어요", "NONE": "판단 보류 · 뚜렷한 박스가 없어요", "NORMAL": "종목별로 보기",
}
US_PAST = (("나스닥100 그냥 들기", 13.7, -54), ("S&amp;P500 그냥 들기", 10.7, -55), ("튼튼한 종목 20개 고르기", 6.5, -41), ("급락 되돌림(국장 규칙)", 0.9, -16))  # research/us-test
COLOR = {"red": "#f0564a", "yellow": "#ffd23f", "green": "#22c36b"}
esc = lambda v: html.escape(str(v), quote=True)
won = lambda v: f"{v:,.0f}"
pct = lambda v: f'<b class="{"up" if v >= 0 else "dn"}">{v:+.1f}%</b>'
md = lambda d: f"{int(d[4:6])}/{int(d[6:])}"

CSS = """<style id="ojutam-filter-style">
.cockpit.oh-chart{margin-bottom:22px}.of-two{display:grid;grid-template-columns:1fr 1fr;gap:12px}.of-two .index-chart{min-width:0;margin:0}.of-two .live-index-chart{height:300px!important}
.of-s{display:flex;align-items:center;gap:9px;margin:10px 0 8px;font-weight:800;font-size:15px;color:#f4fff8}.of-s i{flex:none;width:20px;height:20px;border-radius:50%;box-shadow:0 0 0 4px #ffffff1c}
.of-p{position:relative;height:10px;border-radius:9px;margin:0 4px 6px;background:linear-gradient(90deg,#22c36b 15%,#33463d 15% 70%,#f0564a 70%)}.of-p b{position:absolute;top:-4px;width:18px;height:18px;margin-left:-9px;border-radius:50%;background:#fff;border:4px solid #06241b}.of-z{display:flex;justify-content:space-between;font-size:12px;color:#bddccd;margin:0 4px 10px}
.of-steps{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 12px;font-size:13px;color:var(--mute)}.of-steps span{padding:4px 11px;border:1.5px solid var(--line);border-radius:99px}.of-steps b{color:var(--ink)}
.of-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr));gap:12px}.of-card{display:grid;gap:10px;padding:14px;border:2px solid var(--mint);border-radius:18px;background:var(--card);min-width:0}
.of-h{display:flex;justify-content:space-between;gap:10px}.of-h h3{margin:0;font-size:18px}.of-h small{color:var(--mute);font-size:12.5px}.of-h>div:last-child{text-align:right;white-space:nowrap}.of-h>div:last-child b{display:block;font-size:14px}.of-h>div:last-child strong{font-size:17px}
.of-card svg{display:block;width:100%;height:auto;border-radius:12px;background:#0a2c22}.of-plan{display:grid;gap:5px;font-size:14px;line-height:1.45}.of-plan b{color:var(--sun);margin-right:6px}
.of-act{display:grid;grid-template-columns:1fr 1fr;gap:8px}.of-act button,.of-act a{min-height:46px;display:flex;align-items:center;justify-content:center;border:2px solid var(--line);border-radius:12px;background:transparent;color:var(--ink);font:700 14px inherit;font-family:inherit;cursor:pointer}.of-act button{border-color:var(--sun);color:var(--sun)}
.of-wait{margin-top:12px!important;font-size:14px;line-height:1.6;color:var(--mute)}.of-paper .of-big{font-size:30px;font-weight:900;line-height:1.2;margin:6px 0}.of-paper svg{display:block;width:100%;height:auto;margin:10px 0;border-radius:12px;background:#0a2c22}.of-us table{width:100%;border-collapse:collapse;font-size:13.5px;margin:12px 0}.of-us td,.of-us th{padding:6px 4px;border-top:1px solid var(--line);text-align:right}.of-us td:first-child,.of-us th:first-child{text-align:left}.of-us a{color:var(--sun);text-decoration:underline}.of-paper ul{margin:8px 0;padding:0;list-style:none;font-size:13.5px;line-height:1.7}
@media(max-width:760px){.of-two{grid-template-columns:minmax(0,1fr)}.of-two .live-index-chart{height:230px!important}}
</style>"""


def candles(x: dict) -> str:
    bars, w, h = x["bars"], 340, 170
    lo, hi = min([b[3] for b in bars] + [x["stop"]]), max(b[2] for b in bars)
    y = lambda v: 8 + (hi - v) / ((hi - lo) or 1) * (h - 16)
    step = (w - 12) / len(bars)
    cx = lambda i: 6 + step * (i + .5)
    out = [f'<rect x="0" y="{y(x["top"]):.1f}" width="{w}" height="{max(2, y(x["bottom"]) - y(x["top"])):.1f}" fill="#22c36b44"/>']
    for i, (_, o, t, b, c) in enumerate(bars):
        col = "#20dfa4" if c >= o else "#ff514c"
        out.append(f'<path d="M{cx(i):.1f} {y(t):.1f}V{y(b):.1f}" stroke="{col}"/><rect x="{cx(i) - step * .36:.1f}" y="{y(max(o, c)):.1f}" width="{step * .72:.1f}" height="{max(1, abs(y(o) - y(c))):.1f}" fill="{col}"/>')
    ma = [(i, sum(b[4] for b in bars[i - 19:i + 1]) / 20) for i in range(19, len(bars))]
    out.append('<path fill="none" stroke="#ffd23f" stroke-width="1.8" d="M' + "L".join(f"{cx(i):.1f} {y(v):.1f}" for i, v in ma) + '"/>')
    out.append(f'<path d="M0 {y(x["stop"]):.1f}H{w}" stroke="#ff7468" stroke-width="1.6" stroke-dasharray="5 4"/>')
    out.append(f'<path d="M0 {y(x["hi"]):.1f}H{w}" stroke="#7fb8ff" stroke-width="1.6" stroke-dasharray="5 4"/>')
    j = next((i for i, b in enumerate(bars) if b[0] == x["rev"]), None)
    if j is not None:
        ty = min(h - 3, y(bars[j][3]) + 14)
        out.append(f'<path d="M{cx(j):.1f} {ty - 11:.1f}l5 9h-10z" fill="#fff"/>')
    return f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(x["n"])} 최근 60일 봉차트. 초록 띠는 지지선, 빨간 점선은 손절가, 파란 점선은 전고점, 노란 선은 20일선">{"".join(out)}</svg>'


def pick_card(x: dict) -> str:
    line = f'지금 20일선 {won(x["ma"])}원'
    sell = f"20일선 아래로 마감하면 다음 날 아침 ({line})" if x["p"] >= x["ma"] else f"산 뒤 3거래일이 지나도 20일선 아래면 다음 날 아침 ({line}, 아직 아래예요)"
    risk = (1 - x["stop"] / x["p"]) * 100
    return f'''<article class="of-card"><div class="of-h"><div><h3>{esc(x["n"])}</h3><small>{esc(x["c"])} · 튼튼함 상위 {max(1, round((1 - x["s"]) * 100))}%</small></div><div><strong>{won(x["p"])}원</strong>{pct(x["chg"])}</div></div>{candles(x)}
<div class="of-plan"><span><b>왜</b>{md(x["rev"])}에 {esc(x["kind"])}에서 반전 캔들, {md(x["conf"])}에 다음 봉이 확인</span><span><b>자리</b>전고점 {won(x["hi"])}원까지 +{(x["hi"] / x["p"] - 1) * 100:.1f}%, 손절까지 -{risk:.1f}% → 먹을 폭이 {x["rr"]:.1f}배</span><span><b>손절</b>{won(x["stop"])}원에 닿으면 (지금보다 -{risk:.1f}%)</span><span><b>팔 때</b>{sell}. 전고점에 닿아도 20일선 위면 계속 들고 가요</span></div>
<div class="of-act"><button type="button" data-buy="{esc(x["c"])}" data-name="{esc(x["n"])}" data-px="{x["p"]:.0f}" data-stop="{x["stop"]:.0f}" data-rule="ma20">샀어요</button><a href="https://www.tradingview.com/chart/?symbol=KRX%3A{esc(x["c"])}" target="_blank" rel="noopener">트레이딩뷰</a></div></article>'''


def picks_block(d: dict) -> str:
    a, b, c, r, n = d["steps"]
    cards = "".join(map(pick_card, d["picks"])) or '<p class="oh-empty">오늘은 거름망을 통과한 종목이 없어요. 없는 날은 쉬는 날이에요.</p>'
    red = [k for k, v in (("코스피", d["light"]["KOSPI"]), ("코스닥", d["light"]["KOSDAQ"])) if v["color"] == "red"]
    note = f' {"·".join(red)}은 빨간불이라 뺐어요.' if red else ""
    tight = ", ".join(f'{esc(x["n"])}({x["rr"]:.1f}배)' for x in d["tight"])
    wait = ", ".join(esc(x["n"]) for x in d["wait"][:12])
    return f'''<section class="of-picks"><div class="oh-head"><div><h2>거름망 통과 {n}종목 <span class="oh-tag">연습용</span></h2><p>자기 지지선에 와서 반전까지 확인됐고, 먹을 폭이 잃을 폭보다 큰(1:1 이상) 종목이에요.{note}</p><p><b>아직 연습용이에요.</b> 2020~26년에는 약 2.5배가 됐지만 2011~19년에는 20%쯤 잃었던 규칙이라, 진짜 돈 대신 모의 매매로 지켜봐요.</p></div></div><div class="of-steps"><span>거래 많은 종목 <b>{a}</b></span><span>튼튼한 종목 <b>{b}</b></span><span>지지선 도착 <b>{c}</b></span><span>신호등+반전 확인 <b>{r}</b></span><span>1:1 자리 <b>{n}</b></span></div><div class="of-grid">{cards}</div>{f'<p class="of-wait">자리가 나빠서 뺀 종목(먹을 폭이 잃을 폭보다 작음): {tight}</p>' if tight else ""}{f'<p class="of-wait">아직 사지 않고 기다리는 종목(지지선 도착, 반전 전): {wait}</p>' if wait else ""}</section>'''


def dip_block(d: dict) -> str:
    """급락 되돌림: 얼마나 한꺼번에 눌렸는지, 오늘이 사는 날인지, 가짜 돈 성적."""
    share, p = d["share"] * 100, d["paper"]
    head = "오늘은 사는 날이에요 (연습용)" if d["on"] else "오늘은 쉬는 날이에요"
    rows = "".join(f'<li><b>{esc(x["n"])}</b> {won(x["p"])}원 {pct(x["chg"])} · 5일선 {won(x["ma5"])}원</li>' for x in d["list"])
    plan = f'<ul>{rows}</ul><p class="oh-note">전체 돈의 20%까지만 써요. 다음 거래일 아침에 사고, 5일선 위로 마감하면 그다음 날 아침에 팔아요. 10일이 지나도 못 올라오면 팔아요.</p>' if d["on"] else ""
    hold = "".join(f'<li>{esc(h["name"])} {pct((h["last"] / h["buy"] - 1) * 100)}{" · 다음 날 팔 차례" if h["exit"] else ""}</li>' for h in p["hold"])
    done = f' 끝난 매매 {p["trades"]}번 중 {p["wins"]}번 벌었어요.' if p["trades"] else ""
    return f'''<section class="oh-perf of-paper of-dip"><h2>급락 되돌림: {head}</h2><p class="oh-note">튼튼한 종목들이 같은 날 한꺼번에 눌렸을 때만 사서 며칠 안에 파는 방법이에요. 혼자만 떨어진 종목은 사지 않아요.</p><div class="of-p" style="background:linear-gradient(90deg,#33463d 40%,#22c36b 40%);margin-top:14px"><b style="left:{min(100, share * 2):.0f}%"></b></div><div class="of-z" style="color:var(--mute)"><span>지금 {share:.0f}% 눌림 ({d["pool"]}종목 중 {d["low"]})</span><span>20%부터 사는 날</span></div>{plan}<ul>{hold}</ul><p class="oh-note">가짜 돈 1,000만 원 → <b>{won(p["money"])}원</b> {pct(p["ret"])} ({md(p["start"])}부터).{done}</p><p class="oh-note">과거 시험에서 승률은 2011~19년 69%, 2020~26년 67%였어요. 1년에 열흘쯤만 나오고, 2022년처럼 잃은 해도 있어요. 미국 주식에서는 같은 규칙이 통하지 않았어요.</p></section>'''


def paper_block(p: dict, money: dict | None = None) -> str:
    curve = [v for _, v in p["curve"]]
    svg = ""
    if len(curve) > 2:
        lo, hi = min(curve), max(curve)
        svg = f'<svg viewBox="0 0 300 90" role="img" aria-label="모의 매매 돈 변화"><path fill="none" stroke="#4df5ae" stroke-width="2.5" d="M' + "L".join(f"{6 + i * 288 / (len(curve) - 1):.1f} {8 + (hi - v) / ((hi - lo) or 1) * 74:.1f}" for i, v in enumerate(curve)) + '"/></svg>'
    hold = "".join(f'<li>{esc(h["name"])} {pct((h["last"] / h["buy"] - 1) * 100)}{" · 다음 날 팔 차례" if h["exit"] else ""}</li>' for h in p["hold"])
    done = f'<p class="oh-note">끝난 매매 {p["trades"]}번 중 {p["wins"]}번 벌었어요.</p>' if p["trades"] else ""
    first = f'{p["days"]}거래일째' if p["days"] else "다음 거래일 아침부터 사기 시작해요"
    best = f'<p class="oh-note">가장 성적이 좋았던 묶음, 돈 나누기 + 급락 되돌림 20%</p><p class="of-big">{won(1e7 * (1 + money["both"] / 100))}원 {pct(money["both"])}</p><p class="oh-note">과거 시험(2011~26년)에서 5.3배, 가장 크게 빠졌을 때 -18%. 코스피는 2.5배, -48%였어요. 세금 전이에요.</p><h3>따로따로 보면</h3>' if money else ""
    return f'''<section class="oh-perf of-paper"><h2>모의 매매 성적</h2>{best}<p class="oh-note">가짜 돈 1,000만 원을 10칸으로 나눠 거름망 종목을 그대로 사고팔아요. {first}.</p><p class="of-big">{won(p["money"])}원</p><div>거름망 {pct(p["ret"])} · 코스피 {pct(p["kospi"])}{" · 돈 나누기 " + pct(money["ret"]) if money else ""}</div>{svg}<ul>{hold}</ul>{done}<p class="oh-note">{md(p["start"])}부터 기록. 한 번 사거나 팔 때 0.15%를 비용으로 뺐어요.</p></section>'''


def box_levels(frames: dict, d: dict) -> dict:
    """차트의 상단·중심·하단 선을 신호등이 쓰는 박스와 같게 맞춘다."""
    for key, name in (("kospi", "KOSPI"), ("kosdaq", "KOSDAQ")):
        box = d["light"][name]["box"]
        if box and key in frames:
            frames[key]["D"]["levels"] = {"high": box["top"], "center": (box["top"] + box["bottom"]) / 2, "low": box["bottom"]}
    return frames


def lights(d: dict) -> dict:
    """국장 차트에 붙일 신호등과 박스 자리."""
    out = {}
    for key, name in (("kospi", "KOSPI"), ("kosdaq", "KOSDAQ")):
        v, bar = d["light"][name], ""
        if box := v["box"]:
            p = max(0, min(100, round(box["pos"] * 100)))
            zone = "매수존" if box["pos"] <= .15 else "매도존" if box["pos"] >= .7 else "가운데"
            bar = f'<div class="of-p"><b style="left:{p}%"></b></div><div class="of-z"><span>박스 저점 {won(box["bottom"])}</span><span>{p}% 자리 · {zone}</span><span>박스 고점 {won(box["top"])}</span></div>'
        out[key] = f'<div class="of-s"><i style="background:{COLOR[v["color"]]}"></i>{LIGHT[v["code"]]}</div>{bar}'
    return out


def trend(frames: dict) -> dict:
    """미장 차트에 붙일 200일선 위치. 국장 신호등은 미국 지수에서 맞지 않아 쓰지 않는다."""
    closes = [r["close"] for r in (frames.get("us100") or {}).get("D", {}).get("rows", [])]
    if len(closes) < 200:
        return {}
    gap = (closes[-1] / (sum(closes[-200:]) / 200) - 1) * 100
    word = f"200일선보다 {gap:.1f}% 위 · 오르는 흐름" if gap >= 0 else f"200일선보다 {-gap:.1f}% 아래 · 서두르지 않는 자리"
    return {"us100": f'<div class="of-s"><i style="background:{COLOR["green" if gap >= 0 else "yellow"]}"></i>{word}</div>', "dxy": '<div class="of-s">달러가 오르면 원화로 산 미국 주식은 조금 덜 빠져요</div>'}


def us_block(m: dict | None) -> str:
    """미장 화면의 결론: 이번 달 미국 몫과, 종목 고르기가 지수를 못 이긴 시험 결과."""
    share = ""
    if m:
        a, b = m["parts"]["us"], m["parts"]["ndx"]
        share = f'<p class="of-big">이번 달 미국 몫 {a + b}%</p><p class="oh-note">1,000만 원이라면 나스닥100에 {b * 10}만 원, S&amp;P500에 {a * 10}만 원이에요. 나머지를 어디에 둘지는 <a href="../">국장 화면의 돈 나누기</a>에 있어요.</p>'
    rows = "".join(f"<tr><td>{n}</td><td>{y}%</td><td>{w}%</td></tr>" for n, y, w in US_PAST)
    return f'''<section class="oh-perf of-paper of-us"><h2>미장은 종목보다 지수예요 <span class="oh-tag buy">돈 넣을 곳은 여기</span></h2>{share}<table><tr><th>2004~2026년, 달러</th><th>1년에</th><th>가장 크게<br>빠졌을 때</th></tr>{rows}</table><p class="oh-note">S&amp;P500에 들었던 종목으로 고르는 방법 28가지를 시험했어요. 위험까지 따지면 지수를 뚜렷하게 이긴 방법이 없었어요. 사라진 회사 자료가 일부 빠져서 종목 성적은 실제보다 좋게 나온 값이에요. 앞으로를 보장하지 않아요.</p></section>'''


def chart_first(text: str, marks: dict, sub: str = "시장이 박스 어디쯤인지 먼저 보고, 아래에서 종목을 골라요.") -> str:
    """지수 차트 묶음을 <main> 맨 위로 올리고 차트마다 설명(marks)을 붙인다."""
    text = re.sub(r"<!--of-->.*?<!--/of-->", "", text, flags=re.S)  # 같은 페이지에 다시 돌려도 겹치지 않게
    mark = lambda t: f"<!--of-->{t}<!--/of-->"
    found = re.search(r'<section class="cockpit oh-chart">.*?</article></section>', text, flags=re.S)
    if not found:
        return text
    top = re.sub(r'<h2>.*?</h2><div class="sub">.*?</div>', lambda _: f'<h2>오늘 시장 중심잡기</h2><div class="sub">{sub}</div>', found[0], count=1, flags=re.S)
    for key, note in marks.items():
        top = top.replace(f'<div id="{key}Chart"', mark(note) + f'<div id="{key}Chart"', 1)
    if '<p class="sub market-help">' in top:
        top = top.replace('<section class="index-chart">', mark('<div class="of-two">') + '<section class="index-chart">', 1).replace('<p class="sub market-help">', mark("</div>") + '<p class="sub market-help">', 1)
    return text.replace(found[0], "", 1).replace("<main>", "<main>" + mark(CSS) + top, 1)
