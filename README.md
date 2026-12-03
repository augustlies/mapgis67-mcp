# MapGIS 6.7 MCP

纯 Python 的 MapGIS MCP 服务，提供本地数据诊断、查询、标准格式导出及 `.wt/.wl/.wp` 编辑与拓扑能力。

## 环境要求

- Python `>= 3.11`
- 纯 Python 零原生依赖：无需安装 MapGIS 6.7、加密狗、32 位 Python 或 C++ 编译工具。

## MCP 工具

当前支持 **11/12** 项工具：

- **诊断与只读查询**：`mapgis_diagnose`、`mapgis_inspect_layer`、`mapgis_query_features`（`where` / `bbox` 过滤与分页）、`mapgis_get_crs`。
- **导出与重投影**：`mapgis_export_standard`（`.gpkg` / `.geojson` / `.shp` 原子写入）、`mapgis_reproject_layer`（输出到标准格式）。
- **原生 `.wt` / `.wl` / `.wp` 读写**：`mapgis_update_attributes`（中文字段与 GB18030 定长校验，支持 `dry_run`、另存或原地原子更新）；`mapgis_append_features`（点/线/区追加与新建）；`mapgis_delete_features`（`compact=True` 压缩删除，`compact=False` 软删除）。
- **空间拓扑**：`mapgis_topology_check` 只读检查 `dangles`、`self_intersections`、`micro_short_lines`、`overlapping_arcs`；`mapgis_topology_build_regions` 当前只提供只读预览，返回 `status="preview_only"`，统计成区数与未闭合残线，尚未落盘 `.wp`。

### 尚未支持

`mapgis_get_job_status`：本地纯 Python 后端暂不支持异步作业轮询，调用返回 `ERR_INVALID_ARGUMENT`。

## 安装与启动

```bash
python -m pip install -e ".[test]"
mapgis-mcp --transport stdio
```

可通过 `MAPGIS_MCP_WORKSPACES` 配置可访问工作区，例如 Windows 路径 `D:\\GIS\\mapgis67\\sample`。MCP 客户端 stdio 配置示例：

```json
{
  "mcpServers": {
    "mapgis67": {
      "command": "mapgis-mcp",
      "args": ["--transport", "stdio"],
      "env": {"MAPGIS_MCP_WORKSPACES": "D:\\GIS\\mapgis67\\sample"}
    }
  }
}
```

## 运行测试

```bash
python -m pytest -q -p no:cacheprovider
```
