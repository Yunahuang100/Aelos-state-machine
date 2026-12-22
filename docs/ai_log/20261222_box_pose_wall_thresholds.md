# AI 对话记录 · 2026-12-22 抱箱姿势下的黄墙阈值 / 走位测试

| 日期 | 2026-12-22 |
|---|---|
| 设备 | Aelos-S（树莓派 lemon@raspberrypi，VS Code Remote-SSH） |
| 工具 | DSH（DeepSeek Harness） |
| 场景 | 晚上在实验室跑「直走→墙→侧移」的导航小段，验证 full 阈值 |
| 结论 | 抱箱姿势（BoxForward1s / Box_move_left）下 full 掉到约 0.7 倍；WALL_NEAR 0.45→0.30，WALL_LOST 0.18/0.13 |

## 一、我问了什么

- 直走用 `FastForward1s` 不稳、差点摔；换 `BoxForward1s` 稳一些。
- 为什么「一直直走不侧移」？
- 为什么撞墙？（阈值 0.45、0.38 都撞）
- 侧移一步 `full` 就从 0.47 掉到 0.18，是不是墙没了？
- 怎么让侧移不要提前停？

## 二、AI 给了什么

- 指出 `full` 没到阈值 → 直走循环不会结束
- 给了 `test_leg.py`，后加 `min_side`（前 N 步不判）参数
- 建议阈值降到 0.38 → 0.30；给 `test_cycle.py` 两轮测试
- 建议把 `WALL_LOST` 改用固定步数
- 指出 `Box_*` 动作会抬手成抱箱姿势

## 三、我们采纳了什么

- `tools/test_leg.py`、`tools/test_cycle.py`：用 `BoxForward1s`、`Box_move_left`
- 阈值：`WALL_NEAR_RATIO = 0.30`；侧移停：第 1 轮 0.18、第 2 轮 0.13
- 记录写进 `docs/perception/05_box_pose_thresholds.md`

## 四、改了什么（AI 错在哪 / 不适用在哪）

- AI 一开始以为 `WALL_NEAR = 0.45` 是通用的；**实际它只在“手臂放下”姿势下成立的**。
  抱箱姿势抬臂会遮挡头部相机下半 → full 只有 0.7 倍 → 永远到不了 0.45 → 撞墙。
- AI 建议的 0.38 仍然太高（实测最大 0.403，但抖），最后要降到 0.30 才稳定。
- AI 说「侧移一步 full 掉到 0.18」是“墙看不到” → 其实多半是抬手/转身造成的假下降；
  **后来改用 `min_side` / 固定步数**先绕过。
- AI 一开始不建议用手臂会抬起的动作，后来发现没有更好的动作 → 接受了 Box 系列。

## 五、怎么验证的

- 直走（0.30）：fwd 6 full=0.324 停；另一次 fwd 7 停。
- 侧移（0.18）：side 7 full=0.170 停。
- 数据见 `docs/perception/05_box_pose_thresholds.md`。
- 事故记录：阈值 0.45/0.38 时直走停不下来 → 撞墙；机器人右臂有故障（会晃）。

## 六、复盘

- 教训：**阈值是「姿势」相关的**——换了动作（抬臂）就要重新标；
  不能把“手臂放下时”的 `full` 值直接拿来用。
- 下次：换动作后第一时间量一次 `full` 的“到墙前峰值”。

## 七、可复用的结论

- 抱箱姿势：`WALL_NEAR_RATIO = 0.30`，`WALL_LOST_RATIO = 0.18`（第1轮）/ `0.13`（第2轮）。
- 走路时 `full` 抖动大，**连续 3 帧确认必须保留**。
- `FastForward1s` 不稳；`BoxForward1s` 较稳但抬臂、右偏。
