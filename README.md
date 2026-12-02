# MapGIS 6.7 MCP

纯 Python 实现的 MapGIS 6.7 MCP 服务：**无需安装 MapGIS 6.7、无需加密狗、无需 32 位环境或 C++ 编译工具**，开箱即用。

## 核心能力

- **真实只读与查询**：`mapgis_inspect_layer`、`mapgis_query_features`（支持 `where` 条件、空间 `bbox` 过滤与分页）、`mapgis_get_crs`
- **标准格式导出与重投影**：`mapgis_export_standard`（GeoPackage `.gpkg` / GeoJSON `.geojson` / Shapefile `.shp` 原子写入）、`mapgis_reproject_layer`
- **原生属性写回**：`mapgis_update_attributes` 支持直接修改 `.wt`（点）、`.wl`（线）、`.wp`（区）属性字段（含中文字段与 GB18030 定长校验），支持 `dry_run` 与另存为新文件。

## 快速安装

```powershell
python -m pip install -e ".[test]"
```

## MCP 客户端配置示例（stdio）

```json
{
  "mcpServers": {
    "mapgis67": {
      "command": "mapgis-mcp",
      "args": ["--transport", "stdio"],
      "env": {
        "MAPGIS_MCP_WORKSPACES": "D:\\GIS\\mapgis67\\sample"
      }
    }
  }
}
```

## 运行测试

```powershell
python -m pytest -q
```
