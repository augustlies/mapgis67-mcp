# V2 P3「投影变换、裁剪出图与 V2 发行收口」验收方案

> 状态：P3 预备验收方案；不是原生接口已打通或真机已验收的声明。夹具测量以 `temp/p3_fixtures/manifest.json` 为准。所有 Python 命令使用指定 venv。

## 1. 文档定位与核心边界

本方案承接 `docs/v2-dual-engine-routing.md` 的 P3 双引擎路由与 `docs/v2-native-interface-contract.md` 第 5、6、7 节及静态证据账本；抬头、章节、表格及用例体例沿用 `docs/v2-p1-acceptance-plan.md`、`docs/v2-p2-acceptance-plan.md`。64 位控制面 `server.py`/`local_backend.py` 不加载 32 位 DLL，仅经 `127.0.0.1` 回环 JSON-RPC 调用隔离 x86 `WorkerHost`。本文只新增方案与夹具，不实装原生链路，不改变 V1 纯 Python 架构或引入运行时依赖。

**双门禁**：A 类反修饰完整签名 / COM `decoded` 才进自动验收白名单，仍须验证结构布局、对象生命周期、授权与副本护栏；B 类未解码 C 导出与 `[NONAME]` ordinal、COM `partial`/`unsupported` 仅记录证据，不参与自动判定，也不因此判失败。黑名单优先于签名等级；不得借已解码访问器调用未解码对象获取/执行入口。P3 正向操作的目标定义不构成当前可调用性声明。

结果沿用 P1/P2 的 `ToolResult`/`ErrorCode`：成功终态 `status="succeeded"`、`error is None`、`simulated=false`；失败 `status="failed"` 且明确 `error.code`。不编造 P3 工具签名、专用结果模型、未定义错误码或 ordinal 功能。

## 2. 真机前置环境与安全护栏核验清单

- [ ] 每次原生调用前确认 `D:\Gis\mapgis67\DogServer67.exe` 授权就绪；否则 `ERR_SDK_DONGLE_NOT_FOUND`，不探活、不加载 DLL。
- [ ] SLIB 必须设置并读回为 `D:\GIS\mapgis67\Slib`，含 `Subgraph.lib`；禁用陈旧默认 `C:\TOOLS\MAPGIS67\SLIB`。路径/文字在 MapGIS 边界显式 UTF-8→GB18030，返回显式 GB18030→UTF-8；核验终止符、缓冲区长度及读回字节/解码值，不用系统默认编码。设置接口未解码前不猜参。
- [ ] `#32770` 看门狗覆盖投影参数、执行、裁剪、EPS 初始化、写盘、关闭释放全链；捕获记录标题/PID/时间，发送 `WM_CLOSE`，中止任务并隔离宿主，返回 `ERR_MODAL_DIALOG_BLOCKED`，关窗不能当成功。禁止主动调用第 6 章黑名单。
- [ ] 所有读写只在 `temp/p3_fixtures/` 派生副本或 pytest `tmp_path`；四个基准副本仅作只读输入。`sdk/samples/`、pymapgis 内置 `LDZOFBB002.WP`、`D:\GIS\mapgis67\sample\` 原件不写入；前后重算原件及基准副本 SHA-256。
- [ ] 写入/导出先落同目录隐藏 staging；关闭/读回验证成功后 `os.replace` 原子发布。失败保全已有目标、原输入，无 `.tmp`/staging 残留；关闭工作区/Detach/释放对象，有界超时，不挂死。

## 3. P3 投影变换白名单与状态证据

以下参数、返回类型与偏移逐字引用账本第 9168–9252 行；`vtable_offset_raw` 是原始偏移，不是 ordinal。R8 访问器仅表明参数读写 ABI，不证明原生投影执行入口、单位、旋转方向、缩放或变换次序。自动判定只覆盖经白名单取得的对象及已验证执行链。

### 3.1 `ITran_Par`（COM）

| 方法/导出 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw/ordinal | signature_status |
|---|---|---|---:|---|
| `move_dx` | `pVal: R8 [out,retval]` | `HRESULT` | 36 | `decoded` |
| `move_dx` | `?: R8 [in]` | `HRESULT` | 40 | `decoded` |
| `move_dy` | `pVal: R8 [out,retval]` | `HRESULT` | 44 | `decoded` |
| `move_dy` | `?: R8 [in]` | `HRESULT` | 48 | `decoded` |
| `move_dz` | `pVal: R8 [out,retval]` | `HRESULT` | 52 | `decoded` |
| `move_dz` | `?: R8 [in]` | `HRESULT` | 56 | `decoded` |
| `rotate_ang` | `pVal: R8 [out,retval]` | `HRESULT` | 60 | `decoded` |
| `rotate_ang` | `?: R8 [in]` | `HRESULT` | 64 | `decoded` |
| `enlarge_rx` | `pVal: R8 [out,retval]` | `HRESULT` | 68 | `decoded` |
| `enlarge_rx` | `?: R8 [in]` | `HRESULT` | 72 | `decoded` |
| `enlarge_ry` | `pVal: R8 [out,retval]` | `HRESULT` | 76 | `decoded` |
| `enlarge_ry` | `?: R8 [in]` | `HRESULT` | 80 | `decoded` |
| `enlarge_rz` | `pVal: R8 [out,retval]` | `HRESULT` | 84 | `decoded` |
| `enlarge_rz` | `?: R8 [in]` | `HRESULT` | 88 | `decoded` |

`type` 为 `partial`，单独记证据，不调用：

| 方法/导出 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw/ordinal | signature_status |
|---|---|---|---:|---|
| `type` | `index: I2 [in]`; `pVal: VT_400 [out,retval]` | `HRESULT` | 28 | `partial` |
| `type` | `index: I2 [in]`; `?: VT_604 [in]` | `HRESULT` | 32 | `partial` |

### 3.2 `IMap_Para`（COM，decoded 项）

| 方法/导出 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw/ordinal | signature_status |
|---|---|---|---:|---|
| `mapw` | `pVal: R8 [out,retval]` | `HRESULT` | 44 | `decoded` |
| `mapw` | `?: R8 [in]` | `HRESULT` | 48 | `decoded` |
| `maph` | `pVal: R8 [out,retval]` | `HRESULT` | 52 | `decoded` |
| `maph` | `?: R8 [in]` | `HRESULT` | 56 | `decoded` |
| `jd0` | `pVal: R8 [out,retval]` | `HRESULT` | 76 | `decoded` |
| `jd0` | `?: R8 [in]` | `HRESULT` | 80 | `decoded` |
| `wd0` | `pVal: R8 [out,retval]` | `HRESULT` | 84 | `decoded` |
| `wd0` | `?: R8 [in]` | `HRESULT` | 88 | `decoded` |
| `djd` | `pVal: R8 [out,retval]` | `HRESULT` | 92 | `decoded` |
| `djd` | `?: R8 [in]` | `HRESULT` | 96 | `decoded` |
| `dwd` | `pVal: R8 [out,retval]` | `HRESULT` | 100 | `decoded` |
| `dwd` | `?: R8 [in]` | `HRESULT` | 104 | `decoded` |
| `rate` | `pVal: R8 [out,retval]` | `HRESULT` | 108 | `decoded` |
| `rate` | `?: R8 [in]` | `HRESULT` | 112 | `decoded` |
| `lon` | `pVal: R8 [out,retval]` | `HRESULT` | 116 | `decoded` |
| `lon` | `?: R8 [in]` | `HRESULT` | 120 | `decoded` |
| `lon1` | `pVal: R8 [out,retval]` | `HRESULT` | 124 | `decoded` |
| `lon1` | `?: R8 [in]` | `HRESULT` | 128 | `decoded` |
| `lon2` | `pVal: R8 [out,retval]` | `HRESULT` | 132 | `decoded` |
| `lon2` | `?: R8 [in]` | `HRESULT` | 136 | `decoded` |
| `lat` | `pVal: R8 [out,retval]` | `HRESULT` | 140 | `decoded` |
| `lat` | `?: R8 [in]` | `HRESULT` | 144 | `decoded` |
| `lat1` | `pVal: R8 [out,retval]` | `HRESULT` | 148 | `decoded` |
| `lat1` | `?: R8 [in]` | `HRESULT` | 152 | `decoded` |
| `lat2` | `pVal: R8 [out,retval]` | `HRESULT` | 156 | `decoded` |
| `lat2` | `?: R8 [in]` | `HRESULT` | 160 | `decoded` |
| `dx` | `pVal: R8 [out,retval]` | `HRESULT` | 164 | `decoded` |
| `dx` | `?: R8 [in]` | `HRESULT` | 168 | `decoded` |
| `dy` | `pVal: R8 [out,retval]` | `HRESULT` | 172 | `decoded` |
| `dy` | `?: R8 [in]` | `HRESULT` | 176 | `decoded` |
| `h` | `pVal: R8 [out,retval]` | `HRESULT` | 188 | `decoded` |
| `h` | `?: R8 [in]` | `HRESULT` | 192 | `decoded` |
| `H2` | `pVal: R8 [out,retval]` | `HRESULT` | 196 | `decoded` |
| `H2` | `?: R8 [in]` | `HRESULT` | 200 | `decoded` |
| `vRate` | `pVal: R8 [out,retval]` | `HRESULT` | 204 | `decoded` |
| `vRate` | `?: R8 [in]` | `HRESULT` | 208 | `decoded` |
| `infoRatex` | `pVal: R8 [out,retval]` | `HRESULT` | 244 | `decoded` |
| `infoRatex` | `?: R8 [in]` | `HRESULT` | 248 | `decoded` |
| `infoRatey` | `pVal: R8 [out,retval]` | `HRESULT` | 252 | `decoded` |
| `infoRatey` | `?: R8 [in]` | `HRESULT` | 256 | `decoded` |

以下 `partial` 项单列，禁止强转 VT 类型或猜测枚举/结构：

| 方法/导出 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw/ordinal | signature_status |
|---|---|---|---:|---|
| `type` | `pVal: VT_416 [out,retval]` | `HRESULT` | 28 | `partial` |
| `type` | `?: VT_904 [in]` | `HRESULT` | 32 | `partial` |
| `unit` | `pVal: VT_432 [out,retval]` | `HRESULT` | 36 | `partial` |
| `unit` | `?: VT_1004 [in]` | `HRESULT` | 40 | `partial` |
| `projType` | `pVal: VT_448 [out,retval]` | `HRESULT` | 60 | `partial` |
| `projType` | `?: VT_1104 [in]` | `HRESULT` | 64 | `partial` |
| `earthParam` | `pVal: VT_464 [out,retval]` | `HRESULT` | 68 | `partial` |
| `earthParam` | `?: VT_1204 [in]` | `HRESULT` | 72 | `partial` |
| `levelType` | `pVal: VT_416 [out,retval]` | `HRESULT` | 180 | `partial` |
| `levelType` | `?: VT_904 [in]` | `HRESULT` | 184 | `partial` |
| `vUnit` | `pVal: VT_432 [out,retval]` | `HRESULT` | 212 | `partial` |
| `vUnit` | `?: VT_1004 [in]` | `HRESULT` | 216 | `partial` |
| `TICtype` | `pVal: VT_416 [out,retval]` | `HRESULT` | 220 | `partial` |
| `TICtype` | `?: VT_904 [in]` | `HRESULT` | 224 | `partial` |
| `TICunit` | `pVal: VT_432 [out,retval]` | `HRESULT` | 228 | `partial` |
| `TICunit` | `?: VT_1004 [in]` | `HRESULT` | 232 | `partial` |
| `infoUnit` | `pVal: VT_432 [out,retval]` | `HRESULT` | 236 | `partial` |
| `infoUnit` | `?: VT_1004 [in]` | `HRESULT` | 240 | `partial` |

### 3.3 `IEllipPara`（本地 TypeLib 全部 unsupported）

**归属以账本为准**：契约第 11431–11493 行明确置于 `### proj60.dll` 下，并非 `MapGisBasCom1.dll`；不能因任务中的模块提示将它重绑到后者。本地 TypeLib 解码全部为 `unsupported`，参数的 `—` 表示账本未提供信息，不是“无参数”；返回 `?`、vtable 未知。保留重复的 `CurEllipID` 记录，不臆造 get/put 签名。

| 方法/导出 | 参数（名称:类型 [方向 flag]） | 返回类型 | vtable_offset_raw/ordinal | signature_status |
|---|---|---|---:|---|
| `GetEllipParaById` | — | `?` | 未知 | `unsupported` |
| `CurEllipID` | — | `?` | 未知 | `unsupported` |
| `CurEllipID` | — | `?` | 未知 | `unsupported` |
| `EditEllipPara` | — | `?` | 未知 | `unsupported` |
| `SToDMS` | — | `?` | 未知 | `unsupported` |
| `DMSToS` | — | `?` | 未知 | `unsupported` |
| `SeparateDMS` | — | `?` | 未知 | `unsupported` |
| `CountDMS1` | — | `?` | 未知 | `unsupported` |
| `CountDMSAdd` | — | `?` | 未知 | `unsupported` |
| `EditCordTransPara` | — | `?` | 未知 | `unsupported` |
| `GetCProjTrans` | — | `?` | 未知 | `unsupported` |
| `DelCProjTrans` | — | `?` | 未知 | `unsupported` |
| `PntCProjTrans` | — | `?` | 未知 | `unsupported` |
| `SetCordChgFlg` | — | `?` | 未知 | `unsupported` |
| `SetInProjType` | — | `?` | 未知 | `unsupported` |
| `SetInProjParam` | — | `?` | 未知 | `unsupported` |
| `SetInZone` | — | `?` | 未知 | `unsupported` |
| `EditInProjByDlg` | — | `?` | 未知 | `unsupported` |
| `EditOutProjByDlg` | — | `?` | 未知 | `unsupported` |
| `SetInOffset` | — | `?` | 未知 | `unsupported` |
| `SetInUnit` | — | `?` | 未知 | `unsupported` |
| `SetInHeight` | — | `?` | 未知 | `unsupported` |
| `Complete_InInitParaSet` | — | `?` | 未知 | `unsupported` |
| `Complete_OutInitParaSet` | — | `?` | 未知 | `unsupported` |
| `GetInProjType` | — | `?` | 未知 | `unsupported` |
| `SetOutProjType` | — | `?` | 未知 | `unsupported` |
| `GetOutProjType` | — | `?` | 未知 | `unsupported` |
| `GetInProjParam` | — | `?` | 未知 | `unsupported` |
| `GetOutProjParam` | — | `?` | 未知 | `unsupported` |
| `SetOutProjParam` | — | `?` | 未知 | `unsupported` |
| `SetOutZone` | — | `?` | 未知 | `unsupported` |
| `GetInZone` | — | `?` | 未知 | `unsupported` |
| `GetOutZone` | — | `?` | 未知 | `unsupported` |
| `SetOutOffset` | — | `?` | 未知 | `unsupported` |
| `GetInOffset` | — | `?` | 未知 | `unsupported` |
| `GetOutOffset` | — | `?` | 未知 | `unsupported` |
| `SetOutHeight` | — | `?` | 未知 | `unsupported` |
| `GetInHeight` | — | `?` | 未知 | `unsupported` |
| `GetOutHeight` | — | `?` | 未知 | `unsupported` |
| `SetOutUnit` | — | `?` | 未知 | `unsupported` |
| `GetInUnit` | — | `?` | 未知 | `unsupported` |
| `GetOutUnit` | — | `?` | 未知 | `unsupported` |
| `GetEllipName` | — | `?` | 未知 | `unsupported` |
| `InitCpntByTic` | — | `?` | 未知 | `unsupported` |
| `GetChgWay` | — | `?` | 未知 | `unsupported` |
| `CountPnt` | — | `?` | 未知 | `unsupported` |
| `SetConvWay` | — | `?` | 未知 | `unsupported` |
| `Close` | — | `?` | 未知 | `unsupported` |
| `CloseBuf` | — | `?` | 未知 | `unsupported` |

**`unsupported` 方法不得进入任何验收链路，必须先从 TypeLib 重新解码才能评估。** `EditInProjByDlg`、`EditOutProjByDlg` 即使将来解码也仍属后台黑名单；不得用这些方法补齐 P3-01。

### 3.4 B 类 ordinal-only 证据

统一要求：**需先 `dumpbin /disasm` 确认栈帧字节数与调用约定，禁止凭名称猜参数**。参数/返回值统一为 `未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定）`，`[NONAME]` 只能按已确认 ordinal 定位，不能按名调用或推断功能。

| DLL | named / ordinal-only | 实际 ordinal 清单（账本） | 状态 |
|---|---|---|---|
| `proj60.dll` | 69 导出：4 named + 65 `[NONAME]` | named：1 `DllCanUnloadNow`、2 `DllGetClassObject`、3 `DllRegisterServer`、4 `DllUnregisterServer`；`[NONAME]`：5、7、8、9、10、11、13、14、15、16、17、18、19、20、21、22、23、24、25、26、27、28、29、30、31、32、33、34、35、36、37、38、39、40、41、42、43、44、45、46、47、48、50、51、52、53、66、67、68、70、71、72、73、74、80、81、82、83、85、86、87、88、90、100、101 | B 类，未解码 |
| `W60PROJ4.dll` | 4 个 `[NONAME]` | 10、11、12、13 | B 类，未解码 |
| `corcvt60.dll` | 27 个 `[NONAME]` | 5、6、7、8、9、10、11、12、13、14、16、17、18、19、20、21、22、25、26、27、28、30、31、32、35、36、40 | B 类，未解码 |

`proj60.dll` 实际清单不含 ordinal 49；不得将提示中的 23–53 连续范围抄成存在 49。四个 named 项也不是投影执行原型，不作自动注册或真机探活替代。

## 4. P3 裁剪调用清单

原生契约第 2498–2559、11066–11089 行为依据。C 导出没有 TypeLib `signature_status`，统一记“未解码（B 类）”，不虚称 `decoded`；COM Clip 项**全部 `partial`**。这些行均为证据，不进入当前自动调用白名单。

| DLL / 接口 | 方法/导出 | ordinal/vtable_offset_raw | 参数 | 返回 | signature_status | B 类门禁要求 |
|---|---|---:|---|---|---|---|
| `w60anly.dll` | `_ClipPnt` | ordinal 7 | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未解码（B 类） | 第 7 章反汇编/结构/隔离探活；确认前不调用 |
| `w60anly.dll` | `_ClipLin` | ordinal 8 | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未解码（B 类） | 第 7 章反汇编/结构/隔离探活；确认前不调用 |
| `w60anly.dll` | `_ClipReg` | ordinal 9 | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未解码（B 类） | 第 7 章反汇编/结构/隔离探活；确认前不调用 |
| `w60anly.dll` | `_ClipRegGraph` | ordinal 10 | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未解码（B 类） | 第 7 章反汇编/结构/隔离探活；确认前不调用 |
| `vbW60Anly.dll` | `bClipPnt` | ordinal 115 | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未解码（B 类） | 第 7 章反汇编/结构/隔离探活；确认前不调用 |
| `vbW60Anly.dll` | `bClipLin` | ordinal 116 | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未解码（B 类） | 第 7 章反汇编/结构/隔离探活；确认前不调用 |
| `vbW60Anly.dll` | `bClipReg` | ordinal 117 | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未解码（B 类） | 第 7 章反汇编/结构/隔离探活；确认前不调用 |
| `vbW60Anly.dll` | `bGetAnalyFuzzyRad` | ordinal 108 | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未解码（B 类） | 第 7 章反汇编/结构/隔离探活；确认前不调用 |
| `vbW60Anly.dll` | `bSetAnalyFuzzyRad` | ordinal 107 | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | 未解码（B 类） | 第 7 章反汇编/结构/隔离探活；确认前不调用 |
| `MapGisBasCom1.dll::IAnalysis` | `ClipPnt` | vtable 48 | `ai0: VT_2232 [in]`; `ai1: VT_1864 [in]`; `ai2: VT_1864 [in]`; `radiu: R8 [in]`; `clipop: VT_2320 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | `partial` | 先 TypeLib 重新解码 VT 引用，完整签名/结构证据后再评估；当前不调用 |
| `MapGisBasCom1.dll::IAnalysis` | `ClipLin` | vtable 52 | `ai0: VT_2232 [in]`; `ai1: VT_2232 [in]`; `ai2: VT_2232 [in]`; `radiu: R8 [in]`; `clipop: VT_2320 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | `partial` | 先 TypeLib 重新解码 VT 引用，完整签名/结构证据后再评估；当前不调用 |
| `MapGisBasCom1.dll::IAnalysis` | `ClipReg` | vtable 56 | `ai0: VT_2232 [in]`; `ai1: VT_2016 [in]`; `ai2: VT_2016 [in]`; `radiu: R8 [in]`; `clipop: VT_2320 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | `partial` | 先 TypeLib 重新解码 VT 引用，完整签名/结构证据后再评估；当前不调用 |
| `MapGisBasCom1.dll::IAnalysis` | `ClipRegGraph` | vtable 60 | `ai0: VT_2232 [in]`; `ai1: VT_2016 [in]`; `ai2: VT_2016 [in]`; `radiu: R8 [in]`; `clipop: VT_2320 [in]`; `rtl: BOOL [out,retval]` | `HRESULT` | `partial` | 先 TypeLib 重新解码 VT 引用，完整签名/结构证据后再评估；当前不调用 |
`bGetAnalyFuzzyRad`=108 是容差读取、`bSetAnalyFuzzyRad`=107 是容差设置，不是裁剪入口；二者也须先解码。禁止用 `bInputAnlyRad` 或 `_InputAnlyRad` 弹出交互框设置容差。窗口 JSON 是数据定义，不证明 ABI 接收四个 double、矩形结构或工作区参数；不得从名称推参。

## 5. P3 出图（EPS）调用清单

### 5.1 `winout60.dll` A 类反修饰成员

下表逐字保留账本符号及完整签名，不补造参数名。构造的 `char *` 必须显式提供派生 staging 路径并执行编码/长度核验；对象大小、继承关系与 `D_DOT`/`D_RECT` 布局另证。析构也列入以保证资源闭环。

**实际所属类核对**：`InitDriver`=74/75、`EndDriver`=69/70 的导出分别属于 `HDCurvePostScriptDriver` / `HDSepPostScriptDriver`，并非四种 EPS 类各自导出；只有验证实际对象继承/虚表关系后才能评估复用，不得伪造 `HDEPSDriver::InitDriver` 等符号。`_MoveTo`/`_LineTo` 的四个 ordinal 是两个类的重载，不是四种驱动各一个；`_Line` 同理。`HDHYEPSDriver` / `HDSepHYEPSDriver` 的独立项为构造、析构和 `writestring`，其余不能凭类名补出。

| 方法/导出（原始符号） | 参数/返回值（完整反修饰签名） | ordinal | signature_status |
|---|---|---:|---|
| `??0HDEPSDriver&#64;&#64;QAE@PAD@Z` | `public: __thiscall HDEPSDriver::HDEPSDriver(char *)` | 4 | A 类（undname） |
| `??0HDHYEPSDriver&#64;&#64;QAE@PAD@Z` | `public: __thiscall HDHYEPSDriver::HDHYEPSDriver(char *)` | 10 | A 类（undname） |
| `??0HDSepEPSDriver&#64;&#64;QAE@PAD@Z` | `public: __thiscall HDSepEPSDriver::HDSepEPSDriver(char *)` | 16 | A 类（undname） |
| `??0HDSepHYEPSDriver&#64;&#64;QAE@PAD@Z` | `public: __thiscall HDSepHYEPSDriver::HDSepHYEPSDriver(char *)` | 20 | A 类（undname） |
| `??1HDEPSDriver&#64;&#64;UAE@XZ` | `public: virtual __thiscall HDEPSDriver::~HDEPSDriver(void)` | 26 | A 类（undname） |
| `??1HDHYEPSDriver&#64;&#64;UAE@XZ` | `public: virtual __thiscall HDHYEPSDriver::~HDHYEPSDriver(void)` | 29 | A 类（undname） |
| `??1HDSepEPSDriver&#64;&#64;UAE@XZ` | `public: virtual __thiscall HDSepEPSDriver::~HDSepEPSDriver(void)` | 32 | A 类（undname） |
| `??1HDSepHYEPSDriver&#64;&#64;UAE@XZ` | `public: virtual __thiscall HDSepHYEPSDriver::~HDSepHYEPSDriver(void)` | 34 | A 类（undname） |
| `?BeginLayer@HDEPSDriver&#64;&#64;UAEXXZ` | `public: virtual void __thiscall HDEPSDriver::BeginLayer(void)` | 64 | A 类（undname） |
| `?BeginLayer@HDSepEPSDriver&#64;&#64;UAEXXZ` | `public: virtual void __thiscall HDSepEPSDriver::BeginLayer(void)` | 65 | A 类（undname） |
| `?EndDriver@HDCurvePostScriptDriver&#64;&#64;UAEFXZ` | `public: virtual short __thiscall HDCurvePostScriptDriver::EndDriver(void)` | 69 | A 类（undname） |
| `?EndDriver@HDSepPostScriptDriver&#64;&#64;UAEFXZ` | `public: virtual short __thiscall HDSepPostScriptDriver::EndDriver(void)` | 70 | A 类（undname） |
| `?EndLayer@HDEPSDriver&#64;&#64;UAEXXZ` | `public: virtual void __thiscall HDEPSDriver::EndLayer(void)` | 71 | A 类（undname） |
| `?EndLayer@HDSepEPSDriver&#64;&#64;UAEXXZ` | `public: virtual void __thiscall HDSepEPSDriver::EndLayer(void)` | 72 | A 类（undname） |
| `?InitDriver@HDCurvePostScriptDriver&#64;&#64;UAEFXZ` | `public: virtual short __thiscall HDCurvePostScriptDriver::InitDriver(void)` | 74 | A 类（undname） |
| `?InitDriver@HDSepPostScriptDriver&#64;&#64;UAEFXZ` | `public: virtual short __thiscall HDSepPostScriptDriver::InitDriver(void)` | 75 | A 类（undname） |
| `?_Arc@HDEPSDriver&#64;&#64;UAEXNNN@Z` | `public: virtual void __thiscall HDEPSDriver::_Arc(double,double,double)` | 87 | A 类（undname） |
| `?_Arc@HDSepEPSDriver&#64;&#64;UAEXNNN@Z` | `public: virtual void __thiscall HDSepEPSDriver::_Arc(double,double,double)` | 89 | A 类（undname） |
| `?_Circle@HDEPSDriver&#64;&#64;UAEXN@Z` | `public: virtual void __thiscall HDEPSDriver::_Circle(double)` | 91 | A 类（undname） |
| `?_Circle@HDSepEPSDriver&#64;&#64;UAEXN@Z` | `public: virtual void __thiscall HDSepEPSDriver::_Circle(double)` | 93 | A 类（undname） |
| `?_CircleFill@HDEPSDriver&#64;&#64;UAEXN@Z` | `public: virtual void __thiscall HDEPSDriver::_CircleFill(double)` | 95 | A 类（undname） |
| `?_CircleFill@HDSepEPSDriver&#64;&#64;UAEXN@Z` | `public: virtual void __thiscall HDSepEPSDriver::_CircleFill(double)` | 97 | A 类（undname） |
| `?_Line@HDEPSDriver&#64;&#64;UAEXNNNNJ@Z` | `public: virtual void __thiscall HDEPSDriver::_Line(double,double,double,double,long)` | 136 | A 类（undname） |
| `?_Line@HDEPSDriver&#64;&#64;UAEXUD_DOT&#64;&#64;0@Z` | `public: virtual void __thiscall HDEPSDriver::_Line(struct D_DOT,struct D_DOT)` | 137 | A 类（undname） |
| `?_Line@HDSepEPSDriver&#64;&#64;UAEXNNNNJ@Z` | `public: virtual void __thiscall HDSepEPSDriver::_Line(double,double,double,double,long)` | 138 | A 类（undname） |
| `?_Line@HDSepEPSDriver&#64;&#64;UAEXUD_DOT&#64;&#64;0@Z` | `public: virtual void __thiscall HDSepEPSDriver::_Line(struct D_DOT,struct D_DOT)` | 139 | A 类（undname） |
| `?_LineTo@HDEPSDriver&#64;&#64;UAEXNN@Z` | `public: virtual void __thiscall HDEPSDriver::_LineTo(double,double)` | 142 | A 类（undname） |
| `?_LineTo@HDEPSDriver&#64;&#64;UAEXUD_DOT&#64;&#64;@Z` | `public: virtual void __thiscall HDEPSDriver::_LineTo(struct D_DOT)` | 143 | A 类（undname） |
| `?_LineTo@HDSepEPSDriver&#64;&#64;UAEXNN@Z` | `public: virtual void __thiscall HDSepEPSDriver::_LineTo(double,double)` | 144 | A 类（undname） |
| `?_LineTo@HDSepEPSDriver&#64;&#64;UAEXUD_DOT&#64;&#64;@Z` | `public: virtual void __thiscall HDSepEPSDriver::_LineTo(struct D_DOT)` | 145 | A 类（undname） |
| `?_MoveTo@HDEPSDriver&#64;&#64;UAEXNN@Z` | `public: virtual void __thiscall HDEPSDriver::_MoveTo(double,double)` | 148 | A 类（undname） |
| `?_MoveTo@HDEPSDriver&#64;&#64;UAEXUD_DOT&#64;&#64;@Z` | `public: virtual void __thiscall HDEPSDriver::_MoveTo(struct D_DOT)` | 149 | A 类（undname） |
| `?_MoveTo@HDSepEPSDriver&#64;&#64;UAEXNN@Z` | `public: virtual void __thiscall HDSepEPSDriver::_MoveTo(double,double)` | 150 | A 类（undname） |
| `?_MoveTo@HDSepEPSDriver&#64;&#64;UAEXUD_DOT&#64;&#64;@Z` | `public: virtual void __thiscall HDSepEPSDriver::_MoveTo(struct D_DOT)` | 151 | A 类（undname） |
| `?_PolyGon@HDEPSDriver&#64;&#64;UAEXPAUD_DOT&#64;&#64;PAJH@Z` | `public: virtual void __thiscall HDEPSDriver::_PolyGon(struct D_DOT *,long *,int)` | 153 | A 类（undname） |
| `?_PolyGon@HDSepEPSDriver&#64;&#64;UAEXPAUD_DOT&#64;&#64;PAJH@Z` | `public: virtual void __thiscall HDSepEPSDriver::_PolyGon(struct D_DOT *,long *,int)` | 155 | A 类（undname） |
| `?_PolyLine@HDEPSDriver&#64;&#64;UAEXPAUD_DOT&#64;&#64;PAJH@Z` | `public: virtual void __thiscall HDEPSDriver::_PolyLine(struct D_DOT *,long *,int)` | 157 | A 类（undname） |
| `?_PolyLine@HDSepEPSDriver&#64;&#64;UAEXPAUD_DOT&#64;&#64;PAJH@Z` | `public: virtual void __thiscall HDSepEPSDriver::_PolyLine(struct D_DOT *,long *,int)` | 158 | A 类（undname） |
| `?get_PageNum@HDSepEPSDriver&#64;&#64;UAEHXZ` | `public: virtual int __thiscall HDSepEPSDriver::get_PageNum(void)` | 171 | A 类（undname） |
| `?save_page@HDSepEPSDriver&#64;&#64;UAEXXZ` | `public: virtual void __thiscall HDSepEPSDriver::save_page(void)` | 184 | A 类（undname） |
| `?set_page@HDSepEPSDriver&#64;&#64;UAEXH@Z` | `public: virtual void __thiscall HDSepEPSDriver::set_page(int)` | 188 | A 类（undname） |
| `?set_range@HDEPSDriver&#64;&#64;UAEXUD_RECT&#64;&#64;@Z` | `public: virtual void __thiscall HDEPSDriver::set_range(struct D_RECT)` | 192 | A 类（undname） |
| `?set_range@HDSepEPSDriver&#64;&#64;UAEXUD_RECT&#64;&#64;@Z` | `public: virtual void __thiscall HDSepEPSDriver::set_range(struct D_RECT)` | 194 | A 类（undname） |
| `?writestring@HDHYEPSDriver&#64;&#64;UAEXNNNNPADFFNND@Z` | `public: virtual void __thiscall HDHYEPSDriver::writestring(double,double,double,double,char *,short,short,double,double,char)` | 200 | A 类（undname） |
| `?writestring@HDSepHYEPSDriver&#64;&#64;UAEXNNNNPADFFNND@Z` | `public: virtual void __thiscall HDSepHYEPSDriver::writestring(double,double,double,double,char *,short,short,double,double,char)` | 203 | A 类（undname） |

`set_page`=188、`save_page`=184、`get_PageNum`=171 只按账本绑定 `HDSepEPSDriver`；页码不是图层数。`set_range`=192/194 的完整签名仍不证明 `D_RECT` 字段布局。`BeginLayer`/`EndLayer` 的配对日志与 EPS 层标记联合验证图层，不能只查页数。`writestring` 的文字显式 GB18030，定长/字体语义按真机证据，不用猜测值。

### 5.2 `prnout60.dll` 栅格打印证据

下表按账本 ordinal 22–49 抄录 `RastMapPrint` / `ImagePrintOut` 关键项（另列构造/析构）；不是 P3 EPS 文件输出必经步骤，禁止借打印链调用实体设备。`protected` 保留为证据，不当公开 API 绕过访问/生命周期；`void` 返回不是成功码。

| 方法/导出（原始符号） | 参数/返回值（完整反修饰签名） | ordinal | signature_status |
|---|---|---:|---|
| `??0ImagePrintOut&#64;&#64;QAE@PAD@Z` | `public: __thiscall ImagePrintOut::ImagePrintOut(char *)` | 5 | A 类（undname） |
| `??0RastMapPrint&#64;&#64;QAE@PADHH@Z` | `public: __thiscall RastMapPrint::RastMapPrint(char *,int,int)` | 9 | A 类（undname） |
| `??1ImagePrintOut&#64;&#64;UAE@XZ` | `public: virtual __thiscall ImagePrintOut::~ImagePrintOut(void)` | 11 | A 类（undname） |
| `??1RastMapPrint&#64;&#64;UAE@XZ` | `public: virtual __thiscall RastMapPrint::~RastMapPrint(void)` | 13 | A 类（undname） |
| `?EndPrintPage@ImagePrintOut&#64;&#64;IAEXXZ` | `protected: void __thiscall ImagePrintOut::EndPrintPage(void)` | 22 | A 类（undname） |
| `?EndPrintPage@RastMapPrint&#64;&#64;QAEXXZ` | `public: void __thiscall RastMapPrint::EndPrintPage(void)` | 23 | A 类（undname） |
| `?EndPrinter@ImagePrintOut&#64;&#64;IAEXXZ` | `protected: void __thiscall ImagePrintOut::EndPrinter(void)` | 24 | A 类（undname） |
| `?EndPrinter@RastMapPrint&#64;&#64;QAEXXZ` | `public: void __thiscall RastMapPrint::EndPrinter(void)` | 25 | A 类（undname） |
| `?InitPrinter@ImagePrintOut&#64;&#64;IAEXHNN@Z` | `protected: void __thiscall ImagePrintOut::InitPrinter(int,double,double)` | 27 | A 类（undname） |
| `?InitPrinter@RastMapPrint&#64;&#64;QAEXHNN@Z` | `public: void __thiscall RastMapPrint::InitPrinter(int,double,double)` | 28 | A 类（undname） |
| `?OutEndPage@ImagePrintOut&#64;&#64;IAEXXZ` | `protected: void __thiscall ImagePrintOut::OutEndPage(void)` | 29 | A 类（undname） |
| `?OutEndPage@RastMapPrint&#64;&#64;QAEXXZ` | `public: void __thiscall RastMapPrint::OutEndPage(void)` | 30 | A 类（undname） |
| `?PrintImage@ImagePrintOut&#64;&#64;QAEFXZ` | `public: short __thiscall ImagePrintOut::PrintImage(void)` | 31 | A 类（undname） |
| `?PrintOut@RastMapPrint&#64;&#64;QAEXXZ` | `public: void __thiscall RastMapPrint::PrintOut(void)` | 32 | A 类（undname） |
| `?SetEpsonRastCommand@RastMapPrint&#64;&#64;QAEXFFJJ@Z` | `public: void __thiscall RastMapPrint::SetEpsonRastCommand(short,short,long,long)` | 33 | A 类（undname） |
| `?SetPage@ImagePrintOut&#64;&#64;IAEXJJH@Z` | `protected: void __thiscall ImagePrintOut::SetPage(long,long,int)` | 34 | A 类（undname） |
| `?SetPage@RastMapPrint&#64;&#64;QAEXJJH@Z` | `public: void __thiscall RastMapPrint::SetPage(long,long,int)` | 35 | A 类（undname） |
| `?StartPrintPage@ImagePrintOut&#64;&#64;IAEHH@Z` | `protected: int __thiscall ImagePrintOut::StartPrintPage(int)` | 36 | A 类（undname） |
| `?StartPrintPage@RastMapPrint&#64;&#64;QAEHH@Z` | `public: int __thiscall RastMapPrint::StartPrintPage(int)` | 37 | A 类（undname） |
| `?compressout@ImagePrintOut&#64;&#64;IAEXPAEHF@Z` | `protected: void __thiscall ImagePrintOut::compressout(unsigned char *,int,short)` | 38 | A 类（undname） |
| `?compressout@RastMapPrint&#64;&#64;QAEXPADHF@Z` | `public: void __thiscall RastMapPrint::compressout(char *,int,short)` | 39 | A 类（undname） |
| `?send_out@ImagePrintOut&#64;&#64;IAEXPAD@Z` | `protected: void __thiscall ImagePrintOut::send_out(char *)` | 41 | A 类（undname） |
| `?send_out@ImagePrintOut&#64;&#64;IAEXPADJ@Z` | `protected: void __thiscall ImagePrintOut::send_out(char *,long)` | 42 | A 类（undname） |
| `?send_out@RastMapPrint&#64;&#64;QAEXPAD@Z` | `public: void __thiscall RastMapPrint::send_out(char *)` | 43 | A 类（undname） |
| `?send_out@RastMapPrint&#64;&#64;QAEXPADJ@Z` | `public: void __thiscall RastMapPrint::send_out(char *,long)` | 44 | A 类（undname） |
| `?uncompressout@ImagePrintOut&#64;&#64;IAEXPAEHF@Z` | `protected: void __thiscall ImagePrintOut::uncompressout(unsigned char *,int,short)` | 46 | A 类（undname） |
| `?uncompressout@RastMapPrint&#64;&#64;QAEXPADHF@Z` | `public: void __thiscall RastMapPrint::uncompressout(char *,int,short)` | 47 | A 类（undname） |
| `?writeprintdata@ImagePrintOut&#64;&#64;IAEFPADH@Z` | `protected: short __thiscall ImagePrintOut::writeprintdata(char *,int)` | 48 | A 类（undname） |
| `?writeprintdata@RastMapPrint&#64;&#64;QAEFPADH@Z` | `public: short __thiscall RastMapPrint::writeprintdata(char *,int)` | 49 | A 类（undname） |

| DLL | 导出 | ordinal | 参数/返回值 | signature_status |
|---|---|---:|---|---|
| `prnout60.dll` | `_PRNRastPrintOut` | 1 | 未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定） | B 类，未解码，仅记录 |

**交互/设备黑名单**：`winout60.dll` 的 `?EditRastDevice&#64;&#64;YGHXZ` (68，`int __stdcall EditRastDevice(void)`)、`?PrintImageFile&#64;&#64;YGXPAD@Z` (82，`void __stdcall PrintImageFile(char *)`)、`?PrintRastFile&#64;&#64;YGXPAD@Z` (83，`void __stdcall PrintRastFile(char *)`) 均不进入无头自动链；即使 A 类签名明确，也不获准执行。

### 5.3 `fram60.dll` B 类 ordinal-only

37 个 `[NONAME]` 实际 ordinal：2、3、4、5、6、7、8、9、10、11、12、13、14、15、16、17、18、19、20、21、22、30、32、35、36、37、38、39、40、41、42、43、45、46、50、51、55。全部 B 类；参数/返回值 `未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定）`。需先 `dumpbin /disasm` 确认栈帧字节数与调用约定，禁止凭名称猜参数，不用 ordinal 猜测图框功能。

## 6. 弹窗风险与 `#32770` 看门狗覆盖矩阵

| 阶段 | 风险场景 | 禁止项 | 后台替代与看门狗处置 |
|---|---|---|---|
| 投影参数设置 | 参数编辑框、CRS/椭球选择框 | `IEllipPara::EditInProjByDlg`、`IEllipPara::EditOutProjByDlg`；其余 unsupported 编辑方法亦不可用 | 仅对白名单 R8 访问器显式传参/读回；CRS 无信息就记录 null，不弹框询问；#32770 全程监视 |
| 投影变换执行 | 非法参数、授权/SLIB 错误消息 | `IMapGis::DispErrorMsg`、任何未知交互入口 | 先做参数/授权/SLIB 验证，使用已确认执行 ABI；捕获弹窗中止并 `ERR_MODAL_DIALOG_BLOCKED` |
| 裁剪执行 | 容差输入、文件/图形选择、错误提示 | `_InputAnlyRad`、`bInputAnlyRad`、`IMapGis::InputFileName`、`InputGraphFile`、`SelDirectory` | 窗口与容差来自请求/夹具；仅解码后非交互链可执行；看门狗捕获即关窗、失败、隔离 |
| EPS 出图初始化 | 打印机/设备编辑、系统图库缺失 | `?EditRastDevice&#64;&#64;YGHXZ`、`PrintImageFile`、`PrintRastFile`、黑名单选择器 | 显式 staging 文件目标，禁止设备对话框；先核验 Subgraph.lib；捕获即失败，不转 GUI |
| 出图写盘 | 文件另存、覆盖确认、磁盘错误、字体选择 | 文件对话框、`SelectFontType`、带 `RunTimeDialog` 的输出链 | 同目录隐藏 staging，GB18030 路径与文字，受控错误码；#32770 失败回滚，不发布半成品 |
| 关闭释放 | 保存确认、清理异常窗口、对象泄漏 | 交互保存/关闭、无界等待 | 显式关闭工作区/Detach/驱动析构；看门狗持续到释放完成；超时终止隔离宿主，清 staging |

每次捕获保存标题/PID/时间、WM_CLOSE 及宿主终态日志，返回 `ERR_MODAL_DIALOG_BLOCKED`；关窗不是成功。明确禁用 `IMapGis::InputFileName`、`InputGraphFile`、`SelDirectory`、`DispErrorMsg`、`EditPntParam`/`EditLinParam`/`EditRegParam`、`SelectColor`/`SelectSubGraph`/`SelectPattern`/`SelectLineType`/`SelectFontType`。

以下原样抄录原生契约第 76–91 行的黑名单全表（名称匹配范围同样适用）：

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

补充沿用 P2：`MapPublish::*` 及带 `RunTimeDialog` 的 `Output(class KernelDriver *,class RunTimeDialog *)`（包括 `BaseItem`/`LinItem`/`MapNetItem`/`PntItem`/`RegItem`/`msiImageItem`、`MapProject::sOutputPrj`）不进入无头链。授权或 decoded 不豁免黑名单。

## 7. B 类签名确认规范

以下原样抄录原生接口契约第 7 节定义及探测顺序：

- **A 类**：`undname` 成功的 C++ 成员逐字保留调用约定、返回值和完整参数；TypeLib `signature_status == "decoded"` 方法保留接口/方法、完整参数名及类型/方向 flag、返回类型、vtable offset 和状态。签名确定不等于内存布局、授权、安全性或语义确定。
- **B 类**：无原型的具名 C 导出须列 DLL、符号、ordinal，参数/返回值明确写 `未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定）`。`[NONAME]` 仅为 ordinal-only；partial/unsupported 必须显式保留状态，不可按完整原型调用。
- 探测顺序：dumpbin/disasm 确认调用约定与栈帧；另证结构布局；在授权就绪的 32 位隔离宿主对 `temp/` 副本最小探活；记录返回码、栈平衡及文件差异。严禁对原样本探测。

具体取证步骤（不在本次执行原生探活）：

1. `dumpbin /exports` 定位 DLL、符号/ordinal 及 RVA，记录 DLL SHA-256、工具版本、原始导出与映像基址，区分转发入口。
2. `dumpbin /disasm` 核对真实函数入口及各返回分支，检查 `ret N` 栈平衡、调用约定和 `ebp+8` 等栈参访问；同时核对调用点、寄存器参数/this、栈清理责任，不把一个 `ret N` 当完整参数语义。
3. 追跳板/间接跳转到真实实现，另证结构大小/对齐/字段及指针所有权；COM partial/unsupported 先重解 TypeLib 引用类型，不把 VT 编号当裸指针布局。
4. 仅在授权就绪、SLIB 设置与读回正确且 #32770 受控的 x86 隔离宿主，对 `temp/` 副本最小探活；保存请求、返回码、栈哨兵前后值、栈平衡、文件前后哈希/差异与关闭释放日志。
5. 发现栈不平衡或证据不足即标记不可用，不反复试参。证据条目不进入自动成败；未来完成确认后重新评估白名单，不将当前 B 类或 unsupported 偷放入用例链。

## 8. 双引擎分工

- V1 纯 Python 保留 `inspect_layer` / `query_features` / `get_crs` / `export_standard` / `reproject_layer`（标准格式）/ `update_attributes` / `append_features` / `delete_features` / `topology_check` / `topology_build_regions(preview_only)`；`diagnose` 同样保持兼容。默认 `MAPGIS_BACKEND=local`，无 MapGIS/加密狗/COM 依赖。
- P3 真机规划负责 `.wt/.wl/.wp` 原生投影变换、原生裁剪、EPS 出图；显式原生动作经回环路由，不由控制面加载 DLL，不以 V1 标准格式重投影或 Shapely intersection 冒充原生结果。
- V1 输出作 P3 结果独立读回校验：`pymapgis.Reader(..., make_valid=False)` 读取新发布副本的要素数、total_bounds、字段/属性和 Shapely is_valid；不得由 SDK 自报数量替代。Python 理论变换或裁剪交集只是独立参考，不是 SDK 执行实现。

## 9. P3 夹具清单

全部样本由 `shutil.copy2` 复制，经同目录隐藏 staging + `os.replace` 发布；只读采样关闭 Reader 自动修复。所有数值来自 UTF-8 `manifest.json`，CRS 缺失记 `None`（JSON null），不推定 EPSG、投影名称或坐标单位。

### 9.1 四个矢量副本

| 文件 | 字节 | SHA-256 | 要素数 | bounds [xmin,ymin,xmax,ymax] | CRS | P3 角色 |
|---|---:|---|---:|---|---|---|
| `02_PM.WL` | 15834 | `3e65da80c6721b7e27838bcf8f045669811804fe91cda3d45c283ed347006311` | 34 | `[6099.62121, 40300.68493, 6666.23834, 41722.5977]` | `None` | 平面坐标投影变换主样本 |
| `06_ZK.WL` | 48220 | `21edbf24ad36bedf65afb2ade930c680f83dada510582da384f8cd5f7273f36a` | 55 | `[5950.70705, 40912.29562, 6736.17045, 41726.8363]` | `None` | 干净闭合基线，裁剪/出图主样本 |
| `04_TC.WL` | 31206 | `aeb359ad06361fc8838ca44d60d94d60259badedff318130657369dc41ff7db3` | 32 | `[5680.0167, 40844.06528, 6766.07088, 41494.36194]` | `None` | 裁剪边界穿越样本 |
| `01_图列.WT` | 17256 | `1ce4f6557a59ef6769c29ce92aa3ef21305f2c8944e6aed7733a72edc1f24a70` | 113 | `[73.47406189348646, 113.429620589902, 636.1028742719417, 695.6355948771194]` | `None` | 点图层裁剪与注记出图 |
`source_path`、`fixture_path`、`columns`、复制前/后源哈希及 `sha256_match=true` 全量记录见 manifest；`SHA256SUMS.txt` 仅列上述四副本。

### 9.2 三个裁剪窗口

| 名称 | 目标样本 | rect [xmin,ymin,xmax,ymax] | 推导方式 |
|---|---|---|---|
| `inner_zk` | `06_ZK.WL` | `[6147.0729, 41115.93079, 6539.8045999999995, 41523.20113]` | 由实测 bounds 计算宽 w=xmax-xmin、高 h=ymax-ymin；四边各内缩 25%，rect=[xmin+0.25w,ymin+0.25h,xmax-0.25w,ymax-0.25h]。 |
| `cross_tc` | `04_TC.WL` | `[5408.503154999999, 41006.63944500001, 5951.530245, 41331.787775000004]` | 由实测 bounds 求中心 (cx,cy) 与宽 w、高 h；窗口中心向左偏移 0.5w，半宽 0.25w、半高 0.25h，rect=[cx-0.75w,cy-0.25h,cx-0.25w,cy+0.25h]，跨越源 xmin 左边界。 |
| `inner_pm` | `02_PM.WL` | `[6241.2754925, 40656.1631225, 6524.5840575, 41367.1195075]` | 由实测 bounds 计算宽 w=xmax-xmin、高 h=ymax-ymin；四边各内缩 25%，rect=[xmin+0.25w,ymin+0.25h,xmax-0.25w,ymax-0.25h]。 |
### 9.3 投影变换只读采样

`02_PM.WL`：首要素 index `0`，几何 `LineString`；首坐标 `[6666.23834, 41722.5977]`，末坐标 `[6653.76736, 41677.53984]`，完整 36 个坐标逐点保存在 manifest 的 `projection_baseline.first_feature_geometry.coordinates`，未手写/拟造。total_bounds=`[6099.62121, 40300.68493, 6666.23834, 41722.5977]`，要素数 34；Shapely `is_valid` 实测有效 34、无效 0、null 0、empty 0，Reader `make_valid=False`。CRS=`None`。

EPS 只是规划字段：`export_targets.format="eps"`，命名模板 `{sample_stem}_{clip_window}_{driver}_{run_id}.eps`；本次没有 EPS 产物或投影/裁剪结果。

## 10. P3 端到端验收用例矩阵（P3-01 ~ P3-07）

通用约束：输入一律由本章指定基准另复制到 `tmp_path`，不以基准文件作写入目标；真机模式 `MAPGIS_BACKEND=hybrid`，显式原生路由，以第 1 章终态判定。若异步，先留请求/job_id，再轮询到终态后断言；保存参数读写值、执行调用轨迹、前后哈希、坐标/属性读回 JSON、宿主清理和看门狗证据。第 3–5 章中 B 类/partial/unsupported 仅记证据，不进入自动判定；下表是未来已确认白名单执行链的目标，不隐含授权任何未知方法。

| 用例 | 输入及模式/参数 | 预期输出与读回断言 |
|---|---|---|
| P3-01 投影变换正向 | `02_PM.WL` 的 tmp_path 副本；hybrid 原生。经 `IMap_Para` decoded 访问器设置并读回合法投影数值，经 `ITran_Par` decoded 访问器设置平移/旋转/缩放；执行已确认的原生投影入口（本账本未提供完整可执行链，不编造函数名）。分步验证：恒等基准→仅平移→仅旋转→仅缩放→经确认次序的组合。CRS 由经核实的请求显式给定，不从 null 猜测 | 原生 `.wl` 原子发布，V1 Reader 关闭自动修复重新打开：逐要素逐顶点对照理论值；记录首要素全坐标及 total_bounds 前后值、数量变化（本用例应仍 34）、有效/无效数（仍 34/0）、字段/属性不变。仅平移 bounds 各端同向增减；旋转/缩放后 bounds 按所有理论顶点重新求 min/max，不能武断要求四边同向。精度见本章下文。失败时原输入副本与已有目标 SHA-256 不变，无半成品。 |
| P3-02 投影变换负向 | `02_PM.WL` 的独立 tmp_path 副本；hybrid 原生，分别超范围经纬度（角度单位已明确时 lon=181 或 lat=91）、`lon1 == lon2`（限定会退化的相应投影）、`rate=0` / 零缩放比例；逐组隔离执行 | 前置验证或已确认执行链返回明确错误码（参数拒绝使用既有 `ERR_INVALID_ARGUMENT`，原生失败按实装错误映射记录）；不能只靠弹窗或空成功。无新发布/半成品、原件和派生输入/已有目标哈希不变、零 staging，Reader 重开输入一致，宿主关闭；不通过 unsupported 类型设置器制造负例。 |
| P3-03 裁剪正向 | `06_ZK.WL`→`inner_zk`、`04_TC.WL`→`cross_tc`、`02_PM.WL`→`inner_pm` 三组独立 tmp_path 副本；hybrid 已确认原生矩形保内裁剪；补充 `01_图列.WT` 派生副本点裁剪，窗口按其 bounds 同样内缩计算并记录请求，不冒用另一坐标系窗口 | 三组成功结果要素数 ≤ 源且 >0（按源记录 ID 保持一对多片段为同一多部件要素；如 SDK 拆条，另记片段数并聚合回源 ID 再检验此计数），Reader 独立读回。内部窗口 total_bounds 在 rect 内；跨界不要求结果覆盖窗外空白/等于窗口 bounds，所有输出顶点/几何必须落在“源几何 ∩ cross_tc”内且无窗外残留。字段集合与源一致；逐源 ID 对应属性值完整不丢失，多片段均继承同一源属性；新增内部追踪映射放证据 sidecar，不篡改属性字段。对照独立 intersection 参考和源 ID 映射，不能仅比较集合总数。 |
| P3-04 裁剪负向与边界 | 三个线样本各自 tmp_path 副本；hybrid 原生。由各实测 bounds 推导：完全外部 rect=[xmax+w,ymin,xmax+2w,ymax]；退化宽=0、高=0 分别一组；超范围 rect=[xmin-w,ymin-h,xmax+w,ymax+h] | 完全外部返回明确 0 要素或明确错误，不能发布不可读空壳冒充成功；若支持空图层，须 Reader 可重开确认确为 0、schema 保留，明确记录空结果。退化窗口明确拒绝或明确 0，不挂死。全包含窗口成功应保持源几何/属性/要素数（或清晰错误，不得误报成功）；部分超界按实际交集验证，不强求窗口等于数据 bounds。失败哈希不变、无残留，独立 Reader 验证。 |
| P3-05 EPS 出图 | `06_ZK.WL` 的 tmp_path 副本，按 `inner_zk` 原生裁剪后使用第 5 章验证后的 EPS 文件驱动链，hybrid；显式 staging 目标和页/范围参数，不接实体打印设备；`01_图列.WT` 可作独立注记出图补充，不与不同坐标尺度样本强行合层 | 产物非零、头部 `%!PS-Adobe` 合法（文本 EPS），`%%BoundingBox`/`%%HiResBoundingBox` 或等价页尺寸字段可读且正值；输入一个裁剪图层，对应 BeginLayer/EndLayer 成对计数和 EPS 层标记均为 1（页数不代替图层数）。验收判定为「EPS 能被标准 PostScript 渲染器（如 Ghostscript）无错解析」；无 GUI 批渲染 PNG，留 EPS/PNG 哈希、渲染器版本/命令/退出码/stdout/stderr，人工确认尺寸/图层并签记。GUI 不接自动化门禁；渲染错误必须判失败，不以仅头合法代替解析。 |
| P3-06 原子发布与异常回滚 | tmp_path 工作输入、同目录隐藏 staging、已有目标；hybrid 原生，分别注入目标只读、写失败、中途异常，记录注入点/命中证据并逐次复原权限 | 失败明确错误；已有目标 SHA-256 不变，输入和原件不变；没有目标时不产生半成品。零 `.tmp`/隐藏 staging 残留，Reader 可重开输入，日志/宿主终态证明工作区关闭/Detach、驱动释放；有界超时终止隔离宿主，不能只说“已尝试清理”。 |
| P3-07 P3 失败时 V1 全量不受影响 | 同样的 tmp_path 派生副本；`MAPGIS_BACKEND=local` 下第 8 章 V1 全部工具先留基线；隔离注入 P3 真机失败后重跑，每次写工具使用相同初始副本；未来执行全量 pytest | V1 全部工具零回退；标准格式重投影、查询/导出、属性增改删、拓扑检查/preview_only 的规范化结果与注入前一致（仅剔除时间/job_id 等非业务值），环境/文件无污染；软删除 active_flag=0（区拓扑表清零），preview_only 不写真实 `.wp`。全量 `pytest` 0 failed 是未来要求，本次未跑、不宣称已绿。 |

### 10.1 理论变换与精度阈值

先由未来确认的 ABI/语义固定旋转单位、正方向、旋转中心、缩放系数含义及操作顺序，记录在请求证据；不能因属性名叫 `enlarge_rx` 就猜它是乘数或增量。对“以原点缩放→逆时针旋转→平移”的已确认模式，独立参考为 x'=sx·x·cosθ−sy·y·sinθ+tx、y'=sx·x·sinθ+sy·y·cosθ+ty；若真实已证语义不同，先按已证模型固定理论式，再逐顶点对照，不以拟合实际输出倒推参数。计划使用可区分的 tx=100、ty=200、正比例 sx=sy=1.001 和小角度 θ=0.001 rad（若接口用度，显式换算）；这些是未来测试参数，不是当前实测坐标或属性单位声明。

坐标量级约 10^4；逐坐标要求相对误差 `abs(actual-theory)/max(1,abs(theory)) ≤ 1e-6`，并同时要求**绝对误差 ≤ 0.01 源坐标单位**（AND，不用 `isclose` 的相加容差放宽）。0.01 来自 10^4×1e-6，是计划的量级精度上限；对约 4×10^4 的 y 轴仍使用更严的 0.01，不扩大到 0.04。接近零时相对式分母下限为 1，阈值更严；坐标单位未知，不能称米。bounds 与裁剪几何包含性也用明确记录的数值容差核对（不超过 0.01）；误差/数量/有效性逐项存 JSON。原生 CRS 变换另用已核实源/目标 CRS 的独立理论控制点，不用平面仿射公式替代真正投影。

### 10.2 EPS 无 GUI 渲染取证

完成实装后，在 `tmp_path` 将文件名按 manifest 模板固定；例如已发布 `06_ZK_inner_zk_HDEPSDriver_P3-05.eps`。EPS 头/页尺寸/层数自动检查后，执行第 11 章 Ghostscript 命令。将 PNG 与请求、EPS 哈希、stdout/stderr、退出码 0、渲染器版本关联归档。人工打开 PNG 确认像素尺寸与页尺寸/分辨率换算一致、内容非空且预期图层可见，记录操作员/时间/结论；GUI 操作不接自动门禁、缺人工签记记人工未确认，不把 GUI 可用性作为失败条件。自动 PostScript 无错解析仍是 EPS 验收判定，不能省略。

## 11. 实跑步骤、门禁指标与当前阻塞说明

当前 P3 真机链路未实装，**P3-01~P3-06 均为阻塞/未验收**，不是本次已执行失败；P3-07 的 pytest 结果为未来要求，本次不得声称全量绿。本文仅按既定要求描述用例状态，不新增门禁或替代链。B 类/partial/unsupported 仅为证据，不因其存在判白名单自动用例失败，不冒险调用它们补齐链路。

以下是 **P3 实装后** 的标准验收命令（本次不执行 pytest，不新增 tests，不编造不存在的 P3 CLI）：

```powershell
$py = 'C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe'
Set-Location 'D:\AI Playground\mapgis67-mcp'
$env:MAPGIS_BACKEND = 'local'
& $py -X utf8 -m pytest -q
$env:MAPGIS_BACKEND = 'hybrid'
& $py -X utf8 -m mapgis_mcp.server --transport http --host 127.0.0.1 --port 8000
# 另一个终端经实装的 diagnose(check_dongle=True)/WorkerHost 留授权、SLIB、看门狗证据。
# 经实装入口逐项提交第 10 章请求，保存终态/调用轨迹/独立 Reader 读回 JSON 于 tmp_path。
# 不传未实现的函数名/参数；真机操作不能由 V1 预览或标准格式重投影代替。
```

EPS 渲染单独终端执行（`$work` 为本次 tmp_path；命令使用安装后的 Ghostscript CLI，不是 Python 依赖）：

```powershell
$gs = (Get-Command gswin64c.exe -ErrorAction Stop).Source
$eps = Join-Path $work '06_ZK_inner_zk_HDEPSDriver_P3-05.eps'
$png = Join-Path $work 'P3-05.png'
& $gs --version | Out-File (Join-Path $work 'P3-05-gs-version.txt') -Encoding utf8
& $gs -dSAFER -dBATCH -dNOPAUSE -dEPSCrop -sDEVICE=pngalpha -r144 "-sOutputFile=$png" $eps 1> (Join-Path $work 'P3-05-render-stdout.txt') 2> (Join-Path $work 'P3-05-render-stderr.txt')
$renderExit = $LASTEXITCODE
$renderExit | Out-File (Join-Path $work 'P3-05-render-exit.txt') -Encoding utf8
# 断言 renderExit=0、PNG 可读；关联 EPS/PNG SHA-256 和请求，再进行人工尺寸/图层确认。
# 注入 P3 失败后恢复 local 并按 P3-07 重跑同一 V1 工具集与全量 pytest。
```

| 门禁指标 | 验证证据/达标条件 |
|---|---|
| 授权/SLIB | DogServer67 就绪；Slib 含 Subgraph.lib、GB18030 路径设置并读回一致；未授权不探活 |
| 白名单/零弹窗 | A 类/decoded 且非交互；B 类/partial/unsupported 仅记账；#32770 全链覆盖，捕获失败与隔离证据、有界超时 |
| 投影 | 要素/有效性不变，逐坐标相对 ≤1e-6 且绝对 ≤0.01 源单位，bounds 与已确认理论模式一致 |
| 裁剪 | 三组输出 >0 且按源 ID 计数 ≤源，交集/窗口包含性、字段集合和逐源 ID 属性一致，Reader 独立重开 |
| EPS | 非零、合法头、页尺寸、图层计数一致；标准 PostScript 渲染器退出码 0 且 PNG 可读并留档；人工尺寸/图层确认独立记录，不以 GUI 作自动门禁 |
| 发布/回滚 | 同目录隐藏 staging + os.replace；三类故障输入/已有目标哈希不变、零临时残留、关闭/Detach/释放日志 |
| 隔离/回归 | 原件/基准副本哈希不变、P3 失败不污染 V1；全量 pytest 0 failed（未来要求） |

本次只执行副本采样、哈希与文档自检；未运行 pytest、未新增用例。用户给定既有基线 `1 failed, 151 passed` 是任务背景，不是本次实测，也不改写成 0 failed。

## 12. V2 发行收口要点（设计层面，不改代码）

- **版本与兼容**：V1/V2 并存；当前 `pyproject.toml` 版本 `0.1.0` 只读引用，不在本次改版本。未来版本声明区分 Python 基础能力与可选原生能力，现有工具/结果字段兼容。`MAPGIS_BACKEND` 默认值保持 `local` 不回退；`hybrid` 仅显式启用，P3 真机失败不污染或降级 V1，不静默将预览当原生成功；`bridge`/`mock` 原有协议兼容。
- **打包与依赖（只读）**：Python `>=3.11`；构建 `setuptools>=69` / `setuptools.build_meta`。现有 dependencies 原样为 `mcp>=2.3,<3`、`pydantic>=2,<3`、`mapgis2shp>=2.7.3,<3`、`geopandas>=1.0`、`shapely>=2.0`、`pandas>=2.0`；test extras 为 `pytest>=8,<9`、`pytest-asyncio>=0.24,<2`。不改 `pyproject.toml`，不为基础包添加 MapGIS、32 位 Python、COM/C++ 或加密狗依赖。原生宿主与授权环境是外部可选前提，不与纯 Python 发行包捆绑；Ghostscript 仅外部验收渲染工具，不伪称现有项目依赖。
- **文档交付物**：双引擎路由契约、原生接口契约、P1 造区设计/验收、P2 图形参数与工程设计/验收均只读承接；本次新增本方案与 `temp/p3_fixtures/manifest.json`、`clip_windows.json`、`SHA256SUMS.txt`、四个样本副本及可复现生成脚本。未来运行证据单独归档，不把本次方案当运行证据。
- **真实环境**：MapGIS 6.7 PE32 x86 DLL 与隔离 x86 宿主、已启动 `D:\Gis\mapgis67\DogServer67.exe`、正确 `D:\GIS\mapgis67\Slib`/`Subgraph.lib`、Windows 桌面窗口监视能力及 `127.0.0.1` 回环。控制面仍使用唯一指定 64 位 venv。发行验证记录实际 Windows 版本/构建号、系统/宿主位数、DLL 哈希/版本、授权与 SLIB 读回；当前未真机验收，不凭空宣称某 Windows 版本已受测支持。
- **已知限制**：B 类导出/ordinal 待反汇编；`IEllipPara` 全 unsupported（账本归属 proj60.dll），COM `type`/投影枚举等 partial 不可调用；decoded R8 参数并不构成原生执行链。C++ 对象/自定义结构布局和调用语义需独立证据；四样本无 Reader CRS，不能自动推断源投影。EPS 文件解析不同于实体打印，交互/设备链禁用；尚无 P3 实装与真机通过结论。

## 13. 交付自检

1. 指定 venv 重新计算四个原件与基准副本 SHA-256，核对复制前 `source_sha256`、复制后 `source_sha256_after_copy`、当前源哈希与 `fixture_sha256` 全相同；原件 SHA-256 前后一致，pymapgis 内置样本及外部工程原件未操作。
2. UTF-8 解析 manifest（生成使用 `ensure_ascii=False, indent=2`），4 项 `sha256_match` 全 true，字节数/要素数/columns/bounds/CRS 与实测一致；`clip_windows` 与 `clip_windows.json` 全内容一致、由实测 bounds 计算；投影首几何与有效性未经修复，EPS 字段仅规划。
3. `git status --short` 与开工前快照对比，本次新增只限 `docs/v2-p3-acceptance-plan.md` 和 `temp/p3_fixtures/` 下文件。开工前已有其他 src/docs/tests 与根目录 `.obj` 状态，原样保留不清理、不计作本次修改；普通 status 若因 temp 被 ignore 不展示夹具，不改 `.gitignore` 或强制暂存，不虚报整个仓库仅有本次新增。
4. 占位符零命中；`^## \d` 共 13 个编号章节；`^\| P3-0[1-7]` 共 7 行。运行任务指定的五条自检命令并原样留输出。
5. 未跑 pytest、未改 `tests/`、未新增用例；未改 src（含并行线的 worker_host.py/worker_runtime.py）、pyproject.toml、其他 docs、P1/P2 夹具及原始样本。仓库根目录无本次 `.py` 脚本；所有生成/采样脚本仅在允许的 P3 夹具目录。

