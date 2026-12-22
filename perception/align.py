# -*- coding: utf-8 -*-
"""yaw 对准判据：把码的偏角变成「还差多少度 / 对准没有」。

用于返程「面向西对准 1 号」的闭环：
    读 1 号 yaw → 算误差 → 转 3°/10° → 再读 → 直到 |误差| <= YAW_TOL_DEG

注意：
1. **角度要环绕**：-92° 和 +91° 相差 183°，实际只差 3°；必须用 yaw_error()。
2. 只有看到码时 yaw 才可信：条件里要同时要求 tag 是对应 ID。
3. **误差的符号 → 该往哪边转**，要先在现场实测一次（左转后 yaw 变大还是变小）。
4. 目标值来自 config/params.py 的 TAG_YAW_TARGET，未标定时为 None → 永远不对齐。

    a = YawAligner(target_id=1)
    st = a.update(tag_id, yaw)   # -> AlignState(error, aligned, hits)
"""

from dataclasses import dataclass


def yaw_error(yaw, target):
    """带 ±180 环绕的角度差，范围 [-180, 180)。正负与转向方向的对应关系要实测。"""
    return (yaw - target + 180.0) % 360.0 - 180.0


@dataclass
class AlignState:
    error: float = 0.0     # 角度差（-180~180）
    aligned: bool = False  # 连续 N 帧 |error| <= tol
    hits: int = 0
    enabled: bool = True   # 目标 yaw 是否已标定


class YawAligner:
    def __init__(self, target_id=None, target_yaw=None,
                 tol_deg=None, confirm_frames=None):
        try:
            from config import params as P
        except Exception:
            P = None

        if target_id is None:
            target_id = getattr(P, "TAG_TRANSFER_ID", 1)
        if target_yaw is None:
            table = getattr(P, "TAG_YAW_TARGET", {}) or {}
            target_yaw = table.get("ID%d" % target_id)
        if tol_deg is None:
            tol_deg = getattr(P, "YAW_TOL_DEG", 5.0)
        if confirm_frames is None:
            confirm_frames = getattr(P, "YAW_CONFIRM_FRAMES", 3)

        self.target_id = target_id
        self.enabled = target_yaw is not None
        self.target_yaw = float(target_yaw) if target_yaw is not None else 0.0
        self.tol_deg = float(tol_deg)
        self.confirm_frames = int(confirm_frames)
        self._hits = 0

    def update(self, tag_id, yaw) -> AlignState:
        if not self.enabled:
            return AlignState(enabled=False)
        if tag_id is None or yaw is None:
            self._hits = 0
            return AlignState(enabled=True)
        if self.target_id is not None and tag_id != self.target_id:
            self._hits = 0
            return AlignState(enabled=True)

        err = yaw_error(float(yaw), self.target_yaw)
        self._hits = self._hits + 1 if abs(err) <= self.tol_deg else 0
        return AlignState(
            error=err,
            aligned=self._hits >= self.confirm_frames,
            hits=self._hits,
            enabled=True,
        )
