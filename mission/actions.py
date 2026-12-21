# -*- coding: utf-8 -*-
"""语义动作实现：每个动作名对应 TABLE 里的一格 act。

约定：
· 参数固定 (fsm, env)，返回值忽略。
· 这里**不许改 fsm.state**（改了就是 if-else 面条，答辩必挂）。
· 只许改 fsm.flags / fsm.loaded 这两个「状态机自己的记分牌」。
· 每个函数都要能在没有机器人时跑（arm 为 None 时只打印），否则没法离线测试。
"""

from arm.grasp import GRASP_SEQ, PLACE_SEQ, RETURN_SEQ
from config import params as P
from mission.state_defs import S6


# ---------------------------------------------------------------- 通用小工具


def _run(fsm, seq):
    for name in seq:
        fsm.do(name)


# ---------------------------------------------------------------- 播报


def say_start(fsm, env):
    """S0→S1：题目要求「无人工按键」自主启动，这一句是评分点。"""
    fsm.say("月面物资转运任务开始，正在出坞")


def say_low_bat(fsm, env):
    fsm.flags["lowbat_said"] = True
    fsm.say("电量过低，保持在充电坞")


def say_grasp_ok(fsm, env):
    fsm.loaded = True
    if fsm.state == S6:  # 抓完去 S6 返航 = 返程抓B；去 S2 = 去程抓A
        fsm.say("回程样本B抓取成功，开始返航")
        # B 在中转舱旁，机器人转向后已偏离黑线：先退一步回线，再交给 S6 循迹。
        # 退多少步要实测，这里用 back_1s 作保底。
        fsm.do("back_1s")
    else:
        fsm.say("样本A抓取成功")


def say_place_ok(fsm, env):
    """旧版 S5→S6 的单物块入口，现已被 place_a_then_grasp_b 取代，保留给对照。"""
    fsm.loaded = False
    fsm.say("样本A已放入中转舱，准备换抓回程样本B")


def say_gate(fsm, env):
    """S6 识别到 ID3 返航门：只播报，不改载荷、不换状态。"""
    fsm.flags["gate_said"] = True
    fsm.say("已通过返航门")


def say_dock_ok(fsm, env):
    fsm.say("对接成功，进入充电待命")


# ---------------------------------------------------------------- 故障播报（进 S9 前）


def say_out_fail(fsm, env):
    fsm.say("出坞失败，未找到黑线，请人工复位")


def say_lost_line(fsm, env):
    fsm.say("多次丢线，任务中止，请人工复位")


def say_timeout(fsm, env):
    fsm.say("任务超时，已安全停机")


def say_grasp_fail(fsm, env):
    fsm.say("抓取失败，请人工检查样本")


def say_dock_fail(fsm, env):
    fsm.say("充电对接失败，请人工介入")


def say_cannot_detour(fsm, env):
    fsm.say("障碍无法绕行，已停机")


# ---------------------------------------------------------------- 停机与复位


def stop_fold(fsm, env):
    """S9 进入动作：停止、收臂、静止。题目原话，必答。"""
    fsm.do("fold_arm")
    fsm.say("检测到异常，已安全停机")


def try_get_up(fsm, env):
    """S9：摔倒后原地等 30s 再尝试起身，只试一次。30s 从「检测到摔倒」那一刻算起。"""
    fsm.flags["getup_tried"] = True
    fsm.say("尝试起身")
    # TODO(动作库)：换成实测可用的起身动作名


def stay_still(fsm, env):
    fsm.flags["still_said"] = True
    fsm.say("起身失败，保持静止，等待人工复位")


def reset_all(fsm, env):
    """人工复位：只清标记和载荷，状态已由 TABLE 改成 S0。"""
    fsm.on_reset()
    fsm.say("已复位，重新自检")


# ---------------------------------------------------------------- 行进


def scan_once(fsm, env):
    """S1：原地左右各扫 30°（turn003L/R 约 3°/次）。"""
    fsm.do("turn_left_small", 10)
    fsm.do("turn_right_small", 20)
    fsm.do("turn_left_small", 10)


def search_line(fsm, env):
    """S2/S6：丢线后原地小范围搜索一次，retry 由引擎自增。"""
    fsm.do("turn_right_small", 5)
    fsm.do("turn_left_small", 10)
    fsm.do("forward_1s")


def detour_3s(fsm, env):
    """S3：3.0s 绕行动作。绕行次数用 flags 计数（跨状态的事件不能靠 per-state retry）。"""
    fsm.flags["detour"] = fsm.flags.get("detour", 0) + 1
    fsm.do("turn_right_small", 8)
    fsm.do("forward_3s")


def resume_track(fsm, env):
    """绕行结束回到循迹状态。这里不需要额外动作，留空函数是为了表里可读。"""
    return


def turn_back(fsm, env):
    """S2 低电提前返航：原地掉头 180°。

    12-21 真机实测：LeftTurn1s 单次约 45°（耗时 1.80s）。
    单次转向有误差累积，靠固定步数凑精准 180° 不稳定（4 次会过、
    3 次略欠）。返航只需转身往回走，随后靠循迹/视觉对准充电坞，
    不依赖转身这一步精准。故取 LeftTurn1s x3，够用即可。
    """
    fsm.say("电量不足，提前返航")
    fsm.do("LeftTurn1s", 3)


def stop_and_align(fsm, env):
    """停车对准的语义占位。S2→S4/S5 已改为 begin_grasp / begin_place（进入就动作）。"""
    return


def realign(fsm, env):
    """S7：后退一点重新对准，靠视觉闭环收敛，不靠固定步数。"""
    fsm.do("back_1s")


# ---------------------------------------------------------------- 抓取 / 放置


def begin_grasp(fsm, env):
    """S2→S4：进入抓取状态就执行第一次抓取。

    不能只把 GRASP_SEQ 放在 regrasp 里 —— 那样第一次进 S4 什么都不做，
    要白等 15s 超时才「抓第一次」，真机上等于每次抓取都晚 15 秒。
    """
    _run(fsm, GRASP_SEQ)


def begin_place(fsm, env):
    """S2→S5：进入放置状态就执行第一次放置（同理，不能等 10s 超时后的 replace）。"""
    _run(fsm, PLACE_SEQ)


def _approach_b(fsm):
    """A 放进了中转舱，B 在舱旁：先转向 B 再靠近，最后才合爪。

    方向与步数在 config/params.py 的 B_SIDE / B_TURN_STEPS 里标定；
    机器人放完 A 时面朝中转舱，不转身直接抓，抓的是空气。
    """
    turn = "turn_right_small" if P.B_SIDE == "right" else "turn_left_small"
    fsm.do(turn, P.B_TURN_STEPS)
    fsm.do(P.B_APPROACH_ACTION)


def place_a_then_grasp_b(fsm, env):
    """S5→S4：A 已放稳，清载荷 → 转向舱旁的 B → 靠近 → 抓 B。

    这是 S5→S4 这条转移的进入动作。若只写 say_place_ok，进 S4 后仍然不抓，
    要等 S4 超时才 regrasp —— 和 begin_grasp 是同一个坑。
    """
    fsm.loaded = False
    fsm.say("样本A已放入中转舱，转向旁边的样本B")
    _approach_b(fsm)
    _run(fsm, GRASP_SEQ)


def regrasp(fsm, env):
    """S4：同一个目标第一次没确认时，超时后重抓。retry 上限由 TABLE 管。

    注意区分两件事：
    · 放完 A 去抓 B 是**空手**，`put_down` 已经把 A 放下并松开，不需要「松爪」；
    · 这里说的重抓，是抓 A 或抓 B 第一次**已经夹住但视觉没确认**（反光/遮挡）时，
      20s 后对同一个目标再合一次爪。若爪子还夹着东西，重复合爪/抬臂可能夹坏、
      堵转或甩飞，理想流程是「先张开爪子 → 再抓」。
      但动作库目前没有单独的「张开」动作，`put_down` 会把物体放到地上、位置变了，
      不能代替，所以先用 3 次上限保底；等 C 确认 226 条动作库里有 Open/Release 再补。
    """
    _run(fsm, GRASP_SEQ)


def replace(fsm, env):
    """S5：超时后微调再放。"""
    fsm.do("put_down")
    fsm.do("forward_1s")


def deliver_at_start(fsm, env):
    """S6→S7：有载先把回程样本B放下再对准；空载（低电提前返航）直接对准。

    这里必须看 fsm.loaded：低电返航时手上没有 B，旧版无条件 put_down +
    播报「B 已放到起点」是空放加谎报，评委一看就知道流程没走通。
    """
    if fsm.loaded:
        fsm.loaded = False
        _run(fsm, RETURN_SEQ)
        fsm.say("回程样本B已放到起点，准备对接充电")
    else:
        fsm.say("空载返航，直接对接充电坞")


def say_place_fail(fsm, env):
    fsm.say("样本A放置失败，请人工检查中转舱")


def reset_retry(fsm, env):
    """S1→S2：重试计数由引擎在跨状态时自动归零，这里只是占位，方便读表。"""
    return


ACTIONS = {
    name: obj
    for name, obj in list(globals().items())
    if callable(obj) and not name.startswith("_") and name not in {"GRASP_SEQ", "RETURN_SEQ"}
}
