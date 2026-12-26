# -*- coding: utf-8 -*-
"""语义动作实现：每个动作名对应 TABLE 里的一格 act。

新方案（码导航 + 全程朝东 + ②④侧移 + 摆 A 取 B）：
· S1 启动后出舱抓 A；S2 每个 tick 向东走一步；S3 每个 tick 侧移一步；
· S5 放 A；S4 抓 B；S6 返航（C 的掉头/返程侧移序列）。

约定：
· 参数固定 (fsm, env)，返回值忽略。
· 这里**不许改 fsm.state**（改了就是 if-else 面条，答辩必挂）。
· 只许改 fsm.flags / fsm.loaded 这两个「状态机自己的记分牌」。
· 每个函数都要能在没有机器人时跑（arm 为 None 时只打印），否则没法离线测试。
· C 还没标定完的动作序列放在 arm/grasp.py 的 *_SEQ_* 占位；缺数据时只打印 TODO，不编造。
"""

from arm.grasp import (
    A_APPROACH_SEQ,
    B_APPROACH_SEQ,
    GRASP_SEQ,
    PLACE_SEQ,
    RETURN_PREP_SEQ,
    RETURN_ROUTE_SEQ,
    RETURN_SEQ,
)

from config import params as P


# ---------------------------------------------------------------- 通用小工具


def _run(fsm, seq):
    ok = True
    for name in seq:
        if fsm.do(name) is False:
            ok = False
    return ok


def _run_optional(fsm, seq, label):
    """C 的序列没填时明确打印 TODO，而不是假装做了动作。"""
    if not seq:
        print("    [TODO-C] %s 动作序列尚未标定（arm/grasp.py）" % label)
        return False
    return _run(fsm, seq)


# ---------------------------------------------------------------- 播报


def say_start(fsm, env):
    """S0→S1：题目要求「无人工按键」自主启动，这一句是评分点。"""
    fsm.say("月面物资转运任务开始，正在出坞抓取样本A")


def say_low_bat(fsm, env):
    fsm.flags["lowbat_said"] = True
    fsm.say("电量过低，保持在充电坞")


def say_grasp_ok_a(fsm, env):
    fsm.loaded = True
    fsm.say("样本A抓取成功，开始码导航")


def say_dock_ok(fsm, env):
    fsm.say("对接成功，进入充电待命")


# ---------------------------------------------------------------- 故障播报（进 S9 前）


def say_timeout(fsm, env):
    fsm.say("任务超时，已安全停机")


def say_s2_timeout(fsm, env):
    """S2 超时或墙前长时间没看到墙：区分提示，最终都进入 S9。"""
    from .state_defs import s2_wall_search_failed
    if s2_wall_search_failed(env):
        fsm.say("墙前连续前进仍未找到前方黄墙，安全停机")
    else:
        fsm.say("任务超时，已安全停机")


def say_grasp_fail(fsm, env):
    fsm.say("抓取失败，请人工检查样本")


def say_place_fail(fsm, env):
    fsm.say("样本A放置失败，请人工检查中转区")


def say_side_fail(fsm, env):
    fsm.say("侧移长时间未见到墙消失，已安全停机")


def say_dock_fail(fsm, env):
    fsm.say("充电对接失败，请人工介入")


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


# ---------------------------------------------------------------- S1 出坞后抓 A


def begin_grasp_a(fsm, env):
    """S1 的 TICK：第一次先执行 C 的出舱/靠近 A 序列，然后每次尝试抓取。

    用户确认的顺序是「营内确认起点码 5 并启动，出舱后再抓 A」；
    因此 A 抓取放在 S1，不在 S0 里。靠近 A 只做一次，抓取失败重试时只重复合爪/抬臂。
    """
    if not fsm.flags.get("a_approach_done"):
        _run_optional(fsm, A_APPROACH_SEQ, "出舱到A前")
        fsm.flags["a_approach_done"] = True
    _run(fsm, GRASP_SEQ)


# ---------------------------------------------------------------- S2 去程导航


def nav_forward_step(fsm, env):
    """S2 的 TICK：朝东走一步。抱 A 时用带箱动作，空载用空载动作。"""
    action = "box_forward_1s" if fsm.loaded else "forward_1s"
    fsm.do(action)


def begin_side_out(fsm, env):
    """S2→S3：记录第几次侧移和方向。② 北移=左，④ 南移=右。"""
    index = fsm.flags.get("out_sides", 0)
    fsm.flags["side_dir"] = "left" if index == 0 else "right"
    fsm.flags["side_index"] = index


def side_shift_step(fsm, env):
    """S3 的 TICK：侧移一步；方向和是否带箱由 flags/loaded 决定。"""
    direction = fsm.flags.get("side_dir", "left")
    if fsm.loaded:
        action = "box_side_left" if direction == "left" else "box_side_right"
    else:
        action = "side_left" if direction == "left" else "side_right"
    fsm.do(action)


def end_side_out(fsm, env):
    """S3→S2：墙离开视野，记一次侧移完成。"""
    fsm.flags["out_sides"] = fsm.flags.get("out_sides", 0) + 1


# ---------------------------------------------------------------- S5 放 A / S4 抓 B


def begin_place_a(fsm, env):
    """S2→S5：进入放置状态就执行第一次放置（不能等 25s 超时后才动作）。

    调试模式 stop_at_transfer 下只进入 S5、不执行 PLACE_SEQ，
    由 main.py 立刻停下交给人工接管；正常任务不设置该标记。
    """
    if fsm.flags.get("stop_at_transfer"):
        print("    [调试] 已到中转区，停在该位置等待人工接管（不执行放 A）")
        return
    _run(fsm, PLACE_SEQ)


def turn_to_b_and_grasp(fsm, env):
    """S5→S4：A 已放稳，清载荷 → 转向/靠近 B → 抓 B。

    B 在新场地的 A 放点正北；具体转向动作、角度、靠近距离由 C 的 B_APPROACH_SEQ 标定。
    """
    fsm.loaded = False
    fsm.say("样本A已放入中转区，转向旁边的样本B")
    _run_optional(fsm, B_APPROACH_SEQ, "转向/靠近B")
    _run(fsm, GRASP_SEQ)


def regrasp_b(fsm, env):
    """S4 超时重抓 B；此时已经在 B 前，只重复抓取序列。"""
    _run(fsm, GRASP_SEQ)


def grasp_b_return(fsm, env):
    """S4→S6：B 已夹紧 → 记录载荷 → 后退到返程线，先不转向、不跑返程。"""
    fsm.loaded = True
    fsm.say("样本B抓取成功，准备返程")
    _run_optional(fsm, RETURN_PREP_SEQ, "抓B后后退到返程线")


def align_return_step(fsm, env):
    """S6 TICK：用 main 填好的 1 号码 yaw 误差做一步小步转向。

    `heading_error` 正数表示目标 yaw 大于当前 yaw；具体左右方向由 B 实测的
    `TURN_LEFT_INCREASES_YAW` 决定。看不到 1 号码（heading_ok=False 且误差为 0）
    或误差已进入容差时，本步不动，交给 S6 超时/HEADING_OK 处理。
    """
    err = env.heading_error
    if env.heading_ok or err == 0.0:
        return
    if P.TURN_LEFT_INCREASES_YAW is None:
        print("    [TODO-B] TURN_LEFT_INCREASES_YAW 尚未标定，无法选择转向方向")
        return

    if err > 0:
        action = "box_turn_left_small" if P.TURN_LEFT_INCREASES_YAW else "box_turn_right_small"
    else:
        action = "box_turn_right_small" if P.TURN_LEFT_INCREASES_YAW else "box_turn_left_small"
    fsm.do(action)


def start_return_route(fsm, env):
    """S6 HEADING_OK：yaw 对准完成，开始执行不含转弯的返程路线。"""
    fsm.flags["return_route_started"] = True
    fsm.say("返程航向已对准，开始返回基地")
    _run_optional(fsm, RETURN_ROUTE_SEQ, "返程直行+反向侧移")


def replace_a(fsm, env):
    """S5 超时重试：重新微调后放置这一次的 A。C 的落点确认规则接入后调整。"""
    fsm.do("put_down")
    fsm.do("forward_1s")


# ---------------------------------------------------------------- S6 / S7


def turn_back(fsm, env):
    """S2 低电且未载样时提前返航。

    当前分支在新流程中不可达（S1 起已抱 A），保留给后续低电策略。
    它没有经过 S6 的 1 号码 yaw 对准，因此不能当正常返程验证。
    """
    fsm.say("电量不足，提前返航")
    _run_optional(fsm, RETURN_PREP_SEQ, "提前返航后退")
    _run_optional(fsm, RETURN_ROUTE_SEQ, "提前返航路线")
    # 该分支不可达；设置标记仅防止 S6 在异常测试中重复跑返程路线。
    fsm.flags["return_route_started"] = True


def deliver_at_start(fsm, env):
    """S6→S7：有载先把回程样本B放下再对准；空载直接对准。

    必须看 fsm.loaded：不能空放，也不能播报「B 已放到起点」。
    """
    if fsm.loaded:
        fsm.loaded = False
        _run(fsm, RETURN_SEQ)
        fsm.say("回程样本B已放到起点，准备对接充电")
    else:
        fsm.say("空载返航，直接对接充电坞")


def realign(fsm, env):
    """S7：后退一点重新对准，靠视觉闭环收敛。"""
    fsm.do("back_1s")


ACTIONS = {
    name: obj
    for name, obj in list(globals().items())
    if callable(obj) and not name.startswith("_") and name not in {"GRASP_SEQ", "RETURN_SEQ"}
}
