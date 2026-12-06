# V2 P1「真拓扑造区闭环」设计

> 状态：设计与验证方案，非已验证的原生实现。下文接口证据均以 `docs/v2-native-interface-contract.md`（以下简称《原生契约》）第 8 节账本为准；导出名不证明运行语义。仅 A 类反修饰完整原型及 COM `decoded` 完整方法可视为 ABI 签名，B 类和 partial/unsupported 均不得按猜测调用。

## 1. P1 端到端调用序列（线转弧段 → 剪断/查错 → 拓扑造区 → 区属性关联）

### 全局硬前置

- 所有真实 MapGIS 内核、工作区、拓扑、属性操作均须由 32 位 x86 独立宿主执行。每次操作开始前确认 `D:\Gis\mapgis67\DogServer67.exe` 进程就绪；否则在加载/调用任何 P1 原生工作区、拓扑或属性接口之前拒绝执行，返回 `ERR_SDK_DONGLE_NOT_FOUND`。授权服务就绪只是必要条件，不代表黑名单接口获准调用。
- 初始化工作区或系统库前，用 `basroot.dll` 的 `rt_SetSysDir`（或经 `rt_SetEnv` / `rt_LoadEnv` 设置并 `rt_GetEnv` 校验）把 SLIB 指向 `D:\GIS\mapgis67\Slib`。必须以 GB18030 编码传递 MapGIS 边界字符串；系统目录含 `Subgraph.lib`。当前 `basroot.dll` 的 `GIS_ENV` 默认值仍为陈旧的 `C:\TOOLS\MAPGIS67\SLIB`，不修正会触发「不能打开子图库，请重新设置系统库目录」模态框。所有涉及工作区/库目录初始化的路径都先设置、核验 SLIB，再加载/打开工作区。Slib5000、SuvSlib 是备选目录，不作为本机默认值。
- 《原生契约》将 `rt_SetSysDir`、`rt_SetEnv`、`rt_GetEnv`、`rt_LoadEnv` 记为 B 类具名 C 导出；参数/返回值均为“未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定）”。不允许按名称臆测或直接调用，须先完成第 3 章 ABI 确认。
- 输入和工作区均先复制到 `temp/` 或 pytest `tmp_path`，不接触原始样本。输出先写目标同目录隐藏临时 `.wp`，校验通过后 `os.replace` 原子发布；异常时关闭/脱离工作区、删除本次副本及临时输出，保全原输入与目标路径。

### Step 0：32 位宿主环境与工作区初始化

1. WorkerHost 检查进程位数为 x86、独立隔离会话可用，并确认 `DogServer67.exe` 存活。未就绪立即返回 `ERR_SDK_DONGLE_NOT_FOUND`，不加载 MapGIS 模块。
2. 在 STA/隔离执行上下文设置并校验 SLIB；转换路径 UTF-8→GB18030，缓冲区长度及 NUL 终止符需经 ABI 验证。若设置失败或读回路径不匹配，停止，禁止尝试打开工作区。
3. 工作区入口候选：
   - `bas60.dll::C60_WorkArea::C60_WorkArea(void)`：`public: __thiscall C60_WorkArea::C60_WorkArea(void)`；`C60_WorkArea::AttachArea(short)`：`short __thiscall C60_WorkArea::AttachArea(short)`；`DetachArea(void)`：`short __thiscall C60_WorkArea::DetachArea(void)`；`LoadAreaObjData(class CMapGisFile *,long)`：`short __thiscall C60_WorkArea::LoadAreaObjData(class CMapGisFile *,long)`。以上均为《原生契约》A 类。注意 `_Cvt_Lin` 是 private 成员，虽有 A 类原型，仍须先确认合法可达方式，不能假定可从外部直接调用。
   - `vbW60Area.dll::bOpenArea`（ordinal 133）、`bOpenLinArea`（ordinal 135）、`bOpenRegArea`（ordinal 137）：B 类，原型未从导出表解码。
   - COM `MapGisBasCom1.dll`：`IWorkArea`、`ILinArea`、`IRegArea`；逐方法签名及状态见《原生契约》COM 账本。只允许 `decoded` 方法按完整签名使用，`partial` / `unsupported` 不作为 ABI。
4. 只选择完成 ABI、对象布局、最小探活确认的一条工作区通路。不得将不同接口族的对象/指针混接。成功打开工作区后记录 PID、输入副本哈希、打开方式和状态。

失败回滚：关闭/释放已创建对象；A 类路径调用 `DetachArea`（仅在确已 Attach 且 ABI/对象有效时），VB 路径经确认的关闭接口执行 `bCloseArea`（符号虽在接口契约背景要求中提及，原型未解码前禁止盲调）；COM 释放接口。随后删除临时副本。异常弹窗按第 2 章看门狗处理。

### Step 1：线转弧段（Line → Arc）

- 候选一：`bas60.dll::C60_WorkArea::_Cvt_Lin(void *,long,void * *,short)`，完整原型 `short __thiscall C60_WorkArea::_Cvt_Lin(void *,long,void * *,short)`，ordinal 809，A 类；成员标注 private，禁止把导出存在等同可安全直接调用，需查明合法调用链与对象状态。
- 候选二：`Topo60.dll::AutoLinkLine`（ordinal 36）、`SortArcLst`（ordinal 41），B 类 C 导出，均为“未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定）”。不得以名称推断输入缓冲区或输出副作用。
- 候选三：`M60Edit.dll` 的 `MyEditClass` 相关成员（例如 `_AutoCrossClipLin` 等线编辑成员，实际账本签名见下步）及 `maped60.dll` 相关成员/包装导出。A 类仅按账本所列反修饰原型使用；其他包装 C 导出按 B 类处理。不可依赖 GUI 视图成员完成后台转换，除非已证实无 UI 副作用。
- 前置：完成 Step 0、授权与 SLIB 校验；工作区为临时副本，图层和线对象状态经只读确认，参数/结构布局与调用边界已完成 ABI 验证。字符串显式 UTF-8↔GB18030。
- 失败回滚：不覆盖原始线图；丢弃未发布工作区副本并关闭/Detach。若发生模态框，停止本操作并隔离 WorkerHost。

### Step 2：剪断与拓扑查错（Clip / Clean / Check）

- `Topo60.dll` 候选 B 类（以下符号/ordinal、均无可据以调用的参数/返回原型）：`_ItsafCrossCheck` #10、`_ItsafCrossClip` #11、`_LineItsafCross` #13、`_CleanNode` #14、`_DelOverlapArc` #9、`_SameArcLineCheck` #18、`SortClearClipCross` #40、`DizzyLine` #52、`DizzyLine1` #54、`reduce` #68。均标记“未从导出表解码（待 dumpbin /disasm 确认栈帧与调用约定）”。`Dizzy*` 等名称不构成语义证据。
- `bas60.dll` A 类：`int __thiscall C60_WorkArea::UpdateNodLinkDat(long,short,unsigned char *,short,short)`；`int __thiscall C60_WorkArea::GetNodLinkDat(long,unsigned char * *,short *,short *)`。只按原型传参；节点链接缓冲区布局、长度和生命周期仍须独立验证。
- `M60Edit.dll::MyEditClass` A 类：`public: void __thiscall MyEditClass::_AutoCrossClipLin(void)`、`_AutoLineClean(void)`、`_CheckAllSelfCross(void)`、`_CleanShortLin(void)`，均为无参数 void 成员，不能据此视为返回成功/失败；须确认对象构造、初始化状态和非 UI 调用安全。`maped60.dll` 同名包装项如 `_edAutoCrossClipLin` #237、`_edAutoLineClean` #244、`_edCheckAllSelfCross` #148、`_edCleanShortLin` #238 属 B 类，原型未解码。
- 前置：Step 0、Step 1 成功；调用目标只指向工作区副本；输入结构及容差/单位已明确；同一工作区不并行操作。真机检查返回信息与本项目 Python 检查分开记录，不将缺少返回值解释成通过。
- 失败回滚：丢弃已被修改的临时工作区，重新从原始副本重建；不得尝试对原文件反向修复。工作区关闭/Detach，清理临时文件。产生 `#32770` 则看门狗中止并返回 `ERR_MODAL_DIALOG_BLOCKED`。

### Step 3：拓扑造区生成 `.wp`（Build Regions & Save）

- `Topo60.dll` B 类候选：`_Topo` #20、`_TopoCheck` #6、`_AutoMakeRegion` #19、`_AutoSearchPoly` #7、`_BuildLabel` #5、`CreateLabel` #35、`CaculateLabel` #64、`CombinLabelArea` #66、`_CombinLabel` #8、`DizzyRegoin` #53、`DizzyRegoin1` #55。各项参数/返回值均未从导出表解码，待反汇编确认；不能从名字推定造区、标签生成或文件保存行为。
- `w60anly.dll::_ReBuildRegTopDat` ordinal 100：B 类，未解码参数/返回值。COM `MapGisBasCom1.dll::IRegArea` / `IAnalysis`：查《原生契约》TypeLib 对应逐项状态，仅 `decoded` 完整方法可调用。
- 保存候选：`bas60.dll::C60_WorkArea::SaveAreaObjData(class CMapGisFile *,long)` 完整原型 `long __thiscall C60_WorkArea::SaveAreaObjData(class CMapGisFile *,long)`，ordinal 626，A 类；`vbW60Area.dll::bSaveFile` ordinal 159、`bSaveFileAs` ordinal 160 为 B 类，参数/返回未解码。禁止以 GUI 保存/另存路径处理后台落盘。
- 前置：授权、SLIB、工作区及输入副本已验证；经过 Step 1/2 后闭合与错误状态达到 MVP 预设；输出落在同目录随机隐藏临时路径（例如 `.result.<随机>.wp.tmp`，实际格式须兼容 MapGIS）；不允许目标已存在时弹覆盖确认。仅经反汇编/对象契约确认的造区与保存链执行。
- 失败回滚：造区/保存任一步失败均关闭/Detach 工作区，清除临时输出及副本；原目标保持原样。保存成功后先通过 V1 独立读回校验，全部通过才 `os.replace` 发布。替换失败也删除临时文件并保留已有目标。

### Step 4：区属性关联（Region Attribute Link）

- `AttCom.dll` COM：`ILinkAtt::DoLinkAtt` 在账本中为 decoded 方法，签名是 `HRESULT DoLinkAtt([out, retval] LONG * pRtl)`（账本参数名/类型/方向为 `pRtl: I4 [out,retval]`，返回 HRESULT，vtable offset 28）。属性配置方法及 `ITblArea`、`IRecord_Head`、`IField_Head` 必须按各自 TypeLib 表逐项检查状态；只对 decoded 方法引用完整原型，partial/unsupported 不调用。不得将未列出的配置方法签名补写出来。
- `Topo60.dll::AttCombine` A 类构造函数：`AttCombine::AttCombine(short,short,short,short,short)`；关联成员：`short __thiscall AttCombine::CombineAtt(long,long,long,char *)`，ordinal 77。构造函数与成员参数签名不确定输入对象语义、字段布局、缓冲区长度或副作用，均须另行验证。
- `bas60.dll` A 类属性接口：`short __thiscall C60_WorkArea::_GetAtt(short,long,class CATT_STRU * *,char * *)`、`short __thiscall C60_WorkArea::_GetAttStru(short,class CATT_STRU * *)`、`short __thiscall C60_WorkArea::_AppendStruFld(short,short,class CFIELD_HEAD *)`、`long __thiscall C60_WorkArea::_AppendTblRcd(class CATT_STRU *,char *)`。结构体布局/所有权仍未知。
- 前置：Step 0；`.wp` 仍处于未发布的 staging 状态；字段映射、编码、字段长度及属性记录关联键均由测试输入明确，且调用接口已通过 ABI/结构验证。禁止调用任何属性统计或参数编辑弹窗。
- 失败回滚：仅丢弃 staging `.wp`，不发布几何或部分属性结果；关闭/Detach；删除临时文件。属性关联成功仍需独立读回字段/记录后才允许原子发布。

## 2. 弹窗风险、后台无感路径与 `#32770` 看门狗覆盖矩阵

| 阶段 | 风险场景 | 禁止/黑名单覆盖（逐项依据《原生契约》第 6 节） | 后台无感替代与看门狗处置 |
|---|---|---|---|
| Step 0 SLIB/工作区初始化 | SLIB 错误导致「不能打开子图库」弹窗；打开文件选择、缺文件/格式错误提示 | 不调用文件选择黑名单，包括 `n60_oper.dll::_nInputFileName` #493、`_nViewAllocMsg` #624；`Tool_opr6x.dll::_MyInputAFileName` #1、`_MyInputFileName` #7；`ToolKit.dll::CMapGisFileDialog` 全部成员；`vbW60Area.dll::bInputFileName` #445、`bDispErrorMsg` #625；COM `IMapGis::InputFileName`、`DispErrorMsg` | 只传入预先验证的绝对路径与显式 SLIB；启动前核验目录/依赖；不得让 SDK 弹窗询问。看门狗覆盖打开工作区时所有 `#32770`。 |
| Step 1 转换、Step 2 剪断/查错 | 进度条、错误/通知、交叉检查结果提示 | `GisDllEx.dll::ldCreateProgressBar`、`ldEndProgressBar`、`ldSetProgressBarStep`；`Topo60.dll::CreatePrcsMsgWnd`、`DestroyPrcsMsgWnd`、`DispNotice`、`DispNoticeMsg`、`SetProcDlgSta`、`_CreatePrcsMsgWnd`、`_DestroyPrcsMsgWnd`、`_DispNotice`、`_DispNoticeMsg`；上述文件选择黑名单 | 由宿主自身日志/JSON-RPC进度状态报告，不调用 SDK UI。看门狗监视执行期间及关闭期间所有对话框。 |
| Step 3 造区/保存 | 参数编辑、文件覆盖确认、进度和错误弹窗 | 仍禁止 `ToolKit.dll::CMapGisFileDialog`、`vbW60Area.dll::bInputFileName` / `bDispErrorMsg` 及 `GisDllEx`、`Topo60` 进度/通知入口；禁止 `IMapGis::InputFileName` / `DispErrorMsg` | 写唯一 staging 路径，避免覆盖交互；任何需要参数对话框的功能视为不适配后台，不执行。看门狗在 `.wp` 写入全过程工作。 |
| Step 4 属性关联 | 属性统计/参数编辑/字段选择或属性配置弹窗 | `Att_Sta.dll::_AttStaDlg`、`_AttStaDlgEx`、`_AttStaDlgModaless`、`_DelAttStaDlgMoDaless`、`_fSetParamDlg`、`_fSetSectInfoDlg`、`_fSetSectInfoDlgEx`、`_fStatisticDlg`、`_fViewStaDataDlg`、`bAttStaDlg`；COM `AttCom::InputFileName1`；以及 `IMapGis` 所列 `EditPntParam`、`EditLinParam`、`EditRegParam`、`SelectColor`、`SelectSubGraph`、`SelectPattern`、`SelectLineType`、`SelectFontType`、`SelDirectory` | 仅使用已确认的非交互属性接口和显式字段映射；禁止统计/参数编辑 GUI。属性阶段全程看门狗监视。 |

Win32 宿主看门狗：独立监视 WorkerHost 的桌面窗口，发现类名 `#32770` 时记录窗口标题/PID/时间，发送 `WM_CLOSE`，并将当前作业中止、工作区隔离；无法安全关闭或宿主超时则终止并重启隔离宿主。调用方收到 `ERR_MODAL_DIALOG_BLOCKED`，不得将“关窗成功”视作操作成功。覆盖初始化、打开、转换、清理、造区、保存、属性关联、关闭/释放每个阶段。严禁主动调用上述任何黑名单 API；对未列但可能交互的未知入口默认拒绝放行。

## 3. B 类接口（`[NONAME]` ordinal 与未 `undname` C 导出）反汇编确认规范

P1 B 类范围至少包括：`basroot.dll` 的 `rt_SetSysDir` #315、`rt_SetEnv` #314、`rt_GetEnv` #313、`rt_LoadEnv` #312；`Topo60.dll` 所有本方案列出的 C 导出（#5–#68 中具体符号见 Step 1–4）；`w60anly.dll::_ReBuildRegTopDat` #100；`vbW60Anly.dll` / `vbW60Area.dll` 的相关 C 包装、`vbW60Area.dll::bOpenArea` #133、`bOpenLinArea` #135、`bOpenRegArea` #137、`bSaveFile` #159、`bSaveFileAs` #160；`maped60.dll` 的 `_ed*` 包装项；`w60area.dll` 的 171 项 `[NONAME]` ordinal-only 导出（base=2），其功能/名称均不可由序号猜测。`AttCom.dll` / `MapGisBasCom1.dll` 的 `partial` / `unsupported` COM 方法亦非完整签名，须先从 TypeLib 重新解码，不能用作 ABI 原型。`M60Edit.dll` 中未反修饰的 C 导出同样纳入 B 类。

**需先 `dumpbin /disasm` 确认栈帧与调用约定，禁止凭名称猜参数。** 可执行确认流程：

1. 在与目标 DLL 完全匹配的 32 位 SDK 环境运行 `dumpbin /exports module.dll`，以名称/ordinal定位导出并记录 PE RVA；`[NONAME]` 只记录 ordinal，不赋予名称。
2. 将 RVA 映射到节内文件偏移/虚拟地址，再运行 `dumpbin /disasm module.dll`（或经工具支持的 `dumpbin /disasm /range:<start>-<end> module.dll`）查看函数入口、序言、调用点和尾声；检查 `ret N` / `retn` 的栈平衡字节数、被调用者/调用者清栈特征、寄存器保存方式及 `ebp+8` 起的栈参数访问，交叉判断参数数量/调用约定。对跳板/转发入口追到真实实现，不以名称推断。
3. 对 C++ 对象接口核对类构造/析构、this 指针及调用点；对 COM 以对应 TypeLib 的 IID、vtable 顺序、参数类型/方向、`signature_status` 为证据。只有 decoded 项完整；partial/unsupported 继续阻断。
4. 在授权服务已就绪且 SLIB 已设置的 32 位隔离宿主中，以 `temp/` 副本做最小探活：超时保护、SEH/崩溃转储、栈哨兵及调用前后栈指针核验，记录返回码、文件哈希/差异、窗口事件。不得探活原样本，也不得在未确认授权时加载/调用原生接口。
5. 发现栈不平衡、参数/布局证据不足、弹窗或输出无法解释时，将接口标记为不可用，不以反复试参数方式探索。

## 4. 与 V1 纯 Python 引擎的分工（双引擎协同）

遵循 `docs/v2-dual-engine-routing.md`：

- **V1 纯 Python 保留负责**：`inspect_layer`、`query_features`、`get_crs`、`export_standard`；只读 `topology_check` 默认走 `topology.py`；`topology_build_regions(preview_only)` 在 `local` 模式仍由 Python 预览负责。V1 `topology.py` 的 `check_topology(source, rules=None, tolerance=1e-6, micro_short_length=0.0, max_errors=1000)` 返回 `TopologyCheckResult`（checked_rules、errors、error_count、truncated）；`build_regions_preview(source, *, auto_clip=True, min_line_length=0.0, tolerance=1e-6, max_residuals=1000)` 返回 `RegionBuildPreviewResult`（regions_created、polygons、unclosed_residuals、total_area、truncated）。这只是 Python 检查/预览，不等价于原生真实造区。
- **32 位 MapGIS 6.7 宿主负责**：在 `hybrid` 模式下显式 `backend="sdk"` 的原生工作区操作、`topology_check` 的 SDK 路由，以及落盘 `.wp` 的真线转弧段、真剪断/查错、真拓扑造区、真区属性关联。`topology_build_regions` P1 真机路径返回数据可映射到 `RegionBuildData`（job_id、status、regions_created、unclosed_residuals、output_wp_path），不臆造现有模型之外的结果字段；错误码至少遵守模型中 `ERR_SDK_DONGLE_NOT_FOUND`、`ERR_MODAL_DIALOG_BLOCKED` 等定义。
- P1 输出发布后由 V1 `pymapgis.reader.Reader` 独立快速读回 `.wp`，核验区数量、拓扑表、属性字段/记录和几何有效性；此校验不替代 SDK 返回码或拓扑验收。读回失败不发布目标，保留原件并清理 staging。
- V1 的 `local`、`bridge` / `mock` 路由与工具能力不因 P1 改动而回退；未显式请求真机或无真机能力时继续走既有纯 Python 路径。

## 5. P1 最小可验证切片定义（MVP Slice）

### 样本与测试副本

选 `sdk/samples/00_图列.WL` 作为起始真实样本：其为清单内线图层，可用来验证真实 WL 读取、线对象转换和 `.wp` 读回；先只读检查几何、记录数量及其闭合情况，不假定它天然包含可造区的闭合环。将样本复制到 pytest `tmp_path`，记录原始 SHA-256（测试开始与结束比对）；绝不在 SDK 原件上运行写接口。若该样本没有闭环，测试副本可通过受控构造副本补入一个最小闭合矩形线环，采用已验证的 V1 writer/测试夹具生成并重新读回确认输入；保留样本原线要素并给新环设置单独、可识别的测试属性。另构造至少一个属性字段/记录映射用例，字段类型、编码、长度在副本上明确指定。选择该 WL 而非含义未知的其它图层，是为了把输入线图和预期闭环限制在最小范围；也可将 `pymapgis` 内置 `FRAM_1.WL` 复制到 `tmp_path` 替代，但不得修改内置原件。

### 输入与预期

- 输入：副本 `.wl`（包含一个无自交、闭合、可形成面的矩形环，坐标非零面积；测试属性字段与一个可关联记录），已经完成编码/拓扑读前检查；输入目录和输出目录位于受控临时空间。
- 执行：有授权的 32 位 x86 宿主，DogServer67.exe 就绪，先设置并校验 `D:\GIS\mapgis67\Slib`，在隔离工作区上运行已完成 ABI 确认的转换、清理/查错、造区、保存、属性关联序列。未经 ABI/结构确认的 B 类接口不能进入 MVP 自动运行；若尚无已确认调用链，MVP 状态明确为“阻塞待接口解码”，不以 Python polygonize 伪装真机成功。
- 产出：合法、非空的 `.wp` 文件；区属性关联可选，但如进入切片必须有明确字段和关联记录，并独立读回验证。先写 staging 文件，成功后同目录 `os.replace` 发布。

### 成功判定（全部满足）

1. 整个作业 0 弹窗卡死；没有检测到未处理模态框，若任何 `#32770` 被拦截则结果失败并返回 `ERR_MODAL_DIALOG_BLOCKED`。
2. 32 位宿主返回码/作业状态为成功，且未崩溃、未超时；`DogServer67.exe` 在执行前确认就绪，SLIB 读回值准确为 `D:\GIS\mapgis67\Slib`。
3. `.wp` 存在、大小大于零；V1 `pymapgis.reader.Reader` 可正常读取，`region_count > 0`，拓扑表/必要区结构存在，几何有效；若测试属性关联，字段定义与关联属性值也准确。
4. 起始原始样本 SHA-256 前后不变；原输入副本仍可读；无同目录 `.tmp`/staging 残留，目标发布为一次原子替换且无半成品。
5. 失败场景验证关闭/Detach、隔离宿主、清理副本与 staging 文件，并证明既有目标文件和原始样本均未被污染。
