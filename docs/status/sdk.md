# SDK / 写入路线状态

更新日期：2026-12-02

## 2026-12-02 单机架构重置说明

- 根据独立审查结论，本机 MapGIS 6.7 安装（`D:\GIS\mapgis67` 与 `D:\AI Playground\GIS\mapgis67`）属于运行时发行包，**不存在公开 C SDK 头文件（`.h`/`.idl`/`.tlb`）或 COFF 导入库**。原 `M3`“必须提供授权 C 头文件与行号”作为验收门槛在本机不可达，现已解除。
- **读路径主线**：`mapgis2shp`（`pymapgis`）已由“旁路研究证据”正式升级为 **R1 本地只读与标准格式导出主后端**（详见 [docs/status/mcp.md](mcp.md)）。
- **原 M3 转为 R2（写入路线判定，限时 1 天）**：不再等待不存在的头文件，改按 `AGENTS.md` 新红线 1 评估三条本机已有线索：
  1. **COM / TypeLib（首选研究方向）**：已从 `MapGIS67-Phase0` 回收 [pe-typelib-resources-2026-11-30.json](../research/pe-typelib-resources-2026-11-30.json) 与 [scripts/scan_pe_typelibs.py](../../scripts/scan_pe_typelibs.py)。本机 11 个 MapGIS PE32 x86 组件内嵌 `TYPELIB` 资源（含 `MapGisBasCom1.dll` 237 KB 等），因安装时仅执行过 `regsvr32 /u` 而未注册，后续须改写 [scripts/probe_mapgis_com_typelibs.py](../../scripts/probe_mapgis_com_typelibs.py) 按文件路径读取而非枚举注册表。
  2. **DLL 导出与 C++ 修饰名**：只读 `dumpbin /exports` 已确认 `bas60.dll` 导出 379 个符号（含 `_LoadFile`、`_SaveFile`、`_SetPackFlag` 与 `C60_WorkArea` 等），`vbW60Area.dll` 导出 685 个 VB 包装函数（含 `bLoadFile`、`bSaveFile`、`bAppendPnt`、`bEditAtt` 等）。
  3. **本地帮助文档与授权边界**：`program\` 目录含 7 个 CHM 与 17 个 HLP；同时需由项目所有者确认 `DogServer67.exe` 与 `MAPGIS Licence Service` 的授权边界。

---

## 历史记录（2026-11-30 至 2026-12-01 研究成果索引）

以下早期调研与工具产出继续作为可复用资产保留：

- 公开/上游 reader 核对：`PyPI mapgis2shp==2.7.3`（`leecugb/mapgis2shp`，import 名 `pymapgis`，Apache-2.0），已验证 7 个 USGS 衍生图层（8,512 要素）与 12 个本机真实样本（[mapgis2shp-linux-2026-11-30.md](../research/mapgis2shp-linux-2026-11-30.md)、[real-mapgis-samples-2026-12-01.md](../research/real-mapgis-samples-2026-12-01.md)）。
- 归档静态盘点与 5 个 OCX 的嵌入式 TypeLib 静态解析（`GisAttEdit.ocx`、`EditView.ocx`、`MapTree.ocx`、`AttStruEdit.ocx`、`Dtbl32.ocx`）：见 [mapgis67-archive-audit-2026-11-30.md](../research/mapgis67-archive-audit-2026-11-30.md)。
- 回收的本机盘点报告与注册表日志：[windows-local-inventory-2026-11-30.md](../research/windows-local-inventory-2026-11-30.md)、[mapgis67-hash-compare-2026-11-30.json](../research/mapgis67-hash-compare-2026-11-30.json)、[reg-scan-mapgis-2026-11-30.log](../research/reg-scan-mapgis-2026-11-30.log)。
- 工具脚本（合成自测保留）：[scripts/scan_mapgis_sdk.py](../../scripts/scan_mapgis_sdk.py)（降级为可选工具，不作为里程碑门槛）、[scripts/verify_pymapgis.py](../../scripts/verify_pymapgis.py)、[scripts/probe_mapgis_com_typelibs.py](../../scripts/probe_mapgis_com_typelibs.py)。
