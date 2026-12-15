from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "ojutam"

KRX_2026 = [
    ("2026-01-01", "신정", "휴장"),
    ("2026-02-16", "설 연휴", "휴장"),
    ("2026-02-17", "설날", "휴장"),
    ("2026-02-18", "설 연휴", "휴장"),
    ("2026-03-02", "3·1절 대체공휴일", "휴장"),
    ("2026-05-01", "근로자의 날", "휴장"),
    ("2026-05-05", "어린이날", "휴장"),
    ("2026-05-25", "부처님오신날 대체공휴일", "휴장"),
    ("2026-06-03", "전국동시지방선거일", "휴장"),
    ("2026-07-17", "제헌절", "휴장"),
    ("2026-08-17", "광복절 대체공휴일", "휴장"),
    ("2026-09-24", "추석 연휴", "휴장"),
    ("2026-09-25", "추석", "휴장"),
    ("2026-09-28", "추석 대체공휴일", "휴장"),
    ("2026-10-05", "개천절 대체공휴일", "휴장"),
    ("2026-10-09", "한글날", "휴장"),
    ("2026-12-25", "성탄절", "휴장"),
    ("2026-12-31", "연말휴장", "휴장"),
]

NASDAQ_2026 = [
    ("2026-01-01", "New Year's Day", "휴장"),
    ("2026-01-19", "Martin Luther King Jr. Day", "휴장"),
    ("2026-02-16", "Presidents Day", "휴장"),
    ("2026-04-03", "Good Friday", "휴장"),
    ("2026-05-25", "Memorial Day", "휴장"),
    ("2026-06-19", "Juneteenth", "휴장"),
    ("2026-07-03", "Independence Day (Observed)", "휴장"),
    ("2026-09-07", "Labor Day", "휴장"),
    ("2026-11-26", "Thanksgiving Day", "휴장"),
    ("2026-11-27", "Day after Thanksgiving", "조기폐장 13:00 ET"),
    ("2026-12-24", "Christmas Eve", "조기폐장 13:00 ET"),
    ("2026-12-25", "Christmas Day", "휴장"),
]

START = "<!-- OJUTAM-MARKET-CALENDAR:START -->"
END = "<!-- OJUTAM-MARKET-CALENDAR:END -->"

CSS = """<style id=\"ojutam-market-calendar-style\">
.market-calendar{max-width:1500px;margin:8px auto 0;padding:0 22px;font:12px/1.45 system-ui,'Noto Sans KR',sans-serif;color:#9fb4a9}.market-calendar-box{border:1px solid #244b38;border-radius:12px;background:#07100c;padding:9px 12px}.market-calendar-line{display:flex;gap:8px 12px;align-items:center;flex-wrap:wrap}.market-calendar-title{font-weight:900;color:#dfffee}.market-calendar-status{font-weight:800;color:#00e783}.market-calendar-status.closed{color:#ff8c98}.market-calendar-status.early{color:#ffd45f}.market-calendar-next{color:#b9d0c4}.market-calendar details{margin-top:5px}.market-calendar summary{cursor:pointer;color:#6f8b7e}.market-calendar-list{display:flex;gap:5px 12px;flex-wrap:wrap;margin-top:6px;color:#789489}.market-calendar-list span{white-space:nowrap}@media(max-width:760px){.market-calendar{padding:0 12px;margin-top:6px;font-size:10px}.market-calendar-box{padding:8px 9px}.market-calendar-line{gap:5px 8px}}
</style>"""


def _today(is_us: bool):
    tz = ZoneInfo("America/New_York") if is_us else ZoneInfo("Asia/Seoul")
    return datetime.now(tz).date()


def _status_and_next(items, today):
    today_s = today.isoformat()
    today_item = next((x for x in items if x[0] == today_s), None)
    future = [x for x in items if x[0] > today_s]
    nxt = future[0] if future else None
    if today_item:
        cls = "early" if "조기" in today_item[2] else "closed"
        status = f"오늘 {today_item[2]} · {today_item[1]}"
    elif today.weekday() >= 5:
        cls = "closed"
        status = "오늘 주말 휴장"
    else:
        cls = ""
        status = "오늘 정상 개장일"
    return cls, status, nxt


def _fmt_date(s: str) -> str:
    d = datetime.fromisoformat(s)
    weekday = "월화수목금토일"[d.weekday()]
    return f"{d.month}/{d.day}({weekday})"


def live_script(is_us: bool) -> str:
    """휴장 여부와 데이터 지연은 페이지를 만든 날이 아니라 보는 시점을 기준으로 계산한다."""
    config = json.dumps({
        "tz": "America/New_York" if is_us else "Asia/Seoul",
        "events": NASDAQ_2026 if is_us else KRX_2026,
        "year": 2026,
        # 예약 갱신이 끝났어야 하는 시각(현지). 이 시각 전에는 직전 거래일 데이터가 최신이다.
        "ready": "23:30" if is_us else "21:00",
    }, ensure_ascii=False)
    return "<script>(()=>{const C=" + config + LIVE_JS + "})()</script>"


LIVE_JS = r""";
const box=document.currentScript.previousElementSibling,parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:C.tz,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(window.OJU_NOW?new Date(window.OJU_NOW):new Date()).map(p=>[p.type,p.value]));
const today=`${parts.year}-${parts.month}-${parts.day}`,time=`${parts.hour}:${parts.minute}`,closed=new Set(C.events.filter(e=>e[2]==='휴장').map(e=>e[0]));
const utc=s=>new Date(s+'T00:00:00Z'),weekend=s=>[0,6].includes(utc(s).getUTCDay()),open=s=>!weekend(s)&&!closed.has(s),shift=(s,n)=>{const d=utc(s);d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)},label=s=>`${+s.slice(5,7)}/${+s.slice(8)}(${'일월화수목금토'[utc(s).getUTCDay()]})`;
const known=today.startsWith(String(C.year)),ev=C.events.find(e=>e[0]===today),next=C.events.find(e=>e[0]>today),st=box.querySelector('.market-calendar-status'),nx=box.querySelector('.market-calendar-next');
st.textContent=ev?`오늘 ${ev[2]} · ${ev[1]}`:weekend(today)?'오늘 주말 휴장':known?'오늘 정상 개장일':'휴장 일정 업데이트 필요';
st.className='market-calendar-status '+(ev?(ev[2]==='휴장'?'closed':'early'):weekend(today)||!known?'closed':'');
nx.textContent=next?`다음 일정 ${label(next[0])} · ${next[1]} · ${next[2]}`:'등록된 다음 일정 없음';
const check=()=>{const data=(document.querySelector('.time b')?.textContent||'').trim();if(!/^\d{4}-\d\d-\d\d$/.test(data)||!known)return;let expected=time>=C.ready?today:shift(today,-1);while(!open(expected))expected=shift(expected,-1);let late=0;for(let d=shift(data,1);d<=expected;d=shift(d,1))if(open(d))late++;if(!late)return;const w=document.createElement('div');w.setAttribute('role','status');w.style.cssText='margin-top:8px;padding:8px 10px;border:1px solid #9a3b48;border-radius:9px;background:#3b1118;color:#ffd5da;font-weight:700';w.textContent=`⚠️ 데이터가 ${late}거래일 늦었어요. ${data} 기준이니 현재 판단으로 쓰지 마세요.`;box.querySelector('.market-calendar-box').appendChild(w)};
document.readyState==='loading'?document.addEventListener('DOMContentLoaded',check):check();
"""


def block(is_us: bool) -> str:
    items = NASDAQ_2026 if is_us else KRX_2026
    market = "NASDAQ" if is_us else "KRX"
    today = _today(is_us)
    cls, status, nxt = _status_and_next(items, today)
    next_text = "올해 예정 휴장 없음" if not nxt else f"다음 일정 {_fmt_date(nxt[0])} · {nxt[1]} · {nxt[2]}"
    rows = "".join(f"<span>{_fmt_date(d)} {name} · {kind}</span>" for d, name, kind in items if d >= today.isoformat())
    note = "미국 동부시간(ET) 기준" if is_us else "한국시간(KST) 기준"
    return (
        START + CSS +
        '<section class="market-calendar"><div class="market-calendar-box">'
        '<div class="market-calendar-line">'
        f'<span class="market-calendar-title">📅 {market} 휴장일</span>'
        f'<span class="market-calendar-status {cls}">{status}</span>'
        f'<span class="market-calendar-next">{next_text}</span>'
        f'<span>· {note}</span>'
        '</div>'
        '<details><summary>2026 휴장·조기폐장 일정 보기</summary>'
        f'<div class="market-calendar-list">{rows}</div></details>'
        '</div></section>' + live_script(is_us) + END
    )


def patch(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    text = re.sub(re.escape(START) + r".*?" + re.escape(END), "", text, flags=re.S)
    rel = path.relative_to(OUT)
    is_us = bool(rel.parts and rel.parts[0] == "us")
    insert_at = text.lower().find("<div class=\"wrap\"")
    if insert_at < 0:
        body_end = text.lower().find(">", text.lower().find("<body"))
        insert_at = body_end + 1 if body_end >= 0 else 0
    text = text[:insert_at] + block(is_us) + text[insert_at:]
    path.write_text(text, encoding="utf-8")
    return True


def main() -> None:
    pages = list(OUT.rglob("*.html")) if OUT.exists() else []
    for p in pages:
        patch(p)
    print("OJUTAM market calendar patched:", len(pages))


if __name__ == "__main__":
    main()
