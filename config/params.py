# -*- coding: utf-8 -*-
"""现场标定参数 —— 三个人里**只有一个人**负责改这个文件，改完记进 docs/test_log.md。

铁律：TABLE 里的条件不许出现魔法数字，一律引用这里的常量。
2026-12-21 定稿：只用两个码 —— ID5（基地起点/返程）和 ID1（中转区放 A 取 B）。
"""

import os

# 机器人动作库档位：standard = 旧机器人标准 Actionlib；g1bao = 新机器人自定义动作。
# 通过环境变量选择，默认不影响旧机器人：
#   AELOS_ACTION_PROFILE=g1bao python3 main.py --to-transfer
ACTION_PROFILE = os.environ.get("AELOS_ACTION_PROFILE", "standard").strip().lower()

# ---------------- 视觉 ----------------

MARKER_SIZE_M = 0.044        # 打印出来的码边长（米）。换成别的尺寸必须改这里！
                             # 官方 ar_track_alvar 默认 4.4cm，尺寸不一致 → 距离全错

# 2026-12-21 用户确认的最终码位角色：
#   5号 = 起点码（基地/返程）；1号 = 中转区码（到达后放下 A、去拿 B）
TAG_START_ID = 5
TAG_TRANSFER_ID = 1

# 看到目标码后，距离小于这个值就停车进入动作状态（米）。
# 5号/1号的实际可读距离与停距仍要 B 用这两张贴码重测；这里暂沿用 0.30m 占位。
TAG_STOP_DIST = {
    "ID1": 0.30,   # 中转区：停下放 A，再取 B
    "ID5": 0.30,   # 基地：起点/返程停下
}

# S6 返程航向闭环：用 1 号码 yaw 代替开环 90°/180° 转身。
# TODO(B/A)：下面三个值必须由 B 实测后填写；“朝西时 1 号码的 yaw”、
# 左右转方向符号、允许误差。标定完成前 main.py 会拒绝启动真机。
RETURN_ALIGN_YAW_TARGET_DEG = 0.0     # 占位：机器人朝西时 1 号码的 yaw
RETURN_ALIGN_YAW_TOL_DEG = 3.0        # 目标容差；B 实测后调整
TURN_LEFT_INCREASES_YAW = True        # 占位：左转时 yaw 增大则为 True
RETURN_ALIGN_CALIBRATED = False       # 标定完成后改成 True

# 航向保持（磁力计/IMU）初试参数；和上面的 S6 码 yaw 容差是两套东西。
# 先试：偏到 10° 才开始纠偏，修到 3° 以内停；滞回避免反复抖。
HEADING_CORRECT_THRESHOLD_DEG = 10.0  # 超过此值才开始小步修正
HEADING_STOP_TOL_DEG = 3.0            # 修正到不超过此值停止
HEADING_MAX_CORRECTIONS = 4           # 一次纠偏最多连续转几次；转不回来就停

# 航向保持的独立开关：不依赖 AELOS_ACTION_PROFILE，默认关闭。
# 命令行 --heading-hold 或环境变量 AELOS_HEADING_HOLD=1 均可启用；
# 旧机器人验证磁力计和标准转向动作后也能使用。
HEADING_HOLD_ENABLED = os.environ.get("AELOS_HEADING_HOLD", "").strip().lower() in (
    "1", "true", "yes", "on",
)

# 我们自己的磁力计读取封装使用机器人原有接口（不 import g1bao/test_mag_*）。
# 新机器人实测 /sensor_info；旧机器人若接口不同，在 perception/compass.py 扩展。
MAG_TOPIC = "/sensor_info"
MAG_STALE_TIMEOUT_S = 1.5

DOCK_DIST_M = 0.05           # 对接成功判定（或有充电信号时以信号为准）
TAG_CONFIRM_FRAMES = 2       # 连续 N 帧识别结果一致才采信（防污损、反光误判）
REALIGN_MAX_ROUNDS = 8       # 单次对接最多迭代几轮对准

# ---------------- A/B 物块颜色 & 对准（B 的感知） ----------------

# A/B 物块 HSV（OpenCV：H 0–179，S 0–255，V 0–255）
# 2026-12-21 实测：A 绿 H 46 [38..70] S 255 V 102；B 橙 H 29 [14..30] S 69 V 113
# 2026-12-21 实测黄墙 H33/S87/V122 与 B 橙块 H29/S69/V113 重叠 → HSV 分不开；
# 改用「只看画面下方」的 ROI（墙在上方）把黄墙误检切掉。
BLOCK_HSV = {
    "A": (40, 200, 70, 80, 255, 160),   # 绿（S 下限 200：绿块 S=255）
    "B": (10, 45, 85, 30, 160, 240),    # 橙（H 上限 30：避开墙 H=33）
}
BLOCK_ROI_TOP = 0.55         # 只统计 y >= 55% 的画面（墙在上方、物块在下方）

# 看到物块的最小颜色面积（占整幅）。
# B 的黄墙残片误检约 0.005~0.006；真 B 方块在画面里远大于此（此前实测 0.30）。
# 按物块分别设：A 保持 0.004；B 提到 0.012 把黄墙残片切掉。
BLOCK_MIN_AREA = {"A": 0.004, "B": 0.012}
BLOCK_CONFIRM_FRAMES = 3     # 连续 N 帧才 stable
B_CENTER_TOL = 0.12          # 物块重心偏离画面中心 < 此值 → centered（正前方）

# 抓 / 放 的视觉确认阈值（待 B 用「夹住 / 放下」两态实测回填；None = 未标定）
GRASP_MIN_AREA = None        # 夹住时颜色面积下限
PLACE_MAX_AREA = None        # 放下后颜色面积上限
PLACE_MIN_CY = None          # 放下后重心 y 下限

# 码的 yaw 目标（度）：机器人在判据检查时的姿态下实测（None = 未标定，YawAligner 会停用）
TAG_YAW_TARGET = {
    "ID1": None,   # 机器人朝西、面对 1 号时的 yaw
    "ID5": None,   # 机器人朝东、面对 5 号时的 yaw
}
YAW_TOL_DEG = 5.0            # 允许偏差（建议 ±3~5°）
YAW_CONFIRM_FRAMES = 3       # 连续 N 帧在容差内才算 aligned

# ---------------- 电量 ----------------

LOW_BAT_NO_GO = 0.30         # 低于此值不出坞
LOW_BAT_RETURN = 0.25        # 低于此值且未载样 → 提前返航

# ---------------- 黄墙 / 侧移过弯 ----------------

# 2026-12-22 实测：使用 BoxForward1s / Box_move_left 时手臂抬成抱箱姿势，
# 遮挡头部相机下半画面 → full 整体从 ~0.55 掉到 ~0.30。
# 「手臂放下时」标定的 0.45 / 0.20 在抱箱姿势下不适用 → 改为下面这组。
# （旧的头部静态标定数据见 docs/perception/03_wall_criteria.md）
WALL_NEAR_RATIO = 0.30       # 第 1 次直走（墙1前）停（BoxForward1s，实测 6 步到 0.30 停）
WALL_NEAR_RATIO_2 = 0.20      # 临时：第 2 次直走（墙2前）用，0.30 会撞墙2，先降这里；B 需按墙2前 full 重测
WALL_LOST_RATIO = 0.18       # 第 1 次侧移（左，Box_move_left）停：full < 0.18
WALL_LOST_RATIO_2 = 0.13     # 第 2 次侧移（右，Box_move_right）停：full < 0.13；A 按 out_sides 取
WALL_LOST_FRAMES = 3         # 连续 N 帧确认（≈0.1s @30fps）；实测噪声 σ=0.003 / 0.0002
# 不能判 ratio == 0：过墙后 ratio 仍有 0.20~0.37；lower≈1、touch 全程=1（饱和）
# 备注：FastForward1s 速度快、不稳；BoxForward1s 较稳但起手抬臂、行走右偏。

# 新机器人 g1bao 临时墙标定（2026-12-29 实测）：
#   墙1前远处 full≈0.209；侧移点 full≈0.39；墙1左移后 full≈0.21；
#   原 lost 0.18 永远等不到，帧数 3 在“每个动作只采一帧”下也偏慢。
#   wall2 的数值尚未单独测，先沿用同组候选，测试到墙2时根据日志修正。
if ACTION_PROFILE == "g1bao":
    WALL_NEAR_RATIO = 0.30
    WALL_NEAR_RATIO_2 = 0.30
    WALL_LOST_RATIO = 0.25
    WALL_LOST_RATIO_2 = 0.25
    WALL_LOST_FRAMES = 2
    # 2026-12-29 新机器人现场暂设：当前值按磁力计变化方向设定；
    # 机器人实际以自身视角持续左偏，转向物理方向与 mag 正负仍待满电后复核。
    TURN_LEFT_INCREASES_YAW = False
    # 新机器人单次小转向约 2°~4°，4 次不够；按 10 次给出余量。
    HEADING_MAX_CORRECTIONS = 10

# ② 侧移约 40.25cm、④ 侧移约 45.25cm；Box_move_left 实测步幅约 2.6~2.7cm/次。
# 24 步是给视觉判据留余量的结构上限，不是最终标定值；C 实测单步耗时后回填相关超时。
SIDE_SHIFT_MAX_STEPS = 24

# S2 直行找不到墙的安全兜底：按 out_sides 取上限（只在前两段墙前生效）。
# out_sides >= 2 时机器人已过墙、正走向中转区，不能因为看不到墙就停机。
# 初值按 route 长度/当前步幅估算，后续按 C 实测抱箱步幅复核。
S2_WALL_SEARCH_MAX_STEPS = {
    0: 10,   # 第1段：起点/抓A后 → 墙1
    1: 13,   # 第2段：第一次侧移结束 → 墙2
}

# ---------------- 上位机位置估算（仅看板显示，不是真实定位） ----------------
# 用状态 + 动作步数做粗略推算；步幅未单独标定，只用于看板“估算位置”。
POSE_BOX_FORWARD_CM = 3.2
POSE_BOX_SIDE_CM = 6.3
POSE_EMPTY_FORWARD_CM = 3.2
POSE_EMPTY_SIDE_CM = 6.3
POSE_AFTER_SIDE1_Y_CM = 19.75
POSE_AFTER_SIDE2_Y_CM = 65.0
POSE_A_STAND_X_CM = 9.6

# 新方案中 B 的转向/靠近、返程掉头和返程侧移由 C 的 *_SEQ_* 占位序列提供，
# 参数未定，动作序列放在 arm/grasp.py，不能再用旧场地的 B_SIDE / B_TURN_STEPS 猜。
