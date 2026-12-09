# 交接说明（HANDOFF）

面向接手 MapGIS 6.7 MCP 的开发者。这份文档讲的是「为什么是这样」而不是「怎么用」——怎么用看 [`README.md`](README.md)。

---

## 1. 架构分层

```
MCP 客户端
    │
    ▼
server.py                      ← 只做 MCP 协议路由 + 参数/工作区校验
    │                            31 个 @server.tool，每个函数体只有一行 execute(...)
    ▼
local_backend.py               ← 唯一分发点 _dispatch_sync
    │                            按 method 字符串分派，只解包参数，不写业务逻辑
    ▼
analysis.py                    ← 空间分析实现（buffer/overlay/clip/stats/spatial_join/
topology.py                      build_regions/import/export/field_stats/clean/update_geom）
native_writer.py               ← 原生格式写入、备份、原子发布
    │
    ▼
native_verify.py               ← 32 位原生读回校验（仅校验，不生产）
```

**分层铁律**：

- `server.py` **禁止**出现任何业务逻辑。新增能力时，它只允许「参数声明 + 一行 `execute(...)` 转发」。有测试 `tests/test_v1_mcp_tools_contract.py::test_architecture_server_py_is_routing_only` 会静态检查这一点（AST 解析，检查禁止的 import 与函数体 token）。
- 所有实现收口在 `local_backend.py` 及以下子模块。
- `_dispatch_sync` 里每个分支只做参数解包 + 调用实现函数 + 统一返回 `{"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": ...}`。

**各模块职责**：

| 模块 | 职责 |
|---|---|
| `server.py` | MCP 工具定义、参数类型声明、`ToolAnnotations`、转调 `local_backend` |
| `local_backend.py` | `_dispatch_sync` 分发、图层读取（`_open_layer`）、CRS 解析（`_resolve_crs_param`）、写入路径决策（`_resolve_write_path`）、原子导出（`_atomic_export_gdf`） |
| `analysis.py` | 缓冲区、叠加、裁剪、统计、空间挂接、造区包装、格式导入导出、字段统计、属性清洗、几何更新 |
| `topology.py` | 拓扑检查（`check_topology`）、造区预览（`build_regions_preview`）、造区落盘（`build_regions`） |
| `native_writer.py` | 原生格式写入、`backup_before_replace` 备份、`append_features`/`delete_features`/`update_native_attributes` |
| `native_verify.py` | `verify_native_readback`：32 位子进程内用原生 `_LoadAFile` 读回并报要素数 |
| `worker_host.py` / `worker_runtime.py` | 32 位宿主启动、非 NX 副本准备、GIS 环境变量注入、弹窗看门狗 |
| `p1_region_build.py` | P1 阶段的 **单工作区** C API 裸内存探针集合（**该路线已废弃，仅作取证存档**；可用的是 3.4 节的双工作区方案） |
| `models.py` | pydantic 请求/响应模型 |
| `errors.py` | `MapGISError` 与错误码常量 |
| `path_policy.py` | 路径策略与越界检查 |

---

## 2. v2.0 桌面接管预留

这是用户明确定死的架构约束，v1.0 必须为它留好位置。

**核心设计**：`local_backend._dispatch_sync` 是**唯一分发点**。v2.0 要接管 MapGIS 桌面端（Win32 自动化或进程内桥接）时：

1. 新建 `src/mapgis_mcp/desktop_backend.py`，实现与 `local_backend` 相同的 `_dispatch_sync(method, params)` 签名
2. 在分发层按 `params["backend"]`（或全局配置）选择走 `local_backend` 还是 `desktop_backend`
3. **`server.py` 的 31 个工具签名与 `ToolResult` 契约保持向后兼容**

这样做的收益：MCP 客户端侧完全无感，不需要重新配置或升级客户端；两条后端可并存，按调用逐个切换。

**实现时注意**：

- 现有 `_dispatch_sync` 已有 `backend` 参数的雏形（返回值里带 `"backend": "pymapgis"`），v2.0 沿用即可
- 双引擎路由的既有约定见 [`docs/v2-dual-engine-routing.md`](docs/v2-dual-engine-routing.md)
- 不要让 `desktop_backend` 的实现细节反向污染 `local_backend`；两者只共享 `models.py` 与 `errors.py`

**不要做的事**：不要把桌面自动化逻辑塞进 `server.py` 或 `local_backend.py`。前者违反分层铁律（有测试拦），后者会让纯 Python 路径变得不可测。

---

## 3. 关键决策与止损记录

### 3.1 为什么放弃 C API **单工作区**裸内存造区

P0/P1 阶段曾尝试直接调用 MapGIS 6.7 的原生 C 导出：构造 `C60_WorkArea` 对象 → `_OpenArea` → `_LoadAFile` → `AutoLinkLine` → `_TopoCheck` → `_AutoMakeRegion` → `_SaveAFile`。

**结果：6 组参数组合全部失败。**

| 组 | 工作区类型 | param2 传 | `_LoadAFile` | `AutoLinkLine` |
|---|---|---|---|---|
| T0_node / T0_tmp / T0_0 | 线（类型码 0） | node / tmp / 0 | 成功（读出 3 条线） | **堆损坏 `0xC0000374`** |
| T2_node / T2_tmp / T2_0 | 区（类型码 2） | node / tmp / 0 | **90 秒超时** | — |

**两个决定性结论**：

1. `AutoLinkLine` 的崩溃与 `param2` 无关（三种传法全崩），说明函数内部依赖某个我们没能构造出来的运行时状态
2. 区工作区（类型码 2）无法装载 `.wl` 线数据，所以「在线工作区里造区」这条路本身不成立

**期间还澄清了一个关键结构**（详见 [`docs/v2-p1-topo-abi-archive.md`](docs/v2-p1-topo-abi-archive.md)）：

- 全局链表 `0x1008D898` 里的节点是 `_OpenArea` 内核用 `operator_new(0xF77)` 分配的 3959 字节**真 `C60_WorkArea`**（`+0x00` 是 u16 ID、`+0x08` 是 next、`+0xACD` 是类型码）
- 但 `_OpenArea` 把 `ai` 写进的是**调用方传进来的缓冲区** `this+0x0E`，`is_open` 写进 `this+0x10`
- `_LoadAFile` 只读 `this+0x0E` 当 `ai`，其余完全不用 `this`
- 所以「链表节点」和「调用方缓冲区」是两具不同的对象，`_LoadAFile` 认后者、拓扑函数认前者

完整止损记录：[`docs/v2-p1-capi-postmortem.md`](docs/v2-p1-capi-postmortem.md)。**不要再重试「单工作区裸调」这条路**。

> **范围限定（2026-12-07 补）**：本节放弃的是「一个工作区里既载线又造区」的裸调路线。后续用**双工作区**（A 线工作区 type=0 + B 区工作区 type=2，`_Topo(idA, idB, tol, tol)`，`tol>=0.2`）已成功产出真 `.wp` 并与 MapGIS 真品对上，**原生造区本身可用**。见 3.4 节。

### 3.2 为什么改成「纯 Python 造区 + 原生读回校验」

用户拍板的新验收定义：

> 纯 Python 造区产出 `.wp`，经 `pymapgis` 与 32 位原生 `_LoadAFile` **双重读回**验证通过。

理由：

- 造区算法（`shapely.polygonize`）本身不依赖 MapGIS，纯 Python 完全能实现
- `.wp` 格式已被 `pymapgis` 正确实现，产出的头部常量与 MapGIS 原生样本**逐字节一致**（`` `D23 `` / `[8]=2` / `[12]=657` / `[16]=16`）
- 原生内核仍然参与，但只做「MapGIS 认不认这个文件」的校验，风险可控
- 不阻塞 P2/P3

**这个决策的关键前提**：`.wp` 头部常量必须与原生样本一致，否则原生 `_LoadAFile` 会拒绝。这一点已用本机原生样本（`FRAM 1000.WP`、`LDZOFBB002.WP`）逐字节比对确认。

> **2026-12-07 现状更新**：本节是 v1.0 的决策记录，原文保留。后续双工作区方案已证明原生造区**可用**（`tol>=0.2`，`island` 与 `FRAM 1000.WL` 均与 MapGIS 真品对称差 0、Hausdorff 0），完整实测见 [`docs/v2-p1-acceptance-plan.md`](docs/v2-p1-acceptance-plan.md) 与 `temp/codex-bridge/comparison.json`。现状是**两者并存**：纯 Python 引擎仍是 MCP 工具的默认造区路径，原生造区作为可选引擎（`engine=native`）提供；纯 Python + 原生读回校验这条链路**依然有效**，不因原生造区可用而失效。

### 3.3 为什么不继续深挖 `AutoLinkLine`

用户定的止损规则：最后一轮不通过就立即停止深挖，转降级方案。已触发并执行。

`Topo60!100128C0`（`_ClearTopo`）内部大量使用 `unaff_ESI`/`unaff_EDI`/`unaff_EBX`/`unaff_EBP`（REA/Ghidra 无法解析的寄存器变量），意味着这些寄存器由**调用者上下文**决定。继续挖的边际收益很低，而已归档的信息足够说明「这条路在当前信息下不可解」。

### 3.4 原生造区：双工作区方案（2026-12-07 补）

单工作区裸调失败后，改用**双工作区**方案并已验证可用。

| 工作区 | 类型 | 职责 |
|---|---|---|
| A | 线（type=0） | `_LoadAFile` 载入 `.wl` 线数据，取得短整 `idA` |
| B | 区（type=2） | 接收 `_Topo(idA, idB, tol, tol)` 的造区结果，`_SaveAFile` 落盘 `.wp` |

**关键判据**：

- `_Topo(a, b, tol, tol)` **恒返回 1**，不能以返回值判成功；以 `.wp` 真实产出为成功依据
- 容差 `tol >= 0.2` 可用，低于 0.2 结果不稳定

**与 MapGIS 真品的实测比对**（证据 `temp/codex-bridge/comparison.json`，详见 [`docs/v2-p1-acceptance-plan.md`](docs/v2-p1-acceptance-plan.md)）：

| 样本 | 原生结果 | 真品读回 | 结论 |
|---|---|---|---|
| `island` | 1 区 / 800 / 1 洞（洞 100） | 1 区 / 800 / 1 洞（洞 100） | 对称差 0、Hausdorff 0 |
| `FRAM 1000.WL` | 1 区 / 225,616 / 1 洞（洞 786,240,000） | 1 区 / 225,616 / 1 洞（洞 786,240,000） | 对称差 0、Hausdorff 0 |
| `rect3` | 3 区 / 各 100 | 无真品（`truth_authority=unavailable`） | 原生与 v1.0 均为 3 区，无嵌套差异 |

**纯 Python 引擎的已知缺陷**：v1.0 的 `shapely.polygonize` 在**嵌套环**上会把内层环多建成独立区——`island` 得 2 区 / 900（真品 1 区 / 800），`FRAM 1000.WL` 得 841 区（真品 1 区）。这是 v1.0 引擎缺陷，不是读取器问题。因此**对齐真品必须用 `engine=native`**。

**MCP 层现状**：`mapgis_build_regions`（双引擎入口）支持 `engine=["python","native","auto"]`（默认 `python`）与 `nested_hole=["strict","allow"]`（默认 `strict`），两个开关均已贯通到工具层；旧入口 `mapgis_topology_build_regions` 仅走 Python 引擎（支持 `async_mode` 异步作业）。

---

## 4. 测试跑法

### 标准命令

```bash
python -X utf8 -m pytest -q -p no:cacheprovider
```

**不需要手工传 `--basetemp`**。`tests/conftest.py` 会为每次运行自动生成唯一 basetemp 目录（`temp/pytest-basetemp-<唯一后缀>`），避免并发或残留导致的 `PermissionError [WinError 32]`。

### 跑单个测试文件

```bash
python -X utf8 -m pytest tests/test_analysis.py -q -p no:cacheprovider
```

### 原生校验相关测试

需要 32 位 MapGIS 6.7 环境与运行中的 `DogServer67.exe`。若 DogServer 已在外部启动但进程探测受限制，设环境变量：

```powershell
$env:MAPGIS_DOGSERVER_EXTERNAL = "1"
```

### 已知的测试环境坑

- 沙箱内 `tasklist` 可能被拒 → `native_verify` 的 DogServer 探测会返回 `ERR_DOGSERVER_PROBE_DENIED`，用上面的环境变量绕过
- 首次运行可能因 `__pycache__` 与 `.pytest_cache` 状态异常报 `PermissionError`，清掉重跑即可

---

## 5. 踩坑清单

### codex 施工通道

1. **非交互 `codex exec` 必须加 `--config 'approval_policy="never"'`**。新版默认 `on-request`，非交互模式下会静默拒绝工具调用，表现为「跑了但什么都没做」。
2. **不要让它读 `C:\Users\ASUS\.codex\**`**。曾在加载 `skills/ponytail/SKILL.md` 时因沙箱外路径被拒而中断整轮工作。
3. **派单开头写绝对禁令**：禁止调用 MCP 工具（`agy-bridge/*`、`deep_search` 等）、禁止联网检索。曾因 `agy-bridge/deep_search` 触发 `MCP tool call requires approval, but approval policy is never` 卡死。
4. **`apply_patch` 在 `.bat` 包装下失效**（`Invalid patch: The last line of the patch must be '*** End Patch'`）。改用 `[System.IO.File]::WriteAllText($path, $content, (New-Object System.Text.UTF8Encoding($false)))`。
5. **派单 md 必须 UTF-8 无 BOM**，且用 `[System.IO.File]::ReadAllText($path, [System.Text.Encoding]::UTF8)` 送 stdin。用 `Get-Content -Raw` 会让模型看到乱码。
6. **`--add-dir` 只给实际存在的目录**。本机不存在 `pythoncore-3.14-64`，写进派单会导致沙箱外路径解析失败。

### 沙箱与进程

7. **沙箱内 `tasklist`/`taskkill` 可能返回「拒绝访问」**，导致探针误判 DogServer 未运行。用 `MAPGIS_DOGSERVER_EXTERNAL=1` 直接使用外部实例。
8. **`DogServer67.exe` 会变成孤儿进程并循环发声**。真机探针严禁 `ensure_dogserver(launch=True)`；DogServer 由操作方在外部启动，探针只用已运行实例，收尾核对无残留。

### MapGIS 相关

9. **本机有两份 MapGIS 6.7 安装**：`D:\GIS\mapgis67`（2005-04 构建）与 `D:\AI Playground\GIS\mapgis67`（2005-11 构建）。两份 `bas60.dll` 大小相同但 **843/859 个 ordinal 的 RVA 不同**（低区普遍差 `0x20`）。宿主通过 `_mapgis_root()` 的路径回退序**确定性加载 `D:\GIS` 那份**，跨版本引用反汇编地址前必须先确认加载的是哪一份。
10. **`GIS_ENV` 里的 SLIB 默认指向不存在的 `C:\TOOLS\MAPGIS67\SLIB`**。`_prepare_gis_env()` 会在进程内注入正确路径（`D:\GIS\mapgis67\Slib`）覆盖它，不要依赖 `MCONFIG.GIS` 的原始值。
11. **GB18030 定长字段超长必须报错而非截断**。`native_writer._encode_field_value` 已实现严格编码，超长抛 `ERR_INVALID_ARGUMENT`。

### 数据与格式

12. **`pymapgis` 读取器只按 GBK 解码**，生僻字（如 `𠮷` U+20BB7）写入字节正确但读回空串。这是读取器缺陷，已知限制，不要在写入侧「修」它。
13. **原生 `.wp` 头部常量必须逐字节匹配**：`` `D23 `` / `[8]=2` / `[12]=657` / `[16]=16`。`.wl` 是 `` `D21 ``/0/657/16，`.wt` 是 `` `D22 ``/1/657/16。头部不对原核会拒绝读取。

---

## 6. 文档索引

### `docs/` 根目录

| 文件 | 作用 |
|---|---|
| `environment.md` | 本机环境事实（硬件、系统、Python、工具链、MapGIS 安装状态）——**唯一权威来源**，其他文档只链接不复述 |
| `v2-analysis-contract.md` | 空间分析与几何运算的完整契约（输入/输出/异常/验收判据） |
| `v2-p1-python-region-contract.md` | 纯 Python 造区的输入输出契约与验收判据 |
| `v2-p1-capi-postmortem.md` | **单工作区 C API 裸内存造区的止损记录**（6 组实测矩阵、双对象分工、不要重试清单） |
| `v2-p1-topo-abi-archive.md` | 拓扑/造区静态分析归档（三个函数的最终参数形态、类型码表、COM 结论） |
| `v2-p1-region-build-design.md` | P1 造区端到端设计（初版，历史参考） |
| `v2-p1-acceptance-plan.md` | P1 验收方案与用例矩阵 |
| `v2-p1-abi-notes.md` | P1 ABI 取证笔记（约 223 KB，含大量反汇编证据） |
| `v2-p1-com-surface.md` | COM 接口面调研（IAi / IWorkArea / 270 个类型） |
| `v2-p2-abi-notes.md` | P2（图形参数与 `.mpj`）ABI 笔记 |
| `v2-p2-acceptance-plan.md` | P2 验收方案 |
| `v2-p2-graphic-params-and-mpj-design.md` | P2 图形参数与工程文件设计 |
| `v2-p3-acceptance-plan.md` | P3 验收方案 |
| `v2-p3-projection-clip-export-design.md` | P3 投影变换与裁剪出图设计 |
| `v2-native-interface-contract.md` | 原生接口契约（约 1.19 MB 证据账本，导出符号 + COM 方法逐项） |
| `v2-dual-engine-routing.md` | 双引擎路由契约（纯 Python / 原生各负责什么） |
| `v2-codex-channel.md` | codex 施工通道说明（命令模板、并发槽位、已知噪音） |
| `v2-test-runbook.md` | 测试跑法速查 |

### `docs/` 子目录

| 目录 | 内容 |
|---|---|
| `docs/research/` | 逆向工程取证产物：PE 导出/导入表、TypeLib 解码结果（JSON）、本机盘点报告 |
| `docs/status/` | 阶段性状态快照 |
| `docs/history/` | 历史文档（V1 纯 Python 阶段） |

### 关键研究产物

| 文件 | 说明 |
|---|---|
| `docs/research/r2-local-evidence/typelib-decoded-msft.json` | 11 个组件的 TypeLib 解码结果（含全部接口方法表） |
| `docs/research/r2-local-evidence/comtypes-typelib-crosscheck.json` | 用 comtypes 交叉验证的解码结果（含 `vtable_offset`） |
| `docs/research/pe-typelib-resources-2026-11-30.json` | 哪些 PE 内嵌了 TypeLib 资源 |
| `temp/rea-decomp/` | REA 全量反编译产物（`bas60` 2996 个函数、`Topo60` 389 个函数的伪代码）；用 `temp/rea_lookup.py` 检索 |

---

## 附：v1.0 遗留事项

按优先级排列，供 v2.0 规划参考：

1. ~~**MCP 层参数缺口**：`mapgis_update_attributes` / `mapgis_append_features` 缺 `overwrite`；`mapgis_delete_features` 缺 `output_path` 与 `overwrite`。~~ **已补齐（2026-12-06）**：三个写工具均已支持 `output_path` 与 `overwrite`。
2. ~~**原生拓扑造区**：C API 路线已判定不可解并归档。若 v2.0 要做真机造区，建议走桌面自动化（挂 `desktop_backend.py`）而不是继续逆推 C 导出。~~ **已解决（2026-12-07）**：双工作区方案（`tol>=0.2`）已真算出 `.wp` 并与 MapGIS 真品对称差 0、Hausdorff 0，见 3.4 节。已归档的是「单工作区裸内存调 Topo60 C API」，不是原生造区本身。
3. **`pymapgis` GBK 解码限制**：需上游修复读取器，本地不做规避。
4. **P2/P3 能力**：图形参数批处理、`.mpj` 工程读写、投影变换、裁剪出图——设计与 ABI 已备齐（见对应 docs），尚未实现为 MCP 工具。
