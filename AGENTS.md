# MapGIS 6.7 本地 Windows MCP 开发契约

唯一施工目录：`D:\AI Playground\mapgis67-mcp`。

## 本地开发基准

1. **双进程单机架构**：
   - **64 位 Python MCP 控制面**（`C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv`）：运行 `mapgis-mcp`（`stdio` / `http`），默认支持 `pymapgis` 只读/导出，并将原生读写与拓扑请求转发至本机 `127.0.0.1` 回环桥接。
   - **32 位 Python COM/DLL Worker**（x86，单线程 STA 队列，监听 `127.0.0.1`）：负责初始化 32 位 COM（`CoInitialize` STA）、加载/调用 MapGIS 6.7 COM 组件与导出 DLL。
2. **本地授权**：依赖 MapGIS 6.7 安装目录下的 `DogServer67.exe` 运行；Worker 启动时检查 `DogServer67.exe` 进程存活，未运行则自动拉起，无需启动系统服务 `MapGIS Licence Service`。
3. **测试与副本隔离**：严禁修改原始测试样本（`sdk/samples/` 与 `D:\GIS\mapgis67\sample`）。所有读写测试一律先将样本拷贝到项目 `temp/` 目录生成副本后直接真调，以实际运行返回值和错误堆栈作为唯一判断依据，报错即自修重试。
4. **弹窗看门狗**：Worker 必须运行于交互式用户桌面 Session 1+，禁止调用 `_nInputFileName`、`_MyInputFileName` 等交互弹窗 API，并配备基于 Win32 API 的顶层异常弹窗检测与自动关闭看门狗。
5. **编码与有效记录**：外层全 UTF-8；MapGIS 边界严格执行 `UTF-8 ↔ GB18030` 双向显式转换；读取时跳过 `active_flag = 0` 软删除槽位。
6. **原子发布**：写入与导出先写临时文件再同目录原子重命名，失败时保全原件。
