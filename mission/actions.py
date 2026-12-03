# -*- coding: utf-8 -*-
"""语义动作实现：每个动作名对应 TABLE 里的一格 act。

约定：
· 参数固定 (fsm, env)，返回值忽略。
· 这里**不许改 fsm.state**（改了就是 if-else 面条，答辩必挂）。
· 只许改 fsm.flags / fsm.loaded 这两个「状态机自己的记分牌」。
· 每个函数都要能在没有机器人时跑（arm 为 None 时只打印），否则没法离线测试。
"""

from arm.grasp import GRASP_SEQ, UNLOAD_SEQ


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
    fsm.say("样本抓取成功")


def say_place_ok(fsm, env):
    fsm.loaded = False
    fsm.say("样本已放入中转舱")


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
    """S2 低电提前返航：原地掉头。"""
    fsm.say("电量不足，提前返航")
    # TODO(动作库)：换成实测的 180° 掉头序列


def stop_and_align(fsm, env):
    """到达目标码后停车对准。停车＝不再发步态动作，不要用 sleep 硬等。"""
    return


def realign(fsm, env):
    """S7：后退一点重新对准，靠视觉闭环收敛，不靠固定步数。"""
    fsm.do("back_1s")


# ---------------------------------------------------------------- 抓取 / 放置


def regrasp(fsm, env):
    """S4：超时后微调再抓。retry 上限由 TABLE 管，这里不做循环。"""
    _run(fsm, GRASP_SEQ)


def replace(fsm, env):
    """S5：超时后微调再放。"""
    fsm.do("put_down")
    fsm.do("forward_1s")


def emergency_unload(fsm, env):
    """S5 失败 → S7 前，或 S7 载样低电时：先卸样，别拖着盒子对桩。"""
    fsm.flags["unload_said"] = True
    fsm.loaded = False
    _run(fsm, UNLOAD_SEQ)
    fsm.say("应急卸样完成")


def reset_retry(fsm, env):
    """S1→S2：重试计数由引擎在跨状态时自动归零，这里只是占位，方便读表。"""
    return


ACTIONS = {
    name: obj
    for name, obj in list(globals().items())
    if callable(obj) and not name.startswith("_") and name not in {"GRASP_SEQ", "UNLOAD_SEQ"}
}
