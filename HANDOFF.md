# MapGIS 6.7 MCP — 开发交接

更新日期：2026-12-03  
仓库：`D:\AI Playground\mapgis67-mcp`（分支 `master`）

## 架构概览

- **纯 Python MCP 控制面与本地后端**：`src/mapgis_mcp/server.py` 提供 MCP 工具入口，支持 `stdio` / `http`，调用 `src/mapgis_mcp/local_backend.py`；默认直连本地后端，无需 bridge 或 Worker。
- **纯 Python 读写与拓扑引擎**：`pymapgis` 提供 `mapgis2shp` 只读与标准格式导出；`src/mapgis_mcp/native_writer.py` 实现 `.wt/.wl/.wp` 原生属性写回、要素追加与删除及原子发布；`src/mapgis_mcp/topology.py` 提供 `check_topology` 与 `build_regions_preview`。
- **历史遗留模块（仅作协议兼容测试）**：`bridge_client.py` / `real_bridge.py` / `mock_bridge.py` / `worker_host.py` 等仅在 `MAPGIS_BACKEND=bridge` 时用于历史协议契约测试，默认纯 Python 路线不启用。

## 常用本地命令

```powershell
$PY = "C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe"
# 全量测试
& $PY -m pytest -q -p no:cacheprovider
# 包导入自检
$env:PYTHONPATH = "src"
& $PY -c "import mapgis_mcp, mapgis_mcp.server, mapgis_mcp.topology, mapgis_mcp.native_writer; print('IMPORT_OK')"
# CLI 帮助
& "C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\mapgis-mcp.exe" --help
```
