"""Generate charts for the final-correction real retest evidence.

Reads only the retest chart-data and metrics files; never network, never writes
outside the retest summary directory.
"""

import json
import argparse
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RETEST = Path(__file__).resolve().parents[1]
ROOT = RETEST.parents[3]
CHART = json.loads((RETEST / "summary" / "chart-data.json").read_text(encoding="utf-8"))
OUT = None
FONT = os.environ.get("DRIVEMIND_CHART_FONT", "C:/Windows/Fonts/msyh.ttc")
BOLD = os.environ.get("DRIVEMIND_CHART_FONT_BOLD", FONT if os.environ.get("DRIVEMIND_CHART_FONT") else "C:/Windows/Fonts/msyhbd.ttc")
NAVY = (29, 43, 83)
TEAL = (46, 125, 116)
ORANGE = (217, 130, 43)
GRAY = (107, 114, 128)
WHITE = (255, 255, 255)
GRID = (218, 223, 228)


def font(size, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def text(draw, xy, value, size=22, fill=NAVY, bold=False, anchor="la"):
    draw.text(xy, value, font=font(size, bold), fill=fill, anchor=anchor)


def save(image, name):
    image.save(OUT / name, dpi=(200, 200))
    print("wrote", name)


def token_curve():
    rows = [r for r in CHART["m6_token_curve"] if r.get("round")]
    rows.sort(key=lambda r: r["round"])
    rounds = [r["round"] for r in rows]
    values = [r["input_tokens"] for r in rows]
    if len(rows) != 30 or any(v is None for v in values):
        raise ValueError("Incomplete 30-round token evidence; do not impute missing usage as zero")
    zero = [r["round"] for r in rows if r.get("real_zero_call")]
    old = None
    old_path = ROOT / "reports" / "evaluation" / "s5" / "retest-20261206" / "m6_a1" / "metrics-m6_a1.json"
    if old_path.exists():
        old = json.loads(old_path.read_text(encoding="utf-8"))
    old_map = {r["round"]: r.get("input_tokens") for r in (old or {}).get("rounds_detail", [])}

    image = Image.new("RGB", (1680, 960), WHITE)
    d = ImageDraw.Draw(image)
    text(d, (70, 35), "最终整改版 M6/A1 真实 30 轮 input token 曲线", 40, NAVY, True)
    text(d, (70, 90), "产品 b2235cd · contest + deepseek-flash · thinking disabled · 完整连续会话（1–5 预热，6–30 测试）",
         22, GRAY)
    left, top, right, bottom = 130, 170, 1580, 760
    max_y = 4800
    d.rectangle([left, top, right, bottom], outline=GRAY, width=2)
    for tick in range(0, 5000, 1000):
        y = bottom - tick / max_y * (bottom - top)
        d.line([left, y, right, y], fill=GRID, width=2)
        text(d, (left - 18, y), str(tick), 18, GRAY, anchor="ra")
    for r in range(1, 31):
        x = left + (r - 0.5) / 30 * (right - left)
        d.line([x, bottom, x, bottom + 7], fill=GRAY, width=2)
        if r in (1, 5, 10, 15, 20, 25, 30):
            text(d, (x, bottom + 18), str(r), 18, GRAY, anchor="ma")
    text(d, ((left + right) / 2, bottom + 54), "原始轮号（1–5 预热；6–30 测试；第 30 轮为真实快路径 0 调用）",
         20, GRAY, anchor="ma")

    def xy(r, v):
        return (left + (r - 0.5) / 30 * (right - left), bottom - v / max_y * (bottom - top))

    # Old S5 retest as a light reference only; products are different versions.
    if all(old_map.get(r) is not None for r in rounds):
        pts = [xy(r, old_map[r]) for r in rounds]
        for a, b in zip(pts, pts[1:]):
            d.line([a, b], fill=(190, 196, 205), width=3)
    pts = [xy(r, v) for r, v in zip(rounds, values)]
    for a, b in zip(pts, pts[1:]):
        d.line([a, b], fill=TEAL, width=4)
    for (x, y), r in zip(pts, rounds):
        color = ORANGE if r in zero else TEAL
        d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=WHITE, outline=color, width=4)

    for r in (10, 15, 29, 30):
        row = next(x for x in rows if x["round"] == r)
        x, y = xy(r, row["input_tokens"])
        label = f"第{r}轮 {row['input_tokens']}"
        text(d, (x, y - 28), label, 18, ORANGE if r == 30 else NAVY, anchor="ma", bold=True)

    lx, ly = 930, 215
    d.rounded_rectangle([lx - 18, ly - 18, lx + 610, ly + 80], radius=10, fill=WHITE, outline=GRID, width=2)
    d.line([lx, ly, lx + 52, ly], fill=TEAL, width=4)
    text(d, (lx + 65, ly - 14), "最终整改 b2235cd（实线）", 19, NAVY)
    if all(old_map.get(r) is not None for r in rounds):
        d.line([lx, ly + 42, lx + 52, ly + 42], fill=(190, 196, 205), width=4)
        text(d, (lx + 65, ly + 28), "S5 旧复测 9521a69（灰线，历史对照）", 19, GRAY)

    text(d, (70, 885), "数据源：retest-20261206/summary/chart-data.json；第 29 轮 input=1289、后 25 轮最大=2219；"
                       "零调用=0；官方 T0/T/T2 未知。", 18, GRAY)
    save(image, "token-curve.png")


def latency_chart():
    rows = CHART["a3_fast_latencies"]
    metrics = json.loads((RETEST / "a3-rerun" / "metrics-a3.json").read_text(encoding="utf-8"))
    latency = metrics["latency_ms"]
    mean = latency["mean"]
    p95 = latency["p95"]
    max_value = latency["max"]
    values = [r["latency_ms"] for r in rows]
    image = Image.new("RGB", (1680, 780), WHITE)
    d = ImageDraw.Draw(image)
    text(d, (70, 35), "A3 12 条高频车控快路径内部时延", 40, NAVY, True)
    text(d, (70, 90), "产品 b2235cd · contest · 真实 TurnResult.latency_ms（不是浏览器端到端）",
         22, GRAY)
    left, top, right, bottom = 150, 170, 1560, 650
    max_y = max(values) * 1.35
    d.line([left, bottom, right, bottom], fill=GRAY, width=2)
    for i, row in enumerate(rows):
        x = left + 30 + i * ((right - left - 60) / len(rows))
        height = row["latency_ms"] / max_y * (bottom - top)
        d.rounded_rectangle([x, bottom - height, x + 60, bottom], radius=8, fill=TEAL)
        text(d, (x + 30, bottom - height - 24), f"{row['latency_ms']:.3f}", 16, GRAY, anchor="ma")
        text(d, (x + 30, bottom + 18), row["id"].replace("a3-", ""), 16, GRAY, anchor="ma")
    text(d, (70, 730), f"12/12 零真实 LLM；mean={mean:.3f} ms，p95={p95:.3f} ms，max={max_value:.3f} ms；"
                       "官方端到端阈值未知。", 19, GRAY)
    save(image, "a3-latency.png")


def a4_chart():
    metrics = json.loads((RETEST / "a4" / "metrics-a4.json").read_text(encoding="utf-8"))
    paired = metrics["paired_comparison"]
    mean_base = paired["base3_input_tokens_mean_paired"]
    mean_full = paired["all10_input_tokens_mean_paired"]
    image = Image.new("RGB", (1680, 780), WHITE)
    d = ImageDraw.Draw(image)
    text(d, (70, 35), "A4 同组 10 条 base3/all10 配对平均输入 Token", 40, NAVY, True)
    text(d, (70, 90), "产品 b2235cd · 同组指令/初始状态 · 含真实零调用配对；仅本组 10 条",
         22, GRAY)
    left, top, bottom = 220, 210, 600
    max_y = max(mean_base, mean_full) * 1.45
    for index, (label, value, color) in enumerate((("base3", mean_base, GRAY), ("all10", mean_full, TEAL))):
        x = left + index * 420
        h = value / max_y * (bottom - top)
        d.rounded_rectangle([x, bottom - h, x + 230, bottom], radius=12, fill=color)
        text(d, (x + 115, bottom - h - 38), f"{value:.1f}", 28, color, anchor="ma", bold=True)
        text(d, (x + 115, bottom + 22), label, 24, GRAY, anchor="ma")
    text(d, (70, 690), "配对 10/10；mean base3 697.2 / all10 697.2；真实 input 增幅 0.00%；"
                       "工具/任务正确率 100%/100%；官方 T2 未知。", 19, GRAY)
    save(image, "a4-tokens.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Regenerate charts from archived evidence without overwriting originals")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    OUT = args.output.resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    if any((OUT / n).exists() for n in ("token-curve.png", "a3-latency.png", "a4-tokens.png")):
        parser.error("Refusing to overwrite existing chart evidence")
    token_curve()
    latency_chart()
    a4_chart()
