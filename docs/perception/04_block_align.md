# 物块颜色 & 对准判据（B 的感知，2026-12-21）

> 配合 `perception/blocks.py`、`perception/align.py`。
> 状态机侧需要把这里列出的字段接进 `Env`（`main.py::fsm_env`，A 负责）。

## 一、A/B 物块 HSV（实测）

| 物块 | H（中位 / 范围） | S | V |
|---|---|---|---|
| A 绿 | 46（38–70） | 255 | 102（85–126） |
| B 橙 | 29（14–30） | 69（61–118） | 113（105–222） |

写入 `config/params.py::BLOCK_HSV`（lower3 + upper3）。
橙色 S 偏低，**需用 `tools/block_probe.py` 复验空地板不误检**。

## 二、新增感知模块

### `perception/blocks.py`

```python
d = BlockDetector("A")        # 或 "B"
st = d.update(frame)          # frame: BGR 图像，None 时返回空状态
```

`BlockState` 字段：

| 字段 | 含义 |
|---|---|
| `area` | 颜色像素占整幅比例 |
| `cx` / `cy` | 颜色重心（0~1） |
| `offset` | `cx - 0.5`，负=偏左、正=偏右（**符号须现场确认**） |
| `centered` | `abs(offset) <= B_CENTER_TOL` |
| `visible` | area ≥ BLOCK_MIN_AREA |
| `stable` | 连续 N 帧 visible |
| `hits` | 当前连续命中帧数 |

### `perception/align.py`

```python
a = YawAligner(target_id=1)   # 目标 yaw 读 params.TAG_YAW_TARGET["ID1"]
st = a.update(tag_id, yaw)    # yaw: TagState.yaw
st.error    # 带 ±180 环绕的误差
st.aligned  # 连续 YAW_CONFIRM_FRAMES 帧 |error| <= YAW_TOL_DEG
st.enabled  # 目标 yaw 是否已标定
```

**注意**：`MarkerReader` 没看到码时 `yaw=0.0`（默认值），判据里必须同时要求 `tag` 是对的 ID。

## 三、状态机要接的字段（建议）

| Env 字段 | 来源 |
|---|---|
| `b_visible` | `BlockState("B").visible` |
| `b_offset` | `BlockState("B").offset` |
| `b_centered` | `BlockState("B").centered` |
| `grasp_ok` | 夹住判定（阈值待标定，见下） |
| `place_ok` | 放下判定（阈值待标定，见下） |
| `yaw_aligned` | `YawAligner.update(tag, yaw).aligned` |

**grasp_ok / place_ok 建议按状态区分物块**（否则 S4 抓 B 时可能被残留的 A 误判）：

```python
grasp_ok = (state == S1 and a_held) or (state == S4 and b_held)
place_ok = (state == S5 and a_placed)
```

## 四、待标定（现场）

- `GRASP_MIN_AREA` / `PLACE_MAX_AREA` / `PLACE_MIN_CY`
- `TAG_YAW_TARGET["ID1"]`（机器人朝西面向 1 号时的 yaw）
- `TAG_YAW_TARGET["ID5"]`
- `offset` 的符号（负=左 还是 负=右）
- 抱 B 时胸部 / 头部能不能读码
