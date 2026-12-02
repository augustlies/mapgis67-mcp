# 本机环境事实（唯一权威来源）

> 更新日期：2026-12-02　｜　说明：本文件是全项目关于本机硬件、系统、Python、编译工具链与 MapGIS 安装状态的唯一事实源；其他文档只链接、不复述。

## 1. 工作目录与仓库

- **唯一施工仓库**：`D:\AI Playground\mapgis67-mcp`（Git 分支 `master`）。
- 历史遗留目录 `D:\AI Playground\MapGIS67-Phase0` 已被中和并降级为待删旧目录；其盘点报告与静态分析产物已回收到本仓库 `docs/research/` 与 `scripts/scan_pe_typelibs.py`。

## 2. 操作系统与权限

- 主机：`湖女之剑`
- 系统：Windows 11 家庭版 中文版，10.0.26300，x64
- 交互桌面：存在活动用户 Console Session（Session ID > 0，随登录变化）。

## 3. Python 与虚拟环境

- 系统已安装 64 位 Python 3.14.2（`C:\Users\ASUS\AppData\Local\Python\pythoncore-3.14-64\python.exe` 等），**本机无 32 位 Python**。
- 64 位环境已安装 `pywin32==312`；项目专用虚拟环境位于 `C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv`（含 `mcp==2.3.0`、`mapgis2shp==2.7.3` / `pymapgis`、`geopandas`、`pytest` 等，并以可编辑模式安装 `D:\AI Playground\mapgis67-mcp`）。因 `D:\AI Playground\mapgis67-mcp` 目录存在既有 NTFS ACL（含 `Everyone Deny DeleteSubdirectoriesAndFiles`）导致仓内新建 `.venv` 无法加载 `_ssl.pyd`，故将虚拟环境置于持久化 `%LOCALAPPDATA%` 路径，未改动任何目录 ACL。本机无 32 位 Python。

## 4. C/C++ 编译工具链（仅作后续 R2/R3 参考）

- Visual Studio 2022 BuildTools（17.14.45）+ MSVC 14.44.35207（Hostx64\x86 `cl.exe`、`link.exe`、`dumpbin.exe`、`undname.exe` 可用）+ Windows SDK 10.0.26100.0（含 `um\x86` 与 `x86\midl.exe`）。
- 上述工具已在本机通过合成 x86 编译与 PE 架构（`0x14c`）检查；未对 MapGIS 头文件或库进行链接。

## 5. MapGIS 6.7 本机安装状态（只读实测）

- 本机存在两份 MapGIS 6.7 目录（均无 `.h` / `.hpp` / `.idl` / `.tlb` 头文件，也无 `Include` / `Lib` / `Doc` 目录；`CLIB`/`Slib` 下的 `.lib` 非 COFF 导入库）：
  1. `D:\GIS\mapgis67`：757 个文件（约 420 MB），2025-10-10 安装，用户日常使用目录，含丰富样本（`sample\`）。
  2. `D:\AI Playground\GIS\mapgis67`：468 个文件（约 108.5 MB），2026-09-25 安装，注册表卸载项指向该目录，含 `SvrReg.bat` / `SvrUnReg.bat`（详见 [windows-local-inventory-2026-11-30.md](research/windows-local-inventory-2026-11-30.md)）。
- 两份目录中 11 个内嵌 `TYPELIB` 资源的 MapGIS PE32 x86 组件（`MapGisBasCom1.dll` 237 KB 等，见 [pe-typelib-resources-2026-11-30.json](research/pe-typelib-resources-2026-11-30.json)）字节完全一致。
- **COM 注册状态**：安装日志（`INSTALL.LOG`）显示安装过程对 MapGIS 自身 COM 组件仅执行了 `regsvr32 /u`（反注册），注册表中无有效 MapGIS CLSID/TypeLib；元数据提取须按文件路径读取。
- **DLL 导出线索**：`dumpbin /exports` 只读检查显示 `bas60.dll` 导出 379 个符号（含 `_LoadFile`、`_SaveFile`、`_SetPackFlag` 及 `C60_WorkArea` 等 C++ 类），`vbW60Area.dll` 导出 685 个符号（含 `bLoadFile`、`bSaveFile`、`bAppendPnt`、`bEditAtt` 等），`n60_oper.dll` / `ToolKit.dll` 导出弹窗 API `_nInputFileName` / `_MyInputFileName`。
- **授权与服务**：`MAPGIS Licence Service` 服务存在但当前已停止；`DogServer67.exe` 授权状态与启动要求未验证。**R1 纯 Python 只读后端（`pymapgis`）不加载或调用任何 MapGIS 二进制，不依赖授权服务或加密狗。**

## 6. 网络与隧道安全状态

- 2026-12-02 已停用并注销本机计划任务 `MapGIS-Titan-Tunnel`，停止并禁用 `sshd` 服务，清空 `C:\ProgramData\ssh\administrators_authorized_keys`，并删除本机隧道密钥 `mapgis-titan-tunnel*`。
- 单机模式下不使用 Docker、WSL、SSH 隧道或远程主机（Titan 远端 `authorized_keys` 清理需用户另行确认）。
