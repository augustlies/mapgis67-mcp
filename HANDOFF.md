# MapGIS 6.7 MCP — 开发交接

日期：2026-12-01
仓库：https://github.com/augustlies/mapgis67-mcp （私有，分支 `master`）
提交：本次整理前核实的基线 HEAD `9b8d0b349475b339c980c2431ef37c5e8efde018`（Add developer handoff document）；本文件本次改动尚未提交。旧 `8785a23` 是原交接基线。

## 一句话现状

MCP 控制面已完整实现；本文档历史记录中曾有一次真实 Windows Bridge 链路成功（仅历史记载，不是当前可用证明）；12 个真实 MapGIS 样本可只读解析。**真正的 MapGIS SDK ABI、交互 Worker 和写回仍未实现**，这是剩余工作的核心。

## 已经做好的

- `src/mapgis_mcp/server.py`：基于官方 `mcp==2.3.0` 的 12 个工具，stdio + 无状态 Streamable HTTP，Pydantic 输入输出，工作区路径校验，SHA-256 artifact manifest，JSON-RPC 2.0 桥接客户端。控制面会透传 Bridge 的 `simulated`/`backend`/`worker_pid`/`session_id`；无响应时才标 `simulated: true`。
- `src/mapgis_mcp/mock_bridge.py`：独立模拟 Bridge，测协议、鉴权、哈希、异步 job、错误码。
- `src/mapgis_mcp/real_bridge.py`：纯 stdlib 的真实 TCP Bridge，按 `protocol/rpc_schema.json` 实现 token、SHA-256 复算、job_id、固定错误码。它在没有 SDK 证据前只返回 `simulated: true`、`licence_service: unverified`，不调用任何 MapGIS SDK。
- `src/mapgis_mcp/path_policy.py`、`errors.py`、`models.py`：路径逃逸/符号链接/输出父目录校验、稳定错误码和可读提示、全部工具的数据模型。
- `tests/`：常规 13 passed + 1 skipped；`tests/test_tunnel_e2e.py` 用 `MAPGIS_E2E_TUNNEL=1` 打开真实链路测试。
- `scripts/bridge_tunnel.sh start|stop`：Titan 侧本地转发脚本，用已有 Windows 登录密钥把 Titan `127.0.0.1:18765` 指到 Windows `127.0.0.1:18765`，停止时清理临时密钥副本。
- `protocol/rpc_schema.json`、`protocol/README.md`：JSON-RPC 帧、8 MiB 上限、15 秒超时、错误码、工具方法名。
- `docs/status/*.md` 与 `docs/research/*.md`：各线状态、调研与实测证据。

## 已实测证据（不是推测）

- 常规测试：`cd /tmp/mapgis67-mcp-work && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.runtime:src python3 -m pytest -q -p no:cacheprovider` → `13 passed, 1 skipped`。
- 真实 Bridge 链路（仅历史记录，不是当前可用证明）：本文档自身记载，2026-12-01 曾在 Windows 上用 Python 3.14.2 启动 `real_bridge.py`（自包含版）监听 `127.0.0.1:18765`；文档所记 Titan 侧历史 `-L` 转发参数为 `-L 127.0.0.1:18765:127.0.0.1:18765`（发起端与完整命令未由本次核实，本次未重跑，也不据此声明当前可用）；`mapgis.diagnose` 当时返回 `bridge_platform: Windows-11-10.0.26300-SP0`；现存记录未提供该次 `simulated` 字段值，因此不能将这次历史链路描述为真实 GIS 后端验收。会话结束后进程、临时密钥、隧道和临时脚本都已清理。该成功记录与 infra 在 2026-12-01 的后续/独立只读检查分开；后者记录 Windows `127.0.0.1:18765` 无监听、Titan 无 `18765` 监听且无 MapGIS MCP 容器，故当时没有真实 Bridge 路径验收。
- 真实样本读回：PC 安装 `C:\3DMine Plus Mining Software Remote\` 中发现真实 `.WT/.WL/.WP` 样本和 x86 `Module_Mapgis.dll`；12 个样本已复制到 `sdk/samples/`，在 Titan 用 `mapgis2shp==2.7.3` 全部只读解析，拿到类型/记录数/字段/bbox。详见 `docs/research/real-mapgis-samples-2026-12-01.md`。

## 明确未验收

- 真实 MapGIS SDK ABI：`projdll.h`、`cordcvt.h`、`Gistopo.h` 等授权头文件未找到；函数签名、结构体布局、字段偏移、x86 调用约定均未验证。
- `Module_Mapgis.dll` 只是列出了文件和大小，没有查导出表、没有载入、没有调用。
- 交互式 Session 1+ Worker：SSH 命令在 Session 0；Console Session 6 存在但没有在其中启动或验收 Worker。
- 加密狗、Licence Service、`_SetPackFlag` 压缩保存、拓扑 API、写回 `.wt/.wl/.wp` 都未验证。
- TypeLib 探针未运行：PC 只有 64 位 Python，没有 32 位 Python + pywin32。
- Windows Bridge 当前是诚实的模拟端点，不是 GIS 引擎；不要把它的成功响应当成真实数据操作。

## 本地继续开发

依赖（Python 3.11+）：

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
python -m pytest -q
```

入口：

```sh
mapgis-mcp --transport stdio
mapgis-mcp --transport http --host 127.0.0.1 --port 8000
mapgis-mock-bridge --host 127.0.0.1 --port 18765
```

环境：

- `MAPGIS_MCP_WORKSPACES`：允许的绝对路径根目录，多个用 `os.pathsep` 分隔。
- `MAPGIS_BRIDGE_HOST` / `MAPGIS_BRIDGE_PORT`：默认 `127.0.0.1:18765`。
- `MAPGIS_BRIDGE_TOKEN`：运行时注入，两端一致；不要写进源码或提交。

注意：常规测试应和真实隧道隔离；`tests/test_transports.py` 已把 `MAPGIS_BRIDGE_HOST` 固定为不可路由的 `127.0.0.2` 以保证确定性。真实链路测试需显式打开 `MAPGIS_E2E_TUNNEL=1`。

## 建议的下一步（按优先级）

1. 拿到授权 SDK 头文件和样本真值，补齐签名/布局/偏移证据；这是真实 Worker 的前提。
2. 在交互式桌面 Session 1+ 里运行 Worker 和 UI 弹窗看门狗，记录 Worker 自己的 Session ID；不能在 Session 0 注册服务。
3. 用 x86 编译探针验证结构体 offset/对齐和调用约定，再实现真实 read/write 工具。
4. 把 `real_bridge.py` 的模拟 `_simulated_data()` 逐步替换成经证据验证的真实 SDK 调用；每替换一项就更新 `docs/status/` 并去掉对应的 `simulated/unverified` 标记。
5. 保留 Bridge 的 token、SHA-256、job_id 和错误码契约不变，这样 Linux 控制面不用重写。

## 红线（来自 AGENTS.md）

- 所有函数签名、结构体布局和字段偏移必须来自授权本地 SDK 扫描产物，带文件、行号、版本/哈希和验证状态；导出表只能证明符号存在。
- 32 位 Worker 必须在交互桌面 Session 1+，禁止注册为 Session 0 服务，禁止调用 `_InputFileName` 等交互弹窗 API。
- 输入只读、输出先写 NTFS 暂存、校验哈希后在同目录原子重命名；失败保全源文件与既有成果。
- SDK 边界限 32 位纯 C ABI，禁止 MinGW 直链 C++ SDK，禁止跨 DLL/CRT 释放堆内存；每 Worker 一个 STA 串行队列。
- 外层 UTF-8，SDK 边界按证据确认 GB18030/GBK；定长字段按编码字节长度校验；软删除槽位跳过。
- Linux 到 Windows 统一 TCP JSON-RPC 2.0 + Token，禁 `virtio-vsock`/`VirtIO-FS`，端口不公开。
- 没有实机证据就记录未验收；Mock 结果必须明确标 `simulated`。
