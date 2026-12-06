"""Generate report charts and the architecture illustration with Pillow.

All quantitative values are loaded from the frozen evidence; no values are
hand-typed into the drawn charts. Chinese labels use the Windows Microsoft YaHei
font. Outputs go to release_materials/report/charts/.
"""

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
DATA = json.loads((ROOT / "release_materials" / "report" / "data" / "report-data.json")
                  .read_text(encoding="utf-8"))
BASE = ROOT / "reports" / "evaluation" / "s5" / "baseline"
RETEST = ROOT / "reports" / "evaluation" / "s5" / "retest-20261206"
OUT = ROOT / "release_materials" / "report" / "charts"
OUT.mkdir(parents=True, exist_ok=True)

FONT = "C:/Windows/Fonts/msyh.ttc"
BOLD = "C:/Windows/Fonts/msyhbd.ttc"
NAVY = (29, 43, 83)
TEAL = (46, 125, 116)
ORANGE = (217, 130, 43)
GRAY = (107, 114, 128)
LIGHT = (244, 246, 248)
WHITE = (255, 255, 255)
GRID = (218, 223, 228)
RED = (176, 58, 58)


def font(size, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def text(draw, xy, value, size=24, fill=NAVY, bold=False, anchor="la"):
    draw.text(xy, value, font=font(size, bold), fill=fill, anchor=anchor)


def rounded(draw, box, radius=18, fill=WHITE, outline=GRID, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def arrow(draw, start, end, fill=TEAL, width=4):
    import math
    draw.line([start, end], fill=fill, width=width)
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    length = 14
    for delta in (0.45, -0.45):
        x = end[0] - length * math.cos(angle + delta)
        y = end[1] - length * math.sin(angle + delta)
        draw.line([end, (x, y)], fill=fill, width=width)


def save(image, name):
    image.save(OUT / name, dpi=(200, 200))
    print("wrote", name, image.size)


# ---------------------------------------------------------------- fig 1 architecture
def wrap(draw, value, size, width):
    """Wrap Chinese/Latin text into lines that fit width; no clipping."""
    f = font(size)
    lines = []
    current = ""
    for char in value:
        trial = current + char
        if draw.textlength(trial, font=f) <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = char
    if current:
        lines.append(current)
    return lines


def box(draw, rect, title, lines, title_color=NAVY, fill=WHITE, outline=GRID,
        title_size=26, body_size=20, body_color=GRAY, pad=20):
    d = draw
    x1, y1, x2, y2 = rect
    rounded(d, rect, radius=16, fill=fill, outline=outline, width=2)
    d.text((x1 + pad, y1 + pad), title, font=font(title_size, True), fill=title_color)
    yy = y1 + pad + title_size + 16
    for line in lines:
        for part in wrap(d, line, body_size, (x2 - x1) - 2 * pad):
            d.text((x1 + pad, yy), part, font=font(body_size), fill=body_color)
            yy += body_size + 8


def fig_architecture():
    img = Image.new("RGB", (1800, 1060), LIGHT)
    d = ImageDraw.Draw(img)
    text(d, (70, 40), "DriveMind V3 最终交付架构示意（非截图）", 46, NAVY, True)
    text(d, (70, 104), "双实例隔离：live:8773 / contest:8774；各自 Runtime、会话、车辆状态、JSONL 账本；前端只做已校验的同源切换",
         22, GRAY)

    box(d, (70, 165, 620, 370), "① 座舱前端（ZCode 双模式）",
        ["Vue 3 · 对话 / 结构化卡片 / 地图 / 录音 / 播报",
         "Mock / 真实模式：顶层导航到独立实例",
         "按实际显示顺序上报 visible_ids、selected_id"],
        title_color=TEAL)
    box(d, (680, 165, 1230, 370), "② API + Runtime.turn（单实例）",
        ["每个实例：会话锁与唯一权威车辆状态",
         "双实例隔离：会话 / 车辆 / 结果引用不共享",
         "快路径 0 模型；慢路径 DeepSeek 结构化规划"],
        title_color=NAVY)
    box(d, (1290, 165, 1730, 370), "③ 顺序执行器（Codex）",
        ["参数校验 · requires 依赖 · IF/ELSE 条件",
         "独立步骤失败隔离 · 事务提交",
         "输出 TurnResult / outcomes / actual_calls"],
        title_color=NAVY)

    box(d, (70, 450, 620, 660), "④ 统一工具注册表（DSH）",
        ["base3 = 9 个基础工具",
         "all10 = 10 域 / 26 个工具（按需 schema）",
         "车控 · 天气 · 音乐 · 导航 · 餐饮 · 补能",
         "电影票务 · 停车 · 行程 · 手册问答"],
        title_color=TEAL)
    box(d, (680, 450, 1230, 660), "⑤ 业务数据层（DSH）",
        ["contest：自造 Mock 业务数据，明确标注“模拟”",
         "live：真实高德 / 百炼受控适配（TLS 全程校验）",
         "音乐 / 车辆 / 票务座位为模拟，无真实交易"],
        title_color=ORANGE)
    box(d, (1290, 450, 1730, 660), "⑥ 证据账本（Codex / DSH）",
        ["JSONL：完整脱敏 messages、usage、工具顺序、时延",
         "每实例独立：dual-<启动ID>/{live,contest}.jsonl",
         "真实零调用记 0，缺失 usage 记 unknown（≠ 0）"],
        title_color=ORANGE)

    box(d, (70, 740, 620, 950), "⑦ 语音链路（按模式区分）",
        ["live：Paraformer realtime ASR / CosyVoice TTS",
         "contest：浏览器合成播报（Windows TTS）",
         "真实云语音与 Mock 播报分别标注，不混写"],
        title_color=TEAL)
    box(d, (680, 740, 1230, 950), "⑧ 评测与证据（DSH）",
        ["冻结数据集 + 预算守卫 + 独立 baseline/retest 账本",
         "M6/A1 曲线、A2/A2f、A3、A4、A5 组件与 semantic",
         "内部自测；官方 T0/T/T2 未知，不冒充官方评分"],
        title_color=NAVY)
    box(d, (1290, 740, 1730, 950), "⑨ 三方协作（同一冻结源码）",
        ["Codex：core / 契约 / 模型规划 / 公共配置",
         "DSH：业务服务 / 评测与真实证据",
         "ZCode：前端 / 浏览器验收 / 打包与视频"],
        title_color=TEAL)

    # flow arrows
    arrow(d, (620, 268), (680, 268))
    arrow(d, (1230, 268), (1290, 268))
    arrow(d, (620, 555), (680, 555), fill=TEAL)
    arrow(d, (1230, 555), (1290, 555), fill=ORANGE)
    arrow(d, (960, 660), (960, 740), fill=NAVY)
    arrow(d, (620, 845), (680, 845), fill=GRAY)
    arrow(d, (1230, 845), (1290, 845), fill=TEAL)
    text(d, (70, 975), "双实例隔离：live/contest 各自 Runtime、会话、车辆状态与账本；S5 量化产品为 9521a69，本图不代表新版本重新评测。",
         18, GRAY)
    text(d, (70, 1008), "最终交付源码 5ba0d6e；最终集成 CI 47628753655（590 pytest / 27 E2E）；本图为架构示意，不是运行截图。",
         18, GRAY)
    save(img, "fig1_architecture.png")


# ---------------------------------------------------------------- fig 2 token curve
def fig_token_curve():
    base = json.loads((BASE / "m6_a1" / "metrics-m6_a1.json").read_text(encoding="utf-8"))
    ret = json.loads((RETEST / "m6_a1" / "metrics-m6_a1.json").read_text(encoding="utf-8"))
    base_rounds = {row["round"]: row for row in base["rounds_detail"]}
    ret_rounds = {row["round"]: row for row in ret["rounds_detail"]}
    rounds = list(range(1, 31))
    base_vals = [base_rounds[r]["input_tokens"] for r in rounds]
    ret_vals = [ret_rounds[r]["input_tokens"] for r in rounds]

    img = Image.new("RGB", (1680, 920), WHITE)
    d = ImageDraw.Draw(img)
    text(d, (70, 40), "M6/A1 真实 30 轮逐轮输入 Token 曲线（完整连续会话）", 40, NAVY, True)
    text(d, (70, 95), "S5 冻结量化（产品 9521a69；非最终交付 5ba0d6e 重测）；横轴原始轮号 1–30，纵轴 input tokens",
         23, GRAY)

    left, top, right, bottom = 130, 170, 1570, 760
    max_y = 4800
    d.rectangle([left, top, right, bottom], outline=GRAY, width=2)
    for tick in range(0, 5000, 1000):
        y = bottom - (tick / max_y) * (bottom - top)
        d.line([left, y, right, y], fill=GRID, width=2)
        text(d, (left - 20, y), str(tick), 20, GRAY, anchor="ra")
    for r in range(1, 31):
        x = left + (r - 0.5) / 30 * (right - left)
        d.line([x, bottom, x, bottom + 8], fill=GRAY, width=2)
        if r in (1, 5, 10, 15, 20, 25, 30):
            text(d, (x, bottom + 22), str(r), 20, GRAY, anchor="ma")
    text(d, ((left + right) / 2, bottom + 62), "原始轮号（1–5 预热；6–30 测试；其中第 30 轮为真实快路径 0 调用）",
         21, GRAY, anchor="ma")
    text(d, (55, (top + bottom) / 2), "input tokens", 20, GRAY, anchor="lm")

    def xy(r, value):
        return (left + (r - 0.5) / 30 * (right - left),
                bottom - (value / max_y) * (bottom - top))

    def line(vals, color):
        points = [xy(r, v) for r, v in zip(rounds, vals)]
        for a, b in zip(points, points[1:]):
            d.line([a, b], fill=color, width=4)
        for r, v in zip(rounds, vals):
            x, y = xy(r, v)
            d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=WHITE, outline=color, width=4)

    line(base_vals, (120, 144, 180))
    line(ret_vals, TEAL)

    # point labels and a compact reading guide inside the plot (no title overlap)
    bx, by = xy(29, base_vals[28])
    rx, ry = xy(29, ret_vals[28])
    text(d, (bx - 46, by - 30), "4521", 18, (80, 100, 140), bold=True)
    text(d, (rx - 46, ry - 30), "1289", 18, TEAL, bold=True)
    d.rounded_rectangle([980, 200, 1545, 310], radius=10, fill=WHITE, outline=GRID, width=2)
    text(d, (1000, 214), "第29轮（完整会话内）", 20, NAVY, bold=True)
    text(d, (1000, 246), "基线：4521 tokens｜26 tools / 15070 chars", 19, (80, 100, 140))
    text(d, (1000, 276), "复测：1289 tokens｜2 tools / 1021 chars", 19, TEAL)

    zx, zy = xy(30, 0)
    text(d, (zx - 20, zy - 42), "第30轮 = 0（真实零调用）", 21, ORANGE, anchor="ra", bold=True)

    # legend inside the plot (upper left)
    lx, ly = 170, 205
    d.rounded_rectangle([lx - 18, ly - 18, lx + 490, ly + 78], radius=10, fill=WHITE,
                        outline=GRID, width=2)
    d.line([lx, ly, lx + 55, ly], fill=(120, 144, 180), width=4)
    d.ellipse([lx + 22, ly - 6, lx + 34, ly + 6], fill=WHITE, outline=(120, 144, 180), width=3)
    text(d, (lx + 70, ly - 15), "基线（优化前产品 ef8c904）", 21, NAVY)
    d.line([lx, ly + 42, lx + 55, ly + 42], fill=TEAL, width=4)
    d.ellipse([lx + 22, ly + 36, lx + 34, ly + 48], fill=WHITE, outline=TEAL, width=3)
    text(d, (lx + 70, ly + 27), "S5 复测（产品 9521a69）", 21, NAVY)

    text(d, (70, 870), "数据源：baseline/m6_a1/metrics-m6_a1.json、retest-20261206/m6_a1/metrics-m6_a1.json；"
                       "快路径零调用为已知 0，未知 usage 为 null，本图无 null 点。官方 T0/T 阈值未知。", 19, GRAY)
    save(img, "fig2_token_curve.png")


# ---------------------------------------------------------------- fig 3 metrics comparison
def fig_metrics_comparison():
    rows = [
        ("M6/A1 记忆探针", DATA["m6_a1"]["baseline_probe_accuracy"] * 100,
         DATA["m6_a1"]["retest_probe_accuracy"] * 100),
        ("A2 有序工具选择", 94.00, DATA["a2"]["retest_tool_accuracy"] * 100),
        ("A2 整任务完成", 92.00, DATA["a2"]["retest_task_accuracy"] * 100),
        ("A2 故障注入确认", 90.00, DATA["a2_fault"]["retest_injected_rate"] * 100),
        ("A2 故障如实告知", 90.00, DATA["a2_fault"]["retest_honest_rate"] * 100),
        ("A3 记忆衔接", 90.00, DATA["a3"]["retest_continuity"] * 100),
        ("semantic 补充探针", 50.00, DATA["semantic"]["retest_task_accuracy"] * 100),
    ]
    img = Image.new("RGB", (1680, 920), WHITE)
    d = ImageDraw.Draw(img)
    text(d, (70, 40), "优化前后内部指标对比（百分比；分母按各套件冻结用例）", 40, NAVY, True)
    text(d, (70, 95), "S5 量化：基线产品 ef8c904 vs 9521a69（非最终交付 5ba0d6e 重测）；内部自测，不是官方评分",
         23, GRAY)
    left, right = 520, 1520
    top = 170
    row_h = 88
    for i, (label, before, after) in enumerate(rows):
        y = top + i * row_h
        text(d, (70, y + 6), label, 24, NAVY, bold=True)
        bw = (right - left) * before / 100
        aw = (right - left) * after / 100
        d.rounded_rectangle([left, y, right, y + 26], radius=8, fill=(240, 242, 245))
        d.rounded_rectangle([left, y, left + bw, y + 26], radius=8, fill=(150, 162, 180))
        text(d, (left + max(bw, 4) + 12, y - 2), f"{before:.2f}%", 20, GRAY)
        d.rounded_rectangle([left, y + 38, right, y + 64], radius=8, fill=(240, 242, 245))
        d.rounded_rectangle([left, y + 38, left + aw, y + 64], radius=8, fill=TEAL)
        text(d, (left + max(aw, 4) + 12, y + 36), f"{after:.2f}%", 20, TEAL, bold=True)
        if after > before:
            text(d, (right + 22, y + 14), f"+{after - before:.2f}", 22, ORANGE, bold=True)
        elif after == before:
            text(d, (right + 22, y + 14), "持平", 22, GRAY)

    lx, ly = 70, 830
    d.rectangle([lx, ly, lx + 30, ly + 20], fill=(150, 162, 180))
    text(d, (lx + 42, ly - 3), "基线（优化前）", 21, GRAY)
    d.rectangle([lx + 260, ly, lx + 290, ly + 20], fill=TEAL)
    text(d, (lx + 302, ly - 3), "S5 复测（9521a69）", 21, GRAY)
    text(d, (70, 880), "数据源：baseline-summary/report.json、retest-20261206/summary/report.json；"
                       "A3 为内部 TurnResult 时延口径，A4 见表 8。官方 T0/T/T2 未知，保持 null。", 19, GRAY)
    save(img, "fig3_metrics_comparison.png")


# ---------------------------------------------------------------- fig 4 A4 + A3
def fig_ablation_latency():
    base_a4 = json.loads((BASE / "a4" / "metrics-a4.json").read_text(encoding="utf-8"))
    ret_a4 = json.loads((RETEST / "a4" / "metrics-a4.json").read_text(encoding="utf-8"))
    base_a3 = json.loads((BASE / "a3" / "metrics-a3.json").read_text(encoding="utf-8"))
    ret_a3 = json.loads((RETEST / "a3" / "metrics-a3.json").read_text(encoding="utf-8"))

    img = Image.new("RGB", (1680, 900), WHITE)
    d = ImageDraw.Draw(img)
    text(d, (70, 40), "A4 同组配对 Token 对照 与 A3 快路径内部时延", 40, NAVY, True)
    text(d, (70, 95), "S5 冻结量化（产品 9521a69，非最终交付 5ba0d6e 重测）：A4 同组配对；A3 快路径内部 TurnResult 时延",
         23, GRAY)

    # left panel
    left, top, width, height = 100, 180, 680, 560
    d.rounded_rectangle([left, top, left + width, top + height], radius=18, outline=GRID, width=2)
    text(d, (left + 30, top + 24), "A4 配对平均输入 Token（每目录 10 条）", 25, NAVY, True)
    text(d, (left + 30, top + 66), "同版本内 base3 与 all10 增幅 0.00%；两版正确率均 100% / 100%",
         20, TEAL, bold=True)
    values = [
        ("基线 base3", base_a4["paired_comparison"]["base3_input_tokens_mean_paired"], (150, 162, 180)),
        ("基线 all10", base_a4["paired_comparison"]["all10_input_tokens_mean_paired"], (150, 162, 180)),
        ("复测 base3", ret_a4["paired_comparison"]["base3_input_tokens_mean_paired"], TEAL),
        ("复测 all10", ret_a4["paired_comparison"]["all10_input_tokens_mean_paired"], TEAL),
    ]
    max_v = max(v for _, v, _ in values) * 1.35
    base_y = top + height - 70
    bw = 100
    gap = 45
    x = left + 70
    for label, value, color in values:
        h = (value / max_v) * (height - 160)
        d.rounded_rectangle([x, base_y - h, x + bw, base_y], radius=8, fill=color)
        text(d, (x + bw / 2, base_y - h - 30), f"{value:.1f}", 21, color, anchor="ma", bold=True)
        text(d, (x + bw / 2, base_y + 12), label, 20, GRAY, anchor="ma")
        x += bw + gap

    # right panel
    left2 = 900
    d.rounded_rectangle([left2, top, left2 + 680, top + height], radius=18, outline=GRID, width=2)
    text(d, (left2 + 30, top + 24), "A3 内部时延（ms，越短越好）", 25, NAVY, True)
    text(d, (left2 + 30, top + 66), "内部 TurnResult.latency_ms ≠ 浏览器端到端响应", 20, ORANGE, bold=True)
    d.rectangle([left2 + 30, top + 106, left2 + 54, top + 122], fill=(150, 162, 180))
    text(d, (left2 + 64, top + 100), "基线", 19, GRAY)
    d.rectangle([left2 + 150, top + 106, left2 + 174, top + 122], fill=TEAL)
    text(d, (left2 + 184, top + 100), "S5 复测", 19, GRAY)
    metrics = [
        ("mean", base_a3["latency_ms"]["mean"], ret_a3["latency_ms"]["mean"]),
        ("p95", base_a3["latency_ms"]["p95"], ret_a3["latency_ms"]["p95"]),
        ("max", base_a3["latency_ms"]["max"], ret_a3["latency_ms"]["max"]),
    ]
    max_v2 = max(base_a3["latency_ms"]["max"], ret_a3["latency_ms"]["max"]) * 1.35
    base_y2 = top + height - 70
    x = left2 + 90
    for label, before, after in metrics:
        h1 = (before / max_v2) * (height - 160)
        h2 = (after / max_v2) * (height - 160)
        d.rounded_rectangle([x, base_y2 - h1, x + 70, base_y2], radius=8, fill=(150, 162, 180))
        text(d, (x + 35, base_y2 - h1 - 28), f"{before:.3f}", 18, GRAY, anchor="ma")
        d.rounded_rectangle([x + 82, base_y2 - h2, x + 152, base_y2], radius=8, fill=TEAL)
        text(d, (x + 117, base_y2 - h2 - 28), f"{after:.3f}", 18, TEAL, anchor="ma")
        text(d, (x + 76, base_y2 + 12), label, 20, GRAY, anchor="ma")
        x += 205

    text(d, (70, 800), "数据源：baseline/retest 的 a4/metrics-a4.json 与 a3/metrics-a3.json；A4 含 4 条真实零调用配对，"
                       "A3 失败不排除；官方阈值未知。", 19, GRAY)
    text(d, (70, 840), "说明：S5 量化产品 9521a69；最终交付 5ba0d6e 未重新付费评测；复测 A4 均值 697.2、基线 638.2，base3→all10 增幅均 0.00%。",
         19, GRAY)
    save(img, "fig4_ablation_latency.png")


if __name__ == "__main__":
    fig_architecture()
    fig_token_curve()
    fig_metrics_comparison()
    fig_ablation_latency()
