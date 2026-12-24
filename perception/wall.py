# -*- coding: utf-8 -*-
"""黄墙感知：输出 WALL_NEAR / WALL_LOST。

状态机只认 WallState.near / .lost，不关心图像怎么算。

判据（头部相机 /usb_cam_head/image_raw，full = 黄色像素占整幅比例）：
    WALL_NEAR : full > 当前直行阈值 连续 N 帧     → S2 进入侧移
    WALL_LOST : full < 当前侧移阈值 连续 N 帧     → S3 结束侧移
    main.py 会按 out_sides 切换：墙1前 near 0.30；墙2前 near 0.20（临时）；
    第 1 次侧移 lost 0.18，第 2 次侧移 lost 0.13。

为什么不判 ratio == 0 / lower / bottom_touch：
    · 实测过墙后 ratio 不归零（0.20~0.37），只能用「谷底」阈值；
    · touch 全程 = 1、lower ≈ 0.998（饱和）、top 也区分不开；
    → 只有 full 单调可用，靠阈值 + 连续帧确认。

实测（抱箱姿势，docs/perception/05_box_pose_thresholds.md）：
    直走：full 0.152 → 0.324（6~7 步到 0.30）
    第 1 次侧移（左）：降到 0.170，按 <0.18 停
    第 2 次侧移（右）：按 <0.13 停
    阈值：near 0.30、第1次 lost 0.18、第2次 lost 0.13、连续 3 帧
    注意：手臂放下时的旧标定 0.45 / 0.20 不适用于抱箱姿势。
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class WallState:
    ratio: float = 0.0    # full = 黄色像素占整幅的比例
    near: bool = False    # 正前方黄墙进近距（连续 N 帧）
    lost: bool = False    # 近处这堵墙离开视野（连续 N 帧）


class WallDetector:
    """把一帧图像变成 WallState。没装 cv2 / 没有相机帧时退化为「无墙」。"""

    def __init__(self, hsv_low=(20, 80, 80), hsv_high=(40, 255, 255),
                 near_ratio: Optional[float] = None,
                 lost_ratio: Optional[float] = None,
                 confirm_frames: Optional[int] = None):
        try:
            from config import params as P
        except Exception:
            P = None
        self.hsv_low = tuple(hsv_low)
        self.hsv_high = tuple(hsv_high)
        self.near_ratio = float(near_ratio if near_ratio is not None
                                else getattr(P, "WALL_NEAR_RATIO", 0.30))
        self.lost_ratio = float(lost_ratio if lost_ratio is not None
                                else getattr(P, "WALL_LOST_RATIO", 0.18))
        self.confirm_frames = int(confirm_frames if confirm_frames is not None
                                  else getattr(P, "WALL_LOST_FRAMES", 3))
        self._above = 0
        self._below = 0

    def update(self, frame=None) -> WallState:
        """frame: BGR 图像（没有相机时传 None）。"""
        if frame is None:
            # 没帧：不能误判 near（会让状态机乱侧移），
            # 也不能误判 lost（会提前结束侧移）
            return WallState()
        try:
            import cv2
            import numpy as np
        except ImportError:
            # 电脑上没装 cv2：退化成「没有墙」，只用于离线跑通流程
            return WallState()

        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array(self.hsv_low), np.array(self.hsv_high))
        h, w = mask.shape[:2]
        ratio = float(cv2.countNonZero(mask)) / float(h * w)
        return self.update_ratio(ratio)

    def set_near_ratio(self, ratio: float) -> None:
        """切换当前直行阶段的 WALL_NEAR 阈值；换阈值时清掉旧计数。"""
        ratio = float(ratio)
        if ratio != self.near_ratio:
            self.near_ratio = ratio
            self._above = 0

    def set_lost_ratio(self, ratio: float) -> None:
        """切换当前侧移的 WALL_LOST 阈值；换阈值时清掉旧计数，避免跨阶段误判。"""
        ratio = float(ratio)
        if ratio != self.lost_ratio:
            self.lost_ratio = ratio
            self._below = 0

    def update_ratio(self, ratio: float) -> WallState:
        """直接喂 ratio（离线测试用）。"""
        self._above = self._above + 1 if ratio > self.near_ratio else 0
        self._below = self._below + 1 if ratio < self.lost_ratio else 0
        return WallState(
            ratio=float(ratio),
            near=self._above >= self.confirm_frames,
            lost=self._below >= self.confirm_frames,
        )