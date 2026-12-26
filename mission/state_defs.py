# -*- coding: utf-8 -*-
"""状态、事件、优先级、屏蔽矩阵、超时 —— 全项目的「定义层」。

新方案（2026-12-20 起）：
    码导航 + 全程朝东 + ②④侧移过弯 + 摆 A 取 B。
    不再使用黑线循迹；S1 启动后抓 A，S5 放 A，S4 抓 B，S6 返航。
    S6 内部先做“1号码 yaw 对准”（TICK/HEADING_OK），再跑返程动作；不新增状态编号。

约定：
1. 状态编号 S0~S9 与题目、报告完全一致，不许自行加状态。
2. 事件优先级数字越小越优先；同优先级按 fsm.TABLE 里的书写顺序，先写先判。
3. 屏蔽（MASK）= 该事件在这个状态里「不产生转移」，不是「丢弃」。
   所以被屏蔽的事件，不允许在 TABLE 里给这个状态写行（死代码）。
4. TICK 是本项目唯一的周期步进事件：S1 抓 A、S2 向东直行、S3 侧移、S6 返程前小步转头，
   每个 tick 执行一步，直到视觉事件把状态带走。
5. WALL_NEAR/WALL_LOST、TAG、GRASP_OK 等由 B 的感知层填写；
   动作耗时、超时和重试由 A 负责，参数未标定前不得直接真机跑全程。
"""

from dataclasses import dataclass, field
from typing import Optional

from config import params as P

# ---------------------------------------------------------------- 状态

S0, S1, S2, S3, S4, S5, S6, S7, S8, S9 = range(10)

NAME = {
    S0: "待机/充电",
    S1: "出坞/抓A",
    S2: "去程导航",
    S3: "侧移过弯",
    S4: "抓取样本",
    S5: "中转放置",
    S6: "返航导航",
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
    "DONE": 2,       # 任务完成（保留给后续扩展，当前 S8 由 DOCK_OK 进入）
    "TAG": 3,        # 点位码（新方案使用 ID5 起点码 / ID1 中转码）
    "HEADING_OK": 3, # S6 用 1 号码 yaw 判断已对准返程方向
    "GRASP_OK": 3,   # 视觉双帧确认：A 或 B 已夹紧
    "PLACE_OK": 3,   # 落点确认：A 已松开在区间内
    "DOCK_OK": 3,    # 充电信号 / 对接到位
    "WALL_NEAR": 4,  # 正前方黄墙进入近距阈值 → 开始侧移
    "WALL_LOST": 4,  # 近处这堵墙离开视野 → 结束侧移，恢复直行
    "TIMEOUT": 6,    # 单状态超时（全局兜底）
    "TICK": 7,       # 周期步进：抓 A / 直行 / 侧移
}

ALL_EVENTS = tuple(PRIORITY)

# ---------------------------------------------------------------- 屏蔽矩阵

# 写法：状态 -> 该状态下不产生转移的事件集合
MASK = {
    # 侧移途中认到点位码不能被打断，侧移结束再判
    S3: {"TAG"},
    # 正在抓：抱/夹过程中路过码、墙、低电、放置确认，都不许打断
    S4: {"TAG", "LOW_BAT", "WALL_NEAR", "WALL_LOST", "PLACE_OK", "DOCK_OK", "DONE"},
    # 正在放：同理
    S5: {"TAG", "LOW_BAT", "WALL_NEAR", "WALL_LOST", "GRASP_OK", "DOCK_OK", "DONE"},
    # 正在对接：对准过程本身就在看码，TAG 不再产生转移。
    # 低电量不屏蔽：对接充电本身就是补电。
    S7: {"TAG", "WALL_NEAR", "WALL_LOST", "GRASP_OK", "PLACE_OK", "DONE"},
    # 任务结束：题目要求不再响应任务信号，只认人工复位
    S8: set(ALL_EVENTS) - {"RESET"},
}

# ---------------------------------------------------------------- 超时与重试

# 每个状态独立计时；超时必须有明确去向，不许空着。
# TODO(C/联调)：新方案的实测动作耗时还没全部回填；下面不是实测值，禁止直接上真机。
TIMEOUT_S = {
    S1: 60.0,   # 出舱后抓 A；GRASP_SEQ 实测 16.13s，留 3 次尝试 + 接近/视觉确认余量
    S2: 120.0,  # 去程直行；由 TICK 连续步进，墙/TAG 事件退出
    S3: 120.0,  # 侧移；由 WALL_LOST 退出；C 的单步侧移耗时待测
    S4: 60.0,   # S5→S4 已先执行转向/靠近/GRASP_SEQ（旧动作链约 47.5s），再等确认
    S5: 25.0,   # PLACE_SEQ 实测 16.66s + 落点确认；旧值 10s 明显不够
    S6: 180.0,  # 返程 C 动作序列 + 回到起点码 5；C 实测后回填
    S7: 30.0,   # 对接对准
    S9: 30.0,   # 摔倒后原地等待 30s 再尝试起身
}

# 失败重试上限；到顶必须去 S9，不许无限循环。
# S1/S3 的 TICK 自环会让 retry 自增：S1 是抓 A 尝试次数，S3 是侧移最大步数。
RETRY_LIMIT = {
    S1: 3,
    S2: 3,      # S2 的 TICK 步数不作失败判定；超时走 TIMEOUT_S[S2]
    S3: P.SIDE_SHIFT_MAX_STEPS,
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
    retry: int = 0            # 本状态重试次数（TICK 自环会自增，见 state_defs 注释）
    prev_state: int = -1      # 上一个状态（S4 用它区分是不是从 S5 来抓 B）
    flags: dict = field(default_factory=dict)  # 状态机级持久标记
    loaded: bool = False      # 是否已载样（由动作层/确认动作置位或清零）

    # --- 感知层填写 ---
    fall: bool = False
    estop: bool = False
    reset: bool = False
    bat: float = 1.0
    tag: Optional[int] = None
    dist: float = 99.0        # 米；99 = 没看到
    yaw: float = 0.0          # 度；码的偏角

    # S6 返程航向：由 main.fsm_env() 用 1 号码 yaw 计算后填入。
    # heading_error = 目标 yaw - 当前 yaw，范围 [-180,180)；正数表示需要增大 yaw。
    heading_ok: bool = False
    heading_error: float = 0.0

    # B 的黄墙判据：WALL_NEAR=正前方进入近距；WALL_LOST=近处这堵墙离开视野。
    # 具体 ratio/lower/bottom_touch/连续帧由 perception/wall.py 决定，不写进 TABLE。
    wall_near: bool = False
    wall_lost: bool = False

    # --- 动作层填写（动作结果事件）---
    grasp_ok: bool = False
    place_ok: bool = False
    dock_ok: bool = False


def normalize_angle(angle: float) -> float:
    """把角度归一化到 [-180, 180)。"""
    return ((angle + 180.0) % 360.0) - 180.0


def return_heading_error(env: "Env") -> Optional[float]:
    """返回 1 号码 yaw 距“朝西目标”的误差；看不到 1 号码时返回 None。

    误差 = target - current，范围 [-180,180)。
    TICK 动作按误差符号选择小步转向，具体左右方向由 B 的实测符号决定。
    """
    if env.tag != P.TAG_TRANSFER_ID:
        return None
    if P.RETURN_ALIGN_YAW_TARGET_DEG is None:
        return None
    return normalize_angle(P.RETURN_ALIGN_YAW_TARGET_DEG - env.yaw)


def return_heading_ok(env: "Env") -> bool:
    """S6：1 号码 yaw 是否进入允许误差。"""
    err = return_heading_error(env)
    return err is not None and abs(err) <= P.RETURN_ALIGN_YAW_TOL_DEG


def s2_wall_search_failed(env: "Env") -> bool:
    """S2 墙前直行太久仍未看到墙的安全兜底。

    只在 out_sides=0/1 时生效；out_sides>=2 时已经过完两堵墙、正在去中转区，
    看不到墙是正常的，不能触发停机。S5 放 A 也不在 S2，不受此判断影响。
    """
    out_sides = int(env.flags.get("out_sides", 0))
    if out_sides >= 2:
        return False
    limit = P.S2_WALL_SEARCH_MAX_STEPS.get(out_sides)
    return limit is not None and env.retry >= int(limit)
