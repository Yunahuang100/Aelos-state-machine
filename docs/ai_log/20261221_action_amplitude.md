# AI 对话记录 · 2026-12-21 走太慢/幅度太小 的动作排查

| 日期 | 2026-12-21 |
| 工具 | Workbuddy |
| 场景 | 真机跑通出坞后，反馈"走得慢、幅度小"，排查动作名与幅度选项 |
| 结论 | 找到官方动作测试手册，确认幅度偏小是动作时长选择问题 + 机器人固有特性 |

## 一、问了什么

1. 机器人 `BoxForward1s` 能走、方向也对，但"走得太慢、幅度太小"，怎么办？
2. 有没有步幅更大的动作？抓取/放置要不要改回真实动作？

## 二、AI 给了什么

1. 没有盲目换动作名，而是先到机器人上把动作定义查清楚：定位到 ROS 服务 `/action_receive`（节点 `/CMDcontrol_server_node`）和 `base_action.py`，确认 `action(name)` 是把名字发给 ROS 服务，动作名不是 Python 函数。
2. 找到本机官方动作测试手册 `/mnt/leju_data/botec/action_test_manual.py`，里面列全部动作名、预期幅度、风险等级：
   - 抱箱前进：`BoxForward02`（短步）/ `BoxForward1s`（约1s）/ `BoxForward2s`（约2s）/ `BoxForward3s`（约3s，最高风险）
   - 空手快走：`Forwalk01` / `FastForward1s` / `FastForward2s` / `FastForward3s`
   - 较大平移：`Left3move` / `Right3move`；转向：`LeftTurn1s` / `RightTurn1s` / `turn010L`
   - 抓取：`GrabCube`（夹取）/ `LiftCubeUp`（抱起）/ `PutCubeDown`（放下）
3. 指出手册的测试结果选项里有"幅度太小/太大/方向不对/易摔倒"——说明幅度偏小是这台机器人的已知共性，不是个别现象。

## 三、我们采纳了什么

- 采纳"先单测 `BoxForward2s` 一步、现场看幅度再决定全程换不换"，而不是直接全程替换高风险动作。
- 采纳"抓取/放置改回真实动作名"：确认 `GrabCube`/`LiftCubeUp`/`PutCubeDown` 后，决定明天用真名替换掉抱箱模拟。

## 四、改了什么（评分重点）

- **否决了"直接全程换 BoxForward3s"**：虽然幅度最大，但风险最高、易摔倒；改为先测 2s 版这个折中方案。
- **修正认知**：AI 一开始把"幅度小"当成参数问题（想调 `config/params.py`），实际查下来是**动作时长选择**问题（1s 版本来就短）+ **机器人固有步幅小**，不是状态机参数错误。避免了改错地方。
- **抓放动作从"模拟"改回"真实"**：`flow_demo.py` 里抓放原用 `BoxForward1s` 代替，确认真名后计划改回 `GrabCube`/`LiftCubeUp`/`PutCubeDown`。

## 五、怎么验证的

| 验证项 | 方法 | 结果 |
|---|---|---|
| 动作清单来源 | `cat /mnt/leju_data/botec/action_test_manual.py` | 拿到 27 个动作的预期+风险 |
| 幅度选项 | 对比 `BoxForward1s` vs `2s` vs `3s` 预期 | 2s/3s 幅度更大 |
| 单步测试 | `python walk.py BoxForward2s 1` | 命令已发出，中途机器人掉电，未观察到结果 |
| 遗留 | 需在充满电后重测 `BoxForward2s` | 明天做 |

### 失败案例（写进报告 3.4）

- **现象**：`BoxForward1s` 每次只走几厘米，视觉上"没怎么动"。
- **根因**：`BoxForward1s` 是"抱箱前进约1秒"的短时动作，本身步幅小；叠加机器人舵机磨损/步幅偏小的固有特性。
- **修改**：不改进度条参数，改选更长时长的动作 `BoxForward2s`（2s），并在手册中确认风险等级后再现场验证。
- **验证**：单步测试因掉电未完成，改为明天充满电后重测；验证标准是"幅度明显大于 1s 版且不摔"。
