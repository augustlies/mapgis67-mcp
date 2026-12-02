# MapGIS 6.7 单机 MCP 共享契约

唯一施工目录为 `D:\AI Playground\mapgis67-mcp`。本项目采用 **Windows 本机单机模式**：64 位 MCP 服务直接运行在用户本机，通过进程内 `pymapgis` 后端提供真实的 MapGIS 只读与导出能力；原生写回若经 `R2` 预研判定可行，再按需引入 32 位 Worker 子进程。

- 本机环境事实统一见 [docs/environment.md](docs/environment.md)，其他文档不重复抄录。
- 原跨系统（Linux → Windows / Titan / Docker）文档已归档至 [docs/history/](docs/history/)，不再作为现行约束。
- 源方案可能含尚未验证的接口示例，仅作查找线索，不能替代实测证据。

## 七条单机红线

1. **证据分级与行为验收优先。** 接口签名按以下优先顺序取证，每条记录来源文件、SHA-256 与提取命令：①TypeLib 元数据；②C++ 修饰名还原；③VB 包装导出 + 本地帮助文档；④导出名（仅证明符号存在）。**任何原生写操作上线前，必须通过“副本写入 → `pymapgis` 独立读回一致 → MapGIS GUI 可打开且内容一致”的三重行为验收。** 行为验收优先于头文件证据。
2. **交互式 Session 与弹窗防护。** 若启用 32 位 Worker，必须作为 MCP 进程的子进程运行于当前用户交互桌面 Session 1+，并配超时与弹窗看门狗。禁止注册为 Session 0 服务，禁止调用 `_nInputFileName`、`_MyInputFileName` 等交互弹窗 API。
3. **数据安全与原子发布。** 用户工作区（`MAPGIS_MCP_WORKSPACES`）内的输入文件严格只读；任何写入或导出先写入同目录临时文件或本地暂存，校验完整性后在同一目录原子重命名；读入和发布失败均须保全源文件与既有成果。
4. **32 位进程边界与 STA。** MapGIS 原生 DLL/COM 调用限定在 32 位 Worker 进程内（C 导出或 COM 以 `R2` 结论为准），禁止跨 DLL/CRT 边界释放堆内存，每个 Worker 仅使用单 STA 串行队列；并发通过多进程提供。纯 Python 读后端不调用 MapGIS 二进制，不受此限。
5. **转码与有效记录。** 外层全 UTF-8；MapGIS 边界按实证使用 GB18030/GBK 双向显式转换；定长字段按编码后字节长度校验；遍历跳过软删除槽位。遇未验证编码或布局须返回可诊断错误。
6. **本机隔离。** MCP 与客户端或本地 Worker 之间仅使用 `stdio` 或 `127.0.0.1` 回环通信；禁止建立任何隧道、外连或非回环监听；不引入 Docker、WSL 或远程主机。
7. **阻塞上报。** 任一阶段连续两轮没有新的机器证据，或验收条件依赖本机不存在的资源，必须当轮上报并暂停，由项目所有者重估路线；禁止转去做“不阻塞的周边工作”填补时间。

## 协作与验收原则

- **单一负责人**：由当前执行者对阶段结果负责，按需调用协作者完成明确子任务；取消多线互相复核。
- **证据是文件，不是散文**：每个阶段的验收证据是仓库内可重跑的验证脚本及其生成的机器输出文件（JSON/日志），复核方式是重跑脚本，不人工复核或逐字誊写脚本数字。
- **Mock 与真实分界**：`simulated: true` 仅用于明确标明模拟或桥接契约测试的场景；本地 `pymapgis` 后端返回 `simulated: false`、`backend: "pymapgis"`。未实测的能力报告为未验收。

## 里程碑体系（单机 R0–R4）

| 阶段 | 目标 | 可判定完成条件 | 当前状态 |
|---|---|---|---|
| **R0 需求收敛** | 明确真实使用场景与是否必须写回原生格式 | 所有者确认 3–5 个具体场景、对应样本文件及写回需求 | 待所有者确认 |
| **R1 只读 MVP** | AI 客户端在本机真实读取、查询、导出 MapGIS 数据 | 默认 `local` 后端（`pymapgis`）通过全量 pytest + `scripts/verify_r1_local.py`（真实样本点/线/面 `simulated: false`、GPKG 导出读回一致、原件哈希不变），并在 AI 客户端实测一次 | 代码与自动化验收已通过（69 passed；证据见 [r1-local-mvp-evidence.json](docs/research/r1-local-mvp-evidence.json)），待用户在 AI 客户端实测确认 |
| **R2 写入路线判定** | 限时 1 天判定“能否安全写回原生 `.wt/.wl/.wp`” | 产出 `docs/research/write-path-decision.md`（11 组件 TypeLib 清单、`bas60`/`vbW60Area` 写导出、HLP/CHM 检索、授权/加密狗影响、明确 Go/No-Go） | 未开始 |
| **R3-A / R3-B 写入落地** | Go：32 位 Worker 完成 `update_attributes` 副本三重验收；No-Go：导出标准格式替代路径 | Go：副本写入 + 读回 + GUI 一致且记录 Worker Session ID；No-Go：规范化 GPKG/SHP 导出工作流 | 依赖 R2 |
| **R4 收尾与扩展** | 按 R0 需求补齐其余高价值工具与回归测试 | 每个上线工具均有真实样本回归测试 | 依赖 R0/R3 |
