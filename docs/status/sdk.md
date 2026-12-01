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
- 尚未在 Windows 运行扫描器。`dumpbin` 对真实 DLL/静态库的符号扫描等待 Windows SDK 环境。
- 未验证任何 SDK 调用签名、x86 ABI、结构体布局或字段偏移。需授权 SDK 与 x86 编译探针。
- 未构建或运行 `mapgis_smoke.exe`。这项工作等待授权 SDK、Infra Windows 实机验收及适用的只读输入样本。

以上缺项保持未验收状态，不从上游文档、合成输入或导出符号推定真实 SDK 能力。
