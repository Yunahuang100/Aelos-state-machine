# -*- coding: utf-8 -*-
"""语义动作层：状态机说「抓」，这里决定「抓 = 调哪几个底层动作」。

分工提示（队员 C 的主战场）：
    ACTION_LIB 里每一条都要有「底层动作名 / 次数 / 实测耗时」三列。
    实测耗时是 TABLE 里所有超时值的来源 —— 没测过就写 None，不许编。

底层动作名以机器人 Actionlib.lua 为准，可用
`文档/Actionlib动作名对照表.md`（226 条）核对；拼错时 base_action.action() 会返回 False。
"""

# 语义名 -> (底层动作名, 默认次数, 实测耗时秒 or None, 备注)
ACTION_LIB = {
    # --- 行走（带箱 / 空载分开记，抱箱后步幅会变）---
    "forward_1s": ("FastForward1s", 1, 1.130, "空载直行 1s（12-21实测）"),
    "forward_3s": ("FastForward3s", 1, 2.103, "空载直行 3s（12-21实测，名3s实2.1s）"),
    "box_forward_1s": ("BoxForward1s", 1, 1.279, "抱箱直行 1s（12-21实测）"),
    "turn_left_small": ("turn003L", 1, 0.578, "左转约 3°（12-21实测）"),
    "turn_right_small": ("turn003R", 1, 0.603, "右转约 3°（12-21实测）"),
    "back_1s": ("Back1Run", 1, 3.828, "后退（12-21实测）"),
    # --- 抓取 / 放置 ---
    "grab": ("GrabCube", 1, None, "合爪"),
    "grab_slow": ("GrabCube1", 1, None, "慢速合爪（防夹飞）"),
    "lift": ("LiftCube", 1, None, "抬臂抱起"),
    "lift_up": ("LiftCubeUp", 1, None, "抬到行进高度"),
    "put_down": ("PutCubeDown", 1, None, "放下"),
    "fold_arm": ("Stand", 1, 0.350, "收臂站立（停机用，12-21实测）"),
}

# 抓取序列：S4 进入时按顺序执行（begin_grasp / place_a_then_grasp_b）
# 注意：超时 TIMEOUT_S[S4]=15s 必须覆盖这三条动作的实测总耗时，否则动作没做完就 regrasp。
GRASP_SEQ = ["grab_slow", "lift", "lift_up"]

# 放置序列：S5 进入时按顺序执行（begin_place）
PLACE_SEQ = ["forward_1s", "put_down", "back_1s"]

# 返程交付：S6→S7 进站时把回程样本B放到起点（deliver_at_start，空载时不执行）
RETURN_SEQ = ["put_down", "back_1s"]

# TODO(动作库)：S7 从「ID0 30cm」到「对接 5cm」还缺一段向前的接近动作。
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
