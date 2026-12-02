> [历史归档 / 非现行] 跨系统架构阶段的基础设施与 Titan/云主机调研记录，与当前单机方案无关。本机有效环境事实已摘录至 [docs/environment.md](../environment.md)。

# Infra Phase 0 状态

更新于 2026-12-01 UTC。Compose 配置与 Titan 宿主预检已完成。已通过 SSH 在主人现有 Windows 电脑上完成最小 x86 编译、PE 架构检查和 WER 崩溃转储探针。Titan 的回环 2222 隧道恢复并可登录；Windows 有活动的 Console Session 6。现有 64 位 Python 3.14 可导入标准库 socket，但本次只读任务未在桌面 Session 启动监听器。当前 Titan 的专用 SSH 公钥只允许 reverse-forward（`-R`）监听 `127.0.0.1:2222`，不能建立到 `127.0.0.1:18765` 的 `-R` 监听。该限制只针对 `-R`，不与 HANDOFF 所记历史 `-L` 记录混为一谈。真实 Bridge 路径未验收。Compose 未启动任何容器。主人明确不付费，不采购任何 Windows 云桌面、不启用付费试用。

## 时间线与 Bridge 状态口径

- 2026-11-30：Titan 宿主预检与 Compose 渲染完成；因无 KVM/硬件虚拟化，未启动容器。
- 2026-12-01：`ssh -J titan -p 2222` 验证的是到 Windows 的历史 SSH 登录，不是 Bridge。脱敏命令：`ssh -J titan -p 2222 -i <原有身份私钥> -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes AugustLies@127.0.0.1 'cmd /c hostname'`，退出码 `0`，SSH PowerShell `SessionId=0`。
- 同日只读检查：Windows `Get-NetTCPConnection -State Listen -LocalPort 18765` 返回 `WINDOWS_BRIDGE_18765_LISTENERS=0`；Titan 无 `18765` 监听器；Titan `docker ps -a`/`docker compose ls --all` 无 MapGIS MCP 容器，Docker network 无 `mapgis_bridge`；OpenBot 容器内对 `127.0.0.1:18765` 和 host-gateway 的只读 connect 均失败。
- 结论：上述 2222 登录成功不能推断 Bridge 可用；该日没有真实 Bridge 路径验收。HANDOFF 中真实 Bridge 成功只作为其自身历史记载，不是当前可用证明；该历史 `mapgis.diagnose` 记录的 `simulated` 字段值在现存记录中未提供，因此不能将该历史链路描述为真实 GIS 后端验收。

## 交付内容

- `infra/docker-compose.yml` 使用官方 `docker.io/dockurr/windows` 镜像，`VERSION=10l`、4 vCPU、8 GiB 来宾内存、10 GiB 容器内存上限、100 GiB 虚拟磁盘、`NET_ADMIN`、TUN、只读 `/shared` 与 `/oem`。2222、18765、8006、3389 的 TCP/UDP 映射均绑定 `127.0.0.1`。桥接服务位于 Docker bridge 私网。
- RDP 主机端口默认 3389，可用 `MAPGIS_RDP_HOST_PORT=3390` 这类显式值切换。Windows 安装密码必须从仓库外通过 `MAPGIS_WINDOWS_PASSWORD` 注入，用户名默认为 `MapGISAdmin`。
- `infra/oem/install.bat` 调用 `infra/oem/provision.ps1`。Provision 包含管理员公钥 SSH 登录及 ACL、禁休眠、VS2022 Build Tools C++ x86 workload、64 位 WER LocalDumps 配置。公钥从运行时 `/oem/authorized_key.pub` 读取，不在仓库保存。关闭 Defender 需同时显式传入 `-DisableDefenderRealtime -OneShotIsolatedTestGuest`，只用于一次性隔离测试来宾。
- `scripts/verify_phase0.sh` 默认只渲染 Compose 并检查 KVM、CPU 虚拟化标志和端口占用，不会启动容器。`--accept` 在预检通过后经 SSH 编译并运行 PE x86 崩溃探针，确认崩溃退出码和 WER dump，并输出 SSH 会话的 Session ID。

## Titan 实测

执行时间为 2026-11-30 04:15–04:24 UTC，入口为 `ssh titan`。Titan 为 Debian 12、x86_64、12 vCPU、约 47 GiB 内存，Docker Compose v5.8.0 可用。

已运行：

```text
docker compose -f infra/docker-compose.yml config --format json
MAPGIS_RDP_HOST_PORT=3390 docker compose -f infra/docker-compose.yml config --format json
bash -n scripts/verify_phase0.sh
./scripts/verify_phase0.sh --preflight
MAPGIS_RDP_HOST_PORT=3390 ./scripts/verify_phase0.sh --preflight
```

两种 Compose 配置均成功渲染，资源、镜像、只读挂载和所有端口的 IPv4 回环绑定通过脚本断言。默认预检以退出码 1 正确拒绝启动，原因是 `/dev/kvm` 不存在、CPU 无 `vmx/svm`，并且 TCP 3389 已由 `xrdp` 进程占用。备用端口 3390 渲染通过，预检仍因缺少 KVM 与硬件虚拟化能力而退出 1。每次结果均显示 `No container was started.`，没有触碰 xrdp、宿主 SSH、防火墙或内核配置。

另以 `env -u MAPGIS_WINDOWS_PASSWORD docker compose ... config --format json` 验证缺少密码时渲染失败，要求从仓库外注入。预检渲染使用的 `phase0-render-only` 是临时测试值，不会被启动或保存在项目文件中。

验收脚本的 `--accept` 未运行，因为 Titan 预检条件不满足。`infra/oem/provision.ps1` 未在 Windows 上执行或做 PowerShell 语法检查。下文记录了 2026-12-01 在主人现有 Windows 电脑上单独完成的 SSH、x86 编译、PE 检查和 WER 探针。实际 MapGIS Worker 的交互 Session ID 仍未验证。临时 Compose JSON 与同步目录用于前次 Titan 预检，未作为长期证据保留。

## 执行路线

- dockur 官方 README 确认镜像名为 `dockur/windows`，支持 `10l`（Windows 10 LTSC）、`CPU_CORES`、`RAM_SIZE`、`DISK_SIZE`、`/shared` 与 `/oem`，并要求 Linux 宿主提供 KVM。当前 Compose 故意保留 KVM 设备依赖，不能在 Titan 启动。来源：[dockur/windows README](https://github.com/dockur/windows#requirements-)
- QEMU TCG 是软件 CPU 模拟器，但 dockur 文档要求 KVM。TCG 路线需要独立验证并配置另一套 QEMU 环境，执行速度也可能无法满足桌面构建与交互需求，因此当前不把它视为可直接替代 Compose 的可运行方案。来源：[QEMU 系统仿真文档](https://www.qemu.org/docs/master/system/introduction.html#virtualisation-accelerators)
- **收费桌面仅作已排除记录。** Vultr Windows Server VM 与 Microsoft Windows 365 等均已从当前执行候选移除，不采购、不启用付费试用。前次调查所得规格、报价、私网接入和 RDP 许可信息仅保留作方案比较，不授权创建、启动或采购。Vultr 在 SJC 同区 VPC 有 Windows Server 2022/RDP 官方示例，但 Titan 当前没有 VPC。将现有 Compute 实例加入 VPC 保留公网 IPv4/IPv6 地址，VPC 接入流程要求重启 Titan，因此会中断当前 SSH；High Frequency 计划的专属 VPC 兼容性和 SJC Windows 镜像供给未核实。旧的 Vultr/Windows 365 价格资料可参考本报告前版记录，均非执行候选。来源：[Vultr Windows Server 2022/VPC 示例](https://docs.vultr.com/how-to-install-windows-active-directory-in-a-vultr-virtual-private-cloud-vpc)、[现有实例 VPC 接入后公网地址保持不变](https://docs.vultr.com/support/products/network/vpc-networks/can-i-add-an-old-vultr-instance-to-a-vpc-without-changing-its-ip-address)、[VPC 接入需重启](https://docs.vultr.com/products/compute/instances/cloud-compute/networking/vpc)
- **Tailscale Personal 免费方案不作为已确认候选。** 官方标价 Personal 为 `$0`，最多 6 位用户，但官方价格说明将个人免费方案限定为非商业用途。当前未核实 MapGIS 内部工程用途是否符合该条款，也未核实主人已有 Tailscale 账号或 Windows 端适配情况。因此不以免费档的价格推断本项目可合法使用；若属商业用途，当前只显示 Standard 为 `$8/用户/月`，按主人要求排除。userspace networking sidecar 的技术路径仍可研究，但不启用账户/付费试用，且需先核实许可资格、代理适配以及与共享契约的符合性。来源：[Tailscale 定价与个人免费档用途说明](https://tailscale.com/pricing)、[Tailscale 服务条款](https://tailscale.com/terms)、[userspace networking](https://tailscale.com/docs/concepts/userspace-networking)
- **已临时实测的 SSH 反向转发路线。** Titan 只读配置允许 TCP 转发，`gatewayports no` 使其 loopback 监听不对公网开放。2026-12-01 从 OpenBot Linux 主机经 Titan 的 `127.0.0.1:2222` 完成 Windows SSH 登录、x86 编译和 WER 探针，见下文实测。本次读取到的 Titan 授权行限制了转发监听地址，但缺少 `command="/bin/false"` 强制命令，存在授权范围风险；没有修改 SSH 或隧道配置。此路线使用现有公网 SSH 连接和网络流量，不是 Vultr 私有 VPC，超额流量费用未知。当前 OpenBot Docker 容器的回环与 host-gateway 均不能访问 Titan 隧道；Titan 上也没有运行 MapGIS MCP Docker 项目或 Bridge 18765 监听器。来源：[OpenSSH Windows 版本与可选客户端组件](https://learn.microsoft.com/en-us/windows-server/administration/openssh/openssh_install_firstuse)、[OpenSSH 反向转发/loopback 默认行为](https://man.openbsd.org/ssh)。
- **规格与公开价格（收费方案研究存档，2026-11-30 查询，不在当前候选）。** Phase 0 当前配置的验收规格为 4 vCPU、8 GiB、100 GiB。Vultr 公开价表中的 Regular Performance 4 vCPU/8 GiB/160 GB 为 `$40/月`（`$0.06/小时`），High Performance AMD/Intel 4 vCPU/8 GiB/180 GB 为 `$48/月`（`$0.071/小时`）。High Frequency 没有 4 vCPU/8 GiB 档，公开项为 3 vCPU/8 GiB/256 GB `$48/月`，或 4 vCPU/16 GiB/384 GB `$96/月`。SJC 的具体区域价格以 Vultr 控制面板为准，公开价表同时说明区域价格可能有差异。Windows Server 许可不含在基础价内，另收费用且按方案变化；公开页面未展示此方案附加费的具体金额，因此以上数字只代表基础实例价，不是 Windows 总价。Windows 附加费、SJC 区域实时报价、税费与超额流量费用均未核实。来源：[Vultr Cloud Compute 价格和 Windows 许可说明](https://www.vultr.com/pricing/)
- **Windows Server 桌面与 RDP 许可研究存档。** Windows Server 2022 安装介质应明确选择 *Server with Desktop Experience*，该选项提供标准图形界面。Microsoft 文档说明，Windows Server 有至多两个并发远程管理连接的例外；超过两个管理连接或多个用户会话需要 RDS CAL，RDS 会话主机的每位用户或设备也需对应 CAL。Phase 0 的单管理员验收是否完全属于“远程管理用途”，以及将 MapGIS 作为交互式工作负载运行所需的 Windows/RDS 权利，需由供应商或许可证持有人确认。MapGIS 6.7 在 Windows Server 2022 上的兼容性和 MapGIS 软件授权也未验证。来源：[Desktop Experience 安装选项](https://learn.microsoft.com/en-us/windows-server/get-started/install-options-server-core-desktop-experience)、[远程管理连接规则](https://learn.microsoft.com/en-us/troubleshoot/windows-server/remote/remote-desktop-disconnected)、[RDS CAL 规则](https://learn.microsoft.com/en-us/windows-server/remote/remote-desktop-services/rds-client-access-license)

## 已授权资源只读盘点（2026-11-30）

- 未发现已运行、Windows x86/x64、可交互且可确认零新增资源成本的环境。Eden、Aion 是 Debian x86_64 Linux XFCE/VNC 桌面；控制面标记 `free=true`，但不是 Windows，不能作为 Worker/WER 实机验收机。Kite、wren 为 Linux 无桌面，Titan 是 Debian 12，3389 由 xrdp 提供；joyment 是 Linux 容器。Sandscale Free 计划当前实例数为 0，模板为 Linux；Colab 当前活动会话数为 0。
- good-dust 与 boxd 已停机，box 休眠，Lark 停机，elysium 挂起；这些实例的来宾系统版本、架构和桌面入口未在本次盘点确认。现有存储或停机费用也未核实，因此不能计为可用的零新增成本 Windows 环境。Avalon SSH 只读访问被 `Permission denied (publickey)` 拒绝。主人个人电脑不在当前 OpenBot 主机可见范围内。
- 该资源盘点由小智的只读实例检查汇总。只读查询未创建、启动、购买或更改资源。小智报告 Aion 检查后按其实例操作守则追加了 `/data/home/AGENT-LOG.md`，没有报告其他文件写入。
- 证据命令和来源包括 Titan `ssh titan`、`uname -m`、`systemd-detect-virt`、`ss -ltnp`、`colab sessions`，Eden/Aion 来宾 `uname`、`/etc/os-release`、`ps`、`ss`，以及 Kite/wren/box/boxd/Lark/joyment/Sandscale 对应的既有只读连接和控制面查询。Kite GCP 实例列表因 `ACCESS_TOKEN_SCOPE_INSUFFICIENT` 未能核实；其它停机资源的 OS/架构与账单也未能核实。

## Windows x86/WER 实测（2026-12-01）

- 从 OpenBot Linux 主机经 `ssh -J titan -p 2222` 连接现有 Windows 电脑，使用已授权的原有 Windows 客户端身份执行了 PowerShell 测试脚本。没有使用新建的 Titan `_win_probe` 私钥。Windows 返回主机名 `湖女之剑`、账户 `augustlies`、当前目录 `C:\Users\ASUS`。SSH PowerShell 进程的 SessionId 为 `0`。
- 只读检查发现 `D:\AI Playground\GIS\mapgis67` 存在，目录内容为 `CLIB`、`program`、`sample`、`Slib`、`Slib5000`、`SuvSlib`、`temp`、`DogServer67.exe` 等 MapGIS 安装文件。常见源码位置 `C:\Users\ASUS\source\repos`、`Documents\mapgis67-mcp`、`Desktop\mapgis67-mcp` 和 `C:\MapGISWork` 均不存在。本次未发现 Windows 源码工作副本，探针源文件仅在 `%TEMP%` 创建；项目源码仍在 Linux 共享目录 `/data/OpenBot/Shared/mapgis67-mcp`。
- `vswhere.exe -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath` 找到 `C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools`。调用其 `VC\Auxiliary\Build\vcvarsall.bat x86` 的退出码为 `0`。
- 最小 C 探针的 `X86_CL_EXIT=0`、`X86_DUMPBIN_EXIT=0`、`X86_PE_MACHINE=14C machine (x86)`、`X86_RUN_EXIT=0`。WER 探针的 `WER_CL_EXIT=0`、`WER_DUMPBIN_EXIT=0`，PE Machine 同为 x86。

本次实际编译与检查命令如下。`%TEMP%` 指向 `C:\Users\ASUS\AppData\Local\Temp\mapgis_phase0_mx4cn4q3_3hcfg`，该目录已删除。

```text
cmd.exe /d /c call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" x86 >nul 2>nul && set <NUL
cl.exe /nologo /TC /W4 /Od /MT /Fo:"%TEMP%\x86_probe.obj" /Fe:"%TEMP%\x86_probe.exe" "%TEMP%\x86_probe.c"
dumpbin.exe /headers "%TEMP%\x86_probe.exe"
"%TEMP%\x86_probe.exe"
cl.exe /nologo /TC /W4 /Od /MT /GS- /Fo:"%TEMP%\wer_probe.obj" /Fe:"%TEMP%\wer_probe.exe" "%TEMP%\wer_probe.c"
dumpbin.exe /headers "%TEMP%\wer_probe.exe"
Start-Process -FilePath "%TEMP%\wer_probe.exe" -PassThru -WindowStyle Hidden

x86_probe.c
int main(void) { return 0; }

wer_probe.c
int main(void) { volatile int *p = (volatile int *)0; *p = 67; return 0; }
```

- 崩溃探针执行空地址写入。`WER_LOCALDUMPS_ROOT_EXISTS=True`，`wer_probe.exe` 专属子键不存在；根键的 `DumpFolder`、`DumpType`、`DumpCount` 值未设置。本次没有写注册表。`WER_PROBE_SESSION_ID=0`，`WER_PROBE_EXIT=-1073741819`（`0xC0000005`，访问冲突）。WER 实际生成 dump `C:\Users\ASUS\AppData\Local\CrashDumps\wer_probe.exe.214108.dmp`，并在 `C:\ProgramData\Microsoft\Windows\WER\ReportQueue` 生成对应报告目录。dump、报告目录和全部探针文件随后删除。
- `SSH_SESSION_ID=0`，`WER_PROBE_SESSION_ID=0`。这证明本次 SSH/Session 0 下的 x86 运行与 dump 路径有效。后续 WTS 只读枚举发现活动 Console Session 6，但没有启动或验证 MapGIS Worker。
- 本次临时目录为 `C:\Users\ASUS\AppData\Local\Temp\mapgis_phase0_mx4cn4q3_3hcfg`，`TEMP_DIR_REMOVED=True`。临时 PowerShell 脚本、C 源文件、EXE、OBJ、dump 和 WER 报告均已清理；复查对应路径均不存在，清理失败数为 `0`。
- 只读复核 Titan `/root/.ssh/authorized_keys` 中 `mapgis-titan-tunnel` 行发现其选项为 `restrict,port-forwarding,permitlisten="127.0.0.1:2222"`，没有 `command="/bin/false"`。Titan `sshd -t` 通过。本次未改动该行或其它 SSH、隧道、服务、注册表设置。此授权行的强制命令限制仍是待处理风险。
- MapGIS 总控另报告 Windows 管理员授权文件已临时加入 `_win_probe` 公钥，并计划在其报告后移除该公钥。Infra 未独立核验或改动该 Windows 授权项，也未使用该新密钥；其私钥未读取或转交。

## 隧道、Windows Session 与 Bridge 可达性复核（2026-12-01）

- Titan 复核命令 `ss -ltnp | grep -F 127.0.0.1:2222` 显示 sshd 正在监听 `127.0.0.1:2222`。`sshd -T -C user=root,host=localhost,addr=127.0.0.1` 返回 `allowtcpforwarding yes`、`gatewayports no`、`permitopen any`。使用原有 `SHA256:0xEvpX...` Windows 客户端身份执行 `ssh -J titan -p 2222 -i <原有身份私钥> -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes AugustLies@127.0.0.1 'cmd /c hostname'`，退出码为 `0`。未使用 `_win_probe` 密钥，也未重启或修改隧道。
- Windows 通过 `WTSEnumerateSessions` 只读枚举到 `WTS_SESSION_ID=0|STATION=Services|STATE=Disconnected` 和 `WTS_SESSION_ID=6|STATION=Console|STATE=Active`。当前 SSH PowerShell 进程仍在 Session `0`。已有一个活动的交互式 Session 1+，但没有在该 Session 启动或验证 Worker。`Get-NetTCPConnection -State Listen -LocalPort 18765` 返回 `WINDOWS_BRIDGE_18765_LISTENERS=0`。进程检查发现 `FanControl TempBridge.exe` 位于 `C:\Driver\FanControl\bridge`，未将其误判为 MapGIS Bridge；相关服务查询只发现已停止的 `MAPGIS Licence Service`。
- Windows 源码候选路径复查结果为 `C:\Users\ASUS\source\repos`、`C:\Users\ASUS\Documents\mapgis67-mcp`、`C:\Users\ASUS\Desktop\mapgis67-mcp` 和 `C:\MapGISWork` 均不存在。`D:\AI Playground\GIS\mapgis67` 仍是 MapGIS 安装目录，顶层未发现 `.git`、`.sln`、`.vcxproj` 或 `CMakeLists.txt`。所检查位置未发现 Windows 源码副本。
- Python/COM 只读盘点检查了 `where.exe python.exe`、`where.exe py.exe`、`py.exe -0p`、PATH 中的 Python 目录，以及 `C:\Python*`、`C:\Program Files (x86)\Python*`、`C:\Program Files\Python*`、`%LOCALAPPDATA%\Programs\Python\*`。`py -0p` 仅列出 Python 3.14 x64；PATH 中实际可执行候选和 `C:\Users\ASUS\AppData\Local\Python\bin\python.exe`、`C:\Program Language\Python-3.14.0-amd64\python.exe`、`C:\Users\ASUS\AppData\Local\Python\pythoncore-3.14-64\python.exe` 均为 64 位。HKLM 和 Wow6432Node 的 PythonCore 注册项不存在；HKCU 只列出 3.14。最终位数检查使用 `python.exe -c "import struct;print(struct.calcsize(bytes([80]))*8)"`，三条可执行路径均返回 `64`。`PYTHON_32BIT_CANDIDATES=none in checked scope`，因此 `PYTHONCOM_IMPORT=not run`，也未运行 `scripts/probe_mapgis_com_typelibs.py`；本次没有得到真实 TypeLib 清单。
- 只读 socket 能力检查对 `C:\Users\ASUS\AppData\Local\Python\pythoncore-3.14-64\python.exe` 与 `C:\Program Language\Python-3.14.0-amd64\python.exe` 执行 `python.exe -B -c "import socket,sys;print(sys.version);print(sys.executable);print(socket.__file__)"`，均退出 `0`。Windows 活动 Console Session 为 `6`，但 SSH PowerShell 位于 Session `0`。因此现有 Python 3.14 标准库具备实现 loopback TCP 服务的运行时依赖；按本任务的只读限制，没有在 Session 6 启动进程或实际 bind/listen，桌面 Session 中运行与监听行为未实测。Bridge 应在用户交互 Session 以 `socket.bind(("127.0.0.1", 18765))` 监听，不应暴露公网。Windows 当前 `Get-NetTCPConnection -State Listen -LocalPort 18765` 为 `0`，也没有启动 Bridge。
- 反向转发限制由 Titan `/root/.ssh/authorized_keys` 第 4 行只读确认：选项为 `restrict,port-forwarding,permitlisten="127.0.0.1:2222"`。`sshd -T` 的全局值 `permitlisten any` 不覆盖该公钥上的逐 key 限制。将来目标命令形如 `ssh -N -R 127.0.0.1:18765:127.0.0.1:18765 <Titan SSH target>`，但该 key 当前只许可监听 `127.0.0.1:2222`，因此不能用这条授权建立 `127.0.0.1:18765` reverse listener。该 `permitlisten="127.0.0.1:2222"` 只阻止该 key 建立 `-R 18765` 监听，与 HANDOFF 所记历史 `-L` 记录不是同一类转发，不应混为一谈；本次未验证 `-L`，不声称该历史 `-L` 记录当前可用。已存在的 2222 隧道只把 Titan 端口转至 Windows SSH 22，不会把 Windows 上的 Bridge 端口转回 Titan。`gatewayports no` 可保证获准的远端监听仅绑定 loopback，但不会放宽 `permitlisten`。未尝试创建转发、未修改 key、sshd、现有隧道或端口。详见 [OpenSSH authorized_keys 选项](https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT)。
- Titan `docker compose ls --all` 仅列出 `deeptutor` 与 `openbot` 项目；`docker ps -a` 仅有 `deeptutor`、`deeptutor-redis`、`openbot-openbot-1`。没有 MapGIS MCP 容器或 Windows guest，Docker network 列表中没有项目定义的 `mapgis_bridge`。Titan 没有 `18765` 监听器。现有 OpenBot 应用容器连接 `openbot_default` bridge 网络，不是项目 MCP 容器。
- 在 `openbot-openbot-1` 网络命名空间内运行只读 Python TCP connect 检查。容器自身 `127.0.0.1:2222` 与 `127.0.0.1:18765` 均为 `ConnectionRefusedError`；连接 Docker host-gateway 的 `172.18.0.1:2222` 和 `172.18.0.1:18765` 均超时。执行的是 `docker exec openbot-openbot-1 python3 -c <socket-connect-probe>`，没有写文件。当前 OpenBot 容器的 loopback 不能代表未来 MapGIS MCP 容器，但本次没有发现任何现存 MapGIS MCP 容器可供直接测试。综合 Windows 无 18765 监听、Titan 无 18765 listener、Titan 上无项目 MCP 容器，现有环境没有可验证的真实 Bridge TCP 路径。只验证了到 Windows SSH 的路径。
- 所有本节检查均为只读；没有启动容器、服务、Worker 或隧道，没有修改配置、端口、授权文件、注册表或防火墙。

## 实机验收剩余依赖

1. 主人现有 Windows 电脑的 SSH 路径可用，且当前存在 Console Session 6；Windows 源码副本未在已检查路径中发现。项目 MCP Docker 容器和 Windows Bridge 服务目前均未运行，真实 Bridge TCP 路径与持续连接稳定性未验收。不需要为此采购或启用付费试用。
2. 若以后在可运行的隔离 Windows 来宾中执行现有 Compose/provision，仍需运行时提供管理员公钥 `infra/oem/authorized_key.pub` 与 `MAPGIS_WINDOWS_PASSWORD`，不得将私钥或密码放进仓库。
3. 最小 VS2022 x86 编译/PE 与 WER dump 探针已通过。`infra/oem/provision.ps1` 尚未在 Windows 执行。真正的 MapGIS Worker 仍需由用户态 Supervisor 在交互式 Session 1+ 中管理，并配弹窗看门狗；验收须记录 Worker 自身 Session ID。本次发现的 Session 6 尚未用于 Worker 测试。
4. 后续真实 SDK 读写验收还依赖授权 SDK、样本和只读原始输入，见共享契约。

## 2026-12-02 Provision PowerShell 静态语法解析

- 使用 PowerShell Parser 对 `infra/oem/provision.ps1` 执行静态解析；命令仅读取并解析脚本文本，没有执行 Provision，也没有访问网络或更改配置、服务、注册表、防火墙或容器。
- 命令：
  ```powershell
  $tokens = $null; $errors = $null; [System.Management.Automation.Language.Parser]::ParseFile('D:\AI Playground\mapgis67-mcp\infra\oem\provision.ps1', [ref]$tokens, [ref]$errors) | Out-Null; "PARSE_ERRORS=$($errors.Count)"; if ($errors.Count -gt 0) { $errors | ForEach-Object { "{0}:{1}: {2}" -f $_.Extent.StartLineNumber, $_.Extent.StartColumnNumber, $_.Message }; exit 1 }; 'PowerShell static parse: PASS (script not executed)'
  ```
- 输出：`PARSE_ERRORS=0`、`PowerShell static parse: PASS (script not executed)`；退出码 `0`。这仅证明当前脚本可被 PowerShell 语法解析，不代表其在 Windows 来宾中运行或 Provision 验收通过。

## 2026-12-02 合成 MSVC x86 ABI 工具链探针与环境盘点

- 使用本机 MSVC x86 工具链，在隔离临时目录 `C:\Users\ASUS\AppData\Local\Temp\mapgis67-synthetic-x86-abi-20261202-retry` 编译并运行纯合成 C 探针。输入文件 `synthetic_abi_probe.c` 的 SHA-256 为 `15F99FF620D79898C382F3CC1CB9A10650D11F706982951DC2D2C95F87420F03`；源文件、目标文件、可执行文件与命令记录均留在该临时目录，未改项目文件。
- 编译器为 MSVC 19.44.35230（工具集 14.44.35230.0），从 VS 2022 Build Tools 路径调用 `vcvarsall.bat x86`，仅修改子进程环境。完整命令：
  ```text
  call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsall.bat" x86 >nul && cl.exe /Bv /? && cl.exe /nologo /TC /W4 /Od /MT /std:c11 /Fo:"C:\Users\ASUS\AppData\Local\Temp\mapgis67-synthetic-x86-abi-20261202-retry\synthetic_abi_probe.obj" /Fe:"C:\Users\ASUS\AppData\Local\Temp\mapgis67-synthetic-x86-abi-20261202-retry\synthetic_abi_probe.exe" "C:\Users\ASUS\AppData\Local\Temp\mapgis67-synthetic-x86-abi-20261202-retry\synthetic_abi_probe.c" && "C:\Users\ASUS\AppData\Local\Temp\mapgis67-synthetic-x86-abi-20261202-retry\synthetic_abi_probe.exe"
  ```
- 探针原始输出：
  ```text
  SYNTHETIC_ONLY=1
  POINTER_BITS=32
  CHAR_BIT=8
  SIZEOF_SYNTHETIC=24
  ALIGNOF_SYNTHETIC=8
  OFFSETOF_tag=0
  OFFSETOF_count=4
  OFFSETOF_scale=8
  OFFSETOF_flags=16
  PROBE_EXIT=0
  ```
  编译器版本输出为 `用于 x86 的 Microsoft (R) C/C++ 优化编译器 19.44.35230 版`；工具扫描版本为 `19.44.35230.0`。此探针只证明 MSVC x86 能编译和运行合成结构体布局检查，不证明任何 MapGIS SDK ABI、函数签名、COM 激活或实际布局。
- 同日本机只读工具链盘点：`py.exe -0p` 仅列出 Python 3.14 x64；核验的常见 x86 Python 路径不存在。默认 Python 为 3.14 x64，已安装 pywin32 312 位于该 x64 环境，不能用于 32 位 `pythoncom` 探针。存在 MSVC x86 `cl.exe`（VS Build Tools 14.44.35207 路径下）及 Windows SDK x86 MIDL `C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x86\midl.exe`；未在 PATH 找到 `cl`、`clang`、`oleview`、`midl`、`tlbexp` 或 `regtlib`。未安装软件、未运行 MIDL/TypeLib 探针，也未改 PATH 或其他配置。
- 实际 MapGIS SDK/COM/ABI 验收仍为 **BLOCKED**：合成探针不替代授权 SDK 声明或 TypeLib 证据；需先取得有来源与版本/哈希的匹配头文件/IDL/TypeLib及可用的 x86 Python+pywin32，再按授权范围单独验收。未访问或扫描 SDK 文件，未调用 `dumpbin`，未加载、注册或运行任何 DLL/OCX。
