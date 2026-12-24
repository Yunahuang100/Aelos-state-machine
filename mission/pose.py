# -*- coding: utf-8 -*-
"""看板用的粗略位置估算。

不是定位：没有编码器/IMU，只把状态机动作次数和已知航点加起来，
让上位机大致看出机器人在路线哪一段。场地图坐标原点在西北角，
+X 向东，+Y 向南，单位 cm。
"""

from config import params as P


class PoseEstimator:
    def __init__(self, x=0.0, y=60.0):
        self.x = float(x)
        self.y = float(y)
        self.heading = 0.0          # 去程始终朝东；S6 转向不在本次估算范围内
        self.estimated = True

    def update(self, row, fsm):
        """在一次 FSM.tick 之后调用；row=None 表示本 tick 没有转移。"""
        if row is None:
            return
        loaded = bool(getattr(fsm, "loaded", False))
        action = getattr(row, "action", "")

        if action == "nav_forward_step":
            step = P.POSE_BOX_FORWARD_CM if loaded else P.POSE_EMPTY_FORWARD_CM
            self.x += float(step)
        elif action == "side_shift_step":
            step = P.POSE_BOX_SIDE_CM if loaded else P.POSE_EMPTY_SIDE_CM
            direction = fsm.flags.get("side_dir", "left")
            # 面向东时：左=北=y 减小，右=南=y 增大
            self.y += (-float(step) if direction == "left" else float(step))
        elif action == "end_side_out":
            n = int(fsm.flags.get("out_sides", 0))
            if n == 1:
                self.y = float(P.POSE_AFTER_SIDE1_Y_CM)
            elif n >= 2:
                self.y = float(P.POSE_AFTER_SIDE2_Y_CM)

        # 正常全流程里 S1 抓 A 前有一段空载靠近 A；用 A 的站位近似修正。
        if action == "say_grasp_ok_a":
            self.x = float(P.POSE_A_STAND_X_CM)

    def snapshot(self):
        return {
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "heading": self.heading,
            "estimated": self.estimated,
            "source": "state+step",
        }
