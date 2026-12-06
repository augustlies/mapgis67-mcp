# V2 P3「投影变换、裁剪出图与 V2 发行收口」设计

> 状态：设计文档，不表示接口已实现或验证。ABI 证据仅取自《原生契约》；仅 A 类完整反修饰原型与 COM `decoded` 签名可作为签名证据。B 类及 COM `partial` / `unsupported` 一律不可按猜测调用。

## 1. P3 全局硬前置

- **位宽与授权**：所有真机操作仅由独立 32 位 x86 宿主执行，64 位控制面不加载 MapGIS DLL。每次作业原生调用前检查 `D:\Gis\mapgis67\DogServer67.exe` 就绪；未就绪时在所有 P3 原生调用之前返回 `ERR_SDK_DONGLE_NOT_FOUND`，不加载模块。授权就绪不等于接口 ABI 可用。
- **SLIB**：任何工作区初始化之前，必须经 `basroot.dll` 将 SLIB 设为 `D:\GIS\mapgis67\Slib` 并读回校验。陈旧默认值 `C:\TOOLS\MAPGIS67\SLIB` 会触发「不能打开子图库」模态框。`basroot.dll::rt_SetSysDir` #315、`rt_SetEnv` #314、`rt_GetEnv` #313、`rt_LoadEnv` #312 均为 B 类（参数/返回值未从导出表解码），须先 ABI 确认，禁止凭名称调用。MapGIS 边界字符串显式 UTF-8↔GB18030。
- **样本与发布**：所有输入只读/写副本与输出 staging 放在 `temp/` 或 pytest `tmp_path`；原样本 SHA-256 前后必须不变。写入同目录隐藏 staging，验证后 `os.replace` 原子发布；失败保全原件与既有目标，清理临时文件且无 `.tmp` 残留。
- **看门狗**：Win32 `#32770` 看门狗从初始化前至资源关闭、发布后全程生效。检测到弹窗即中止作业，返回既有 `ERR_MODAL_DIALOG_BLOCKED`；关窗不等于成功。

## 2. 投影变换精确调用序列

### Step 1：坐标系与椭球参数读取

`MapGisBasCom1.dll::IMap_Para`（COM dispatch；以下均为 `signature_status=decoded`、返回 `HRESULT`）仅允许读取以下 R8 项。每个 getter 的完整参数为 `pVal: R8 [out,retval]`，set 项是 `?: R8 [in]`；不要求写入，也不得从偏移推断其他含义。

| 方法 | getter vtable_offset_raw | setter vtable_offset_raw | 类型/状态 |
|---|---:|---:|---|
| `mapw` | 44 | 48 | R8 / decoded |
| `maph` | 52 | 56 | R8 / decoded |
| `jd0` | 76 | 80 | R8 / decoded |
| `wd0` | 84 | 88 | R8 / decoded |
| `djd` | 92 | 96 | R8 / decoded |
| `dwd` | 100 | 104 | R8 / decoded |
| `rate` | 108 | 112 | R8 / decoded |
| `lon` | 116 | 120 | R8 / decoded |
| `lon1` | 124 | 128 | R8 / decoded |
| `lon2` | 132 | 136 | R8 / decoded |
| `lat` | 140 | 144 | R8 / decoded |
| `lat1` | 148 | 152 | R8 / decoded |
| `lat2` | 156 | 160 | R8 / decoded |
| `dx` | 164 | 168 | R8 / decoded |

前置条件：授权、SLIB、COM IID/实例化及对象生命周期已分别确认；只读取可解码数据。返回值是 HRESULT，业务值由对应 out 参数取得。任一 HRESULT 失败、数值非有限或读取不完整即停止，不写工作区，释放 COM 对象并删除 staging。`IMap_Para::type` (28/32)、`unit` (36/40)、`projType` (60/64)、`earthParam` (68/72) 全部为 `partial`（参数含 VT_416/VT_904、VT_432/VT_1004、VT_448/VT_1104、VT_464/VT_1204；返回 HRESULT），重新解码前不可调用。因此「椭球名→earthParam 结构」映射通路当前不可用。

### Step 2：投影类型与带号设置

`proj60.dll::IEllipPara` 的 `SetInProjType`、`SetOutProjType`、`SetInZone`、`SetOutZone`、`SetInProjParam`、`SetOutProjParam`、`Complete_InInitParaSet`、`Complete_OutInitParaSet` 均为 COM `signature_status=unsupported`；参数列 `—`、返回类型 `?`、`vtable_offset_raw` 未知。契约中 43 个方法均如此（完整名单见本章末），本地 TypeLib 解码为 unsupported，全部不可作为 ABI 调用；禁止按名称猜调用。

重新解码路径：复核 `docs\research\r2-local-evidence\typelib-decoded-msft.json`，确认接口 IID、成员顺序、每项参数/方向/返回类型；`proj60.dll::DllGetClassObject` ordinal 2 是具名导出但 C ABI 未解码（B 类），COM 激活亦必须先从 TypeLib 取得 IID，不能猜 IID 或将 ordinal 2 当作已知工厂签名。完成重新解码和 ABI 确认以前停止投影类型设置。

### Step 3：坐标变换执行

`MapGisBasCom1.dll::ITran_Par` 的下列 getter/setter 全部 `signature_status=decoded`、返回 `HRESULT`；getter 参数为 `pVal: R8 [out,retval]`，setter 为 `?: R8 [in]`：

| 方法 | getter offset | setter offset | 类型/状态 |
|---|---:|---:|---|
| `move_dx` | 36 | 40 | R8 / decoded |
| `move_dy` | 44 | 48 | R8 / decoded |
| `move_dz` | 52 | 56 | R8 / decoded |
| `rotate_ang` | 60 | 64 | R8 / decoded |
| `enlarge_rx` | 68 | 72 | R8 / decoded |
| `enlarge_ry` | 76 | 80 | R8 / decoded |
| `enlarge_rz` | 84 | 88 | R8 / decoded |

`ITran_Par::type` (28/32) 为 `partial`、HRESULT，参数 `index: I2 [in]; pVal: VT_400 [out,retval]` / `?: VT_604 [in]`，不可调用。`ITran_Par` 只提供平移/旋转/缩放，不提供大地坐标↔平面坐标投影，不能用它冒充投影变换。执行前置与失败回滚同 Step 1；投影内核无可确认入口时不执行，原工作区不变。

### Step 4：投影内核候选

以下均为 B 类 ordinal-only `[NONAME]`，参数/返回均未解码：`W60PROJ4.dll` ordinal 10、11、12、13；`corcvt60.dll` ordinal 5,6,7,8,9,10,11,12,13,14,16,17,18,19,20,21,22,25,26,27,28,30,31,32,35,36,40；`proj60.dll` ordinal 5,7,8,9,10,11,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,50,51,52,53,66,67,68,70,71,72,73,74,80,81,82,83,85,86,87,88,90,100,101。`proj60.dll` 另有具名 `DllCanUnloadNow` #1、`DllGetClassObject` #2、`DllRegisterServer` #3、`DllUnregisterServer` #4，均为 B 类，未解码参数/返回；不作为投影调用签名。

上述候选必须先对对应位数/版本 DLL 运行 `dumpbin /exports`、映射 RVA，并用 `dumpbin /disasm` 确认入口、栈帧、调用约定与 `ret N`；ordinal-only 禁止凭名称或序号猜参数。证据不足则不可用，不进入投影调用。

### Step 5：落盘与核验

只有前述某一投影通路完成 ABI/结构确认后，才允许在工作区副本变换并由 `bas60.dll::C60_WorkArea::SaveAreaObjData(class CMapGisFile *,long)`（ordinal 626，A 类；`long __thiscall C60_WorkArea::SaveAreaObjData(class CMapGisFile *,long)`）写入 staging。前置：授权、SLIB、输入哈希、投影参数与对象状态通过校验。V1 Reader 独立读回并核验坐标范围、有效性和预期量级；成功才 `os.replace`。任一调用/读回失败则关闭工作区、清 staging 和副本，保全目标。

| 基准 | 中央经线 | 带号 | 椭球 |
|---|---|---|---|
| 54 | 待实测标定 | 待实测标定 | 待实测标定 |
| 80 | 待实测标定 | 待实测标定 | 待实测标定 |
| CGCS2000 | 待实测标定 | 待实测标定 | 待实测标定 |

参数值来源须由实测标定，本文不臆测。

`proj60.dll::IEllipPara` 43 个 unsupported 方法名（每项参数 `—`、返回 `?`、offset 未知、状态 unsupported）：`GetEllipParaById`、`CurEllipID`、`CurEllipID`、`EditEllipPara`、`SToDMS`、`DMSToS`、`SeparateDMS`、`CountDMS1`、`CountDMSAdd`、`EditCordTransPara`、`GetCProjTrans`、`DelCProjTrans`、`PntCProjTrans`、`SetCordChgFlg`、`SetInProjType`、`SetInProjParam`、`SetInZone`、`EditInProjByDlg`、`EditOutProjByDlg`、`SetInOffset`、`SetInUnit`、`SetInHeight`、`Complete_InInitParaSet`、`Complete_OutInitParaSet`、`GetInProjType`、`SetOutProjType`、`GetOutProjType`、`GetInProjParam`、`GetOutProjParam`、`SetOutProjParam`、`SetOutZone`、`GetInZone`、`GetOutZone`、`SetOutOffset`、`GetInOffset`、`GetOutOffset`、`SetOutHeight`、`GetInHeight`、`GetOutHeight`、`SetOutUnit`、`GetInUnit`、`GetOutUnit`、`GetEllipName`。全部不可调用，原因均为本地 TypeLib 无法解码。

## 3. 裁剪出图与标准成果导出精确调用序列

### Step 1：裁剪候选通路

1. C/VB 导出（全部 B 类、参数/返回未解码，不可按名称调用）：`w60anly.dll::_ClipPnt` #7、`_ClipLin` #8、`_ClipReg` #9、`_ClipRegGraph` #10；`Topo60.dll::_ClipRegAsDrawFile` #37；`vbW60Anly.dll::bClipPnt` #115、`bClipLin` #116、`bClipReg` #117（契约收录的 `bClip*` 系列）。任何调用须先完成五步 ABI 确认。
2. COM：`MapGisBasCom1.dll::IAnalysis::ClipPnt` offset 48、`ClipLin` 52、`ClipReg` 56、`ClipRegGraph` 60，均 `signature_status=partial`、返回 `HRESULT`，不可调用。参数逐项为：`ClipPnt(ai0: VT_2232 [in], ai1: VT_1864 [in], ai2: VT_1864 [in], radiu: R8 [in], clipop: VT_2320 [in], rtl: BOOL [out,retval])`；`ClipLin(ai0: VT_2232 [in], ai1: VT_2232 [in], ai2: VT_2232 [in], radiu: R8 [in], clipop: VT_2320 [in], rtl: BOOL [out,retval])`；`ClipReg` 与 `ClipRegGraph` 均为 `ai0: VT_2232 [in], ai1: VT_2016 [in], ai2: VT_2016 [in], radiu: R8 [in], clipop: VT_2320 [in], rtl: BOOL [out,retval]`。`VT_*` 是未完全解码的 VARIANT/接口指针类型，TypeLib 重新解码前不可调用。

前置：授权、SLIB 与输入副本已核验；裁剪框和输入要素类型明确；接口已完成 ABI/布局确认。失败时关闭/丢弃工作区副本、清理 staging，不发布。

### Step 2：图框裁剪

`fram60.dll` ordinals 2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,30,32,35,36,37,38,39,40,41,42,43,45,46,50,51,55（37 项）全部 `[NONAME]`、B 类、ordinal-only。须先反汇编；不得按序号推语义或参数。证据不足即禁止调用。

### Step 3：EPS/PS 出图

`winout60.dll::HDEPSDriver` 下列为 A 类、完整反修饰原型（契约 ordinal 见括号）：

- 构造：`??0HDEPSDriver@@QAE@PAD@Z`（#4，`public: __thiscall HDEPSDriver::HDEPSDriver(char *)`）；拷贝构造 `??0HDEPSDriver@@QAE@ABV0@@Z`（#3，`public: __thiscall HDEPSDriver::HDEPSDriver(class HDEPSDriver const &)`）；析构 `??1HDEPSDriver@@UAE@XZ`（#26，`public: virtual __thiscall HDEPSDriver::~HDEPSDriver(void)`）；赋值 `??4HDEPSDriver@@QAEAAV0@ABV0@@Z`（#38，`public: class HDEPSDriver & __thiscall HDEPSDriver::operator=(class HDEPSDriver const &)`）；vftable `??_7HDEPSDriver@@6B@`（#50，`const HDEPSDriver::\`vftable'`）。
- `?BeginLayer@HDEPSDriver@@UAEXXZ`（#64，`public: virtual void __thiscall HDEPSDriver::BeginLayer(void)`）；`?EndLayer@HDEPSDriver@@UAEXXZ`（#71，`public: virtual void __thiscall HDEPSDriver::EndLayer(void)`）。
- `?_Arc@HDEPSDriver@@UAEXNNN@Z`（#87，`public: virtual void __thiscall HDEPSDriver::_Arc(double,double,double)`）；`?_Circle@HDEPSDriver@@UAEXN@Z`（#91，`public: virtual void __thiscall HDEPSDriver::_Circle(double)`）；`?_CircleFill@HDEPSDriver@@UAEXN@Z`（#95，`public: virtual void __thiscall HDEPSDriver::_CircleFill(double)`）。
- `?_DispImage@HDEPSDriver@@UAEFPADNNNN@Z`（#99，`public: virtual short __thiscall HDEPSDriver::_DispImage(char *,double,double,double,double)`）；`?_DispMsi@HDEPSDriver@@UAEFPAVCMsiDB@@@Z`（#104，`public: virtual short __thiscall HDEPSDriver::_DispMsi(class CMsiDB *)`）。
- `?_InitBrush@HDEPSDriver@@UAEXXZ`（#127，`public: virtual void __thiscall HDEPSDriver::_InitBrush(void)`）；`?_InitPen@HDEPSDriver@@UAEXXZ`（#131，`public: virtual void __thiscall HDEPSDriver::_InitPen(void)`）。
- `?_Line@HDEPSDriver@@UAEXNNNNJ@Z`（#136，`public: virtual void __thiscall HDEPSDriver::_Line(double,double,double,double,long)`）；`?_Line@HDEPSDriver@@UAEXUD_DOT@@0@Z`（#137，`public: virtual void __thiscall HDEPSDriver::_Line(struct D_DOT,struct D_DOT)`）。
- `?_LineTo@HDEPSDriver@@UAEXNN@Z`（#142，`public: virtual void __thiscall HDEPSDriver::_LineTo(double,double)`）；`?_LineTo@HDEPSDriver@@UAEXUD_DOT@@@Z`（#143，`public: virtual void __thiscall HDEPSDriver::_LineTo(struct D_DOT)`）。
- `?_MoveTo@HDEPSDriver@@UAEXNN@Z`（#148，`public: virtual void __thiscall HDEPSDriver::_MoveTo(double,double)`）；`?_MoveTo@HDEPSDriver@@UAEXUD_DOT@@@Z`（#149，`public: virtual void __thiscall HDEPSDriver::_MoveTo(struct D_DOT)`）。
- `?_PolyGon@HDEPSDriver@@UAEXPAUD_DOT@@PAJH@Z`（#153，`public: virtual void __thiscall HDEPSDriver::_PolyGon(struct D_DOT *,long *,int)`）；`?_PolyLine@HDEPSDriver@@UAEXPAUD_DOT@@PAJH@Z`（#157，`public: virtual void __thiscall HDEPSDriver::_PolyLine(struct D_DOT *,long *,int)`）。
- `?_SetOverprint@HDEPSDriver@@UAEXD@Z`（#160，`public: virtual void __thiscall HDEPSDriver::_SetOverprint(char)`）；`?set_range@HDEPSDriver@@UAEXUD_RECT@@@Z`（#192，`public: virtual void __thiscall HDEPSDriver::set_range(struct D_RECT)`）。
- protected、不可外部直调：`?printps@HDEPSDriver@@IAAXPADZZ`（#180，`protected: void __cdecl HDEPSDriver::printps(char *,...)`）；`?set_eps_color@HDEPSDriver@@IAEXHH@Z`（#185，`protected: void __thiscall HDEPSDriver::set_eps_color(int,int)`）；`?writebuf@HDEPSDriver@@IAEXHPAD@Z`（#197，`protected: void __thiscall HDEPSDriver::writebuf(int,char *)`）。

`winout60.dll::HDSepEPSDriver` / `HDHYEPSDriver` 相关 A 类反修饰项（下列符号与契约原文对应；公开原型逐项列出）：

| 类 | 完整原型/契约符号 | ordinal |
|---|---|---:|
| HDSepEPSDriver | `??0HDSepEPSDriver@@QAE@ABV0@@Z` — `public: __thiscall HDSepEPSDriver::HDSepEPSDriver(class HDSepEPSDriver const &)` | 15 |
| HDSepEPSDriver | `??0HDSepEPSDriver@@QAE@PAD@Z` — `public: __thiscall HDSepEPSDriver::HDSepEPSDriver(char *)` | 16 |
| HDSepEPSDriver | `??1HDSepEPSDriver@@UAE@XZ` — `public: virtual __thiscall HDSepEPSDriver::~HDSepEPSDriver(void)` | 32 |
| HDSepEPSDriver | `??4HDSepEPSDriver@@QAEAAV0@ABV0@@Z` — `public: class HDSepEPSDriver & __thiscall HDSepEPSDriver::operator=(class HDSepEPSDriver const &)` | 44 |
| HDSepEPSDriver | `??_7HDSepEPSDriver@@6B@` — `const HDSepEPSDriver::\`vftable'` | 56 |
| HDSepEPSDriver | `?BeginLayer@HDSepEPSDriver@@UAEXXZ` — `public: virtual void __thiscall HDSepEPSDriver::BeginLayer(void)` | 65 |
| HDSepEPSDriver | `?EndLayer@HDSepEPSDriver@@UAEXXZ` — `public: virtual void __thiscall HDSepEPSDriver::EndLayer(void)` | 72 |
| HDSepEPSDriver | `?_Arc@HDSepEPSDriver@@UAEXNNN@Z` — `public: virtual void __thiscall HDSepEPSDriver::_Arc(double,double,double)` | 89 |
| HDSepEPSDriver | `?_Circle@HDSepEPSDriver@@UAEXN@Z` — `public: virtual void __thiscall HDSepEPSDriver::_Circle(double)` | 93 |
| HDSepEPSDriver | `?_CircleFill@HDSepEPSDriver@@UAEXN@Z` — `public: virtual void __thiscall HDSepEPSDriver::_CircleFill(double)` | 97 |
| HDSepEPSDriver | `?_DispImage@HDSepEPSDriver@@UAEFPADNNNN@Z` — `public: virtual short __thiscall HDSepEPSDriver::_DispImage(char *,double,double,double,double)` | 101 |
| HDSepEPSDriver | `?_DispMsi@HDSepEPSDriver@@UAEFPAVCMsiDB@@@Z` — `public: virtual short __thiscall HDSepEPSDriver::_DispMsi(class CMsiDB *)` | 106 |
| HDSepEPSDriver | `?_InitBrush@HDSepEPSDriver@@UAEXXZ` / `?_InitPen@HDSepEPSDriver@@UAEXXZ` — `public: virtual void __thiscall HDSepEPSDriver::_InitBrush(void)` / `_InitPen(void)` | 129 / 133 |
| HDSepEPSDriver | `?_Line@HDSepEPSDriver@@UAEXNNNNJ@Z` / `?_Line@HDSepEPSDriver@@UAEXUD_DOT@@0@Z` — `public: virtual void __thiscall HDSepEPSDriver::_Line(double,double,double,double,long)` / `_Line(struct D_DOT,struct D_DOT)` | 138 / 139 |
| HDSepEPSDriver | `?_LineTo@HDSepEPSDriver@@UAEXNN@Z` / `?_LineTo@HDSepEPSDriver@@UAEXUD_DOT@@@Z` — `public: virtual void __thiscall HDSepEPSDriver::_LineTo(double,double)` / `_LineTo(struct D_DOT)` | 144 / 145 |
| HDSepEPSDriver | `?_MoveTo@HDSepEPSDriver@@UAEXNN@Z` / `?_MoveTo@HDSepEPSDriver@@UAEXUD_DOT@@@Z` — `public: virtual void __thiscall HDSepEPSDriver::_MoveTo(double,double)` / `_MoveTo(struct D_DOT)` | 150 / 151 |
| HDSepEPSDriver | `?_PolyGon@HDSepEPSDriver@@UAEXPAUD_DOT@@PAJH@Z` — `public: virtual void __thiscall HDSepEPSDriver::_PolyGon(struct D_DOT *,long *,int)` | 155 |
| HDSepEPSDriver | `?_PolyLine@HDSepEPSDriver@@UAEXPAUD_DOT@@PAJH@Z` — `public: virtual void __thiscall HDSepEPSDriver::_PolyLine(struct D_DOT *,long *,int)` | 158 |
| HDSepEPSDriver | `?_SetOverprint@HDSepEPSDriver@@UAEXD@Z` — `public: virtual void __thiscall HDSepEPSDriver::_SetOverprint(char)` | 161 |
| HDSepEPSDriver | `?printepsf@HDSepEPSDriver@@IAAXPADZZ`, `?printps@HDSepEPSDriver@@IAAXPADZZ` — protected `void __cdecl ... (char *,...)` | 178 / 181 |
| HDSepEPSDriver | `?set_eps_color@HDSepEPSDriver@@IAEXHH@Z` — `protected: void __thiscall HDSepEPSDriver::set_eps_color(int,int)` | 186 |
| HDSepEPSDriver | `?get_PageNum@HDSepEPSDriver@@UAEHXZ` — `public: virtual int __thiscall HDSepEPSDriver::get_PageNum(void)` | 171 |
| HDSepEPSDriver | `?save_page@HDSepEPSDriver@@UAEXXZ` — `public: virtual void __thiscall HDSepEPSDriver::save_page(void)` | 184 |
| HDSepEPSDriver | `?set_page@HDSepEPSDriver@@UAEXH@Z` — `public: virtual void __thiscall HDSepEPSDriver::set_page(int)` | 188 |
| HDSepEPSDriver | `?set_range@HDSepEPSDriver@@UAEXUD_RECT@@@Z` — `public: virtual void __thiscall HDSepEPSDriver::set_range(struct D_RECT)` | 194 |
| HDSepEPSDriver | `?writebuf@HDSepEPSDriver@@IAEXHPAD@Z` — `protected: void __thiscall HDSepEPSDriver::writebuf(int,char *)` | 198 |
| HDHYEPSDriver | `??0HDHYEPSDriver@@QAE@ABV0@@Z` / `??0HDHYEPSDriver@@QAE@PAD@Z` — copy constructor / `public: __thiscall HDHYEPSDriver::HDHYEPSDriver(char *)` | 9 / 10 |
| HDHYEPSDriver | `??1HDHYEPSDriver@@UAE@XZ` — `public: virtual __thiscall HDHYEPSDriver::~HDHYEPSDriver(void)` | 29 |
| HDHYEPSDriver | `??4HDHYEPSDriver@@QAEAAV0@ABV0@@Z` — `public: class HDHYEPSDriver & __thiscall HDHYEPSDriver::operator=(class HDHYEPSDriver const &)` | 41 |
| HDHYEPSDriver | `??_7HDHYEPSDriver@@6B@` — `const HDHYEPSDriver::\`vftable'` | 53 |
| HDHYEPSDriver | `?writestring@HDHYEPSDriver@@UAEXNNNNPADFFNND@Z` — `public: virtual void __thiscall HDHYEPSDriver::writestring(double,double,double,double,char *,short,short,double,double,char)` | 200 |

`winout60.dll::HDEPSDriver` 仅为图形输出驱动（把已绘制的点线区写进 EPS/PS），不等于裁剪或投影；输出前必须先完成裁剪与坐标变换。A 类原型不替代对象布局、构造/初始化顺序及状态验证。

### Step 4：打印/位图导出

`prnout60.dll::_PRNRastPrintOut` ordinal 1 为 B 类、参数/返回未解码，不可调用直至反汇编确认。`MapGisBasCom1.dll::IMapPrintParam`（COM，各 getter/setter 均 HRESULT、`signature_status=decoded`）：`PageWidth` R8 getter/setter offset 28/32；`PageHeight` R8 36/40；`TranX` R8 44/48；`TranY` R8 52/56；`ScaleX` R8 60/64；`ScaleY` R8 68/72；`Angle` R8 76/80；`ModifyFlag` I2 84/88；各 getter 参数 `pVal: 类型 [out,retval]`，setter `?: 类型 [in]`。`FitToPage` offset 92、`AutoCheckPage` 96、`EditPrintParam` 100 均参数 `—`、返回 HRESULT、decoded；`EditPrintParam` 是交互入口，禁用。出图路径仅采用明确非交互、已确认的对象流程；失败删除 staging。

### Step 5：成果发布

EPS/PS 或标准成果先输出到临时 staging，独立检查文件非空、格式标识/解析及期望范围，成功后同目录 `os.replace`。失败关闭驱动、移除 staging 和 `.tmp`，不覆盖既有目标。

## 4. 弹窗风险与 `#32770` 看门狗覆盖矩阵

| 风险 | 禁用入口/策略 | 看门狗与失败处理 |
|---|---|---|
| 投影参数对话框 | `proj60.dll::IEllipPara::EditInProjByDlg`、`EditOutProjByDlg`、`EditEllipPara`、`EditCordTransPara`：均 COM unsupported、参数 `—`、返回 `?`、offset 未知；属于对话框入口，不可调用。 | 变换全程监视；出现窗口返回 `ERR_MODAL_DIALOG_BLOCKED`，丢弃副本/staging。 |
| 裁剪参数对话框 | `MapGisBasCom1.dll::IMapGis::InputFileName`（partial）、`SelDirectory`（decoded）、`DispErrorMsg`（契约状态逐项以第 6 节为准）等交互方法禁用；不调用任何未确认裁剪 UI。 | 显式给定路径/参数；异常窗口即失败。 |
| 图框/打印机设置 | `MapGisBasCom1.dll::IMapPrintParam::EditPrintParam`（decoded、offset 100、HRESULT、无参数）禁用；不打开图框/打印机设置窗口。 | 打印与 EPS 驱动执行期间持续监视。 |
| EPS 另存对话框 | `ToolKit.dll::CMapGisFileDialog`；`n60_oper.dll::_nInputFileName` #493（B）；`vbW60Area.dll::bInputFileName` #445（B）。 | 目标路径由调用方显式提供，唯一 staging 名；弹窗即失败。 |
| 进度条 | `GisDllEx.dll::ldCreateProgressBar` 系列（包括 `ldCreateProgressBar` #30、`ldEndProgressBar`、`ldSetProgressBarStep`，均 B 类）禁用。 | 宿主侧报告进度；`#32770` 全程监视。 |
| 覆盖确认/错误提示 | `vbW60Area.dll::bDispErrorMsg` #625（B）；`MapGisBasCom1.dll::IMapGis::InputFileName`、`SelDirectory`、`DispErrorMsg`；不调用 SDK 交互入口。 | 不向已存在目标直写；窗口出现即失败且保留目标。 |

以上符号均以《原生契约》第 6 节黑名单及对应导出/COM 表为证据；COM 方法的 `signature_status` 不因列入黑名单而改变，交互性也不意味着可调用。

## 5. B 类接口反汇编确认规范（P3 专用清单）

P3 B 类清单：`proj60.dll` 65 个 `[NONAME]` ordinal（5,7,8,9,10,11,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,50,51,52,53,66,67,68,70,71,72,73,74,80,81,82,83,85,86,87,88,90,100,101）；`W60PROJ4.dll` 10–13；`corcvt60.dll` 27 个（5,6,7,8,9,10,11,12,13,14,16,17,18,19,20,21,22,25,26,27,28,30,31,32,35,36,40）；`fram60.dll` 37 项（2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,30,32,35,36,37,38,39,40,41,42,43,45,46,50,51,55）；`w60anly.dll` `_ClipPnt` #7、`_ClipLin` #8、`_ClipReg` #9、`_ClipRegGraph` #10；`Topo60.dll::_ClipRegAsDrawFile` #37；`prnout60.dll::_PRNRastPrintOut` #1；`vbW60Anly.dll::bClipPnt` #115、`bClipLin` #116、`bClipReg` #117；`basroot.dll::rt_SetSysDir` #315、`rt_SetEnv` #314、`rt_GetEnv` #313、`rt_LoadEnv` #312。以上 B 类均未解码参数/返回值。`proj60.dll` 四个具名 `Dll*` 导出同样 B 类，但不是 ordinal-only 清单项。

对所有 B 类严格执行五步流程：
1. 匹配版本的 32 位 DLL 执行 `dumpbin /exports`，按符号/ordinal 记录 RVA；`[NONAME]` 不赋予名称。
2. 映射 RVA 至节内偏移，继续追踪跳板至实现。
3. `dumpbin /disasm` 检查序言、栈平衡、参数访问与 `ret N`，交叉确认调用约定。
4. 仅在授权/SLIB 门槛满足后，由 32 位隔离宿主对 `temp/` 副本做最小探活，监控超时、崩溃、栈哨兵和文件差异。
5. 证据不足、栈不平衡、结果不明或出现弹窗即标记不可用，清理副本/staging。

禁止凭名称猜参数。`proj60.dll::IEllipPara` 43 个 `unsupported` 方法、`MapGisBasCom1.dll::IAnalysis::ClipPnt`/`ClipLin`/`ClipReg`/`ClipRegGraph` 4 个 `partial` 方法均须重新解码 TypeLib 后才可用；当前不得调用。

## 6. 双引擎分工

- **V1 纯 Python 保留**：`inspect_layer`、`query_features`、`get_crs`、`export_standard`、只读 `topology_check`。P3 额外承担裁剪结果几何复核（点在多边形内判定）与坐标范围/投影参数只读比对；复核不冒充真机裁剪或投影。
- **32 位宿主**：仅 `hybrid` 且显式 `backend="sdk"` 负责真投影变换、真裁剪、EPS/PS 驱动输出，且仅在 ABI 确认后执行。
- P3 失败时 V1 `local`/`mock`/`bridge` 零回退；不得用 Python 近似投影、裁剪或输出伪装 SDK 成功。返回中应明确引擎与失败状态。

## 7. V2 发行收口要点（仅设计，不改代码）

- **版本兼容**：V1 纯 Python 能力表与 V2 原生能力表分别版本化，并声明格式/能力版本；原生能力不可用时可自动降级至适用的 V1 能力，但返回必须明确标注引擎与降级，不静默。P3 显式 SDK 操作失败按双引擎契约零回退。
- **打包与依赖**：随包提供独立 32 位 x86 宿主可执行文件及 Python 侧依赖/协议；MapGIS 6.7 运行时作为外部依赖声明，不随包分发 MapGIS 本体。明确声明运行前须具备合法 MapGIS 6.7 安装及授权，并确保 `DogServer67.exe` 已就绪；未就绪返回 `ERR_SDK_DONGLE_NOT_FOUND`，不加载模块。
- **文档收口章节标题（仅标题）**：README：`V2 双引擎能力与版本兼容`、`MapGIS 6.7 外部依赖与授权`、`32 位宿主安装与运行`、`错误码与降级标识`；AGENTS：`双引擎能力表版本策略`、`原生接口 ABI 放行门槛`、`样本隔离与原子发布`；HANDOFF：`P3 投影/裁剪/EPS ABI 状态`、`MVP 切片状态与证据`、`发行依赖与未决项`。
- **错误码总表**：`ERR_SDK_DONGLE_NOT_FOUND`、`ERR_MODAL_DIALOG_BLOCKED`、`ERR_WORKER_CRASHED_DUMP_CAPTURED`、`ERR_WORKER_SESSION_INVALID`、`ERR_BRIDGE_TIMEOUT`、`ERR_BRIDGE_UNAVAILABLE`、`ERR_BRIDGE_PROTOCOL`、`ERR_INVALID_ARGUMENT`、`ERR_INTERNAL` 均为既有模型；P1/P2/P3 的工作区打开/写入失败、投影通路未解码、裁剪通路未解码、EPS 生成/解析失败等操作阶段错误目前没有逐项专属既有码，标注为「建议新增，待与既有错误码模型对齐」，不得伪称已存在。
- **格式兼容与回退**：`.wp`/`.wt`/`.wl`/`.mpj` 输入输出格式版本在 V1 Reader、原生能力表和发行声明中分别记录；遇不支持版本时明确拒绝并返回兼容错误，不修改原件、不自动写成另一版本。V1 `export_standard` 仅处理其支持格式；不能将标准格式导出等同于 MapGIS 原生格式写回。

## 8. P3 最小可验证切片（MVP Slice）

- **A 切片（投影）**：从 `temp/p2_fixtures/` 或 `sdk/samples/` 选 `.WL`/`.WT`，复制到 `tmp_path`；先只读记录全部坐标范围，再经已 ABI 确认的投影通路变换，读回验证坐标落在预期量级。若通路未 ABI 确认，切片状态明确为「阻塞待 `IEllipPara` / ordinal 反汇编解码」，不得以 V1 近似变换冒充真机投影。
- **B 切片（裁剪）**：以明确图框矩形裁剪 `.WL` 副本，输出 staging；V1 读回核验要素数减少且全部要素落在框内。裁剪接口未确认则标注阻塞，不得用 V1 结果替代真机裁剪。
- **C 切片（EPS 出图）**：用已 A 类确认的 `HDEPSDriver` 将已完成裁剪的成果输出到 staging EPS；核验文件非空、含 `%!PS-Adobe` 头且可被解析，再原子发布。
- **成功判定（全部满足）**：0 弹窗卡死；`DogServer67.exe` 就绪；SLIB 读回 `D:\GIS\mapgis67\Slib`；几何复核通过；EPS 可解析；`os.replace` 原子发布且无 `.tmp` 残留；原样本 SHA-256 不变。任一项不满足即失败并清理 staging，不发布。
