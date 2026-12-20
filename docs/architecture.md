# 架构：四层模型

```
┌──────────────────────────────────────────────────────────┐
│  main.py            10Hz 主循环：采一帧 → 造 Env → tick() │
└──────────────────────────────────────────────────────────┘
              │  Env 快照（只读）
              ▼
┌──────────────────────────────────────────────────────────┐
│  mission/fsm.py     逻辑层：TABLE 唯一事实源 + 优先级裁决  │
│  mission/state_defs 定义层：状态/事件/优先级/屏蔽/超时     │
└──────────────────────────────────────────────────────────┘
              │  动作名（"begin_grasp_a" / "side_shift_step" / "grasp_b_return"）
              ▼
┌──────────────────────────────────────────────────────────┐
│  mission/actions.py 封装层：语义动作 → 底层动作序列        │
│  arm/grasp.py       数据层：动作名 / 次数 / 实测耗时       │
└──────────────────────────────────────────────────────────┘
              │  base_action.action("GrabCube")
              ▼
        Aelos 主控板（Actionlib.lua，226 条动作）
```

**为什么这样切**（报告里可以直接用）：

1. **层与层之间只通过结构体通信**：`Env` 往下走，动作名往下走。没有全局变量，两个人同时改不会撞车。
2. **每一层都能单独验证**：
   - 定义层 → `tools/check_table.py` 静态检查
   - 逻辑层 → `mission/sim.py` 假事件跑全链路
   - 封装层 → `main.py --demo` 打印动作序列
   - 数据层 → 上机跑 3 次量耗时
3. **风险不对称**：改参数（`config/params.py`）最多识别不到；改逻辑（`fsm.py`）会让机器人乱走。所以逻辑层归手上最稳的人。

## 数据流：一次 tick 发生了什么

```
相机/IMU/GPIO
   │
   ├─ perception/wall.py       → WallState(near, lost)（B 待提交）
   ├─ perception/markers.py  → TagState(id, dist, yaw, stable)
   └─ 动作/视觉确认          → grasp_ok / place_ok / dock_ok
   │
   ▼
Env(t, retry, prev_state, flags, loaded, ...)
   │
   ▼
FSM.tick()
   ├─ 1. 引擎填写 t / retry / prev_state / flags / loaded
   ├─ 2. 过滤掉被 MASK 屏蔽的事件
   ├─ 3. 收集 cond(env) 为真的候选行
   ├─ 4. 按 (优先级, 书写顺序) 取第一条
   └─ 5. 记 transition + 调 action
   │
   ▼
动作层执行（或 DryRunArm 只打印）
```

## 三个「不许」

| 不许 | 为什么 | 怎么发现 |
|---|---|---|
| 在 actions.py 里写 `fsm.state = S9` | 三个地方改 state = 联调时「明明该停却继续走」 | `grep -n "\.state\s*=" mission/` |
| 在 TABLE 里写魔法数字 | 换场地就要改十几处 | `python tools/check_table.py` + 人工看 |
| 用 `time.sleep` 等动作结束 | `base_action.action()` 本身阻塞，sleep 后时序全乱 | code review |
