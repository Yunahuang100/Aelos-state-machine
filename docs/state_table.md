# 状态转移表（自动生成，勿手改）

> 由 `python tools/export_state_table.py` 从 `mission/fsm.py` 的 TABLE 导出。
> 报告里直接粘贴本文件内容；改了 TABLE 就重跑一次。

| 当前状态 | 优先级 | 条件 | 动作 | 下一状态 | 备注 |
|---|---|---|---|---|---|
| S0 待机/充电 | P0 | `e.fall` | stop_fold | S9 安全停机 | 自检失败 / 摔倒：直接停机 |
| S0 待机/充电 | P0 | `e.estop` | stop_fold | S9 安全停机 | 急停 / 堵转：直接停机 |
| S0 待机/充电 | P1 | `e.bat < LOW_BAT_NO_GO and not e.flags.get("lowbat_said")` | say_low_bat | S0 待机/充电 | 电量低于 30% 不出坞，只播报一次 |
| S0 待机/充电 | P3 | `e.tag == TAG_START_ID and e.bat >= LOW_BAT_NO_GO` | say_start | S1 出坞/抓A | 识别到起点码 5 且电量够 → 启动/出坞（无人工按键） |
| S1 出坞/抓A | P0 | `e.fall` | stop_fold | S9 安全停机 | 出坞抓 A 过程中摔倒 |
| S1 出坞/抓A | P0 | `e.estop` | stop_fold | S9 安全停机 | 出坞抓 A 过程中急停 / 堵转 |
| S1 出坞/抓A | P3 | `e.grasp_ok and not e.loaded` | say_grasp_ok_a | S2 去程导航 | 视觉双帧确认 A 已夹紧 → 去程导航，载样标志置位 |
| S1 出坞/抓A | P7 | `not e.loaded and e.retry < RETRY_LIMIT[S1]` | begin_grasp_a | S1 出坞/抓A | 每个 tick 执行一次 A 抓取尝试；(C 的靠近 A 序列在第一 tick 只执行一次) |
| S1 出坞/抓A | P6 | `e.retry >= RETRY_LIMIT[S1]` | say_grasp_fail | S9 安全停机 | A 抓取尝试 3 次仍失败 → 停机，不许无限重试 |
| S1 出坞/抓A | P6 | `e.t > TIMEOUT_S[S1]` | say_timeout | S9 安全停机 | 单状态 60s 兜底（含 A 抓取动作） |
| S2 去程导航 | P0 | `e.fall` | stop_fold | S9 安全停机 | 去程中摔倒 |
| S2 去程导航 | P0 | `e.estop` | stop_fold | S9 安全停机 | 去程中急停 / 堵转 |
| S2 去程导航 | P1 | `e.bat < LOW_BAT_RETURN and not e.loaded` | turn_back | S6 返航导航 | 低电且未载样 → 提前返航；抱 A 时不提前返航（与原规则保持一致） |
| S2 去程导航 | P3 | `e.tag == TAG_TRANSFER_ID and e.loaded and e.flags.get("out_sides", 0) >= 2 and e.dist <= TAG_STOP_DIST["ID1"]` | begin_place_a | S5 中转放置 | 两次侧移后抱 A 且中转码 1 进入停距 → 放 A |
| S2 去程导航 | P4 | `e.wall_near and e.loaded and e.flags.get("out_sides", 0) < 2` | begin_side_out | S3 侧移过弯 | E 向直行时前方黄墙进入近距 → 侧移过弯；两次侧移后不再触发 |
| S2 去程导航 | P7 | `e.loaded` | nav_forward_step | S2 去程导航 | 每个 tick 朝东走一步；墙/WALL/TAG 事件优先于 TICK |
| S2 去程导航 | P6 | `e.t > TIMEOUT_S[S2] or s2_wall_search_failed(e)` | say_s2_timeout | S9 安全停机 | 去程 120s 兜底；或墙前连续前进超过上限仍未看到墙（只在 out_sides=0/1 生效，过墙后与 S5 不触发） |
| S3 侧移过弯 | P0 | `e.fall` | stop_fold | S9 安全停机 | 侧移中摔倒，抢占最高优先级 |
| S3 侧移过弯 | P0 | `e.estop` | stop_fold | S9 安全停机 | 侧移中急停 / 堵转 |
| S3 侧移过弯 | P4 | `e.wall_lost` | end_side_out | S2 去程导航 | 近处这堵墙离开视野 → 恢复去程直行，记一次侧移完成 |
| S3 侧移过弯 | P6 | `e.retry >= RETRY_LIMIT[S3]` | say_side_fail | S9 安全停机 | 侧移 24 步仍未等到 WALL_LOST → 停机 |
| S3 侧移过弯 | P6 | `e.t > TIMEOUT_S[S3]` | say_timeout | S9 安全停机 | 侧移 120s 兜底（TICK 自环不重置计时） |
| S3 侧移过弯 | P7 | `not e.wall_lost and e.retry < RETRY_LIMIT[S3]` | side_shift_step | S3 侧移过弯 | 每个 tick 侧移一步；WALL_LOST 优先于 TICK |
| S4 抓取样本 | P0 | `e.fall` | stop_fold | S9 安全停机 | 抓 B 中摔倒：收臂、静止 |
| S4 抓取样本 | P0 | `e.estop` | stop_fold | S9 安全停机 | 抓 B 中急停 / 堵转 |
| S4 抓取样本 | P3 | `e.grasp_ok and e.prev_state == S5` | grasp_b_return | S6 返航导航 | 视觉双帧确认 B 已夹紧 → S6 先退到返程线，再用 1 号码 yaw 对准 |
| S4 抓取样本 | P6 | `e.retry >= RETRY_LIMIT[S4]` | say_grasp_fail | S9 安全停机 | 重抓 B 3 次仍失败 → 停机 |
| S4 抓取样本 | P6 | `e.t > TIMEOUT_S[S4]` | regrasp_b | S4 抓取样本 | 60s 未确认：重抓 B，retry+1 |
| S5 中转放置 | P0 | `e.fall` | stop_fold | S9 安全停机 | 放 A 中摔倒 |
| S5 中转放置 | P0 | `e.estop` | stop_fold | S9 安全停机 | 放 A 中急停 / 堵转 |
| S5 中转放置 | P3 | `e.place_ok` | turn_to_b_and_grasp | S4 抓取样本 | A 落点确认 → 清载荷、转向 B、靠近并抓 B |
| S5 中转放置 | P6 | `e.retry >= RETRY_LIMIT[S5]` | say_place_fail | S9 安全停机 | 放 A 2 次失败 → 停机（不能带 A 去抓 B） |
| S5 中转放置 | P6 | `e.t > TIMEOUT_S[S5]` | replace_a | S5 中转放置 | 25s 未成功：微调后重试，retry+1 |
| S6 返航导航 | P0 | `e.fall` | stop_fold | S9 安全停机 | 返航中摔倒 |
| S6 返航导航 | P0 | `e.estop` | stop_fold | S9 安全停机 | 返航中急停 / 堵转 |
| S6 返航导航 | P3 | `not e.flags.get("return_route_started") and e.heading_ok` | start_return_route | S6 返航导航 | 1号码 yaw 进入容差 → 开始返程路线 |
| S6 返航导航 | P3 | `e.flags.get("return_route_started") and e.tag == TAG_START_ID and e.dist <= TAG_STOP_DIST["ID5"]` | deliver_at_start | S7 充电对接 | 返程路线已开始且看到起点码 5 到停距 → 放 B、对接 |
| S6 返航导航 | P6 | `e.t > TIMEOUT_S[S6]` | say_timeout | S9 安全停机 | 返程准备/返程 180s 兜底 |
| S6 返航导航 | P7 | `not e.flags.get("return_route_started") and not e.heading_ok` | align_return_step | S6 返航导航 | 返程前每个 tick 用 1 号码 yaw 小步对准；对准后 HEADING_OK |
| S7 充电对接 | P0 | `e.fall` | stop_fold | S9 安全停机 | 对接中摔倒 |
| S7 充电对接 | P0 | `e.estop` | stop_fold | S9 安全停机 | 对接中急停 / 堵转 |
| S7 充电对接 | P3 | `e.dock_ok` | say_dock_ok | S8 任务结束 | 充电信号 / 对接到位 → 任务结束 |
| S7 充电对接 | P6 | `e.retry >= RETRY_LIMIT[S7]` | say_dock_fail | S9 安全停机 | 对准 3 次失败 → 人工介入 |
| S7 充电对接 | P6 | `e.t > TIMEOUT_S[S7]` | realign | S7 充电对接 | 30s 未对上：后退重新对准，retry+1 |
| S8 任务结束 | P0 | `e.reset` | reset_all | S0 待机/充电 | 唯一出口：人工复位 |
| S9 安全停机 | P0 | `e.reset` | reset_all | S0 待机/充电 | 人工复位 → 重新自检 |
| S9 安全停机 | P6 | `not e.flags.get("getup_tried") and e.t >= TIMEOUT_S[S9]` | try_get_up | S9 安全停机 | 原地等待 30s 后尝试起身一次 |
| S9 安全停机 | P6 | `e.flags.get("getup_tried") and not e.flags.get("still_said")` | stay_still | S9 安全停机 | 起不来就保持静止，等人工复位 |
