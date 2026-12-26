# 状态转移图（S0–S9，新方案）

## 新方案主状态图（PNG）

![新方案状态图](state_diagram_20261221.png)

> 由 `tools/render_state_diagram.py` 生成的干净版主干图；报告可直接嵌入。
> 全量图（48 条转移）见 [state_diagram_full_20261221.png](state_diagram_full_20261221.png)。
> 图中省略了 TICK 自环、超时重试自环和逐条 FALL/ESTOP；完整 48 条转移以
> [state_table.md](state_table.md) 为准。下面保留 Mermaid 源码，方便在 GitHub 修改。

> Mermaid 源码，GitHub 直接渲染；贴报告前用 mermaid.live 导出。
> **图必须与 `mission/fsm.py` 的 TABLE 一致**；精确条件、动作名和每一条超时/重试行
> 以自动生成的 [state_table.md](state_table.md) 为准。

```mermaid
stateDiagram-v2
    [*] --> S0

    state "S0 待机/充电" as S0
    state "S1 出坞/抓A" as S1
    state "S2 去程导航" as S2
    state "S3 侧移过弯" as S3
    state "S4 抓取样本" as S4
    state "S5 中转放置" as S5
    state "S6 返航导航" as S6
    state "S7 充电对接" as S7
    state "S8 任务结束" as S8
    state "S9 安全停机" as S9

    S0 --> S1 : P3 TAG ID5 起点码 且电量≥30% / say_start
    S0 --> S0 : P1 电量<30% / 只播报一次
    S0 --> S9 : P0 摔倒/急停（代表边；S0–S7 每状态各有两行）

    S1 --> S2 : P3 GRASP_OK / 置载样、去程
    S1 --> S1 : P7 TICK：抓 A 尝试（最多 3 次）
    S1 --> S9 : P6 抓 A 3 次失败，或 60s 超时

    S2 --> S3 : P4 WALL_NEAR，且侧移次数<2 / 开始侧移
    S2 --> S5 : P3 TAG ID1 中转码≤停距，且两次侧移完成、载着 A / 放 A
    S2 --> S6 : P1 低电且未载样 / 提前返航（见下方说明）
    S2 --> S2 : P7 TICK：朝东直行一步
    S2 --> S9 : P6 单状态超时 120s，或墙前直行超上限仍无 WALL_NEAR

    S3 --> S2 : P4 WALL_LOST / 记一次侧移完成
    S3 --> S3 : P7 TICK：侧移一步，直到墙消失
    S3 --> S9 : P6 侧移 24 步仍未 WALL_LOST，或 120s 超时

    S4 --> S6 : P3 GRASP_OK（从 S5 来）/ 确认 B、退到返程线
    S4 --> S4 : P6 60s 未确认 / regrasp_b
    S4 --> S9 : P6 重抓 B 3 次失败

    S5 --> S4 : P3 PLACE_OK / 清载荷、转向 B、抓 B
    S5 --> S5 : P6 25s 未确认 / replace_a
    S5 --> S9 : P6 放 A 2 次失败

    S6 --> S6 : P3 HEADING_OK / 1号码 yaw 对准后开始无转弯返程
    S6 --> S6 : P7 TICK / 未对准时用 1号码 yaw 小步转
    S6 --> S7 : P3 TAG ID5 起点码≤停距，且返程路线已开始 / 有载放 B，空载直接对准
    S6 --> S9 : P6 返程准备/返程 180s 超时

    S7 --> S8 : P3 DOCK_OK / 对接成功
    S7 --> S7 : P6 30s 未对上 / realign
    S7 --> S9 : P6 对准 3 次失败

    S8 --> S0 : P0 人工 RESET
    S9 --> S0 : P0 人工 RESET
    S9 --> S9 : P6 等待 30s / 尝试起身一次
    S9 --> S9 : P6 起身失败 / 保持静止，等人工复位
```

## 关键说明

### 1. 新方案与旧方案的区别

- **不再有黑线循迹**：`LINE_OK`、`LINE_LOST`、`LineTracker` 不参与 TABLE。
- **S1 不再“扫线”**：确认起点码 5 后启动，出舱再去抓 A；A 抓取在 S1 完成。
- **S2/S3 代码导航**：S2 每个 `TICK` 向东走一步；看到前方黄墙 `WALL_NEAR` 进 S3；
  S3 每个 `TICK` 侧移一步，B 输出 `WALL_LOST` 才回 S2。侧移不写死步数，只有失败上限。
- **S1、S2、S3 的 `TICK` 自环不重置本状态计时器**，否则连续步进时 120s 兜底永远失效。
- **S4 只抓 B**：A 已在 S1 抓取；S5 放 A 后由 S5→S4 动作转向/靠近 B。
- **S6 没有墙事件分支**：抓完 B 先由 C 的 `RETURN_PREP_SEQ` 退到返程线；
  S6 用 1 号码 yaw 小步闭环对准朝西（TICK/HEADING_OK），对准后才执行不含转弯的
  `RETURN_ROUTE_SEQ`；返程路线结束在起点，S6 看起点码 5 进 S7。

### 2. 码与墙

| 输入 | 来源 | 作用 |
|---|---|---|
| TAG ID5 | B 的 ALVAR 识别 | S0 起点；S6 返程终点；位于基地，正向朝西 |
| TAG ID1 | B 的 ALVAR 识别 | S2 到中转区、放 A 的停车码；正向朝西 |
| `WALL_NEAR` | B 的 `perception/wall.py` | S2→S3 的触发；两次侧移后不再触发 |
| `WALL_LOST` | B 的 `perception/wall.py` | S3→S2：② 北移等墙 1 离开，④ 南移等墙 2 离开 |
| `GRASP_OK` | B/C 的视觉/夹持确认 | S1 抓 A、S4 抓 B（均为连续帧确认） |
| `PLACE_OK` | B 的落点确认 | S5 放 A 确认 |
| `HEADING_OK` | A 用 1 号码 yaw 计算 | S6 返程方向进入容差；未对准时用 TICK 小步转 |

B 的墙面判据（`ratio / lower / bottom_touch / 连续帧`）在 `docs/perception/03_wall_criteria.md`；
`WALL_*` 的具体数值由 B 的感知代码决定，不写进 TABLE。

### 3. 低电量与安全

- **FALL / ESTOP 是 P0**，S0–S7 每个非终态各有两行，直接进 S9。S8 屏蔽所有任务信号，只认 RESET。
- S0 电量低于 `LOW_BAT_NO_GO` 不出坞。
- S2 的低电量提前返航条件沿用旧规则 `not loaded`；新流程从 S1 起已抱 A，
  因此正常流程中这条分支不可达，**低电策略待下一轮确认**（这是已知问题，不是已解决功能）。
- S9 等待 30s 尝试起身一次；起不来保持静止等人工复位。

### 4. 已知未完成项

- B 的 `perception/wall.py` 尚未提交；当前只有标定文档和阈值。
- C 的四段动作序列 `A_APPROACH_SEQ`、`B_APPROACH_SEQ`、`RETURN_PREP_SEQ`、`RETURN_ROUTE_SEQ` 为空；
  `main.py` 会拒绝真机启动。
- S6 的 1 号码朝西目标 yaw、容差和转弯符号尚未由 B 标定；`RETURN_ALIGN_CALIBRATED=False` 时
  `main.py` 同样拒绝启动。B 抓取前的 90° 对准也还没有接入 B 的 HSV 视觉闭环。
- A/B 夹紧与 A 落点的视觉确认（`grasp_ok` / `place_ok`）尚无真实输入。
- `TIMEOUT_S` 中的 S1/S2/S3/S4/S6 是结构占位，必须等 C 的实测耗时回填后才能上真机。

## 图 ↔ 表

- `TABLE` 共 **48 行**（`python tools/check_table.py` 输出）。
- 其中 16 行是 S0–S7 的 FALL/ESTOP；图中只画了 S0→S9 的代表边。
- 图中合并了 S1/S3 两条同去向 `TIMEOUT` 的展示；精确行数、动作名与每一条条件见
  [state_table.md](state_table.md)。
- `python tools/export_state_table.py` 会从代码重新生成状态表；图、表和测试必须同步改。
