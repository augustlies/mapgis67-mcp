> [历史归档 / 非现行] 原 Linux→Windows 跨系统架构阶段任务书，已被单机模式取代，仅作历史背景保留。

# 首批任务

共享源码根目录为 `/data/OpenBot/Shared/mapgis67-mcp`。原始方案位于 `/data/OpenBot/Shared/Transfers/2bc668c2-1ed0-4207-b521-da5ea5a59062/MapGIS 6.7 跨系统 MCP 方案.md`。重点阅读第 1.2–1.5、2.2–2.5、3.1–3.3 节。先读上级 [AGENTS.md](../AGENTS.md)。

Linux 项目执行遵守用户的 `/data/AGENTS.md`。当前经 `ssh titan` 直达 Titan 宿主机。OpenBot 共享目录位于容器内，宿主机没有同名目录。需要在宿主机执行时，只同步本线源码到独立临时目录并把验收结果写回共享根目录。不要启动 Avalon、改变现有服务或把授权软件与数据公开。报告中的证据去掉密钥、登录数据和客户数据。

## Infra

- 交付 `infra/docker-compose.yml`、`infra/oem/provision.ps1`、`scripts/verify_phase0.sh`。目标为 dockur/windows `VERSION: "10l"`、4 核、8 GiB 来宾内存、10 GiB 容器上限、100 GiB 磁盘、`NET_ADMIN`、`/shared` 和 `/oem`。确认官方镜像名和各配置项。端口 2222、18765、8006、3389 仅绑定 IPv4 回环。3389 可保留为目标默认值并提供显式备用端口开关。真实桥接流量走容器私网。
- 幂等 provision：Administrators 公钥登录与 ACL、禁休眠、VS2022 Build Tools x86、原生 64 位注册表 WER LocalDumps。关闭 Defender 实时扫描仅能作用于一次性隔离测试来宾，作为显式配置选项。注入公钥，避免在仓库放私钥、密码或固定 Token。
- 当前只读实测（2026-11-30）：Titan 有 Docker Compose、12 vCPU、约 47 GiB 内存，缺 `/dev/kvm`，CPU 无 `vmx/svm`，`xrdp` 占用 `*:3389`。先验证 Compose 渲染、静态参数和预检能正确拒绝当前实机。查证软件虚拟化及更合适的 Windows/KVM 执行候选，记录开销和依赖。勿抢 3389，勿改宿主内核、SSH、防火墙或 xrdp；当前配置不得启动原 KVM 方案。
- 实机证据须含 SSH 连通、PE x86 架构、退出码、用专用测试进程验证 WER dump。交互式 Worker 的 Session ID 单列。报告写入 `docs/status/infra.md`，说明哪些命令已跑及实机后续依赖。

## SDK

- 用上游项目和 PyPI 元数据核对 `mapgis2shp` 与 `pymapgis` 的关系、版本、许可证。用公开可再分发样本或授权副本，在 Linux x86_64 测试三类文件的元数据、几何、属性、软删除、GeoPackage 和 GeoJSON；写 `scripts/verify_pymapgis.py` 及 `docs/research/` 报告。没有某类有真值的样本时，明确缺项。导出限临时目录。
- 写 Windows 可运行的 `scripts/scan_mapgis_sdk.py`，扫描用户提供的 `Include/`、`Lib/`、`Doc/`，覆盖工作区、属性、投影和拓扑。索引保留原文声明、来源位置、版本或哈希、未知项。用合成头文件验证扫描器，合成输出写入临时目录并明确标记。只有扫描真实 SDK 才能发布正式 `sdk_headers_index.json`，只有 x86 实测才能认定 ABI 或偏移已验证。
- 有授权 SDK、样本和 Infra 实机验收后，再对比 VS2022 x86 直连与 `mapgis67_cshim.dll`，构建可读写 `.wt/.wl/.wp` 的 x86 `mapgis_smoke.exe`，对副本执行并复读。缺依赖时如实写 `docs/status/sdk.md`。

## MCP Architect

- 初始化共享目录下的本地 Git 元数据，保留已有文件。用 Python 3.11+、官方 MCP Python SDK v2 的 `MCPServer`、Pydantic，支持 stdio 和无状态 Streamable HTTP。官方 2026-07-28 规范与 PyPI SDK v2.3.0 已查到入口，锁定依赖前验证实际 API、版本和联机握手。
- 交付 `protocol/rpc_schema.json` 和实现说明，确定 TCP 字节帧和上限、JSON-RPC 2.0 请求/响应、Token 鉴权、文件 SHA-256、异步 `job_id` 状态、固定错误码及可读修复提示。处理部分帧、超时和失败状态。
- 定义源方案第 3.2 节的 12 个工具：`mapgis_diagnose`、`mapgis_inspect_layer`、`mapgis_query_features`、`mapgis_get_crs`、`mapgis_update_attributes`、`mapgis_append_features`、`mapgis_delete_features`、`mapgis_reproject_layer`、`mapgis_topology_check`、`mapgis_topology_build_regions`、`mapgis_get_job_status`、`mapgis_export_standard`。用 Pydantic 明确输入输出和工具注解。读写路径都校验 `MAPGIS_MCP_WORKSPACES`，验证路径逃逸、符号链接、尚未创建输出文件的父路径。
- 用独立 Mock Bridge 验证工具发现与调用、两个入口、鉴权失败、哈希错误、路径拒绝、异步查询和错误映射。给出一键 MCP Inspector CLI 命令和实跑结果。Inspector 若不支持某传输或规范，用官方客户端补测并写明差异。把验收结果写入 `docs/status/mcp.md`。
