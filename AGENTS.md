# MapGIS 6.7 跨系统 MCP 共享契约

本项目把 Linux 64 位 MCP 控制面接到 Windows 交互式桌面中的 MapGIS 6.7 x86 Worker。任何 Bot 开工前先读本文件和 [首批任务](docs/phase-0.md)。用户级 `/data/AGENTS.md` 同时适用。源方案可能含尚未验证的接口示例。

## 六条红线

1. **SDK 证据。** 所有调用约定、函数签名、结构体布局和字段偏移，以授权安装的本地 SDK 扫描产物 `sdk_headers_index.json` 中可追溯的证据为准。每条记录带文件、行号、版本或文件哈希和验证状态。导出表只能证明导出符号存在。布局、偏移和对齐须经 x86 编译器探针验证。未验证的符号或参数不得进入真实 Worker。文档里的 `projdll.h`、`cordcvt.h`、`Gistopo.h` 及调用示例仅作查找线索。
2. **交互式 Session。** 32 位 Worker 必须运行于自动登录的用户桌面 Session 1+，由用户态 Supervisor 管理，并配 Win32/UIA 弹窗看门狗。Worker 不得注册为 Session 0 服务，禁止调用 `_InputFileName` 等交互弹窗 API。OpenSSH 可用于构建与诊断。真实 Worker 的验收须记录自身 Session ID。
3. **数据交换。** `.wt/.wl/.wp` 输入在共享交换区只读。所有处理都在 Windows 本地 NTFS 暂存。按本地 SDK 已核实的签名启用 `_SetPackFlag` 压缩保存，释放全部句柄后将结果复制到输出目录中的临时文件，校验哈希，再在同一目录原子重命名。读入和发布失败均须保全源文件与既有成果，禁止直接在共享目录编辑。
4. **x86 纯 C 与 STA。** SDK 边界限 32 位纯 C ABI，禁止 MinGW 直接链接 C++ SDK，禁止跨 DLL/CRT 边界释放堆内存。每个 Worker 仅有一个 STA 串行队列。并发由独立进程提供。
5. **转码与有效记录。** 外层全 UTF-8。SDK 边界按本地证据确认具体使用 GB18030 或 GBK，并双向显式转换。入参按编码后的字节长度检查定长字段和终止符。遍历跳过已确认的 `active_flag = 0` 软删除槽位，物理槽与有效记录计数分别校验。遇到未验证的字段布局或编码必须返回可诊断错误。
6. **桥接协议。** Linux MCP 到 Windows 桥接器统一采用 Docker 私网 TCP JSON-RPC 2.0 和 Token 鉴权。令牌仅由运行时注入，测试用独立临时令牌。校验文件哈希，异步任务用 `job_id` 查询。禁止走 `virtio-vsock` 或 `VirtIO-FS`，禁止把端口发布到公网。

## 并行协作与验收

- Infra 拥有 `infra/`、`scripts/verify_phase0.sh`、`docs/status/infra.md`。
- SDK 拥有 `docs/research/`、`scripts/scan_mapgis_sdk.py`、`scripts/verify_pymapgis.py`、`sdk/`、`docs/status/sdk.md`。SDK 索引中的授权头文件和二进制按授权范围留存。
- MCP Architect 拥有 `protocol/`、`src/`、`tests/`、Python 项目配置和 `docs/status/mcp.md`。由 Architect 初始化本地 Git 元数据和维护协议文件。
- 三条线各写各的文件。依赖由对应线提供结果，跨线修改先和文件负责人协调。共享契约由协调方维护。
- Phase 0 的验收是 Linux 经 SSH 实际编译并运行 x86 程序、触发测试进程退出并验证 WER dump。没有实机证据时记录为未验收。真实 SDK 链接、读写及 ABI 验收还依赖授权安装源、样本、交互 Session 和只读原始输入。
- Mock 可以独立开发和验收。工具结果必须明确标明模拟后端。缺少真实 SDK、桥接器或验证样本时，实机能力报告为未验收。报告给出执行命令、日期、结果和证据路径。
