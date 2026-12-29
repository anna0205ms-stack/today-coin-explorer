"""오코탐 메인 화면: "오늘 볼 코인 10개"(업비트·바이낸스) 한 줄 목록 + 샀어요 보유 기록.

오주탐 첫 화면과 같은 카드·보유 코드를 쓴다(ojutam_home.py, ojutam_home_hold.js).
메인 페이지(outputs/index.html)에서 `<main class="content-grid">` 바로 앞에 끼워 넣고, 여러 번 돌려도 한 번만 남는다.
기록은 이 기기·이 브라우저의 localStorage에만 저장된다.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import alert_home  # noqa: E402
import guide_home  # noqa: E402
import ojutam_home as home  # noqa: E402

ROOT = Path(__file__).resolve().parents[1] / "outputs"
START, END = "<!-- OCOHOME:START -->", "<!-- OCOHOME:END -->"
ANCHOR = '<main class="content-grid">'
esc = lambda v: html.escape(str(v), quote=True)

# 상태 문구 → 카드 왼쪽 색을 정하는 오주탐 상태 이름
BINANCE_STATUS = {"조건부 진입": "진입 검토", "확인 대기": "확인 대기", "추격 금지": "추격 금지", "시장 대기": "진입가 대기", "관찰": "진입가 대기"}


def num(v):
    return None if v is None or v == "" else float(v)


def fmt(v, cur):
    return "-" if v is None else _won(v, cur)


def _won(v, cur):
    a = abs(v)
    d = 0 if a >= 1000 else 1 if a >= 100 else 2 if a >= 1 else 4 if a >= 0.1 else 5 if a >= 0.01 else 6
    s = f"{v:,.{d}f}".rstrip("0").rstrip(".") if d else f"{v:,.0f}"
    return s + ("원" if cur == "ukrw" else " USDT")


def from_upbit(r: dict) -> dict:
    code = r["코드"]
    blocked = r.get("진입금지사유") or ""
    verdict = r.get("실전진입판정") or ""
    if verdict in ("진입가능", "진입 검토"):
        st = "진입 검토"
    elif "추격 금지" in blocked or "추격" in (r.get("위치분류") or ""):
        st = "추격 금지"
    elif "확인대기" in (r.get("위치분류") or ""):
        st = "확인 대기"
    else:
        st = "진입가 대기"
    quote, base = code.split("-", 1) if "-" in code else ("KRW", code)
    return {"code": code, "name": r["종목명"], "cur": "ukrw", "tv": f"UPBIT:{base}{quote}", "st": st, "label": st, "score": float(r["점수"]),
            "price": num(r.get("현재가")), "chg": num(r.get("24시간등락률_pct")), "stop": num(r.get("손절가")), "t1": num(r.get("일차익절_35pct")),
            "rr": num(r.get("1차익절손익비")), "lo": num(r.get("진입구간하단")), "hi": num(r.get("진입구간상단")),
            "reason": r.get("흐름근거") or "", "note": blocked, "spark": [], "day": r.get("데이터기준일") or ""}


def from_binance(r: dict) -> dict:
    entry = r.get("entry") or [None, None]
    targets = r.get("targets") or [None]
    action = r.get("action") or ""
    return {"code": r["market"], "name": r["market"].removesuffix("USDT"), "cur": "usdt", "tv": f"BINANCE:{r['market']}",
            "st": BINANCE_STATUS.get(action, "진입가 대기"), "label": action or "관찰", "score": float(r["score"]), "price": num(r.get("price")), "chg": None,
            "stop": num(r.get("stop")), "t1": num(targets[0]), "rr": num(r.get("rr")), "lo": num(entry[0]), "hi": num(entry[-1]),
            "reason": r.get("reason") or "", "note": f"{r.get('type', '')}형 {r.get('stage', '')}".strip(), "spark": r.get("spark") or [], "day": ""}


def best_per_code(rows: list[dict]) -> list[dict]:
    best: dict[str, dict] = {}
    for r in rows:
        if r["code"] not in best or r["score"] > best[r["code"]]["score"]:
            best[r["code"]] = r
    return list(best.values())


def top_list(rows: list[dict]):
    """점수 높은 순 10개. 동점이면 상태(진입 검토 먼저) → 손익비 → 코드 순으로 늘 같은 결과가 나오게 한다. 10위와 같은 점수의 나머지 개수도 돌려준다."""
    order = {"진입 검토": 0, "확인 대기": 1, "진입가 대기": 2, "추격 금지": 3}
    ranked = sorted(best_per_code(rows), key=lambda r: (-r["score"], order.get(r["st"], 9), -(r["rr"] or 0), r["code"]))
    top = ranked[:home.SHOW_N]
    more = sum(1 for r in ranked[home.SHOW_N:] if top and r["score"] == top[-1]["score"])
    return top, more


def spark(r: dict) -> str:
    values = r["spark"][-60:]
    if len(values) < 2:
        return ""
    lines = [(r["t1"], "t"), (r["stop"], "s")]
    allv = values + [v for v, _ in lines if v]
    low, high = min(allv), max(allv)
    y = lambda v: round(4 + (high - v) / max(high - low, 1e-12) * 56, 1)
    path = " ".join(f"{'M' if i == 0 else 'L'}{i * 120 / (len(values) - 1):.1f} {y(v)}" for i, v in enumerate(values))
    guides = "".join(f'<line class="{c}" x1="0" x2="120" y1="{y(v)}" y2="{y(v)}"/>' for v, c in lines if v)
    return f'<svg class="oh-spark" viewBox="0 0 120 64" preserveAspectRatio="none" role="img" aria-label="최근 가격 흐름과 손절·1차 목표선">{guides}<path d="{path}"/></svg>'


def card(r: dict) -> str:
    cur = r["cur"]
    chg = "" if r["chg"] is None else f'<em class="{"up" if r["chg"] >= 0 else "dn"}">{r["chg"]:+.1f}%</em>'
    summary = (f'<summary><span class="oh-chip">{esc(r["label"])}</span><span class="oh-nm"><b>{esc(r["name"])}</b><i>{esc(r["code"])}</i></span>'
               f'<span class="oh-pxl"><b>{esc(fmt(r["price"], cur))}</b>{chg}</span>'
               f'<span class="oh-tg"><i class="dn">손절 {esc(fmt(r["stop"], cur))}</i><i class="up">목표 {esc(fmt(r["t1"], cur))}</i></span>'
               f'<span class="oh-pt"><b>{r["score"]:g}</b><small>점</small></span></summary>')
    pr = lambda v: "" if v is None else (f"{v:.2f}" if cur == "usd" else repr(round(v, 8)))
    buy = (f'data-buy="{esc(r["code"])}" data-name="{esc(r["name"])}" data-cur="{cur}" data-px="{pr(r["price"])}" '
           f'data-stop="{pr(r["stop"])}" data-target="{pr(r["t1"])}"')
    zone = "" if r["lo"] is None else f'<div><dt>진입 구간</dt><dd>{esc(fmt(r["lo"], cur))} ~ {esc(fmt(r["hi"], cur))}</dd></div>'
    rr = "-" if r["rr"] is None else f'{r["rr"]:.2f}R'
    note = f'<p class="oh-diff1">{esc(r["note"][:140])}</p>' if r["note"] else ""
    return (f'<details class="oh-card" data-st="{esc(r["st"])}">{summary}<div class="oh-body">{note}{spark(r)}<p>{esc(r["reason"])}</p>'
            f'<dl><div><dt>손절</dt><dd class="dn">{esc(fmt(r["stop"], cur))}</dd></div><div><dt>1차 목표</dt><dd class="up">{esc(fmt(r["t1"], cur))}</dd></div>'
            f'<div><dt>손익비</dt><dd>{rr}</dd></div>{zone}</dl>'
            f'<div class="oh-act"><button type="button" class="buy" {buy}>샀어요</button>'
            f'<a href="https://www.tradingview.com/chart/?symbol={esc(r["tv"])}" target="_blank" rel="noopener">트레이딩뷰</a></div></div></details>')


def list_html(key: str, rows: list[dict], scan_href: str, hidden: bool) -> str:
    top, more = top_list(rows)
    cards = "".join(card(r) for r in top) or '<p class="oh-more">오늘 조건에 맞는 후보가 없어요.</p>'
    tie = f'<p class="oh-more">{home.SHOW_N}위와 같은 점수인 코인이 {more}개 더 있어요. <a href="{scan_href}">전체 스캔에서 보기</a></p>' if more else ""
    return f'<div data-ocl="{key}"{" hidden" if hidden else ""}><div class="oh-grid">{cards}</div>{tie}</div>'


def block(upbit: list[dict], binance: list[dict], day: str, guide: str = "") -> str:
    prices = {r["code"]: {"n": r["name"], "p": r["price"], "tv": r["tv"]} for r in [*upbit, *binance] if r["price"] is not None}
    attrs = (f'data-day="{esc(day)}" data-hold-key="ojutamHoldingsCoin" data-app="오코탐" '
             f'data-prices="{esc(json.dumps(prices, ensure_ascii=False, separators=(",", ":")))}"')
    tabs = ('<div class="oh-switch" role="group" aria-label="거래소 선택"><button type="button" data-ocx="up" aria-pressed="true">업비트</button>'
            '<button type="button" data-ocx="bn" aria-pressed="false">바이낸스</button></div>')
    return (f'{START}<style id="oco-home-style">{CSS}</style>{guide}<section class="oh oc" aria-label="오늘 볼 코인" {attrs}>'
            f'<a class="oc-stage" href="#stageCode" aria-live="polite">현재 시장 단계 <b id="ocStage">확인 중</b><span>자세히 ↓</span></a><div class="oh-head"><div><h2>오늘 볼 코인 {home.SHOW_N}개</h2><p>점수가 높은 순서예요. 줄을 누르면 계획이 펼쳐져요. 매수 신호가 아니에요.</p></div>{tabs}</div>'
            f'<section id="oh-hold" class="oh-hold" hidden></section>'
            f'{list_html("up", upbit, "scan.html", False)}{list_html("bn", binance, "binance/scan.html", True)}</section>'
            f'<script>{OC_JS}</script>{home.HOLD_JS}{END}')


OC_JS = """(()=>{const r=document.querySelector('.oc');if(!r)return;
const st=()=>{const c=document.getElementById('stageCode'),n=document.getElementById('stageName'),o=document.getElementById('ocStage');if(c&&n&&o&&c.textContent.trim()&&!/^M-/.test(c.textContent)){o.textContent=c.textContent.trim()+' '+n.textContent.trim();return true}};
let k=0;const t=setInterval(()=>{if(st()||++k>20)clearInterval(t)},500);// 업비트와 바이낸스는 화면 전체가 같이 바뀐다: 머리글 버튼, 길라잡이, 오늘 볼 코인, 계산기, 메뉴 링크
const all=q=>[...document.querySelectorAll(q)],nav=all('.nav a').filter(a=>a.getAttribute('href')!=='index.html').map(a=>[a,a.getAttribute('href')]);
const pick=(x,keep)=>{all('[data-gdx],[data-ocx]').forEach(b=>b.setAttribute('aria-pressed',String((b.dataset.gdx||b.dataset.ocx)===x)));
all('[data-gdl],[data-ocl]').forEach(l=>l.hidden=(l.dataset.gdl||l.dataset.ocl)!==x);all('.exchange[data-x]').forEach(a=>a.classList.toggle('selected',a.dataset.x===x));
nav.forEach(([a,h])=>a.setAttribute('href',(x==='bn'?'binance/':'')+h));
const s=document.getElementById('gdPick'),i=all('.gd-go').findIndex(b=>(b.dataset.cur==='원')===(x==='up'));if(s){s.value=i<0?(x==='up'?'원':'USDT'):String(i);s.dispatchEvent(new Event('change'))}
if(keep)history.replaceState(null,'',x==='bn'?'?x=bn':location.pathname)};
document.addEventListener('click',e=>{if(e.ctrlKey||e.metaKey||e.shiftKey)return;const b=e.target.closest('[data-gdx],[data-ocx],.exchange[data-x]');if(!b)return;if(b.dataset.x)e.preventDefault();pick(b.dataset.gdx||b.dataset.ocx||b.dataset.x,true)});
if(new URLSearchParams(location.search).get('x')==='bn')pick('bn');})();"""


def _shared_css() -> str:
    lines = home.CSS.split("\n")
    keep = [l for l in lines if re.match(r"\.oh|#oh|\.cockpit", l)]
    mob = next(l for l in lines if l.startswith("@media(max-width:760px){.oh-card>summary"))
    return "\n".join(keep) + "\n" + mob[: mob.index(".mast{")] + "}"


# 이 페이지에서만 오주탐과 같은 색으로 맞춘다. 다른 메뉴 페이지는 건드리지 않는다.
CSS = ('@import url("https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.css");\n' + _shared_css() + """
:root{--bg:#06241b;--surface:#0f3b2e;--line:#2c7259;--text:#f4fff8;--muted:#bddccd;--green:#4df5ae;--yellow:#ffd23f;--red:#ff7468;--cyan:#66cbff}
body{background:radial-gradient(circle at 8% -8%,#15694d 0,transparent 36%),radial-gradient(circle at 96% 0,#0d5a8a55 0,transparent 30%),#06241b}
.dashboard{font-family:"Pretendard Variable",Pretendard,system-ui,"Noto Sans KR",sans-serif}
.panel{background:#0f3b2e;border:2px solid #2c7259;border-radius:16px}
.nav{border-bottom:1px solid #2c7259}
.oh.oc{display:block;margin:12px 12px 4px;max-width:1576px}
.oc .oh-head{align-items:flex-end}.oc .oh-switch button{min-height:42px}
.oc .oh-hold{margin-bottom:12px}
.exchange.binance.selected{background:#332604;border-color:#ffd23f}
.oc-stage{display:flex;align-items:center;gap:10px;margin-bottom:14px;padding:12px 16px;border:2px solid #ffd23f;border-radius:14px;background:#2b2a0c;color:#bddccd;font-weight:700;text-decoration:none}.oc-stage b{color:#ffd23f;font-size:18px}.oc-stage span{margin-left:auto;font-size:13px}
""")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def place(text: str, blk: str) -> str:
    text = re.sub(re.escape(START) + r".*?" + re.escape(END), "", text, flags=re.S)
    if ANCHOR not in text:
        raise RuntimeError("오코탐 메인의 content-grid를 찾지 못했습니다")
    return text.replace(ANCHOR, blk + ANCHOR, 1)


def hold_back(rows: list[dict], gate) -> list[dict]:
    """비트코인 신호등이 빨간불이면 점수가 높아도 새로 사는 상태로 보여주지 않는다."""
    if gate:
        for r in rows:
            if r["st"] != "추격 금지":
                r.update(st="진입가 대기", label="비트 때문에 보류", note=" · ".join(x for x in (gate[1], r["note"]) if x))
    return rows


def guide_block() -> str:
    """길라잡이에 문제가 있어도 오늘 볼 코인 목록은 그대로 나오게 한다."""
    try:
        guide = guide_home.block()
    except Exception as e:  # noqa: BLE001
        print(f"길라잡이 화면 건너뜀: {type(e).__name__} {e}")
        guide = ""
    try:
        return guide + alert_home.block("oco")
    except Exception as e:  # noqa: BLE001
        print(f"판단 알림 화면 건너뜀: {type(e).__name__} {e}")
        return guide


def main() -> int:
    page = ROOT / "index.html"
    upbit = [from_upbit(r) for r in read_json(ROOT / "latest_scan.json")]
    bn = read_json(ROOT / "binance" / "latest.json")
    binance = [from_binance(r) for r in bn.get("candidates", [])]
    try:
        gate = guide_home.center_gate()
    except Exception as e:  # noqa: BLE001
        print(f"신호등 확인 건너뜀: {type(e).__name__} {e}")
        gate = None
    upbit, binance = hold_back(upbit, gate), hold_back(binance, gate)
    day = str(bn.get("generated_at", ""))[:16].replace("T", " ") + " KST"
    page.write_text(place(page.read_text(encoding="utf-8"), block(upbit, binance, day, guide_block())), encoding="utf-8")
    print(f"오코탐 메인: 업비트 {len(upbit)}개, 바이낸스 {len(binance)}개 후보로 새 목록을 넣었습니다")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
