# 状态转移表（自动生成，勿手改）

> 由 `python tools/export_state_table.py` 从 `mission/fsm.py` 的 TABLE 导出。
> 报告里直接粘贴本文件内容；改了 TABLE 就重跑一次。

| 当前状态 | 优先级 | 条件 | 动作 | 下一状态 | 备注 |
|---|---|---|---|---|---|
| S0 待机/充电 | P0 | `e.fall` | stop_fold | S9 安全停机 | 自检失败 / 摔倒：直接停机 |
| S0 待机/充电 | P0 | `e.estop` | stop_fold | S9 安全停机 | 急停 / 堵转：直接停机 |
| S0 待机/充电 | P1 | `e.bat < LOW_BAT_NO_GO and not e.flags.get("lowbat_said")` | say_low_bat | S0 待机/充电 | 电量低于 30% 不出坞，只播报一次 |
| S0 待机/充电 | P3 | `e.tag == 0 and e.bat >= LOW_BAT_NO_GO` | say_start | S1 出坞 | 识别到 ID0 且电量够 → 出坞（无人工按键） |
| S1 出坞 | P0 | `e.fall` | stop_fold | S9 安全停机 | 出坞过程中摔倒 |
| S1 出坞 | P0 | `e.estop` | stop_fold | S9 安全停机 | 出坞过程中急停 / 堵转 |
| S1 出坞 | P5 | `e.line_ok` | reset_retry | S2 去程循迹 | 见到黑线，交给循迹 |
| S1 出坞 | P6 | `e.retry >= RETRY_LIMIT[S1]` | say_out_fail | S9 安全停机 | 扫 3 轮仍未见线 → 停机，防死循环 |
| S1 出坞 | P6 | `e.t > TIMEOUT_S[S1]` | scan_once | S1 出坞 | 8s 未见线：原地左右各扫 30°，retry+1 |
| S2 去程循迹 | P0 | `e.fall` | stop_fold | S9 安全停机 | 循迹中摔倒 |
| S2 去程循迹 | P0 | `e.estop` | stop_fold | S9 安全停机 | 循迹中急停 / 堵转 |
| S2 去程循迹 | P1 | `e.bat < LOW_BAT_RETURN and not e.loaded` | turn_back | S6 返航循迹 | 低电且未载样 → 提前返航；载样时不提前返航 |
| S2 去程循迹 | P3 | `e.tag == 1 and e.dist <= TAG_STOP_DIST["ID1"] and not e.loaded` | begin_grasp | S4 抓取样本 | 空爪且 ID1 进入 35cm → 抓 A（载样后不许再抓，否则原地无限重抓） |
| S2 去程循迹 | P3 | `e.tag == 2 and e.loaded and e.dist <= TAG_STOP_DIST["ID2"]` | begin_place | S5 中转放置 | 抱 A 且 ID2 进入 30cm → 放 A（未载样忽略，太远不放置） |
| S2 去程循迹 | P4 | `e.obstacle and e.flags.get("detour", 0) >= RETRY_LIMIT[S3]` | say_cannot_detour | S9 安全停机 | 绕行次数到顶仍受阻 → 停机（不许无限绕） |
| S2 去程循迹 | P4 | `e.obstacle` | detour_3s | S3 避障绕行 | 绕行 3s，return_state = S2；累计绕行上限见 S3 |
| S2 去程循迹 | P5 | `e.retry >= RETRY_LIMIT[S2]` | say_lost_line | S9 安全停机 | 搜索 3 次仍丢线 → 停机 |
| S2 去程循迹 | P5 | `e.line_age > LINE_LOST_CONFIRM_S and e.t > SEARCH_COOLDOWN_S` | search_line | S2 去程循迹 | 原地搜索一次，retry+1 |
| S2 去程循迹 | P6 | `e.t > TIMEOUT_S[S2]` | say_timeout | S9 安全停机 | 单状态 120s 兜底 |
| S3 避障绕行 | P0 | `e.fall` | stop_fold | S9 安全停机 | 绕行中摔倒，抢占最高优先级 |
| S3 避障绕行 | P0 | `e.estop` | stop_fold | S9 安全停机 | 绕行中急停 / 堵转 |
| S3 避障绕行 | P6 | `e.t >= DETOUR_S and e.prev_state == S6` | resume_track | S6 返航循迹 | 绕完回返航状态 S6 |
| S3 避障绕行 | P6 | `e.t >= DETOUR_S` | resume_track | S2 去程循迹 | 绕完回去程 S2（兜底） |
| S4 抓取样本 | P0 | `e.fall` | stop_fold | S9 安全停机 | 动作中摔倒：收臂、静止 |
| S4 抓取样本 | P0 | `e.estop` | stop_fold | S9 安全停机 | 抓取中急停 / 堵转 |
| S4 抓取样本 | P3 | `e.grasp_ok and e.prev_state == S5` | say_grasp_ok | S6 返航循迹 | 返程抓B成功 → 抱B返航（prev_state 不被重抓自环污染） |
| S4 抓取样本 | P3 | `e.grasp_ok` | say_grasp_ok | S2 去程循迹 | 去程抓A成功 → 继续去程 |
| S4 抓取样本 | P6 | `e.retry >= RETRY_LIMIT[S4]` | say_grasp_fail | S9 安全停机 | 重抓 3 次仍失败 → 停机，不许无限重试 |
| S4 抓取样本 | P6 | `e.t > TIMEOUT_S[S4]` | regrasp | S4 抓取样本 | 20s 未确认：微调距离/角度后重抓，retry+1 |
| S5 中转放置 | P0 | `e.fall` | stop_fold | S9 安全停机 | 动作中摔倒 |
| S5 中转放置 | P0 | `e.estop` | stop_fold | S9 安全停机 | 放置中急停 / 堵转 |
| S5 中转放置 | P3 | `e.place_ok` | place_a_then_grasp_b | S4 抓取样本 | 放A成功 → 清载荷、转向舱旁B、靠近并抓B |
| S5 中转放置 | P6 | `e.retry >= RETRY_LIMIT[S5]` | say_place_fail | S9 安全停机 | 放A 2 次失败 → 停机（不能带A去抓B） |
| S5 中转放置 | P6 | `e.t > TIMEOUT_S[S5]` | replace | S5 中转放置 | 10s 未成功：微调后重试，retry+1 |
| S6 返航循迹 | P0 | `e.fall` | stop_fold | S9 安全停机 | 返航中摔倒 |
| S6 返航循迹 | P0 | `e.estop` | stop_fold | S9 安全停机 | 返航中急停 / 堵转 |
| S6 返航循迹 | P3 | `e.tag == 3 and not e.flags.get("gate_said")` | say_gate | S6 返航循迹 | 返航门 ID3：只播报，不改载荷 |
| S6 返航循迹 | P3 | `e.tag == 0 and e.dist <= TAG_STOP_DIST["ID0"]` | deliver_at_start | S7 充电对接 | 到起点：有载放B、空载直接对准（不许空放/谎报） |
| S6 返航循迹 | P4 | `e.obstacle and e.flags.get("detour", 0) >= RETRY_LIMIT[S3]` | say_cannot_detour | S9 安全停机 | 绕行次数到顶仍受阻 → 停机（不许无限绕） |
| S6 返航循迹 | P4 | `e.obstacle` | detour_3s | S3 避障绕行 | 绕行 3s，return_state = S6；累计绕行上限见 S3 |
| S6 返航循迹 | P5 | `e.retry >= RETRY_LIMIT[S6]` | say_lost_line | S9 安全停机 | 搜索 3 次仍丢线 → 停机 |
| S6 返航循迹 | P5 | `e.line_age > LINE_LOST_CONFIRM_S and e.t > SEARCH_COOLDOWN_S` | search_line | S6 返航循迹 | 原地搜索一次，retry+1 |
| S6 返航循迹 | P6 | `e.t > TIMEOUT_S[S6]` | say_timeout | S9 安全停机 | 单状态 150s 兜底 |
| S7 充电对接 | P0 | `e.fall` | stop_fold | S9 安全停机 | 对接中摔倒 |
| S7 充电对接 | P0 | `e.estop` | stop_fold | S9 安全停机 | 对接中急停 / 堵转 |
| S7 充电对接 | P3 | `e.dock_ok` | say_dock_ok | S8 任务结束 | 有载时 B 已放到起点；充电信号 / 距离 ≤5cm → 对接成功 |
| S7 充电对接 | P6 | `e.retry >= RETRY_LIMIT[S7]` | say_dock_fail | S9 安全停机 | 对准 3 次失败 → 人工介入 |
| S7 充电对接 | P6 | `e.t > TIMEOUT_S[S7]` | realign | S7 充电对接 | 30s 未对上：后退重新对准，retry+1 |
| S8 任务结束 | P0 | `e.reset` | reset_all | S0 待机/充电 | 唯一出口：人工复位 |
| S9 安全停机 | P0 | `e.reset` | reset_all | S0 待机/充电 | 人工复位 → 重新自检 |
| S9 安全停机 | P6 | `not e.flags.get("getup_tried") and e.t >= TIMEOUT_S[S9]` | try_get_up | S9 安全停机 | 原地等待 30s 后尝试起身一次 |
| S9 安全停机 | P6 | `e.flags.get("getup_tried") and not e.flags.get("still_said")` | stay_still | S9 安全停机 | 起不来就保持静止，等人工复位 |
