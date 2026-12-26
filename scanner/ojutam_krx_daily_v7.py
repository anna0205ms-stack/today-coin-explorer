from pathlib import Path
import re
import krx_close
import ojutam_krx_daily as app
import ojutam_krx_daily_v6 as v6
import ojutam_session as session
from ojutam_trade_logic import apply_trade_context, trial_score


_BASE_ANALYZE = app.analyze_one
session_root = Path(__file__).resolve().parents[1]


def analyze_one_with_trade_context(code, name, market, df):
    """기존 A~G 패턴 탐지는 그대로 두고 현재 위치 기반 매매선별만 후단 보강."""
    items = [apply_trade_context(item, df) for item in _BASE_ANALYZE(code, name, market, df)]
    for item in items:
        item["trial_score"] = trial_score(item.get("trade_plan") or {}, df)
    return items


# KRX와 NASDAQ은 데이터 수집부를 분리 유지하고, 패턴 이후 매매선별 원칙만 공통 적용한다.
app.analyze_one = analyze_one_with_trade_context


def scan_all_candidates(universe, frames):
    """유형별 30개 절단을 제거하고 실제 탐지된 전체 후보 수를 유지한다."""
    buckets = {k: [] for k in app.LETTERS}
    stats = {"total": len(universe), "eligible": 0, "excluded": 0, "strong": 0, "normal": 0}
    for _, r in universe.iterrows():
        raw = str(r.Code)
        code = raw if str(r.Market).upper() == "NASDAQ" else raw.zfill(6)
        profile = app.liquidity_profile(frames.get(code), str(r.Market))
        if not profile:
            stats["excluded"] += 1
            continue
        stats["eligible"] += 1
        stats["strong" if profile["tier"] == "충분" else "normal"] += 1
        for item in app.analyze_one(code, str(r.Name), str(r.Market), frames.get(code)):
            item["liquidity"] = profile
            buckets[item["type"]].append(item)
    app.LIQUIDITY_STATS = stats
    app.SCAN_FRAMES = frames
    for k in app.LETTERS:
        buckets[k].sort(key=lambda x: -x["score"])
    print("liquidity", stats, "pattern totals", {k: len(buckets[k]) for k in app.LETTERS})
    return buckets


# KRX에서는 실제 전체 탐지 개수를 그대로 카드/탭에 표시한다.
app.scan = scan_all_candidates


def patch_scan_inline():
    p = Path('outputs/ojutam/scan.html')
    text = p.read_text(encoding='utf-8')
    text = re.sub(r'<div id="detailModal" class="modal">.*?</div></div><script src="https://unpkg.com/lightweight-charts@4\.2\.3/dist/lightweight-charts\.standalone\.production\.js"></script>', '<script src="https://unpkg.com/lightweight-charts@4.2.3/dist/lightweight-charts.standalone.production.js"></script>', text, count=1, flags=re.S)
    css = '''<style>
.modal,.modal-card,.modal-chart,.close{display:none!important}.expand{display:none}.expand.open{display:table-row}.expand td{padding:16px!important;background:#07100c}.expand-inner{display:block;width:100%;min-width:0}.inline-detail-chart{display:block;width:100%;height:470px;border:1px solid #17392a;border-radius:12px;overflow:hidden;background:#020609}.chart-title{display:flex;justify-content:space-between;gap:10px;align-items:center;margin-bottom:8px}.chart-title>div{display:flex;justify-content:space-between;align-items:center;width:100%}.chart-title b{font-size:15px}.chart-title small{color:#58d6b4}.target-strip{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.target-chip{padding:9px 12px;border:1px solid #58bfff;border-radius:10px;background:#08150f}.help-note{margin-top:14px;padding:14px 16px;border-left:2px solid var(--green);background:#0a1510}.help-note b,.help-note p{margin:3px 0}.help-note strong{color:#f5fff8}.row-click{cursor:pointer}.row-click:hover{background:#0d1b14}.judge-guide{margin:0 0 14px;padding:12px;border:1px solid #28513d;border-radius:15px;background:#06100b}.judge-guide summary{cursor:pointer;font-weight:900}.judge-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:10px}.judge-card{padding:10px;border:1px solid #244638;border-radius:10px;background:#08130e}.judge-card b{display:inline-block;padding:4px 8px;border-radius:999px;margin-bottom:5px}.judge-card p{margin:0;color:#c3d2ca;font-size:11px}.j1 b{color:#56e6a7;border:1px solid #1fa563}.j2 b{color:#ffd45f;border:1px solid #8b6c12}.j3 b{color:#7fb4ff;border:1px solid #3c65a0}.j4 b{color:#ff8c98;border:1px solid #9a3b48}.search-bar{display:flex;align-items:center;gap:10px;margin:12px 0}.search-bar input{flex:1;min-width:0;padding:11px 13px;border:1px solid #315543;border-radius:11px;background:#06100b;color:#f5fff8;font-size:14px}.search-bar select{padding:10px;border:1px solid #315543;border-radius:11px;background:#06100b;color:#f5fff8;font-size:13px}.type-past{margin:0 0 12px;padding:11px 14px;border:1px solid #315543;border-radius:11px;background:#06100b;color:#c3d2ca;font-size:13px;line-height:1.6}.type-past b{color:#f5fff8}.type-past:empty{display:none}.sum em{display:block;margin-top:3px;font-style:normal;font-size:11px;color:#91a79b}.search-bar span{color:#91a79b;font-size:12px}.scan-table{min-width:1180px;width:100%;table-layout:fixed}.scan-table th:nth-child(1){width:62px}.scan-table th:nth-child(2){width:34%}.scan-table th:nth-child(3){width:21%}.scan-table th:nth-child(4){width:62px}.scan-table th:nth-child(5){width:105px}.scan-table th:nth-child(6){width:135px}.scan-table th:nth-child(7){width:76px}.scan-table th:nth-child(8){width:90px}.scan-table th:nth-child(9){width:78px}.scan-table th,.scan-table td{font-size:12px;line-height:1.35;padding:10px 8px}.scan-table th{font-size:11px}.judge{display:inline-block;padding:5px 8px;border-radius:999px;font-size:11px;font-weight:800}.j-entry{color:#62efa8;border:1px solid #1fa563;background:#0b2b1d}.j-wait{color:#ffd45f;border:1px solid #8b6c12;background:#302809}.j-zone{color:#7fb4ff;border:1px solid #3c65a0;background:#0d2341}.j-stop{color:#ff8c98;border:1px solid #9a3b48;background:#3b1118}.mini-condition,.mini-distance{margin-top:4px;color:#91a79b;font-size:10px}.empty-row{padding:30px!important;text-align:center;color:#91a79b}
@media(max-width:760px){.judge-guide{padding:10px}.judge-grid{grid-template-columns:1fr 1fr}.judge-card{padding:8px}.judge-card p{font-size:10px}.scan-summary{grid-template-columns:repeat(3,1fr)!important;gap:6px!important}.sum{padding:8px!important;border-radius:10px!important;font-size:10px!important;line-height:1.2!important}.sum strong{font-size:16px!important}.tabs{gap:5px!important}.tab{padding:6px 9px!important;font-size:11px!important}.search-bar{margin:8px 0;flex-wrap:wrap}.search-bar input{flex-basis:100%}.search-bar input{padding:9px 10px;font-size:13px}.table-wrap{overflow:visible!important;border:0!important}.scan-table{min-width:0!important;width:100%!important}.scan-table thead{display:none}.scan-table,.scan-table tbody{display:block;width:100%}.scan-table tr.row-click{display:grid;grid-template-columns:28px minmax(110px,1.25fr) 88px 54px;gap:5px 8px;padding:10px 6px;border-bottom:1px solid #173226;align-items:center}.scan-table tr.row-click td{display:block!important;padding:0!important;border:0!important;white-space:normal!important;font-size:11px!important}.c-star{grid-column:1;grid-row:1/3}.c-stock{grid-column:2;grid-row:1/3}.c-judge{grid-column:3;grid-row:1/3}.c-score{grid-column:4;grid-row:1}.c-price{grid-column:4;grid-row:2}.scan-table tr.row-click td.c-entry,.scan-table tr.row-click td.c-stop,.scan-table tr.row-click td.c-target,.scan-table tr.row-click td.c-rr{display:none!important}.c-stock b{font-size:12px}.c-stock .sub,.mini-condition,.mini-distance{font-size:9px!important}.judge{font-size:9px!important;padding:4px 6px}.expand.open{display:block!important;width:100%!important}.expand.open td{display:block!important;width:100%!important;padding:10px 0!important;border:0!important}.expand-inner{width:100%!important;min-width:0!important}.inline-detail-chart{height:320px;width:100%!important;max-width:none!important;min-width:0!important}.inline-detail-chart>div,.inline-detail-chart table,.inline-detail-chart canvas{max-width:100%!important}.help-note{padding:10px 11px;font-size:11px}.target-chip{padding:7px 8px;font-size:10px}.chart-title b{font-size:13px}}
@media(max-width:430px){.judge-grid{grid-template-columns:1fr 1fr}.scan-summary{grid-template-columns:1fr 1fr!important}.scan-table tr.row-click{grid-template-columns:24px minmax(100px,1fr) 78px 48px;gap:4px 6px;padding:9px 2px}.inline-detail-chart{height:285px}}
</style>'''
    text = text.replace('</head>', css + '</head>', 1)
    guide = '''<details class="judge-guide" open><summary>▼ 🐱 차트 현재판단 보는 법</summary><div class="judge-grid"><div class="judge-card j1"><b>진입 검토</b><p>일봉 구조가 진입 조건에 가까운 후보.</p></div><div class="judge-card j2"><b>확인 대기</b><p>마지막 지지·안착 확인이 남은 후보.</p></div><div class="judge-card j3"><b>진입가 대기</b><p>계획한 가격구간까지 기다리는 후보.</p></div><div class="judge-card j4"><b>추격 금지</b><p>핵심 구간을 지나 새 구조를 기다리는 후보.</p></div></div></details>'''
    marker = '<section class="panel intro"><h2>전체 스캔 결과</h2>'
    text = text.replace(marker, guide + marker, 1)
    text = text.replace('</section><section id="scanSummary" class="scan-summary">', '</section><div class="search-bar"><input id="stockSearch" type="search" inputmode="search" placeholder="종목명 또는 종목코드 검색"><span id="searchCount"></span></div><p id="typePast" class="type-past"></p><section id="scanSummary" class="scan-summary">', 1)
    text = text.replace('<thead><tr><th>종목</th><th>유형</th><th>점수</th><th>흐름</th><th>한줄정리</th><th>관심</th></tr></thead>', '<thead><tr><th>관심</th><th>종목</th><th>현재판단·남은 조건</th><th>모양<br>점수</th><th>현재가·진입거리</th><th>평균진입</th><th>손절</th><th>1차 목표</th><th>손익비</th></tr></thead>', 1)
    text = text.replace('KRX 일봉 스캐너 정상 · 분봉 미사용 · <b>종목을 누르면 차트 상세</b>', 'KRX 일봉 스캐너 정상 · 분봉 미사용 · <b>종목을 누르면 아래에서 상세 펼침</b>')
    text = text.replace('<section id="scanSummary" class="scan-summary">', '<div id="pScopeControls" hidden><button class="tab" onclick="showAllPatternRows()">유형 전체 보기</button><span class="sub">P유형은 기존 A~G 후보의 완성 일봉 형태입니다. 기본 6개만 먼저 표시합니다.</span></div><section id="pExamples" class="panel" hidden></section><section id="scanSummary" class="scan-summary">', 1)
    text = text.replace('</head>', '<style>.p-example-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.p-example-chart{height:190px;width:100%}#pScopeControls{margin:10px 0 14px}#pScopeControls[hidden],#pExamples[hidden]{display:none}@media(max-width:760px){.p-example-grid{grid-template-columns:1fr}}</style></head>', 1)
    text = re.sub(r'scan_v6\.js(?:\?[^"\']*)?', 'scan_v6.js?v=20261226-find1', text)
    p.write_text(text, encoding='utf-8')


def validate_chart_script():
    p = Path('outputs/ojutam/scan_v6.js')
    text = p.read_text(encoding='utf-8')
    required = ['function drawInline', 'LightweightCharts.createChart', 'addCandlestickSeries', 'ResizeObserver', 'liqText']
    missing = [x for x in required if x not in text]
    if missing:
        raise RuntimeError('scan_v6.js missing: ' + ', '.join(missing))
    if "})();:''}" in text or text.count('function pins()') != 1:
        raise RuntimeError('scan_v6.js appears duplicated/corrupted')


def make_type_list_pages():
    src = Path('outputs/ojutam/scan.html').read_text(encoding='utf-8')
    names = {'A': '급등 후 첫 눌림', 'B': '바닥·박스 하단 반등', 'C': '박스 상단 돌파', 'D': '재탈환·압축', 'E': '급락 후 기술적 반등', 'F': '고점권·과거 매물대', 'G': '주봉 EMA50 첫 터치', 'P1': '좁은 박스', 'P2': '넓은 박스 반등', 'P3': '단기 상승', 'P4': '큰 폭 박스'}
    for k, name in names.items():
        text = src.replace('<body>', '<body data-ojutam-filter="' + k + '">', 1)
        text = text.replace('<title>전체 스캔 결과', '<title>' + k + '형 · ' + name, 1)
        text = text.replace('<h2>전체 스캔 결과</h2>', '<h2>' + k + '형 · ' + name + '</h2>', 1)
        text = text.replace('A~F 유형 필터 → 종목 클릭 → 일봉 차트와 핵심구간 확인', k + '형 후보를 리스트로 먼저 보고, 종목을 누르면 일봉 차트와 평균진입·손절·1차·2차 목표를 확인', 1)
        Path(f'outputs/ojutam/type_{k.lower()}.html').write_text(text, encoding='utf-8')


def patch_pattern_nav():
    root = Path('outputs/ojutam')
    links = ''.join(f'<a href="type_p{i}.html">P{i}형</a>' for i in range(1,5))
    for page in root.glob('*.html'):
        text = page.read_text(encoding='utf-8')
        marker = '<a href="type_g.html">G형</a>'
        if marker in text and '<a href="type_p1.html">P1형</a>' not in text:
            text = text.replace(marker, marker + links, 1)
        page.write_text(text, encoding='utf-8')


def patch_index_labels():
    p = Path('outputs/ojutam/index.html')
    text = p.read_text(encoding='utf-8')
    replacements = {'data-i="15">15m': 'data-i="15">15분', 'data-i="60">1h': 'data-i="60">1시간', 'data-i="240">4h': 'data-i="240">4시간', 'data-i="D">1D': 'data-i="D">일봉', 'data-i="W">1W': 'data-i="W">주봉'}
    for a, b in replacements.items():
        text = text.replace(a, b)
    p.write_text(text, encoding='utf-8')


def patch_all_pages_release_footer():
    """OJUTAM의 모든 생성 HTML 하단에 발행자/저작권/버전 타임라인을 표시한다."""
    root = Path('outputs/ojutam')
    css = '''<style id="ojutam-release-footer-style">
.ojutam-release-footer{max-width:1640px;margin:48px auto 20px;padding:18px 20px;border-top:1px solid #17392a;color:#789489;font-size:11px;line-height:1.55}.ojutam-release-main{display:flex;gap:10px 18px;align-items:center;justify-content:space-between;flex-wrap:wrap}.ojutam-release-main b{color:#b7d5c8;letter-spacing:.04em}.ojutam-release-copy{color:#5f786d}.ojutam-release-history{margin-top:10px;border:1px solid #17392a;border-radius:10px;background:#06100b;padding:8px 11px}.ojutam-release-history summary{cursor:pointer;color:#92ad9f;font-weight:700}.ojutam-release-history ul{margin:8px 0 2px;padding-left:18px}.ojutam-release-history li{margin:3px 0}.ojutam-release-ver{color:#72e7b1;font-weight:800}@media(max-width:760px){.ojutam-release-footer{margin-top:28px;padding:14px 12px;font-size:10px}.ojutam-release-main{display:block}.ojutam-release-copy{margin-top:5px}}
</style>'''
    footer = '''<footer class="ojutam-release-footer" data-release="v4.1"><div class="ojutam-release-main"><div><b>Published by JIWON · OJUTAM</b> &nbsp; <span class="ojutam-release-ver">v4.1</span></div><div class="ojutam-release-copy">© 2026 JIWON. All Rights Reserved. Unauthorized copying, reproduction or redistribution prohibited.</div></div><details class="ojutam-release-history"><summary>Version history · 업데이트 기록</summary><ul><li><span class="ojutam-release-ver">v4.1 · 2026-09-08</span> — 유형별 실제 전체 탐지 수 표시 · 전 페이지 발행/저작권/버전 타임라인 적용</li><li><span class="ojutam-release-ver">v4.0 · 2026-09-07</span> — 현재 위치 중심 우선순위 · 평균진입가 · 구조 손절 · 1차/2차 목표 적용</li></ul></details></footer>'''
    for p in root.rglob('*.html'):
        text = p.read_text(encoding='utf-8')
        text = re.sub(r'<style id="ojutam-release-footer-style">.*?</style>', '', text, flags=re.S)
        text = re.sub(r'<footer class="ojutam-release-footer".*?</footer>', '', text, flags=re.S)
        if '</head>' in text:
            text = text.replace('</head>', css + '</head>', 1)
        if '</body>' in text:
            text = text.replace('</body>', footer + '</body>', 1)
        else:
            text += footer
        p.write_text(text, encoding='utf-8')


def generate(universe, buckets, date):
    v6.generate(universe, buckets, date)
    us = str(universe.Market.iloc[0]).upper() == 'NASDAQ'
    previous = session_root / 'outputs' / 'ojutam' / ('us/prices.json' if us else 'prices.json')
    extra = {} if us else session.krx_listing_frames()
    session.write_prices(Path('outputs/ojutam/prices.json'), previous, app.SCAN_FRAMES, extra, date)
    if not us:
        markets = {c: f.attrs.get('market') for c, f in extra.items()} | {str(r.Code): str(r.Market) for r in universe.itertuples()}
        krx_close.patch(Path('outputs/ojutam/prices.json'), markets)
    patch_scan_inline()
    validate_chart_script()
    make_type_list_pages()
    patch_pattern_nav()
    patch_index_labels()
    patch_all_pages_release_footer()


app.generate = generate
if __name__ == '__main__':
    app.main()
