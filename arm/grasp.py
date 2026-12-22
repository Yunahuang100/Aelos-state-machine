# -*- coding: utf-8 -*-
"""语义动作层：状态机说「抓」，这里决定「抓 = 调哪几个底层动作」。
    ACTION_LIB 里每一条都要有「底层动作名 / 次数 / 实测耗时」三列。
    实测耗时是 TABLE 里所有超时值的来源 —— 没测过就写 None，不许编。

底层动作名以机器人 Actionlib.lua 为准，可用
`文档/Actionlib动作名对照表.md`（226 条）核对；拼错时 base_action.action() 会返回 False。
"""

# 语义名 -> (底层动作名, 默认次数, 实测耗时秒 or None, 备注)
# 2026-12-19 真机 tryact 实测（无负载、单动作）：
# GrabCube1 11.28 / LiftCube 2.44 / LiftCubeUp 2.41 / PutCubeDown 6.46 /
# Stand 2.19 / FastForward1s 3.88 / FastForward3s 4.72 / Back1Run 6.32 /
# turn003L 2.87 / turn003R 2.75 / BoxForward1s 4.11（秒）。
ACTION_LIB = {
    # --- 行走（带箱 / 空载分开记，抱箱后步幅会变）---
    # --- 行走（带箱 / 空载分开记，抱箱后步幅会变）---
    # 12-21 真机逐次实测（measure.py 取平均，只算动作本身耗时）：
    # 旧表 12-19 tryact 的数字含服务端等待余量（如 FastForward1s 3.88s），
    # 12-21 复测得 1.130s，超时预算以 12-21 列为准。
    "forward_1s": ("FastForward1s", 1, 1.130, "空载直行 1s（12-21实测）"),
    "forward_3s": ("FastForward3s", 1, 2.103, "空载直行 3s（12-21实测，名3s实2.1s）"),
    "box_forward_1s": ("BoxForward1s", 1, 1.279, "抱箱直行 1s（12-21实测）"),
    "turn_left_small": ("turn003L", 1, 0.578, "左转约 3°（12-21实测）"),
    "turn_right_small": ("turn003R", 1, 0.603, "右转约 3°（12-21实测）"),
    "back_1s": ("Back1Run", 1, 3.828, "后退（12-21实测）"),
    "box_turn_left_small": ("BoxTurn003L", 1, None, "抱箱左转约 3° · 耗时待 C 标定"),
    "box_turn_right_small": ("BoxTurn003R", 1, None, "抱箱右转约 3° · 耗时待 C 标定"),
    # --- 侧移：单步约 2.6~2.7cm（已测步幅，单步耗时待 C 标定）---
    "box_side_left": ("Box_move_left", 1, None, "抱箱左移一步 · 步幅约2.6~2.7cm，耗时待测"),
    "box_side_right": ("Box_move_right", 1, None, "抱箱右移一步 · 步幅约2.6~2.7cm，耗时待测"),
    "side_left": ("move_left", 1, None, "空载左移一步 · 耗时待测"),
    "side_right": ("move_right", 1, None, "空载右移一步 · 耗时待测"),
    # --- 抓取 / 放置 ---
    "grab": ("GrabCube", 1, None, "合爪"),
    "grab_slow": ("GrabCube1", 1, 11.28, "慢速合爪（防夹飞）· 12-19实测"),
    "lift": ("LiftCube", 1, 2.44, "抬臂抱起 · 12-19实测"),
    "lift_up": ("LiftCubeUp", 1, 2.41, "抬到行进高度 · 12-19实测"),
    "put_down": ("PutCubeDown", 1, 6.46, "放下 · 12-19实测"),
    "fold_arm": ("Stand", 1, 0.350, "收臂站立（停机用）· 12-21实测"),
}

# 抓取序列：S4 进入时按顺序执行（begin_grasp / place_a_then_grasp_b）
# 注意：S4 的超时 TIMEOUT_S[S4] 必须覆盖本序列的实测总耗时（当前 16.13s）
# 以及进入 S4 时可能先执行的转向/靠近动作，否则动作没做完就 regrasp。
GRASP_SEQ = ["grab_slow", "lift", "lift_up"]

# 放置序列：S5 进入时按顺序执行（begin_place）
PLACE_SEQ = ["forward_1s", "put_down", "back_1s"]

# 返程交付：S6→S7 进站时把回程样本B放到起点（deliver_at_start，空载时不执行）
RETURN_SEQ = ["put_down", "back_1s"]

# ---------------------------------------------------------------------------
# 新方案（码导航 + 全程朝东 + ②④侧移 + 摆 A 取 B）待 C 标定的动作序列。
# 这里先留空，A 的状态机只负责语义调用；空序列时 actions.py 会打印 TODO，不会瞎走到真机。
# ---------------------------------------------------------------------------
# S0→S1 启动后：从营内/充电坞出舱并走到 A 前；GRASP_SEQ 再单独执行。
A_APPROACH_SEQ = []
# S5→S4：A 放稳后转向/靠近 B；之后 GRASP_SEQ 单独执行。
B_APPROACH_SEQ = []
# S4→S6：抓完 B 后抱箱后退到返程线（约 y=65）；不转向、不走返程。
# S6 内再用 1 号码 yaw 小步闭环对准朝西。
RETURN_PREP_SEQ = []
# S6 对准完成后：返程直行 + 反向侧移，结束时回到基地并面向起点码 5。
# 不要在这里写大角度转向；返程全程保持朝西，只直行/侧移。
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
