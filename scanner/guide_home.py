"""오코탐 길라잡이 화면: 비트코인 신호등 → 코인별 박스 그림 → 얼마나 살까 계산기 → 성적표.

scanner/guide/guide.mjs가 만든 outputs/guide/guide.json(지금 판정)과 past.json(지난 봉으로 다시 계산한 성적)만 읽는다.
파일이 없거나 오래되면 신호를 쓰지 않는다. 계산기에 적은 돈은 이 브라우저에만 저장된다.
"""
from __future__ import annotations

import html
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE.parent / "outputs" / "guide"
KST = timezone(timedelta(hours=9))
MAX_AGE_H = 9  # 4시간마다 새로 만든다. 두 번 넘게 빠지면 믿지 않는다.
esc = lambda v: html.escape(str(v), quote=True)

VERDICT = {  # 화면 이름, 색, 보여주는 순서
    "buy": ("살 만한 자리", "g", 0), "held": ("비트 때문에 보류", "y", 1), "third": ("3번째 이상 저점, 안 사기", "r", 2), "skip": ("3번째 이상 저점, 안 사기", "r", 2), "wait": ("매수존, 반전 기다림", "y", 2), "sell": ("20일선 깨짐, 팔 자리", "r", 3),
    "hot": ("위쪽, 들고 가기", "y", 4), "mid": ("기다리는 자리", "n", 5), "break": ("박스 위로 나감", "y", 6), "risk": ("박스 깨짐, 안 사기", "r", 7), "none": ("박스 확인 전", "n", 8),
}


def load(name: str = "guide.json"):
    try:
        return json.loads((OUT / name).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def fresh(guide, now: float | None = None) -> bool:
    return bool(guide) and 0 <= ((now or time.time()) * 1000 - guide["at"]) / 3.6e6 <= MAX_AGE_H


def center_gate(guide=None, now: float | None = None):
    """비트코인 신호등이 새로 사는 것을 막을 때만 (게이트 코드, 이유)를 준다. 자료가 없거나 오래되면 None."""
    guide = load() if guide is None else guide
    if not fresh(guide, now) or not guide.get("block"):
        return None
    return ("BLOCK" if guide["code"] in ("RISK", "DOWN") else "PROTECT", f"비트코인 신호등: {guide['light']['title']}")


def price(v, cur: str) -> str:
    if v is None:
        return "-"
    s = f"{int(v + .5):,}" if v >= 1000 else f"{float(f'{v:.4g}'):.10f}".rstrip("0").rstrip(".")
    return f"${s}" if cur == "$" else f"{s}원" if cur == "원" else f"{s} USDT"


def pct(v) -> str:
    return "-" if v is None else f"{v * 100:+.1f}%"


def when(ms) -> str:
    d = datetime.fromtimestamp(ms / 1000, KST)
    return f"{d.month}/{d.day} {d:%H:%M}"


BUY, SELL = 0.15, 0.7  # scanner/guide/engine.mjs RULES 와 같아야 한다


def support_role(v: dict):
    price, sup, box = v.get("price"), v.get("sup"), v.get("box")
    if not sup or price is None or sup.get("top") is None or sup.get("bottom") is None or sup.get("hide"):
        return None
    if price < sup["bottom"]:
        return "broken"
    if sup["top"] >= price:
        return "testing"
    if box and not box.get("ended") and box.get("top") is not None and sup["top"] > box["top"]:
        return "resistance"
    return "support"


def protected_low(v: dict):
    price, role = v.get("price"), support_role(v)
    if role in ("support", "testing") and v["sup"]["bottom"] < price:
        return v["sup"]["bottom"]
    box = v.get("box") or {}
    if box and not box.get("ended") and box.get("bottom") is not None:
        return box["bottom"]
    return None


def align_levels(v: dict) -> dict:
    """지지선·손절·매수점이 서로 모순되지 않게 고치거나 숨긴다. 스캐너 scanner/guide/levels.mjs 와 같은 규칙."""
    if not v or v.get("price") is None:
        return v
    out = {**v, "box": dict(v["box"]) if v.get("box") else v.get("box"), "sup": dict(v["sup"]) if v.get("sup") else v.get("sup")}
    price, box = out["price"], out.get("box")
    if out.get("sup"):
        out["sup"]["role"] = support_role(out)
    if box and not box.get("ended") and box.get("top") is not None and box.get("bottom") is not None:
        span, box_buy = box["top"] - box["bottom"], box["bottom"] + (box["top"] - box["bottom"]) * BUY
        if out.get("sell") is not None and out.get("buy") is not None and out["buy"] >= out["sell"]:
            out["buy"] = box_buy
        if out.get("buy") is not None and out["buy"] > box["top"]:
            out["buy"] = box_buy
        if out.get("sell") is not None and out.get("buy") is not None and out["buy"] >= out["sell"]:
            out["sell"] = box["bottom"] + span * SELL
    floor = protected_low(out)
    if out.get("bad") is not None and floor is not None and out["bad"] >= floor:
        out["bad"] = floor * 0.995
    if out.get("bad") is not None and out["bad"] >= price:
        out["bad"] = None
    issues = level_issues(out)
    if "support>=price" in issues or "support>high" in issues:
        if out.get("sup"):
            out["sup"]["hide"] = True
    if "stop>=low" in issues or "stop>=price" in issues:
        out["bad"] = None
    if "buy>=sell" in issues or "buy>high" in issues:
        out["buy"] = None
    return out


def shown_levels(v: dict) -> dict:
    aligned = align_levels(v)
    return {**_shown_raw(aligned), "low_label": "예전 저점" if (aligned.get("box") or {}).get("ended") else "저점",
            "high_label": "예전 고점" if (aligned.get("box") or {}).get("ended") else "고점", "v": aligned}


def level_issues(v: dict) -> list:
    return _issues_from_shown(_shown_raw(v))


def _shown_raw(v: dict) -> dict:
    price, box, role = v.get("price"), v.get("box") or {}, support_role(v)
    ended = bool(box.get("ended"))
    support = support_label = support_range = None
    if role == "support":
        support, support_label = v["sup"]["top"], "지지선"
    elif role == "testing":
        support = v["sup"]["bottom"] if price is not None and v["sup"]["bottom"] < price else None
        support_label = "지지선" if support is not None else None
        support_range = (v["sup"]["bottom"], v["sup"]["top"])
    elif role == "broken":
        support, support_label = v["sup"]["top"], "깨진 지지"
    elif role == "resistance":
        support, support_label = v["sup"]["top"], "저항"
    return {
        "price": price, "role": role, "ended": ended, "support": support, "support_label": support_label, "support_range": support_range,
        "low": box.get("bottom"), "high": box.get("top"), "stop": v.get("bad"),
        "buy": None if ended else v.get("buy"), "sell": None if ended else v.get("sell"), "floor": protected_low(v),
    }


def _issues_from_shown(d: dict) -> list:
    issues = []
    if d.get("support_label") == "지지선" and d.get("support") is not None and d.get("price") is not None and d["support"] >= d["price"]:
        issues.append("support>=price")
    if d.get("support_label") == "지지선" and d.get("support") is not None and d.get("high") is not None and not d.get("ended") and d["support"] > d["high"]:
        issues.append("support>high")
    if d.get("stop") is not None and d.get("price") is not None and d["stop"] >= d["price"]:
        issues.append("stop>=price")
    if d.get("stop") is not None and d.get("floor") is not None and d["stop"] >= d["floor"]:
        issues.append("stop>=low")
    if d.get("stop") is not None and d.get("low") is not None and not d.get("ended") and d["stop"] >= d["low"]:
        issues.append("stop>=low")
    if d.get("buy") is not None and d.get("sell") is not None and d["buy"] >= d["sell"]:
        issues.append("buy>=sell")
    if d.get("buy") is not None and d.get("high") is not None and not d.get("ended") and d["buy"] > d["high"]:
        issues.append("buy>high")
    if d.get("sell") is not None and d.get("low") is not None and not d.get("ended") and d["sell"] < d["low"]:
        issues.append("sell<low")
    return list(dict.fromkeys(issues))


def points(v: dict, cur: str) -> str:
    d = shown_levels(v)
    v = d["v"]
    box = v.get("box")
    if not box:
        rows = []
    else:
        rows = [(d["low_label"], d["low"], "g"), (d["high_label"], d["high"], "r")] if d["ended"] else [
            (d["low_label"], d["low"], "g"), ("매수점", d["buy"], "g"), ("매도존", d["sell"], "r"), (d["high_label"], d["high"], "r")]
        rows = [r for r in rows if r[1] is not None]
        if v.get("half") == box.get("top"):  # 바로 위 칸에 전고점으로 이미 나온다
            rows = [r for r in rows if r[0] not in ("고점", "예전 고점")]
    if d["support_label"] and v.get("sup") and v["sup"].get("kind") != "박스 저점":
        if d["support_range"] and d["role"] == "testing":
            if d["support"] is not None:
                rows.insert(0, ("지지선", d["support"], "b"))
            if d["support_range"][1] < (v.get("price") or 0):
                rows.insert(1 if d["support"] is not None else 0, ("지지 구간 위", d["support_range"][1], "b"))
        elif d["support"] is not None:
            rows.insert(0, (d["support_label"], d["support"], "b" if d["support_label"] == "지지선" else "r"))
    if v.get("line") is not None:  # 20일 평균선. 지금 위에 있으면 이 아래로 마감할 때 판다
        rows.append(("파는 선" if (v.get("price") or 0) >= v["line"] else "20일선", v["line"], "o"))
    if v.get("trendLine") is not None:
        rows.append(("50일선", v["trendLine"], "o"))
    if d["stop"] is not None:
        rows.append(("틀린 가격", d["stop"], "p"))
    if not rows:
        return ""
    tail = {"매수점": " 아래", "매도존": " 위"}
    return '<dl class="gd-pt">' + "".join(f'<div class="{c}"><dt>{n}</dt><dd>{esc(price(p, cur))}{tail.get(n, "")}</dd></div>' for n, p, c in rows) + "</dl>"


def notes(v: dict, cur: str) -> str:
    """몇 번째 저점인지와 전고점에서 절반 팔 가격."""
    out, low = "", v.get("low")
    if low:
        n, stop = low["n"], low["n"] >= 3
        say = "깨지기 쉬운 자리예요. 새로 사지 않아요" if stop else "반전 캔들과 다음 봉까지 보고 사요" if n == 2 else "처음 생긴 저점이에요. 다시 오면 2번째예요"
        head = f"지금 {n}번째 저점" if low["now"] and low.get("near", True) else f"{n}번째 저점에서 올라온 상태" if low["now"] else f"다음에 오면 {n}번째 저점"
        out += f'<div class="{"r" if stop else "y" if n == 2 else "g"}"><b>{head}</b><span>{esc(price(low["price"], cur))}. {say}</span></div>'
    if v.get("half") is not None:
        out += f'<div class="h"><b>전고점 {esc(price(v["half"], cur))}</b><span>지금보다 {(v["half"] / v["price"] - 1) * 100:+.1f}%. 닿으면 절반 이상 팔기. 나머지는 20일선 아래로 마감할 때</span></div>'
    elif v.get("line") is not None:
        out += '<div class="h"><b>위에 전고점 없음</b><span>20일선 아래로 마감할 때 팔기</span></div>'
    return f'<div class="gd-note">{out}</div>' if out else ""


def gauge(v: dict) -> str:
    pos = v.get("pos")
    if pos is None or (v.get("box") or {}).get("ended"):
        return ""
    at = min(max(pos, 0), 1) * 100
    return f'<div class="gd-bar" role="img" aria-label="박스 안 위치 {at:.0f}%"><i style="left:{at:.1f}%"></i><span>매수존</span><span>매도존</span></div>'


def coin_card(c: dict, block: bool, past) -> str:
    v, cur = align_levels(c["v"]), c["cur"]
    name, tone, _ = VERDICT[v["verdict"]]
    if v["verdict"] in ("third", "skip") and v.get("low"):
        name = f'{v["low"]["n"]}번째 저점, 안 사기'
    box = v.get("box") or {}
    plan = ""
    if v.get("bad") is not None and v.get("buy") is not None and v["buy"] > v["bad"] and not (v.get("low") or {}).get("stop"):
        live = v["verdict"] in ("buy", "held")
        entry = v["price"] if live else v["buy"]
        state = "now" if v["verdict"] == "buy" and not block else "held" if v["verdict"] == "held" else "later"
        plan = (f'<button type="button" class="gd-go" data-plan="{state}" data-name="{esc(c["name"])}" data-cur="{esc(cur)}" '
                f'data-entry="{entry!r}" data-stop="{v["bad"]!r}" data-key="{esc(c["key"])}">얼마나 살까</button>')
    warn = ""
    if v["verdict"] == "buy" and past and past["buy"]["done"]:
        b = past["buy"]
        warn = f'<p class="gd-warn">지난 성적: 이 신호 {b["done"]}번 중 {b["good"]}번 벌었어요. 한 번에 평균 {pct(b["avg"])}</p>'
    kind = f' · {esc(box["kind"])}{"" if box.get("ref") else " 박스"}' if box else ""
    return (f'<article class="gd-card {tone}" data-v="{v["verdict"]}"><header><b>{esc(c["name"])}</b><small>{esc(c["key"])}{kind}</small>'
            f'<span class="gd-chip {tone}">{name}</span></header>{c.get("svg", "")}<p>{esc(v["why"])}</p>{warn}{notes(v, cur)}{points(v, cur)}{plan}</article>')


def coin_list(guide: dict, ex: str, past, hidden: bool, first: int = 6) -> str:
    coins = sorted((c for c in guide["coins"] if c["ex"] == ex), key=lambda c: VERDICT[c["v"]["verdict"]][2])
    cards = [coin_card(c, guide["block"], past) for c in coins]
    count = {}
    for c in coins:
        key = VERDICT[c["v"]["verdict"]][:2]
        count[key] = count.get(key, 0) + 1
    head = "".join(f'<span class="gd-chip {k[1]}">{k[0]} {n}</span>' for k, n in count.items())
    if VERDICT["buy"][:2] not in count:
        head = '<span class="gd-chip g off">살 만한 자리 0</span>' + head
    more = f'<details class="gd-more"><summary>나머지 {len(cards) - first}개 그림 보기</summary><div class="gd-grid">{"".join(cards[first:])}</div></details>' if len(cards) > first else ""
    body = f'<div class="gd-grid">{"".join(cards[:first])}</div>{more}' if cards else "<p>시세를 받은 코인이 없어요.</p>"
    return f'<div data-gdl="{ex}"{" hidden" if hidden else ""}><div class="gd-count">{head}</div>{body}</div>'


def light_panel(guide: dict) -> str:
    li, v, dom = guide["light"], align_levels(guide["btc"]), guide.get("dominance")
    lamps = "".join(f'<i class="{c}{" on" if li["color"] == c else ""}"></i>' for c in ("red", "yellow", "green"))
    side = ""
    if dom and dom.get("change") is not None:
        ch = dom["change"]
        word = "알트에 불리" if ch >= 0.1 else "알트에 유리" if ch <= -0.1 else "큰 변화 없음"
        side = f'<p class="gd-sub">비트코인 비중(도미넌스) {dom["value"]:.1f}%, 하루 {ch:+.2f}%p. {word}</p>'
    return (f'<section class="gd-light {li["color"]}"><div class="gd-say"><div class="gd-lamp" aria-hidden="true">{lamps}</div><div><small>비트코인 신호등</small>'
            f'<h2 id="gdTitle">{esc(li["title"])}</h2><p id="gdText">{esc(li["text"])}</p></div></div>'
            f'<div class="gd-btc"><div class="gd-now"><span>비트코인</span><b>{esc(price(v["price"], "$"))}</b></div>{gauge(v)}{notes(v, "$")}{points(v, "$")}{side}'
            f'<p class="gd-sub">{when(guide["at"])} 마감 봉 기준, 4시간마다 새로 판정해요. 아래 BTC 시나리오는 더 큰 옛 박스를 봐서 위치가 다르게 나올 수 있어요.</p></div>{v.get("svg", "")}</section>')


def calc_panel(guide: dict) -> str:
    return (f'<section class="gd-box" id="gd-calc" data-block="{int(guide["block"])}"><h2>얼마나 살까</h2><p>틀렸을 때 잃을 돈을 먼저 정하면, 살 금액이 나와요.</p>'
            '<div class="gd-form"><label>코인<select id="gdPick"></select></label>'
            '<label>투자할 전체 돈<span><input id="gdMoney" type="text" inputmode="numeric" autocomplete="off"><em id="gdUnit">원</em></span></label>'
            '<label>한 번에 잃어도 되는 비율<span><input id="gdRisk" type="text" inputmode="decimal" autocomplete="off"><em>%</em></span></label>'
            '<label>살 가격<input id="gdEntry" type="text" inputmode="decimal" autocomplete="off"></label><label>틀린 가격<input id="gdStop" type="text" inputmode="decimal" autocomplete="off"></label></div>'
            '<div class="gd-out" aria-live="polite"><b id="gdAmount">-</b><p id="gdWhy"></p></div>'
            '<p class="gd-sub">수수료는 빠져 있어요. 급락하면 틀린 가격보다 더 낮게 팔릴 수 있어요. 알트는 같이 떨어지니 여러 개를 사면 잃을 돈도 합쳐져요.</p></section>')


def tally(name: str, s: dict, sell: bool = False) -> str:
    if not s["done"]:
        return f'<div><dt>{name}</dt><dd>기록 {s["total"]}번</dd><small>아직 결과가 나온 것이 없어요</small></div>'
    word = "내려갔어요" if sell else "벌었어요"
    tone = ("g" if s["avg"] < 0 else "r") if sell else ("g" if s["avg"] > 0 else "r")
    return f'<div><dt>{name}</dt><dd>{s["done"]}번 중 {s["good"]}번 {word}</dd><small>{"10일 뒤 가격" if sell else "한 번에"} 평균 <b class="{tone}">{pct(s["avg"])}</b></small></div>'


def score_panel(guide: dict, past) -> str:
    s = guide["score"]
    rows = "".join(f'<li><span>{when(r["t"])} {esc(r["name"])}</span><b>{ {"buy": "살 만한 자리", "held": "보류", "third": "3번째 저점", "sell": "팔 자리"}[r["kind"]]}</b>'
                   f'<em>{esc(r["done"]["how"]) + " " + pct(r["done"]["ret"]) if r.get("done") else "결과 기다림"}</em></li>' for r in s["recent"])
    live = (f'<div><h3>실제 기록</h3><p>{when(s["since"])}부터 신호가 나올 때마다 자동으로 적어요. 파는 규칙이 바뀌면 처음부터 다시 적어요.</p><dl class="gd-tally">{tally("살 만한 자리", s["buy"])}{tally("팔 자리", s["sell"], True)}</dl>'
            + (f'<details class="gd-more"><summary>최근 기록 보기</summary><ul class="gd-log">{rows}</ul></details>' if rows else "") + "</div>")
    old = ""
    if past:
        day = lambda ms: f"{datetime.fromtimestamp(ms / 1000, KST):%Y.%m.%d}"
        risk = past["light"].get("RISK")
        lines = []
        ce = past.get("center")
        mid = ""
        if ce and ce["touch"]["done"] and ce["turned"]["done"]:
            mid = (f'<p>비트코인이 매수존에 왔을 때 큰 알트를 나눠 샀다면</p><dl class="gd-tally">{tally("도착하자마자", ce["touch"])}{tally("반전 확인 뒤", ce["turned"])}</dl>')
            lines.append(f'도착하자마자 산 {ce["touch"]["done"]}번 중 {ce["touch"]["broke"]}번은 매도존에 가기 전에 박스가 먼저 깨졌어요.')
        if past["buy"]["avg"] is not None and past["buy"]["avg"] <= past["base"]:
            lines.append("매수 신호를 그대로 따라 사도 아무 날이나 산 것보다 낫지 않았어요. 살 이유가 아니라 볼 만한 자리로만 쓰세요.")
        if past["sell"]["avg"] is not None and past["sell"]["avg"] >= past["base"]:
            lines.append("팔 자리 뒤 10일 평균은 아무 날보다 낮지 않았어요. 떨어질 것을 맞히는 신호가 아니라 크게 잃는 것을 막는 선이에요.")
        if past["buy"]["done"] and past["buy"]["good"] * 2 < past["buy"]["done"]:
            lines.append("작게 여러 번 잃고 크게 몇 번 버는 방식이에요. 마음에 드는 신호만 골라 사면 큰 것을 놓쳐 성적이 달라져요.")
        lines.append("지금까지 살아남은 큰 코인만 골라 계산해서 실제보다 좋게 나왔을 수 있어요.")
        if risk and risk["avg"] < past["base"] - 0.01:
            lines.append(f'비트코인 박스가 깨졌을 때는 안 사는 게 나았어요. 그 뒤 10일 동안 알트는 평균 {pct(risk["avg"])}였어요(아무 날이나 고르면 {pct(past["base"])}).')
        acc = ""
        if past.get("account"):
            a = past["account"][-1]
            acc = (f'<p>신호대로 다섯 자리에 나눠 샀다면 ({day(a["from"])}부터)</p><dl class="gd-tally"><div><dt>이 규칙</dt><dd>1년에 {pct(a["year"])}</dd><small>가장 크게 줄었을 때 {pct(a["down"])}</small></div>'
                   f'<div><dt>비트코인 그냥 보유</dt><dd>1년에 {pct(a["btcYear"])}</dd><small>가장 크게 줄었을 때 {pct(a["btcDown"])}</small></div></dl>')
        old = (f'<div><h3>과거 봉으로 다시 계산한 성적</h3><p>{day(past["from"])}부터 {day(past["to"])}까지, 큰 알트 {len(past["coins"])}개(바이낸스). 실제로 거래한 기록이 아니에요.</p>'
               f'<dl class="gd-tally">{tally("살 만한 자리", past["buy"])}{tally("비트 때문에 보류", past["held"])}{tally("3번째 이상 저점이라 안 산 것", past["third"]) if past.get("third") else ""}{tally("팔 자리", past["sell"], True)}</dl>{acc}{mid}'
               f'<ul class="gd-learn">{"".join(f"<li>{esc(x)}</li>" for x in lines)}</ul></div>')
    return (f'<section class="gd-box" id="gd-score"><h2>신호 성적표</h2><div class="gd-two">{old}{live}</div>'
            '<p class="gd-sub">살 만한 자리는 틀린 가격에 닿거나, 20일선 위로 올라갔다가 그 아래로 마감하면 모두 판 것으로 계산하고 수수료 0.2%를 뺐어요. 전고점에서 절반 파는 것은 이 성적에 들어 있지 않아요. 팔 자리는 10일 뒤 가격이에요.</p></section>')


def block(guide=None, past=None, now: float | None = None) -> str:
    guide = load() if guide is None else guide
    past = load("past.json") if past is None else past
    css = f'<style id="guide-style">{(HERE / "guide_home.css").read_text(encoding="utf-8")}</style>'
    if not fresh(guide, now):
        return f'{css}<div class="gd"><section class="gd-light yellow"><div class="gd-say"><div><small>비트코인 신호등</small><h2>판단 보류</h2><p>시세를 새로 받지 못했어요. 다음 갱신까지 이 신호등을 쓰지 마세요.</p></div></div></section></div>'
    tabs = '<div class="oh-switch" role="group" aria-label="길라잡이 거래소 선택"><button type="button" data-gdx="up" aria-pressed="true">업비트</button><button type="button" data-gdx="bn" aria-pressed="false">바이낸스</button></div>'
    return (f'{css}<div class="gd" data-at="{guide["at"]}" data-max="{MAX_AGE_H}">{light_panel(guide)}'
            f'<section class="gd-coins"><div class="gd-head"><div><h2>코인별 길라잡이</h2><p>초록 띠(박스 저점)나 파란 띠(예전 지지선)에서 사고, 전고점에 닿으면 절반 이상 팔아요. 나머지는 주황색 20일선 아래로 마감하면 팔아요. 같은 저점에 세 번째 온 것은 깨지기 쉬워 사지 않아요.</p></div>{tabs}</div>'
            f'{coin_list(guide, "up", past, False)}{coin_list(guide, "bn", past, True)}</section>{calc_panel(guide)}{score_panel(guide, past)}'
            f'<p class="gd-sub">참고용이며 매매 추천은 아니에요.</p></div><script>{(HERE / "guide_home.js").read_text(encoding="utf-8")}</script>')
