# -*- coding: utf-8 -*-
"""S0~S9 状态机内核 —— 全项目的「逻辑层」。

铁律（写进报告、答辩必讲）：
1. 转移只写在 TABLE 里。业务代码、感知代码、动作代码都不许写 `state = ...`。
2. 一次 tick 只执行一条转移：优先级数字最小者优先，同优先级按 TABLE 书写顺序。
3. 每个状态独立计时（env.t）与独立重试计数（env.retry）；跨状态跳转时 retry 归零。
4. 状态机不读相机、不读 GPIO。所有输入都是 Env 快照，所以能离线造假事件测试。
5. prev_state 只记录「真正换状态」的来源；自环（重抓 / 重放 / 搜索）不改它。
   否则 S4 抓 B 超时重抓一次后 prev_state 变成 S4，GRASP_OK 会被误判成「去程抓 A」。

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
    Row(S0, "TAG", lambda e: e.tag == 0 and e.bat >= P.LOW_BAT_NO_GO, S1, "say_start", "识别到 ID0 且电量够 → 出坞（无人工按键）"),
    # ------------------------------------------------ S1 出坞
    Row(S1, "FALL", lambda e: e.fall, S9, "stop_fold", "出坞过程中摔倒"),
    Row(S1, "ESTOP", lambda e: e.estop, S9, "stop_fold", "出坞过程中急停 / 堵转"),
    Row(S1, "LINE_OK", lambda e: e.line_ok, S2, "reset_retry", "见到黑线，交给循迹"),
    Row(S1, "TIMEOUT", lambda e: e.retry >= RETRY_LIMIT[S1], S9, "say_out_fail", "扫 3 轮仍未见线 → 停机，防死循环"),
    Row(S1, "TIMEOUT", lambda e: e.t > TIMEOUT_S[S1], S1, "scan_once", "8s 未见线：原地左右各扫 30°，retry+1"),
    # ------------------------------------------------ S2 去程循迹
    Row(S2, "FALL", lambda e: e.fall, S9, "stop_fold", "循迹中摔倒"),
    Row(S2, "ESTOP", lambda e: e.estop, S9, "stop_fold", "循迹中急停 / 堵转"),
    Row(S2, "LOW_BAT", lambda e: e.bat < P.LOW_BAT_RETURN and not e.loaded, S6, "turn_back", "低电且未载样 → 提前返航；载样时不提前返航"),
    Row(S2, "TAG", lambda e: e.tag == 1 and e.dist <= P.TAG_STOP_DIST["ID1"] and not e.loaded, S4, "begin_grasp", "空爪且 ID1 进入 35cm → 抓 A（载样后不许再抓，否则原地无限重抓）"),
    Row(S2, "TAG", lambda e: e.tag == 2 and e.loaded and e.dist <= P.TAG_STOP_DIST["ID2"], S5, "begin_place", "抱 A 且 ID2 进入 30cm → 放 A（未载样忽略，太远不放置）"),
    Row(S2, "OBSTACLE", lambda e: e.obstacle and e.flags.get("detour", 0) >= RETRY_LIMIT[S3], S9, "say_cannot_detour", "绕行次数到顶仍受阻 → 停机（不许无限绕）"),
    Row(S2, "OBSTACLE", lambda e: e.obstacle, S3, "detour_3s", "绕行 3s，return_state = S2；累计绕行上限见 S3"),
    Row(S2, "LINE_LOST", lambda e: e.retry >= RETRY_LIMIT[S2], S9, "say_lost_line", "搜索 3 次仍丢线 → 停机"),
    Row(S2, "LINE_LOST", lambda e: e.line_age > P.LINE_LOST_CONFIRM_S and e.t > P.SEARCH_COOLDOWN_S, S2, "search_line", "原地搜索一次，retry+1"),
    Row(S2, "TIMEOUT", lambda e: e.t > TIMEOUT_S[S2], S9, "say_timeout", "单状态 120s 兜底"),
    # ------------------------------------------------ S3 避障绕行
    # 「绕不过」的守卫放在 S2/S6 进 S3 之前：detour_3s 一进 S3 就自增，
    # 若把守卫留在 S3 里，第二次绕行刚进门就会被自己 +1 的计数判死。
    Row(S3, "FALL", lambda e: e.fall, S9, "stop_fold", "绕行中摔倒，抢占最高优先级"),
    Row(S3, "ESTOP", lambda e: e.estop, S9, "stop_fold", "绕行中急停 / 堵转"),
    Row(S3, "TIMEOUT", lambda e: e.t >= P.DETOUR_S and e.prev_state == S6, S6, "resume_track", "绕完回返航状态 S6"),
    Row(S3, "TIMEOUT", lambda e: e.t >= P.DETOUR_S, S2, "resume_track", "绕完回去程 S2（兜底）"),
    # ------------------------------------------------ S4 抓取（去程抓A / 返程抓B）
    Row(S4, "FALL", lambda e: e.fall, S9, "stop_fold", "动作中摔倒：收臂、静止"),
    Row(S4, "ESTOP", lambda e: e.estop, S9, "stop_fold", "抓取中急停 / 堵转"),
    Row(S4, "GRASP_OK", lambda e: e.grasp_ok and e.prev_state == S5, S6, "say_grasp_ok", "返程抓B成功 → 抱B返航（prev_state 不被重抓自环污染）"),
    Row(S4, "GRASP_OK", lambda e: e.grasp_ok, S2, "say_grasp_ok", "去程抓A成功 → 继续去程"),
    Row(S4, "TIMEOUT", lambda e: e.retry >= RETRY_LIMIT[S4], S9, "say_grasp_fail", "重抓 3 次仍失败 → 停机，不许无限重试"),
    Row(S4, "TIMEOUT", lambda e: e.t > TIMEOUT_S[S4], S4, "regrasp", "20s 未确认：微调距离/角度后重抓，retry+1"),
    # ------------------------------------------------ S5 中转放置（放A → 换抓B）
    Row(S5, "FALL", lambda e: e.fall, S9, "stop_fold", "动作中摔倒"),
    Row(S5, "ESTOP", lambda e: e.estop, S9, "stop_fold", "放置中急停 / 堵转"),
    Row(S5, "PLACE_OK", lambda e: e.place_ok, S4, "place_a_then_grasp_b", "放A成功 → 清载荷、转向舱旁B、靠近并抓B"),
    Row(S5, "TIMEOUT", lambda e: e.retry >= RETRY_LIMIT[S5], S9, "say_place_fail", "放A 2 次失败 → 停机（不能带A去抓B）"),
    Row(S5, "TIMEOUT", lambda e: e.t > TIMEOUT_S[S5], S5, "replace", "10s 未成功：微调后重试，retry+1"),
    # ------------------------------------------------ S6 返航
    Row(S6, "FALL", lambda e: e.fall, S9, "stop_fold", "返航中摔倒"),
    Row(S6, "ESTOP", lambda e: e.estop, S9, "stop_fold", "返航中急停 / 堵转"),
    Row(S6, "TAG", lambda e: e.tag == 3 and not e.flags.get("gate_said"), S6, "say_gate", "返航门 ID3：只播报，不改载荷"),
    Row(S6, "TAG", lambda e: e.tag == 0 and e.dist <= P.TAG_STOP_DIST["ID0"], S7, "deliver_at_start", "到起点：有载放B、空载直接对准（不许空放/谎报）"),
    Row(S6, "OBSTACLE", lambda e: e.obstacle and e.flags.get("detour", 0) >= RETRY_LIMIT[S3], S9, "say_cannot_detour", "绕行次数到顶仍受阻 → 停机（不许无限绕）"),
    Row(S6, "OBSTACLE", lambda e: e.obstacle, S3, "detour_3s", "绕行 3s，return_state = S6；累计绕行上限见 S3"),
    Row(S6, "LINE_LOST", lambda e: e.retry >= RETRY_LIMIT[S6], S9, "say_lost_line", "搜索 3 次仍丢线 → 停机"),
    Row(S6, "LINE_LOST", lambda e: e.line_age > P.LINE_LOST_CONFIRM_S and e.t > P.SEARCH_COOLDOWN_S, S6, "search_line", "原地搜索一次，retry+1"),
    Row(S6, "TIMEOUT", lambda e: e.t > TIMEOUT_S[S6], S9, "say_timeout", "单状态 150s 兜底"),
    # ------------------------------------------------ S7 充电对接（B 已在进 S7 时放到起点）
    Row(S7, "FALL", lambda e: e.fall, S9, "stop_fold", "对接中摔倒"),
    Row(S7, "ESTOP", lambda e: e.estop, S9, "stop_fold", "对接中急停 / 堵转"),
    Row(S7, "DOCK_OK", lambda e: e.dock_ok, S8, "say_dock_ok", "有载时 B 已放到起点；充电信号 / 距离 ≤5cm → 对接成功"),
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

    def __init__(self, now: Callable[[], float] = time.monotonic, arm=None, actions=None):
        self.now = now
        self.arm = arm
        self.actions: Dict[str, Callable] = actions or ACTIONS

        self.state = S0
        self.prev_state = -1
        self.t_enter = now()
        self.retry = {s: 0 for s in ALL_STATES}
        self.flags: dict = {}
        self.loaded = False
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

        # 自环不算「换状态」：prev_state 保持进入本状态时的来源，供 S4 区分抓A/抓B、
        # S3 区分从去程还是返程绕行。自环只累加 retry，不污染来路。
        if nxt != src:
            self.prev_state = src
        self.state = nxt
        self.t_enter = self.now()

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
            "[{:7.2f}s] S{}({}) --{:<8}--> S{}({})  act={:<16} retry={}".format(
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

    def do(self, name: str, n: int = 1) -> None:
        """调用底层动作名（Aelos 主控板里的动作库）。"""
        if self.arm is not None:
            self.arm.do(name, n)
        else:
            print("    [动作] %s x%d" % (name, n))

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
