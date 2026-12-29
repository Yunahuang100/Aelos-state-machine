# -*- coding: utf-8 -*-
"""语义动作层：状态机说「抓」，这里决定「抓 = 调哪几个底层动作」。
    ACTION_LIB 里每一条都要有「底层动作名 / 次数 / 实测耗时」三列。
    实测耗时是 TABLE 里所有超时值的来源 —— 没测过就写 None，不许编。

底层动作名以机器人 Actionlib.lua 为准，可用
`文档/Actionlib动作名对照表.md`（226 条）核对；拼错时 base_action.action() 会返回 False。
"""

from config import params as P

# 语义名 -> (底层动作名, 默认次数, 实测耗时秒 or None, 备注)
# 2026-12-19 真机 tryact 实测（无负载、单动作）：
# GrabCube1 11.28 / LiftCube 2.44 / LiftCubeUp 2.41 / PutCubeDown 6.46 /
# Stand 2.19 / FastForward1s 3.88 / FastForward3s 4.72 / Back1Run 6.32 /
# turn003L 2.87 / turn003R 2.75 / BoxForward1s 4.11（秒）。
ACTION_LIB = {
    # --- 行走（带箱 / 空载分开记，抱箱后步幅会变）---
    # 耗时：12-21 真机逐次实测（measure.py 取平均，只算动作本身耗时）；
    #       旧表 12-19 tryact 的数字含服务端等待余量（如 FastForward1s 3.88s），已弃用。
    # 步幅：12-22 真机 seq_tool.py 实测（docs/动作实测记录表.md 第七节）：
    #   forward_1s 3.2cm/次（5次16cm、10次32cm 两轮吻合）、back_1s 2.7cm/次（3次8cm，很慢）。
    "forward_1s": ("FastForward1s", 1, 1.130, "空载直行 1s · 步幅3.2cm（12-21耗时/12-22步幅实测）"),
    "forward_3s": ("FastForward3s", 1, 2.103, "空载直行 3s（名3s实2.1s，步幅待测）"),
    "box_forward_1s": ("BoxForward1s", 1, 1.279, "抱箱直行 1s（耗时12-21实测，步幅待测）"),
    "turn_left_small": ("turn003L", 1, 0.578, "左转约 3°/次（12-22实测10次=30°）"),
    "turn_right_small": ("turn003R", 1, 0.603, "右转约 3°/次（对称，未单测）"),
    "turn_left_45": ("LeftTurn1s", 1, 1.801, "LeftTurn1s 左转约 45°/次（12-22实测）"),
    "back_1s": ("Back1Run", 1, 3.828, "后退 · 步幅2.7cm/次，很慢（耗时12-21/步幅12-22实测）"),
    "box_turn_left_small": ("BoxTurn003L", 1, None, "抱箱左转约 3° · 耗时与步幅待测"),
    "box_turn_right_small": ("BoxTurn003R", 1, None, "抱箱右转约 3° · 耗时与步幅待测"),
    # --- 侧移 ---
    # 空载 side_left 12-22 实测：5 次 31~32cm（≈6.3cm/次）、单次约 0.89s；瞬时倾斜不回正。
    "box_side_left": ("Box_move_left", 1, None, "抱箱左移 · 步幅待测（旧记2.6~2.7cm存疑）"),
    "box_side_right": ("Box_move_right", 1, None, "抱箱右移 · 步幅待测"),
    "side_left": ("move_left", 1, 0.89, "空载左移 · 步幅6.3cm/次（12-22实测5次31~32cm）"),
    "side_right": ("move_right", 1, None, "空载右移 · 速度对称，步幅待测"),
    # --- 抓取 / 放置 ---
    "grab": ("GrabCube", 1, None, "合爪"),
    "grab_slow": ("GrabCube1", 1, 11.28, "慢速合爪（防夹飞）· 12-19实测"),
    "lift": ("LiftCube", 1, 2.44, "抬臂抱起 · 12-19实测"),
    "lift_up": ("LiftCubeUp", 1, 2.41, "抬到行进高度 · 12-19实测"),
    "put_down": ("PutCubeDown", 1, 6.46, "放下 · 12-19实测"),
    "fold_arm": ("Stand", 1, 0.350, "收臂站立（停机用）· 12-21实测"),
}

# 新机器人（自定义 g1bao 动作库）的语义 -> 底层动作覆盖表。
# 只覆盖本轮抓 A / 去程需要的动作；旧机器人默认 standard，不使用这些名字。
# 名称来自新机器人原程序 ACTION 字典，已实测 Forwalk 与 grab_box 能执行。
G1BAO_ACTIONS = {
    "forward_1s": ("Forwalk0111_0_单块修正", 1, None, "新机器人空载前进"),
    "box_forward_1s": ("2BoxForward1s11_0_单块修正", 1, None, "新机器人抱箱前进"),
    "box_side_left": ("2BoxLeft11_0_单块修正", 1, None, "新机器人抱箱左移"),
    "box_side_right": ("2BoxRight11_0_单块修正", 1, None, "新机器人抱箱右移"),
    "grab_a_custom": ("抱方块new_原版第七帧先回正_试验4", 1, None, "新机器人完整抓取方块动作"),
    "box_turn_left_small": ("2boxTurnL1_test_m111_0_单块修正", 1, None, "新机器人抱箱左转（单次约-4°，连续纠偏不累积，待换）"),
    "box_turn_right_small": ("2BoxTurnR111_0_单块修正", 1, None, "新机器人抱箱右转（单次约+2°）"),
}

if getattr(P, "ACTION_PROFILE", "standard") == "g1bao":
    ACTION_LIB = dict(ACTION_LIB)
    ACTION_LIB.update(G1BAO_ACTIONS)

# 抓取序列：S4 进入时按顺序执行（begin_grasp / place_a_then_grasp_b）
# 注意：S4 的超时 TIMEOUT_S[S4] 必须覆盖本序列的实测总耗时（当前 16.13s）
# 以及进入 S4 时可能先执行的转向/靠近动作，否则动作没做完就 regrasp。
GRASP_SEQ = ["grab_slow", "lift", "lift_up"]
if getattr(P, "ACTION_PROFILE", "standard") == "g1bao":
    # 新机器人 grab_box 已是完整抓取+抱起动作，不能再叠加标准 lift。
    GRASP_SEQ = ["grab_a_custom"]

# 放置序列：S5 进入时按顺序执行（begin_place）
PLACE_SEQ = ["forward_1s", "put_down", "back_1s"]

# 返程交付：S6→S7 进站时把回程样本B放到起点（deliver_at_start，空载时不执行）
RETURN_SEQ = ["put_down", "back_1s"]

# ---------------------------------------------------------------------------
# 四段动作序列（新方案：码导航 + 全程朝东 + ②④侧移 + 摆 A 取 B）。
# 2026-12-22 真机用 tools/seq_tool.py 实测步幅后回填（docs/动作实测记录表.md 第七节）：
#   forward_1s 3.2cm/次、back_1s 2.7cm/次、LeftTurn1s 45°/次、
#   turn_left_small 3°/次、side_left 6.3cm/次（均为空载）。
# 注意：序列是开环近似；抓取站距按「箱中心在底座中心前约 9cm」假定（臂展未单独标定），
#       真机第一轮盯 GRASP_OK：抓空 → 对应 forward_1s 加 1 次；顶到箱子 → 减 1 次。
# ---------------------------------------------------------------------------
# S0→S1：出舱后从起点 (0,60) 往东走到 A(18.5,60) 前 → 3 次 = 9.6cm（站距约 8.9cm）；
# 之后 GRASP_SEQ 单独执行。
A_APPROACH_SEQ = ["forward_1s", "forward_1s", "forward_1s"]
# S5→S4：A 放点在 (127.5,65)，B 在其正北 (127.5,50) 15cm 处；机器人放完 A 面朝东。
# 左转 90°（LeftTurn1s ×2，单次 45°）后前进 6.4cm（forward_1s ×2）到 B 前；之后 GRASP_SEQ。
B_APPROACH_SEQ = ["turn_left_45", "turn_left_45", "forward_1s", "forward_1s"]
# S4→S6：抓完 B（位于 ~y=58.6）后退回返程线 y≈65，约 6.4cm → back_1s ×2（5.4cm）。
# 不转向；S6 内再用 1 号码 yaw 微调闭环对准朝西。
RETURN_PREP_SEQ = ["back_1s", "back_1s"]
# S6 对准完成后：返程直行（约 127.5cm）+ 反向侧移，结束时回到基地并面向起点码 5。
# TODO(C)：还缺「抱箱」步幅——box_forward_1s、box_side_left/right 各走多远没实测，
#   没有依据就不填（127.5cm ÷ 未知步幅）；测出后用同法回填，勿凭空写步数。
RETURN_ROUTE_SEQ = []


def resolve_action(name):
    """语义名 → (主控板底层动作名, 默认次数)。

    主控板 Actionlib.lua 只认 CamelCase 动作名（如 GrabCube1）；
    状态机/动作序列里写的是语义名（如 grab_slow）。以前 RosArm 直接发语义名，
    真机上会「服务返回 False / 动作不存在」。这里统一转换。
    未在 ACTION_LIB 里的名字视为底层动作名，原样返回。
    """
    if name in ACTION_LIB:
        base, n, _cost, _note = ACTION_LIB[name]
        return base, n
    return name, 1


# TODO(动作库)：S7 从「起点码 5 的 30cm」到「对接 5cm」还缺一段向前的接近动作。
# 现在 realign 只有 back_1s（后退），对接前没有前进，真机上会停在 30cm 等超时。
# 确认充电坞是「红外引导自动吸附」还是「需要继续前进」后，把接近动作补进 S7。


def total_time(seq):
    """序列总耗时（秒）。有任一动作没实测就返回 None —— 提示你还没测。"""
    total = 0.0
    for name in seq:
        cost = ACTION_LIB[name][2]
        if cost is None:
            return None
        total += cost * ACTION_LIB[name][1]
    return total
