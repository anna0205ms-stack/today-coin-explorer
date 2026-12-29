"""판단 알림 카드와 시장 3종 띠 그림을 그린다. 빨간 봉이 상승, 파란 봉이 하락."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import FancyBboxPatch, Rectangle

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
INK, UP, DN, BOX, MA20, MA50 = "#2b2f36", "#c25b4a", "#4a6fa5", "#8a94a6", "#c9a227", "#8a94a6"
FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
]


def _font():
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            fm.fontManager.addfont(path)
            plt.rcParams["font.family"] = fm.FontProperties(fname=path).get_name()
            return
    plt.rcParams["font.family"] = "sans-serif"


def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _fmt(v, kind):
    if v is None:
        return "-"
    if kind == "btc":
        return f"${v:,.0f}"
    if kind == "usd":
        return f"{v:,.0f}"
    if kind == "krw" and v >= 1000:
        return f"{v:,.0f}"
    if v >= 1000:
        return f"{v:,.0f}"
    return f"{v:.4g}"


def _when(ts, hourly=False):
    dt = __import__("datetime").datetime.fromtimestamp(ts / 1000, __import__("datetime").timezone.utc)
    return dt.strftime("%m/%d %H") if hourly else dt.strftime("%m/%d")


def _hourly(bars, timeframe=None):
    if timeframe in ("4h", "h4"):
        return True
    if len(bars) < 2:
        return False
    gap = abs(bars[1][0] - bars[0][0])
    return 0 < gap < 20 * 3600 * 1000


def _date_ticks(ax, bars, timeframe=None):
    step = max(len(bars) // 5, 1)
    hourly = _hourly(bars, timeframe)
    ax.set_xticks(range(0, len(bars), step))
    ax.set_xticklabels([_when(bars[i][0], hourly) for i in range(0, len(bars), step)])


def _ma(closes, n):
    out = []
    for i in range(len(closes)):
        out.append(sum(closes[i - n + 1 : i + 1]) / n if i + 1 >= n else None)
    return out


def _candles(ax, bars):
    for i, row in enumerate(bars):
        o, h, l, c = row[1], row[2], row[3], row[4]
        col = UP if c >= o else DN
        ax.vlines(i, l, h, color=col, lw=0.6)
        ax.add_patch(Rectangle((i - 0.3, min(o, c)), 0.6, max(abs(c - o), 1e-9), facecolor=col, edgecolor=col, lw=0.4))


def draw_market(src: Path, dest: Path) -> bool:
    data = _load(src, None)
    if not data or not data.get("panels"):
        return False
    _font()
    fig, axes = plt.subplots(3, 1, figsize=(8, 11), dpi=150)
    fig.patch.set_facecolor("white")
    for ax, panel in zip(axes, data["panels"]):
        bars = panel.get("bars") or []
        if len(bars) < 5:
            ax.set_axis_off()
            continue
        closes = [b[4] for b in bars]
        m20, m50 = _ma(closes, 20), _ma(closes, 50)
        _candles(ax, bars)
        ax.plot(range(len(bars)), m20, color=MA20, lw=0.9, label="20선")
        ax.plot(range(len(bars)), m50, color=MA50, lw=0.9, label="50선")
        box = panel.get("box") or {}
        if box.get("top") is not None and box.get("bottom") is not None:
            x0 = max(0, len(bars) - 40)
            for y, lab in ((box["top"], "박스 상단"), (box["bottom"], "박스 하단")):
                ax.hlines(y, x0, len(bars) - 1, color=BOX, lw=0.8, ls=(0, (4, 3)))
                ax.text(len(bars) + 0.5, y, f"{lab} {_fmt(y, panel.get('fmt'))}", va="center", fontsize=7, color=BOX)
        last = panel.get("price") or closes[-1]
        ax.axhline(last, color=INK, lw=0.4, alpha=0.4)
        ax.set_title(f"{panel['name']}  {_fmt(last, panel.get('fmt'))}", loc="left", fontsize=12, color=INK, pad=14)
        ax.text(0, 1.02, panel.get("sub") or "", transform=ax.transAxes, fontsize=7.5, color=BOX)
        pos = panel.get("pos")
        ax.text(1.0, 1.05, f"박스 안 위치 {pos * 100:.0f}%" if pos is not None else "박스 없음", transform=ax.transAxes, ha="right", fontsize=11, color=INK)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.tick_params(labelsize=7, colors=BOX, length=0)
        ax.grid(axis="y", color="#eceef2", lw=0.5)
        _date_ticks(ax, bars, "4h" if "4시간" in (panel.get("sub") or "") else "1d")
        ax.set_xlim(-1, len(bars) + 11)
        ax.legend(loc="lower left", fontsize=7, frameon=False, ncol=2, labelcolor=BOX)
    fig.suptitle(data.get("title") or "차트 감시 · 시장 3종", x=0.06, ha="left", fontsize=14, color=INK, y=0.995)
    fig.text(0.06, 0.005, data.get("note") or "", fontsize=7, color=BOX)
    dest.parent.mkdir(parents=True, exist_ok=True)
    plt.tight_layout(rect=(0, 0.015, 1, 0.98))
    fig.savefig(dest, facecolor="white")
    plt.close(fig)
    return True


def draw_card(item: dict, dest: Path) -> None:
    _font()
    bars = item.get("bars") or []
    fig, ax = plt.subplots(figsize=(8, 4.6), dpi=140)
    fig.patch.set_facecolor("white")
    if len(bars) >= 5:
        closes = [b[4] for b in bars]
        _candles(ax, bars)
        ax.plot(range(len(bars)), _ma(closes, 20), color=MA20, lw=0.9, label="20선")
        ax.plot(range(len(bars)), _ma(closes, 50), color=MA50, lw=0.9, label="50선")
        box = item.get("box") or {}
        if box.get("bottom") is not None and box.get("top") is not None:
            ax.hlines(box["top"], 0, len(bars) - 1, color=BOX, lw=0.8, ls=(0, (4, 3)))
            ax.hlines(box["bottom"], 0, len(bars) - 1, color=BOX, lw=0.8, ls=(0, (4, 3)))
        for y, lab, col in ((item.get("entry"), "진입", "#2b2f36"), (item.get("stop"), "틀린 가격", DN), (item.get("target"), "1차 목표", UP)):
            if y:
                ax.axhline(y, color=col, lw=0.7, ls=(0, (3, 2)))
                ax.text(len(bars) + 0.3, y, lab, va="center", fontsize=7, color=col)
        ax.set_xlim(-1, len(bars) + 8)
        _date_ticks(ax, bars, item.get("timeframe"))
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(labelsize=7, colors=BOX, length=0)
    ax.grid(axis="y", color="#eceef2", lw=0.5)
    grade = item.get("grade") or "-"
    fig.suptitle(f"{item.get('name') or ''}  {item.get('symbol') or ''}", x=0.06, ha="left", fontsize=13, color=INK)
    badge = FancyBboxPatch((0.86, 0.90), 0.08, 0.06, transform=fig.transFigure, boxstyle="round,pad=0.01", facecolor="#f4efe4", edgecolor=INK, lw=0.6)
    fig.patches.append(badge)
    fig.text(0.90, 0.925, grade, ha="center", va="center", fontsize=12, color=INK, fontweight="medium")
    fig.text(0.06, 0.02, item.get("response") or "", fontsize=9, color=INK)
    marks = []
    for key, lab in (("oversold", "과매도"), ("overbought", "과매수")):
        pack = item.get(key) or {}
        if pack.get("show"):
            marks.append(f"{lab} {pack.get('n', 0)}/6")
    if marks:
        fig.text(0.70, 0.02, " · ".join(marks), fontsize=8, color=BOX)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(rect=(0, 0.05, 1, 0.92))
    fig.savefig(dest, facecolor="white")
    plt.close(fig)


def render(kind: str) -> None:
    if kind == "coins":
        charts = _load(OUT / "alerts" / "charts.json", {})
        folder = OUT / "alerts" / "cards"
        market_src, market_png = OUT / "alerts" / "market.json", OUT / "alerts" / "market.png"
    else:
        charts = _load(OUT / "ojutam" / "alerts" / "charts.json", {})
        folder = OUT / "ojutam" / "alerts" / "cards"
        market_src, market_png = OUT / "ojutam" / "alerts" / "market.json", OUT / "ojutam" / "alerts" / "market.png"
    folder.mkdir(parents=True, exist_ok=True)
    keep = set()
    for alert_id, item in charts.items():
        name = f"{alert_id}.png".replace("/", "_").replace(":", "_")
        draw_card(item, folder / name)
        keep.add(name)
    for old in folder.glob("*.png"):
        if old.name not in keep:
            old.unlink()
    draw_market(market_src, market_png)
    print(kind, "cards", len(keep), "market", market_png.exists())


if __name__ == "__main__":
    import sys

    render(sys.argv[1] if len(sys.argv) > 1 else "coins")
    if len(sys.argv) == 1 or sys.argv[1] == "all":
        render("stocks")
