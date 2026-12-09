# MapGIS 6.7 MCP

MapGIS 6.7 的 MCP（Model Context Protocol）服务。GIS 能力以 **纯 Python 引擎** 为主实现；32 位 MapGIS 6.7 原生内核承担**原生拓扑造区**与**读回校验**两项能力（造区需 `tol>=0.2`，均可选用）。

这意味着：绝大多数操作不需要安装 MapGIS、不需要加密狗、不需要 32 位 Python；只有「原生造区」与「用原生内核验证产物是否被 MapGIS 认可」这两个环节需要真机环境，不使用时纯 Python 路径完全独立可用。

---

## 快速开始

### 安装

```bash
pip install -e .
```

要求 Python `>= 3.11`。

### 启动

```bash
set MAPGIS_MCP_WORKSPACES=D:\AI Playground\mapgis67-mcp\temp
python -m mapgis_mcp.server --transport stdio
```

也可以用安装后生成的可执行入口：

```bash
mapgis-mcp --transport stdio
```

> **必须配置 `MAPGIS_MCP_WORKSPACES`**：所有文件读写工具（包括报告模板/插图、版面图层/插图、图例 `.cln`、工程裁剪 `.MPJ` 与输出目录）都会校验路径是否位于 `MAPGIS_MCP_WORKSPACES` 允许的根目录之下（多个目录用 `;` 分隔，禁止符号链接）。未设置时调用任意文件工具会返回 `ERR_PATH_OUT_OF_WORKSPACE`。

### MCP 客户端配置

在 MCP 客户端的配置文件中加入（路径按实际安装位置与工作目录调整）：

```json
{
  "mcpServers": {
    "mapgis67": {
      "command": "C:\\Users\\ASUS\\AppData\\Local\\mapgis67-mcp\\venv\\Scripts\\python.exe",
      "args": ["-m", "mapgis_mcp.server", "--transport", "stdio"],
      "cwd": "D:\\AI Playground\\mapgis67-mcp",
      "env": {
        "MAPGIS_MCP_WORKSPACES": "D:\\AI Playground\\mapgis67-mcp\\temp"
      }
    }
  }
}
```

Windows 上建议显式指定虚拟环境解释器的绝对路径，避免客户端解析到系统 Python。若要同时允许读取其他数据目录，可将多个绝对路径用 `;` 拼接进 `MAPGIS_MCP_WORKSPACES`。

---

## 工具清单（31 个）

| 工具名 | 作用 | 读/写 |
|---|---|---|
| `mapgis_diagnose` | 诊断 MCP 到后端链路、Worker、授权、加密狗、会话与暂存区状态 | 只读 |
| `mapgis_inspect_layer` | 检查 MapGIS 矢量图层，返回类型、要素数、字段、外包络与 CRS 摘要 | 只读 |
| `mapgis_query_features` | 按 `where` 表达式或 `bbox` 查询要素，支持分页 | 只读 |
| `mapgis_get_crs` | 读取图层的原生坐标系参数与 EPSG 提示 | 只读 |
| `mapgis_update_attributes` | 按稳定实体 ID 更新属性。`dry_run` 默认为真；可写出到独立文件 | 写 |
| `mapgis_append_features` | 追加点/线/区要素到图层，可写出到独立文件 | 写 |
| `mapgis_delete_features` | 按实体 ID 软删除要素，可选压缩图层 | 写 |
| `mapgis_reproject_layer` | 重投影到新图层输出 | 写（新文件） |
| `mapgis_topology_check` | 检查指定拓扑规则；大作业可能返回 `job_id` 供轮询 | 只读 |
| `mapgis_topology_build_regions` | 旧版造区入口：由线图层造区并写出新的 `.wp`（异步作业，无 `engine` 参数） | 写（新文件） |
| `mapgis_build_regions` | **双引擎造区入口**：`engine=["python","native","auto"]` 三选一（默认 `python`），支持 `tolerance`（默认 0.2）、`set_crs`、`nested_hole=["strict","allow"]` | 写（新文件） |
| `mapgis_get_job_status` | 轮询异步作业的状态、进度、耗时与输出路径 | 只读 |
| `mapgis_export_standard` | 导出为 GeoPackage / Shapefile / GeoJSON | 写（新文件） |
| `mapgis_buffer` | 按距离生成缓冲面并另存新的 `.wp`；负距离对线/面无效 | 写（新文件） |
| `mapgis_overlay` | 对两个面图层执行叠加分析（交/并/差）并另存新的 `.wp` | 写（新文件） |
| `mapgis_clip` | 用裁剪面裁剪目标面图层并另存新的 `.wp` | 写（新文件） |
| `mapgis_stats` | 只读统计要素的面积、长度、质心及指定属性，不写入文件 | 只读 |
| `mapgis_spatial_join` | 按空间关系将面属性连接到点并另存新的 `.wt` | 写（新文件） |
| `mapgis_attribute_join` | 按关键字段把明码表 `.WAT`（或已核验的 `.WB`）属性左连接到 `.WL/.WP/.WT`，未匹配行保留为 null 并计数，另存新图层 | 写（新文件） |
| `mapgis_excel_convert` | Excel `.xlsx` ↔ MapGIS 明码表 `.WAT` 双向转换（`.WAT` 为 WAT1 自描述方言），源文件只读 | 写（新文件） |
| `mapgis_project_clip` | 解析 `.MPJ` 后用裁剪多边形批量裁剪工程内所有矢量图层，逐层另存到新目录，原工程只读 | 写（新文件） |
| `mapgis_profile_render` | 把剖面采样 `(距离, 高程)` 数组渲染成 PNG/SVG 剖面曲线，支持中文标题与纵轴拉伸 | 写（新文件） |
| `mapgis_generate_report` | 按结构化章节（标题/段落/表格/图片/分页）生成 `.docx` 报告，支持模板占位符 | 写（新文件） |
| `mapgis_mapdb_inspect` | 只读解析图库 `.DBS`：层类清单、文件条目、段表与内嵌块；未核验字段标 inferred | 只读 |
| `mapgis_edge_match` | 相邻图幅接边：按容差与可选属性键检测/对齐跨图幅同名要素端点，`detect` 只报告、`apply` 写新副本 | 写（新文件） |
| `mapgis_layout_export` | 按版面模型导出成品页（图框/标题/图例/比例尺/指北针/插图）为 PNG/SVG，不调用打印机驱动 | 写（新文件） |
| `mapgis_parse_mpj` | 只读解析 `.MPJ` 工程信息与图层清单，并按三级路径回退定位图层 | 只读 |
| `mapgis_contour_assign_elevation` | 按参考线法向求交排序批量重赋等高线属性高程，输出新的 `.wl` 副本 | 写（新文件） |
| `mapgis_sample_profile` | 用剖面线与等高线交点的属性高程插值，输出距离严格递增的 JSON/CSV 序列 | 写（新文件） |
| `mapgis_generate_layer_chart` | 按外部地层厚度表生成等比或压缩厚度映射的综合地层柱状图 PNG | 写（新文件） |
| `mapgis_raster_vectorize` | 按颜色/灰度分层把扫描图矢量化：颜色掩膜 → 去噪 → 细化 → 折线追踪/轮廓追踪 → 化简 → 断线连接，逐层输出 `.wl`/`.wp`；源图只读 | 写（新文件） |

「写（新文件）」表示默认另存新文件，不覆盖原图。三个写工具 `mapgis_update_attributes`、`mapgis_append_features`、`mapgis_delete_features` 均支持 `output_path` 与 `overwrite`；显式原地写（`overwrite=True`）会自动生成 `.bak` 备份。`mapgis_build_regions` 另有 `must_differ` 保护，输入输出路径不得相同。

**`ent_id` 与软删除约定（v1.4.1 起）**：
- `mapgis_query_features` 返回的 `ent_id` 统一为图层内**唯一的 1-based 物理记录槽号**（`.wl`/`.wt` 为有效记录的物理序号，`.wp` 为拓扑区号），不再直接暴露可能重复或为 0 的 `ID` 字段值，确保跨图幅/过滤/分页后写操作仍精确命中目标要素。
- `mapgis_update_attributes`、`mapgis_delete_features` 与几何更新优先按物理槽号匹配；当目标 ID 不在有效槽号内时仅允许匹配唯一且无歧义的 `ID` 字段值，存在重号会直接报 `ERR_INVALID_ARGUMENT`。
- 软删除（`compact=False`）同步更新 `.wl`/`.wt` 几何标记、属性标记与头计数 `@260`（以及 `.wp` 拓扑与区属性标记），`mapgis_inspect_layer` 会如实返回 `physical_slot_count` 与 `soft_deleted_count`，读取、统计、导出与拓扑检查均自动跳过已软删除记录。
- `mapgis_topology_check` 与 `mapgis_topology_build_regions` 在本地模式下支持 `async_mode=True` 后台异步执行，并通过 `mapgis_get_job_status` 轮询状态、进度与输出路径。

### v1.4 新工具（9 个）

以下 JSON 均为可复制的工具调用参数；输入文件需存在，示例路径统一位于 `temp/`，请按实际副本替换文件名、字段名与坐标。除工程裁剪和接边可创建输出目录外，输出文件的父目录需已存在；默认 `overwrite=false`。

#### `mapgis_attribute_join`

**用途**：以关键字段做属性左连接，将 `.WAT`（WAT1 明码表）或已核验的 `.WB` 属性挂到 `.WL/.WP/.WT`，另存新图层，不修改输入。未匹配行仍保留，连接字段为 null，并返回匹配与未匹配计数。

**关键参数**：`layer_path: str`、`table_path: str`、`layer_key: str`、`table_key: str`、`output_path: str` 必填；`fields: list[str] | None = None` 选择要连接的字段；`overwrite: bool = False`。

```json
{
  "layer_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\地质.WP",
  "table_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\属性.WAT",
  "layer_key": "地层代号",
  "table_key": "代号",
  "output_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\地质_连接.WP",
  "fields": ["地层名称", "岩性"],
  "overwrite": false
}
```

#### `mapgis_excel_convert`

**用途**：Excel `.xlsx` 与 `.WAT` 双向转换，源文件只读。`.WAT` 是本项目的 **WAT1 自描述明码表方言**，不宣称兼容未经核验的官方 WAT 格式。`.WB` 二进制表支持按已核验偏移读取（用于属性连接），格式不闭合时明确报错，不猜测字段或记录；本转换工具的输入输出组合仍限于 `.xlsx` ↔ `.wat`。

**关键参数**：`direction: str`、`source_path: str`、`output_path: str` 必填；`direction="import"` 为 xlsx→wat，`direction="export"` 为 wat→xlsx；`sheet: int | str = 0` 可指定 Excel 工作表索引或名称；`overwrite: bool = False`。

导入（xlsx→wat）：

```json
{
  "direction": "import",
  "source_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\属性.xlsx",
  "output_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\属性.WAT",
  "sheet": 0,
  "overwrite": false
}
```

导出（wat→xlsx）：

```json
{
  "direction": "export",
  "source_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\属性.WAT",
  "output_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\属性_导出.xlsx",
  "sheet": 0,
  "overwrite": false
}
```

#### `mapgis_project_clip`

**用途**：解析 `.MPJ` 后，用裁剪多边形批量裁剪工程内所有矢量图层，逐层另存到新目录；原工程与源图层只读。

**关键参数**：`mpj_path: str`、`clip_geometry: list[list[float]] | str`、`output_dir: str` 必填；`clip_geometry` 可以是 WKT 多边形字符串或闭合坐标点串（如 `[[0,0],[1000,0],[1000,1000],[0,1000],[0,0]]`），坐标应与图层一致；`overwrite: bool = False`。

```json
{
  "mpj_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\example.MPJ",
  "clip_geometry": "POLYGON ((0 0, 1000 0, 1000 1000, 0 1000, 0 0))",
  "output_dir": "D:\\AI Playground\\mapgis67-mcp\\temp\\工程_裁剪",
  "overwrite": false
}
```

#### `mapgis_profile_render`

**用途**：将剖面采样的距离与高程序列绘为 PNG/SVG 曲线，支持中文标题与纵轴拉伸，不修改采样数据。

**关键参数**：`profile_data: list[list[float]] | list[dict] | str`、`output_path: str` 必填；数据可以是 `[[distance, elevation], ...]`、`[{"distance": 0, "elevation": 100}, ...]`，或 `mapgis_sample_profile` 产物 JSON 的路径；`format: str = "png"`（也可为 `"svg"`）；`title: str = ""`；`vertical_exaggeration: float = 1.0`；`overwrite: bool = False`。

```json
{
  "profile_data": [[0.0, 100.0], [100.0, 120.0], [200.0, 110.0]],
  "output_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\profile.png",
  "format": "png",
  "title": "地形剖面",
  "vertical_exaggeration": 2.0,
  "overwrite": false
}
```

#### `mapgis_generate_report`

**用途**：将结构化章节生成 `.docx` 报告，章节支持 `heading`、`paragraph`、`table`、`image`、`page_break`；可选 `.docx` 模板支持 `{{title}}`、`{{subtitle}}`、`{{sections}}` 占位符。当前不支持 PDF 输出，会明确报错。

**关键参数**：`sections: list[dict]`、`output_path: str` 必填；`title: str = ""`；`subtitle: str = ""`；`template_path: str | None = None`；`format: str = "docx"`；`overwrite: bool = False`。表格用 `columns` 与 `rows`，图片用 `path` 与可选 `width_cm`。

```json
{
  "sections": [
    {"type": "heading", "text": "采样成果", "level": 1},
    {"type": "paragraph", "text": "本报告汇总剖面采样结果。"},
    {"type": "table", "columns": ["距离", "高程"], "rows": [[0, 100], [100, 120]]},
    {"type": "page_break"},
    {"type": "paragraph", "text": "数据已核验。"}
  ],
  "output_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\report.docx",
  "title": "剖面成果报告",
  "subtitle": "采样数据汇总",
  "template_path": null,
  "format": "docx",
  "overwrite": false
}
```

#### `mapgis_mapdb_inspect`

**用途**：只读解析图库 `.DBS`，返回层类清单、文件条目、段表与内嵌块，未核验字段标记为 `inferred`。返回不含比例尺、坐标系或范围：这些字段在蓝图中尚未定位，不推测补齐。

**关键参数**：仅 `dbs_path: str` 必填；不写文件。

```json
{
  "dbs_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\图库.DBS"
}
```

#### `mapgis_edge_match`

**用途**：按容差和可选属性键，检测或对齐相邻图幅中跨图幅同名要素的端点。`mode="detect"` 只报告，不写文件；`mode="apply"` 对齐后写新副本，源文件只读。

**关键参数**：`layer_paths: list[str]`、`tolerance: float` 必填；`output_path: str | None = None`（**apply 时必填，且是目录，不是文件路径**）；`key_field: str | None = None`；`mode: str = "detect"`；`overwrite: bool = False`。检测时可将下面示例的 `mode` 改为 `"detect"`，并省略 `output_path`。

```json
{
  "layer_paths": [
    "D:\\AI Playground\\mapgis67-mcp\\temp\\西幅.WL",
    "D:\\AI Playground\\mapgis67-mcp\\temp\\东幅.WL"
  ],
  "tolerance": 0.2,
  "output_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\接边输出",
  "key_field": null,
  "mode": "apply",
  "overwrite": false
}
```

#### `mapgis_layout_export`

**用途**：按版面模型导出 PNG/SVG 成品页，支持图框、标题、图例、比例尺、指北针和插图，不调用打印机驱动。

**关键参数**：`layout: dict`、`output_path: str` 必填；`format: str = "png"`（也可为 `"svg"`）；`dpi: int = 150`；`overwrite: bool = False`。`layout.page` 定义页面，`layout.elements` 定义元素；位置与尺寸单位为毫米，原点在页面左上角。`map_frame.layers` 需指向有要素的图层，`bbox` 应替换为实际坐标范围。

```json
{
  "layout": {
    "page": {"size": "A4", "margin_mm": 10},
    "elements": [
      {
        "type": "map_frame",
        "x_mm": 10,
        "y_mm": 25,
        "width_mm": 190,
        "height_mm": 250,
        "bbox": [0, 0, 1000, 1000],
        "layers": ["D:\\AI Playground\\mapgis67-mcp\\temp\\地质.WP"]
      },
      {"type": "text", "text": "地质成果图", "x_mm": 10, "y_mm": 10, "font_size": 16}
    ]
  },
  "output_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\layout.png",
  "format": "png",
  "dpi": 150,
  "overwrite": false
}
```

#### `mapgis_raster_vectorize`

**用途**：按颜色或灰度掩膜逐层矢量化扫描图，经过去噪、细化、追踪、化简与断线连接后输出新的 `.wl` 折线或 `.wp` 区文件；源图只读。

**关键参数**：`image_path: str`、`layers: list[dict]`、`output_dir: str` 必填；`pixel_to_map: dict | None = None` 可提供像素到地图坐标的转换，不提供则输出像素坐标；`gap_tolerance: float = 0.0` 控制断线连接容差；`overwrite: bool = False`；`max_dimension: int | None = None` 可限制处理图像尺寸。每个 layer 可配置 `name`、`output_type`、颜色筛选阈值及追踪/化简参数；`output_type` 可选 `line|region`。

```json
{
  "image_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\扫描图.png",
  "layers": [
    {"name": "water", "output_type": "line", "hue_min": 190, "hue_max": 250, "sat_min": 0.35, "val_min": 0.15, "simplify": 1.5, "min_length_px": 12}
  ],
  "output_dir": "D:\\AI Playground\\mapgis67-mcp\\temp\\矢量化输出",
  "pixel_to_map": null,
  "gap_tolerance": 0.0,
  "overwrite": false,
  "max_dimension": null
}
```

### v1.3 新工具（4 个）

以下 JSON 为工具调用参数；输入文件需存在，输出目录需已创建。坐标示例应替换为输入图层坐标系中的参考线或剖面线。

#### `mapgis_parse_mpj`

**用途**：只读解析 MapGIS 6.7 `.MPJ`，返回工程信息与图层清单（含 `type`、`status`、`description`、`resolved_path`），不修改原文件。实测魔数为 ``WMAP`D2:``，兼容 `GDMP'D29`；图层数为 `u16@12`，图形范围为 `4×f64@14`，标题位于 686–745，工作区记录从 1113 起、每条 400 字节。定位依次尝试原始路径、`.MPJ` 同目录、文件名大小写不敏感重定位。

**关键参数**：`mpj_path: str` 必填；`resolve_relative: bool = True`；`fallback_to_filename: bool = True`。

```json
{
  "mpj_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\example.MPJ",
  "resolve_relative": true,
  "fallback_to_filename": true
}
```

#### `mapgis_contour_assign_elevation`

**用途**：按参考线法向求交排序，以 `elevation[i] = start_elevation + i*interval` 重新写入高程属性并校验覆盖率，输出新的 `.wl` 副本，原图不改；覆盖已有输出由 `overwrite` 控制并生成 `.bak`。自动探测 `高程/ELEV/ELEVATION/H/Z/BSGC/gc`（大小写不敏感）：存在且非空率 ≥50% 判定命中，存在但全空的候选字段可作为填充目标。

**关键参数**：`input_path: str`、`output_path: str` 必填；`elevation_field: str = "auto"`；`start_elevation: float | None = None`；`interval: float | None = None`；`reference_line: list[list[float]] | None = None`；`overwrite: bool = False`；`dry_run: bool = False`。

```json
{
  "input_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\等高线40M.WL",
  "output_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\等高线_重赋.wl",
  "elevation_field": "auto",
  "start_elevation": 40.0,
  "interval": 40.0,
  "reference_line": [[0.0, 0.0], [1000.0, 0.0]],
  "overwrite": false,
  "dry_run": false
}
```

#### `mapgis_sample_profile`

**用途**：剖面线与等高线求交，从线属性读取高程，沿累计里程插值，将距离严格递增的 `(distance, elevation)` 序列输出到 `.json` 或 `.csv`。支持默认 `pchip`、`linear`、`cubic`；端点无交点时用最近等高线补全，避免外推 NaN，不修改原图层。

**关键参数**：`contour_path: str`、`output_path: str`、`profile_line: list[list[float]]` 必填；`elevation_field: str = "auto"`；`method: str = "pchip"`；`sample_count: int | None = None`；`overwrite: bool = False`。

```json
{
  "contour_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\等高线40M.WL",
  "output_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\profile.json",
  "profile_line": [[0.0, 0.0], [1000.0, 0.0]],
  "elevation_field": "auto",
  "method": "pchip",
  "sample_count": 100,
  "overwrite": false
}
```

#### `mapgis_generate_layer_chart`

**用途**：按外部地层厚度表生成综合地层柱状图 PNG，不读取原始地质图层。`scale` 支持 `proportional` 等比与 `compressed` 压缩映射，支持接触关系线型（整合、假整合/平行不整合、角度不整合）及双波浪断口；采用代号→色标、岩性→花纹双层映射，图例优先 `.cln`，缺失时降级为内置色标。覆盖已有输出由 `overwrite` 控制并生成 `.bak`；依赖已声明的 `matplotlib` 与 `Pillow`。

**关键参数**：`layers: list[dict]`、`output_path: str` 必填；`title: str = ""`；`scale: str = "proportional"`；`total_height_cm: float = 20.0`；`min_visible_mm: float = 0.8`；`columns: list[str] | None = None`；`legend_source: str | None = None`；`overwrite: bool = False`；`dpi: int = 150`。每层必填 `code`、`name`、`lithology` 与正数 `thickness`（米）；`contact` 可取 `conformable`、`disconformable`、`unconformable`，默认 `conformable`。`columns` 可选 `era`、`contact`、`remark`。

```json
{
  "layers": [
    {"code": "Qhl", "name": "第四系联圩组", "lithology": "灰褐色亚砂土", "thickness": 3.5, "contact": "conformable"},
    {"code": "K2l1", "name": "上白垩统", "lithology": "砂岩", "thickness": 120.0, "contact": "unconformable"}
  ],
  "output_path": "D:\\AI Playground\\mapgis67-mcp\\temp\\layer_chart.png",
  "title": "综合地层柱状图",
  "scale": "proportional",
  "total_height_cm": 20.0,
  "min_visible_mm": 0.8,
  "columns": ["contact"],
  "legend_source": null,
  "overwrite": false,
  "dpi": 150
}
```

---

## 能力边界

### 已支持

- **造区**：`.wl` 线图层 → `.wp` 区文件（纯 Python `shapely.polygonize` 与原生 `Topo60` 双引擎，均落盘为真实 `.wp`；原生需 `engine=native` 且 `tol>=0.2`，见下节）
- **缓冲区**：点/线/面按距离生成缓冲面
- **叠加分析**：交（intersection）/ 并（union）/ 差（difference）
- **空间裁剪**：用裁剪面几何本身裁剪目标图层
- **统计量**：面积 / 长度 / 质心
- **点落面属性挂接**：按空间关系把面属性连到点
- **属性批量处理**：条件筛选、批量改字段、空值/异常值清洗与汇统，GB18030 定长字段安全
- **重投影**：基于 `pyproj`（经 `geopandas.to_crs`）的坐标系变换
- **格式互转**：`.wt` / `.wl` / `.wp` ↔ GeoJSON / GeoPackage / Shapefile 双向互转
- **矢量增删改**：追加、修改、删除要素，默认另存或备份
- **MPJ 解析**：只读工程信息、图层清单与路径回退定位
- **等高线批量赋高程**：按参考线/顺序重赋属性高程并输出新 `.wl`
- **剖面采样**：沿剖面线插值属性高程并输出 JSON/CSV
- **地层柱状图**：按外部厚度表生成综合地层柱状图 PNG
- **属性连接与表格互转**：按关键字段左连接 `.WAT` / 已核验 `.WB` 属性，Excel `.xlsx` ↔ WAT1 明码表双向转换
- **工程级裁剪与图库解析**：按多边形逐层裁剪 `.MPJ` 矢量图层并另存；只读解析 `.DBS` 层类、文件条目、段表与内嵌块
- **剖面成图与报告**：采样序列 → PNG/SVG 剖面曲线，结构化章节与模板 → `.docx` 报告
- **接边与版面导出**：跨图幅端点检测/对齐并另存副本，版面模型 → PNG/SVG 成品页
- **扫描图矢量化**：按颜色/灰度分层掩膜、去噪、细化、追踪/化简与断线连接，逐层输出 `.wl`/`.wp`

### 原生拓扑造区（双工作区方案，`tol>=0.2` 可用）

原生造区走**双工作区**方案，已真机跑通并与 MapGIS 真品对上：

- **A 工作区**（type=0 线）：载入 `.wl` 线数据，取得线工作区 id `idA`
- **B 工作区**（type=2 区）：接收 `_Topo(idA, idB, tol, tol)` 的造区结果，落盘为真 `.wp`
- 容差 `tol >= 0.2` 可用。`_Topo` 恒返回 1，**不能以返回值判成功**，须以 `.wp` 真实产出为准

实机比对（`temp/codex-bridge/comparison.json`）：`island` 原生 1 区 / 800 / 1 洞（洞面积 100）；`FRAM 1000.WL` 原生 1 区 / 225,616 / 1 洞（洞面积 786,240,000），与 MapGIS 真品**对称差 0、Hausdorff 0**。

> **废弃的是「单工作区裸内存调 Topo60 C API」那条路线，不是原生造区本身。** 早期 6 组参数组合全部失败（线工作区三组堆损坏 `0xC0000374`，区工作区三组 90 秒超时），止损记录见 [`docs/v2-p1-capi-postmortem.md`](docs/v2-p1-capi-postmortem.md)。**不要重试单工作区裸调。**

**与纯 Python 引擎的分工**：两个造区工具并存——`mapgis_topology_build_regions` 是旧入口（异步作业，**无 `engine` 参数**）；`mapgis_build_regions` 是双引擎入口，`engine=["python","native","auto"]` 三选一，默认 `python`，`engine=native` 指的就是后者。需要与 MapGIS 真品一致时须在 `mapgis_build_regions` 上指定 `engine=native` 并 `tolerance>=0.2`。v1.0 的纯 Python 引擎在**嵌套环**上会把内层环多建成独立区（`island` 得 2 区 / 900 而非 1 区 / 800；`FRAM 1000.WL` 得 841 区而非 1 区），这是已知缺陷，对齐真品必须用 `engine=native`。`nested_hole=strict|allow` 同样在 `mapgis_build_regions` 上。

### 不支持的：桌面 GUI 操控（v1.0 不做窗口自动化，留待 v2.0）

### 已知限制

1. **`pymapgis` 读取器只按 GBK 解码**：生僻字如 `𠮷`（U+20BB7）写入时字节正确（GB18030 四字节），但读回为空串。这是读取器缺陷，不是写入问题。常规中英文字段读写正常。
2. **纯 Python 引擎在嵌套环上多建内层区**：`shapely.polygonize` 把嵌套结构的内层环当成独立区，与 MapGIS 真品不一致（`island` 得 2 区 / 900，真品 1 区 / 800；`FRAM 1000.WL` 得 841 区，真品 1 区）。需要对齐真品时用 `engine=native`。这是 v1.0 已知缺陷，非读取器问题。
3. **属性写入的定长约束**：超长值会抛 `ERR_INVALID_ARGUMENT` 而不是截断。例如 200 个「中」写入 80 字节定长字段会报 `exceeds fixed byte length 80 (got 400 bytes in GB18030)`。这是刻意的安全设计。
4. **原生造区的容差下限**：`tol < 0.2` 时造区结果不稳定，须用 `tol>=0.2`。

---

## 依赖与环境

### Python 依赖

| 包 | 用途 |
|---|---|
| `mcp>=2.3,<3` | MCP 协议实现 |
| `pydantic>=2,<3` | 参数与返回值校验 |
| `mapgis2shp>=2.7.3,<3` | 提供 `pymapgis`，负责 `.wt`/`.wl`/`.wp` 原生格式读写 |
| `geopandas>=1.0` | 图层数据框与格式转换 |
| `shapely>=2.0` | 几何运算（缓冲、叠加、裁剪、造区） |
| `pyproj>=3.0` | 坐标系解析与重投影 |
| `pandas>=2.0` | 属性表处理 |
| `matplotlib>=3.8` | 柱状图、剖面曲线与版面渲染 |
| `Pillow>=10` | 图像读写与矢量化预处理 |
| `python-docx>=1.1` | `.docx` 报告生成与模板占位符替换 |
| `openpyxl>=3.1` | Excel `.xlsx` 读写与明码表互转 |

测试额外依赖：`pytest>=8,<9`、`pytest-asyncio>=0.24,<2`。

### MapGIS 6.7 环境（仅原生校验需要）

- 安装路径：`D:\GIS\mapgis67`（程序目录 `D:\GIS\mapgis67\Program`）
- 系统库目录：`D:\GIS\mapgis67\Slib`
- **授权**：需 `DogServer67.exe` 处于运行状态。启动由使用方在外部完成，服务不会自行拉起授权进程。
- 原生校验使用 32 位 Python 子进程，须先经 `prepare_nonx_x86_python` 生成非 NX 副本。
- 若 DogServer 已在外部运行、但进程探测受沙箱限制，可设 `MAPGIS_DOGSERVER_EXTERNAL=1` 跳过探测、直接使用已运行实例。

不做原生校验时，上述环境全部不需要。

---

## 测试

```bash
python -X utf8 -m pytest -q -p no:cacheprovider
```

`tests/conftest.py` 会为每次运行自动生成唯一的 basetemp 目录，无需手工传 `--basetemp`。

所有读写测试只操作 `tmp_path` 副本，原始样本（`sdk/samples/`、`temp/p1_fixtures/`）保持只读。

---

## 文档

| 文档 | 内容 |
|---|---|
| [`docs/environment.md`](docs/environment.md) | 本机环境事实（唯一权威来源） |
| [`docs/v2-analysis-contract.md`](docs/v2-analysis-contract.md) | 空间分析与几何运算契约 |
| [`docs/v2-p1-python-region-contract.md`](docs/v2-p1-python-region-contract.md) | 纯 Python 造区契约 |
| [`docs/v2-p1-capi-postmortem.md`](docs/v2-p1-capi-postmortem.md) | C API 裸内存造区的止损记录 |
| [`docs/v2-p1-topo-abi-archive.md`](docs/v2-p1-topo-abi-archive.md) | 拓扑 ABI 归档 |
| [`docs/v2-dual-engine-routing.md`](docs/v2-dual-engine-routing.md) | 双引擎路由契约 |
| [`docs/v2-native-interface-contract.md`](docs/v2-native-interface-contract.md) | 原生接口契约（证据账本） |
| [`docs/v2-test-runbook.md`](docs/v2-test-runbook.md) | 测试跑法 |
| [`HANDOFF.md`](HANDOFF.md) | 交接说明（架构、决策、踩坑） |

---

## 许可证

MIT
