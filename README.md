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
python -m mapgis_mcp.server --transport stdio
```

也可以用安装后生成的可执行入口：

```bash
mapgis-mcp --transport stdio
```

### MCP 客户端配置

在 MCP 客户端的配置文件中加入（路径按实际安装位置调整）：

```json
{
  "mcpServers": {
    "mapgis67": {
      "command": "python",
      "args": ["-m", "mapgis_mcp.server", "--transport", "stdio"],
      "cwd": "D:\\AI Playground\\mapgis67-mcp"
    }
  }
}
```

Windows 上建议显式指定虚拟环境解释器的绝对路径，避免客户端解析到系统 Python。

---

## 工具清单（18 个）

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

「写（新文件）」表示默认另存新文件，不覆盖原图。三个写工具 `mapgis_update_attributes`、`mapgis_append_features`、`mapgis_delete_features` 均支持 `output_path` 与 `overwrite`；显式原地写（`overwrite=True`）会自动生成 `.bak` 备份。`mapgis_build_regions` 另有 `must_differ` 保护，输入输出路径不得相同。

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
| `pandas>=2.0` | 属性表处理 |

`pyproj` 由 `geopandas` 传递依赖引入，代码中通过 `GeoDataFrame.to_crs()` 间接使用，未直接 `import pyproj`。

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
