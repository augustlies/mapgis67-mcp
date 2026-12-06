# MapGIS 6.7 MCP V2 双引擎路由契约（P0 → P3）

> 版本：V2-P0（2026-12-03）  
> 适用范围：`src/mapgis_mcp/server.py`、`src/mapgis_mcp/local_backend.py`、`src/mapgis_mcp/bridge_client.py` 与本机 32 位 x86 MapGIS 6.7 宿主进程

## 1. 总体路由原则

1. **V1 纯 Python 能力零回退**：所有 V1 既有工具（`diagnose`、`inspect_layer`、`query_features`、`get_crs`、`export_standard`、`reproject_layer`、`update_attributes`、`append_features`、`delete_features`、`topology_check`、`topology_build_regions(preview_only)`）默认在 `MAPGIS_BACKEND=local` 下直接走 `pymapgis` / `native_writer` / `topology.py`，保证零外部依赖和全绿基线。
2. **双引擎协同模式（`MAPGIS_BACKEND`）**：
   - `local`（默认）：纯 Python 引擎；当后续参数显式请求真机内核（如 `backend="sdk"` 或 `use_sdk=True`），或调用仅 32 位真机支持的动作时，按路由规则转交本机 32 位 x86 宿主。
   - `hybrid`（V2 推荐运行态）：快读/导出/基础属性更新优先走 V1 纯 Python；真机内核能力（P0 探活、`backend="sdk"`、P1 真拓扑造区落盘 `.wp`、P2 图元参数/工程 `.mpj`、P3 原生投影/裁剪）经 `127.0.0.1` 回环转发至 32 位 x86 宿主。
   - `bridge` / `mock`：保留用于 JSON-RPC 协议契约测试，行为不变。

## 2. P0~P3 路由矩阵

| 方法 / 工具 | `local` (V1 默认) | `hybrid` (V2 双引擎) | 32 位 x86 宿主命令 |
|---|---|---|---|
| `mapgis.diagnose` | 本进程诊断 (`backend="pymapgis"`) | `check_dongle=True` 或显式 `sdk` 时附带 32 位宿主探活（`bas60.dll` / `vbW60Area.dll`、`DogServer67.exe`、弹窗看门狗状态）；不可用时返回 `ERR_BRIDGE_UNAVAILABLE` / `ERR_SDK_DONGLE_NOT_FOUND` | `diagnose` / `ping` |
| `mapgis.inspect_layer` | `backend="auto"\|"python"` 走 `pymapgis`；`backend="sdk"` 报错 | `backend="sdk"` 转 32 位宿主；`auto`/`python` 走 `pymapgis` | `inspect_layer` |
| `mapgis.query_features` / `get_crs` / `export_standard` | `pymapgis` | `pymapgis` | — |
| `mapgis.update_attributes` / `append_features` / `delete_features` | `native_writer.py` | 默认 `native_writer.py`，`backend="sdk"` 时转 32 位宿主 | `update_attributes` / `append` / `delete` |
| `mapgis.topology_check` | `topology.py` | 默认 `topology.py`，`backend="sdk"` 转 32 位宿主 | `topology_check` |
| `mapgis.topology_build_regions` | P0 维持 `preview_only` | P1 起接入 32 位真拓扑造区并原子输出 `.wp` | `topology_build_regions` |
| P2 图元参数 / `.mpj` 批处理（待扩） | — | 转 32 位宿主 | `project_*` / `style_*` |
| P3 原生投影 / 裁剪出图（待扩） | `reproject_layer` 仅支持标准格式 | 含 `.wt/.wl/.wp` 原生输出走 32 位宿主 | `reproject_layer` / `clip_layer` |
| `mapgis.get_job_status` | `ERR_INVALID_ARGUMENT` | 转 32 位宿主 / 异步作业表 | `get_job_status` |

## 3. 安全护栏与 P0 回归基线

1. **进程与位宽边界**：64 位 Python 控制面严禁直接 `ctypes.WinDLL` 加载 32 位 `bas60.dll`/`vbW60Area.dll`，必须通过 `127.0.0.1` 回环 JSON-RPC（`bridge_client` 或标准输入输出帧）调用独立 x86 宿主。
2. **授权与防弹窗**：x86 宿主每次真实 DLL 调用前后受 `DogServer67.exe` 存活检查与 Win32 异常弹窗看门狗（`WorkerHost` / 宿主内置桌面窗体拦截）保护，严禁调用 `_nInputFileName`、`_MyInputFileName`。
3. **测试隔离**：所有真机探活与未来 P1~P3 写入回归测试均在 `tmp_path` 样本副本上运行，验证 `simulated=False`、超时不卡死、`ERR_MODAL_DIALOG_BLOCKED` 拦截行为及原始样本 SHA-256 不变。
