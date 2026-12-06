# V2 P2「图形参数批处理 + .mpj 工程读写」设计

> 状态：设计与验收方案，不代表接口已实现或真机验证。接口证据以 `docs/v2-native-interface-contract.md`（《原生契约》）为准。A 类只说明反修饰原型存在，不等于对象布局、可达性或运行语义已经验证；B 类和 COM `partial`/`unsupported` 均不得作为可调用 ABI。

## 1. P2 端到端调用序列

### 全局硬前置

- 所有真实 MapGIS 内核操作只在独立 32 位 x86 宿主执行；64 位控制面不得加载 MapGIS DLL。仅 `MAPGIS_BACKEND=hybrid` 且显式 `backend="sdk"` 才路由宿主。每次原生调用前确认 `D:\Gis\mapgis67\DogServer67.exe` 就绪；未就绪返回既有 `ERR_SDK_DONGLE_NOT_FOUND`，不加载 DLL。
- 工作区初始化前先设置并核验 SLIB 为 `D:\GIS\mapgis67\Slib`。`basroot.dll` 的 `rt_SetSysDir`（#315）、`rt_SetEnv`（#314）、`rt_GetEnv`（#313）、`rt_LoadEnv`（#312）均为 B 类，未反汇编前不可调用。MapGIS 边界字符串必须显式 UTF-8 ↔ GB18030 转换；包括路径和字体名，数值按 `int`/`double` 传递，不得用字符串隐式替代数值。
- 所有输入只操作 `temp/` 或 `tmp_path` 派生副本；写出至目标同目录隐藏 staging 文件，读回核验成功后 `os.replace` 原子发布。失败保全原件和既有目标，清理临时文件；单作业不并行操作同一工作区。
- 两条流程相互独立：A 是对象样式字段批处理并保存图层；B 是工程目录只读解析，官方写入和挂载在 ABI 门槛前禁用。

### A. 图形参数批处理（点 / 线 / 区）

#### 参数范围与候选通路

一次作业的参数键值表覆盖：点子图号、线型、线宽、线颜色、区填充色、花纹（图案）号、花纹颜色、花纹尺寸（高/宽）、透明度（《原生契约》相关结构表未提供透明度字段，不据此编造映射）、注记字体、字高、字宽、字角度、字颜色、注记间距 / 对齐。参数只对工作区副本对象生效。

**候选 1（优先级 1，须先完成索引标定和布局探测）：`bas60.dll` C++ 类通路。** 《原生契约》第 2 节的 A 类反修饰成员原型如下（符号与 ordinal 逐字按契约）：

| 类 | 构造、析构、赋值、访问成员（原型；A 类） |
|---|---|
| `C60_PNT_INFO` | `bas60.dll` #440 `public: __thiscall C60_PNT_INFO::C60_PNT_INFO(class C60_PNT_INFO const &)`；#441 `public: __thiscall C60_PNT_INFO::C60_PNT_INFO(void *)`；#461 `public: virtual __thiscall C60_PNT_INFO::~C60_PNT_INFO(void)`；#477 `class C60_PNT_INFO & __thiscall C60_PNT_INFO::operator=(class C60_PNT_INFO const &)`；#563 `short __thiscall C60_PNT_INFO::GetItemNum(void)`；#580 `double __thiscall C60_PNT_INFO::GetItemValue(short)`；#638 `short __thiscall C60_PNT_INFO::SetItemValue(double,short)`；#490 `const C60_PNT_INFO::\`vftable'`。 |
| `C60_LIN_INFO` | `bas60.dll` #405 `public: __thiscall C60_LIN_INFO::C60_LIN_INFO(class C60_LIN_INFO const &)`；#424 `public: __thiscall C60_LIN_INFO::C60_LIN_INFO(void *)`；#454 `public: virtual __thiscall C60_LIN_INFO::~C60_LIN_INFO(void)`；#469 `class C60_LIN_INFO & __thiscall C60_LIN_INFO::operator=(class C60_LIN_INFO const &)`；#553 `short __thiscall C60_LIN_INFO::GetItemNum(void)`；#567 `double __thiscall C60_LIN_INFO::GetItemValue(short)`；#629 `short __thiscall C60_LIN_INFO::SetItemValue(double,short)`；#483 `const C60_LIN_INFO::\`vftable'`。 |
| `C60_REG_INFO` | `bas60.dll` #442 `public: __thiscall C60_REG_INFO::C60_REG_INFO(class C60_REG_INFO const &)`；#443 `public: __thiscall C60_REG_INFO::C60_REG_INFO(void *)`；#462 `public: virtual __thiscall C60_REG_INFO::~C60_REG_INFO(void)`；#478 `class C60_REG_INFO & __thiscall C60_REG_INFO::operator=(class C60_REG_INFO const &)`；#564 `short __thiscall C60_REG_INFO::GetItemNum(void)`；#581 `double __thiscall C60_REG_INFO::GetItemValue(short)`；#639 `short __thiscall C60_REG_INFO::SetItemValue(double,short)`；#491 `const C60_REG_INFO::\`vftable'`。 |

构造函数仅以上述 copy 与 `void *` 原型为契约证据；没有据此推断默认构造。契约未列出可确认的参数索引常量。尤其 `GetItemValue` / `SetItemValue` 的 `short` 索引与“子图号 / 线型 / 颜色 / 字高”等字段的映射，在《原生契约》中无证据，属未解码项；必须先以隔离副本逐字段变更、读回形成实测标定表，禁止凭序号猜字段。上述类型内存布局、指针来源、生命周期和 vftable 调用安全性也须单独确认。

**候选 2（优先级 2，COM；每个方法只有 `decoded` 可作为 ABI）：`MapGisBasCom1.dll`。** 下表逐项记录参数、返回类型、`vtable_offset_raw` 和 `signature_status`；`partial` 明确不可调用。

| 接口 / 方法 | 参数（名称:类型 [方向]） | 返回 | `vtable_offset_raw` | 状态 |
|---|---|---:|---:|---|
| `IPnt_Info::type` getter | `pVal: VT_480 [out,retval]` | `HRESULT` | 28 | `partial` |
| `IPnt_Info::type` setter | `?: VT_2704 [in]` | `HRESULT` | 32 | `partial` |
| `IPnt_Info::ch` getter / setter | `pVal: VT_504 [out,retval]` / `?: VT_496 [in]` | `HRESULT` | 44 / 48 | `partial` / `partial` |
| `IPnt_Info::text` getter / setter | `pVal: VT_528 [out,retval]` / `?: VT_520 [in]` | `HRESULT` | 52 / 56 | `partial` / `partial` |
| `IPnt_Info::sub` getter / setter | `pVal: VT_552 [out,retval]` / `?: VT_544 [in]` | `HRESULT` | 60 / 64 | `partial` / `partial` |
| `IPnt_Info::ovprnt` getter / setter | `pVal: I2 [out,retval]` / `?: I2 [in]` | `HRESULT` | 36 / 40 | `decoded` / `decoded` |
| `IPnt_Info::iclr` getter / setter | `pVal: I4 [out,retval]` / `?: I4 [in]` | `HRESULT` | 108 / 112 | `decoded` / `decoded` |
| `IPnt_Info::infoDx` getter / setter | `pVal: R8 [out,retval]` / `?: R8 [in]` | `HRESULT` | 92 / 96 | `decoded` / `decoded` |
| `IPnt_Info::infoDy` getter / setter | `pVal: R8 [out,retval]` / `?: R8 [in]` | `HRESULT` | 100 / 104 | `decoded` / `decoded` |
| `IPnt_Info::linNo` getter / setter | `pVal: I4 [out,retval]` / `?: I4 [in]` | `HRESULT` | 116 / 120 | `decoded` / `decoded` |
| `IPnt_Info::layer` getter / setter | `pVal: I2 [out,retval]` / `?: I2 [in]` | `HRESULT` | 124 / 128 | `decoded` / `decoded` |
| `IPnt_Info::Set` | `ptNewVal: VT_640 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | 156 | `partial` |
| `IPnt_Pad::type`, `ovprnt`, `infoDx`, `infoDy`, `iclr`, `linNo`, `layer`, `res0`, `res1`, `rect` getter / setter | getter 均为 `pVal: VT_656 [out,retval]`；setter 均为 `?: VT_3004 [in]` | `HRESULT` | 28/32、36/40、44/48、52/56、60/64、68/72、76/80、84/88、92/96、100/104 | 全部 `partial` |
| `IPnt_Pad::ch` getter / setter | `pVal: VT_680 [out,retval]` / `?: VT_672 [in]` | `HRESULT` | 108 / 112 | `partial` / `partial` |
| `IPnt_Pad::text` getter / setter | `pVal: VT_704 [out,retval]` / `?: VT_696 [in]` | `HRESULT` | 116 / 120 | `partial` / `partial` |
| `IPnt_Pad::sub` getter / setter | `pVal: VT_728 [out,retval]` / `?: VT_720 [in]` | `HRESULT` | 124 / 128 | `partial` / `partial` |
| `IPnt_Pad::Set` | `pad: VT_816 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | 160 | `partial` |
| `ILin_Info::ltp` getter / setter | `pVal: I2 [out,retval]` / `?: I2 [in]` | `HRESULT` | 28 / 32 | `decoded` / `decoded` |
| `ILin_Info::fltp` getter / setter | `pVal: I2 [out,retval]` / `?: I2 [in]` | `HRESULT` | 36 / 40 | `decoded` / `decoded` |
| `ILin_Info::lclr` getter / setter | `pVal: I4 [out,retval]` / `?: I4 [in]` | `HRESULT` | 52 / 56 | `decoded` / `decoded` |
| `ILin_Info::lw` getter / setter | `pVal: R8 [out,retval]` / `?: R8 [in]` | `HRESULT` | 60 / 64 | `decoded` / `decoded` |
| `ILin_Info::ovprnt` getter / setter | `pVal: I2 [out,retval]` / `?: I2 [in]` | `HRESULT` | 44 / 48 | `decoded` / `decoded` |
| `ILin_Info::lclass` getter / setter | `pVal: I2 [out,retval]` / `?: I2 [in]` | `HRESULT` | 68 / 72 | `decoded` / `decoded` |
| `ILin_Info::xscale` getter / setter | `pVal: R8 [out,retval]` / `?: R8 [in]` | `HRESULT` | 76 / 80 | `decoded` / `decoded` |
| `ILin_Info::yscale` getter / setter | `pVal: R8 [out,retval]` / `?: R8 [in]` | `HRESULT` | 84 / 88 | `decoded` / `decoded` |
| `ILin_Info::fclr` getter / setter | `pVal: I4 [out,retval]` / `?: I4 [in]` | `HRESULT` | 92 / 96 | `decoded` / `decoded` |
| `ILin_Info::layer` getter / setter | `pVal: I2 [out,retval]` / `?: I2 [in]` | `HRESULT` | 100 / 104 | `decoded` / `decoded` |
| `ILin_Info::Set` | `ptNewVal: VT_832 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | 132 | `partial` |
| `ILin_Pad::ltp`, `fltp`, `ovprnt`, `lclr`, `lw`, `lclass`, `xscale`, `yscale`, `fclr`, `layer`, `res0`, `res1`, `rect` getter / setter | getter 均为 `pVal: VT_656 [out,retval]`；setter 均为 `?: VT_3004 [in]` | `HRESULT` | 28/32 至 124/128，按该方法次序每项递增 8 | 全部 `partial` |
| `ILin_Pad::Set` | `ptNewVal: VT_848 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | 132 | `partial` |
| `ILin_Pad::Turn` | `newVal: VT_3004 [in]` | `HRESULT` | 136 | `partial` |
| `IReg_Info::clr` getter / setter | `pVal: I4 [out,retval]` / `?: I4 [in]` | `HRESULT` | 28 / 32 | `decoded` / `decoded` |
| `IReg_Info::patno` getter / setter | `pVal: I2 [out,retval]` / `?: I2 [in]` | `HRESULT` | 36 / 40 | `decoded` / `decoded` |
| `IReg_Info::pathei` getter / setter | `pVal: R8 [out,retval]` / `?: R8 [in]` | `HRESULT` | 44 / 48 | `decoded` / `decoded` |
| `IReg_Info::patwid` getter / setter | `pVal: R8 [out,retval]` / `?: R8 [in]` | `HRESULT` | 52 / 56 | `decoded` / `decoded` |
| `IReg_Info::patclr` getter / setter | `pVal: I4 [out,retval]` / `?: I4 [in]` | `HRESULT` | 60 / 64 | `decoded` / `decoded` |
| `IReg_Info::basLN`, `fmode`, `layer` getter / setter | 各 getter `pVal: I2 [out,retval]`；各 setter `?: I2 [in]` | `HRESULT` | 68/72、76/80、84/88 | 全部 `decoded` |
| `IReg_Info::Set` | `ptNewVal: VT_896 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | 116 | `partial` |
| `IReg_Pad::basLN`, `clr`, `fmode`, `layer`, `pathei`, `patno`, `patwid`, `rect`, `res0`, `res1`, `patclr` getter / setter | getter 均为 `pVal: VT_656 [out,retval]`；setter 均为 `?: VT_3004 [in]` | `HRESULT` | 28/32 至 108/112，按该方法次序每项递增 8 | 全部 `partial` |
| `IReg_Pad::Set` | `ptNewVal: VT_912 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | 116 | `partial` |
| `IReg_Pad::Turn` | `newVal: VT_3004 [in]` | `HRESULT` | 120 | `partial` |
| `IMapGis::GetLinDefParam` | `pILinInfo: VT_840 [out,retval]` | `HRESULT` | 32 | `partial` |
| `IMapGis::GetRegDefParam` | `pIRegInfo: VT_904 [out,retval]` | `HRESULT` | 36 | `partial` |
| `IMapGis::GetPntDefParam` | `pntType: VT_2704 [in]`; `pIPntInfo: VT_648 [out,retval]` | `HRESULT` | 44 | `partial` |
| `IMapGis::SetLinDefParam` | `pILinInfo: VT_832 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | 48 | `partial` |
| `IMapGis::SetRegDefParam` | `pIRegInfo: VT_896 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | 52 | `partial` |
| `IMapGis::SetPntDefParam` | `pIPntInfo: VT_640 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | 60 | `partial` |

点注记字段以《原生契约》实际成员为限：`IPnt_Info` / `IPnt_Pad_Note` / `IPnt_Pad_Text` 可见字段名涉及高度、宽度、space、angle、字体索引等，但这些 Pad 项为 `partial` 时不可调用，且并未证明完整“字体名 / 字颜色 / 对齐”写入签名。`IPnt_Pad_Note` 与 `IPnt_Pad_Text` 字段方法状态均为 `partial`；不得把字段名称当作 ABI 或补写未列出的接口方法。`IMapGis::GetNetDefParam`、`SetNetDefParam` 也在契约中分别为 `pINetInfo: VT_936 [out,retval]`、`HRESULT`、offset 40、`partial`，以及 `pINetInfo: VT_928 [in]`; `rtl: BOOL [out,retval]`、`HRESULT`、offset 56、`partial`，不作为本作业调用通路。

**候选 3（优先级 3，批量写回）：**`bas60.dll::C60_WorkArea::SaveAreaObjData(class CMapGisFile *,long)`，ordinal 626，A 类，完整原型 `long __thiscall C60_WorkArea::SaveAreaObjData(class CMapGisFile *,long)`。全批参数更改先留在单个工作区副本的对象数据中，批次结束只统一调用一次已验证可达的保存路径；禁止逐图元循环反复落盘。该保存调用要求对象布局、工作区关系和写入副作用另行验证，不能仅凭原型直接调用。

#### A 流程 Step 序列

1. **准备与基线读回。** 32 位宿主确认授权、SLIB、输入副本哈希，V1 Reader 只读读取图层、要素 ID 及目标字段，保留改前参数快照。
2. **规则求值。** 一次批处理作业 = 一个图层副本 + 一条规则列表（选择集条件 → 参数键值表）+ 一次保存 + 一次原子发布。规则求值优先走 V1 纯 Python 只读查询，产生稳定图元 ID 列表和每条规则命中数；冲突规则按输入次序显式判定并在执行前呈现，不由宿主猜测。
3. **副本打开与 ABI 门槛。** 宿主只可使用完成 ABI、结构布局、索引标定、授权和弹窗验证的调用通路加载副本。C++ INFO 参数索引必须来自实测标定表；COM 仅 `decoded` 项可以按原签名调用，`partial` / `unsupported` 不可调用。
4. **对象批量改参。** 对匹配的点 / 线 / 区图元按键值表设置适用样式；不适用的几何类别参数在规则校验阶段拒绝。数值使用 `int` / `double`；字体名等字符串从 UTF-8 显式编码为 GB18030，读回再显式解码为 UTF-8。透明度只有在证据确认其字段及 ABI 后才可列入实际规则，否则不允许执行该键。
5. **单次写回。** 所有对象改动完成后统一经已确认的 `bas60.dll::C60_WorkArea::SaveAreaObjData(class CMapGisFile *,long)`（#626，A 类）保存到 staging 图层，绝不在逐要素循环中反复保存。
6. **读回比较。** V1 Reader 重新读 staging，按图元 ID 对比改前 / 规则预期 / 改后字段。仅预期字段变化且目标要素覆盖数量一致，才允许发布。
7. **原子发布与清理。** 关闭工作区，`os.replace` 将同目录 staging 原子发布；异常时删除 staging、副本，保全输入和目标，无 `.tmp` 残留。

### B. `.mpj` 工程读写与图层挂载

#### 读取候选（全部 B 类）

以下 `mapprj60.dll` 导出参数 / 返回值均为《原生契约》原文“未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定）”，此处不补签名：`_PRJLoadProject` #1、`_PRJLoadAProject` #2、`_PRJGetFileNum` #6、`_PRJGetFileNumByType` #35、`_PRJGetFileNumByState` #38、`_PRJGetFileIndexsByType` #36、`_PRJGetItem` #27、`_PRJGetItemName` #31、`_PRJGetItemType` #29、`_PRJGetItemState` #28、`_PRJGetAbsoluteFilePath` #300、`_PRJGetRelateFilePath` #301。它们都是 B 类，未确认前不以原生 ABI 调用。

#### 写入候选（全部 B 类）

`mapprj60.dll` 的 `_PRJCreateProject` #3、`_PRJCreateNewItem` #13、`_PRJAppend` #25、`_PRJInsert` #23、`_PRJMoveItem` #55、`_PRJDelete` #24、`_PRJSetName` #10、`_PRJSetOnlyDispArcFlag` #45、`_PRJSetItemDispRate` #47、`_PRJSaveProject` #5、`_PRJSaveAsProject` #53、`_PRJUpdate` #26、`_PRJOutPut` #15：全部 B 类，参数 / 返回值均未从导出表解码，待 `dumpbin /disasm` 确认栈帧。写入功能在 ABI、文件格式行为和失败回滚得到验证前禁用。

#### 图层挂载 COM 候选

方法签名按《原生契约》逐字记录；`partial` 不可作为 ABI：

| 接口 / 方法 | 参数 | 返回 | offset | 状态 |
|---|---|---:|---:|---|
| `MapGisMapCom.dll::IMap::AddLayer` | `pLayer: VT_32 [in]` | `HRESULT` | 52 | `partial` |
| `MapGisMapCom.dll::IMap::InsertLayer` | `pLayer: VT_32 [in]`; `index: I4 [in]` | `HRESULT` | 76 | `partial` |
| `MapGisMapCom.dll::IMap::DeleteMapLayer` | `pLayer: VT_32 [in]` | `HRESULT` | 68 | `partial` |
| `MapGisMapCom.dll::IMap::LoadMapFile` | `strFileName: BSTR [in,optional,has_default]`; `pVal: I2 [out,retval]` | `HRESULT` | 80 | `decoded` |
| `MapGisMapCom.dll::IMap::SaveMapFile` | — | `HRESULT` | 84 | `decoded` |
| `MapGisMapCom.dll::IMap::ClearLayer` | — | `HRESULT` | 60 | `decoded` |
| `MapGisMapCom.dll::IMap::MapLayerCount` | `pVal: I4 [out,retval]` | `HRESULT` | 36 | `decoded` |
| `MapgisLayerCom.dll::IGroupLayer::Add` | `pVal: VT_120 [in]`; `sflg: I2 [out,retval]` | `HRESULT` | 112 | `partial` |
| `MapgisLayerCom.dll::IGroupLayer::Insert` | `index: I4 [in]`; `pVal: VT_120 [in]`; `sflg: I2 [out,retval]` | `HRESULT` | 132 | `partial` |
| `MapgisLayerCom.dll::IGroupLayer::Count` | `pVal: I4 [out,retval]` | `HRESULT` | 108 | `decoded` |
| `MapgisLayerCom.dll::IGroupLayer::RemoveAt` | `index: I4 [in]` | `HRESULT` | 116 | `decoded` |
| `MapgisLayerCom.dll::IGroupLayer::RemoveAll` | — | `HRESULT` | 124 | `decoded` |
| `MapgisLayerCom.dll::IGroupLayer::MoveTo` | `frmIndex: I4 [in]`; `toIndex: I4 [in]`; `sflg: I2 [out,retval]` | `HRESULT` | 144 | `decoded` |
| `MapgisLayerCom.dll::IGroupLayer::GetSubLayerCount` | `pVal: I4 [out,retval]` | `HRESULT` | 152 | `decoded` |
| `MapgisLayerCom.dll::IGroupLayer::GetSubGroupLayerCount` | `pVal: I4 [out,retval]` | `HRESULT` | 156 | `decoded` |
| `MapgisLayerCom.dll::IGroupLayer::SaveAllWorkArea` | — | `HRESULT` | 180 | `decoded` |

关键结论：`Add` / `Insert` / `DeleteMapLayer` 等挂载核心方法当前为 `partial`；参数包含 `VT_32`、`VT_120` 等未完全解码的 VARIANT / 接口指针。在 TypeLib 重新解码到 `decoded` 前，`.mpj` 图层挂载不得进入自动运行。`decoded` 的读取或计数方法不能弥补挂载核心方法的 ABI 缺口。

**B 流程 Step 序列与能力判定：**

1. V1 只读打开既有 `.mpj` 副本，先检查格式、编码与哈希；只解析能够独立、可复现识别的文本 / 二进制结构，不写回。
2. 解析结果只读呈现条目数量、名称、类型、关联路径；与人工准备的已知清单对照。无法无歧义解析的字段标记为未知，不调用 B 类导出碰运气。
3. `_PRJLoadProject` 等 B 类接口 ABI 确认之前，P2 `.mpj` 能力只能做到“只读解析既有 `.mpj` 文本 / 二进制结构 + V1 侧只读呈现”。官方工程读写和图层挂载均待解码。
4. 不得通过直接改写 `.mpj` 文本声称官方挂载成功；`IMap::AddLayer` / `InsertLayer` 等 partial 方法亦不得自动调用。

## 2. 弹窗风险与 `#32770` 看门狗覆盖矩阵

| 场景 | 《原生契约》第 6 节黑名单符号 / ordinal（不调用） | 覆盖及处置 |
|---|---|---|
| 参数编辑对话框 | `MapGisBasCom1.dll::IMapGis::EditPntParam`、`EditLinParam`、`EditRegParam`；`vbW60Area.dll::bEditPntParam` #722、`bEditLinParam` #720、`bEditRegParam` #721 | 参数批处理从非交互对象接口执行；全程检测 `#32770`，出现即中止、隔离宿主并返回 `ERR_MODAL_DIALOG_BLOCKED`。 |
| 颜色选择 | `MapGisBasCom1.dll::IMapGis::SelectColor` | 颜色只能来自已校验的参数值，不打开选择器；纳入批处理阶段看门狗。 |
| 子图选择 | `MapGisBasCom1.dll::IMapGis::SelectSubGraph` | 子图号由规则指定并先校验；纳入批处理阶段看门狗。 |
| 线型选择 | `MapGisBasCom1.dll::IMapGis::SelectLineType`；`vbW60Area.dll::bSelectLineType` #718 | 不调交互选择器；纳入批处理阶段看门狗。 |
| 花纹选择 | `MapGisBasCom1.dll::IMapGis::SelectPattern`；`vbW60Area.dll::bSelectPattern` #717 | 不调交互选择器；纳入批处理阶段看门狗。 |
| 字体选择 | `MapGisBasCom1.dll::IMapGis::SelectFontType` | 字体名显式 UTF-8 ↔ GB18030；不调字体选择器；纳入批处理阶段看门狗。 |
| 目录选择 | `MapGisBasCom1.dll::IMapGis::SelDirectory`；`ToolKit.dll::CMapGisFileDialog` 全部成员；`n60_oper.dll::_nInputFileName` #493；`vbW60Area.dll::bInputFileName` #445 | 所有路径由调用方预先给定；批处理、`.mpj` 读、`.mpj` 写均不得打开目录选择。 |
| 进度条 | `GisDllEx.dll::ldCreateProgressBar` #30、`ldEndProgressBar`、`ldSetProgressBarStep` | 使用宿主侧进度状态而非 SDK UI；批处理与 `.mpj` 写阶段看门狗持续运行。 |
| 覆盖确认 | `ToolKit.dll::CMapGisFileDialog`；`vbW60Area.dll::bSaveFile` #159、`bSaveFileAs` #160 | 唯一 staging 名规避覆盖；若有覆盖窗口即失败，不自动确认。 |
| `.mpj` 打开 / 另存对话框 | `ToolKit.dll::CMapGisFileDialog`；`n60_oper.dll::_nInputFileName` #493；`vbW60Area.dll::bInputFileName` #445 | 输入输出路径显式提供；`.mpj` 读、写及关闭阶段全程监视。 |
| 错误提示 | `vbW60Area.dll::bDispErrorMsg` #625；`MapGisBasCom1.dll::IMapGis::DispErrorMsg` | 错误转宿主结构化错误，不显示 SDK 提示框。 |

看门狗覆盖参数批处理（含对象打开、修改、保存和读回）、`.mpj` 只读、`.mpj` 写入候选（仅 ABI 解码后开放）、关闭 / 释放四个阶段。发现窗口类名 `#32770` 时记录标题、PID、时间，发送 `WM_CLOSE` 并立即使作业失败；资源未能安全关闭则隔离 / 终止宿主。不得把关窗视为作业成功。

## 3. B 类接口反汇编确认规范（P2 专用清单）

P2 B 类清单中，`mapprj60.dll` 全量 `_PRJ*` / `_PUB*` / `_RTD*`（以下各项参数 / 返回未解码）：

- `_PRJAppend` #25；`_PRJChangeCurAi` #16；`_PRJCheckCurIf` #21；`_PRJCreateNewItem` #13；`_PRJCreateProject` #3；`_PRJDelete` #24；`_PRJDeleteAll` #54；`_PRJDeleteProject` #4；`_PRJDisplay` #14；`_PRJExchangeItem` #56；`_PRJFindItemIndex` #34。
- `_PRJGetAbsoluteFilePath` #300；`_PRJGetCurAi` #52；`_PRJGetCurLinAi` #18；`_PRJGetCurNetAi` #51；`_PRJGetCurNo` #22；`_PRJGetCurPntAi` #19；`_PRJGetCurRegAi` #20；`_PRJGetDispMsgFlag` #50；`_PRJGetEditFileAreas` #43；`_PRJGetEditFileIndexs` #42；`_PRJGetEditFileNum` #41；`_PRJGetFileAreasByState` #40；`_PRJGetFileAreasByType` #37；`_PRJGetFileIndexsByState` #39；`_PRJGetFileIndexsByType` #36；`_PRJGetFileNum` #6；`_PRJGetFileNumByState` #38；`_PRJGetFileNumByType` #35。
- `_PRJGetItem` #27；`_PRJGetItemArea` #30；`_PRJGetItemDispRate` #48；`_PRJGetItemName` #31；`_PRJGetItemName1` #32；`_PRJGetItemState` #28；`_PRJGetItemType` #29；`_PRJGetModifyFlg` #8；`_PRJGetName` #11；`_PRJGetName1` #12；`_PRJGetOnlyDispArcFlag` #44；`_PRJGetRange` #7；`_PRJGetRelateFilePath` #301。
- `_PRJInsert` #23；`_PRJLoadAProject` #2；`_PRJLoadProject` #1；`_PRJMoveItem` #55；`_PRJOutPut` #15；`_PRJSaveAsProject` #53；`_PRJSaveProject` #5；`_PRJSetCLNFileName` #46；`_PRJSetCurrent` #17；`_PRJSetDispMsgFlag` #49；`_PRJSetItemDispRate` #47；`_PRJSetModifyFlg` #9；`_PRJSetName` #10；`_PRJSetNewState` #33；`_PRJSetOnlyDispArcFlag` #45；`_PRJUpdate` #26。
- `_PUBGetPrjNum` #109；`_PUBLoadAPublish` #101；`_PUBLoadPublish` #100；`_PUBRelink` #112；`_PUBSavePublish` #104。
- `_RTDCloseProcessWindow` #201；`_RTDSend_FileCount` #204；`_RTDSend_FileList` #203；`_RTDSend_PrjName` #208；`_RTDSend_PubInfo` #207。

其他 P2 B 类：`basroot.dll::rt_SetSysDir` #315、`rt_SetEnv` #314、`rt_GetEnv` #313、`rt_LoadEnv` #312；`vbW60Area.dll::_CvtLinParamFromVBtoVC`、`_CvtRegParamFromVBtoVC`（《原生契约》ordinal 10、11）；`vbW60Area.dll::bSaveFile` #159、`bSaveFileAs` #160。以上均须确认参数 / 返回与调用约定。`partial` / `unsupported` COM 方法须重新解码 TypeLib，不能作为 ABI；尤其带 `VT_32`、`VT_120` 的接口指针不得推断类型。

严格沿用 P1 文档第 3 章五步确认流程：

1. 对匹配版本 32 位 DLL 执行 `dumpbin /exports`，按导出符号 / ordinal 确认并记录 RVA；仅有序号时不赋予推测名称。
2. 将 RVA 映射到节内偏移，执行 `dumpbin /disasm` 定位函数入口、序言、调用点和尾声；跳板继续追踪到真实实现。
3. 依据 `ret N` / `retn`、栈平衡、寄存器保存和 `[ebp+8]` 起参数访问判定栈参数数量与调用约定；交叉检查调用点及 this 指针，不由名字推断参数。
4. COM 另核对 TypeLib IID、vtable 顺序、每项参数类型 / 方向 / 返回和 `signature_status`；只有重新解码为 `decoded` 的完整方法才可视为 ABI。
5. 在授权、SLIB 核验后的 32 位隔离宿主中，以 `temp/` 副本做最小探活，使用超时、崩溃转储、栈哨兵及调用前后栈指针核验，记录输出 / 哈希 / 窗口事件。禁止对原样本探活，禁止凭名称猜参数；证据不足即保持不可调用。

## 4. 与 V1 纯 Python 引擎的分工

- V1 保留 `inspect_layer`、`query_features`、`get_crs`、`export_standard`、只读 `topology_check`。P2 额外由 V1 负责规则求值、要素 ID 列表形成，以及参数改动前后字段级读回比对；均为只读，不假装执行 SDK 写入。
- 32 位宿主只负责 `hybrid` 模式且显式 `backend="sdk"` 的参数批量写回，以及后续经 B 类 ABI 门槛放行的 `.mpj` 操作。64 位控制面不加载原生 DLL。
- P2 失败时 V1 路径零回退：不把 SDK 写入失败改由 Python 写入伪装成功。`local` / `mock` / `bridge` 行为不变；既有 V1 本地能力仍按双引擎路由契约执行。
- 错误名称沿用现有模型：授权缺失 `ERR_SDK_DONGLE_NOT_FOUND`，弹窗阻塞 `ERR_MODAL_DIALOG_BLOCKED`。其他错误不得臆造名称；若确需扩展，写作“建议名称，待与既有错误模型对齐”。

## 5. P2 最小可验证切片（MVP Slice）

### 样本与隔离

样本使用 `temp/p2_fixtures/`（由 `MapGIS测试发行` 准备），或从 `sdk/samples/` 选择 `.WL` / `.WT` 并复制到 pytest `tmp_path`。任何读写只在副本执行；原始样本 SHA-256 前后必须不变。记录输入副本、输出 staging、预期规则、要素 ID 清单和哈希。

### A 切片：图形参数写回

1. 选一个线图层副本，对全部线要素批量更改线颜色、线宽、线型；按实测标定的参数索引写入，只统一保存一次为 staging `.wt` / `.wl`。
2. V1 `Reader` 读回 staging，逐要素按 ID 比较线颜色、线宽、线型；未指定字段保持原值。字段比对通过才执行原子发布。
3. 再选区图层副本，对全部区要素批量更改填充色与花纹号，保存后逐要素读回比对；其余填充 / 花纹参数须按证据和切片范围验证，不由测试结果外推。

### B 切片：`.mpj` 只读

选择一个既有 `.mpj` 副本，只读解析图层条目数量、名称、类型和路径，与人工已知清单比对。`_PRJ*` ABI 未确认前不得调用自动读写接口；写入和挂载均标为待 B 类 ABI 解码，`AddLayer` 等 partial COM 方法不纳入执行。

### 成功判定（全部满足）

1. 全过程 0 弹窗卡死；任何 `#32770` 被拦截均判失败并返回 `ERR_MODAL_DIALOG_BLOCKED`。
2. `DogServer67.exe` 执行前就绪，SLIB 读回 `D:\GIS\mapgis67\Slib`。
3. 参数改动前后字段级比对逐要素一致，且未规则命中的字段不变；保存行为仅一次。
4. `.mpj` 只读解析条数与预期一致，名称、类型、路径逐项符合人工清单。
5. 使用 `os.replace` 原子发布且无 `.tmp` 残留；失败保留原目标。
6. 原始样本 SHA-256 前后不变。

## 6. 遗留风险与阻塞项

1. `C60_PNT_INFO` / `C60_LIN_INFO` / `C60_REG_INFO` 的 `GetItemValue(short)` / `SetItemValue(double,short)` 索引到字段映射未标定；禁止猜索引。
2. `mapprj60.dll` 全量 `_PRJ*` / `_PUB*` / `_RTD*` 均为 B 类，尚待逐个反汇编与 32 位隔离探活确认。
3. `MapGisMapCom.dll::IMap::AddLayer`、`InsertLayer`、`DeleteMapLayer` 与 `MapgisLayerCom.dll::IGroupLayer::Add`、`Insert` 等为 `partial`，尚未重新解码 TypeLib。
4. COM 参数 `VT_32` / `VT_120` 等接口指针 / VARIANT 的实际类型与内存布局未解析；挂载不得自动运行。
5. `bas60.dll` 参数结构体（`C60_PNT_INFO`、`C60_LIN_INFO`、`C60_REG_INFO`）内存布局、构造参数来源、对象所有权及 vftable 约束未确认。
6. 透明度、完整字体名 / 注记颜色 / 对齐字段的契约证据不足，不能超出已解码成员和经过标定的字段执行写入。
7. `basroot.dll` 环境设置导出以及 VB 参数转换 / 保存导出仍属 B 类；授权、SLIB、写回和弹窗隔离链尚待逐项验证。
