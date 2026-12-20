# AI 对话记录：新方案状态机首版（2026-12-20）

## 用户输入

> 现在完成新方案状态机，先分析现在 github 仓库上的项目进度

以及随后确认：

> A 到底什么时候抓：在营内确认 ID0 并启动，出舱后再去抓 A，先按你的理解写

## 本次基于什么事实

- GitHub 截止 12/19 只有 `main`；最新提交 `1132a06`，没有 B/C 的新状态机或动作序列提交。
- 新方案场地图：全程朝东，②④侧移；A 在基地，B 在中转区；ID0/ID2 码位方案；
  墙消失用 `bottom_touch` / `ratio` / 连续帧由 B 标定。
- 仓库旧状态机仍是黑线循迹 + 双物块；B 只有标定文档和 `tag_calib.py`，C 的新动作序列未入库。
- 用户确认的抓 A 顺序：营内确认 ID0 并启动，出舱后抓 A。

## AI 做了什么

1. 把新流程写进 `mission/state_defs.py` / `mission/fsm.py`：
   - 状态：S0 待机；S1 出坞/抓 A；S2 去程导航；S3 侧移过弯；
     S4 抓 B；S5 放 A；S6 返航；S7 对接；S8/S9。
   - 事件：删除 `LINE_OK/LINE_LOST`；新增 `WALL_NEAR`、`WALL_LOST`、`TICK`；
     保留 TAG/GRASP_OK/PLACE_OK/DOCK_OK、FALL/ESTOP/LOW_BAT/TIMEOUT。
   - S1 用 TICK 执行抓 A 尝试；S2 用 TICK 每步向东；S3 用 TICK 每步侧移，
     `WALL_LOST` 退出；S4 只抓 B；S5 放 A；S6 等 ID0。
   - TICK 自环不重置状态计时器，避免连续步进时超时永远不到；普通重试自环仍重置。
   - 侧移失败上限用 `SIDE_SHIFT_MAX_STEPS=24`（约 40/45cm ÷ 2.6~2.7cm 的余量，待 C 实测）。
2. 新增/修改动作层：
   - `begin_grasp_a`、`nav_forward_step`、`begin_side_out`、`side_shift_step`、
     `end_side_out`、`begin_place_a`、`turn_to_b_and_grasp`、`grasp_b_return` 等语义动作。
   - C 的未标定序列放入 `arm/grasp.py` 的 `A_APPROACH_SEQ`、`B_APPROACH_SEQ`、
     `TURNAROUND_SEQ`、`RETURN_ROUTE_SEQ`，当前为空；空序列只打印 TODO-C，不编造动作。
   - 修复 `RosArm`：语义名必须经 `ACTION_LIB` 转成 Lua 动作名（如 `grab_slow → GrabCube1`），
     旧代码把语义名直接发给 `/action_receive`，真机会返回 False。
3. 更新 `mission/sim.py` 的仿真脚本和 `tests/`，重写 S0–S9 新链路用例。
4. 更新 `README.md`、`docs/state_diagram.md`、`docs/state_diagram_mainflow.md`、
   `docs/state_table.md`、`docs/roles.md`。
   另用 Pillow 生成干净版主状态图 `docs/state_diagram_20261220.png`，
   并复制到 `D:\AI文件\Aelos新方案状态图_20261220.png`；重画脚本为
   `tools/render_state_diagram.py`。
5. `main.py` 删除了 LineTracker；缺少 B 的 `perception/wall.py` 或 C 的四段序列时拒绝真机启动。

## 验证结果

- `python tools/check_table.py`：46 条转移、10 个状态、0 条问题。
- `python main.py --demo`：走到 S8；主链路：
  S0→S1→S2→S3→S2→S3→S2→S5→S4→S6→S7→S8。
- `python -m unittest discover -s tests -v`：22 个用例通过，包括
  抓 A 在 S1、两次侧移后才进 S5、A 抓取/侧移重试到顶进 S9、TICK 不重置计时器、
  S8 只认 RESET、语义动作名映射等。
- **没有做实机全程测试**。B 的墙感知代码、C 的 A/B/返程动作序列、A/B HSV 确认、
  低电/摔倒/急停/对接传感器均未接入；`main.py` 会拒绝直接上真机。

## 仍待解决

- B：`perception/wall.py`、2/3 码定稿、4.3cm 码停距、墙阈值与 ③⑤ 线、A/B HSV。
- C：四段动作序列、语音、真机分段联跑。
- A：低电量策略（新流程从 S1 起已抱 A，旧 S2“未载样才返航”分支在正常流程不可达）；
  `TIMEOUT_S` 中 S1/S2/S3/S4/S6 的结构占位需 C 实测回填。
