# V2 P2「图形参数与 `.mpj` 工程批处理」验收方案

> 状态：P2 预备验收方案；不是原生接口已打通或真机已验收的声明。夹具测量以 `temp/p2_fixtures/manifest.json` 为准。所有命令使用指定 venv。

## 1. 文档定位与核心边界

本方案承接 `docs/v2-dual-engine-routing.md` 的 P2 路由及 `docs/v2-native-interface-contract.md` 第 4 节与 P2 证据账本；章节、夹具表、用例矩阵及阻塞表述沿用 `docs/v2-p1-acceptance-plan.md`。64 位 `server.py`/`local_backend.py` 为控制面，不加载 32 位 DLL，仅经 `127.0.0.1` 回环 JSON-RPC 调用隔离的 32 位 x86 `WorkerHost`。宿主负责授权、SLIB、工作区、参数编辑、工程保存及弹窗看门狗；控制面负责路由、路径限制、结果与原子发布协调。本交付只新增文档及副本，不实装或调用真机链路，不改变 V1 纯 Python 架构。

P2 使用双门禁：A 类有完整反修饰签名的 C++ 成员及 COM `decoded` 项才列入自动验收白名单，仍须遵守对象生命周期、ABI 与副本护栏；B 类未解码 C 导出/ordinal 须先有 `dumpbin /exports`、`dumpbin /disasm` 的参数、调用约定、栈帧及隔离宿主证据。COM `partial`/`unsupported` 仅记录证据，不按完整原型调用，不进入自动验收判定，也不因这些条目本身判失败。`decoded` 不自动授权交互入口；黑名单优先。不得由 `rect` 的 VOID/I1 账本类型自行推定矩形结构布局。

结果沿用 `src/mapgis_mcp/models.py` 的 `ToolResult`、`ErrorCode`：成功终态 `status="succeeded"`、`error is None`、`simulated=false`；失败为 `status="failed"` 且明确 `error.code`。P2 尚无专用结果模型，不在本文编造字段或工具函数签名。P1 输入区产物以 `RegionBuildData.output_wp_path` 与实际读回为证，`TopologyError.code/ent_ids/coordinate` 仅记录拓扑问题，不用 V1 预览代替真实 `.wp`。

## 2. 真机前置环境与安全护栏核验清单

- [ ] 每次原生调用前确认 `D:\GIS\mapgis67\DogServer67.exe` 就绪；缺失不探活、不加载 DLL，返回 `ERR_SDK_DONGLE_NOT_FOUND`。
- [ ] SLIB 设置为 `D:\GIS\mapgis67\Slib`，须含 `Subgraph.lib`；路径显式 UTF-8→GB18030，并读回逐字节/解码核验；不依赖 `basroot.dll` 陈旧默认路径。设置接口尚未解码时不得猜测调用。
- [ ] `#32770` 看门狗覆盖初始化、参数读取/修改、工程读取、挂载/解除、保存、关闭全部阶段；捕获记录标题/PID/时间，发送 `WM_CLOSE`，中止任务并隔离宿主，返回 `ERR_MODAL_DIALOG_BLOCKED`。关窗不是成功，正常链路不得主动触发弹窗。
- [ ] 所有读写只用 `temp/p2_fixtures/` 派生副本或 pytest `tmp_path`；P2-02 的 `.wp` 同样先复制。原始 `sdk/samples/`、pymapgis 内置样本与 `D:\GIS\mapgis67\sample\` 工程不写入，基准副本不作写入目标。
- [ ] 写入/导出先落同目录隐藏 staging，读回成功后 `os.replace` 原子发布；失败保全目标且无 `.tmp`/staging 残留。保存异常必须关闭工作区/Detach/释放对象，不能直接原地保存原件。

## 3. P2 图形参数白名单调用清单

以下逐项抄录原生接口账本（第 9189–9700 行相应接口）；`vtable_offset_raw` 为原始偏移，不是 ordinal。返回值均为账本所列 `HRESULT`，方向及原始类型保留。只对 `decoded` 行执行，`partial` 行仅作状态证据。

### 3.1 线参数 `ILin_Info`

| 方法 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw | signature_status |
|---|---|---|---:|---|
| `ltp` | `pVal: I2 [out,retval]` | `HRESULT` | 28 | `decoded` |
| `ltp` | `?: I2 [in]` | `HRESULT` | 32 | `decoded` |
| `fltp` | `pVal: I2 [out,retval]` | `HRESULT` | 36 | `decoded` |
| `fltp` | `?: I2 [in]` | `HRESULT` | 40 | `decoded` |
| `ovprnt` | `pVal: I2 [out,retval]` | `HRESULT` | 44 | `decoded` |
| `ovprnt` | `?: I2 [in]` | `HRESULT` | 48 | `decoded` |
| `lclr` | `pVal: I4 [out,retval]` | `HRESULT` | 52 | `decoded` |
| `lclr` | `?: I4 [in]` | `HRESULT` | 56 | `decoded` |
| `lw` | `pVal: R8 [out,retval]` | `HRESULT` | 60 | `decoded` |
| `lw` | `?: R8 [in]` | `HRESULT` | 64 | `decoded` |
| `lclass` | `pVal: I2 [out,retval]` | `HRESULT` | 68 | `decoded` |
| `lclass` | `?: I2 [in]` | `HRESULT` | 72 | `decoded` |
| `xscale` | `pVal: R8 [out,retval]` | `HRESULT` | 76 | `decoded` |
| `xscale` | `?: R8 [in]` | `HRESULT` | 80 | `decoded` |
| `yscale` | `pVal: R8 [out,retval]` | `HRESULT` | 84 | `decoded` |
| `yscale` | `?: R8 [in]` | `HRESULT` | 88 | `decoded` |
| `fclr` | `pVal: I4 [out,retval]` | `HRESULT` | 92 | `decoded` |
| `fclr` | `?: I4 [in]` | `HRESULT` | 96 | `decoded` |
| `layer` | `pVal: I2 [out,retval]` | `HRESULT` | 100 | `decoded` |
| `layer` | `?: I2 [in]` | `HRESULT` | 104 | `decoded` |
| `res0` | `pVal: I4 [out,retval]` | `HRESULT` | 108 | `decoded` |
| `res0` | `?: I4 [in]` | `HRESULT` | 112 | `decoded` |
| `res1` | `pVal: I4 [out,retval]` | `HRESULT` | 116 | `decoded` |
| `res1` | `?: I4 [in]` | `HRESULT` | 120 | `decoded` |
| `rect` | `pVal: VOID [out,retval]` | `HRESULT` | 124 | `decoded` |
| `rect` | `?: I1 [in]` | `HRESULT` | 128 | `decoded` |
| `Set` | `ptNewVal: VT_832 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | 132 | `partial` |

### 3.2 区参数 `IReg_Info`

| 方法 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw | signature_status |
|---|---|---|---:|---|
| `clr` | `pVal: I4 [out,retval]` | `HRESULT` | 28 | `decoded` |
| `clr` | `?: I4 [in]` | `HRESULT` | 32 | `decoded` |
| `patno` | `pVal: I2 [out,retval]` | `HRESULT` | 36 | `decoded` |
| `patno` | `?: I2 [in]` | `HRESULT` | 40 | `decoded` |
| `pathei` | `pVal: R8 [out,retval]` | `HRESULT` | 44 | `decoded` |
| `pathei` | `?: R8 [in]` | `HRESULT` | 48 | `decoded` |
| `patwid` | `pVal: R8 [out,retval]` | `HRESULT` | 52 | `decoded` |
| `patwid` | `?: R8 [in]` | `HRESULT` | 56 | `decoded` |
| `patclr` | `pVal: I4 [out,retval]` | `HRESULT` | 60 | `decoded` |
| `patclr` | `?: I4 [in]` | `HRESULT` | 64 | `decoded` |
| `basLN` | `pVal: I2 [out,retval]` | `HRESULT` | 68 | `decoded` |
| `basLN` | `?: I2 [in]` | `HRESULT` | 72 | `decoded` |
| `fmode` | `pVal: I2 [out,retval]` | `HRESULT` | 76 | `decoded` |
| `fmode` | `?: I2 [in]` | `HRESULT` | 80 | `decoded` |
| `layer` | `pVal: I2 [out,retval]` | `HRESULT` | 84 | `decoded` |
| `layer` | `?: I2 [in]` | `HRESULT` | 88 | `decoded` |
| `res0` | `pVal: I4 [out,retval]` | `HRESULT` | 92 | `decoded` |
| `res0` | `?: I4 [in]` | `HRESULT` | 96 | `decoded` |
| `res1` | `pVal: I4 [out,retval]` | `HRESULT` | 100 | `decoded` |
| `res1` | `?: I4 [in]` | `HRESULT` | 104 | `decoded` |
| `rect` | `pVal: VOID [out,retval]` | `HRESULT` | 108 | `decoded` |
| `rect` | `?: I1 [in]` | `HRESULT` | 112 | `decoded` |
| `Set` | `ptNewVal: VT_896 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | 116 | `partial` |

### 3.3 点参数与子接口

`IPnt_Info` 的 `type`、`ch`、`text`、`sub`、`cir`、`arc`、`image` 访问器及 `Set` 为 `partial`，不用于自动调用；尤其不得借 `sub`/`text` 未解码入口强转子接口。下表完整列出该主接口的 `decoded` 方法。子接口已解码的方法不代表获取子接口的未知链路也已解码；自动验收只覆盖可由已验证白名单链路取得的对象。

#### `IPnt_Info`（仅 decoded）

| 方法 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw | signature_status |
|---|---|---|---:|---|
| `ovprnt` | `pVal: I2 [out,retval]` | `HRESULT` | 36 | `decoded` |
| `ovprnt` | `?: I2 [in]` | `HRESULT` | 40 | `decoded` |
| `infoDx` | `pVal: R8 [out,retval]` | `HRESULT` | 92 | `decoded` |
| `infoDx` | `?: R8 [in]` | `HRESULT` | 96 | `decoded` |
| `infoDy` | `pVal: R8 [out,retval]` | `HRESULT` | 100 | `decoded` |
| `infoDy` | `?: R8 [in]` | `HRESULT` | 104 | `decoded` |
| `iclr` | `pVal: I4 [out,retval]` | `HRESULT` | 108 | `decoded` |
| `iclr` | `?: I4 [in]` | `HRESULT` | 112 | `decoded` |
| `linNo` | `pVal: I4 [out,retval]` | `HRESULT` | 116 | `decoded` |
| `linNo` | `?: I4 [in]` | `HRESULT` | 120 | `decoded` |
| `layer` | `pVal: I2 [out,retval]` | `HRESULT` | 124 | `decoded` |
| `layer` | `?: I2 [in]` | `HRESULT` | 128 | `decoded` |
| `res0` | `pVal: I4 [out,retval]` | `HRESULT` | 132 | `decoded` |
| `res0` | `?: I4 [in]` | `HRESULT` | 136 | `decoded` |
| `res1` | `pVal: I4 [out,retval]` | `HRESULT` | 140 | `decoded` |
| `res1` | `?: I4 [in]` | `HRESULT` | 144 | `decoded` |
| `rect` | `pVal: VOID [out,retval]` | `HRESULT` | 148 | `decoded` |
| `rect` | `?: I1 [in]` | `HRESULT` | 152 | `decoded` |

#### `IPnt_Info_Sub`

| 方法 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw | signature_status |
|---|---|---|---:|---|
| `subno` | `pVal: I4 [out,retval]` | `HRESULT` | 28 | `decoded` |
| `subno` | `?: I4 [in]` | `HRESULT` | 32 | `decoded` |
| `height` | `pVal: R8 [out,retval]` | `HRESULT` | 36 | `decoded` |
| `height` | `?: R8 [in]` | `HRESULT` | 40 | `decoded` |
| `width` | `pVal: R8 [out,retval]` | `HRESULT` | 44 | `decoded` |
| `width` | `?: R8 [in]` | `HRESULT` | 48 | `decoded` |
| `angle` | `pVal: R8 [out,retval]` | `HRESULT` | 52 | `decoded` |
| `angle` | `?: R8 [in]` | `HRESULT` | 56 | `decoded` |
| `penw` | `pVal: R8 [out,retval]` | `HRESULT` | 60 | `decoded` |
| `penw` | `?: R8 [in]` | `HRESULT` | 64 | `decoded` |
| `fclr` | `pVal: I4 [out,retval]` | `HRESULT` | 68 | `decoded` |
| `fclr` | `?: I4 [in]` | `HRESULT` | 72 | `decoded` |

#### `IPnt_Info_Note`

| 方法 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw | signature_status |
|---|---|---|---:|---|
| `height` | `pVal: R8 [out,retval]` | `HRESULT` | 28 | `decoded` |
| `height` | `?: R8 [in]` | `HRESULT` | 32 | `decoded` |
| `width` | `pVal: R8 [out,retval]` | `HRESULT` | 36 | `decoded` |
| `width` | `?: R8 [in]` | `HRESULT` | 40 | `decoded` |
| `space` | `pVal: R8 [out,retval]` | `HRESULT` | 44 | `decoded` |
| `space` | `?: R8 [in]` | `HRESULT` | 48 | `decoded` |
| `ifnt` | `pVal: I2 [out,retval]` | `HRESULT` | 52 | `decoded` |
| `ifnt` | `?: I2 [in]` | `HRESULT` | 56 | `decoded` |
| `chnt` | `pVal: I2 [out,retval]` | `HRESULT` | 60 | `decoded` |
| `chnt` | `?: I2 [in]` | `HRESULT` | 64 | `decoded` |
| `ifnx` | `pVal: I2 [out,retval]` | `HRESULT` | 68 | `decoded` |
| `ifnx` | `?: I2 [in]` | `HRESULT` | 72 | `decoded` |
| `hvpl` | `pVal: I2 [out,retval]` | `HRESULT` | 76 | `decoded` |
| `hvpl` | `?: I2 [in]` | `HRESULT` | 80 | `decoded` |
| `angle` | `pVal: R8 [out,retval]` | `HRESULT` | 84 | `decoded` |
| `angle` | `?: R8 [in]` | `HRESULT` | 88 | `decoded` |

#### `IPnt_Info_Text`

| 方法 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw | signature_status |
|---|---|---|---:|---|
| `height` | `pVal: R8 [out,retval]` | `HRESULT` | 28 | `decoded` |
| `height` | `?: R8 [in]` | `HRESULT` | 32 | `decoded` |
| `width` | `pVal: R8 [out,retval]` | `HRESULT` | 36 | `decoded` |
| `width` | `?: R8 [in]` | `HRESULT` | 40 | `decoded` |
| `space` | `pVal: R8 [out,retval]` | `HRESULT` | 44 | `decoded` |
| `space` | `?: R8 [in]` | `HRESULT` | 48 | `decoded` |
| `angle` | `pVal: R8 [out,retval]` | `HRESULT` | 52 | `decoded` |
| `angle` | `?: R8 [in]` | `HRESULT` | 56 | `decoded` |
| `ifnt` | `pVal: I2 [out,retval]` | `HRESULT` | 60 | `decoded` |
| `ifnt` | `?: I2 [in]` | `HRESULT` | 64 | `decoded` |
| `chnt` | `pVal: I2 [out,retval]` | `HRESULT` | 68 | `decoded` |
| `chnt` | `?: I2 [in]` | `HRESULT` | 72 | `decoded` |
| `ifnx` | `pVal: I2 [out,retval]` | `HRESULT` | 76 | `decoded` |
| `ifnx` | `?: I2 [in]` | `HRESULT` | 80 | `decoded` |
| `lspace` | `pVal: R8 [out,retval]` | `HRESULT` | 84 | `decoded` |
| `lspace` | `?: R8 [in]` | `HRESULT` | 88 | `decoded` |
| `dx` | `pVal: R8 [out,retval]` | `HRESULT` | 92 | `decoded` |
| `dx` | `?: R8 [in]` | `HRESULT` | 96 | `decoded` |
| `dy` | `pVal: R8 [out,retval]` | `HRESULT` | 100 | `decoded` |
| `dy` | `?: R8 [in]` | `HRESULT` | 104 | `decoded` |
| `hvpl` | `pVal: I2 [out,retval]` | `HRESULT` | 108 | `decoded` |
| `hvpl` | `?: I2 [in]` | `HRESULT` | 112 | `decoded` |

### 3.4 明确禁止的交互弹窗入口

原生接口契约第 76–91 行黑名单全量适用（包括下表“等交互入口”与名称匹配范围，不是只禁表内几个例子）：

| 模块 | 精确禁止项 |
|---|---|
| `n60_oper.dll` | `_nInputFileName` (#493)、`_nViewAllocMsg` (#624)、`CRouteSystem::StaRouteSecLinAttDlg(long *,char *)` (#215)，以及本模块所有名称含 `Dlg`、`Dialog`、`Input`、`Msg` 的导出。 |
| `Tool_opr6x.dll` | `_MyInputAFileName` (#1)、`_MyInputFileName` (#7)，以及所有 `Input`/`Dlg` 命中导出。 |
| `ToolKit.dll` | `CMapGisFileDialog` 全部成员（构造、析构、消息处理、文件选择等）及相关弹窗导出。 |
| `GisDllEx.dll` | `CCreditStatic`、`_MapGisAboutEx`、`ldCreateProgressBar`、`ldEndProgressBar`、`ldSetProgressBarStep`。 |
| `vbW60Area.dll` | `bInputFileName` (#445)、`bInputGraphFile` (#446)、`bInputExpresion` (#565)、`bDispErrorMsg` (#625)、`bEditLinParam`、`bEditPntParam`、`bEditRegParam`、`bSelectLineType`、`bSelectPattern` 等交互入口。 |
| `Topo60.dll` | `CreatePrcsMsgWnd`、`DestroyPrcsMsgWnd`、`DispNotice`、`DispNoticeMsg`、`SetProcDlgSta`、`_CreatePrcsMsgWnd`、`_DestroyPrcsMsgWnd`、`_DispNotice`、`_DispNoticeMsg`。 |
| `Att_Sta.dll` | `_AttStaDlg`、`_AttStaDlgEx`、`_AttStaDlgModaless`、`_DelAttStaDlgMoDaless`、`_fSetParamDlg`、`_fSetSectInfoDlg`、`_fSetSectInfoDlgEx`、`_fStatisticDlg`、`_fViewStaDataDlg`、`bAttStaDlg`。 |
| COM | `IMapGis::InputFileName`、`InputGraphFile`、`SelDirectory`、`EditPntParam`、`EditLinParam`、`EditRegParam`、`SelectColor`、`SelectSubGraph`、`SelectPattern`、`SelectLineType`、`SelectFontType`、`DispErrorMsg`、`AttCom::InputFileName1`。 |

`IMapGis::EditPntParam`、`EditLinParam`、`EditRegParam`、`SelectColor`、`SelectSubGraph`、`SelectPattern`、`SelectLineType`、`SelectFontType`、`SelDirectory`、`DispErrorMsg` 均不得用于批处理。高风险模块未知交互导出一律不放行；授权就绪不构成调用许可。

## 4. P2 `.mpj` 工程读写调用链

### 4.1 `mapprj60.dll::MapProject` A 类成员

以账本反修饰的 `__thiscall` 为准；有签名不等于 C++ 对象布局、结构体或构造参数语义已由本文验证。

| 方法 | 参数/返回值（反修饰签名） | ordinal | 用途 |
|---|---|---:|---|
| `MapProject` | `MapProject(char *,short,short)` | 64 | 在派生工程副本上构造 |
| `Read` | `void Read(void)` | 160 | 读取副本；void 不能作为成功返回码 |
| `Save` | `short Save(void)` | 164 | 仅 staging 工作工程保存 |
| `SaveAs` | `short SaveAs(char *)` | 166 | 另存同目录隐藏 staging |
| `ClosePrjAllAreas` | `int ClosePrjAllAreas(void)` | 114 | 关闭所有工作区 |
| `CloseProject` | `int CloseProject(void)` | 115 | 关闭工程 |
| `sAppend` | `short sAppend(char *,char *,char)` | 178 | 挂载派生图层副本 |
| `sDelete` | `short sDelete(int)` | 185 | 从工程解除图层，不删除源文件 |
| `FindItemIndex` | `short FindItemIndex(char *,char *,char)` | 140 | 定位挂载项 |
| `sGetCurLin` | `short sGetCurLin(void)` | 192 | 当前线工作区 |
| `sGetCurPnt` | `short sGetCurPnt(void)` | 195 | 当前点工作区 |
| `sGetCurReg` | `short sGetCurReg(void)` | 196 | 当前区工作区 |
| `SetChangeFlag` | `short SetChangeFlag(short)` | 168 | 标记修改 |
| `CreateAreaItem` | `short CreateAreaItem(short,char *,char *,short,struct MAP_PARAstruct *,class CATT_STRU *)` | 116 | 已验证结构/对象后创建工作区项 |

**账本精确核对**：任务列举的关闭及当前点/线序号顺序存在对调；本表按账本第 5449–5450、5522–5526 行的实际导出记录，`ClosePrjAllAreas=114`、`CloseProject=115`，`sGetCurLin=192`、`sGetCurPnt=195`、`sGetCurReg=196`，不得反向绑定。

枚举可据同一 A 类账本的 `short sGetFileNum(void)` (#209)、`char const * sGetItemName(int)` (#222)、`short sGetItemType(int)` (#226)、`short sGetItemState(int)` (#225) 记录图层名/类型/状态/顺序。返回的工作区标识不等于图层总数。字符路径显式 UTF-8↔GB18030，返回字符串立即复制并按生命周期释放所属对象。

预期链：构造副本→`Read`→枚举并记录初始清单→`sAppend`/`FindItemIndex` 验证挂载→`sDelete` 验证解除→`SetChangeFlag`→`SaveAs` 隐藏 staging→关闭所有工作区与工程→重新构造并读取 staging 核对清单→关闭→`os.replace` 发布至新的 `tmp_path` 路径。每阶段受授权/看门狗保护，返回码语义按真机证据记录，不臆定非零必为成功。

### 4.2 COM 侧白名单与状态证据

以下来自账本第 11193–11400 行，保留所有列出项实际状态。`IGroupLayer::Add`/`Insert` 并非 decoded；自动挂载用已验证的 A 类链，不偷用 partial 方法。

#### `MapgisLayerCom.dll::IGroupLayer`

| 方法 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw | signature_status |
|---|---|---|---:|---|
| `Count` | `pVal: I4 [out,retval]` | `HRESULT` | 108 | `decoded` |
| `Add` | `pVal: VT_120 [in]`; `sflg: I2 [out,retval]` | `HRESULT` | 112 | `partial` |
| `RemoveAt` | `index: I4 [in]` | `HRESULT` | 116 | `decoded` |
| `Remove` | `pVal: VT_120 [in]` | `HRESULT` | 120 | `partial` |
| `RemoveAll` | — | `HRESULT` | 124 | `decoded` |
| `Item` | `index: I4 [in]`; `ppLayer: VT_128 [out,retval]` | `HRESULT` | 128 | `partial` |
| `Insert` | `index: I4 [in]`; `pVal: VT_120 [in]`; `sflg: I2 [out,retval]` | `HRESULT` | 132 | `partial` |
| `IsExistedLayer` | `pLayer: VT_120 [in]`; `bVal: BOOL [out,retval]` | `HRESULT` | 136 | `partial` |
| `FindIndexInTopLayer` | `pLayer: VT_120 [in]`; `pIndex: I4 [out,retval]` | `HRESULT` | 140 | `partial` |
| `MoveTo` | `frmIndex: I4 [in]`; `toIndex: I4 [in]`; `sflg: I2 [out,retval]` | `HRESULT` | 144 | `decoded` |
| `MoveLayer` | `pLayer: VT_120 [in]`; `toIndex: I4 [in]`; `sflg: I2 [out,retval]` | `HRESULT` | 148 | `partial` |
| `GetSubLayerCount` | `pVal: I4 [out,retval]` | `HRESULT` | 152 | `decoded` |
| `GetSubGroupLayerCount` | `pVal: I4 [out,retval]` | `HRESULT` | 156 | `decoded` |
| `LayersIsInGroupLayer` | `pLayer: VT_120 [in]`; `bVal: BOOL [out,retval]` | `HRESULT` | 160 | `partial` |
| `FindFirst` | `pType: VT_1400 [in]`; `ppLayer: VT_128 [out,retval]` | `HRESULT` | 164 | `partial` |
| `FindNext` | `ppLayer: VT_128 [out,retval]` | `HRESULT` | 168 | `partial` |
| `FindLayerByName` | `szFName: BSTR [in]`; `szDSN: BSTR [in,optional,has_default]`; `ppMapLayer: VT_128 [out,retval]` | `HRESULT` | 172 | `partial` |
| `FindGroupLayer` | `szDescribe: BSTR [in]`; `ppGroupLayer: VT_160 [out,retval]` | `HRESULT` | 176 | `partial` |
| `SaveAllWorkArea` | — | `HRESULT` | 180 | `decoded` |

#### `MapGisMapCom.dll::IMap`（工程相关项）

| 方法 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw | signature_status |
|---|---|---|---:|---|
| `MapSurroundCount` | `pVal: I4 [out,retval]` | `HRESULT` | 28 | `decoded` |
| `MapSurround` | `index: I4 [in]`; `pVal: I1 [out,retval]` | `HRESULT` | 32 | `decoded` |
| `MapLayerCount` | `pVal: I4 [out,retval]` | `HRESULT` | 36 | `decoded` |
| `Layer` | `index: I4 [in]`; `pVal: VT_40 [out,retval]` | `HRESULT` | 40 | `partial` |
| `MapName` | `pVal: BSTR [out,retval]` | `HRESULT` | 44 | `decoded` |
| `MapName` | `?: BSTR [in]` | `HRESULT` | 48 | `decoded` |
| `AddLayer` | `pLayer: VT_32 [in]` | `HRESULT` | 52 | `partial` |
| `AddMapSurround` | `pMapSurround: BSTR [in]` | `HRESULT` | 56 | `decoded` |
| `ClearLayer` | — | `HRESULT` | 60 | `decoded` |
| `ClearMapSurround` | — | `HRESULT` | 64 | `decoded` |
| `DeleteMapLayer` | `pLayer: VT_32 [in]` | `HRESULT` | 68 | `partial` |
| `DeleteMapSurround` | `pMapSurround: BSTR [in]` | `HRESULT` | 72 | `decoded` |
| `InsertLayer` | `pLayer: VT_32 [in]`; `index: I4 [in]` | `HRESULT` | 76 | `partial` |
| `LoadMapFile` | `strFileName: BSTR [in,optional,has_default]`; `pVal: I2 [out,retval]` | `HRESULT` | 80 | `decoded` |
| `SaveMapFile` | — | `HRESULT` | 84 | `decoded` |
| `SaveAsMapFile` | `strFileName: BSTR [in,optional,has_default]` | `HRESULT` | 88 | `decoded` |
| `DisplayMap` | `pMapDC: CLSID [in]`; `bPrintPreview: I2 [in,optional,has_default]`; `bDispPrintPreviewPaper: I2 [in,optional,has_default]` | `HRESULT` | 92 | `decoded` |
| `MapOutput` | `pMapDC: CLSID [in]`; `hasRunTimeDlg: I2 [in,optional,has_default]` | `HRESULT` | 96 | `decoded` |
| `MoveLayer` | `pLayer: VT_32 [in]`; `toindex: I4 [in]` | `HRESULT` | 100 | `partial` |
| `ActiveLayer` | `pType: INT_PTR [flags=0]`; `pVal: VT_40 [out,retval]` | `HRESULT` | 104 | `partial` |
| `ActiveLayer` | `pType: INT_PTR [flags=0]`; `?: VT_32 [in]` | `HRESULT` | 108 | `partial` |
| `ModifyFlag` | `pVal: I2 [out,retval]` | `HRESULT` | 112 | `decoded` |
| `ModifyFlag` | `?: I2 [in]` | `HRESULT` | 116 | `decoded` |
| `UpdateActiveLayer` | — | `HRESULT` | 120 | `decoded` |
| `MapRect` | `pVal: VT_104 [out,retval]` | `HRESULT` | 124 | `partial` |
| `FindFirst` | `pType: VT_61 [in]`; `ppLayer: VT_40 [out,retval]` | `HRESULT` | 128 | `partial` |
| `FindNext` | `ppLayer: VT_40 [out,retval]` | `HRESULT` | 132 | `partial` |
| `FindLayerByName` | `szFName: BSTR [in]`; `szDSN: BSTR [in,optional,has_default]`; `ppMapLayer: VT_40 [out,retval]` | `HRESULT` | 136 | `partial` |
| `FindGroupLayer` | `szDescribe: BSTR [in]`; `ppGroupLayer: VT_136 [out,retval]` | `HRESULT` | 140 | `partial` |
| `Legend` | `pVal: VT_216 [out,retval]` | `HRESULT` | 144 | `partial` |
| `CanDispLegend` | `pVal: I2 [out,retval]` | `HRESULT` | 148 | `decoded` |
| `CanDispLegend` | `?: I2 [in]` | `HRESULT` | 152 | `decoded` |
| `CanDispScaleBar` | `pVal: I2 [out,retval]` | `HRESULT` | 156 | `decoded` |
| `CanDispScaleBar` | `?: I2 [in]` | `HRESULT` | 160 | `decoded` |
| `PrintParam` | `pVal: VT_248 [out,retval]` | `HRESULT` | 164 | `partial` |
| `MapParam` | `?: VT_264 [in]` | `HRESULT` | 168 | `partial` |
| `MapParam` | `pIpar: VT_272 [out,retval]` | `HRESULT` | 172 | `partial` |

`LoadMapFile`/`SaveAsMapFile` 即使路径为 optional，也必须显式传入派生副本/staging 路径，避免空参引出选择框。`IMapLayer::Detach` (76，BOOL [out,retval]，HRESULT，decoded) 用于清理；`Attach` (72)、`WorkArea` (80)、`Rect` (36) 为 partial，仅记证据。

禁止 `MapPublish::*` 以及任何带 `RunTimeDialog` 参数的 `Output(class KernelDriver *,class RunTimeDialog *)`（包括 `BaseItem`/`LinItem`/`MapNetItem`/`PntItem`/`RegItem`/`msiImageItem` #153–158、`MapProject::sOutputPrj` #241）进入后台无感链路，避免参数对话框。`PrjVw60.dll`/`PrjVw6x.dll` 的窗口/输出设置链、未解码 `_PRJ*`/`_PUB*` 不替代此链。`IMap::MapOutput` 虽 decoded，但带 `hasRunTimeDlg`，不纳入本 P2 工程读写白名单。

### 4.3 `.mpj` 实测头部及字符串证据

| 工程 | 字节 | SHA-256 | 头部魔数 | [4,8) 候选版本标记（hex） | 后缀字符串命中（WT/WL/WP 计数） |
|---|---:|---|---|---|---|
| 综合作业_3.MPJ | 8777 | `01fadaf5ca57f77b83222fdb8bad865335ebded10da19f15bb1d8d20dc6af423` | `WMAP` | `6044323a` | WT 15 / WL 23 / WP 12 |
| 校正演示数据.MPJ | 7177 | `d925ddf415701b372722f93ab94bf12236c3d0224e16794d6a8fcf6bcc23b8c2` | `WMAP` | `6044323a` | WT 6 / WL 6 / WP 2 |
| 凌河.MPJ | 3577 | `ebf1ecade7f37e8909d222dfd25ed3d2eb519a9a83ba5a4d9f853a5d8b300878` | `WMAP` | `6044323a` | WT 2 / WL 4 / WP 2 |

偏移从零起算：`[0,4)` 为 `WMAP`；`[4,8)` 只记录为**候选版本标记**，其语义/长度尚未验证，不能宣称已知版本号或与 MapGIS 版本一一对应。其后字节仅留原始头部十六进制于 manifest，不猜测记录数、偏移、坐标等字段语义。字符串后缀搜索使用 GB18030 与 latin-1 双解码（错误替换），完整命中列表、各后缀计数和字符偏移均在 manifest；双解码会重复，同一工程也可能重复路径，不等价于 SDK 枚举的图层数。工程引用原路径只作证据，未来验收必须重定向到 `tmp_path` 派生图层，不允许 SDK 沿旧引用写原始文件。

## 5. P2 夹具清单

全部样本由 `shutil.copy2` 复制；哈希及计数为唯一 venv 的实测值。完整记录、columns、bounds、前后原件哈希、头部与图形参数 dump 均在 `temp/p2_fixtures/manifest.json`。

### 向量样本
| 文件 | 字节 | SHA-256 | 要素数 | bounds [xmin,ymin,xmax,ymax] | P2 验收角色 |
|---|---:|---|---:|---|---|
| 05_TC.WT | 9042 | `7adb07a678b557161e8a689d9222e15f27f0fd48aee8336ee18e0518a66d5766` | 56 | `[5667.67938,40839.10828,6733.655900000001,41493.85138]` | 中文注记字体、字高与角度批处理基线 | sha256_match=true |
| 01_图列.WT | 17256 | `1ce4f6557a59ef6769c29ce92aa3ef21305f2c8944e6aed7733a72edc1f24a70` | 113 | `[73.47406189348646,113.429620589902,636.1028742719417,695.6355948771194]` | 图例点类型、子图号与颜色批处理基线 | sha256_match=true |
| 06_ZK.WL | 48220 | `21edbf24ad36bedf65afb2ade930c680f83dada510582da384f8cd5f7273f36a` | 55 | `[5950.70705,40912.29562,6736.17045,41726.8363]` | 线图形参数批处理与逐要素零漂移主基线 | sha256_match=true |
| 00_图列.WL | 19270 | `59d652184c75d207008a94b18c5027e6348cea29ddce83939886982ed413099e` | 92 | `[551.245731102292,111.86168573263436,651.3752306950678,668.49005677879]` | 复杂图例线型、辅助线型与图层参数补充基线 | sha256_match=true |

### 工程样本
| 文件 | 字节 | SHA-256 | 头部魔数 | P2 验收角色 |
|---|---:|---|---|---|
| 综合作业_3.MPJ | 8777 | `01fadaf5ca57f77b83222fdb8bad865335ebded10da19f15bb1d8d20dc6af423` | `WMAP` | 综合作业工程读写与图层挂载主基线 | sha256_match=true |
| 校正演示数据.MPJ | 7177 | `d925ddf415701b372722f93ab94bf12236c3d0224e16794d6a8fcf6bcc23b8c2` | `WMAP` | 校正工程另存与图层清单一致性基线 | sha256_match=true |
| 凌河.MPJ | 3577 | `ebf1ecade7f37e8909d222dfd25ed3d2eb519a9a83ba5a4d9f853a5d8b300878` | `WMAP` | 凌河工程读写与解除图层补充基线 | sha256_match=true |

### 5.1 图形参数只读采样基线

以 `pymapgis.Reader(..., read_point_params=True, read_graphic_params=True)` 读取副本，递归 JSON 化 `point_params`/`line_params` 每行每字段；manifest 的 `records` 为全部要素，`first_five` 为前五条原值。API 不提供独立 style 对象，记 `not_exposed_by_pymapgis`；不适用类型的 NaN 写 JSON null，不编造数值。以下名称是 Reader 字段，不是伪称 COM 字段原名：

#### `05_TC.WT`
| Reader 字段 | 前 5 条数值样例 | 说明 |
|---|---|---|
| `point_type` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
| `symbol_no` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
| `height` | `[6.210937976837158,3.0882351398468018,6.2119855880737305,3.0882351398468018,6.2119855880737305]` | manifest first_five/records 原值 |
| `width` | `[6.210937976837158,3.0882351398468018,6.2119855880737305,3.0882351398468018,6.2119855880737305]` | manifest first_five/records 原值 |
| `spacing` | `[0.0,0.0,0.0,0.0,0.0]` | manifest first_five/records 原值 |
| `angle` | `[0.0,0.0,0.0,0.0,0.0]` | manifest first_five/records 原值 |
| `color` | `[27,27,27,27,27]` | manifest first_five/records 原值 |
| `layer` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
| `pen_width` | `[null,null,null,null,null]` | manifest first_five/records 原值 |
| `font_zh` | `[1.0,1.0,1.0,1.0,1.0]` | manifest first_five/records 原值 |
| `font_en` | `[0.0,0.0,0.0,0.0,0.0]` | manifest first_five/records 原值 |
| `font_style` | `[0.0,0.0,0.0,0.0,0.0]` | manifest first_five/records 原值 |
#### `01_图列.WT`
| Reader 字段 | 前 5 条数值样例 | 说明 |
|---|---|---|
| `point_type` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
| `symbol_no` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
| `height` | `[15.0,15.0,2.5,2.5,2.5]` | manifest first_five/records 原值 |
| `width` | `[15.0,15.0,2.5,2.5,2.5]` | manifest first_five/records 原值 |
| `spacing` | `[1.0,1.0,0.0,0.0,0.0]` | manifest first_five/records 原值 |
| `angle` | `[0.0,0.0,0.0,0.0,0.0]` | manifest first_five/records 原值 |
| `color` | `[1,1,1,1,1]` | manifest first_five/records 原值 |
| `layer` | `[8,8,8,8,8]` | manifest first_five/records 原值 |
| `pen_width` | `[null,null,null,null,null]` | manifest first_five/records 原值 |
| `font_zh` | `[3.0,3.0,1.0,1.0,1.0]` | manifest first_five/records 原值 |
| `font_en` | `[0.0,0.0,0.0,0.0,0.0]` | manifest first_five/records 原值 |
| `font_style` | `[100.0,100.0,0.0,0.0,0.0]` | manifest first_five/records 原值 |
#### `06_ZK.WL`
| Reader 字段 | 前 5 条数值样例 | 说明 |
|---|---|---|
| `linetype` | `[1,1,1,1,1]` | manifest first_five/records 原值 |
| `aux_linetype` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
| `aux_flag` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
| `color` | `[539,539,539,539,539]` | manifest first_five/records 原值 |
| `width` | `[0.0,0.0,0.0,0.0,0.0]` | manifest first_five/records 原值 |
| `x_coef` | `[0.0,0.0,0.0,0.0,0.0]` | manifest first_five/records 原值 |
| `y_coef` | `[0.0,0.0,0.0,0.0,0.0]` | manifest first_five/records 原值 |
| `aux_color` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
| `layer` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
| `transparent` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
#### `00_图列.WL`
| Reader 字段 | 前 5 条数值样例 | 说明 |
|---|---|---|
| `linetype` | `[1,1,1,1,1]` | manifest first_five/records 原值 |
| `aux_linetype` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
| `aux_flag` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
| `color` | `[1,1,1,1,1]` | manifest first_five/records 原值 |
| `width` | `[0.15000000596046448,0.15000000596046448,0.15000000596046448,0.15000000596046448,0.15000000596046448]` | manifest first_five/records 原值 |
| `x_coef` | `[3.0,3.0,3.0,3.0,3.0]` | manifest first_five/records 原值 |
| `y_coef` | `[3.0,3.0,3.0,3.0,3.0]` | manifest first_five/records 原值 |
| `aux_color` | `[0,0,0,0,0]` | manifest first_five/records 原值 |
| `layer` | `[8,8,8,8,8]` | manifest first_five/records 原值 |
| `transparent` | `[0,0,0,0,0]` | manifest first_five/records 原值 |

线字段对照仅为验收比较映射：`ltp→linetype`、`fltp→aux_linetype`（同时保留 `aux_flag`）、`lclr→color`、`lw→width`、`xscale→x_coef`、`yscale→y_coef`、`fclr→aux_color`、`layer→layer`。点 `subno→symbol_no`、`iclr→color` 仅是候选语义对应，不证明两种 API 二进制布局相同；`ovprnt` 等无可确认直接字段者记 `not_exposed_by_pymapgis`。缺少原始字段不能靠填零通过字节级验收，须在未来真机证据中另行读取对应定长记录。

## 6. P2 端到端验收用例矩阵

通用断言：所有输入均为基准夹具的 `tmp_path` 派生副本，正常真机用例 `MAPGIS_BACKEND=hybrid` 显式 SDK 路由；结果按第 1 节 `ToolResult` 终态验证，异步先 pending/job_id，轮询到终态再断言。保存前后按要素 ID 建立参数表与原始定长字节快照；浮点按文件实际定长编码后的字节比较，不拿 COM R8 值假定文件也存 R8，不以宽松误差掩盖漂移。未修改字段/保留字节/几何/属性及有效记录集合零漂移；软删除仍以 active_flag=0（区拓扑清零）为边界，不因本批处理重排或复活记录。只调用 A 类/decoded 白名单；partial/unsupported 仅记证据、不计自动失败。

| 用例 | 输入及模式/参数 | 预期输出与读回断言 |
|---|---|---|
| P2-01 线图形参数批处理 | `06_ZK.WL` 的 tmp_path 副本，hybrid SDK；批量修改 `ltp/fltp/lclr/lw/layer/xscale/yscale`，记录请求表与合法取值来源；`00_图列.WL` 作补充回读 | 成功原子发布；逐要素逐字段重新打开读回，字段值与文件实际定长编码字节一致、定长记录长度不变，未修改字段零漂移。Reader 的 line_params 独立比对，未暴露字段用宿主/原始记录证据，不用汇总值替代。 |
| P2-02 区图形参数批处理 | P1 真机产出的 `.wp` 或既有 `.wp` 的 tmp_path 副本；hybrid SDK；修改 `clr/patno/pathei/patwid/patclr/basLN/fmode/layer` | 发布后逐区重开比对字段及定长字节，未修改字段/拓扑/属性零漂移。调用轨迹证明只使用 decoded 访问器，`IReg_Info::Set` (116，partial) 未被调用；该条 partial 状态不纳入自动成败。输入区数按实际派生产物记录，不编造本清单不存在的 `.wp` 基线。 |
| P2-03 点参数与注记 | `05_TC.WT`、`01_图列.WT` 的 tmp_path 副本；hybrid SDK，按符号/文字类型分别选择白名单链路，批改子图号、颜色、字体/字高/角度 | 子图号与颜色逐点读回；注记字体/字高/角度逐文字点读回，保留未改字段。中文注记显式 UTF-8↔GB18030，按实际编码字节数校验定长容量，超长拒绝且不发布。未解码 `IPnt_Info::text/sub/type` 不调用、不作为自动失败项，不能把未实现入口伪称通过；只对可验证白名单路径的操作作断言。 |
| P2-04 `.mpj` 工程读写与图层挂载 | `综合作业_3.MPJ`、`校正演示数据.MPJ`、`凌河.MPJ` 各自 tmp_path 副本各跑一遍；hybrid SDK，引用图层全部派生到 tmp_path；`Read`→枚举→挂载/解除→`SaveAs` 至新的 tmp_path 路径 | 自动部分只验证文件非零、头合法、重新打开枚举的图层名/类型/顺序/引用路径清单与修改一致，保留前后 JSON 与发布哈希。最终验收判定为「新 `.mpj` 能被 MapGIS 6.7 正常打开且图层清单与修改一致」：生成后由操作员在本机 MapGIS 6.7 打开副本，截图工程路径/图层树并记录操作员、时间、产物哈希及比对结论，作为一次人工/GUI 取证留档，结果关联自动记录。GUI 打开不是自动化门禁，缺人工记录仅标人工未确认，不使自动链路判失败或阻塞。 |
| P2-05 原子发布与异常回滚 | tmp_path 工作输入、已有目标及同目录隐藏 staging；hybrid SDK，分别注入目标只读、写失败、中途异常，记录确实命中的注入点 | 返回失败与明确 ErrorCode，已有目标哈希不变；无目标时不产生半成品；零 `.tmp`/staging 残留；重开输入仍可读。调用日志/宿主状态证明工作区已关闭、Detach 且资源释放，不能以“已尝试清理”代替证据。 |
| P2-06 零弹窗卡死与黑名单守门 | 隔离 tmp_path 与受控宿主；`#32770` 看门狗覆盖全链；受控窗口注入不主动调用黑名单；独立场景不启动 DogServer67.exe；静态核查实际执行代码路径/调用符号 | 受控对话框返回 `ERR_MODAL_DIALOG_BLOCKED`，记录标题/PID/时间、关窗和隔离证据；授权缺失返回 `ERR_SDK_DONGLE_NOT_FOUND` 且未探活/加载 DLL。有界超时、不发布、零残留；静态调用图/符号引用核对第 3.4 节及第 4 节禁用项，无黑名单调用（拒绝名单字符串不算执行引用）。 |
| P2-07 P2 失败时 V1 纯 Python 不受影响 | 同样的 tmp_path 副本；`MAPGIS_BACKEND=local`；再注入 P2 真机路径失败并重新执行 V1 工具，比较注入前后结果 | `inspect_layer/query_features/get_crs/export_standard/update_attributes/append_features/delete_features/topology_check/topology_build_regions(preview_only)` 全部行为零回退；并覆盖契约已有 diagnose/reproject_layer。失败的 P2 不污染 V1 结果、环境与样本；preview_only 不写真实 `.wp`。全量 pytest 0 failed，不以缺环境跳过真机并宣称通过。 |

## 7. 实跑步骤、门禁指标与当前阻塞说明

当前为预备方案；P2 真机链路尚未实装时 **P2-01 至 P2-06 均为阻塞/未验收**，不代表已执行失败。P2-07 本次未执行，不能声称全量 pytest 已绿。此状态对应 P1 方案第 5 节写法，仅描述既定用例完成情况，不新增验收门禁。B 类未验证、partial/unsupported 项仅列证据且不参与自动判定，不因存在这些条目使白名单用例失败；不能调用未知原型来补齐覆盖。

未来 P2 实装后，在仓库根目录依次运行标准命令（使用已实现入口，不伪造尚不存在的 project_*/style_* CLI 或新增 tests）：

```powershell
$py = 'C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe'
$env:MAPGIS_BACKEND = 'local'
& $py -X utf8 -m pytest -q
$env:MAPGIS_BACKEND = 'hybrid'
& $py -X utf8 -m mapgis_mcp.server --transport http --host 127.0.0.1 --port 8000
# 经实装后的 diagnose(check_dongle=True)/WorkerHost 取得授权、SLIB、看门狗 JSON 证据。
# 按第 6 节逐项提交已实装的 P2 操作，存请求/终态/调用轨迹/重开读回证据于 tmp_path。
# P2-04 再进行一次独立人工打开取证，GUI 不接入自动门禁。
```

| 门禁指标 | 验证证据/达标条件 |
|---|---|
| 授权与库目录 | DogServer67 就绪，SLIB 设置与读回准确且 Subgraph.lib 存在 |
| 无感白名单 | 仅 A 类/decoded 调用；partial/unsupported 仅记账；无黑名单符号执行；#32770 全链保护且无未处理模态框 |
| 参数一致性 | 每个已修改字段的值与实际定长字节匹配；未改字段零漂移；GB18030 往返且超长拒绝 |
| 工程自动验证 | 输出非零、文件头合法、重新读取的图层清单与请求一致；人工 GUI 证据单独留档，不纳入此门禁 |
| 结果与隔离 | 真机成功 simulated=false，失败明确 ErrorCode，无成功空壳；失败不污染 V1 |
| 发布/回滚 | 同目录隐藏 staging + os.replace；三种失败注入保全原目标哈希，无临时残留，宿主关闭/Detach |
| 原件及回归 | 原件/基准夹具哈希不变；全量 pytest 0 failed（未来实跑要求，不是本次结果） |

本次仅执行夹具采样、哈希自检及 git 状态核查，不运行全量 pytest，不新增测试，不改变用户所述既有 `1 failed, 151 passed` 计数；该计数是派单背景而非本文实测结论。

## 8. 交付自检

1. 用指定 venv Python 对 manifest 的全部向量与工程逐一重算 SHA-256，核对源文件当前哈希、复制前哈希、复制后哈希与副本哈希相同；确认 `sdk/samples/` 与 `D:\GIS\mapgis67\sample\` 对应原件前后一致。未打开或改写 pymapgis 内置样本。
2. UTF-8 解析 manifest，确认 vector_samples/project_samples 数量与夹具表一致，全部 `sha256_match=true`；输出每项及总数，再原样输出 `SHA256SUMS.txt`，其中仅包含七个样本副本。
3. 原样记录 `git status --short`，与执行前状态比较：本次只新增 `docs/v2-p2-acceptance-plan.md` 和 `temp/p2_fixtures/` 下文件。执行前已有 `src/`、其他 docs、tests 及根目录 `.obj` 状态，原样保留，不清理或宣称它们由本次修改；若 temp 被 ignore，普通 status 不展示夹具，不修改 `.gitignore` 或强行暂存。
4. 本次只读核对契约/模型/P1 manifest，不修改 `src/`、`tests/`、`pyproject.toml`、其他 docs 或 `temp/p1_fixtures/`，不在仓库根目录留下 `.py` 脚本。第 7 节真机验收和全量 pytest 命令为未来步骤，不能将当前副本哈希通过误报为 P2 真机通过。
