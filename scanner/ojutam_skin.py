"""오주탐 모든 화면(전체 스캔, A~G·P형, 훈련소, 추적, 기록)을 첫 화면과 같은 머리글·글꼴·색·카드로 맞춘다."""
from __future__ import annotations

import re
from pathlib import Path

FONT = '<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">'
CSS = """
html body{--panel:#0f3b2e;--line:#2c7259;--text:#f4fff8;--sub:#bddccd;--green:#4df5ae;color:var(--text);font-family:"Pretendard Variable",Pretendard,system-ui,"Noto Sans KR",sans-serif;background:radial-gradient(circle at 8% -8%,#15694d 0,transparent 36%),radial-gradient(circle at 96% 0,#0f5568 0,transparent 32%),#06241b;background-size:100% 1100px;background-repeat:no-repeat;overflow-x:clip}
html body :is(button,input,select){font-family:inherit}
html body .mast{height:140px;min-height:0;margin:0 calc(50% - 50vw);padding:0 28px;align-items:center;overflow:hidden;background:linear-gradient(90deg,#061522,#06111c 60%,#02070b);border-bottom:1px solid #243744}
html body .brand{height:100%;gap:20px;min-width:0}html body .brand img{width:170px;height:210px;object-fit:cover;object-position:center 18%;align-self:flex-start;margin-top:-24px;flex:none}html body .brand h1{font-size:40px;letter-spacing:-2px;white-space:nowrap}html body .brand h1 span{color:#5bc8ff}html body .brand .sub{margin:16px 0 0;font-size:14px;color:#f4fff8}
html body .time{display:grid;grid-template-columns:auto auto;gap:7px 16px;padding:12px 16px;border:1px solid #324a59;border-radius:8px;text-align:left;font-size:12px;white-space:nowrap}html body .time b{display:inline}
html body .nav{overflow:visible;flex-wrap:nowrap;justify-content:space-around;gap:20px;min-height:46px;margin:0 calc(50% - 50vw) 16px;padding:0 18px;border-bottom:1px solid #263b47;font-size:14px}html body .nav .on{color:#f149ff;border-color:#ef44ff}
html body .panel,html body .cockpit.oh-chart{border:2px solid var(--line);border-radius:20px;background:var(--panel)}
html body .panel.intro,html body .panel.training{padding:18px 20px;margin-bottom:14px}html body .panel h2{margin:0;font-size:20px;line-height:1.35}html body .panel .sub{margin:4px 0 0;font-size:14px}
html body :is(.judge-guide,.type-past,.table-wrap,.card){border:2px solid var(--line);border-radius:16px;background:var(--panel)}
html body :is(.system-bar,.judge-card,.market-calendar-box,.index-chart,.step,.flow,.search-bar input,.type,.sum,.tab){background:#0a2c22}
html body :is(.system-bar,.judge-card,.market-calendar-box,.index-chart,.search-bar input,.tab){border-color:var(--line)}
html body :is(.sum,.type){border-width:2px;border-radius:16px}html body .sum.active{background:#17513f;box-shadow:0 0 0 2px var(--c)}
html body .tab{min-height:40px;font-weight:700;white-space:nowrap;flex:none;color:var(--sub)}html body .tab.on{background:var(--green);color:#06241b}
html body .search-bar input{min-height:46px;border-width:2px;font-size:16px}
html body :is(.scan-table th,.scan-table td,.history,.toprow){border-color:#23604a}html body .row-click:hover{background:#17513f}html body .expand td{background:#0a2c22}
html body :is(.help-note,.target-chip){background:#0f3b2e}html body :is(.judge-card p,.sum em,.search-bar span,.mini-condition,.mini-distance,.market-calendar-list,.market-calendar summary){color:var(--sub)}
html body #ojutam-market-switch,html body #explorer-switcher{background:#06241b}
html body .judge-guide summary{list-style:none}html body .judge-guide summary::-webkit-details-marker{display:none}html body .training .steps{clear:both;padding-top:10px}html body .training .flow{overflow:hidden}
html body .ojutam-tracker{border:2px solid var(--line);border-radius:20px;background:var(--panel)}html body .tracker-title h2{font-size:20px}html body .tracker-title>span{white-space:nowrap}html body :is(.trade-track-card,.track-compare section,.track-verdict,.track-actions button){background-color:#0a2c22}html body :is(.track-compare section,.track-actions button,.tracker-empty,.tracker-title>span){border-color:var(--line)}html body .trade-track-card{border-top-color:var(--line);border-right-color:var(--line);border-bottom-color:var(--line)}html body :is(.tracker-title p,.tracker-title>span,.tracker-empty,.track-head span,.track-verdict span,.track-compare p,.track-timeline){color:var(--sub);font-size:12px}
@media(max-width:760px){html body .wrap{padding:12px 14px}html body .mast{height:auto;display:block;padding:8px 14px}html body .brand{height:54px;gap:8px;overflow:hidden}html body .brand img{width:45px;height:68px;margin-top:-5px}html body .brand h1{font-size:20px;letter-spacing:-1px}html body .brand .sub{display:none}html body .time{grid-template-columns:auto auto auto auto;justify-content:space-between;gap:0 8px;margin-top:5px;padding:6px 8px;font-size:11px;line-height:1.3}html body .nav{justify-content:flex-start;overflow-x:auto;gap:22px;padding:0 14px}}
"""
BLOCK = f'<!-- OJUTAM-SKIN:START -->{FONT}<style id="ojutam-skin">{CSS}</style><!-- OJUTAM-SKIN:END -->'


def apply(folder: Path) -> int:
    """같은 화면에 여러 번 돌려도 한 번만 들어간다."""
    n = 0
    for page in folder.glob("*.html"):
        text = page.read_text(encoding="utf-8")
        text = re.sub(r"<!-- OJUTAM-SKIN:START -->.*?<!-- OJUTAM-SKIN:END -->", "", text, flags=re.S)
        if "</head>" not in text:
            continue
        page.write_text(text.replace("</head>", BLOCK + "</head>", 1), encoding="utf-8")
        n += 1
    return n
