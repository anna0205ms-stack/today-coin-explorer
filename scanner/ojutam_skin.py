"""오주탐 모든 화면(전체 스캔, A~G·P형, 훈련소, 추적, 기록)을 첫 화면과 같은 머리글·글꼴·색·카드로 맞춘다."""
from __future__ import annotations

import re
from pathlib import Path

FONT = '<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">'
CSS = """
html body{--panel:#0f3b2e;--line:#2c7259;--text:#f4fff8;--sub:#bddccd;--green:#4df5ae;color:var(--text);font-family:"Pretendard Variable",Pretendard,system-ui,"Noto Sans KR",sans-serif;background:radial-gradient(circle at 8% -8%,#15694d 0,transparent 36%),radial-gradient(circle at 96% 0,#0f5568 0,transparent 32%),#06241b;background-size:100% 1100px;background-repeat:no-repeat}
html body :is(button,input,select){font-family:inherit}
html body .mast{min-height:84px}html body .nav{overflow:visible;flex-wrap:wrap;gap:4px 17px}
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
@media(max-width:760px){html body .wrap{padding:22px 14px}html body .mast{gap:10px;min-height:0}html body .brand{gap:9px}html body .brand img{width:44px;height:44px}html body .brand h1{font-size:20px;white-space:nowrap}html body .brand .sub{display:none}html body .time{font-size:11px;line-height:1.35;white-space:nowrap}html body .nav{flex-wrap:nowrap}}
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
