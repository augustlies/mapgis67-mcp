# P1 拓扑/造区 C API 裸内存调用 —— 调研归档与止损记录

> 归档日期：2026-12-05（本轮环境日期）。归档原因：用户已拍板停止深挖拓扑/造区 C API 裸内存调用。适用范围：P1 原生 ABI 调研、失败矩阵与 v1.0 原生读回能力的历史边界；不作为继续试参、启动原生探针或改变纯 Python 架构的授权。

证据口径：本记录直接采用用户本轮派单 §1.1—§1.8 的实证与 §2 文档 A 的止损要求，不重新取证、不复查反编译产物。下文指令地址和反编译路径沿用派单；`docs/v2-p1-abi-notes.md`、`docs/v2-p1-com-surface.md` 是历史材料关联路径，未在本轮重新核对，其关联标注不替代用户给定的实证。无法由给定证据确定的语义均标为「未证实」。

## 1. 最终判定

P1 拓扑/造区 C API 裸内存调用停止深挖。v1.0 造区采用纯 Python（pymapgis + shapely）；原生内核仅保留二进制线提供的读回校验用途。具体输入、文件输出与验收口径见 `docs/v2-p1-python-region-contract.md`。

用户给定的二进制线 r40 矩阵有两个决定性结论：线类型下，`AutoLinkLine` 的 param2 分别为 node、tmp、空指针时均出现堆损坏 `0xC0000374`，因此这组三种 param2 选择不能解释或消除故障；区类型工作区载入 `.WL` 均超时，不能用区类型装线数据。故障更深层根因未证实，不把任何猜测登记为修复办法。（证据：用户派单 §1.4 的 r40 六组实测；历史关联：`docs/v2-p1-abi-notes.md`。）

## 2. 6 组实测矩阵（T0/T2 × node/tmp/0）

下表逐项采用用户给定的 r40 实测记录；原始数字、异常码和超时值的证据为用户派单 §1.4，历史关联路径为 `docs/v2-p1-abi-notes.md`。node 指内核链表节点，tmp 指调用方缓冲区，0 指空指针；破折号表示没有可记录的后续结果，不能解释成零要素。

| 组 | 类型码 T | param2 | `_OpenArea` | `_LoadAFile` | `lin_num` | `AutoLinkLine` | `reg_num` |
|---|---:|---|---|---|---:|---|---|
| T0_node | 0（线） | node | 1 | 1 | 3 | 堆损坏 `0xC0000374` | — |
| T0_tmp | 0（线） | tmp | 1 | 1 | 3 | 堆损坏 `0xC0000374` | — |
| T0_0 | 0（线） | 0 | 1 | 1 | 3 | 堆损坏 `0xC0000374` | — |
| T2_node | 2（区） | node | 1 | 超时 90s | — | — | — |
| T2_tmp | 2（区） | tmp | 1 | 超时 90s | — | — | — |
| T2_0 | 2（区） | 0 | 1 | 超时 90s | — | — | — |

结论仅限于这组输入和调用条件：`AutoLinkLine` 的堆损坏与上述 param2 选择无关；T=2 的区工作区不能承担本次 `.WL` 装载。不得把载入超时描述成造区成功，也不得把 `_OpenArea` 返回的标识值擅自解释成后续拓扑状态有效。

## 3. 双对象分工（链表节点 vs 调用方缓冲区）

这是本轮归档的核心结论：内核拥有的链表节点与调用方分配的缓冲区是两具不同对象，不能因为二者都参与工作区调用就互相替代。

| 对象 | 来源 | 持有字段 | 使用方 | 证据出处 |
|---|---|---|---|---|
| 链表节点 | `_OpenArea` 内核 `operator_new(0xF77)`，即 3959 字节 | `+0x00` 为 u16 ID；`+0x04` 为 prev；`+0x08` 为 next；`+0xACD` 为类型码；`+0xEB7` 为状态位 | `AutoLinkLine` 等拓扑函数所依赖的内核工作区状态 | `temp/rea-decomp/bas60/functions/0x10016fc0.c`；`100176EA`、`100176F2`、`100176F5`；ID 与 next 的匹配证据见 `temp/rea-decomp/bas60/functions/0x10016b90.c` |
| 调用方缓冲区 | 调用方分配 | `+0x0E` 为 ai；`+0x10` 为 is_open | `_LoadAFile` 从此处取得 ai | 用户派单 §1.2 给定的 `_LoadAFile` 伪代码；`AttachArea` 的 RVA `0x64D0` 字段写入指令；历史关联 `docs/v2-p1-abi-notes.md` |

`temp/rea-decomp/bas60/functions/0x10016fc0.c` 的给定伪代码片段为：

```c
piVar9 = operator_new(0xf77);
for (iVar22 = 0x3dd; iVar22 != 0; iVar22--) { ... }
*(char *)((int)piVar9 + 0xacd) = (char)param_3;
*(short *)((int)piVar9 + 0xace) = param_3;
*(byte *)((int)piVar9 + 0xeb7) &= 0xe1;
```

该片段记录分配、清零、类型字段写入与状态位清理；省略号仅沿用用户给定的循环体截取，不推断循环体内容。`100176EA: mov dword ptr [0x1008D898], ebx` 将分配结果登记为链表头；`100176F2 mov [ebx+4],edx` 与 `100176F5 mov [ebx+8],eax` 对应 prev/next。（证据：上述反编译文件与用户给定的同地址汇编。）

`FUN_10016b90(short ai)` 在 `param_1 < 1` 时返回 0；否则遍历 `DAT_1008d898`，通过 `*psVar1 == param_1` 匹配 ID，再以 `psVar1 = *(short**)(psVar1 + 4)` 取下一条，即按字节偏移 `+8` 读取 next。（证据：`temp/rea-decomp/bas60/functions/0x10016b90.c`。）

`_LoadAFile` 给定伪代码为 `FUN_1001bfe0(param_1, CONCAT22(..., *(undefined2 *)(this + 0xe)), ...)`。其对 this 的使用仅为读取 `this+0x0E`；不能由装载成功推断调用方缓冲区拥有链表节点的其余状态。（证据：用户派单 §1.2 的伪代码摘录；被调用地址 `1001BFE0`；历史关联 `docs/v2-p1-abi-notes.md`。）

## 4. 三个造区函数的最终参数形态（禁止再试）

参数编号按用户给定的最终 ABI 解释登记，不再重新试参。下表所有 RVA、栈偏移、返回清栈量与容量常量均以右列指令为证据。

| 函数 | RVA | 最终参数形态 | 关键证据与边界 |
|---|---|---|---|
| `AutoLinkLine` | `0xFA20` | `(id, this, dbl_lo, dbl_hi, 0, 0)`；6 参；`ret 18h` | `1000FA28 mov edi,[esp+9Ch]` = p2；`1000FA41 [esp+ACh]` = p4；`1000FA48 [esp+A8h]` = p3；`1000FA4F [esp+A0h]` = p1；`10012BFA fld qword ptr [ebp+10h]` 证明 p3+p4 合成一个 double。p2 的命名不构成再次替换它的授权。 |
| `_TopoCheck` | `0xD020` | `(id, errbuf_58000)`；2 参；`ret 8` | `1000D106 mov edx,[esp+40B4h]` = p2；`1000D10D lea ecx,[ebx*8]`、`1000D118 sub ecx,ebx`、`1000D11A add edx,ebx`、`1000D11C lea ecx,[edx+ecx*4]` 给出 `p2+29*ebx`；`1000D11F mov byte ptr [ecx],al` 写记录；`cmp ebx,7D0h` 给出 2000 条上限，缓冲容量为 `29 × 2000 = 58000` 字节。 |
| `_AutoMakeRegion` | `0x1A6F0` | `(id, refptr_16b, p3, p4, outbuf, 0)`；6 参；`ret 18h` | `1001A6FE mov esi,[ebp+18h]` = p5；`1001A950–1001A96E` 读取 P+0、P+4、P+8、P+0xC，对应 16 字节引用块；`100145DD fld qword [ebp+18h]` 与 `1001460D fld qword [ebp+10h]` 记录两个 double 的读取。p3/p4 语义未证实，outbuf 完整布局未证实。 |

全库无 `call 1001A6F0`、无内部调用方，`_AutoMakeRegion` 的调用参数必须由外部构造；这项结论直接采用用户派单 §1.1 的全库调用检索结果，不在本轮重复检索，也不据此猜测 p3/p4。（证据锚点：目标地址 `1001A6F0`；历史关联 `docs/v2-p1-abi-notes.md`。）

相关工作区签名同时冻结：`short __thiscall C60_WorkArea::_OpenArea(short, short, short)`，3 个显式参数、`ret 0Ch`；修饰名由 `?_OpenArea@C60_WorkArea@` 与 `@QAEFFFF@Z` 拼接而成，中间保留两个连续的 @；其中第一个 `F` 为返回类型 short。证据是用户派单 §1.1 的 `undname` 结果及内核路径 `temp/rea-decomp/bas60/functions/0x10016fc0.c`，不能按四个 short 参数处理。

装载和保存形态分别为 `_LoadAFile(this, path, "", "", "")`、`_SaveAFile(this, path, "", "", "")`；this 表示对象上下文，path 后三个显式字符串对应 DSN、LOG、PSW，空串可行。（证据：用户派单 §1.1；历史关联 `docs/v2-p1-abi-notes.md`；COM 对应关系关联 `docs/v2-p1-com-surface.md`。）

## 5. 类型码表与 obj+0xACD 的合法取值

| 类型码 | 文件类型 | 证据出处 |
|---:|---|---|
| 0 | `.WL` | 用户派单 §1.3 类型码实证；历史关联 `docs/v2-p1-abi-notes.md` |
| 1 | `.WT` | 用户派单 §1.3 类型码实证；历史关联 `docs/v2-p1-abi-notes.md` |
| 2 | `.WP` | 用户派单 §1.3 类型码实证；历史关联 `docs/v2-p1-abi-notes.md` |
| 4 | `.WN` | 用户派单 §1.3 类型码实证；历史关联 `docs/v2-p1-abi-notes.md` |
| 7 | `.WB` | 用户派单 §1.3 类型码实证；历史关联 `docs/v2-p1-abi-notes.md` |
| 8 | `.DB` | 用户派单 §1.3 类型码实证；历史关联 `docs/v2-p1-abi-notes.md` |
| 9 | `.MPJ` | 用户派单 §1.3 类型码实证；历史关联 `docs/v2-p1-abi-notes.md` |
| 64 | `.AR` | 用户派单 §1.3 类型码实证；历史关联 `docs/v2-p1-abi-notes.md` |

`obj+0xACD` 恒为 0 是合法的线类型，不是异常。`1005004E` 读取类型码后，`==0`、`==2`、`==4` 均走正常路径；不能把该字段为 0 当作未初始化的证据。（证据：`1005004E` 及用户派单 §1.3；类型写入证据：`temp/rea-decomp/bas60/functions/0x10016fc0.c`。）

## 6. COM 面结论（IAi / IWorkArea / WorkArea coclass）

下表 IID、CLSID、oVft、类型标志、类型数量与 HRESULT 全部采用用户派单 §1.6 的类型库枚举和创建实测；历史材料关联路径为 `docs/v2-p1-com-surface.md`。本轮不重新枚举类型库、不创建对象、不注册组件。

| 对象 | 标识或槽位 | 结论 |
|---|---|---|
| `IAi` | IID `{38353229-EC9D-4711-B0DA-7B1287D1C3A4}`；`ai` PROPERTYPUT 的 oVft=56；`Attach(ai:VT_I2, freeAiFlg:VT_I2)` 的 oVft=64；`Detach` 的 oVft=72 | 无 `Load`，不能把 `IAi` 当作加载文件接口。 |
| `IWorkArea` | IID `{11257910-7E9C-4B29-8D35-4E2613C732C9}`；`Load` oVft=208；`Save` oVft=216；`SaveAs` oVft=224；`Clear` oVft=232 | `Load(fName:BSTR, szDSN:BSTR, szLOG:BSTR, szPSW:BSTR)` 为 4 BSTR；`Save` 同为 4 BSTR，与原生 `_LoadAFile` / `_SaveAFile` 的路径、DSN、LOG、PSW 形态对应。 |
| `WorkArea` coclass | CLSID `{3ECB6564-8DC5-4480-93F2-0FFDFF1132A9}`；`type_flags=0`；`DllGetClassObject` 返回 `CLASS_E_CLASSNOTAVAILABLE`（`0x80040111`） | 在用户枚举的 270 个类型里，只有 `WorkArea` 实现 `IWorkArea`；该 coclass 不可创建。 |
| `VectWorkArea` | 接口为 `IVectWorkArea` | 不能将其替代为实现 `IWorkArea` 的 coclass。 |

oVft 保留为用户给定的类型库字节偏移，不改写成未经证实的槽位编号。`type_flags=0` 与创建失败作为本对象的联合证据登记，不外推成所有 COM 对象的通用创建规则。

## 7. 版本演进与不能套用的老版本签名

实证：`C50_WorkArea`、`C4x_WorkArea`、`Cdos_WorkArea` 的 `_OpenArea` 首参为 `CMapGisFile*`，不能套用到 C60 的三个 short 参数签名。（证据：用户派单 §1.7 的老版本签名结论；历史关联 `docs/v2-p1-abi-notes.md`；C60 内核关联 `temp/rea-decomp/bas60/functions/0x10016fc0.c`。）

实证：`0x4460` 对应 C60，`0x4405` 对应 C50。（证据：用户派单 §1.7 的 `FUN_10036680` 实证，指令/函数地址 `10036680`。）

未证实：`param_3` 疑为版本类型码。将 `param_3` 写入类型字段的行为有证据，但「版本类型码」这一完整语义未证实；不得据此改写 C60 参数契约或开展新的组合尝试。（字段写入出处：`temp/rea-decomp/bas60/functions/0x10016fc0.c`；未证实判断来源：用户派单 §1.7。）

## 8. 已排除的假设（AttachArea / 100505D0 / 0x65C0）

| 对象 | 给定指令或伪代码 | 已排除的解释 |
|---|---|---|
| `AttachArea`，RVA `0x64D0` | `mov eax,4460h`；`mov byte [ecx+10h],0`；`mov word [ecx+4],ax`；`mov word [ecx+6],ax`；`mov ax,[esp+4]`；`mov word [ecx+0Eh],ax`；`ret 4` | 只写字段，无任何 call；不能视为内部链表注册或额外初始化入口。 |
| `100505D0` | 调用 `10016B90(ai)` 查表；`mov al,[eax+9Dh]`；`not al`；`shr al,3`；`and al,1`；`ret 4` | 纯 getter，不写链表。 |
| 匿名函数，RVA `0x65C0` | `mov ax,[ecx+0Eh]`；`push eax`；`call 100505D0`；`ret` | 只是查状态，不是 `AttachArea`；后者地址为 RVA `0x64D0`。 |

本节各地址与立即数的证据就是用户派单 §1.5 给定的同地址指令；查表逻辑对应 `temp/rea-decomp/bas60/functions/0x10016b90.c`。三项均归档为排除项，不再把 getter 或字段赋值包装成初始化探针。

## 9. 不要重试清单

- 不再调用 `vbW60Area.dll` 的 `b*` 桩探索造区；它们是交互式 GUI 入口，会弹出 `#32770` 对话框。（证据：用户派单 §2 文档 A 第 9 节给定的历史现象；历史关联 `docs/v2-p1-abi-notes.md`。）
- 不再枚举 `bOpenArea` 的 arg1/arg2 组合；`arg1=0/1/256` 全部试过，不因换一个 arg2 再启动同类尝试。已试 arg2 的完整取值集合未证实，不伪造枚举记录。（证据：用户派单 §2 文档 A 第 9 节；历史关联 `docs/v2-p1-abi-notes.md`。）
- 不再尝试创建 COM `WorkArea` coclass；该对象 `type_flags=0`，创建实测为 `CLASS_E_CLASSNOTAVAILABLE`（`0x80040111`）。（证据：用户派单 §1.6；历史关联 `docs/v2-p1-com-surface.md`。）
- 不再对 `AutoLinkLine` 尝试任何新的 param2；node/tmp/0 全部堆损坏 `0xC0000374`，不以重新分配缓冲区或换指针延续试参。（证据：用户派单 §1.4 的 r40 六组矩阵；历史关联 `docs/v2-p1-abi-notes.md`。）
- 不再用类型码 T=2 的区工作区装载 `.WL`；给定三组均在 `_LoadAFile` 阶段超时 90s。（证据：用户派单 §1.4；历史关联 `docs/v2-p1-abi-notes.md`。）
- 不再重试本记录冻结的三个造区函数参数形态，不猜测 `_AutoMakeRegion` 的 p3/p4，不套用老版本 `_OpenArea(CMapGisFile*, ...)`，不将状态 getter 当作初始化入口。（证据：`1000FA28`、`1000D106`、`1001A6FE`、`100505D0`；老版本签名来源为用户派单 §1.7，历史关联 `docs/v2-p1-abi-notes.md`。）

## 10. 仍然可用的成果（32 位宿主 / SLIB / _LoadAFile 读回）

历史可用成果为「32 位宿主 + SLIB 注入 + 免注册激活 + 原生 `_LoadAFile` 读回」：`rect3.WL` 读出 3 条线，`00_图列.WL` 读出 92 条线。（证据：用户派单 §1.8 的读回结果；样本关联路径：`temp/p1_fixtures/minimal/rect3.WL`、`temp/p1_fixtures/00_图列.WL`；历史关联 `docs/v2-p1-abi-notes.md`。）

这些成果仅支持原生文件读回校验，不证明原生造区可用。32 位宿主等机制属于历史校验端，不进入纯 Python 单进程服务依赖；v1.0 的原生读回由二进制线提供 `verify_native_readback(path)` 验收入口，其定义位置和返回结构未证实。本轮只归档，不启动宿主、MapEnv.exe、DogServer67 或任何原生探针。
