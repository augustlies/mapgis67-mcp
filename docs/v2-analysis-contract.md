# v1.0 空间分析与几何运算契约

本文档定义 `src/mapgis_mcp/analysis.py` 对外提供的六项空间分析能力。全部实现为纯 Python
（`geopandas` / `shapely` / `pymapgis`），不依赖 MapGIS 6.7 运行时、加密狗、COM/OCX、
32 位 Python 或任何子进程。

## 1. 能力总览（六项，标注实现状态）

| # | 能力 | 入口函数 | 输入 | 输出 | 状态 |
|---|---|---|---|---|---|
| 1 | 线造区 Region Build | `build_regions_checked` / `mapgis.topology_build_regions` | `.wl` / `.wp` | `.wp` | **已实现**（复用既有 `topology.build_regions`，本轮只做状态映射，未重写算法） |
| 2 | 缓冲区 Buffer | `buffer_layer` | `.wt` / `.wl` / `.wp` | `.wp` | **已实现** |
| 3 | 叠加分析 Overlay | `overlay_layers` | 两个 `.wp` | `.wp` | **已实现** |
| 4 | 空间裁剪 Clip | `clip_layer` | 目标 `.wp` + 裁剪 `.wp` | `.wp` | **已实现** |
| 5 | 统计量 Stats | `layer_statistics` | `.wt` / `.wl` / `.wp` | 内存 `dict`（只读） | **已实现** |
| 6 | 点落面属性挂接 Spatial Join | `spatial_join` | 点 `.wt` + 面 `.wp` | `.wt` | **已实现** |

## 2. 通用约定

### 2.1 路径

- 输入只接受原生 MapGIS 6.x 后缀：`.wt`、`.wl`、`.wp`。
- 输入文件必须存在且可读；否则 `ERR_INVALID_ARGUMENT`。
- 写操作输出的后缀必须与结果几何类型一致：面 → `.wp`，点 → `.wt`，线 → `.wl`（本轮无写线操作）。
- `output_path` 与任一输入路径规范化（`Path.resolve()` + `os.path.normcase`）后相同 → `ERR_INVALID_ARGUMENT`。
- `output_path` 已存在且 `overwrite=False` → `ERR_INVALID_ARGUMENT`。
- `output_path` 的父目录必须已存在 → 否则 `ERR_INVALID_ARGUMENT`。
- 输入文件全程只读，任何操作都不会改写输入。

### 2.2 CRS

1. 两个输入都有 CRS 且相同 → 直接运算。
2. 两个输入都有 CRS 但不同 → 拒绝，报 `ERR_CRS_MISMATCH`，错误信息包含两个 CRS 字符串；
   若调用方显式传入 `target_crs_params`，则把两者都重投影到目标 CRS 后再运算。
3. 任一方无 CRS → 按无 CRS 处理：直接运算，输出不带 CRS，并在返回结果的 `crs_warning`
   字段注明；同时把仍有 CRS 的一侧显式降为无 CRS，避免输出混入单侧投影信息。
4. 只接受单输入的能力（Buffer、Stats）同理：有 CRS 则沿用；无 CRS 则输出/结果 `crs = null`
   并给出 `crs_warning`；显式传入 `target_crs_params` 时要求输入带 CRS，否则
   `ERR_INVALID_ARGUMENT`（无法对未知 CRS 的数据做重投影）。
5. `target_crs_params` 支持的键与 `local_backend._resolve_crs_param` 一致：`epsg`、`wkt`、
   `proj4`、`crs`。

### 2.3 错误码

复用 `errors.py` 的 `MapGISError`。`errors.py` 现有 `ERRORS` 表未包含的两个码只在
`analysis.py` 内定义为常量字符串，本轮**不修改** `errors.py`：

| 场景 | 错误码 |
|---|---|
| 参数类型/取值非法（负 buffer 距离、未知 operation、未知字段） | `ERR_INVALID_ARGUMENT` |
| 输入文件不存在/不可读/后缀不支持 | `ERR_INVALID_ARGUMENT` |
| 输出路径与任一输入相同、输出已存在且未 `overwrite`、父目录缺失 | `ERR_INVALID_ARGUMENT` |
| CRS 不一致且未提供 `target_crs_params` | `ERR_CRS_MISMATCH` |
| 结果为空且不允许写空文件 | `ERR_EMPTY_RESULT` |
| 几何无效且 `make_valid` 后仍为空 | `ERR_EMPTY_RESULT` |

`ERR_CRS_MISMATCH` 的 `rpc_code = -32602`（参数类），`ERR_EMPTY_RESULT` 的
`rpc_code = -32603`（内部结果类）。

### 2.4 原子发布

所有写操作遵循以下顺序：

1. 在输出同目录创建隐藏暂存文件 `.<output 文件名>.tmp<suffix>`（例如输出 `out.wp` →
   `.out.wp.tmp.wp`）。
2. 通过 `pymapgis.write` 写入暂存文件（`make_valid=True`、`on_empty="error"`、
   `preserve_utm=True`）。
3. 校验头部常量，并用 `pymapgis.Reader` 读回，要求要素数 > 0。
4. `os.replace(暂存文件, 输出文件)` 原子发布。
5. `finally` 中删除暂存文件；成功发布后也不留 `.tmp` 残留。

任一步失败均不产生最终输出，并清理暂存文件。

### 2.5 头部常量

原生文件前 20 字节的固定断言（本轮所有写出的 `.wp` / `.wt` 都必须满足）：

| 偏移 | 长度 | `.wp` | `.wt` |
|---|---|---|---|
| 0 | 4 | `WMAP` | `WMAP` |
| 4 | 4 | `` `D23 `` | `` `D22 `` |
| 8 | u32 LE | 2 | 1 |
| 12 | u32 LE | 657 | 657 |
| 16 | u32 LE | 16 | 16 |

### 2.6 属性与编码

- 属性字段名与字符串值必须可被 GB18030 严格编码；写盘复用 `native_writer._encode_field_value`
  的编码语义（超长报错、不截断、不足补零）。
- 分析结果图层只携带最小属性：Buffer / Overlay / Clip 输出仅 `ID`（1 起连续），
  Clip 额外保留 `source_ent_id`；Spatial Join 输出保留点属性 + 选中的面属性。

### 2.7 只读输入

`sdk/samples/`、`D:\GIS\mapgis67\sample`、`temp/p1_fixtures/` 下的原始样本只读。测试与
运行示例一律先复制到临时目录，再对副本执行读写。

## 3. Buffer 契约

```python
buffer_layer(input_path, output_path, distance, *, cap_style="round",
             join_style="round", resolution=16, dissolve=False,
             target_crs_params=None, overwrite=False) -> dict
```

### 3.1 输入参数

| 名称 | 类型 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `input_path` | str / Path | 是 | — | 点 `.wt`、线 `.wl` 或面 `.wp` 输入图层 |
| `output_path` | str / Path | 是 | — | 输出面图层，必须以 `.wp` 结尾 |
| `distance` | float | 是 | — | 缓冲距离，单位 = 输入 CRS 单位（无 CRS 时为图层坐标单位） |
| `cap_style` | str | 否 | `"round"` | `round` / `flat` / `square` |
| `join_style` | str | 否 | `"round"` | `round` / `mitre` / `bevel` |
| `resolution` | int | 否 | `16` | 圆弧每象限分段数，`>= 1` |
| `dissolve` | bool | 否 | `False` | `True` 时先 `unary_union` 合并全部输入几何，再整体缓冲 |
| `target_crs_params` | dict | 否 | `None` | 指定时先重投影到目标 CRS 再缓冲 |
| `overwrite` | bool | 否 | `False` | 允许覆盖已存在的输出文件 |

### 3.2 行为

- 点、线、面通用。
- `distance < 0`：线/面图层 → `ERR_INVALID_ARGUMENT`（负距离对线/面无语义）；
  点图层负距离在几何上产生空结果 → `ERR_EMPTY_RESULT`。
- `distance == 0` → 零面积结果 → `ERR_EMPTY_RESULT`。
- 能力只生成面：结果中的 `MultiPolygon` 按面部分拆分为多要素，每个面部分一个要素。
- `dissolve=True` 时先合并再缓冲，因此重叠输入的公共部分只计算一次。

### 3.3 输出结构

```json
{
  "output_path": "D:\\...\\out.wp",
  "input_feature_count": 1,
  "output_feature_count": 1,
  "distance": 5.0,
  "cap_style": "round",
  "join_style": "round",
  "resolution": 16,
  "dissolve": false,
  "output_geometry_type": "polygon",
  "crs": {"summary": "...", "epsg": 32650, "wkt": "..."},
  "crs_warning": null,
  "header_ok": true
}
```

### 3.4 异常行为

| 条件 | 结果 |
|---|---|
| 输入不存在 / 后缀不支持 | `ERR_INVALID_ARGUMENT` |
| `output_path` 非 `.wp`、与输入相同、已存在且未 `overwrite` | `ERR_INVALID_ARGUMENT` |
| `distance` 非数值 / 非有限值 | `ERR_INVALID_ARGUMENT` |
| `cap_style` / `join_style` / `resolution` 非法 | `ERR_INVALID_ARGUMENT` |
| 线/面负距离 | `ERR_INVALID_ARGUMENT` |
| 输入零要素 / 缓冲后无面积 | `ERR_EMPTY_RESULT` |
| 显式 `target_crs_params` 但输入无 CRS | `ERR_INVALID_ARGUMENT` |

### 3.5 验收判据

- `buffer_layer(single_line.WL, tmp/out.wp, 5)` 输出要素数 > 0。
- 读回面积落在 `(1000, 1100)` 区间，且与圆头解析值 `100 * 5 * 2 + π * 25` 的相对差
  `<= 1e-2`（`resolution=16` 的离散圆弧略小于解析值，本轮实测 ≈ 1078.4）。
- 头部断言通过（第 2.5 节）。

## 4. Overlay 契约（intersection / union / difference）

```python
overlay_layers(input_path_a, input_path_b, output_path, operation, *,
               target_crs_params=None, overwrite=False) -> dict
```

### 4.1 输入参数

| 名称 | 类型 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `input_path_a` | str / Path | 是 | — | A 图层，必须为面 `.wp` |
| `input_path_b` | str / Path | 是 | — | B 图层，必须为面 `.wp` |
| `output_path` | str / Path | 是 | — | 输出面图层，必须以 `.wp` 结尾 |
| `operation` | str | 是 | — | `intersection` / `union` / `difference`（差 = A 减 B） |
| `target_crs_params` | dict | 否 | `None` | CRS 不一致时显式指定目标 CRS |
| `overwrite` | bool | 否 | `False` | 允许覆盖 |

### 4.2 行为

- 使用 `geopandas.overlay(how=operation, keep_geom_type=False)`，随后对每个结果几何执行
  `shapely.make_valid`；只保留 `Polygon` / `MultiPolygon` 部分（面-面接触产生的线/点结果
  被丢弃）。`MultiPolygon` 按面部分拆分为多要素。
- `union` 保留 A、B 的并集碎块；`difference` 为 A 减去 B 后的剩余面。
- 两图层 CRS 规则见第 2.2 节。

### 4.3 输出结构

```json
{
  "output_path": "...",
  "overlay_operation": "intersection",
  "input_feature_count_a": 1,
  "input_feature_count_b": 1,
  "output_feature_count": 1,
  "output_geometry_type": "polygon",
  "crs": null,
  "crs_warning": "input_path_a and input_path_b have no CRS metadata; ...",
  "header_ok": true
}
```

### 4.4 异常行为

| 条件 | 结果 |
|---|---|
| `operation` 不在闭集 | `ERR_INVALID_ARGUMENT` |
| 任一输入非面图层 | `ERR_INVALID_ARGUMENT` |
| 输入零要素 | `ERR_EMPTY_RESULT` |
| CRS 不同且无 `target_crs_params` | `ERR_CRS_MISMATCH`（消息含两个 CRS 字符串） |
| 结果为空（如 A 减自身） | `ERR_EMPTY_RESULT`，**不写空文件** |

### 4.5 验收判据

- `ring.WP ∩ ring.WP` 输出 1 个面，读回面积 = 100（相对容差 `1e-9`）。
- `ring.WP - ring.WP` → `ERR_EMPTY_RESULT`，输出路径不存在。
- `union` 结果面积 = A ∪ B 的并集面积（相对容差 `1e-9`）。

## 5. Clip 契约

```python
clip_layer(target_path, clip_path, output_path, *,
           target_crs_params=None, overwrite=False) -> dict
```

### 5.1 输入参数

| 名称 | 类型 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `target_path` | str / Path | 是 | — | 被裁剪的目标面图层 `.wp` |
| `clip_path` | str / Path | 是 | — | 裁剪掩膜面图层 `.wp` |
| `output_path` | str / Path | 是 | — | 输出面图层，必须以 `.wp` 结尾 |
| `target_crs_params` | dict | 否 | `None` | CRS 不一致时显式指定目标 CRS |
| `overwrite` | bool | 否 | `False` | 允许覆盖 |

### 5.2 语义

- **用裁剪层的几何本身裁剪，不使用外包络（bbox）**。掩膜 = 裁剪层全部面几何的
  `unary_union`。
- 对目标图层逐要素求 `target.geometry ∩ mask`，`make_valid` 后按面部分拆分输出。
- `clipped_feature_count` = 输出要素数（面部分数）；`removed_feature_count` = 目标图层中
  与掩膜无任何面积交集的要素数（完全落在掩膜外或被裁空）。
- 与 Overlay 的 `intersection` 共享几何算法，但语义独立：Clip 固定"目标 ∩ 掩膜"，
  并额外报告被移除的目标要素数。

### 5.3 输出结构

```json
{
  "output_path": "...",
  "input_feature_count": 3,
  "clipped_feature_count": 1,
  "removed_feature_count": 2,
  "output_geometry_type": "polygon",
  "crs": null,
  "crs_warning": "...",
  "header_ok": true
}
```

属性：输出含 `ID`（1 起连续）与 `source_ent_id`（对应目标要素的 `ent_id`）。

### 5.4 异常行为

| 条件 | 结果 |
|---|---|
| 目标或裁剪图层非面 | `ERR_INVALID_ARGUMENT` |
| 输入零要素 | `ERR_EMPTY_RESULT` |
| CRS 不同且无 `target_crs_params` | `ERR_CRS_MISMATCH` |
| 两图层无交集 | `ERR_EMPTY_RESULT`，不写空文件 |

### 5.5 验收判据

- `rect3.WL` 造区得 3 个 10×10 面（总面积 300），被 `ring.WP`（0–10 × 0–10）裁剪后
  `clipped_feature_count = 1`、`removed_feature_count = 2`、读回面积 = 100。

## 6. Stats 契约

```python
layer_statistics(input_path, *, fields=None, area=True, length=True,
                 centroid=True, tolerance=None) -> dict
```

### 6.1 输入参数

| 名称 | 类型 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `input_path` | str / Path | 是 | — | 任意 `.wt` / `.wl` / `.wp` |
| `fields` | list[str] | 否 | `None` | 需要附带在 `per_feature[].attributes` 的属性字段 |
| `area` | bool | 否 | `True` | 是否计算面积 |
| `length` | bool | 否 | `True` | 是否计算长度（面对应周长） |
| `centroid` | bool | 否 | `True` | 是否计算质心 |
| `tolerance` | float | 否 | `None` | 指定时先 `shapely.set_precision` 归一化坐标，再统计 |

### 6.2 行为

- 点：`area = 0.0`，`length = 0.0`，只计算质心（即点本身坐标）。
- 线：`area = 0.0`，`length = 几何长度`，计算质心。
- 面：`area = 几何面积`，`length = 周长`，计算质心。
- 只读，**不写任何文件**；`feature_count = 0` 时返回零值统计而不报错。
- 某开关为 `False` 时，`per_feature` 对应字段与 `total_*` 均为 `null`。

### 6.3 输出结构

```json
{
  "feature_count": 1,
  "geometry_type": "polygon",
  "total_area": 100.0,
  "total_length": 40.0,
  "per_feature": [
    {"ent_id": 1, "area": 100.0, "length": 40.0, "centroid_x": 5.0, "centroid_y": 5.0}
  ],
  "fields": [],
  "field_definitions": [{"name": "ID", "type": "long", "byte_length": 4}],
  "tolerance": null,
  "crs": null,
  "crs_warning": "input layer has no CRS metadata; coordinates are unprojected"
}
```

### 6.4 异常行为

| 条件 | 结果 |
|---|---|
| 输入不存在/不可读 | `ERR_INVALID_ARGUMENT` |
| `fields` 含不存在字段 | `ERR_INVALID_ARGUMENT`（消息列出可用字段） |
| `tolerance` 非正/非有限 | `ERR_INVALID_ARGUMENT` |
| 空图层 | 正常返回 `feature_count = 0` |

### 6.5 验收判据

- `layer_statistics(ring.WP)`：`total_area = 100`、`total_length = 40`、`feature_count = 1`，
  面积相对容差 `1e-9`。
- 点图层的 `total_area = total_length = 0`；线图层的 `total_area = 0`。

## 7. Spatial Join 契约

```python
spatial_join(points_path, polygons_path, output_path, *,
             predicate="within", how="inner", fields=None,
             target_crs_params=None, overwrite=False) -> dict
```

### 7.1 输入参数

| 名称 | 类型 | 必填 | 默认值 | 说明 |
|---|---|---|---|---|
| `points_path` | str / Path | 是 | — | 点图层 `.wt` |
| `polygons_path` | str / Path | 是 | — | 面图层 `.wp` |
| `output_path` | str / Path | 是 | — | 输出点图层，必须以 `.wt` 结尾 |
| `predicate` | str | 否 | `"within"` | `within` / `contains` / `contains_properly` / `covers` / `covered_by` / `intersects` / `touches` / `crosses` / `overlaps` |
| `how` | str | 否 | `"inner"` | `inner`（丢弃未匹配点）/ `left`（保留未匹配点，面属性为 null） |
| `fields` | list[str] | 否 | `None` | 要挂接的面属性字段；`None` 表示面图层全部非几何字段 |
| `target_crs_params` | dict | 否 | `None` | CRS 不一致时显式指定目标 CRS |
| `overwrite` | bool | 否 | `False` | 允许覆盖 |

### 7.2 属性冲突规则

- 点属性字段名保持不变。
- 面属性字段与点属性字段（含 `ID`）重名时，面字段加前缀 `poly_`。
- 若 `poly_<name>` 仍冲突，依次追加 `_2`、`_3`……
- 返回结果的 `attached_fields` 给出 `原面字段名 -> 输出字段名` 映射。
- 一个点匹配多个面时，每个匹配输出一行（`output_feature_count` 可能大于点数）。

### 7.3 输出结构

```json
{
  "output_path": "...",
  "predicate": "within",
  "how": "inner",
  "input_point_count": 1,
  "input_polygon_count": 1,
  "matched_count": 1,
  "unmatched_count": 0,
  "output_feature_count": 1,
  "attached_fields": {"ID": "poly_ID", "面积": "面积", "周长": "周长"},
  "output_geometry_type": "point",
  "crs": null,
  "crs_warning": "...",
  "header_ok": true
}
```

`matched_count` = 至少匹配一个面的**点数**；`unmatched_count` = 未匹配的**点数**
（`point_count - matched_count`，不小于 0）。

### 7.4 异常行为

| 条件 | 结果 |
|---|---|
| `predicate` / `how` 不在闭集 | `ERR_INVALID_ARGUMENT` |
| 点图层非 `.wt` / 面图层非 `.wp` | `ERR_INVALID_ARGUMENT` |
| `fields` 含不存在字段 | `ERR_INVALID_ARGUMENT` |
| 输入零要素 | `ERR_EMPTY_RESULT` |
| CRS 不同且无 `target_crs_params` | `ERR_CRS_MISMATCH` |
| `how="inner"` 且无任何匹配 | `ERR_EMPTY_RESULT`，不写空文件 |
| `how="left"` 且无匹配 | 正常写出全部点，`matched_count = 0` |

### 7.5 验收判据

- 在 `(5, 5)` 的点对 `ring.WP`（0–10 × 0–10）做 `within` → `matched_count = 1`，
  输出 1 个点，读回坐标 `(5, 5)`。
- `single_point.WT`（100, 200，落在 ring 外）`how="left"` → `matched_count = 0`、
  `unmatched_count = 1`、输出 1 个点。

## 8. 异常输入期望

| 输入情形 | 期望 |
|---|---|
| 空图层（0 要素） | 写操作 → `ERR_EMPTY_RESULT`；Stats → 返回 `feature_count = 0` |
| CRS 不一致且未给目标 CRS | `ERR_CRS_MISMATCH`，消息含两个 CRS 字符串 |
| 两图层无交集 | Overlay / Clip / inner Join → `ERR_EMPTY_RESULT`，不产生空文件 |
| 自相交面（bowtie 等） | 写盘前 `make_valid`；若修复后仍无面 → `ERR_EMPTY_RESULT` |
| 零区（全开放线造区） | `build_regions_checked` → `ERR_EMPTY_RESULT`（底层 reason `ERR_NO_REGIONS`） |
| 输出与输入同路径 | `ERR_INVALID_ARGUMENT`，输入不被改动 |
| 输出已存在且 `overwrite=False` | `ERR_INVALID_ARGUMENT`，既有文件不被改动 |
| 写盘中途失败 | 原输出保持不变，暂存文件被清理 |

## 9. 验收判据

1. **数值精度**：面积/长度比较采用**相对容差 `1e-9`**，判据为
   `abs(actual - expected) <= 1e-9 * max(1.0, abs(expected))`；质心坐标比较采用
   **绝对容差 `1e-6` 图层单位**。
2. **读回**：每个输出 `.wp` / `.wt` 必须能被 `pymapgis.Reader` 读回，且要素数 > 0。
3. **头部常量断言**：文件前 20 字节满足第 2.5 节（`WMAP` + `` `D23 `` + u32@8=2 +
   u32@12=657 + u32@16=16；点图层为 `` `D22 `` + u32@8=1）。
4. **原生读回**：`verify_native_readback(str(path))` 返回 `ok=True` 且 `reg_num`/`lin_num`
   非零。该判据由二进制验证线入口提供（`native_verify.verify_native_readback`，内部以
   32 位隔离子进程读取），不属于本轮 `pytest` 单元测试的默认执行范围。
5. **原样本不变**：测试前后 `temp/p1_fixtures/minimal/rect3.WL` 的 SHA-256 必须一致
   （基线 `05A122401BB803F7631C55F35BEE2554849E4CC0B7D839D973FF8BB831C458B8`）。
6. **无残留**：输出目录中不存在匹配 `*.tmp*` 的暂存文件。
7. **错误码**：第 2.3、3.4、4.4、5.4、6.4、7.4 节列出的每个异常分支都抛出对应
   `MapGISError.code`，且异常路径不产生输出文件。

## 10. 与现有代码的对接点（含 server.py 路由留待下一轮的说明）

| 现有组件 | 复用方式 |
|---|---|
| `local_backend._open_layer` | 读取图层、字段、外包络与 `GeoDataFrame` |
| `local_backend._resolve_crs_param` | 解析 `target_crs_params`（`epsg` / `wkt` / `proj4` / `crs`） |
| `local_backend._crs_summary` | 输出 `crs` 摘要（`summary` / `epsg` / `wkt`） |
| `local_backend._atomic_export_gdf` | 不用于原生格式；供既有 GPKG/SHP/GeoJSON 导出使用 |
| `topology.build_regions` | `.wl` → `.wp` 造区算法本体，本轮仅由 `build_regions_checked` 做状态映射 |
| `native_writer._encode_field_value` | 属性写盘的 GB18030 严格编码语义（由 `pymapgis.write` 调用链复用） |
| `native_verify.verify_native_readback` | 原生二进制线读回验证，调用形态 `verify_native_readback(str(path))` |
| `pymapgis.write` / `pymapgis.Reader` | 原生 `.wt` / `.wl` / `.wp` 编解码 |

`local_backend._dispatch_sync` 新增 5 个分发分支，只做参数解包与调用，不承载业务逻辑：
`mapgis.buffer`、`mapgis.overlay`、`mapgis.clip`、`mapgis.stats`、`mapgis.spatial_join`。
`.wl` → `.wp` 造区继续使用既有 `mapgis.topology_build_regions` 分支。

> **本轮未在 `server.py` 注册 MCP 工具路由**（按指示保持 `server.py` 不动）。要把这 5 个
> 能力暴露为 MCP 工具，需在 `server.py` 增加薄路由函数（只做参数校验与 `execute()` 调用，
> 无业务逻辑），留待下一轮由 `server.py` 归属方实施。
