# -*- coding: utf-8 -*-
"""航向保持控制器的纯逻辑（不依赖 ROS / 机器人）。

约定：
· target / current 都是导航 yaw，单位度，0°=朝东，逆时针为正；
· 误差 = shortest_angle(target - current)，范围 [-180, 180)；
· 超过 start_tol 才开始纠偏，修正到 stop_tol 以内停止；
· 中间区间保持“正在纠偏”状态，形成滞回，避免在阈值附近来回抖。

真正的传感器读取、动作执行在机器人端接入；这个模块只负责“现在要不要转、
往哪边转”。离线用假 yaw 验证。
"""

from config import params as P


def normalize_angle(deg):
    """把角度归一化到 [-180, 180)。"""
    return (float(deg) + 180.0) % 360.0 - 180.0


def heading_error(target_deg, current_deg):
    """目标 - 当前的最近角度差，正数表示需要增大 yaw。"""
    return normalize_angle(float(target_deg) - float(current_deg))


def turn_direction(error, left_increases_yaw=None):
    """误差对应的转向方向：'left' / 'right'；0 或方向符号未标定返回 None。"""
    if abs(float(error)) < 1e-9:
        return None
    if left_increases_yaw is None:
        left_increases_yaw = P.TURN_LEFT_INCREASES_YAW
    if left_increases_yaw is None:
        return None
    if error > 0:
        return "left" if left_increases_yaw else "right"
    return "right" if left_increases_yaw else "left"


class HeadingHold:
    """带滞回的航向保持状态机（纯逻辑）。

    `update()` 返回 None（不用转）或 'left'/'right'（执行一步小转）。
    调用方执行动作后重新读 yaw 并再次调用 update()，直到返回 None 或 failed。
    """

    def __init__(self, target=0.0, start_tol=None, stop_tol=None,
                 max_corrections=None, left_increases_yaw=None):
        self.target = float(target)
        self.start_tol = (P.HEADING_CORRECT_THRESHOLD_DEG if start_tol is None
                          else float(start_tol))
        self.stop_tol = (P.HEADING_STOP_TOL_DEG if stop_tol is None
                         else float(stop_tol))
        self.max_corrections = (P.HEADING_MAX_CORRECTIONS if max_corrections is None
                                else int(max_corrections))
        self.left_increases_yaw = left_increases_yaw
        self.active = False
        self.failed = False
        self.corrections = 0
        self.error = 0.0
        self.valid = True

    def reset(self, target=None):
        """重新开始一轮；可同时重置目标 yaw。"""
        if target is not None:
            self.target = float(target)
        self.active = False
        self.failed = False
        self.corrections = 0
        self.error = 0.0
        self.valid = True

    def update(self, current_yaw, valid=True):
        """输入当前 yaw，返回 None 或 'left'/'right'。"""
        self.valid = bool(valid)
        if not valid:
            # 没有可信的 yaw 时不盲转；由上层决定超时/停车。
            return None

        self.error = heading_error(self.target, current_yaw)

        if not self.active:
            if abs(self.error) <= self.start_tol:
                self.failed = False
                return None
            # 超过开始阈值：进入纠偏段，修正次数清零。
            self.active = True
            self.failed = False
            self.corrections = 0
        else:
            # 已经在纠偏中：即使误差回落到开始阈值以下，也继续修到 stop_tol。
            if abs(self.error) <= self.stop_tol:
                self.active = False
                self.corrections = 0
                return None

        if self.failed:
            return None
        if self.max_corrections is not None and self.corrections >= self.max_corrections:
            # 转够了仍没回到 stop_tol：停止盲目转，交给上层安全处理。
            self.failed = True
            return None

        direction = turn_direction(self.error, self.left_increases_yaw)
        if direction is None:
            return None
        self.corrections += 1
        return direction
