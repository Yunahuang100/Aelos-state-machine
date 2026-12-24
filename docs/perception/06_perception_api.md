# 感知接口（B → 状态机）

> 2026-12-22。状态机从 `Env` 取这些字段。
> 已接入的由 `main.py::fsm_env` 填；标 ⬜ 的还没接（A 负责接，B 给数据源）。

## 一、已经接入

| Env 字段 | 来源 | 说明 |
|---|---|---|
| `tag` | `MarkerReader.update(raw).tag_id`（仅 `stable` 时非 None） | 目前只有 5（起点）/ 1（中转）会触发状态机 |
| `dist` | `.dist` | 米（`x`） |
| `yaw` | `.yaw` | 度，±180（**请注意环绕**） |
| `wall_near` | `WallDetector.update(head_frame).near` | full > `WALL_NEAR_RATIO`(0.30) 连续 3 帧 |
| `wall_lost` | `.lost` | full < `WALL_LOST_RATIO`(0.18) 连续 3 帧 |

**注意**：没看到码时 `TagState` 默认 `yaw = 0.0`；判据必须同时检查 `tag == <目标 ID>`。

## 二、待接入（B 已给数据源）

| Env 字段 | 来源 | 取值 / 判据 |
|---|---|---|
| `grasp_ok` | `BlockDetector("A"/"B")` | 见下「抓放判定」 |
| `place_ok` | `BlockDetector("A")` | `area <= PLACE_MAX_AREA and cy >= PLACE_MIN_CY`（待标定） |
| `b_visible` | `BlockDetector("B").visible` | B 在画面里 |
| `b_offset` | `BlockDetector("B").offset` | `cx - 0.5`；**负=左，正=右**（实测） |
| `b_centered` | `.centered` | `|offset| <= B_CENTER_TOL`（0.12） |
| `yaw_aligned` | `YawAligner(1).update(tag, yaw).aligned` | 1 号 yaw 与目标差 ≤5° 连续 3 帧 |

### 抓放判定（建议按状态区分物块）

```python
grasp_ok = (state == S1 and a_held) or (state == S4 and b_held)
place_ok = (state == S5 and a_placed)
```

否则 S4 抓 B 时可能被残留的 A 误判。

`GRASP_MIN_AREA` / `PLACE_MAX_AREA` / `PLACE_MIN_CY` 目前是 `None`（未标定），**接的时候要先判 None，别直接比较**。

## 三、建议的接法（`main.py`）

```python
from perception.blocks import BlockDetector
from perception.align import YawAligner

block_a = BlockDetector("A")
block_b = BlockDetector("B")
align1 = YawAligner(target_id=1)

while True:
    frame = cam.read() if cam else None
    ts = marker.update(cam.read_tag() if cam else None)
    ws = wall.update(cam.read_head() if cam else None)

    sa = block_a.update(frame)
    sb = block_b.update(frame)
    al = align1.update(ts.tag_id if ts.stable else None, ts.yaw)

    env = fsm_env(ts, ws, sa, sb, al)
    fsm.tick(env)
```

`fsm_env` 里增补：

```python
grasp_ok=...,      # 见上
place_ok=...,
b_visible=sb.visible,
b_offset=sb.offset,
b_centered=sb.centered,
yaw_aligned=al.aligned,
```

## 四、阈值一览（当前）

| 参数 | 值 | 说明 |
|---|---|---|
| `WALL_NEAR_RATIO` | 0.30 | 抱箱姿势 |
| `WALL_LOST_RATIO` | 0.18 | 第 1 次侧移（左） |
| `WALL_LOST_RATIO_2` | 0.13 | 第 2 次侧移（右）——**A 需按 `out_sides` 取** |
| `WALL_LOST_FRAMES` | 3 | |
| `TAG_STOP_DIST` | ID5/ID1 各 0.30 | **占位，待实测** |
| `BLOCK_HSV` / `BLOCK_ROI_TOP` / `BLOCK_MIN_AREA` | 见 `params.py` | |
| `GRASP_*` / `PLACE_*` / `TAG_YAW_TARGET` | None | **待标定** |

## 五、`WALL_LOST_RATIO_2`（第 2 次侧移 0.13）怎么用

`WallDetector` 的 `lost_ratio` 初始化时取 `WALL_LOST_RATIO`（0.18）。
第 2 次侧移想用 0.13 时，A 在进入第 2 次 S3 前调用：

```python
if fsm.flags.get("out_sides", 0) == 1:        # 第 2 次侧移（右）
    wall.set_lost_ratio(P.WALL_LOST_RATIO_2)  # 0.13
else:
    wall.set_lost_ratio(P.WALL_LOST_RATIO)    # 0.18
```

- `set_lost_ratio()` 会把 `_below` 清零（新阈值重新数 3 帧）
- 同家族还有 `set_near_ratio()`（一般不用改）
- 备选：侧移直接用**固定步数**（实测第 1 次左移 7 步到 full=0.170）

## 六、离线测试 / 复算

```bash
python3 -m unittest discover -s tests -v            # 27 条（align/blocks/wall/markers）
python3 -u tools/replay_wall_log.py wall_log.csv 0.30 0.18   # 用录好的 CSV 复算
```

`WallDetector.update_ratio(ratio)` 可以直接喂比例，不用相机/cv2。
