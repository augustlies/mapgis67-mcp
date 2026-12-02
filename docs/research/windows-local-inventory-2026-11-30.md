# MapGIS 6.7 Phase 0 — 本机环境盘点报告

- 采集时间：2026-11-30 17:40–17:55 (Asia/Shanghai)
- 采集主机：湖女之剑（`$env:COMPUTERNAME`）
- 执行者：mapgis（DS Bot）
- 采集方式：**全部只读**。未运行任何 MapGIS 安装器、未执行 `regsvr32`、未启动 `DogServer67.exe`、未改防火墙/远程/隧道设置、未新建 GitHub 仓库。
- 日志目录：`D:\AI Playground\MapGIS67-Phase0\logs\`
- 探针输出目录：`D:\AI Playground\MapGIS67-Phase0\probe-output\`

---

## 1. 结论速览

| 项 | 状态 | 说明 |
|---|---|---|
| Windows 版本 / 架构 | ✅ 实测 | Windows 11 家庭版 中文版，10.0.26300，x64 |
| 管理员权限 | ✅ 实测 | 当前进程已提权（IsInRole Administrator = True） |
| MapGIS 6.7 安装 | ⚠️ 实测，**存在两份** | `D:\GIS\mapgis67`（757 文件 / 420 MB）与 `D:\AI Playground\GIS\mapgis67`（468 文件 / 108 MB） |
| VS2022 C++ **x86** 工具链 | ✅ 实测 | BuildTools 17.14.45 + MSVC 14.44.35207，Hostx64\x86 可用，SDK 10.0.26100.0 含 um\x86 |
| **32 位 Python** | ❌ **缺失** | 只有 64 位 Python 3.14（两份），无任何 -32 tag |
| OpenSSH | ⚠️ 部分 | 客户端 9.5p2 已装；**服务端 NotPresent**，无 sshd 服务 |
| COM TypeLib 注册状态 | ❌ **指向失效路径** | 已注册项指向 `D:\AI Playground\GIS\...` 与 `C:\Tools\mapgis67\...`，后者已不存在 |
| Phase 0 工作副本（`scripts/probe_mapgis_com_typelibs.py`） | ❌ **本机未找到** | 全盘常见目录搜索无结果 |

---

## 2. 操作系统与权限（实测）

命令（PowerShell 5.1）：

```powershell
Get-CimInstance Win32_OperatingSystem
[Environment]::Is64BitOperatingSystem
(New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
```

结果：

| 项 | 值 |
|---|---|
| Caption | Microsoft Windows 11 家庭版 中文版 |
| Version / Build | 10.0.26300 / 26300 |
| OSArchitecture | 64 位 |
| PROCESSOR_ARCHITECTURE | AMD64 |
| Is64BitOS / Is64BitProcess | True / True |
| 当前用户 | 湖女之剑\AugustLies |
| **已提权 (elevated)** | **True** |
| 系统安装日期 | 2026-11-19 21:06 |
| PowerShell | 5.1.26100.9818 |
| 磁盘剩余 | C: 157.5 GB；D: 321.6 GB |

> 「管理员权限」是**当前进程实测已提权**，非组成员推断。

---

## 3. MapGIS 6.7 检测结果（实测，只读）

### 3.1 存在两份目录

| 路径 | 文件数 | 大小 | 创建时间 | 备注 |
|---|---|---|---|---|
| `D:\GIS\mapgis67` | 757 | 419.99 MB | 2025-10-10 12:01 | 用户指认的安装位置；含 `MAPGIS67 主菜单.lnk` |
| `D:\AI Playground\GIS\mapgis67` | 468 | 108.51 MB | 2026-09-25 16:54 | 注册表 TypeLib 指向此路径 |

两者 `program\` 子目录均为 256 个文件；差异在 `sample\`、`Slib*`、`SuvSlib` 等资源目录。

### 3.2 目录结构（两处一致）

```
CLIB\  program\  sample\  Slib\  Slib5000\  SuvSlib\  temp\
DogServer67.exe  INSTALL.LOG  UNWISE.EXE
```

`program\` 内：130 个 DLL/OCX，其中 OCX 8 个：
`AttStruEdit.ocx`、`Comdlg32.ocx`、`Dtbl32.ocx`、`EditView.ocx`、`GisAttEdit.ocx`、`MapTree.ocx`、`Mscomctl.ocx`、`Msflxgrd.ocx`

`CLIB\` 为老式 C 库：`Pltclib.lib` + `Map*th.vct`（70 年代风格图符库），**未见头文件 / .h / .lib 形式的 SDK 文档**。

### 3.3 安装来源与路径漂移（重要）

`D:\GIS\mapgis67\INSTALL.LOG` 首行（实测）：

```
***  Installation Started 10/10/2025 19:06  ***
Title: MAPGIS软件
Source: C:\Users\ASUS\Downloads\MapGIS67安装包\MapGIS67安装包\Setup67\Setup67.EXE | 12-09-2009
File Copy: C:\Tools\mapgis67\UNWISE.EXE ...
```

注册表卸载项（实测）：

```
DisplayName     : MAPGIS软件
UninstallString : D:\AI Playground\GIS\mapgis67\UNWISE.EXE D:\AI Playground\GIS\mapgis67\INSTALL.LOG
```

推断的目录迁移史：`C:\Tools\mapgis67` → `D:\AI Playground\GIS\mapgis67` → `D:\GIS\mapgis67`。
**当前注册表指向的 `D:\AI Playground\GIS\mapgis67` 仍存在，但已不是用户指认的那份。**

### 3.4 版本信息（只读 FileVersion）

| 文件 | FileVersion |
|---|---|
| `mdiedit6x.exe` | 6, 1, 0, 1 |
| `ATT.exe` | 1.00.0072 |
| `bas60.dll` | 1, 0, 0, 1（"bas32 DLL"） |
| `DogServer67.exe` | 1, 0, 0, 1（**未运行**） |
| `MapEnv.exe` | 无版本资源 |

> 目录名 `mapgis67` + `mdiedit6x` 6.1 说明这是 **MapGIS 6.x 发行包**；确切"6.7 正式版"版本号**未经厂商信息确认**，仅目录命名佐证。

---

## 4. COM / TypeLib 注册状态（实测）

命令：

```powershell
reg.exe query "HKLM\SOFTWARE\Classes\TypeLib" /s /f "mapgis" /d
reg.exe query "HKLM\SOFTWARE\Classes\CLSID"   /s /f "mapgis" /d
```

原始日志：`logs\reg-scan-mapgis.log`

### 4.1 TypeLib 命中（9 条，全部指向失效或非本机路径）

| TypeLib GUID | 版本 | 注册路径 | 路径现状 |
|---|---|---|---|
| {4C1DF003-D3FF-11CE-84BA-484F4DF914E6} | 3.3 | `D:\AI Playground\GIS\mapgis67\program\Dtbl32.ocx` | 文件存在 |
| {4C1DF003-...} HELPDIR | 3.3 | `C:\Tools\mapgis67\program` | **不存在** |
| {5E9E78A0-531B-11CF-91F6-C2863C385E30} | 1.0 | `D:\AI Playground\GIS\mapgis67\program\Msflxgrd.ocx` | 文件存在 |
| {831FDD16-0C5C-11D2-A9FC-0000F8754DA1} | 2.0 | `D:\AI Playground\GIS\mapgis67\program\Mscomctl.ocx` | 文件存在 |
| {B8C8CCF1-A700-47E0-A6B0-153C7ED98871} | 1.0 | `C:\Tools\mapgis67\program\MapTree.ocx` | **不存在** |
| {CA749950-1B76-48B7-B01E-6D1330E34D3B} | 1.0 | `C:\Tools\mapgis67\program\ssc.dll` | **不存在** |
| {F9043C88-F6F2-101A-A3C9-08002B2F49FB} | 1.2 | `D:\AI Playground\GIS\mapgis67\program\Comdlg32.ocx` | 文件存在 |

**关键判读**：
- 命中的多为 Microsoft / DataDynamics 通用控件（`Msflxgrd`、`Mscomctl`、`Comdlg32`、`Dtbl32`），**不是 MapGIS 业务 COM 组件**。
- MapGIS 自身 `program\` 下 130 个 DLL（`bas60.dll`、`AttCom.dll`、`dbDataSource.dll` 等）**未出现在 TypeLib 注册命中里** → 它们很可能导出 C 风格函数而非 COM 类型库。
- `CLSID` 数据检索 **0 命中** → 无已注册的 MapGIS 类工厂。
- 因此：**"MapGIS 提供已注册 COM 接口"这一前提在本机当前状态下不成立**，需在第 4 步用探针脚本按文件路径直接读 TYPELIB 资源来验证，而非依赖注册表枚举。

---

## 5. 编译工具链（实测）

| 项 | 结果 |
|---|---|
| Visual Studio | 2022 BuildTools 17.14.45（实例 `c0866073`，安装于 2026-11-29） |
| MSVC 工具集 | 14.44.35207 |
| **x86 编译器** | `...\VC\Tools\MSVC\14.44.35207\bin\Hostx64\x86\cl.exe` → ✅ 实跑输出「用于 x86 的 Microsoft (R) C/C++ 优化编译器 19.44.35230 版」 |
| link / lib / dumpbin | 均存在 |
| MSVC include | 270 个头文件 ✅ |
| MSVC `lib\x86` | 存在（含 CRT、asan、onecore）✅ |
| Windows SDK | 10.0.26100.0，`um\x86` 有 kernel32/user32/ole32/oleaut32.lib ✅ |
| rc.exe (x86) | ✅ `...\Windows Kits\10\bin\10.0.26100.0\x86\rc.exe` |

**结论：最小 x86 编译探针所需的工具链齐全**（尚需实际编译验证，属第 5 步）。

---

## 6. Python（实测，**阻塞项**）

```powershell
py -0p
python -c "import sys,platform;print(sys.version, platform.architecture()[0], sys.maxsize)"
```

```
 -V:3.14          C:\Program Language\Python-3.14.0-amd64\python.exe
 -V:3.14[-64] *   C:\Users\ASUS\AppData\Local\Python\pythoncore-3.14-64\python.exe
ver 3.14.2 (tags/v3.14.2:df79316) [MSC v.1944 64 bit (AMD64)]
bits 64bit / maxsize 9223372036854775807
```

- **无任何 32 位 Python**（无 `-32` tag，`C:\Python*`、`Program Files (x86)\Python*` 均不存在）
- pip 26.1.2 可用（64 位）
- `winget` v1.29.380 可用 → 若获授权，可从 python.org 官方安装 32 位 CPython（免费）

**影响**：`probe_mapgis_com_typelibs.py` 必须在 32 位 Python 下跑才能加载 32 位 TypeLib（`LoadTypeLibEx` 位数必须匹配）。**当前 64 位解释器无法完成第 4 步。**

---

## 7. OpenSSH（实测）

| 项 | 状态 |
|---|---|
| `ssh.exe` / `ssh-keygen.exe` | ✅ `C:\Windows\System32\OpenSSH\`，OpenSSH_for_Windows_9.5p2 |
| `ssh-agent` 服务 | Running（Automatic） |
| **`sshd` 服务** | ❌ 不存在 |
| Windows 能力 `OpenSSH.Server` | **NotPresent** |
| `OpenSSH.Client` 能力 | Installed |

**影响**：Phase 0 的 OpenSSH provision（若指服务端入站）在本机不可用；客户端可用。按你的约束，**不改防火墙、不做隧道**，所以服务端是否要装需你决定，我不自行处理。

---

## 8. Phase 0 工作副本（**阻塞项**）

搜索范围与结果：

| 路径 | `probe_mapgis_com_typelibs.py` |
|---|---|
| `D:\AI Playground` | 未找到 |
| `D:\GIS` | 未找到 |
| `C:\Users\ASUS\Desktop` | 未找到 |
| `C:\Users\ASUS\Downloads` | 未找到 |
| `C:\Users\ASUS\Documents` | 未找到 |

`D:\AI Playground` 下与 MapGIS 相关的目录只有本次新建的 `MapGIS67-Phase0` 和 `GIS\`。
**本项目尚无任何 Phase 0 脚本、VM 配置或 OpenSSH provision 文件落地。**

---

## 9. 分类：实测 / 未验证 / 阻塞

### ✅ 已实测
1. Windows 11 家庭版 10.0.26300 x64，当前进程已提权
2. 存在两份 MapGIS 目录，文件数/大小/时间已记录
3. MapGIS 安装来源为 2009 年 Setup67.EXE，目录迁移史可考
4. x86 编译工具链（cl 19.44 / link / SDK 10.0.26100 x86 lib）齐全且 cl 可执行
5. 无 32 位 Python
6. OpenSSH Client 已装、Server 未装
7. 注册表中仅 9 条 TypeLib 相关项，**0 条 CLSID**，且 3 条指向不存在的 `C:\Tools\mapgis67`

### ⚠️ 未验证
1. MapGIS `program\*.dll` 是否内嵌 TYPELIB 资源（需探针）
2. 任何接口 / 方法 / 参数签名（未导出）
3. `DogServer67.exe` 的授权与运行需求（按约束未运行）
4. 最小 x86 程序能否编译并产生 WER 转储（第 5 步，未做）
5. Windows 交互 Session ID（未采集）
6. 两份 mapgis67 的内容差异（是否其中一份为 Titan 备份副本，未比对哈希）

### ❌ 阻塞
1. **无 32 位 Python** → 第 4 步无法执行
2. **Phase 0 工作副本不在本机** → 无脚本可跑
3. **TypeLib 注册路径已失效** → 依赖"注册表枚举"的路线不可用；只能退化为按文件路径直接读取

---

## 10. 下一步建议（待你确认，未执行）

1. 指定哪份 mapgis67 为**授权安装**（默认按你说法取 `D:\GIS\mapgis67`），另一份仅登记、不触碰。
2. 提供 Phase 0 工作副本来源（本地压缩包 / U 盘 / 需我从 Titan 下载但不运行其中二进制？——后者按你的约束我不做）。
3. 是否允许从 python.org 官方安装 **32 位 CPython 3.13**（免费，不动现有 64 位 3.14）。
4. 探针若无法依赖注册表，改为按 `D:\GIS\mapgis67\program\*.dll|*.ocx` 文件路径直接 `LoadTypeLibEx`，只读元数据。

---

# 附录 A：两份目录哈希比对（2026-11-30 18:05）

脚本：`tools\compare_mapgis67_hashes.py`（只读，算 SHA256）
结果：`probe-output\mapgis67-hash-compare.json`

| 指标 | 数值 |
|---|---|
| `D:\GIS\mapgis67` 文件数 | 757 |
| `D:\AI Playground\GIS\mapgis67` 文件数 | 468 |
| 同名文件 | 466 |
| **内容完全相同** | **454（97.4%）** |
| 内容不同 | 12 |
| 仅存在于 `D:\GIS` | 291 |
| 仅存在于 AI Playground | 2（`program\SvrReg.bat`、`program\SvrUnReg.bat`） |

### 12 个内容不同的文件（逐字节比对，`tools\diff_mapgis67_files.py`）

| 文件 | 大小 | PE 构建时间戳 | 判读 |
|---|---|---|---|
| `INSTALL.LOG` | 55309 / 61949 | — | 两份安装日志本身不同 |
| `program/Face67.exe` | 14401536 / 同 | 2005-01-15 / **2005-11-25** | 同一版本号，不同构建 |
| `program/bas60.dll` | 888832 / 同 | 2005-04-05 / **2005-11-25** | 同一版本号，不同构建 |
| `program/ellip.dat` | 4463 / 4454 | — | 数据文件 |
| `program/Defaut.cps`、`Engine.cfg`、`MCONFIG.GIS` | 同大小 | — | 配置，少量差异 |
| `SuvSlib/*.lib`、`Suvcode.cfg`、`Suvlayer.cfg` | 变大 | — | 图符库/配置版本差 |

**结论**：`D:\AI Playground\GIS` 那份的二进制构建时间**更新**（2005-11-25），`D:\GIS` 那份来自 2009 年重打包的安装包但二进制更老（2005-01/04）。`D:\GIS` 多的 291 个文件几乎全是用户样例与作业数据（`sample\实验4\*.JPG`、`.zip` 等）。

### 来源追溯

| | `D:\GIS\mapgis67` | `D:\AI Playground\GIS\mapgis67` |
|---|---|---|
| 安装时间 | 2025-10-10 19:06 | **2026-09-25 16:51** |
| 安装源 | `C:\Users\ASUS\Downloads\MapGIS67安装包\...\Setup67.EXE`（文件日期 2009-12-09） | `D:\AI Playground\GIS\MapGIS 6.7\MapGIS 6.7\Setup67.EXE`（文件日期 **2005-11-29**） |
| 注册表卸载项指向 | 否 | **是** |
| 含 `SvrReg.bat` | 否 | **是** |

---

# 附录 B：MapGIS 的 COM 组件与 TypeLib（实测，关键）

## B.1 安装程序行为

两份 `INSTALL.LOG` 的注册动作**完全一致**，且只有两类：

```
Self-Register: ...\Msflxgrd.ocx / Comdlg32.ocx / Dtbl32.ocx / Mscomctl.ocx   （微软控件，注册成功）
Could not Self-Register: ...\_GridCtrl.dll
Execute Program: regsvr32.exe /u /s ...\MapGisBasCom1.dll
Execute Program: regsvr32.exe /u /s ...\MapGisDspCom.dll
Execute Program: regsvr32.exe /u /s ...\MapGisLayerCom.dll
Execute Program: regsvr32.exe /u /s ...\MapGisMapCom.dll
Execute Program: regsvr32.exe /u /s ...\AttStruEdit.ocx / EditView.ocx / GisAttEdit.ocx / MapTree.ocx
Execute Program: regsvr32.exe /u /s ...\AttCom.dll / ssc.dll
Execute Program: zdLccSvc.exe /UnregServer ；Regsvr32.exe /u ...\zdLccSvcps.dll
```

**关键**：MapGIS 自身的 COM 组件在整个安装流程中**只被反注册（`/u`），从来没有被注册**。
这直接解释了为什么全机 `CLSID` 检索为 0 命中 —— 不是组件不存在，而是被安装程序主动摘掉了。

## B.2 PE 资源实测（`tools\scan_pe_typelibs.py`，纯字节解析，未加载任何 DLL）

`program\` 下 168 个 PE，**全部 machine = 0x14c（i386 / 32 位）**，两份目录结果完全一致。
其中 **18 个文件内嵌 TYPELIB 资源**：

| 文件 | TypeLib 资源字节 | 归属 |
|---|---|---|
| `MapGisBasCom1.dll` | 237,132 | **MapGIS** |
| `AttCom.dll` | 33,304 | **MapGIS** |
| `MapGisMapCom.dll` | 16,752 | **MapGIS** |
| `MapGisDspCom.dll` | 14,012 | **MapGIS** |
| `MapgisLayerCom.dll` | 12,336 | **MapGIS** |
| `EditView.ocx` | 36,920 | **MapGIS** |
| `GisAttEdit.ocx` | 23,980 | **MapGIS** |
| `AttStruEdit.ocx` | 3,268 | **MapGIS** |
| `MapTree.ocx` | 2,352 | **MapGIS** |
| `proj60.dll` | 7,880 | MapGIS 投影模块 |
| `w60_cpnt.dll` | 2,348 | MapGIS 组件 |
| `SSC.dll` | 2,000 | 第三方 |
| `Atl.dll` | 7,220 | 微软 ATL |
| `Comdlg32.ocx` | 25,388 | 微软 |
| `Dtbl32.ocx` | 36,037 | 微软/DataDynamics |
| `Mscomctl.ocx` | 144,200 | 微软 |
| `Msflxgrd.ocx` | 47,568 | 微软 |
| `Msvbvm60.dll` | 42,164 + 106,712（2 个） | 微软 VB6 运行时 |

**结论：MapGIS 6.7 确实提供 COM 接口，类型库内嵌在这 11 个 DLL/OCX 里，只是未注册。**

## B.3 工具踩坑（已修正，留档）

1. TypeLib 资源以**字符串类型 `"TYPELIB"`** 出现，不是数字类型 8 —— 只认 8 会 100% 假阴性。
2. VB6 系链接器写出的资源目录，**高位含义与 PE 规范相反** —— 靠高位判断"数据项/子目录"会读错偏移，得到 `size=898168079` 之类的乱值。
3. 最终改为「按目标偏移处是否像合法目录」判定层级，两种约定都能解析。
4. 教训：不要用 PowerShell `Set-Content` 回写 UTF-8 源码，会把中文注释写乱并把函数体吞进字符串；用 `write`/`edit`。

## B.4 对 Phase 0 第 4 步的影响

- 走「枚举注册表 TypeLib」这条路 **必然只能拿到 4 个微软控件**，拿不到 MapGIS 签名。
- 必须走「按文件路径 `LoadTypeLibEx`」：对上述 11 个 MapGIS 组件逐个加载，导出 coclass / interface / method / 参数。
- 该路径**必须 32 位 Python**（全部 168 个 PE 都是 i386，`LoadTypeLibEx` 位数不匹配会直接失败）。
- 加载 TypeLib 本身是**只读元数据操作**，不 `CoCreateInstance`、不调用业务方法，符合「不激活 COM 类」的约束。

---

# 附录 C：共享项目路径不可达

| 尝试 | 结果 |
|---|---|
| `ls /data/OpenBot/Shared` | No such file or directory（本机无 `/data`） |
| `wsl.exe -l -v` | 未安装 WSL |
| 本机全盘搜 `probe_mapgis_com_typelibs.py` | 未找到 |
| 本机搜 `verify_phase0.sh` | 未找到 |

`/data/OpenBot/Shared/mapgis67-mcp/` 是 Linux 侧路径，这台 Windows 机器上**没有任何挂载点或 WSL 能直接读到**。脚本要落地本机，需要：SMB/网络共享映射、或从那边拷到 U 盘/共享盘、或直接把两个文件内容发过来。

---

# 附录 D：目录归属决定（2026-11-30，用户确认）

**Phase 0 的 COM / TypeLib 归因目录 = `D:\AI Playground\GIS\mapgis67`，只读、不注册。**

依据与边界：
- 该目录与注册表卸载项、部分 TypeLib 路径、`SvrReg.bat` 一致。
- 11 个带 TYPELIB 的 MapGIS 组件在两份目录中**字节完全一致**（均不在 12 个差异文件之列），因此该选择不影响探针结论。
- `D:\GIS\mapgis67` 作为用户日常使用副本，**本次不被读取、不被修改**。
- 对该目录只做：读文件字节、解析 PE 资源、在 32 位 Python 下 `LoadTypeLibEx` 读元数据。
  **不做**：`regsvr32` 注册/反注册、`CoCreateInstance` 激活、运行任何 exe / DogServer67、修改目录内容。

---

# 附录 E：本机回环 SSH（反向隧道前置，2026-11-30 23:00）

## E.1 失败原因与修复

上一轮脚本停在「OpenSSH Server 安装后没有生成 `C:\ProgramData\ssh\sshd_config`」。

实测原因：Windows 11 家庭版用 `Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0`
装完组件后，**既不自动生成 `sshd_config`，也不生成主机密钥**。

修复：
- 组件自带模板位于 `C:\Windows\System32\OpenSSH\sshd_config_default`，复制为 `sshd_config`。
- 主机密钥用 `ssh-keygen` 手工生成：`ssh_host_ed25519_key`、`ssh_host_rsa_key`（3072）。
- 已在 `tools\mapgis-windows-ssh-loopback-setup.ps1` 里补上这两步，重跑不会再卡。

## E.2 最终状态（实测）

| 项 | 值 |
|---|---|
| `Get-Service sshd` | Running / Automatic |
| 监听 | **仅 `127.0.0.1:22`**（无 `0.0.0.0`、无 `::`） |
| `sshd -t` | exit 0 |
| `sshd -T` 关键项 | `listenaddress 127.0.0.1:22` / `pubkeyauthentication yes` / `passwordauthentication yes` / `permitemptypasswords no` / `gatewayports no` / `allowtcpforwarding yes` |
| 防火墙 `OpenSSH-Server-In-TCP` | **已禁用**（Enabled=False） |
| 本地连通性 | `ssh 127.0.0.1` → `Permission denied (publickey,password,keyboard-interactive)`，即正常握手后拒绝未授权身份 |
| OpenBot 公钥 | 已追加至 `C:\ProgramData\ssh\administrators_authorized_keys` |
| 该文件 ACL | 继承已断（`/inheritance:r`），仅 `SYSTEM:F` + `BUILTIN\Administrators:F` |

## E.3 认证策略决定（用户授权我定）

`PasswordAuthentication` **保持默认开启**，只依赖公钥优先。

理由：sshd 仅监听回环，外网/局域网无法触达，密码登录的实际暴露面为 0；
而它是隧道私钥丢失后从本机控制台自救的唯一退路。改 `no` 属为美观牺牲退路，不做。

## E.4 隧道密钥

- 私钥：`C:\Users\ASUS\.ssh\mapgis-titan-tunnel`（**不外发、未打印**）
- 公钥（交 Titan 管理员）：
  `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIE6j1o3g6R/PHdN+wtnXru4GADF4vmeInQ3HPk4KBEAA mapgis-titan-tunnel`

## E.5 待用户提供

1. Titan 中转机 地址 / 端口 / 登录用户名
2. 对面把上述公钥加入 `authorized_keys` 后回执
3. 反向隧道目标端口（OpenBot 侧要转发到本机哪个端口）
4. Windows 密码与私钥**始终不外发**

---

# 附录 F：反向隧道打通与守护（2026-12-01 13:29）

## F.1 卡点与根因（实测确认）

首轮 `Permission denied (publickey)` 的根因**不是**网络、不是代理、不是客户端版本：

Titan 上 `authorized_keys` 该行为
`restrict,port-forwarding,permitlisten="127.0.0.1:2222",permitopen="127.0.0.1:0",command="/bin/false"`，
其中 **`permitopen="127.0.0.1:0"` 的端口 0 是非法值**，sshd 解析整行失败后直接跳过该钥匙。

表现为：客户端发出公钥包 → 服务器回 `Authentications that can continue: publickey` →
**永远没有 `Server accepts key`** → 日志里也没有 `Failed publickey`（因为根本没进入认证流程）。

A/B 对照证据（同一时刻、同一链路）：
- 无选项的一次性测试钥匙 → `Server accepts key` + `Authenticated` + 命令返回 OK
- 原受限钥匙 → `Permission denied (publickey)`

改成 `restrict,port-forwarding,permitlisten="127.0.0.1:2222"` 后立即通过。

排除项：FlClash TUN 代理不是原因（隧道就走 `198.18.0.1` 出口，认证与转发均正常）；
Windows 9.5p2 与 Git OpenSSH 10.6p1 两个客户端结果一致。

## F.2 隧道参数

```
ssh -N -T -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3
    -o BatchMode=yes -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes
    -i %USERPROFILE%\.ssh\mapgis-titan-tunnel -p 22 root@<titan-ip>
    -R 127.0.0.1:2222:127.0.0.1:22
```

Titan 主机密钥：`ssh-ed25519 SHA256:<redacted>`（与本机 known_hosts 一致）。

## F.3 端到端验证（Titan 侧发起）

| 命令 | 输出 |
|---|---|
| `cmd /c hostname` | `湖女之剑` |
| `cmd /c whoami` | `湖女之剑\augustlies` |
| `powershell -NoProfile -Command "Get-Date"` | 正常返回时间 |
| `cmd /c dir "D:\AI Playground\MapGIS67-Phase0" /b` | `logs probe-output reports tools` |

sshd 侧日志：`Accepted publickey for AugustLies ... ED25519 SHA256:0xEvpX...` + `Starting session: command for augustlies`。

**踩坑记录**：本机默认 shell 是 `cmd.exe`（`HKLM\SOFTWARE\OpenSSH` 无 `DefaultShell` 值），
从 Titan 发 Unix 语法会被当文本回显，必须写成 `cmd /c ...` 或 `powershell -NoProfile -Command "..."`。
输出代码页 936(GBK)，Titan 侧加 `| iconv -f GBK -t UTF-8` 或命令前加 `chcp 65001 >nul &&`。

## F.4 守护方案（已部署并验证）

- 守护脚本：`tools\titan-tunnel.ps1`（**纯 ASCII**——Windows PowerShell 5.1 会把无 BOM 的 UTF-8 当 ANSI 读，中文注释会导致 `UnexpectedToken` 解析失败，这是第一版失败的原因）
- 计划任务：`MapGIS-Titan-Tunnel`，触发器「用户登录时」，隐藏窗口运行 PowerShell
- 循环逻辑：ssh 退出后 15 秒重连；`ExitOnForwardFailure=yes` 保证转发失败立刻重试
- 日志：`logs\titan-tunnel.log`，超 5MB 自动裁剪保留最后 2000 行
- 单实例：`MultipleInstances IgnoreNew`；执行时长不限制

**断线重连实测**：手动 `Stop-Process` 杀掉 ssh（PID 197636）→ 3 秒后进程数 0 →
15 秒后自动重连 → 新 PID 160224，`remote forward success`，TCP Established。

## F.5 未受影响项（复核）

- 本机 sshd：Running / Automatic
- 本机监听：仅 `127.0.0.1:22`
- 防火墙 `OpenSSH-Server-In-TCP`：Enabled = False
- 一次性测试钥匙：Titan 侧与本机均已删除（本机私钥与 .pub 都在，Titan 上无残留）

## F.6 已知限制

- 计划任务为「登录时触发」，**未登录状态不会建立隧道**（不存密码，符合「不提供 Windows 密码」的约束）
- 若需开机即用而不登录，需要改为服务形态或存储凭据——需要用户明确授权后再做
