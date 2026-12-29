"""길라잡이 화면과 비트코인 신호등 연결."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scanner"))
import guide_home as g  # noqa: E402
import market_regime as m  # noqa: E402
import oco_home as o  # noqa: E402

NOW = 1_800_000_000
LIGHT = {"color": "red", "title": "새로 사지 않기", "text": "글"}


def coin(verdict="buy", ex="up", **kw):
    v = {"verdict": verdict, "why": "이유", "price": 100.0, "box": {"kind": "확정", "bottom": 90.0, "top": 150.0}, "pos": .16, "buy": 99.0, "sell": 132.0, "bad": 88.0, **kw}
    return {"ex": ex, "key": "KRW-<X>", "name": "<b>코인", "cur": "원", "v": v, "svg": ""}


def sample(code="NORMAL", block=False, coins=None, at=NOW):
    empty = {"total": 0, "done": 0, "good": 0, "avg": None}
    return {"at": at * 1000, "code": code, "block": block, "light": LIGHT, "btc": {**coin()["v"], "price": 50000}, "coins": coins if coins is not None else [coin()],
            "score": {"since": at * 1000, "buy": empty, "held": empty, "sell": empty, "recent": []}}


PAST = {"from": 1, "to": 2, "coins": ["가"], "base": 0.0, "light": {"RISK": {"n": 5, "avg": -.04}},
        "buy": {"total": 74, "done": 74, "good": 14, "avg": -.021}, "held": {"total": 1, "done": 1, "good": 0, "avg": -.1}, "sell": {"total": 4, "done": 4, "good": 2, "avg": .03}}


def test_gate_only_when_blocked_and_fresh():
    assert g.center_gate(sample(), NOW) is None
    assert g.center_gate(sample("TRIM", True), NOW)[0] == "PROTECT"
    assert g.center_gate(sample("RISK", True), NOW)[0] == "BLOCK"
    assert g.center_gate(sample("DOWN", True), NOW)[0] == "BLOCK"
    assert g.center_gate(sample("TRIM", True), NOW + 10 * 3600) is None
    assert g.center_gate(sample("TRIM", True), NOW - 60) is None
    assert g.center_gate({}, NOW) is None


def test_stale_guide_hides_every_signal():
    out = g.block(sample(), PAST, NOW + 10 * 3600)
    assert "판단 보류" in out and "살 만한 자리" not in out and "gd-calc" not in out


def test_buy_card_shows_points_and_past_record():
    out = g.block(sample(), PAST, NOW)
    for word in ("저점", "매수점", "매도존", "고점", "틀린 가격", "74번 중 14번", "낫지 않았어요"):
        assert word in out
    assert 'data-plan="now"' in out and "<b>코인" not in out.replace("<b>&lt;b&gt;코인", "")
    assert 'data-plan="now"' not in g.block(sample("TRIM", True), PAST, NOW)
    assert 'data-plan="later"' in g.block(sample(coins=[coin("sell")]), PAST, NOW)


def test_sell_line_and_account_are_shown():
    acc = {"from": 1, "n": 9, "year": .16, "down": -.37, "btcYear": .01, "btcDown": -.67}
    out = g.block(sample(coins=[coin("hot", line=95.0)]), {**PAST, "account": [acc, acc]}, NOW)
    for word in ("위쪽, 들고 가기", "파는 선", "95원", "+16.0%", "-37.0%", "+1.0%", "살아남은"):
        assert word in out
    assert "파는 선" not in g.block(sample(coins=[coin("wait", line=120.0)]), PAST, NOW)


def test_every_verdict_renders_without_optional_parts():
    for verdict in g.VERDICT:
        c = coin(verdict)
        c["v"] = {"verdict": verdict, "why": "이유", "price": None}
        assert g.VERDICT[verdict][0] in g.block(sample(coins=[c]), {**PAST}, NOW)
    assert "시세를 받은 코인이 없어요" in g.block(sample(coins=[]), PAST, NOW)


def test_market_regime_is_locked_by_center():
    regime = {"stage": "M3", "alt_entry_limit_pct": 65, "reasons": ["원래"], "gates": {"A": {"code": "ALLOW"}, "C": {"code": "ALLOW"}}}
    assert m.apply_center(regime, None) == regime
    assert m.apply_market_gate({"type": "A", "action": "진입 검토"}, regime)["action"] == "진입 검토"
    trim, risk = m.apply_center(regime, ("PROTECT", "정리")), m.apply_center(regime, ("BLOCK", "깨짐"))
    assert trim["alt_entry_limit_pct"] == 0 and regime["alt_entry_limit_pct"] == 65
    row = m.apply_market_gate({"type": "A", "action": "진입 검토"}, trim)
    assert row["action"] == "익절 우선" and not row["market_gate"]["entry_allowed"]
    assert m.apply_market_gate({"type": "A", "action": "진입 검토"}, risk)["action"] == "시장 대기"
    assert m.apply_market_gate({"type": "A", "action": "추격 금지"}, trim)["action"] == "추격 금지"


def test_home_cards_wait_when_blocked():
    rows = [{"st": "진입 검토", "label": "진입 검토", "note": ""}, {"st": "추격 금지", "label": "추격 금지", "note": "가"}]
    assert o.hold_back([dict(r) for r in rows], None) == rows
    out = o.hold_back([dict(r) for r in rows], ("PROTECT", "신호등"))
    assert out[0]["label"] == "비트 때문에 보류" and out[1] == rows[1]


def test_broken_guide_does_not_break_home(tmp_path):
    old = g.OUT
    try:
        g.OUT = tmp_path
        assert g.center_gate() is None and "판단 보류" in o.guide_block()
        (tmp_path / "guide.json").write_text(json.dumps({"at": g.time.time() * 1000 - 1}), encoding="utf-8")
        assert "판단 알림" in o.guide_block() and g.center_gate() is None
    finally:
        g.OUT = old


def test_binance_scan_is_locked_by_center():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scanner_binance"))
    import binance_spot_scanner as b
    regime = {"stage": "M3", "alt_entry_limit_pct": 65, "reasons": [], "gates": {"A": {"code": "ALLOW"}}}
    assert b.center_lock(regime, None) is regime
    locked = b.center_lock(regime, ("BLOCK", "깨짐"))
    assert b.apply_gate({"type": "A", "pattern_action": "진입 검토"}, locked)["action"] == "시장 대기"


def test_support_inside_the_zone_is_not_shown_above_price():
    v = {"verdict": "hot", "why": "이유", "price": 49144.53, "box": {"kind": "초기", "bottom": 40832.87, "top": 51100.24},
         "buy": 42372.97, "sell": 48020.03, "bad": 39538.92, "sup": {"kind": "예전 지지대", "bottom": 48387.5, "top": 49612.5}}
    html = g.points(v, "$")
    assert "지지선" in html and "$48,388" in html
    assert "$49,613" not in html
    assert g.level_issues(g.align_levels(v)) == []
    shown = g.shown_levels(v)
    assert shown["support"] < v["price"]


def test_ended_box_relabels_high_low_and_keeps_stop_under_support():
    v = {"verdict": "wait", "why": "이유", "price": 2130000, "box": {"kind": "초기", "bottom": 1744000, "top": 2069000, "ended": True},
         "buy": 2122200, "sell": None, "bad": 2014732, "sup": {"kind": "예전 지지대", "bottom": 2069800, "top": 2122200}}
    html = g.points(v, "원")
    assert "예전 고점" in html and "예전 저점" in html
    assert "지지선" in html and "2,122,200원" in html
    assert "틀린 가격" in html
    assert g.level_issues(g.align_levels(v)) == []


def test_live_guide_json_has_no_level_contradictions():
    guide = json.loads((Path(__file__).resolve().parents[1] / "outputs" / "guide" / "guide.json").read_text(encoding="utf-8"))
    rows = [guide["btc"], *[c["v"] for c in guide["coins"]]]
    for v in rows:
        assert g.level_issues(g.align_levels(v)) == [], v.get("price")


def test_low_count_and_half_sell_price():
    low = {"price": 90.0, "n": 3, "now": True, "near": True, "stop": True}
    out = g.block(sample(coins=[coin("third", low=low, half=130.0), coin("skip", low=low, half=None, line=95.0)]), PAST, NOW)
    assert "지금 3번째 저점" in out and "새로 사지 않아요" in out
    assert "절반 이상 팔기" in out and "위에 전고점 없음" in out
    assert "3번째 이상 저점, 안 사기 2" in out and "3번째 저점, 안 사기<" in out
    assert "data-plan=\"now\"" not in out
