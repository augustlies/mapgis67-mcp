# MapGIS 6.7 MCP 纯 Python 开发契约

唯一施工目录：`D:\AI Playground\mapgis67-mcp`。

## 本地开发基准

1. **纯 Python 单进程架构**：唯一入口 `src/mapgis_mcp/server.py`（`stdio` / `http`）经 `local_backend.py` 调用 `pymapgis`、`native_writer.py` 与 `topology.py`；严禁引入 MapGIS 6.7 运行时、加密狗、32 位 Python 或 COM/C++ 依赖。
2. **测试与副本隔离**：严禁修改原始测试样本（`sdk/samples/` 与 pymapgis 内置 `LDZOFBB002.WP`）。所有读写测试一律拷贝到 `temp/` 或 pytest `tmp_path` 副本执行，以 `pytest` 实跑结果为准。
3. **编码与有效记录**：外层全 UTF-8；MapGIS 边界严格执行 `UTF-8 ↔ GB18030` 双向显式转换；软删除写 `active_flag = 0`（或区拓扑表清零）。
4. **原子发布**：写入与导出先写同目录隐藏临时文件，再用 `os.replace` 原子重命名；失败时保全原件且无 `.tmp` 残留。
