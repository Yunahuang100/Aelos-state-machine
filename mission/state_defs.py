# -*- coding: utf-8 -*-
"""状态、事件、优先级、屏蔽矩阵、超时 —— 全项目的「定义层」。

改规则先改这个文件；改完必须跑：
    python tools/check_table.py

约定：
1. 状态编号 S0~S9 与题目、报告完全一致，不许自行加状态。
2. 事件优先级数字越小越优先；同优先级按 fsm.TABLE 里的书写顺序，先写先判。
3. 屏蔽（MASK）= 该事件在这个状态里「不产生转移」，等回到循迹类状态后再判，
   不是「丢弃」。所以被屏蔽的事件，不允许在 TABLE 里给这个状态写行（死代码）。
"""

from dataclasses import dataclass, field
from typing import Optional

# ---------------------------------------------------------------- 状态

S0, S1, S2, S3, S4, S5, S6, S7, S8, S9 = range(10)

NAME = {
    S0: "待机/充电",
    S1: "出坞",
    S2: "去程循迹",
    S3: "避障绕行",
    S4: "抓取样本",
    S5: "中转放置",
    S6: "返航循迹",
    S7: "充电对接",
    S8: "任务结束",
    S9: "安全停机",
}

ALL_STATES = tuple(NAME)

TERMINAL_STATES = (S8, S9)  # 唯一出口 = 人工复位

# ---------------------------------------------------------------- 事件与优先级

PRIORITY = {
    "FALL": 0,       # 摔倒
    "ESTOP": 0,      # 急停 / 堵转
    "RESET": 0,      # 人工复位（唯一能开 S8 / S9 的口子）
    "LOW_BAT": 1,    # 低电量
    "DONE": 2,       # 任务完成
    "TAG": 3,        # 点位码 ID0~ID3
    "GRASP_OK": 3,   # 视觉双帧确认：样本已夹紧
    "PLACE_OK": 3,   # 落点确认：样本已松开在区间内
    "DOCK_OK": 3,    # 充电信号 / 对接到位
    "OBSTACLE": 4,   # 障碍物触发
    "LINE_LOST": 5,  # 丢线
    "LINE_OK": 5,    # 重新见线
    "TIMEOUT": 6,    # 单状态超时（全局兜底）
}

ALL_EVENTS = tuple(PRIORITY)

# ---------------------------------------------------------------- 屏蔽矩阵

# 写法：状态 -> 该状态下不产生转移的事件集合
MASK = {
    # 绕行途中认到点位码不能被打断，绕完再判
    S3: {"TAG"},
    # 正在抓：抱/夹过程中路过别的码、被挡、暂时没线，都不许打断
    S4: {"TAG", "LOW_BAT", "OBSTACLE", "LINE_LOST", "LINE_OK", "PLACE_OK", "DOCK_OK", "DONE"},
    # 正在放：同理
    S5: {"TAG", "LOW_BAT", "OBSTACLE", "LINE_LOST", "LINE_OK", "GRASP_OK", "DOCK_OK", "DONE"},
    # 正在对接：对准过程本身就在看码，TAG 不再产生转移。
    # 低电量不屏蔽：对接充电本身就是补电；B 已在进 S7 前放完，不再有「先卸样」动作。
    S7: {"TAG", "OBSTACLE", "LINE_LOST", "LINE_OK", "GRASP_OK", "PLACE_OK", "DONE"},
    # 任务结束：题目要求不再响应任务信号，只认人工复位
    S8: set(ALL_EVENTS) - {"RESET"},
}

# ---------------------------------------------------------------- 超时与重试

# 每个状态独立计时；超时必须有明确去向，不许空着
TIMEOUT_S = {
    S1: 8.0,
    S2: 120.0,
    S3: 3.0,
    S4: 20.0,   # 含抓B前的「转向B + 靠近」+ GRASP_SEQ 实测总耗时 + 2 帧确认；实测后回填
    S5: 10.0,   # 必须 ≥ PLACE_SEQ 实测总耗时 + 落点确认
    S6: 150.0,
    S7: 30.0,
    S9: 30.0,   # 摔倒后原地等待 30s 再尝试起身
}

# 失败重试上限；到顶必须去 S9 或降级状态，不许无限循环
RETRY_LIMIT = {
    S1: 3,
    S2: 3,
    S3: 2,
    S4: 3,
    S5: 2,
    S6: 3,
    S7: 3,
    S9: 2,
}

# ---------------------------------------------------------------- 环境快照


@dataclass
class Env:
    """一轮 tick 的「世界快照」。

    状态机不直接读相机、不直接读 GPIO —— 所有输入都在这个结构里。
    好处：在电脑上造一个 `Env(fall=True)` 就能测摔倒分支，不需要机器人。

    字段分两类：
    · 引擎每轮填写：t / retry / prev_state / flags / loaded
    · 感知与动作层填写：其余
    """

    # --- 引擎填写 ---
    t: float = 0.0            # 本状态已持续秒数
    retry: int = 0            # 本状态已重试次数
    prev_state: int = -1      # 上一个状态（S3 用它知道绕完回哪）
    flags: dict = field(default_factory=dict)  # 状态机级持久标记
    loaded: bool = False      # 是否已载样（由动作层置位/清零）

    # --- 感知层填写 ---
    fall: bool = False
    estop: bool = False
    reset: bool = False
    bat: float = 1.0
    tag: Optional[int] = None
    dist: float = 99.0        # 米；99 = 没看到
    yaw: float = 0.0          # 度；码的偏角
    line_ok: bool = True
    line_age: float = 0.0     # 距上一次见到线多少秒
    obstacle: bool = False

    # --- 动作层填写（动作结果事件）---
    grasp_ok: bool = False
    place_ok: bool = False
    dock_ok: bool = False
