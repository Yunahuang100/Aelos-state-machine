# -*- coding: utf-8 -*-
"""脚本化假世界：不接机器人、不接相机，也能把整条任务跑一遍。

新方案（码导航 + 全程朝东 + ②④侧移 + 摆 A 取 B）的最小测试台：
· A 改了转移表 → 立刻跑这个，看链路有没有断；
· B 还没调好相机 → 先用这里假 TAG / WALL_NEAR / WALL_LOST 验证条件；
· C 不用等 A 写完状态机，也能用 Sim 播动作名对时序。
"""

from typing import Optional

from .fsm import FSM
from .state_defs import Env


class Clock:
    """可手动推进的时钟，让超时在 0.1 秒内跑完。"""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class Sim:
    def __init__(self, fsm: FSM, clock: Clock, dt=0.1):
        self.fsm = fsm
        self.clock = clock
        self.dt = dt

    def step(self, **kw) -> Optional[object]:
        env = Env(**kw)
        self.clock.t += self.dt
        return self.fsm.tick(env)

    def run(self, script, max_steps=20000):
        """script: [(持续秒数, Env 字段字典, 只在该状态生效)]"""
        steps = 0
        for duration, kw, when in script:
            for _ in range(max(1, int(round(duration / self.dt)))):
                if when is not None and self.fsm.state != when:
                    break
                self.step(**kw)
                steps += 1
                if steps > max_steps:
                    raise RuntimeError("仿真步数超限，可能出现了死循环自环")
        return self.fsm


# =====================================================================
#  三条脚本：全链路 / 摔倒进 S9 / A 抓取重试到顶
# =====================================================================

# 正常全流程：
# S0(起点码5) → S1(抓A) → S2(去程) → S3(侧移1) → S2 → S3(侧移2) → S2
# → S5(放A) → S4(抓B) → S6(先1号码yaw对准，再返航) → S7(对接) → S8
FULL_MISSION = [
    (1.0, {"tag": 5, "bat": 0.90}, 0),
    (0.2, {}, 1),
    (0.2, {"grasp_ok": True}, 1),
    (0.2, {}, 2),
    (0.2, {"wall_near": True}, 2),
    (0.2, {"wall_lost": True}, 3),
    (0.2, {"wall_near": True}, 2),
    (0.2, {"wall_lost": True}, 3),
    (0.2, {"tag": 1, "dist": 0.28}, 2),
    (0.2, {"place_ok": True}, 5),
    (0.2, {"grasp_ok": True}, 4),
    (0.2, {"tag": 1, "heading_ok": True}, 6),   # S6 HEADING_OK：1号码 yaw 对准
    (0.2, {"tag": 5, "dist": 0.28}, 6),
    (0.2, {"dock_ok": True}, 7),
    (0.2, {}, 8),
]

# 抓 A 失败 → retry 到 3 → S9
GRASP_RETRY_EXHAUST = [
    (1.0, {"tag": 5, "bat": 0.90}, 0),
    (10.0, {}, 1),
]

# 侧移始终等不到 WALL_LOST → 侧移步数到顶 → S9
SIDE_RETRY_EXHAUST = [
    (1.0, {"tag": 5, "bat": 0.90}, 0),
    (0.2, {"grasp_ok": True}, 1),
    (0.2, {"wall_near": True}, 2),
    (5.0, {}, 3),
]

# 去程中摔倒 → S9 → 人工复位 → S0
FALL_AND_RESET = [
    (1.0, {"tag": 5, "bat": 0.90}, 0),
    (1.0, {}, 1),
    (1.0, {"fall": True}, 1),
    (1.0, {"fall": True}, 9),
    (1.0, {"reset": True}, 9),
]
