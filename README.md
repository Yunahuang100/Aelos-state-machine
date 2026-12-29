# Aelos-S 月面物资转运 · 状态机

2026 年电信机器人实验室算法考核。三人一组，交付**状态机代码 + README + GitHub 提交记录 + AI 对话记录 + 报告 + 现场演示**。

## 小组成员

| 成员 | 分工 | GitHub |
|---|---|---|
| 黄优（A） | 状态机与系统集成、仓库管理 | `Yunahuang100` |
| 单兰俊秋（B） | 视觉感知与场地标定 | `flyfish-byte` |
| 王俊杰（C） | 动作执行、真机联调与交付 | `koujiang` |

> 评分结构：状态图 30 + 转移条件 20 + 计时重试异常 10 + 代码 20 + 报告与协作 20。

## 当前方案（2026-12-21）

**码导航 + 全程朝东 + ②④侧移过弯 + 摆 A 取 B。不再使用黑线循迹。**

```text
S0 识别起点码 5、启动 → S1 出舱抓 A → S2 去程（直行 + 看墙）
                   ↕ WALL_NEAR / WALL_LOST
                  S3 侧移过弯
S2 看到中转码 1 → S5 放 A → S4 抓 B → S6 先对准返程朝向，再返航 → S7 对接 → S8
异常/急停/摔倒 → S9
```

- 去程和侧移过程中机器人始终朝东；A 在基地，B 在中转区。
- 只使用两个码：**ID5（起点/返程基地）**、**ID1（中转区）**；2026-12-21 定稿。
- **S1 抓 A 的顺序**：在营内确认起点码 5 并启动，出舱后再抓 A。
- **S2/S3 不写死侧移步数**：S2 每个 `TICK` 向东走一步；`WALL_NEAR` 进入 S3，S3 每个 `TICK` 侧移一步，`WALL_LOST` 回 S2。
- **S4 抓 B、S5 放 A**：S2 看到中转码 1 后先放 A，再转向 B 抓取。
- **S6 返航**：抓完 B 先由 C 的 `RETURN_PREP_SEQ` 退到返程线；S6 用 1 号码 yaw 小步对准朝西，对准后才执行不含转弯的 `RETURN_ROUTE_SEQ`，等起点码 5，放 B、对接。
- S6 的 1 号码目标 yaw、转向符号和容差都在 `config/params.py`，标定完成前（`RETURN_ALIGN_CALIBRATED=False`）`main.py` 拒绝启动真机。
- S3 仍承担新方案里的“绕墙”职责；旧的障碍绕行/丢线搜索状态已被替换。

## 30 秒上手（不需要机器人）

```bash
python main.py --demo     # 跑一遍完整的假任务：S0 → S8，打印每一次转移
python main.py --check    # 转移表自检：孤立状态 / 非法出口 / 被屏蔽却写了行 / 安全转移漏覆盖……
python main.py --table    # 从代码导出报告用的转移表到 docs/state_table.md
python -m unittest discover -s tests -v   # 90 个离线用例
```

新方案状态机逻辑（事件、优先级、转移表、TICK 超时、侧移重试）已经可以在电脑上验证。
**完整真机主循环仍被缺项保护拦住**：C 的 `RETURN_ROUTE_SEQ` 还没有回填，S6 的 1 号码 yaw
标定也未完成；B 的墙感知和部分感知/测试脚本已提交。`main.py` 会列出缺失项并拒绝启动，
避免用未标定动作指挥真机。

### 分段调试：抓 A 后走到中转区

只验证 S1 抓 A 到 S5 中转区，不要求返程代码：

```bash
python3 main.py --to-transfer
```

新机器人（自定义 g1bao 动作库，动作名与旧机器人不同）：

```bash
AELOS_ACTION_PROFILE=g1bao python3 main.py --to-transfer
```

需要航向保持时，独立加开关（默认关闭）：

```bash
AELOS_ACTION_PROFILE=g1bao python3 main.py --to-transfer --heading-hold
# 或
AELOS_ACTION_PROFILE=g1bao AELOS_HEADING_HOLD=1 python3 main.py --to-transfer
```

- 默认 `standard` 保持旧机器人的标准动作名不变；
- `g1bao` 档位把空载前进、抱箱前进/侧移、抓方块动作映射到新机器人的自定义动作名；
- 新机器人使用该档位时，抓方块走完整 `grab_box` 动作，不再叠加标准 `lift`/`lift_up`；
- 磁力计航向保持由独立开关控制，不再绑定 `g1bao`：默认关闭；`--heading-hold` 或 `AELOS_HEADING_HOLD=1` 启用。启用后进入 S2 时把当前航向锁定为朝东目标，纠偏动作不增加 S2 的前进 retry。当前 m111/m311 等小转向动作连续执行不累积，航向闭环尚未验证通过；10°/3° 阈值也偏理想，后续需要先解决稳定转向动作或更直的前进动作，再改成宽松的航向走廊控制。

- 从 S1 开始，机器人应在起点、朝东，A 在抓取位置前；
- 先执行一次 A 靠近/抓取，动作完成后由人检查 A 是否夹紧；
- 终端按 Enter 确认后继续；输入 `n` 回车会重试抓取；
- 确认后进入 S2，走到 1 号码停距内进入 S5；
- 到 S5 只停住，不执行放 A，也不进入返程；
- 这个模式不依赖 B 的自动抓取确认，确认来自人工；完整任务仍需接入视觉 `GRASP_OK`。

### 分段调试：假定已经抓取 A，走到中转区

只验证去程 S2/S3 到 1 号码，不需要先完成抓 A、放 A 或返程：

```bash
# 机器人需在起点、朝东，A 已夹紧；运行中按提示确认后再开始
python3 main.py --after-a

# 需要磁力计航向保持时：
python3 main.py --after-a --heading-hold
```

- 状态机直接从 S2 开始，`loaded=True`；
- 使用 B 的头部相机墙判据，阈值按抱箱姿势和阶段切换；`standard` 档位仍是墙1前 near 0.30、墙2前 near 0.20（临时）、第 1 次 lost 0.18、第 2 次 lost 0.13；`g1bao` 档位使用新机器人临时值：墙1/墙2 near 0.30、lost 0.25、确认 2 帧；
- 到 1 号码停距内进入 S5，但**不执行放 A**，脚本立即结束，由人工接管；
- 该模式跳过 S0/S1，不走起点码 5 和抓 A 流程；只用于去程分段调试。

### 上位机网页看板（可离线）

电脑上运行 Python 上位机，浏览器打开 `http://127.0.0.1:8000`：

```bash
# 1. Mock：没有机器人也能看完整界面
python host/web_dashboard.py --source mock

# 2. Replay：回放机器人录下来的 JSONL（仓库带一份示例）
python host/web_dashboard.py --source replay --replay-file host/sample_after_a.jsonl

# 3. Live：机器人先开状态服务，再在电脑上连接
# 机器人端：
python3 main.py --after-a --host-link --telemetry-log logs/after_a.jsonl
# 电脑端：
python host/web_dashboard.py --source live --robot 机器人IP --robot-port 8765
```

- 机器人端用 `bridge/host_link.py` 在 TCP 8765 上发 JSON 状态快照；
- PC 上位机有 Mock / Replay / Live 三种数据源，浏览器看到的是真实 FSM/Env/感知数据；
- 看板显示状态、墙 `full`、AR 码、最近事件和估算路线位置；
- Live 模式可发暂停 / 继续 / 急停；Mock/Replay 模式控制按钮禁用；
- 位置只是 `mission/pose.py` 的粗略估算，不是真实定位；
- JSONL 日志用 `--telemetry-log` 生成，可离线回放。

## 目录

```text
aelos-moon-fsm/
├── main.py                 入口：--demo / --check / --table / --after-a / --to-transfer / 真机主循环（有缺项保护）
├── mission/
│   ├── state_defs.py       ★ 定义层：状态 / 事件 / 优先级 / 屏蔽矩阵 / 超时 / Env
│   ├── fsm.py              ★ 逻辑层：TABLE 唯一事实源 + 引擎（一次 tick 只走一条）
│   ├── actions.py          封装层：语义动作（nav_forward_step / side_shift_step / begin_grasp_a …）
│   ├── pose.py             看板用估算位置（状态 + 步幅，不是真实定位）
│   └── sim.py              假世界 + 脚本（全链路 / 抓 A 重试 / 侧移重试 / 摔倒）
├── bridge/
│   ├── host_link.py        机器人端 TCP 8765 状态服务 + JSONL 日志
│   ├── telemetry.py        状态机快照 → 上位机 JSON
│   └── speech.py           语音播报
├── host/
│   ├── web_dashboard.py    PC 上位机：本地 HTTP + Mock/Replay/Live 数据源
│   ├── mock_data.py        Mock 序列
│   ├── index.html          浏览器看板
│   └── sample_after_a.jsonl 回放示例
├── perception/
│   ├── line.py             旧版循迹，未接入新状态机（保留历史代码）
│   └── markers.py          AR Tag：ID / 距离 / 偏角 + 连续帧确认
├── arm/
│   ├── __init__.py         DryRunArm（只打印）
│   ├── ros_arm.py          RosArm：语义名→底层动作名，service 返回值检查
│   └── grasp.py            动作表、实测耗时、C 的 *_SEQ_* 占位序列
├── config/params.py        ★ 现场标定参数
├── tools/
│   ├── check_table.py      转移表自检（11 条规则）
│   ├── export_state_table.py  从代码导出 Markdown 表
│   └── render_state_diagram.py  用 Pillow 重画新方案主状态图 PNG
├── tests/                  不接机器人也能跑的用例
└── docs/
    ├── state_table.md      自动导出的转移表（报告直接粘）
    ├── state_diagram.md    Mermaid 状态图（报告截图用）
    ├── state_diagram_20261221.png  新方案主状态图（起点码5/中转码1，报告可直接用）
    ├── state_diagram_full_20261221.png  全量状态图（48 条转移，对照用）
    ├── state_diagram_mainflow.md  正文骨干图源码
    ├── architecture.md     分层与数据流
    ├── roles.md            分工与答辩题分配（需按 12/16 最新分工更新）
    ├── checklist.md        交稿前打勾清单
    ├── test_log.md         每次实跑一行
    └── ai_log/             AI 对话记录（必交）
```

## 关键接口

**B 的感知输入（`Env`）**

- `tag` / `dist` / `yaw`：ALVAR 识别结果；`tag` 为 ID5（起点/返程基地）或 ID1（中转区）。
- `wall_near`：前方黄墙进入侧移起点；`wall_lost`：近处这堵墙离开视野（②/④ 侧移结束）。
- `grasp_ok` / `place_ok`：A/B 夹紧、A 落点的连续帧确认。
- `fall` / `estop` / `bat` / `reset` / `dock_ok`：安全与对接输入；目前这些还没有真实来源，`main.py` 留了 TODO。

**C 的动作序列（在 `arm/grasp.py`）**

- `GRASP_SEQ`、`PLACE_SEQ`、`RETURN_SEQ`：已有实测耗时的旧动作链，仍作为占位基准。
- 新方案待补：`A_APPROACH_SEQ`、`B_APPROACH_SEQ`、`RETURN_PREP_SEQ`、`RETURN_ROUTE_SEQ`。
  这几项当前为空，动作层会打印 `[TODO-C]`，不会瞎走到真机。

**超时/重试**

- S1 抓 A：`TICK` 尝试上限 3 次；超时 60s。
- S2 去程：`TICK` 连续直行；超时 120s（`TICK` 自环不重置计时）。`out_sides=0/1` 时若连续前进超过 `S2_WALL_SEARCH_MAX_STEPS` 仍未见墙 → S9；两次侧移完成后（`out_sides=2`）去中转区看不到墙是正常的，不触发该保护；S5 放 A 也不受影响。
- S3 侧移：最多 24 步（约 40/45cm÷2.6~2.7cm 的余量）；超时 120s。
- S4 抓 B：重抓 3 次上限；超时 60s。
- S5 放 A：重试 2 次；超时 25s（PLACE_SEQ 实测 16.66s + 确认）。
- S6 返航：超时 180s。
- S7 对接：重试 3 次；超时 30s。
- S9 摔倒：等待 30s 后尝试起身一次，之后保持静止等人工复位。

## 三条铁律

1. **转移只写在 `mission/fsm.py` 的 `TABLE` 里。** 业务代码、感知代码、动作代码都不许写 `state = ...`。
2. **状态机不读相机、不读 GPIO。** 所有输入都是 `Env` 快照，所以能在电脑上造假事件测试。
3. **每个循环都有上限。** 超时有去向，重试有上限，`TICK` 自环也不能让状态超时失效。

## 写一条转移

```python
Row(S2, "TAG", lambda e: e.tag == P.TAG_TRANSFER_ID and e.loaded and e.dist <= P.TAG_STOP_DIST["ID1"],
    S5, "begin_place_a", "抱 A 且中转码 1 进入停距 → 放 A")
```

格式固定为 `Row(当前状态, "事件", lambda e: 条件, 下一状态, "动作名", "备注")`，
`tools/export_state_table.py` 靠这个格式导出报告用表。**条件里不许出现魔法数字**，一律引用 `config/params.py`。

## 真机部署

机器人上不是跑这个目录的副本，注意三件事：

1. 动作服务是**同步阻塞**的，动作返回后不要再叠加无意义 `time.sleep`。
2. 改 `Actionlib.lua` 必须走 `aelos_edu` → U 盘模式 → 替换 → 复位，树莓派上改不生效。
3. 代码若放在 overlay 分区，重启会丢；长期保存按现有部署方式放到 `/mnt/leju_data`。

## 已知事项（不写假数据）

- 官方 AR Tag 走 `ar_track_alvar`（ALVAR），不是 `cv2.aruco`。
- 码距/停距、黄墙阈值、A/B HSV 仍需 B 用现场数据标定；当前 `TAG_STOP_DIST`、`WALL_*` 是占位值。
- 动作耗时也不齐：`Box_move_left/right` 只有步幅，没有单步耗时；C 回填前，S3 相关超时不用于真机。
- 语音：树莓派无 `espeak`、`aplay` 只有 HDMI；主控板自带播放动作尚未接入，当前播报会退回打印/TODO。
- S6 的 1 号码目标 yaw / 转向符号还是占位；`RETURN_ALIGN_CALIBRATED=False` 时无法启动真机。B 抓取前的 90° 也还没有接入 B HSV 视觉闭环。
- S2 的低电量“未载样才提前返航”沿用了旧规则；新流程从 S1 起已抱 A，这条分支在正常流程中不可达，
  低电策略需要下一轮与 B/C 一起定。

## 许可

实验室内部考核用，代码与文档归小组三人共同所有。
