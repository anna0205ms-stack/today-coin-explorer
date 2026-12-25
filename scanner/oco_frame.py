"""오코탐 모든 화면(메인, 전체 스캔, A~H·P형, 순환매, 관심종목, 성과, 기록, 훈련소)에 같은 머리글, 메뉴, 색, 폭, 꼬리글을 입힌다.

업비트(outputs)와 바이낸스(outputs/binance)가 이 파일 하나를 같이 쓴다. 두 작업의 맨 마지막 단계(rotation_position.py)에서 부르고,
여러 번 돌려도 한 번만 남는다. 다른 거래소 폴더는 건드리지 않는다(두 작업이 같은 파일을 동시에 고치지 않게).
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import add_explorer_switch  # noqa: E402
import release_footer  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "outputs"
START, END = "<!-- OCO-FRAME:START -->", "<!-- OCO-FRAME:END -->"
CSS_START, CSS_END = "<!-- OCO-FRAME-CSS:START -->", "<!-- OCO-FRAME-CSS:END -->"

MENU = [("메인 대시보드", "index.html"), ("전체 스캔", "scan.html"), ("순환매 위치", "rotation_position.html"),
        *[(f"{k}형", f"type_{k.lower()}.html") for k in "ABCDEFGH"], ("P형", "type_p1.html"),
        ("관심종목", "watchlist.html"), ("성과 검증", "validation.html"), ("기록", "history.html"), ("훈련소", "training_a.html")]
P_TABS = [("P1 좁은 박스", "type_p1.html"), ("P2 넓은 박스 반등", "type_p2.html"), ("P3 단기 상승", "type_p3.html"), ("P4 큰 폭 박스", "type_p4.html")]
T_TABS = [(f"{k}형 훈련", f"training_{k.lower()}.html") for k in "ABCDEF"]
# 옛 주소로 남아 있는 같은 내용의 화면 → 지금 주소
ALIAS = {**{f"{k}.html": f"type_{k}.html" for k in ("a", "b", "c", "d", "e", "f", "g", "h", "p1", "p2", "p3", "p4")},
         "training.html": "training_a.html", "patterns.html": "type_p1.html"}

FONT = '<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">'
CSS = """
html body{--bg:#06241b;--surface:#0f3b2e;--panel:#0f3b2e;--inner:#0a2c22;--line:#2c7259;--text:#f4fff8;--muted:#bddccd;--sub:#bddccd;margin:0;color:var(--text);font-family:"Pretendard Variable",Pretendard,system-ui,"Noto Sans KR",sans-serif;background:radial-gradient(circle at 8% -8%,#15694d 0,transparent 36%),radial-gradient(circle at 96% 0,#0d5a8a55 0,transparent 30%),#06241b;background-size:100% 1100px;background-repeat:no-repeat;overflow-x:clip}
html body :is(button,input,select){font-family:inherit}
html body .ocf{max-width:1600px;margin:0 auto;color:#f4fff8}html body .ocf a{color:inherit;text-decoration:none}
html body .ocf .masthead{height:140px;margin:0;padding:0 28px;box-sizing:border-box;display:grid;grid-template-columns:minmax(0,1fr) 420px;gap:0;align-items:center;background:linear-gradient(90deg,#061522,#06111c 60%,#02070b);border:0;border-bottom:1px solid #243744}
html body .ocf .brand{height:100%;display:flex;align-items:center;gap:20px;overflow:hidden;min-width:0}html body .ocf .brand img{width:170px;height:210px;object-fit:cover;object-position:center 18%;align-self:flex-start;margin-top:-24px;flex:none}
html body .ocf .brand strong{display:block;font-size:40px;font-weight:800;line-height:1.2;letter-spacing:-2px;white-space:nowrap}html body .ocf .brand strong span{color:#66cbff}html body .ocf .brand p{margin:12px 0 0;font-size:14px;color:#f4fff8}
html body .ocf .exchange-area{display:grid;gap:8px}html body .ocf .market-switch{display:grid;grid-template-columns:1fr 1fr;gap:8px}
html body .ocf .exchange{height:58px;box-sizing:border-box;border:1px solid #324a59;border-radius:8px;display:flex;flex-direction:column;align-items:center;justify-content:center;background:transparent}html body .ocf .exchange b{font-size:16px}html body .ocf .exchange small{font-size:10px;margin-top:4px}
html body .ocf .exchange.binance{color:#f5c52c}html body .ocf .exchange.selected{background:#063c75;border-color:#1175c9}html body .ocf .exchange.binance.selected{background:#332604;border-color:#ffd23f}
html body .ocf .scan-time{border:1px solid #324a59;border-radius:8px;display:grid;grid-template-columns:110px 1fr;gap:5px;padding:7px 12px;font-size:12px;line-height:1.3}html body .ocf .scan-time span{color:#bddccd}html body .ocf .scan-time b{white-space:nowrap}html body .ocf .scan-time .late{color:#ffd23f}
html body .ocf .nav{height:auto;min-height:48px;margin:0;padding:0 18px;box-sizing:border-box;display:flex;flex-wrap:nowrap;align-items:center;justify-content:space-between;gap:16px;border:0;border-bottom:1px solid #2c7259;background:transparent;white-space:nowrap;font-size:14px;overflow-x:auto;scrollbar-width:none}html body .ocf .nav::-webkit-scrollbar{display:none}
html body .ocf .nav a,html body .ocf .nav a:nth-child(n+7){height:48px;box-sizing:border-box;display:flex;align-items:center;flex:none;padding:0;margin:0;border:0;border-bottom:2px solid transparent;border-radius:0;background:transparent;font-size:14px;font-weight:600}html body .ocf .nav a.selected{color:#f149ff;border-bottom-color:#ef44ff}html body .ocf .nav a:hover{color:#4df5ae}
html body .ocf .ocf-tabs{display:flex;gap:8px;padding:12px 12px 0;margin:0;overflow-x:auto;scrollbar-width:none}html body .ocf .ocf-tabs a{flex:none;min-height:40px;box-sizing:border-box;display:flex;align-items:center;padding:0 16px;border:1px solid #2c7259;border-radius:999px;background:#0a2c22;color:#bddccd;font-size:14px;font-weight:700}html body .ocf .ocf-tabs a.selected{background:#4df5ae;border-color:#4df5ae;color:#06241b}
@media(max-width:1100px) and (min-width:701px){html body .ocf .masthead{grid-template-columns:minmax(0,1fr) 330px}html body .ocf .brand strong{font-size:30px}html body .ocf .brand img{width:120px;height:170px}}
@media(max-width:700px){html body .ocf .masthead{height:auto;display:block;padding:0 10px 8px}html body .ocf .brand{height:54px;gap:8px}html body .ocf .brand img{width:45px;height:68px;margin-top:-5px}html body .ocf .brand strong{font-size:20px;letter-spacing:-1px}html body .ocf .brand p{display:none}html body .ocf .exchange-area{display:block}html body .ocf .market-switch{gap:6px}html body .ocf .exchange{height:46px}html body .ocf .exchange b{font-size:13px}html body .ocf .scan-time{grid-template-columns:auto minmax(0,1fr);gap:0 8px;margin-top:6px;padding:6px 8px;font-size:12px}html body .ocf .scan-time span:nth-of-type(2),html body .ocf .scan-time #nextScan{display:none}html body .ocf .nav{justify-content:flex-start;gap:24px;padding:0 14px}}
"""
# 메인이 아닌 화면의 본문을 메인과 같은 폭, 같은 카드 모양으로 맞춘다.
SUB_CSS = """
html body .system-bar{display:none}
html body main{max-width:1600px;margin:0 auto;padding:12px;box-sizing:border-box}
html body main .page-intro{margin:6px 4px 14px;padding:0}html body main .page-intro h1{margin:0;font-size:26px;line-height:1.3;letter-spacing:-.6px;color:#f4fff8}html body main .page-intro .sub{margin:6px 0 0;font-size:14px;color:#bddccd}html body main .page-intro .how{margin-top:8px;font-size:14px;color:#c8ffdf}
html body main .panel{border:2px solid #2c7259;border-radius:16px;background:#0f3b2e}
html body main :is(.type-tab,.validation-card,.stage-card,.scenario){border-width:2px;border-radius:16px}
html body main :is(.search-bar input,.filter,select){border-color:#2c7259;background-color:#0a2c22}html body main .filter.active{background:#4df5ae;border-color:#4df5ae;color:#06241b}
html body main :is(.data-table,.top-table) :is(th,td){border-color:#23604a}html body main .row-click:hover{background:#17513f}
html body main.rotation{max-width:1600px;padding:12px}html body main.rotation :is(.rotation-head small,.rotation-note,#coverage,.overview-help,.coin-foot){color:#bddccd}
html body main .gate-grid{background:#0a2c22}html body main .gate-item{box-shadow:0 0 0 1px #2c7259}
html body main .oko-tracker{border-width:2px}
@media(max-width:700px){html body main,html body main.rotation{padding:8px}html body main .page-intro h1{font-size:21px}}
"""
JS = """(()=>{const n=document.querySelector('.ocf .nav'),a=n&&n.querySelector('.selected');if(a)n.scrollLeft=a.offsetLeft-n.clientWidth/2+a.offsetWidth/2;
const x=document.getElementById('nextScan'),u=document.getElementById('updatedHead'),b=document.getElementById('systemBar');if(!x||!u||!u.dataset.at)return;
const p=v=>String(v).padStart(2,'0'),f=()=>{const k=new Date(Date.now()+324e5),h=[1,5,9,13,17,21].find(v=>v*60+10>k.getUTCHours()*60+k.getUTCMinutes()),t=Date.UTC(k.getUTCFullYear(),k.getUTCMonth(),k.getUTCDate()+(h?0:1),h||1,10),s=Math.max(0,Math.floor((t-k)/1000));x.textContent=p(Math.floor(s/3600))+':'+p(Math.floor(s/60)%60)+':'+p(s%60)};f();setInterval(f,1000);
const s=document.getElementById('systemState');if(b&&s&&/waiting|late/.test(b.className)){u.classList.add('late');u.title=s.textContent}})();"""


def frame(name: str, binance: bool, stamp: str) -> str:
    here = ALIAS.get(name, name)
    main = name == "index.html"
    up = "../" if binance else ""
    home = up + "index.html" + ("?x=bn" if binance else "")
    if main:
        ex = ('data-x="up" href="index.html?x=up"', 'data-x="bn" href="index.html?x=bn"')
    else:
        ex = (f'href="{up}{here}"', f'href="{here}"' if binance else f'href="binance/{here}"')
    group = "type_p1.html" if here.startswith("type_p") else "training_a.html" if here.startswith("training_") else here
    on = lambda hit: ' class="selected" aria-current="page"' if hit else ""
    menu = "".join(f'<a{on(h == group)} href="{home if h == "index.html" else h}">{t}</a>' for t, h in MENU)
    tabs = P_TABS if group == "type_p1.html" else T_TABS if group == "training_a.html" else []
    row = f'<div class="ocf-tabs">{"".join(f"<a{on(h == here)} href={chr(34)}{h}{chr(34)}>{t}</a>" for t, h in tabs)}</div>' if tabs else ""
    shown = f'{stamp[:16].replace("T", " ")} KST' if stamp else "-"
    at = "" if main else f' data-at="{html.escape(stamp or "-", quote=True)}"'
    return (f'{START}<div class="ocf"><header class="masthead"><a class="brand" href="{home}"><img src="{up}assets/sukdol-stage.webp" alt="엄지를 든 우주복 숙돌이">'
            '<div><strong>오늘의 코인 <span>탐험대</span></strong><p>시장을 탐험하고, 기회를 발견하세요.</p></div></a><div class="exchange-area"><div class="market-switch">'
            f'<a class="exchange{"" if binance else " selected"}" {ex[0]}><b>UPBIT</b><small>KRW</small></a>'
            f'<a class="exchange binance{" selected" if binance else ""}" {ex[1]}><b>◆ BINANCE</b><small>SPOT USDT</small></a></div>'
            f'<div class="scan-time"><span>최근 업데이트</span><b id="updatedHead"{at}>{shown if not main else "-"}</b><span>다음 스캔</span><b id="nextScan">-</b></div></div></header>'
            f'<nav class="nav" aria-label="오코탐 메뉴">{menu}</nav>{row}</div>{END}')


def strip_old(text: str) -> str:
    """예전 머리글 세 종류와 메뉴, 지난번에 넣은 틀을 지운다."""
    for a, b in ((START, END), (CSS_START, CSS_END), ("<!-- OCO-FRAME-JS:START -->", "<!-- OCO-FRAME-JS:END -->")):
        text = re.sub(re.escape(a) + r".*?" + re.escape(b), "", text, flags=re.S)
    text = re.sub(r'<style id="(?:oktam-space-header-style|oko-global-style)">.*?</style>', "", text, flags=re.S)
    text = re.sub(r'<header class="(?:oktam-space-header|masthead)".*?</header>', "", text, flags=re.S)
    text = re.sub(r'<div class="oko-global-bar">.*?</div></div>', "", text, flags=re.S)
    text = re.sub(r'<nav class="nav"[^>]*>.*?</nav>', "", text, flags=re.S)
    return re.sub(r"(<main[^>]*>)\s*<nav>.*?</nav>", r"\1", text, flags=re.S)


def stamp_of(text: str) -> str:
    m = re.search(r'id="systemBar" data-last="([^"]*)"', text)
    return m[1] if m else ""


def render(text: str, name: str, binance: bool, stamp: str = "") -> str:
    text = strip_old(text)
    head = f'{CSS_START}{FONT}<style id="oco-frame">{CSS}{"" if name == "index.html" else SUB_CSS}</style>{CSS_END}'
    text = text.replace("</head>", head + "</head>", 1)
    bar = re.search(r'<div id="explorer-switcher".*?</div></div>', text, flags=re.S) or re.search(r"<body[^>]*>", text)
    text = text[:bar.end()] + frame(name, binance, stamp or stamp_of(text)) + text[bar.end():]
    i = text.rindex("</body>")
    return f"{text[:i]}<!-- OCO-FRAME-JS:START --><script>{JS}</script><!-- OCO-FRAME-JS:END -->{text[i:]}"


def apply(binance: bool, out: Path = OUT) -> int:
    folder = out / "binance" if binance else out
    scan = folder / "scan.html"
    stamp = stamp_of(scan.read_text(encoding="utf-8")) if scan.exists() else ""
    made = out / "upbit_market_breadth.json"  # 업비트 스캔이 실제로 돈 시각. 메인 머리글과 같은 값이다
    if not binance and made.exists():
        stamp = max(stamp, str(json.loads(made.read_text(encoding="utf-8")).get("generated_at") or ""))
    n = 0
    for page in sorted(folder.glob("*.html")):
        text = page.read_text(encoding="utf-8")
        if "</head>" not in text or "</body>" not in text or (binance and page.name == "index.html"):
            continue
        add_explorer_switch.patch(page)  # 순환매 화면에는 오코탐/오주탐 전환 줄이 빠져 있었다
        text = page.read_text(encoding="utf-8")
        page.write_text(render(text, page.name, binance, stamp), encoding="utf-8")
        release_footer.inject(page, "oco")
        n += 1
    print(f"공통 틀: {'바이낸스' if binance else '업비트'} {n}개 화면")
    return n


if __name__ == "__main__":
    apply(False)
    apply(True)
