# MapGIS 6.7 MCP — 开发交接（单机版）

更新日期：2026-12-02
仓库：`D:\AI Playground\mapgis67-mcp`（分支 `master`；本机环境事实见 [docs/environment.md](docs/environment.md)，红线与里程碑见 [AGENTS.md](AGENTS.md)）

## 一句话现状

项目已从已放弃的 Linux→Windows 跨机架构重置为 **Windows 本机单机模式**：R1 真实只读与标准格式导出后端（进程内 `pymapgis`）已落地并通过全量 `69 passed`（0 skipped）与真实点/线/面样本端到端校验（[r1-local-mvp-evidence.json](docs/research/r1-local-mvp-evidence.json)）。原生 `.wt/.wl/.wp` 写回与拓扑工具在 `R2` 写入路线判定完成前诚实返回 `ERR_INVALID_ARGUMENT`。

## 当前可用能力（`MAPGIS_BACKEND=local`，默认）

- `mapgis_diagnose`：返回当前进程 PID、桌面 Session ID、`backend: "pymapgis"`、`simulated: false`。
- `mapgis_inspect_layer`：读取 `.wt/.wl/.wp` 的几何类型、要素数、字段定义、bbox、CRS 摘要。
- `mapgis_query_features`：支持白名单 `where` 表达式（含中文字段）、`bbox` 相交过滤、分页与 GeoJSON 几何输出。
- `mapgis_get_crs`：返回嵌入式投影信息；缺失 CRS 时如实返回 `null` 说明。
- `mapgis_export_standard`：原子写出 `.gpkg`、`.geojson`、`.shp`（保留源文件只读）。
- `mapgis_reproject_layer`：支持重投影输出到 `.gpkg`/`.shp`/`.geojson`；目标为原生 `.wt/.wl/.wp` 时诚实拒绝。

## 即用的 MCP 客户端配置（stdio）

在支持 MCP 的客户端中填入以下配置，将 `MAPGIS_MCP_WORKSPACES` 设为允许访问的数据目录（多个目录用 `;` 分隔）：

```json
{
  "mcpServers": {
    "mapgis67": {
      "command": "C:\\Users\\ASUS\\AppData\\Local\\mapgis67-mcp\\venv\\Scripts\\mapgis-mcp.exe",
      "args": ["--transport", "stdio"],
      "env": {
        "MAPGIS_MCP_WORKSPACES": "D:\\AI Playground\\mapgis67-mcp\\sdk\\samples;D:\\GIS\\mapgis67\\sample"
      }
    }
  }
}
```

## 常用本地验证命令

```powershell
# 全量测试（含 68 项桥接/契约测试 + 本地 pymapgis 端到端测试）
C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe -m pytest -q -p no:cacheprovider

# R1 真实样本（点/线/面）stdio 端到端验收，生成 docs/research/r1-local-mvp-evidence.json
C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe scripts/verify_r1_local.py
```

## 下一步

1. **R0 需求收敛**：请项目所有者确认 3–5 个日常使用场景及样本文件，并拍板是否**必须**写回原生 `.wt/.wl/.wp`（还是导出 GPKG/SHP 在 MapGIS 中导入即可），以及明确 `DogServer67.exe` / MapGIS 安装的授权边界。
2. **在 AI 客户端实测 R1**：用上方 `stdio` 配置接入客户端，对 `D:\GIS\mapgis67\sample` 图层执行查询和导出。
3. **R2 写入路线判定（限时 1 天）**：若 R0 确认需要原生写回，改造 `scripts/probe_mapgis_com_typelibs.py` 按文件路径提取已回收的 11 个内嵌 `TYPELIB` 接口元数据（结合 `bas60.dll`/`vbW60Area.dll` 导出与本地 CHM/HLP），产出 `docs/research/write-path-decision.md`（明确 Go / No-Go）。
