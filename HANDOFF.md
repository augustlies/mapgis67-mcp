# MapGIS 6.7 MCP — 开发交接（本地 Windows 单机版）

更新日期：2026-12-02
仓库：`D:\AI Playground\mapgis67-mcp`（分支 `master`）

## 架构概览

- **64 位 MCP 控制面**：`src/mapgis_mcp/server.py` + `local_backend.py`（`pymapgis` 只读/导出）+ `bridge_client.py`（转发原生读写至本机 `127.0.0.1` 32 位 Worker）。
- **32 位 COM/DLL Worker**：单线程 STA 队列，监听 `127.0.0.1:18765`，负责 `DogServer67.exe` 存活检查与拉起、Win32 弹窗看门狗、以及 MapGIS 6.7 COM 真实读写。
- **签名索引**：`docs/com_signatures.json`（由 32 位 Python 从本机 MapGIS 6.7 TypeLib 解码导出）。

## 常用本地命令

```powershell
# 全量测试
C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```
