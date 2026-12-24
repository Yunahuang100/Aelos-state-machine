# -*- coding: utf-8 -*-
"""生成新方案主状态图（PNG）。

不依赖 Graphviz/Mermaid，只用 Pillow；本机需要微软雅黑字体。
输出：docs/state_diagram_20261221.png

用法：
    python tools/render_state_diagram.py
"""

import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "state_diagram_20261221.png")
W, H = 3000, 2100

FONT_REG = r"C:\Windows\Fonts\msyh.ttc"
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"


def font(size, bold=False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


# ------------------------------------------------------------------ 颜色
BG = "#F8FAFC"
INK = "#0F172A"
SUB = "#475569"
MUTED = "#64748B"
BLUE = "#2563EB"
BLUE_D = "#1E3A8A"
ORANGE = "#D97706"
ORANGE_D = "#92400E"
RED = "#DC2626"
RED_D = "#991B1B"
GREEN = "#059669"
GREEN_D = "#065F46"
BORDER = "#CBD5E1"
SHADOW = "#E2E8F0"


class Canvas:
    def __init__(self):
        self.img = Image.new("RGB", (W, H), BG)
        self.d = ImageDraw.Draw(self.img)

    def text(self, xy, text, size, bold=False, fill=INK, anchor="la"):
        self.d.text(xy, text, font=font(size, bold), fill=fill, anchor=anchor)

    def box(self, x, y, w, h, fill="#FFFFFF", outline=BORDER, width=3, radius=24,
            shadow=True):
        if shadow:
            self.d.rounded_rectangle((x + 4, y + 10, x + w + 4, y + h + 10),
                                     radius, fill=SHADOW)
        self.d.rounded_rectangle((x, y, x + w, y + h), radius,
                                 fill=fill, outline=outline, width=width)

    def state(self, x, y, code, name, subtitle, accent=BLUE, fill="#FFFFFF"):
        w, h = 540, 180
        self.box(x, y, w, h, fill=fill, outline=accent)
        # 状态号徽章
        self.d.rounded_rectangle((x + 30, y + 28, x + 104, y + 72),
                                 radius=12, fill="#EFF6FF" if accent != ORANGE
                                 else "#FFF7ED",
                                 outline=accent, width=2)
        self.text((x + 67, y + 50), code, 27, True, accent, "mm")
        self.text((x + 122, y + 50), name, 38, True, INK, "lm")
        self.d.multiline_text((x + 34, y + 102), subtitle, font=font(24),
                              fill=SUB, spacing=7)

    def label(self, cx, cy, lines, border=BORDER, fill="#FFFFFF",
              first_color=INK, second_color=SUB, first_size=25, second_size=22):
        fs = font(first_size, True)
        fn = font(second_size)
        widths = []
        heights = []
        for i, line in enumerate(lines):
            f = fs if i == 0 else fn
            widths.append(self.d.textlength(line, font=f))
            heights.append(first_size + 5 if i == 0 else second_size + 5)
        w = max(widths) + 34
        h = sum(heights) + 18
        x, y = cx - w / 2, cy - h / 2
        self.d.rounded_rectangle((x + 3, y + 5, x + w + 3, y + h + 5),
                                 radius=14, fill=SHADOW)
        self.d.rounded_rectangle((x, y, x + w, y + h), radius=14,
                                 fill=fill, outline=border, width=2)
        yy = y + 10
        for i, line in enumerate(lines):
            f = fs if i == 0 else fn
            assert_color = first_color if i == 0 else second_color
            self.d.text((cx, yy + (heights[i] / 2)), line, font=f,
                        fill=assert_color, anchor="mm")
            yy += heights[i]

    def arrow(self, points, color=BLUE, width=6, dash=False, head=22):
        """折线/直线箭头；dash=True 时画虚线。"""
        pts = list(points)
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            if dash:
                self._dashed_line((x1, y1), (x2, y2), color, width)
            else:
                self.d.line((x1, y1, x2, y2), fill=color, width=width)
        (x1, y1), (x2, y2) = pts[-2], pts[-1]
        ang = math.atan2(y2 - y1, x2 - x1)
        hx, hy = x2, y2
        base = head * 0.9
        p1 = (hx - head * math.cos(ang) + base * math.sin(ang),
              hy - head * math.sin(ang) - base * math.cos(ang))
        p2 = (hx - head * math.cos(ang) - base * math.sin(ang),
              hy - head * math.sin(ang) + base * math.cos(ang))
        self.d.polygon([(hx, hy), p1, p2], fill=color)

    def _dashed_line(self, p1, p2, color, width, dash=18, gap=12):
        x1, y1 = p1
        x2, y2 = p2
        length = math.hypot(x2 - x1, y2 - y1)
        if length == 0:
            return
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        pos = 0.0
        while pos < length:
            end = min(pos + dash, length)
            self.d.line((x1 + ux * pos, y1 + uy * pos,
                         x1 + ux * end, y1 + uy * end), fill=color, width=width)
            pos += dash + gap


def build():
    c = Canvas()
    d = c.d

    # ---------------------------------------------------------------- 页眉
    c.text((180, 48), "Aelos-S 月面物资转运 · 新方案状态机", 58, True, INK)
    c.text((184, 128),
           "码导航 + 全程朝东 + ②④侧移过弯 + 摆 A 取 B"
           "　｜　S0–S9　｜　2026-12-21", 29, False, SUB)
    c.text((184, 174), "依据 mission/fsm.py 的 TABLE 绘制；本图为主干图，"
                       "全部 48 条转移见 docs/state_table.md", 22, False, MUTED)

    # ---------------------------------------------------------------- 图例
    lx, ly, lw, lh = 2170, 54, 650, 172
    c.box(lx, ly, lw, lh, fill="#FFFFFF", outline=BORDER, width=2, radius=18)
    c.text((lx + 24, ly + 16), "图例", 25, True, INK)
    c.text((lx + 24, ly + 58),
           "P0 安全 ＞ P1 低电 ＞ P3 任务/视觉", 21, False, SUB)
    c.text((lx + 24, ly + 92),
           "P4 墙 ＞ P6 超时 ＞ P7 TICK", 21, False, SUB)
    c.text((lx + 24, ly + 126),
           "蓝＝主流程　橙＝②④侧移　红＝安全　灰虚＝复位", 20, False, MUTED)

    # ---------------------------------------------------------------- 状态框
    # 顶行：S0 → S1 → S2 → S5；S3 在 S2 下方
    c.state(180, 360, "S0", "待机/充电",
            "识别起点码 5 启动任务\n电量 <30%：留坞不出发")
    c.state(880, 360, "S1", "出坞/抓A",
            "出舱后抓 A\nTICK 尝试，最多 3 次")
    c.state(1580, 360, "S2", "去程导航",
            "TICK 向东一步\n两次侧移后停、进 S5")
    c.state(2280, 360, "S5", "中转放置",
            "PLACE_OK 后\n转向 B、抓取")
    c.state(1580, 740, "S3", "侧移过弯",
            "② 北移=左 / ④ 南移=右\nTICK 侧移，最多 24 步",
            accent=ORANGE, fill="#FFFBF5")
    # 底行（返航方向向左）：S4 → S6 → S7 → S8
    c.state(2280, 1190, "S4", "抓取 B",
            "仅从 S5 进入\nGRASP_OK 后转 S6")
    c.state(1580, 1190, "S6", "返航",
            "抓B后退到返程线\n1号yaw对准后返程")
    c.state(880, 1190, "S7", "充电对接",
            "DOCK_OK 后进入 S8\n重试上限 3 次")
    c.state(180, 1190, "S8", "任务结束",
            "只认人工 RESET\n不再响应任务信号", accent=GREEN, fill="#F0FDF4")
    c.state(1580, 1590, "S9", "安全停机",
            "FALL / ESTOP / 超时 / 重试失败\n30s 试起身，失败保持静止",
            accent=RED, fill="#FEF2F2")

    # ---------------------------------------------------------------- 主流程箭头
    c.arrow([(720, 450), (880, 450)], BLUE)
    c.arrow([(1420, 450), (1580, 450)], BLUE)
    c.arrow([(2120, 450), (2280, 450)], BLUE)

    # S2 ⇄ S3
    c.arrow([(1750, 540), (1750, 740)], ORANGE)
    c.arrow([(1950, 740), (1950, 540)], ORANGE)

    # S5 → S4
    c.arrow([(2550, 540), (2550, 1190)], BLUE)

    # 底行：S4 → S6 → S7 → S8（向左）
    c.arrow([(2280, 1280), (2120, 1280)], BLUE)
    c.arrow([(1580, 1280), (1420, 1280)], BLUE)
    c.arrow([(880, 1280), (720, 1280)], BLUE)

    # S8 → S0 RESET（左侧回环）
    c.arrow([(180, 1280), (84, 1280), (84, 450), (180, 450)],
            MUTED, width=4, dash=True, head=18)

    # ---------------------------------------------------------------- 主流程标签
    c.label(800, 270, ["P3 · TAG ID5 起点码（电量 ≥30%）", "播报启动 / 进入 S1"])
    c.label(1500, 270, ["P3 · GRASP_OK", "确认抓 A、载样 → 去程"])
    c.label(2200, 270, ["P3 · TAG ID1 中转码（两次侧移完成）", "停车、进入 S5 放 A"])

    c.label(1610, 610, ["P4 · WALL_NEAR（<2 次）", "开始侧移"], border=ORANGE,
            fill="#FFFBF5", first_color=ORANGE_D)
    c.label(2100, 685, ["P4 · WALL_LOST", "记一次侧移 → 继续直行"], border=ORANGE,
            fill="#FFFBF5", first_color=ORANGE_D)
    c.label(2360, 890, ["P3 · PLACE_OK", "转向 B、抓取"], border=BLUE,
            fill="#F8FBFF", first_color=BLUE_D)
    c.label(2200, 1070, ["P3 · GRASP_OK（prev_state=S5）", "进入 S6 返程准备/对准"])
    c.label(1500, 1070, ["P3 · TAG ID5 起点码 ≤ 停距", "有载放 B / 对准充电坞"])
    c.label(800, 1070, ["P3 · DOCK_OK", "任务完成"])
    c.label(290, 1000, ["RESET（P0）", "S8 → S0"], border="#94A3B8",
            fill="#F8FAFC", first_color=MUTED, first_size=22, second_size=20)

    # ---------------------------------------------------------------- 安全区
    pill_x, pill_y, pill_w, pill_h = 180, 1595, 1280, 180
    c.box(pill_x, pill_y, pill_w, pill_h, fill="#FEF2F2", outline="#FCA5A5",
          width=2, radius=20)
    c.text((pill_x + 30, pill_y + 20), "全局安全转移（S0–S7 任一状态）",
           26, True, RED_D)
    c.text((pill_x + 30, pill_y + 70),
           "FALL / ESTOP（P0）　·　TIMEOUT / 重试到顶（P6）",
           23, False, RED_D)
    c.text((pill_x + 30, pill_y + 116),
           "→ stop_fold → S9；S9 只认 RESET 才回 S0", 23, False, RED_D)
    c.arrow([(pill_x + pill_w, 1685), (1580, 1685)], RED, width=4, dash=True,
            head=20)

    # ---------------------------------------------------------------- 页脚
    c.d.line((180, 1830, 2820, 1830), fill=BORDER, width=2)
    c.text((180, 1850), "说明", 25, True, INK)
    notes = [
        "TICK 步进（P7）：S1 抓 A（≤3 次）、S2 向东一步、S3 侧移一步（≤24 步）、S6 用 1 号码 yaw 小步对准；视觉/安全事件优先于 TICK。",
        "S4 仅由 S5 进入；仅当 prev_state=S5 时 GRASP_OK 才允许回 S6。侧移/抓放失败、超时均转 S9。",
        "特殊：S0 电量 <30% 留坞；S2 的低电提前返航（仅未载样，旧规则）在新流程中正常不可达。",
        "S6 内先对准朝向（HEADING_OK），再执行无转弯返程（RETURN_ROUTE_SEQ）；随后等起点码 5 放 B、对接。完整条件见 docs/state_table.md。",
    ]
    for i, note in enumerate(notes):
        c.text((180, 1890 + i * 36), "• " + note, 22, False, SUB)
    c.text((2820, 2040), "Aelos-state-machine · v2", 20, False, MUTED, anchor="ra")

    return c.img


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    img = build()
    img.save(OUT, "PNG", dpi=(300, 300))
    print("saved", OUT, img.size)


if __name__ == "__main__":
    sys.exit(main())
