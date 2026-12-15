#!/usr/bin/env python3
"""오주탐 '오늘 볼 5개'를 카카오 나에게 보내기로 하루 한 번 보낸다. 같은 스캔 날짜는 다시 보내지 않는다."""
from __future__ import annotations

import json
import os
from pathlib import Path

from kakao_notifier import post

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "ojutam"
STATE = ROOT / "history" / "ojutam_kakao_state.json"
SITE = "https://anna0205ms-stack.github.io/today-coin-explorer/ojutam/"
MARKETS = {"kr": ("국장", OUT, SITE), "us": ("미장", OUT / "us", SITE + "us/")}
LIMIT = 200  # 카카오 텍스트 메시지 글자 수 한도


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
    except ValueError:
        return default


def top5(candidates: list) -> list:
    best = {}
    for row in candidates:  # 한 종목이 여러 유형이면 점수 높은 하나만
        if row["code"] not in best or row["score"] > best[row["code"]]["score"]:
            best[row["code"]] = row
    return sorted(best.values(), key=lambda r: (-r["score"], r["code"]))[:5]


def message(label: str, data: dict, rows: list) -> str:
    lines = [f'[오주탐 {label}] {data["market_date"]} 오늘 볼 5개']
    for row in rows:
        plan = row.get("trade_plan") or {}
        name = row["name"] if label == "국장" else row["code"]  # 미장은 이름이 길어서 티커만
        lines.append(f'{name} {row["type"]}형 {row["score"]:.1f}점 · {plan.get("status", "")}')
    lines.append("매수 신호가 아니에요")
    return "\n".join(lines)[:LIMIT]


def pending(sent: dict) -> list:
    """보낼 시장 목록. 새 스캔 날짜일 때만."""
    todo = []
    for key, (label, folder, link) in MARKETS.items():
        data = load(folder / "scan_data.json", None)
        if not data or not data.get("candidates") or sent.get(key) == data["market_date"]:
            continue
        todo.append((key, data, message(label, data, top5(data["candidates"])), link))
    return todo


def main() -> None:
    key, refresh = os.getenv("KAKAO_REST_API_KEY"), os.getenv("KAKAO_REFRESH_TOKEN")
    if not key or not refresh:
        print("카카오 인증정보 없음 · 오주탐 알림 건너뜀")
        return
    sent = load(STATE, {})
    todo = pending(sent)
    if not todo:
        print("오주탐 새 알림 없음")
        return
    token = {"grant_type": "refresh_token", "client_id": key, "refresh_token": refresh}
    if os.getenv("KAKAO_CLIENT_SECRET"):
        token["client_secret"] = os.environ["KAKAO_CLIENT_SECRET"]
    access = post("https://kauth.kakao.com/oauth/token", token)["access_token"]
    for market, data, text, link in todo:
        template = {"object_type": "text", "text": text, "link": {"web_url": link, "mobile_web_url": link}}
        post("https://kapi.kakao.com/v2/api/talk/memo/default/send", {"template_object": json.dumps(template, ensure_ascii=False)}, access)
        sent[market] = data["market_date"]
        STATE.write_text(json.dumps(sent, ensure_ascii=False), encoding="utf-8")
        print("오주탐 카카오 전송", market, data["market_date"])


if __name__ == "__main__":
    main()
