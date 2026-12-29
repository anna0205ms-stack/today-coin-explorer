"""판단 알림 화면과 그림."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scanner"))
import alert_home as a  # noqa: E402
import alert_charts as c  # noqa: E402
import release_footer  # noqa: E402


SAMPLE = {
    "alerts": [{
        "id": "oco:KRW-ETH:1d:1",
        "name": "이더리움",
        "symbol": "KRW-ETH",
        "timeframe": "1d",
        "grade": "B",
        "market": "upbit",
        "response": "2번째 저점 반전 확인, 절반만 진입 검토",
        "entry_zone": [100, 110],
        "entry": 110,
        "stop": 90,
        "target": 140,
        "rr": 1.5,
        "currency": "원",
        "size_rule": "전체 돈의 1%",
        "conditions_passed": [{"id": "candle", "name": "캔들"}],
        "conditions_failed": [{"id": "rsi", "name": "RSI"}],
        "checklist": [
            {"id": "level", "name": "지지선·저항선", "kind": "core", "ok": True},
            {"id": "trendline", "name": "추세선", "kind": "core", "ok": True},
            {"id": "candle", "name": "캔들", "kind": "core", "ok": True},
            {"id": "rsi", "name": "RSI", "kind": "core", "ok": False},
            {"id": "rsi_retest", "name": "일봉 과매도 저점 재확인 후 회복 반전 봉 진입", "kind": "entry", "ok": False},
        ],
        "oversold": {"show": True, "n": 3, "of": 6, "items": [{"name": "RSI 과매도", "ok": True}]},
        "overbought": {"show": False, "n": 0, "of": 6, "items": []},
        "card": "alerts/cards/oco_KRW-ETH_1d_1.png",
    }],
    "blocked": [{"name": "리플", "symbol": "KRW-XRP", "why": "박스 하단 아래로 미끄러지는 중이라 매수 금지예요", "market": "upbit"}],
    "watch": [{"name": "이더리움", "symbol": "KRW-ETH", "market": "upbit", "oversold": {"show": True, "n": 3, "of": 6, "items": [{"name": "RSI 과매도", "ok": True}]}}],
    "backtest": {"n": 4, "note": "시험", "grades": {"A": {"done": 0}, "B": {"done": 4, "good": 1, "avg": -0.02}, "C": {"done": 0}}, "edge": {"A": None, "B": False, "C": None}, "withoutGate": {"n": 7}},
}


def test_alert_section_has_buttons_rules_and_forbid(tmp_path, monkeypatch):
    folder = tmp_path / "alerts"
    folder.mkdir()
    (folder / "latest.json").write_text(json.dumps(SAMPLE), encoding="utf-8")
    monkeypatch.setattr(a, "OUT", tmp_path)
    html = a.block("oco")
    for word in ("판단 알림", "진입함", "패스", "익절", "손절", "보유 중", "기록 CSV 받기", "지지선·저항선", "추세선", "캔들", "RSI", "박스 하단 이탈 뒤 반등 확인", "일봉 과매도 저점 재확인 후 회복 반전 봉 진입", "어떤 조건이 맞았나", "매수 금지", "3/6", "자세히"):
        assert word in html
    assert "<details class=\"ja-fold\">" in html
    assert " open" not in html.split("판단 알림", 1)[-1][:800]
    assert html.index("진입함") < html.index("어떤 조건이 맞았나")


def test_revisions_include_judgment_alerts():
    assert release_footer.HISTORY["oco"]["revision"] == 15
    assert release_footer.HISTORY["oju"]["revision"] == 16
    assert "매수 금지" in release_footer.HISTORY["oco"]["entries"][0][2]
    assert "매수 금지" in release_footer.HISTORY["oju"]["entries"][0][2]


def test_market_png_uses_site_box_not_forty_bar(tmp_path):
    bars = [[i * 86400000, 100 + i, 102 + i, 99 + i, 101 + i] for i in range(70)]
    src = tmp_path / "market.json"
    dest = tmp_path / "market.png"
    src.write_text(json.dumps({
        "title": "차트 감시 · 시장 3종",
        "note": "박스 = 사이트와 같은 박스 규칙",
        "panels": [
            {"name": "코스피", "sub": "일봉 · 최근 3개월", "fmt": "krw", "bars": bars, "box": {"bottom": 4586.8, "top": 5682.55}, "pos": 0.59, "price": 5139},
            {"name": "나스닥", "sub": "일봉 · 최근 3개월", "fmt": "usd", "bars": bars, "box": {"bottom": 22000, "top": 26000}, "pos": 0.69, "price": 24936},
            {"name": "비트코인", "sub": "4시간봉 · 최근 20일", "fmt": "btc", "bars": bars, "box": {"bottom": 40832, "top": 51100}, "pos": 0.44, "price": 48164},
        ],
    }), encoding="utf-8")
    assert c.draw_market(src, dest)
    assert dest.stat().st_size > 1000
    card = tmp_path / "card.png"
    c.draw_card({"name": "이더리움", "symbol": "KRW-ETH", "bars": bars, "box": {"bottom": 100, "top": 160}, "entry": 120, "stop": 95, "target": 150, "grade": "B", "response": "2번째 저점 반전 확인, 절반만 진입 검토", "timeframe": "1d"}, card)
    assert card.stat().st_size > 1000
    fig_labels = c._when(bars[0][0])
    assert fig_labels[2] == "/" and fig_labels != "0"
