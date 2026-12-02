# SDK 线状态

更新时间：2026-12-01

## 已完成

- 2026-12-01：从 `湖女之剑` 的真实安装 `C:\3DMine Plus Mining Software Remote\demo` 采集 12 个 `.WT`/`.WL` 样本到 `sdk/samples/`（原件未改）。在 Titan 用 `mapgis2shp==2.7.3` 只读解析全部 12 个，拿到类型、记录数、几何、字段和 bbox；`.WL` 为 LINE、`.WT` 为 POINT，`crs` 均为 null。详见 [真实样本读回证据](../research/real-mapgis-samples-2026-12-01.md)。这是读侧旁路证据，**不是** SDK ABI 证据。安装树中发现 `bin\nt_i386\Module_Mapgis.dll`（x86，712192 字节）和注册表 `HKCU\SOFTWARE\MapGIS\MAPGIS6x编辑系统`，但未找(MapGIS)公开头文件或 TypeLib；DLL 仅列文件，未载入、未查导出表、未调用。接口线本轮因无 Windows 私钥未能独立登录，故该证据由总控用基建身份采集。
- 核实上游包名：PyPI `mapgis2shp==2.7.3` 是 `leecugb/mapgis2shp` 项目，导入名为 `pymapgis`，许可证 Apache-2.0。PyPI `pymapgis==1.0.2` 是 `pymapgis/core` 的另一项目，MIT 许可证，与 MapGIS 6.x/67 Reader 无关。
- 新增 `scripts/verify_pymapgis.py`，对上游发布的七个 USGS 衍生 WT/WL/WP 样本按 SHA-256 做只读预检，校验 Reader 的记录数、元数据、几何和属性，再在系统临时目录导出 GeoPackage、GeoJSON 并重新读回核对。Titan 实测 7 层、8,512 条记录、14 次导出全部通过，输入哈希未变化。
- 新增 `scripts/scan_mapgis_sdk.py`，实现 Include/Lib/Doc 索引、声明行号与文件哈希记录、主题分类、版本标注，以及 `dumpbin` 符号扫描。合成头文件、`.def` 和文档的临时测试通过。扫描器默认将签名与布局标为未验证。
- 新增 `scripts/probe_mapgis_com_typelibs.py`，面向 Windows 32 位 Python/pywin32，只用 `pythoncom.EnumTypeLibs`、`LoadRegTypeLib` 与 TypeInfo 元数据方法读取已注册 TypeLib，并导出接口/类、FUNCDESC、参数类型与原始 flags 的 JSON/文本。FUNCDESC 解析兼容当前 pywin32 的 `PyFUNCDESC` 10 项序列及 11 项 raw FUNCDESC 布局，合成自测覆盖 Load 和 property get/set。`py_compile`、AST 解析与 `--self-test` 通过。尚未在用户 Windows 来宾或真实 32 位 pywin32 上运行，不能据此报告实际注册 TypeLib 清单或真实 COM 接口验收。当前 pywin32 tuple 布局参考 [PyFUNCDESC.cpp](https://github.com/mhammond/pywin32/blob/main/com/win32com/src/extensions/PyFUNCDESC.cpp)。
- 研究说明、逐层机器证据及合成测试输出已归档在 `docs/research/`。

## 实测命令与环境

在 Titan Linux x86_64、Python 3.11.2 上执行。因主机缺 `python3-venv`，包依赖通过 pip `--target /tmp/mapgis67-sdk-20261130/site-packages` 安装，没有改系统包目录。

```sh
python3 -m pip install --target /tmp/mapgis67-sdk-20261130/site-packages 'mapgis2shp==2.7.3'
PYTHONPATH=/tmp/mapgis67-sdk-20261130/site-packages python3 /tmp/mapgis67-sdk-20261130/scripts/verify_pymapgis.py
PYTHONPATH=/tmp/mapgis67-sdk-20261130/site-packages python3 /tmp/mapgis67-sdk-20261130/scripts/scan_mapgis_sdk.py --self-test
```

详细来源、复现步骤与逐层结果见 [MapGIS Linux SDK 旁路验证](../research/mapgis2shp-linux-2026-11-30.md)。

## 未覆盖及后续依赖

- 2026-12-01 按总控请求准备只读复查 Windows“湖女之剑”上的 SDK 目录与 Python 环境。本代理当前会话没有原有 Windows SSH 私钥：总控指定的 `.../tmp/mapgis-openbot-to-windows-phase0` 路径对本代理不可读（属另一代理的私有目录），本代理目录中也没有该身份或 SSH 配置；因此本轮未能登录 Windows，不能把以前的盘点或推测写成新实测。未扫描 Include/Lib/Doc，未运行 TypeLib 探针，真实 TypeLib/ABI 仍未验收。需总控/Infra 持有原登录身份执行只读检查，或授权在本代理会话提供该身份后再测；本轮未安装、更改或复制任何 Windows 环境文件。

- 2026-11-30 按用户授权静态盘点 Titan 私有云盘备份。归档为 796 个条目的安装/运行时与样本目录备份，不是可确认来源授权的 SDK 发行包。未发现 Include/Doc、头文件、IDL 或独立 TLB，18 个 `.lib` 均未识别为 COFF object。归档里 5 个 COM DLL 和 8 个 OCX 是 PE32 x86，静态导出含 COM 注册入口，资源树含 `TYPELIB`。这提供 COM 方向的研究线索，但不证明软件许可、系统注册或可运行。详见 [归档静态盘点](../research/mapgis67-archive-audit-2026-11-30.md)。
- 2026-11-30 后续从 5 个 OCX 的 PE 资源只读提取 TLB，并用临时 `winedump` 静态解析。`GisAttEdit.ocx` TypeLib 含 `IWorkArea`、`IRecordSet`、`IRecord`、`IField_Head` 等接口和若干 IID/方法名；`IWorkArea::Load/Save` 返回 `HRESULT`，四个 BSTR 参数的 `paramflags=0x31`（FIN、FOPT、FHASDEFAULT），`BOOL* rtl` 的 `paramflags=0x0a`（FOUT、FRETVAL）。具体默认值未复核。`EditView.ocx` 含 `IMap`、`IMapLegend`、`IMapSurround`、`ILegendItem`；`MapTree.ocx` 含 `_MapTreeCtrl` 与 `ReloadTree`/`SetMap`/`GetMap`；`AttStruEdit.ocx` 含 `_DAttStruEdit` 与 `AttachArea`/`AttachStru`/`RefreshStru`。`Dtbl32.ocx` 使用 SLTG，TypeInfo 未完整解析。详细 IID 与提取 TLB SHA-256 见归档研究报告。此为静态 TypeLib 元数据，不是调用验证。
- TypeLib 接口 IID 不等于 coclass CLSID。尚未确认 OCX 的完整 CLSID/LIBID 映射、版本兼容、COM 注册与激活、线程模型或 STA 行为。TypeLib 方法名没有确认调用约定、x86 ABI、布局或运行表现。`MsiProc.chm` 有图像处理 API/二次开发帮助线索，HLP 内容未解析。用户授权研究归档不能替代厂商许可证明。
- 已从 Titan ZIP 条目流式复核 5 个参与 TypeLib 解析的 OCX SHA-256。归档哈希与来源文件哈希已列在归档研究报告的 TypeLib 表中，报告同时保留了提取 TLB 哈希。
- 样本中没有软删除标记字段，故真实软删除槽位行为未验证。需要授权样本实际包含已确认的 `active_flag = 0` 记录后才能补测。
- 尚无授权安装的 MapGIS SDK `Include/`、`Lib/`、`Doc/`，未生成正式 `sdk_headers_index.json`，也未扫描真实 SDK。
- Windows 上已运行扫描器的合成 self-test；**尚未扫描真实 SDK**。`dumpbin` 对真实 DLL/静态库的符号扫描等待 Windows SDK 环境。
- 未验证任何 SDK 调用签名、x86 ABI、结构体布局或字段偏移。需授权 SDK 与 x86 编译探针。
- 未构建或运行 `mapgis_smoke.exe`。这项工作等待授权 SDK、Infra Windows 实机验收及适用的只读输入样本。

以上缺项保持未验收状态，不从上游文档、合成输入或导出符号推定真实 SDK 能力。

## 2026-12-01 Windows 本地增量自测

- `scripts/scan_mapgis_sdk.py` 的 synthetic self-test 现在要求每条合成记录具有非空相对 `source` 和非空字符串 `verification_status`；缺字段、`None` 或空值以断言失败处理，不会调用 `.replace` 崩溃或因缺值漏检。
- self-test 含显式负例，逐项断言被拒：`source` 为空字符串、`None`、纯空白或缺失；`verification_status` 为 `None`、空字符串、纯空白、非字符串（`7`）或缺失。其中 `source=None`、`source` 纯空白、`verification_status` 纯空白为 2026-12-01 补充；复测 `--self-test` 通过，完整 `PYTHONPATH=src python -m pytest -q`（隔离虚拟环境）为 `15 passed, 1 skipped in 7.32s`。
- 使用隔离虚拟环境 `C:\Users\ASUS\AppData\Local\Temp\mapgis67-mcp-test-venv` 执行 `python scripts/scan_mapgis_sdk.py --self-test`，通过。完整本地 `python -m pytest -q` 为 `15 passed, 1 skipped in 7.13s`；`git diff --check` 通过。
- 2026-12-02：隔离副本 `C:\Users\ASUS\AppData\Local\Temp\mapgis67-e2-lineno`（基于导出的 `9b8d0b3`）的 `scripts/scan_mapgis_sdk.py --self-test` 经独立复跑输出 `synthetic scanner test passed (temporary inputs only; no SDK scanned)`，退出码 0；覆盖 LF/CRLF、BOM、注释、`#define` 与多行声明。该结果仅代表合成输入。旧版回归失败由架构线报告，未在本记录中独立重跑。
- 安全事件披露：此前 pi 曾误将 scanner 改动写入主工作树 `scripts/scan_mapgis_sdk.py`。该文件已有差异，现有差异的来源无法可靠归因；保持原状，未回滚、覆盖、stash 或清理。**不得据此声称主工作树未受影响。**
- 以上合成测试未扫描真实 SDK、未调用 `dumpbin`、未加载 DLL、未生成正式索引；真实 SDK 签名、x86 ABI、结构体布局和字段偏移仍未验证。

- 仅使用临时合成输入；未扫描真实 SDK、未分析 SDK 二进制。所有签名、x86 ABI、布局与字段偏移仍未验证。

## 2026-12-02 M3 授权目录有界清点

- 经授权根目录 `D:\AI Playground\GIS\mapgis67` 执行只读、有界清点：查看根目录顶层；对选定的可能目录 `CLIB`、`Slib`、`Slib5000`、`SuvSlib`、`program` 仅查看一层；在根目录内有界搜索目录名 `Include`、`Lib`、`Doc`、`TypeLib`、`tlb`，并有界搜索文件扩展名 `.h`、`.hpp`、`.idl`、`.tlb`、`.odl`。未跟随链接。此清点范围内未找到上述命名目录或扩展名文件；结论仅限该有界范围。
- `program` 顶层有 130 个 DLL/OCX 文件；仅对以下 9 个选定候选记录文件名、字节大小、mtime 和 SHA-256，**不代表对全部二进制做了审计**：

| 相对路径 | 字节 | SHA-256 |
|---|---:|---|
| `program/AttStruEdit.ocx` | 126976 | `c42e9beaf8e124df77860d70133068b11f3fce618c392ce75d92b3fd6973159b` |
| `program/Dtbl32.ocx` | 498176 | `5aef9ed257de0a5ecbd5c1397f3c34e42627ea82ddd0ef571185e5fa43a35f35` |
| `program/EditView.ocx` | 1011712 | `55e1d4cdb4d0f164527a602eb2ae93ab6e46011aa48d6f3f3adcb717ed6bd29a` |
| `program/GisAttEdit.ocx` | 172032 | `1c3b0d59e90001b9cf3d025650b27df124d74fd6b89496a9349c4bdb9eefd738` |
| `program/MapTree.ocx` | 184320 | `a35b402cfa69a92c45528e5c3fd3d6b76ebb0192dd3969f4d51b7adb258f2061` |
| `program/MapGisBasCom1.dll` | 663552 | `dbad827ed7e1586d358a8d56ec8873be3f3a7ab005797c3c57460636747077d2` |
| `program/MapGisDspCom.dll` | 98304 | `af330ddf5320fa6bf1f0a4c915a188664e2e21c345c861aaa3c16205035f09aa` |
| `program/MapGisMapCom.dll` | 147456 | `f01519451e70e2a1ae4c419d7e4f42cfe447a85afcb8cda5a8d1449c248562df` |
| `program/MapgisLayerCom.dll` | 126976 | `b9daa169cddaed2b26e7f20944a56088fb3fbebdf51b9c7c396f143483d90a2c` |

- 清点仅记录上述候选的文件名、mtime、大小与哈希；未解析任何二进制、提取 TypeLib、加载/注册/执行文件、运行 `dumpbin` 或进行调用。README 的 UTF-8 读取尝试以 `ERR_INVALID_ENCODING` 失败；不据此推断产品或版本，也不根据时间戳推断产品/版本。
- **BLOCKED：**实际授权 SDK 头文件/IDL/TypeLib 获取及 MapGIS COM/ABI 验证。继续前需要用户确认来源与许可，以及 SDK 产品、版本和 build；提供授权头文件及相关声明、文件哈希和行号位置；提供授权 IDL/TLB 或精确批准的 COM 元数据来源；并提供匹配的 x86 编译器/工具链证据。此前 synthetic x86 probe 记录在 Infra 状态中，只证明工具链能力，不证明 MapGIS ABI。
