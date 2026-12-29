"""오주탐 국장·미장에 '내 종목'을 넣는다: 스캔 후보가 아니어도 상장된 모든 종목을 찾아 별표로 저장하고 가격을 지켜본다.

화면 코드는 오코탐과 같은 scanner/guide/my.mjs, 종목 자료는 scanner/guide/stocks.mjs가 stock-data 자리에 올린 것을 쓴다.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
from pathlib import Path

import guide_home

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "ojutam"
GUIDE = Path(__file__).resolve().parent / "guide"
START, END = "<!-- OJUTAM-MY:START -->", "<!-- OJUTAM-MY:END -->"
REPO = "anna0205ms-stack/today-coin-explorer"
# 앞의 것이 안 되면 뒤의 것에서 받는다. 미리보기는 OJUTAM_STOCKS로 바꾼다.
BASES = os.environ.get("OJUTAM_STOCKS", f"https://raw.githubusercontent.com/{REPO}/stock-data/ https://cdn.jsdelivr.net/gh/{REPO}@stock-data/")
# 살 자리 신호는 코인에서만 시험했다. 주식에서는 연습이라고 적는다.
NAMES = {k: list(v[:2]) for k, v in guide_home.VERDICT.items()} | {"buy": ["반전 확인 (연습)", "g"], "held": ["지수 때문에 보류", "y"]}


def attrs(market: str) -> str:
    src = " ".join(f"{b}{market}/" for b in BASES.split())
    return f'data-src="{html.escape(src, quote=True)}" data-names="{html.escape(json.dumps(NAMES, ensure_ascii=False), quote=True)}"'


def assets(market: str) -> str:
    version = hashlib.sha1((GUIDE / "my.mjs").read_bytes() + (GUIDE / "picture.mjs").read_bytes() + (GUIDE / "levels.mjs").read_bytes()).hexdigest()[:8]
    return f'<style>{(GUIDE / "my.css").read_text(encoding="utf-8")}</style><script type="module" src="{"../" if market == "us" else ""}my/my.mjs?v={version}"></script>'


def section(market: str) -> str:
    return (f'{START}<section class="my" id="myCoins" {attrs(market)}><div class="my-head"><h2>내 종목</h2><span class="my-count"></span><span class="my-when"></span></div><div class="my-import" hidden></div>'
            '<input type="search" aria-label="종목 찾기" placeholder="종목 이름이나 코드 찾기" autocomplete="off"><div class="my-found" aria-live="polite"></div><div class="my-grid"></div>'
            '<div class="my-foot"><button type="button" class="my-move" hidden>다른 기기로 옮기기</button><p class="my-sub">별표와 산 가격은 지금 쓰는 브라우저에만 저장돼요.</p></div></section>'
            f'{assets(market)}{END}')


INTRO = ('<section class="panel intro"><h2>관심종목</h2><p class="sub">가진 종목과 지켜볼 종목을 저장하고 가격이 어떻게 움직이는지 보는 곳</p>'
         '<p class="sub">① 이름으로 찾기 → ② ☆ 눌러 저장 → ③ 샀으면 산 가격 적기 → ④ 차트와 할 일 보기</p></section>')


def patch(text: str, name: str, market: str) -> str:
    """같은 화면에 여러 번 돌려도 한 번만 들어간다."""
    text = re.sub(re.escape(START) + ".*?" + re.escape(END), "", text, flags=re.S)
    text = re.sub(r'(watchlist\.html">)(?:내 매매 추적 목록|관심종목 추적)<', r"\1관심종목<", text)
    if name == "watchlist.html":
        text = re.sub(r'<section class="panel intro">.*?</section>(?=\s*<div id="watch")', lambda _: INTRO + section(market), text, count=1, flags=re.S)
        if START not in text:
            raise RuntimeError(f"{market} 관심종목 화면에서 내 종목을 넣을 자리를 못 찾음")
        # 추적 목록은 scan_data.json을 읽어 그린다. 화면에 통째로 들어 있던 후보 자료(최대 17MB)는 쓰이지 않아 뺀다.
        text = re.sub(r"<script>const rows=\[.*?\];function renderWatch\(\).*?</script>", "", text, count=1, flags=re.S)
    elif 'id="stockSearch"' in text:
        text = re.sub(r'(<input id="stockSearch".*?</div>)', lambda m: f'{m[1]}{START}<div id="myFind" {attrs(market)}></div>{assets(market)}{END}', text, count=1, flags=re.S)
    return text


def main() -> None:
    (OUT / "my").mkdir(parents=True, exist_ok=True)
    for f in ("my.mjs", "picture.mjs", "levels.mjs"):
        shutil.copyfile(GUIDE / f, OUT / "my" / f)
    n = 0
    for market, folder in (("kr", OUT), ("us", OUT / "us")):
        for page in folder.glob("*.html"):
            old = page.read_text(encoding="utf-8")
            new = patch(old, page.name, market)
            n += START in new
            if new != old:
                page.write_text(new, encoding="utf-8")
    print("오주탐 내 종목 화면", n)


if __name__ == "__main__":
    main()
