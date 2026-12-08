# -*- coding: utf-8 -*-
"""脚本化假世界：不接机器人、不接相机，也能把整条任务跑一遍。

这是三个人的「最小测试台」：
· A 改了转移表 → 立刻跑这个，看链路有没有断；
· B 还没调好相机 → 先用这里的假 tag 数据验证条件写得对不对；
· C 不用等 A 写完状态机，也能用 Sim 播动作名对时序。
"""

from typing import Optional

from .fsm import FSM
from .state_defs import Env


class Clock:
    """可手动推进的时钟，让 120s 超时在 0.1 秒内跑完。"""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class Sim:
    def __init__(self, fsm: FSM, clock: Clock, dt=0.1):
        self.fsm = fsm
        self.clock = clock
        self.dt = dt
        self.line_age = 0.0

    def step(self, **kw) -> Optional[object]:
        env = Env(**kw)
        if env.line_ok:
            self.line_age = 0.0
        else:
            self.line_age += self.dt
        env.line_age = self.line_age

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
#  三条脚本：全链路 / 摔倒进 S9 / 抓取重试到顶
# =====================================================================

# 正常全流程（往返转运）：S0→S1→S2→S4(抓A)→S2→S5(放A)→S4(转向B抓B)→S6→S7(放B+对接)→S8
FULL_MISSION = [
    (1.0, {"tag": 0, "bat": 0.90}, 0),
    (1.0, {"tag": 0, "line_ok": False}, 1),
    (2.0, {"tag": 0, "line_ok": True}, 1),
    (3.0, {"line_ok": True}, 2),
    (2.0, {"tag": 1, "dist": 0.30, "line_ok": True}, 2),
    (1.0, {}, 4),
    (2.0, {"grasp_ok": True}, 4),
    (2.0, {"line_ok": True}, 2),
    (2.0, {"tag": 2, "dist": 0.28, "line_ok": True}, 2),
    (1.0, {}, 5),
    (2.0, {"place_ok": True}, 5),
    (1.0, {}, 4),
    (2.0, {"grasp_ok": True}, 4),
    (2.0, {"line_ok": True}, 6),
    (1.5, {"tag": 3, "line_ok": True}, 6),
    (2.0, {"tag": 0, "dist": 0.28, "line_ok": True}, 6),
    (2.0, {"tag": 0, "dist": 0.03}, 7),
    (2.0, {"dock_ok": True}, 7),
    (2.0, {}, 8),
]

# 循迹中摔倒 → S9 → 人工复位 → S0
FALL_AND_RESET = [
    (1.0, {"tag": 0, "bat": 0.90}, 0),
    (2.0, {"line_ok": True}, 1),
    (1.0, {"line_ok": True}, 2),
    (1.0, {"fall": True, "line_ok": True}, 2),
    (2.0, {"fall": True}, 9),
    (1.0, {"reset": True}, 9),
]

# 抓取一直失败：20s 一次自环，retry 到 3 → S9（S4 超时含抓B前转向接近，见 state_defs）
GRASP_RETRY_EXHAUST = [
    (1.0, {"tag": 0, "bat": 0.90}, 0),
    (2.0, {"line_ok": True}, 1),
    (3.0, {"tag": 1, "dist": 0.30, "line_ok": True}, 2),
    (90.0, {"tag": 1, "dist": 0.30}, 4),
]
