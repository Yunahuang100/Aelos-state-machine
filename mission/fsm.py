# -*- coding: utf-8 -*-
"""S0~S9 状态机内核 —— 全项目的「逻辑层」。

新方案：
    用 ArUco 码导航替代黑线循迹；全程朝东，②、④ 用侧移过弯；
    S1 启动后抓 A，S5 放 A，S4 抓 B，S6 返航。
    侧移不写死步数：S3 每个 tick 侧移一步，收到 WALL_LOST 才回 S2。

铁律（写进报告、答辩必讲）：
1. 转移只写在 TABLE 里。业务代码、感知代码、动作代码都不许写 `state = ...`。
2. 一次 tick 只执行一条转移：优先级数字最小者优先，同优先级按 TABLE 书写顺序。
3. 每个状态独立计时（env.t）与独立重试计数（env.retry）；跨状态跳转时 retry 归零。
4. 状态机不读相机、不读 GPIO。所有输入都是 Env 快照，所以能离线造假事件测试。
5. prev_state 只记录「真正换状态」的来源；自环不改它（S4 用它区分抓 B）。
6. TICK 自环不重置本状态计时器（否则连续直行/侧移时超时永远走不到）；
   普通重试自环仍然重置计时器，语义是「重新给这一轮超时」。

改完跑：
    python -m unittest discover -s tests -v
    python tools/check_table.py
"""

import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from config import params as P

from .actions import ACTIONS
from .state_defs import (
    ALL_STATES,
    MASK,
    NAME,
    PRIORITY,
    RETRY_LIMIT,
    S0,
    S1,
    S2,
    S3,
    S4,
    S5,
    S6,
    S7,
    S8,
    S9,
    TIMEOUT_S,
    Env,
    s2_wall_search_failed,
)


@dataclass(frozen=True)
class Row:
    """一条转移。报告里的表、代码里的表、答辩时嘴里的表，都是这一张。"""

    state: int
    event: str
    cond: Callable[[Env], bool]
    next: int
    action: str
    note: str


# =====================================================================
#  TABLE —— 唯一事实源
#  书写格式固定：Row(当前状态, "事件", lambda e: 条件, 下一状态, "动作名", "备注")
#  工具 tools/export_state_table.py 会按这个格式自动导出 Markdown 表给报告用。
# =====================================================================

TABLE: List[Row] = [
    # ------------------------------------------------ S0 待机 / 充电
    Row(S0, "FALL", lambda e: e.fall, S9, "stop_fold", "自检失败 / 摔倒：直接停机"),
    Row(S0, "ESTOP", lambda e: e.estop, S9, "stop_fold", "急停 / 堵转：直接停机"),
    Row(S0, "LOW_BAT", lambda e: e.bat < P.LOW_BAT_NO_GO and not e.flags.get("lowbat_said"), S0, "say_low_bat", "电量低于 30% 不出坞，只播报一次"),
    Row(S0, "TAG", lambda e: e.tag == P.TAG_START_ID and e.bat >= P.LOW_BAT_NO_GO, S1, "say_start", "识别到起点码 5 且电量够 → 启动/出坞（无人工按键）"),

    # ------------------------------------------------ S1 出坞 / 抓 A
    # 用户确认的顺序：在营内确认起点码 5 并启动，出舱后再抓 A。
    Row(S1, "FALL", lambda e: e.fall, S9, "stop_fold", "出坞抓 A 过程中摔倒"),
    Row(S1, "ESTOP", lambda e: e.estop, S9, "stop_fold", "出坞抓 A 过程中急停 / 堵转"),
    Row(S1, "GRASP_OK", lambda e: e.grasp_ok and not e.loaded, S2, "say_grasp_ok_a", "视觉双帧确认 A 已夹紧 → 去程导航，载样标志置位"),
    Row(S1, "TICK", lambda e: not e.loaded and e.retry < RETRY_LIMIT[S1], S1, "begin_grasp_a", "每个 tick 执行一次 A 抓取尝试；(C 的靠近 A 序列在第一 tick 只执行一次)"),
    Row(S1, "TIMEOUT", lambda e: e.retry >= RETRY_LIMIT[S1], S9, "say_grasp_fail", "A 抓取尝试 3 次仍失败 → 停机，不许无限重试"),
    Row(S1, "TIMEOUT", lambda e: e.t > TIMEOUT_S[S1], S9, "say_timeout", "单状态 60s 兜底（含 A 抓取动作）"),

    # ------------------------------------------------ S2 去程导航
    Row(S2, "FALL", lambda e: e.fall, S9, "stop_fold", "去程中摔倒"),
    Row(S2, "ESTOP", lambda e: e.estop, S9, "stop_fold", "去程中急停 / 堵转"),
    Row(S2, "LOW_BAT", lambda e: e.bat < P.LOW_BAT_RETURN and not e.loaded, S6, "turn_back", "低电且未载样 → 提前返航；抱 A 时不提前返航（与原规则保持一致）"),
    Row(S2, "TAG", lambda e: e.tag == P.TAG_TRANSFER_ID and e.loaded and e.flags.get("out_sides", 0) >= 2 and e.dist <= P.TAG_STOP_DIST["ID1"], S5, "begin_place_a", "两次侧移后抱 A 且中转码 1 进入停距 → 放 A"),
    Row(S2, "WALL_NEAR", lambda e: e.wall_near and e.loaded and e.flags.get("out_sides", 0) < 2, S3, "begin_side_out", "E 向直行时前方黄墙进入近距 → 侧移过弯；两次侧移后不再触发"),
    Row(S2, "TICK", lambda e: e.loaded, S2, "nav_forward_step", "每个 tick 朝东走一步；墙/WALL/TAG 事件优先于 TICK"),
    Row(S2, "TIMEOUT", lambda e: e.t > TIMEOUT_S[S2] or s2_wall_search_failed(e), S9, "say_s2_timeout", "去程 120s 兜底；或墙前连续前进超过上限仍未看到墙（只在 out_sides=0/1 生效，过墙后与 S5 不触发）"),

    # ------------------------------------------------ S3 侧移过弯
    # ② 北侧移：墙 1 从视野里消失；④ 南侧移：墙 2 从视野里消失。
    # 墙的 ratio/lower/bottom_touch 判据由 B 的 perception/wall.py 给出，TABLE 只认 WALL_LOST。
    Row(S3, "FALL", lambda e: e.fall, S9, "stop_fold", "侧移中摔倒，抢占最高优先级"),
    Row(S3, "ESTOP", lambda e: e.estop, S9, "stop_fold", "侧移中急停 / 堵转"),
    Row(S3, "WALL_LOST", lambda e: e.wall_lost, S2, "end_side_out", "近处这堵墙离开视野 → 恢复去程直行，记一次侧移完成"),
    Row(S3, "TIMEOUT", lambda e: e.retry >= RETRY_LIMIT[S3], S9, "say_side_fail", "侧移 24 步仍未等到 WALL_LOST → 停机"),
    Row(S3, "TIMEOUT", lambda e: e.t > TIMEOUT_S[S3], S9, "say_timeout", "侧移 120s 兜底（TICK 自环不重置计时）"),
    Row(S3, "TICK", lambda e: not e.wall_lost and e.retry < RETRY_LIMIT[S3], S3, "side_shift_step", "每个 tick 侧移一步；WALL_LOST 优先于 TICK"),

    # ------------------------------------------------ S4 抓 B（S5→S4 之后）
    Row(S4, "FALL", lambda e: e.fall, S9, "stop_fold", "抓 B 中摔倒：收臂、静止"),
    Row(S4, "ESTOP", lambda e: e.estop, S9, "stop_fold", "抓 B 中急停 / 堵转"),
    Row(S4, "GRASP_OK", lambda e: e.grasp_ok and e.prev_state == S5, S6, "grasp_b_return", "视觉双帧确认 B 已夹紧 → S6 先退到返程线，再用 1 号码 yaw 对准"),
    Row(S4, "TIMEOUT", lambda e: e.retry >= RETRY_LIMIT[S4], S9, "say_grasp_fail", "重抓 B 3 次仍失败 → 停机"),
    Row(S4, "TIMEOUT", lambda e: e.t > TIMEOUT_S[S4], S4, "regrasp_b", "60s 未确认：重抓 B，retry+1"),

    # ------------------------------------------------ S5 中转放置 A
    Row(S5, "FALL", lambda e: e.fall, S9, "stop_fold", "放 A 中摔倒"),
    Row(S5, "ESTOP", lambda e: e.estop, S9, "stop_fold", "放 A 中急停 / 堵转"),
    Row(S5, "PLACE_OK", lambda e: e.place_ok, S4, "turn_to_b_and_grasp", "A 落点确认 → 清载荷、转向 B、靠近并抓 B"),
    Row(S5, "TIMEOUT", lambda e: e.retry >= RETRY_LIMIT[S5], S9, "say_place_fail", "放 A 2 次失败 → 停机（不能带 A 去抓 B）"),
    Row(S5, "TIMEOUT", lambda e: e.t > TIMEOUT_S[S5], S5, "replace_a", "25s 未成功：微调后重试，retry+1"),

    # ------------------------------------------------ S6 返航
    # S4→S6 的动作只负责退到返程线；S6 内先用 1 号码 yaw 闭环对准朝西，
    # 对准后才执行 RETURN_ROUTE_SEQ；返程路线不再转弯。
    # 然后等回到起点、看到起点码 5 后放下 B 并对准充电坞。
    Row(S6, "FALL", lambda e: e.fall, S9, "stop_fold", "返航中摔倒"),
    Row(S6, "ESTOP", lambda e: e.estop, S9, "stop_fold", "返航中急停 / 堵转"),
    Row(S6, "HEADING_OK", lambda e: not e.flags.get("return_route_started") and e.heading_ok, S6, "start_return_route", "1号码 yaw 进入容差 → 开始返程路线"),
    Row(S6, "TAG", lambda e: e.flags.get("return_route_started") and e.tag == P.TAG_START_ID and e.dist <= P.TAG_STOP_DIST["ID5"], S7, "deliver_at_start", "返程路线已开始且看到起点码 5 到停距 → 放 B、对接"),
    Row(S6, "TIMEOUT", lambda e: e.t > TIMEOUT_S[S6], S9, "say_timeout", "返程准备/返程 180s 兜底"),
    Row(S6, "TICK", lambda e: not e.flags.get("return_route_started") and not e.heading_ok, S6, "align_return_step", "返程前每个 tick 用 1 号码 yaw 小步对准；对准后 HEADING_OK"),

    # ------------------------------------------------ S7 充电对接（B 已在进 S7 时放到起点）
    Row(S7, "FALL", lambda e: e.fall, S9, "stop_fold", "对接中摔倒"),
    Row(S7, "ESTOP", lambda e: e.estop, S9, "stop_fold", "对接中急停 / 堵转"),
    Row(S7, "DOCK_OK", lambda e: e.dock_ok, S8, "say_dock_ok", "充电信号 / 对接到位 → 任务结束"),
    Row(S7, "TIMEOUT", lambda e: e.retry >= RETRY_LIMIT[S7], S9, "say_dock_fail", "对准 3 次失败 → 人工介入"),
    Row(S7, "TIMEOUT", lambda e: e.t > TIMEOUT_S[S7], S7, "realign", "30s 未对上：后退重新对准，retry+1"),

    # ------------------------------------------------ S8 任务结束
    Row(S8, "RESET", lambda e: e.reset, S0, "reset_all", "唯一出口：人工复位"),

    # ------------------------------------------------ S9 安全停机
    Row(S9, "RESET", lambda e: e.reset, S0, "reset_all", "人工复位 → 重新自检"),
    Row(S9, "TIMEOUT", lambda e: not e.flags.get("getup_tried") and e.t >= TIMEOUT_S[S9], S9, "try_get_up", "原地等待 30s 后尝试起身一次"),
    Row(S9, "TIMEOUT", lambda e: e.flags.get("getup_tried") and not e.flags.get("still_said"), S9, "stay_still", "起不来就保持静止，等人工复位"),
]

ROW_INDEX = {id(row): i for i, row in enumerate(TABLE)}


class FSM:
    """状态机引擎。只做三件事：收集候选转移、按优先级选一条、执行并记账。"""

    def __init__(self, now: Callable[[], float] = time.monotonic, arm=None, actions=None,
                 initial_state: int = S0, initial_loaded: bool = False):
        self.now = now
        self.arm = arm
        self.actions: Dict[str, Callable] = actions or ACTIONS

        # 正常任务必须从 S0 开始；initial_state / initial_loaded 只给
        # main.py --after-a 等分段调试入口用，不是状态转移。
        if initial_state not in ALL_STATES:
            raise ValueError("未知初始状态：%r" % (initial_state,))
        self.state = initial_state
        self.prev_state = -1
        self.t_enter = now()
        self.retry = {s: 0 for s in ALL_STATES}
        self.flags: dict = {}
        self.loaded = bool(initial_loaded)
        self.history: List[dict] = []

    # ------------------------------------------------------------ 主循环

    def tick(self, env: Optional[Env] = None) -> Optional[Row]:
        """喂一个世界快照，最多执行一条转移。返回执行的转移（没转移就 None）。"""
        env = env or Env()

        # 引擎填写的字段，调用方不用管
        env.t = self.now() - self.t_enter
        env.retry = self.retry[self.state]
        env.prev_state = self.prev_state
        env.flags = self.flags
        env.loaded = self.loaded

        blocked = MASK.get(self.state, ())
        candidates = [
            row
            for row in TABLE
            if row.state == self.state and row.event not in blocked and row.cond(env)
        ]
        if not candidates:
            return None

        row = min(candidates, key=lambda r: (PRIORITY[r.event], ROW_INDEX[id(r)]))
        self._fire(row, env)
        return row

    # ------------------------------------------------------------ 内部

    def _fire(self, row: Row, env: Env) -> None:
        spent = env.t
        src = self.state
        nxt = row.next

        if nxt == src:
            self.retry[src] += 1
        else:
            self.retry[nxt] = 0

        # 自环不算「换状态」：prev_state 保持进入本状态时的来源。
        # TICK 是连续步进，不是重试：保留本状态的进入时间，状态超时才有机会生效。
        if nxt != src:
            self.prev_state = src
            self.t_enter = self.now()
        elif row.event != "TICK":
            self.t_enter = self.now()
        self.state = nxt

        record = {
            "t": round(spent, 2),
            "from": src,
            "to": nxt,
            "event": row.event,
            "action": row.action,
            "note": row.note,
        }
        self.history.append(record)
        print(
            "[{:7.2f}s] S{}({}) --{:<8}--> S{}({})  act={:<18} retry={}".format(
                record["t"],
                record["from"],
                NAME[record["from"]],
                row.event,
                nxt,
                NAME[nxt],
                row.action,
                self.retry[self.state],
            )
        )

        fn = self.actions.get(row.action)
        if fn is None:
            raise KeyError("动作 %r 没有实现，检查 mission/actions.py" % row.action)
        fn(self, env)

    # ------------------------------------------------------------ 供动作层调用

    def say(self, text: str) -> None:
        """语音播报。关键任务点必须播报（题目硬指标）。"""
        if self.arm is not None:
            self.arm.say(text)
        else:
            print("    [播报] %s" % text)

    def do(self, name: str, n: int = 1) -> Optional[bool]:
        """调用底层动作名（Aelos 主控板里的动作库）。返回 True/False/None（None 表示无执行器）。"""
        if self.arm is not None:
            return self.arm.do(name, n)
        print("    [动作] %s x%d" % (name, n))
        return None

    def on_reset(self) -> None:
        """人工复位时清标记与载荷。注意：状态由 TABLE 改，这里不许碰 self.state。"""
        self.flags.clear()
        self.loaded = False
        self.retry = {s: 0 for s in ALL_STATES}

    # ------------------------------------------------------------ 调试

    @property
    def state_name(self) -> str:
        return NAME[self.state]

    def transitions(self) -> List[tuple]:
        """只保留真正换了状态的记录，测试里用它断言链路。"""
        return [(h["from"], h["to"]) for h in self.history if h["from"] != h["to"]]
