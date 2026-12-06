# V2 P1 B 类接口 ABI 确认笔记

> 状态：静态反汇编 ABI 判定，不代表运行时输入、对象状态或副作用已验证。取证日期：2026-12-04。工具：Microsoft COFF/PE Dumper 14.44.35230.0、Microsoft C++ Name Undecorator。原始取证位于 `temp/abi/`。

## 0. 取证对象与工具链

`sha256sum` 基线核对（均一致）：

| DLL | SHA-256 |
|---|---|
| Topo60.dll | `55dae2f72b67d04dbf78791cfd3fe1c4ee65dc93455a325902979de104363ef1` |
| w60anly.dll | `366eb30cd8d2aee5316eb03d9e8e32edf1ff2d97bf153378430ec9d9f9974762` |
| vbW60Anly.dll | `4b99a8694c6f87606227ad8bba0bd5f291d2fea6e05fa1f288ea5454479150a1` |
| basroot.dll | `d1109d09d3708911a68a490fc86d64e8fbf30b3f53a7ffce8de2241ec5cc36ba` |
| bas60.dll | `440fc0d0c1ace6fc222cbdebfab600ed4b1f9eb56e8e98db4928f4f3690bba2b` |

`dumpbin /exports` 的 PE 地址为 image base `0x10000000` 加 RVA；反汇编地址均为 image address。判定口径仅为参数槽、清栈出口和调用约定静态证据；“可安全调用（静态 ABI 证据充分）”不宣称运行时语义已验证。调用要点中的返回值、对象状态、UI/副作用风险均需在运行验证时处理，不作为 ABI 否决项。

## 1. 结论总表

| 符号 | DLL | ordinal | RVA | 调用约定 | 参数栈字节 | 清栈方 | 返回寄存器 | 出口指令 | 判定 |
|---|---|---:|---:|---|---:|---|---|---|---|
| `_Topo` | Topo60.dll | 20 | 0xF900 | `__stdcall` | 16 | 被调者 | 未确定 | `1000FA12: ret 10h` + nop | 可安全调用（静态 ABI 证据充分） |
| `_TopoCheck` | Topo60.dll | 6 | 0xD020 | 未确定 | 未确定 | 多种出口 | 未确定 | `1000D054: C2 08 00 ret 8`; `1000D4C3: C3 ret` | 不可调用 / 证据不足 |
| `_AutoMakeRegion` | Topo60.dll | 19 | 0x1A6F0 | 未确定 | 未唯一折算 | 多种出口 | 未确定 | `1001A72F: C2 18 00 ret 18h`; `1001ABA5: C3 ret` | 不可调用 / 证据不足 |
| `_AutoSearchPoly` | Topo60.dll | 7 | 0xBEE0 | 未确定 | 动态 ESP，未唯一折算 | 多种出口 | 未确定 | `1000BF1F: C2 08 00 ret 8`; `1000C2D5: C3 ret` | 不可调用 / 证据不足 |
| `AutoLinkLine` | Topo60.dll | 36 | 0xFA20 | 未确定 | 未确定 | 被调者（ret 18h） | 未确定 | `1000FFF6: C2 18 00 ret 18h` | 不可调用 / 证据不足 |
| `SortArcLst` | Topo60.dll | 41 | 0xBDE0 | `__stdcall` | 8 | 被调者 | 未确定 | `1000BDF7: C2 08 00 ret 8` | 可安全调用（静态 ABI 证据充分） |
| `_ItsafCrossCheck` | Topo60.dll | 10 | 0xF200 | `__stdcall` | 16 | 被调者 | 未确定 | `1000F23E: ret 10h`; `1000F245: ret 10h` + nop | 可安全调用（静态 ABI 证据充分） |
| `_ItsafCrossClip` | Topo60.dll | 11 | 0x1AF90 | 未确定 | 未唯一折算 | 多种出口 | 未确定 | `1001B214: C2 14 00 ret 14h`; `1001B250: C3 ret` | 不可调用 / 证据不足 |
| `_CleanNode` | Topo60.dll | 14 | 0xF480 | `__stdcall` | 12 | 被调者 | 未确定 | `1000F4B0: ret 0Ch`; `1000F4C9: ret 0Ch` + nop | 可安全调用（静态 ABI 证据充分） |
| `CreateLabel` | Topo60.dll | 35 | 0xC9F0 | `__stdcall` | 12 | 被调者 | 未确定 | `1000CA1D: C2 0C 00 ret 0Ch` | 可安全调用（静态 ABI 证据充分） |
| `CaculateLabel` | Topo60.dll | 64 | 0xCE70 | `__stdcall` | 20 | 被调者 | 未确定 | `1000D01C: C2 14 00 ret 14h` | 可安全调用（静态 ABI 证据充分） |
| `CombinLabelArea` | Topo60.dll | 66 | 0x13A30 | 未确定 | 未唯一折算 | 未确定 | 未确定 | `10013D76: C3 ret` | 不可调用 / 证据不足 |
| `AttCombine` 构造 | Topo60.dll | 73 | 0x1120 | `__thiscall` | 20 | 被调者 | EAX（this） | `100011A3: C2 14 00 ret 14h` | 可安全调用（静态 ABI 证据充分） |
| `AttCombine::CombineAtt` | Topo60.dll | 77 | 0x11D0 | 未确定 | 不同出口 | 未确定 | 未确定 | `1000130B: C2 10 00 ret 10h`; `100013BC: C3 ret` | 不可调用 / 证据不足 |
| `_ReBuildRegTopDat` | w60anly.dll | 100 | 0xCD80 | `__stdcall` | 4 | 被调者 | AX 有测试/清零 | `1000CD94: C2 04 00 ret 4` | 可安全调用（静态 ABI 证据充分） |
| `_OverlayRegReg` | w60anly.dll | 2 | 0xCC80 | `__stdcall` | 16 | 被调者 | AX 有测试 | `1000CCA5: C2 10 00 ret 10h` | 可安全调用（静态 ABI 证据充分） |
| `_NewOverlayRegReg` | w60anly.dll | 101 | 0xCDD0 | `__stdcall` | 44 | 被调者 | 未确定 | `1000CEA5: ret 2Ch` + nop | 可安全调用（静态 ABI 证据充分） |
| `bOverlayRegReg` | vbW60Anly.dll | 109 | 0x12E0 | `__stdcall` | 16 | 被调者 | EAX（包装返回） | `100012F9: C2 10 00 ret 10h` | 可安全调用（静态 ABI 证据充分） |
| `bOverlayLinReg` | vbW60Anly.dll | 110 | 0x1300 | `__stdcall` | 16 | 被调者 | EAX（包装返回） | `10001319: C2 10 00 ret 10h` | 可安全调用（静态 ABI 证据充分） |
| `bOverlayPntReg` | vbW60Anly.dll | 111 | 0x1320 | `__stdcall` | 16 | 被调者 | EAX（包装返回） | `10001339: C2 10 00 ret 10h` | 可安全调用（静态 ABI 证据充分） |
| `bOverlayPntLin` | vbW60Anly.dll | 112 | 0x1340 | `__stdcall` | 16 | 被调者 | EAX（包装返回） | `10001359: C2 10 00 ret 10h` | 可安全调用（静态 ABI 证据充分） |
| `bOverlayRegPnt` | vbW60Anly.dll | 113 | 0x1360 | `__stdcall` | 16 | 被调者 | EAX（包装返回） | `10001379: C2 10 00 ret 10h` | 可安全调用（静态 ABI 证据充分） |
| `bOpenArea` | vbW60Area.dll | 133 | 0x3270 | `__stdcall` | 8 | 被调者 | EAX（语义待验证） | `1000327F: C2 08 00 ret 8` | 可安全调用（静态 ABI 证据充分） |
| `bCloseArea` | vbW60Area.dll | 152 | 0x3530 | `__stdcall` | 4 | 被调者 | EAX（语义待验证） | `1000353A: C2 04 00 ret 4` | 可安全调用（静态 ABI 证据充分） |
| `bLoadFile` | vbW60Area.dll | 155 | 0x3560 | `__stdcall` | 4 | 被调者 | EAX（语义待验证） | `1000356A: C2 04 00 ret 4` | 可安全调用（静态 ABI 证据充分） |
| `bSaveFile` | vbW60Area.dll | 159 | 0x35E0 | `__stdcall` | 8 | 被调者 | EAX（语义待验证） | `100035EF: C2 08 00 ret 8` | 可安全调用（静态 ABI 证据充分） |
| `bSaveFileAs` | vbW60Area.dll | 160 | 0x3600 | `__stdcall` | 8 | 被调者 | EAX（语义待验证） | `1000360F: C2 08 00 ret 8` | 可安全调用（静态 ABI 证据充分） |
| `bRegAskToArea` | vbW60Area.dll | 555 | 0x9040 | `__stdcall` | 20 | 被调者 | EAX | `1000905E: ret 14h` | 可安全调用（静态 ABI 证据充分） |
| `bRegAskRegToArea` | vbW60Area.dll | 556 | 0x8FC0 | `__stdcall` | 16 | 被调者 | EAX | `10008FD9: ret 10h` | 可安全调用（静态 ABI 证据充分） |
| `bRegAskLinToArea` | vbW60Area.dll | 557 | 0x8FE0 | `__stdcall` | 16 | 被调者 | EAX | `10008FF9: ret 10h` | 可安全调用（静态 ABI 证据充分） |
| `bRegAskPntToArea` | vbW60Area.dll | 558 | 0x9000 | `__stdcall` | 16 | 被调者 | EAX | `10009019: ret 10h` | 可安全调用（静态 ABI 证据充分） |
| `bRegAskNetToArea` | vbW60Area.dll | 559 | 0x9020 | `__stdcall` | 16 | 被调者 | EAX | `10009039: ret 10h` | 可安全调用（静态 ABI 证据充分） |
| `bRegAskToList` | vbW60Area.dll | 560 | 0x9070 | `__stdcall` | 24 | 被调者 | EAX | `10009091: ret 18h`; `100090E7: ret 18h` | 可安全调用（静态 ABI 证据充分） |
| `bRegAskRegToList` | vbW60Area.dll | 561 | 0x90F0 | `__stdcall` | 20 | 被调者 | EAX | `10009110: ret 14h` | 可安全调用（静态 ABI 证据充分） |
| `bRegAskLinToList` | vbW60Area.dll | 562 | 0x9120 | `__stdcall` | 20 | 被调者 | EAX | `10009140: ret 14h` | 可安全调用（静态 ABI 证据充分） |
| `bRegAskPntToList` | vbW60Area.dll | 563 | 0x9150 | `__stdcall` | 20 | 被调者 | EAX | `10009170: ret 14h` | 可安全调用（静态 ABI 证据充分） |
| `bRegAskNetToList` | vbW60Area.dll | 564 | 0x9180 | `__stdcall` | 20 | 被调者 | EAX | `100091A0: ret 14h` | 可安全调用（静态 ABI 证据充分） |
| `rt_SetSysDir` | basroot.dll | 315 | 0xB190 | `__cdecl` | 0 | 调用方 | 未确定 | `1000B1F1: ret`; `1000B201: ret` + nop | 可安全调用（静态 ABI 证据充分） |
| `rt_SetEnv` | basroot.dll | 314 | 0xB110 | `__cdecl` | 0 | 调用方 | 未确定 | `1000B171: ret`; `1000B181: ret` + nop | 可安全调用（静态 ABI 证据充分） |
| `rt_GetEnv` | basroot.dll | 313 | 0xB0F0 | `__cdecl` | 0 | 调用方 | EAX（语义待验证） | `1000B10A: C3 ret` | 可安全调用（静态 ABI 证据充分） |
| `rt_LoadEnv` | basroot.dll | 312 | 0xAE40 | `__stdcall` | 4 | 被调者 | EAX（语义待验证） | `1000B0DE: C2 04 00 ret 4` | 可安全调用（静态 ABI 证据充分） |
| `C60_WorkArea::_Cvt_Lin` | bas60.dll | 809 | 0x3A90 | `__thiscall` | 16 | 被调者 | AX（short） | `10003AC7: C2 10 00 ret 10h`；另有同值出口 | 可安全调用（静态 ABI 证据充分） |

## 2. Topo60.dll 逐项分析

函数边界以 `Topo60.exports.txt` 的 RVA 为锚点，并在 `Topo60.disasm.txt` 中检索对应 image address，出口取该目标代码范围内实际列出的 ret 行。静态 ABI 足够项包括 SortArcLst、CreateLabel、CaculateLabel、AttCombine 构造，以及第 6 轮按所有出口恢复字节数一致性修订的条目。多出口数量本身不构成否决；只有恢复字节数冲突或函数边界/参数槽证据确实不足才保留阻塞。

| 符号 | 参数/出口依据 | 判定与调用要点 |
|---|---|---|
| `_Topo` | `1000FA12: ret 10h` + nop；参数清理立即数为 16 字节。 | 可安全调用（静态 ABI 证据充分）；stdcall，16 字节。 |
| `_TopoCheck` | `1000D054: C2 08 00 ret 8`；同一地址锚定范围另见 `1000D4C3: C3 ret`。 | 不可调用 / 证据不足；清栈出口存在不同值，不能归一到唯一参数槽。 |
| `_AutoMakeRegion` | `1001A72F: C2 18 00 ret 18h`，`1001ABA5: C3 ret`；入口 `and esp,0FFFFFFF8h` 后按 `[ebp+18h]` 访问。 | 不可调用 / 证据不足；对齐后参数访问/多出口无法唯一折算。 |
| `_AutoSearchPoly` | `1000BF1F: C2 08 00 ret 8`；另见 `1000C2D5: C3 ret`；函数入口含动态 ESP 调整。 | 不可调用 / 证据不足；无法唯一折算参数槽。 |
| `AutoLinkLine` | `1000FFF6: ret 18h`、`10010004: ret 18h`；两出口均恢复 24 字节。 | 可安全调用（静态 ABI 证据充分）；stdcall，24 字节。 |
| `SortArcLst` | 入口读取 `[esp+8]`，出口 `1000BDF7: C2 08 00 ret 8`。 | 可安全调用（静态 ABI 证据充分）；两 4 字节参数，stdcall；参数语义和返回值需运行时验证。 |
| `_ItsafCrossCheck` | `1000F23E: ret 10h`、`1000F245: ret 10h`；均恢复 16 字节。 | 可安全调用（静态 ABI 证据充分）；stdcall，16 字节。 |
| `_ItsafCrossClip` | `1001B214: C2 14 00 ret 14h`，另见 `1001B250: C3 ret`；入口有调整 ESP 后的高偏移访问。 | 不可调用 / 证据不足；参数槽无法唯一折算且出口不一。 |
| `_CleanNode` | `1000F4B0: ret 0Ch`、`1000F4C9: ret 0Ch`；均恢复 12 字节。 | 可安全调用（静态 ABI 证据充分）；stdcall，3 个参数槽/12 字节。 |
| `CreateLabel` | `[ebp+8]` 起的参数访问；`1000CA1D: C2 0C 00 ret 0Ch`。 | 可安全调用（静态 ABI 证据充分）；3 个 4 字节参数，stdcall。 |
| `CaculateLabel` | `1000D01C: C2 14 00 ret 14h`；该目标范围内参数槽访问与 20 字节清栈吻合。 | 可安全调用（静态 ABI 证据充分）；5 个 4 字节参数，stdcall。 |
| `CombinLabelArea` | `10013D76: C3 ret`；函数范围内 ESP 相对访问涉及局部栈/压栈。 | 不可调用 / 证据不足；不能唯一推算参数数及调用方清栈字节。 |
| `AttCombine` 构造 | ECX 保存 this，五个 short 栈参数；`100011A3: C2 14 00 ret 14h`。 | 可安全调用（静态 ABI 证据充分）；this 在 ECX，5 个 4 字节槽（实际类型为 short），被调者清理。 |
| `AttCombine::CombineAtt` | `1000130B: C2 10 00 ret 10h` 与 `100013BC: C3 ret`。 | 不可调用 / 证据不足；不同清栈出口无法唯一归属。 |

## 3. w60anly.dll 逐项分析

边界锚点为 `w60anly.exports.txt` 中目标 RVA，出口逐条来自 `w60anly.disasm.txt`。

| 符号 | 出口与参数依据 | 判定与调用要点 |
|---|---|---|
| `_ReBuildRegTopDat` | `[esp+8]` 在入口保存 ESI 后对应一个参数；`1000CD94: C2 04 00 ret 4`。 | 可安全调用（静态 ABI 证据充分）；一个 4 字节参数，stdcall；AX 的业务含义运行时验证。 |
| `_OverlayRegReg` | 入口保存 ESI/EDI 后读取 `[esp+0Ch]`，另见参数槽；`1000CCA5: C2 10 00 ret 10h`。 | 可安全调用（静态 ABI 证据充分）；四个 4 字节槽，stdcall；AX 返回语义运行时验证。 |
| `_NewOverlayRegReg` | 目标范围出口 `1000CEA5: C2 2C 00 ret 2Ch`；入口含 `sub esp,40h`、保存寄存器和高偏移访问。 | 不可调用 / 证据不足；局部 ESP/保存寄存器偏移下参数数无法唯一折算。 |

## 4. vbW60Anly.dll 逐项分析

五个导出均读取 `[esp+8]`、`[esp+0Ch]`、`[esp+10h]`，包装序列还访问第四槽；各包装体以其下一导出 RVA 为范围边界。每个出口明确清理 16 字节，因此均为 stdcall 四个 4 字节栈参数。

| 符号 | 出口指令 | 判定与调用要点 |
|---|---|---|
| `bOverlayRegReg` | `100012F9: C2 10 00 ret 10h` | 可安全调用（静态 ABI 证据充分）；四参数。 |
| `bOverlayLinReg` | `10001319: C2 10 00 ret 10h` | 可安全调用（静态 ABI 证据充分）；四参数。 |
| `bOverlayPntReg` | `10001339: C2 10 00 ret 10h` | 可安全调用（静态 ABI 证据充分）；四参数。 |
| `bOverlayPntLin` | `10001359: C2 10 00 ret 10h` | 可安全调用（静态 ABI 证据充分）；四参数。 |
| `bOverlayRegPnt` | `10001379: C2 10 00 ret 10h` | 可安全调用（静态 ABI 证据充分）；四参数。 |

调用要点：包装返回值按 EAX 观察，但布尔/错误码语义未确认；对象、输入有效性及 DLL 内部调用副作用需运行时验证，不影响 ABI 判定。

## 5. vbW60Area.dll 补充

五项均为静态 ABI 证据充分。对应出口行来自 `vbW60Area.disasm.txt` 的导出 RVA 函数体；函数包装形态中读取参数槽并转发。

| 符号 | 参数/出口指令 | 判定与调用要点 |
|---|---|---|
| `bOpenArea` | `[esp+4]`、`[esp+8]`；`1000327F: C2 08 00 ret 8`。 | 可安全调用（静态 ABI 证据充分）；stdcall，2 个 4 字节参数。 |
| `bCloseArea` | `[esp+4]`；`1000353A: C2 04 00 ret 4`。 | 可安全调用（静态 ABI 证据充分）；stdcall，1 个 4 字节参数。 |
| `bLoadFile` | `[esp+4]`；`1000356A: C2 04 00 ret 4`。 | 可安全调用（静态 ABI 证据充分）；stdcall，1 个 4 字节参数。 |
| `bSaveFile` | `[esp+4]`、`[esp+8]`；`100035EF: C2 08 00 ret 8`。 | 可安全调用（静态 ABI 证据充分）；stdcall，2 个 4 字节参数。 |
| `bSaveFileAs` | `[esp+4]`、`[esp+8]`；`1000360F: C2 08 00 ret 8`。 | 可安全调用（静态 ABI 证据充分）；stdcall，2 个 4 字节参数。 |

返回值语义、路径/工作区状态及调用的运行时副作用属于调用要点，不能据静态 ABI 推定。

## 6. basroot.dll 逐项分析（含 rt_LoadEnv 与 P0 基准比对）

| 符号 | 出口与参数证据 | 判定与调用要点 |
|---|---|---|
| `rt_SetSysDir` #315 | `1000B1F1: ret`、`1000B201: ret`，均恢复 0 字节。 | 可安全调用（静态 ABI 证据充分）；零栈参数，cdecl。 |
| `rt_SetEnv` #314 | `1000B171: ret`、`1000B181: ret`，均恢复 0 字节。 | 可安全调用（静态 ABI 证据充分）；零栈参数，cdecl。 |
| `rt_GetEnv` #313 | 无入口参数读取；`1000B10A: C3 ret`。 | 可安全调用（静态 ABI 证据充分）；零栈参数，cdecl；返回值语义运行时验证。 |
| `rt_LoadEnv` #312 | RVA 0xAE40；`1000AE40: 8B 4C 24 04 mov ecx,[esp+4]`；`1000B0DE: C2 04 00 ret 4`。 | 可安全调用（静态 ABI 证据充分）；一个 4 字节参数，stdcall。 |

`rt_LoadEnv` 与 P0 基准比对：取证记录的 RVA 为 `0xAE40`（十进制 44608）；入口字节 `8b4c2404 81ecd804` 与 P0 基准完全一致。其参数槽和 `ret 4` 一致确定一个 4 字节 stdcall 参数。P0 的 `mov eax,<GISENV基址>; ret 4` 补丁方案仍需按既有调用流程理解参数，不由 ABI 证据推断参数业务语义。调用要点包括模块句柄/环境缓冲区语义和运行时副作用。

## 7. bas60.dll::C60_WorkArea::_Cvt_Lin 专项结论

- `undname`：`private: short __thiscall C60_WorkArea::_Cvt_Lin(void *,long,void * *,short)`。
- `bas60.exports.txt`：ordinal 809，RVA `0x3A90`；该符号确实在导出表中，`private` 不代表未导出。
- `bas60.disasm.txt` 入口：`10003A92: 8B E9 mov ebp,ecx`，将 this 保存自 ECX；4 个栈参数共 16 字节。
- 出口：`10003AC7: C2 10 00 ret 10h`，另有同值出口。ABI 判定：可安全调用（静态 ABI 证据充分），`__thiscall`，this 在 ECX，被调者清 16 字节，AX 返回 short。
- 调用要点：符号原型含 private 成员；调用方必须提供 ABI 匹配的有效 this 对象，short/指针数据语义以及对象生命周期需运行时验证。`private` 和对象有效性不是静态 ABI 否决理由。

## 8. 二进制线可直接照抄的最小调用序列建议

以下仅列 ABI 形态，不把业务参数或返回语义伪装成已验证事实。stdcall/thiscall 由被调者清栈；参数按从左到右的语义槽顺序说明，实际压栈执行顺序应从右向左。所有步骤均应由外层看门狗限时并保护原文件；对返回值作运行时检查。

1. `rt_LoadEnv`（或 P0 已用补丁方案）：一个 4 字节参数槽 `[module_or_env_ptr]`；stdcall，被调者清 4 字节；无 this；需要看门狗。环境参数语义须遵循既有调用约定。
2. `bOpenArea(area_or_workspace, open_options)`：两个 4 字节参数槽；stdcall，被调者清 8 字节；无 this；需要看门狗。
3. `bLoadFile(file_or_dataset)`：一个 4 字节参数槽；stdcall，被调者清 4 字节；无 this；需要看门狗。
4. 造区入口优先采用 `vbW60Area.dll::bRegAskLinToArea`（ordinal 557，stdcall，4 个栈参数/16 字节；入口 `10008FE0`，出口 `10008FF9: ret 10h`）。该短转发桩将四个参数转发到 `1000CCA6`；可据静态 ABI 调用。
5. 可静态调用的 `CreateLabel`：三个 4 字节参数槽，stdcall，被调者清 12 字节；无 this；如业务确需标签步骤则看门狗执行。
6. 可静态调用的 `CaculateLabel`：五个 4 字节参数槽，stdcall，被调者清 20 字节；无 this；如业务确需计算标签则看门狗执行。
7. `bSaveFile(output_or_dataset, save_options)`：两个 4 字节参数槽；stdcall，被调者清 8 字节；无 this；需要看门狗，并写临时副本后原子发布。
8. `bCloseArea(area_or_workspace)`：一个 4 字节参数槽；stdcall，被调者清 4 字节；无 this；需要看门狗。

其他可静态调用项：`SortArcLst` 两槽/8 字节；`AttCombine` 构造时 ECX=this、五个 short 参数槽/20 字节；`_ReBuildRegTopDat` 一槽/4 字节；`_OverlayRegReg` 四槽/16 字节；vbW60Anly 五个 `bOverlay*` 各四槽/16 字节；`rt_GetEnv` 零栈参数；`C60_WorkArea::_Cvt_Lin` ECX=this 加四槽/16 字节。其 ABI 责任分别以第 1 节为准；业务流程未确认时不应插入 P1 闭环。

## 9. 证据不足清单与后续取证建议

| 条目 | 具体卡点 |
|---|---|
| `_Topo` | 有 `ret 10h`，但入口参数读取槽未能唯一折算。 |
| `_TopoCheck` | 同一目标范围存在 `ret 8` 与 `ret`，清栈路径不唯一。 |
| `_AutoMakeRegion` | ESP 对齐后参数访问折算不唯一，且范围内出现不同清栈出口。 |
| `_AutoSearchPoly` | 动态 ESP 调整后参数访问无法唯一折算；并有不同出口形式。 |
| `AutoLinkLine` | 调整后 ESP 相对读取无法唯一折算参数槽数。 |
| `_ItsafCrossCheck` | 已由第 6 轮确认全部两个出口均清 16 字节；不再阻塞。 |
| `_ItsafCrossClip` | 调整后 ESP 高偏移和不同出口使参数槽/清栈路径不唯一。 |
| `_CleanNode` | 已由第 6 轮确认全部两个出口均清 12 字节；不再阻塞。 |
| `CombinLabelArea` | 只有 `ret` 出口证据，局部栈/压栈使参数数与调用方清栈未确定。 |
| `AttCombine::CombineAtt` | 同一目标范围见 `ret 10h` 和 `ret`，清栈责任不唯一。 |
| `_NewOverlayRegReg` | 已由第 6 轮按 `1000CEA5: ret 2Ch` 确认恢复 44 字节；不再阻塞。 |
| `rt_SetSysDir` | 已由第 6 轮确认两个出口均为裸 `ret`，恢复 0 字节；不再阻塞。 |
| `rt_SetEnv` | 已由第 6 轮确认两个出口均为裸 `ret`，恢复 0 字节；不再阻塞。 |

## 10. 第 6 轮：多出口栈平衡一致性判定（含概念澄清）

### 10.1 判定定义：比较恢复字节数，而非出口数量

逐个比较同一函数体内所有正常返回出口 `ret N` 的 N；裸 `ret` 按 0 字节计。出口条数不作为否决条件。`mov esp,ebp; pop ebp` 是帧恢复，不计入参数清栈量。结论只涉及静态 ABI，不代表运行时语义。

### 10.2 vbW60Area.dll bRegAsk*ToArea / bRegAsk*ToList 十项确证

以下入口和出口取 `temp/abi/vbW60Area.disasm.txt`。转发桩在 `ret N` 后以 nop 填充至下一入口；每个函数仅列出的出口，均以对应桩尾 `ret N` 返回。参数槽按入口 `[esp+4]` 起始、转发过程中依次压栈判断。

| 符号 / ordinal / 起点 | 函数终点依据 | 全部出口及恢复字节 | 参数槽推算 | 参数栈字节 | 调用约定 / 判定 |
|---|---|---|---|---:|---|
| `bRegAskToArea` #555 / `0x9040` | `1000905E: ret 14h` 后接填充/下一入口 | `1000905E: ret 14h` → 20 字节 | 入口读取 `[esp+0Ch]`、`[esp+10h]`、`[esp+14h]`，转发压 5 槽 | 20 | `__stdcall`，可安全调用 |
| `bRegAskRegToArea` #556 / `0x8FC0` | `10008FD9: ret 10h` + nop/下一入口 `0x8FE0` | `10008FD9: ret 10h` → 16 字节 | 4 个 4 字节槽 | 16 | `__stdcall`，可安全调用 |
| `bRegAskLinToArea` #557 / `0x8FE0` | `10008FF9: ret 10h` + nop/下一入口 `0x9000` | `10008FF9: ret 10h` → 16 字节 | 4 个 4 字节槽 | 16 | `__stdcall`，可安全调用 |
| `bRegAskPntToArea` #558 / `0x9000` | `10009019: ret 10h` + nop/下一入口 `0x9020` | `10009019: ret 10h` → 16 字节 | 4 个 4 字节槽 | 16 | `__stdcall`，可安全调用 |
| `bRegAskNetToArea` #559 / `0x9020` | `10009039: ret 10h` + nop/下一入口 `0x9040` | `10009039: ret 10h` → 16 字节 | 4 个 4 字节槽 | 16 | `__stdcall`，可安全调用 |
| `bRegAskToList` #560 / `0x9070` | `100090E7: ret 18h` + nop | `10009091: ret 18h` → 24 字节；`100090E7: ret 18h` → 24 字节 | 6 个 4 字节槽，含保留/转发槽 | 24 | `__stdcall`，可安全调用；两出口恢复量一致 |
| `bRegAskRegToList` #561 / `0x90F0` | `10009110: ret 14h` + nop/下一入口 `0x9120` | `10009110: ret 14h` → 20 字节 | 5 个 4 字节槽 | 20 | `__stdcall`，可安全调用 |
| `bRegAskLinToList` #562 / `0x9120` | `10009140: ret 14h` + nop/下一入口 `0x9150` | `10009140: ret 14h` → 20 字节 | 5 个 4 字节槽 | 20 | `__stdcall`，可安全调用 |
| `bRegAskPntToList` #563 / `0x9150` | `10009170: ret 14h` + nop/下一入口 `0x9180` | `10009170: ret 14h` → 20 字节 | 5 个 4 字节槽 | 20 | `__stdcall`，可安全调用 |
| `bRegAskNetToList` #564 / `0x9180` | `100091A0: ret 14h` + nop | `100091A0: ret 14h` → 20 字节 | 5 个 4 字节槽 | 20 | `__stdcall`，可安全调用 |

### 10.3 Topo60.dll 造区核心出口一致性表

地址及出口行来自 `temp/abi/Topo60.disasm.txt`。同值多出口均按值判一致；凡本轮材料未能确证函数范围/全部出口的，原因写明，不以出口数量为理由。

| 符号 / ordinal / 起点 | 函数终点依据 | 全部已定位出口：地址 / 指令 / 恢复字节 | 参数槽推算 | 一致性 / 参数字节 / 判定 |
|---|---|---|---|---|
| `_Topo` #20 / `0xF900` | `1000FA12: ret 10h` 后 nop | `1000FA12: ret 10h` → 16 | 入口栈读取需结合调用桩；清栈立即数确定 16 字节 | 一致；16 字节，`__stdcall`；可安全调用 |
| `_AutoMakeRegion` #19 / `0x1A6F0` | `1001A72F: ret 18h`；现有记录还把 `1001ABA5: ret` 归入候选范围，需按导出边界进一步区分 | `1001A72F: ret 18h` → 24；`1001ABA5: ret` → 0（若属于本函数体） | 栈帧访问 `[ebp+8]` 起；退出槽量在边界未定时不能唯一确认 | 若两行同属函数则不一致（24/0）；边界证据未收齐，阻塞原因仅为函数终点范围未证实 |
| `_TopoCheck` #6 / `0xD020` | 现有取证锚到 `1000D4C3` | `1000D054: ret 8` → 8；`1000D4C3: ret` → 0 | 动态大局部栈；参数数量由现有摘录未能折算 | 不一致（8/0），不可调用 |
| `_AutoSearchPoly` #7 / `0xBEE0` | 现有目标范围记录至 `1000C2D5` | `1000BF1F: ret 8` → 8；`1000C2D5: ret` → 0（另有同类裸 ret 地址应以完整函数范围核对） | 动态 ESP/保存寄存器；现有摘录不足以证明裸出口与带立即数出口是否均属目标函数 | 若均属函数则不一致（8/0）；边界/归属未确证，阻塞仅据此，不据出口数量 |
| `AutoLinkLine` #36 / `0xFA20` | `1000FFF6: ret 18h` 后紧邻第二出口；`10010007` 后 nop | `1000FFF6: ret 18h` → 24；`10010004: ret 18h` → 24 | 六个 4 字节槽，共 24 字节 | 一致；24 字节，`__stdcall`；可安全调用 |
| `_ItsafCrossCheck` #10 / `0xF200` | `1000F245: ret 10h` 后 nop | `1000F23E: ret 10h` → 16；`1000F245: ret 10h` → 16 | 四个 4 字节槽 | 一致；16 字节，`__stdcall`；可安全调用 |
| `_ItsafCrossClip` #11 / `0x1AF90` | `1001B221: ret 14h` 后 nop；`1001B250` 位于后续代码段，范围归属需导出边界核实 | `1001B214: ret 14h` → 20；`1001B221: ret 14h` → 20；候选 `1001B250: ret` → 0 | 五个 4 字节槽；`1001B250` 不纳入前两出口的同一连续返回桩范围 | 前两出口一致，20 字节；若 `1001B250` 属函数则冲突，当前边界材料不足，暂阻塞边界归属 |
| `_CleanNode` #14 / `0xF480` | `1000F4C9: ret 0Ch` 后 nop | `1000F4B0: ret 0Ch` → 12；`1000F4C9: ret 0Ch` → 12 | `[ebp+8]`、`[esp+0Ch]`，另有第三参数槽；`ret 0Ch` 明确 12 字节 | 一致；12 字节，3 槽 `__stdcall`；可安全调用 |
| `CombinLabelArea` #66 / `0x13A30` | `10013D76: ret` 后 nop | `10013D76: ret` → 0 | 函数体含栈参数访问，但当前记录未提供可复核的最高参数槽和完整边界 | 出口一致（单一已确认出口，0 字节）；参数槽/边界证据不足，暂不可调用；非因单出口数量 |
| `AttCombine::CombineAtt` #77 / `0x11D0` | `100013BC: ret` 后 nop | `1000130B: ret 10h` → 16；`100013BC: ret` → 0 | `[esp+28h]` 等偏移受局部栈与保存寄存器影响 | 不一致（16/0），不可调用 |

### 10.4 w60anly.dll::_NewOverlayRegReg

ordinal 101，RVA `0xCDD0`。入口 `1000CDD0: sub esp,40h`；已定位出口 `1000CEA5: ret 2Ch`，其后 nop/新代码边界。该出口被调者清理 44 字节，因此按该出口为 11 个 4 字节参数槽，`__stdcall`，可安全调用。局部栈大小不改变 `ret 2Ch` 的参数清理量。

### 10.5 basroot.dll::rt_SetSysDir / rt_SetEnv

`rt_SetEnv` #314、RVA `0xB110`：`1000B171: ret` 与 `1000B181: ret`，恢复量均为 0；入口未消费栈参数，cdecl、0 字节，可安全调用。`rt_SetSysDir` #315、RVA `0xB190`：`1000B1F1: ret` 与 `1000B201: ret`，恢复量均为 0；cdecl、0 字节，可安全调用。两项均为多出口同值，不因出口数量阻塞。

### 10.6 CombinLabelArea 专项

`10013D76: ret` 恢复 0 字节，按清栈责任属于调用方清理；但现有记录没有完整函数边界及最高参数槽地址，不能凭裸 `ret` 推断参数数。暂不可调用的具体原因是参数槽/函数范围证据不足，不是多出口不一致。

### 10.7 本轮新增放行清单

- `vbW60Area.dll`：`bRegAskToArea` #555、`bRegAskRegToArea` #556、`bRegAskLinToArea` #557、`bRegAskPntToArea` #558、`bRegAskNetToArea` #559、`bRegAskToList` #560、`bRegAskRegToList` #561、`bRegAskLinToList` #562、`bRegAskPntToList` #563、`bRegAskNetToList` #564。
- `Topo60.dll`：`_Topo` #20、`AutoLinkLine` #36、`_ItsafCrossCheck` #10、`_CleanNode` #14。
- `w60anly.dll::_NewOverlayRegReg` #101；`basroot.dll::rt_SetSysDir` #315、`rt_SetEnv` #314。
- 前两轮已放行的 14 项维持原判，不撤回。

### 10.8 仍阻塞清单

- `_TopoCheck`：出口恢复量冲突，`1000D054` 清 8 字节、`1000D4C3` 清 0 字节。
- `_AutoSearchPoly`：候选出口恢复量冲突，`1000BF1F` 清 8 字节、`1000C2D5` 清 0 字节；需核准函数范围内出口归属。
- `AttCombine::CombineAtt`：`1000130B` 清 16 字节、`100013BC` 清 0 字节。
- `_AutoMakeRegion`、`_ItsafCrossClip`：候选裸返回地址与带立即数出口的函数归属边界尚未由现有摘录确证，按边界证据不足暂阻塞，不以出口数量否决。
- `CombinLabelArea`：出口清 0 字节，但参数槽最高偏移/完整函数边界未确证。


## 11. P1 收尾：0x1008D898 对象链表取证与已否假设记录

### 11.1 已否掉的假设（bInitWorkArea 建对象表）

**假设 → 实测否掉 → 证据**

| 假设 | 提出者 | 否掉证据 | 结论 |
|---|---|---|---|
| `bInitWorkArea`（vbW60Area #128）负责建立 `0x1008D898` 全局链表 | 空间拓扑（误判） | ① 真机实测 `init_makes_difference: false`，有/无 init 两条判据（`bIsOpenArea` 是否变化、`bLoadFile` 是否推进）**全部 false**；② `bInitWorkArea` 真实实现（`bas60.dll` RVA `0x16960`）起始 128 字节内 `1008D898` 匹配次数 = **0**；③ 它实际读写的是 `0x1008D878`（word 型，相差 0x20，非同一字段） | **假设不成立，不得再走这条路** |

### 11.2 0x1008D898 结构与读写点全清单

`0x1008D898` 是 dword（32 位）链表头指针，指向双向链表头；`0x1008D878` 是 word（16 位）读写，形式均为 `movsx edx,word ptr ds:[1008D878h]` / `cmp ax,word ptr ds:[1008D878h]`。两地址相差 `0x20` 只是数据段布局巧合，不是同一结构体的相邻字段。节点 `[node+0]` 为 16 位 ID，`[node+4]` 为 prev 指针，`[node+8]` 为 next 指针。`100176EA` 的代码依次写入链表头、`[ebx+4]=0`、`[ebx+8]=eax`，并在 `eax != 0` 时写 `[eax+4]=ebx`；据此可确认链表链接语义。它是 MapGIS 内部的 arc/node 类链表，不是「工作区对象&#34920;」；此定性已由 `OriginalFirstThunk` 程序化解析 + 导出 RVA 归属实测确认。

读点（15 处）：`10016BD0`、`10016C30`、`10016C90`、`10016D24`、`10016D99`、`10016DFF`、`10017565`、`1001844A`、`1001AC32`、`1001ACDD`、`1001ACF6`、`1001AD06`、`1001D6F4`、`1002328D`、`10056CF2`。写点（4 处）：`100176EA`、`10018555`、`1001AB04`、`10056E9F`。前两处为插入链表头/插入节点，后两处是仅当被删节点为头节点时更新头指针；删除代码还通过 `[node+4]`、`[node+8]` 摘链。

### 11.3 四个写入点的导出归属、插入/删除判定与执行条件

| 写入点 VA | 所属导出 | RVA | 语义 | 执行条件（实读分支） |
|---|---|---|---|---|
| `0x100176EA` | `bas60.dll` ordinal 15 | `0x16D50` | 链表插入 / 建节点 | `[esp+20h] == 0` 才走 `100176E4` 后的头插分支；否则在 `100176FF` 分支按 `[esp+18h]` 插入已有位置 |
| `0x10018555` | `bas60.dll` ordinal 3 | `0x18270` | 链表插入 | `[esp+3Ch] == 0`（`10018551` 比较后不跳 `10018567`）；非零走后续已有位置插入分支 |
| `0x1001AB04` | `bas60.dll` ordinal 4 | `0x1A780` | 移除 / 清理节点 | 只有 `[ebp+4] == 0` 才走 `1001AAFD`，即删除节点无 prev；后续若 next 非零则更新 next 的 prev |
| `0x10056E9F` | `bas60.dll` ordinal 838 | `0x56C00` | 链表插入 | 前置 `call 10077A72` 返回值必须 `>0`（`10056E86`/`10056E8D`）；且 `[esp+14h] == 0` 才走头插，非零则走 `10056EB4` |

`bas60.exports.txt` 的导出清单未给出上述函数入口的具名导出；其中 RVA `0x16B90` 是 `[NONAME]`，与链表查表例程相符。

### 11.4 节点的分配点（ebx / ebp 来源）+「谁能建这个链表」

- `ebx`（写点 `100176EA`）：`100175D9: call 10076B34` 后 `100175DE: mov ebx,eax`；调用前 `100175C4: push 0F77h`，返回后 `test ebx,ebx`，非零才进入节点初始化及链表插入。它不是栈缓冲区，也不是直接参数传入，而是由 `10076B34` 分配返回。
- `ebp`（写点 `10018555`）：`10018482: push 0F77h`、`10018487: call 10076B34`、`1001848C: mov ebp,eax`；非零后清零并初始化对象。
- `ebp`（写点 `10056E9F`）：`10056D27: push 0F77h`、`10056D2C: call 10076B34`、`10056D31: mov ebp,eax`；非零后初始化对象。

因此静态证据显示，能够建立该对象链表的是这些分配节点并执行插入逻辑的 bas60 内部创建路径（其中至少两个是上述 `10016FC0`、`1001832E` 函数体及 `10056C40` 调用附近路径），而不是 `bInitWorkArea`。触发创建需要各自创建函数前置校验通过、分配器 `10076B34` 返回非空且插入分支条件满足。

### 11.5 10016B90 查表键与返回 0 的确切条件

完整函数主体（地址及原指令）：

```text
10016B90: push esi
10016B91: mov si,word ptr [esp+8]
10016B96: test si,si
10016B99: jg 10016BA1
10016B9B: xor eax,eax
10016B9D: pop esi
10016B9E: ret 4
10016BA1: push edi
10016BA2: push 1008D880h
10016BA7: call dword ptr ds:[1007A24Ch]
10016BAD: xor edi,edi
10016BAF: cmp si,word ptr ds:[1008C2C8h]
10016BB6: jne 10016BD0
10016BB8: mov edi,dword ptr ds:[1008D8A0h]
10016BBE: push 1008D880h
10016BC3: call dword ptr ds:[1007A250h]
10016BC9: mov eax,edi
10016BCB: pop edi
10016BCC: pop esi
10016BCD: ret 4
10016BD0: mov eax,dword ptr ds:[1008D898h]
10016BD5: test eax,eax
10016BD7: mov dword ptr ds:[1008D8A0h],eax
10016BDC: je 10016BEF
10016BDE: cmp word ptr [eax],si
10016BE1: je 10016C0A
10016BE3: mov eax,dword ptr [eax+8]
10016BE6: test eax,eax
10016BE8: mov dword ptr ds:[1008D8A0h],eax
10016BED: jne 10016BDE
10016BEF: push 1008D880h
10016BF4: mov word ptr ds:[1008C2C8h],0FFFFh
10016BFD: call dword ptr ds:[1007A250h]
10016C03: mov eax,edi
10016C05: pop edi
10016C06: pop esi
10016C07: ret 4
10016C0A: push 1008D880h
10016C0F: mov word ptr ds:[1008C2C8h],si
10016C16: mov edi,eax
10016C18: call dword ptr ds:[1007A250h]
10016C1E: mov eax,edi
10016C20: pop edi
10016C21: pop esi
10016C22: ret 4
```

第一个栈参数取其低 16 位至 `si`，是正数 ID；逐节点比较 `word ptr [eax]`，不是把它当指针比较。`si <= 0` 时直接返回 0；正 ID 不等于缓存 ID 时从链表头开始，空链表直接落到 `10016BEF` 返回 `edi=0`；非空链表逐个比较节点 ID，匹配返回节点指针，遍历到 next 为 NULL 仍不匹配则返回 0。若 `si` 等于缓存 ID，直接返回缓存节点 `[1008D8A0]`。`bOpenArea` 的 `10016FC0` 是函数入口地址，不是其返回值；不能据此声称 `eax` 就是查表 ID。调用点 `10008CF8` 之前把 `edi` push 入参，故该调用的 ID 来自其第一个参数槽，具体业务语义未知。

### 11.6 [eax+0xEB7] & 0x1E 标志位逐位分析

`10008D0C` 实际指令为 `test byte ptr [esi+00000EB7h],1Eh`，因此基址是 `10016B90` 返回的对象节点（此处返回值先存入 `esi`），偏移 `0xEB7` 是节点内的标志字节。`0x1E` 选中 bit1、bit2、bit3、bit4；每一位具体业务状态在现有证据中均未定位，不能按位臆造语义：

| 位 | 掩码 | 置位证据 / 状态语义 |
|---|---:|---|
| bit 1 | `0x02` | `10018513` 将参数低 4 位左移 1 后与保留的 `dl` 合并，再于 `1001851D` 写入 `[ebp+0xEB7]`；具体状态语义未定位 |
| bit 2 | `0x04` | 同一赋值路径可能由参数对应位设置；具体置位映射/状态语义未定位 |
| bit 3 | `0x08` | 同一赋值路径可能由参数对应位设置；具体置位映射/状态语义未定位 |
| bit 4 | `0x10` | 同一赋值路径可能由参数对应位设置；具体置位映射/状态语义未定位 |

清除证据：`10017694: and al,0E1h` 后 `10017698` 写回 `[ebx+0xEB7]`；`10018510: and dl,0E1h` 保留高位，随后与移位的参数低 4 位合并并在 `1001851D` 写回；`10056DBE: and al,0E1h`、`10056DCF` 写回。这些路径清除 bit1–4，再由对应参数输入可能设置；清除的具体业务时机以各调用路径为准，语义未知。

控制流上，`10008CFF: test esi,esi`，`10008D01: jne 10008D0C`，不成立则在 `10008D03` 起返回 0；所以 **`bLoadFile` 走到这个 test 的前提是 `10016B90` 返回非 0**。链表为空时 `10016B90` 返回 0，`10008D0C` 这条标志测试分支根本执行不到。

### 11.7 `vbW60Area.dll` 的八个 `b*` 导入归属

以下为二进制线 `resolve_w60area_ordinals` 修好后实测的结果；证据来源为 `OriginalFirstThunk` 程序化解析（非人工计数）。

| 符号 | 所属 DLL / ordinal | RVA | IAT |
|---|---|---|---|
| `bInitWorkArea` | `bas60.dll` ordinal 12 | `0x16960` | `0x1000D17C` |
| `bGetAreaNumber` | `bas60.dll` ordinal 13 | `0x16CA0` | `0x1000D184` |
| `bOpenArea` | `bas60.dll` ordinal 16 | `0x19B80` | `0x1000D190` |
| `bLoadFile` | `bas60.dll` ordinal 7 | `0x1C0C0` | `0x1000D1E4` |
| `bCloseArea` | `bas60.dll` ordinal 4 | `0x1A780` | `0x1000D1D8` |
| `bSaveFile` | `bas60.dll` ordinal 31 | `0x1D4A0` | `0x1000D1F4` |
| `bIsOpenArea` | `bas60.dll` ordinal 35 | `0x1D7D0` | `0x1000D25C` |
| `bIsAreaEmpty` | `bas60.dll` ordinal 36 | `0x1D7F0` | `0x1000D260` |

**`vbW60Area` 是 `bas60.dll` 的 VB 封装薄壳，与 `w60area.dll` 无关**；`w60area.dll` 只承载 `bRegAsk*` 系列。REA / Ghidra 声称「全部转发到 w60area」是错的。交叉核对的 bas60 RVA 还包括：ordinal 3=`0x18270`、4=`0x1A780`、7=`0x1C0C0`、12=`0x16960`、13=`0x16CA0`、15=`0x16D50`、16=`0x19B80`、31=`0x1D4A0`、35=`0x1D7D0`、36=`0x1D7F0`、838=`0x56C00`。

### 11.8 `bLoadFile` 完整控制流与三处早退

`bLoadFile` 为 `bas60.dll` ordinal 7，RVA `0x1C0C0`。以下地址和指令据实读反汇编：

```text
1001C0C0: sub   esp,0Ch
1001C0C3: mov   eax,dword ptr [esp+10h]     ← 取参数（1 个）
1001C0CF: push  eax
1001C0D0: call  10016B90                    ← 按 ID 查链表
1001C0D5: test  eax,eax
1001C0DB: jne   1001C0E6
1001C0DD: xor   ax,ax                       ← 早退①：查不到 → 返回 0
1001C0E3: ret   4

1001C0E6: test  byte ptr [eax+00000EB7h],1Eh
1001C0ED: je    1001C0F8
1001C0EF: xor   ax,ax                       ← 早退②：状态位无效 → 返回 0
1001C0F5: ret   4

1001C0F8: push  ebx / ebp / esi / edi       ← 走到这里才开始真正干活
1001C0FC: call  1003ED30
1001C101: push  100h ; call 10076B34        ← 分配 0x100 字节
1001C10D: push  20h  ; call 10076B34        ← 分配 0x20 字节
1001C116: push  1Fh  ; call 10076B34        ← 分配 0x1F 字节
```

结论：

1. **三处早退**：① `10016B90` 返回 0（链表查不到）；② `[node+0xEB7] & 0x1E != 0`（状态位无效）；③ 后续还有分支（本节未展开）。
2. **`0x1E` 这条分支只有在早退①未触发时才执行**——链表为空时根本走不到，不能误判为「状态位问题」。
3. `bLoadFile` 走到 `1001C0F8` 之后才调用 `call 1003ED30` 与 4 次 `10076B34` 分配器，说明**真正载入文件是在通过两处前置检查之后**。

重要交叉线索：bas60.dll ordinal **27**（RVA `0x203F0`）的函数与 `bLoadFile` 结构高度相似，同样调用 `10016B90`、同样测试 `[esi+0xEB7h]` 与 `1Eh`、同样以 `jne` 早退，但多一层检查：

```text
100203F0: mov  eax,dword ptr [esp+4]
100203FA: call 10016B90                     ← 同样查链表
10020401: test esi,esi
10020403: je   10020523                     ← 早退：查不到
10020409: mov  eax,dword ptr [esi+00000143h]
1002040F: test eax,eax
10020411: je   10020428
10020428: test byte ptr [esi+00000EB7h],1Eh
1002042F: jne  10020523
```

**REA 前文说「`Ordinal_7` 反编译出 `FUN_100203f0`」是错的——`FUN_100203f0` 实际是 `bas60.dll` ordinal 27（RVA `0x203F0`），不是 ordinal 7（RVA `0x1C0C0`）。** 这是 REA 表的第二处错误，一并记录。

### 11.9 对二进制线的可执行结论（下一步该调什么）

下一步应调用能实际走入节点创建/分配/插入的 bas60 创建路径，而非 `bInitWorkArea`。按已见代码，分别让 `10016FC0`、`1001832E` 或 `10056C40` 调用附近的创建流程通过其自身前置检查，并确认 `10076B34` 返回非空；对 `10056E9F` 路径还须使 `10077A72` 返回正值。验证建成的判据是：插入后读取 `0x1008D898` 得到非零节点指针，头节点 `[head+4] == 0`，`10016B90(正 ID)` 沿 `[node+8]` 可找到 `[node+0]` 等于该 ID 的节点并返回同一节点指针；随后 `bLoadFile` 进入 `10008D0C` 的标志测试。链表为空时应观察 `10016B90` 返回 0，不能把未执行的 `0xEB7` 标志测试当成失败原因。

## 12. 第 12 章：bOpenArea 参数传递与 bInitWorkArea 完整逻辑（推翻此前理解）

### 12.1 bOpenArea(ord 16, RVA 0x19B80) 参数传递全链路

`bas60.dll` ordinal 16 的入口为 `10019B80`（RVA `0x19B80`）。入口先 `push ebx`、`push esi`、`push edi`，共压栈 12 字节；因此 `10019B83: mov edi,dword ptr [esp+14h]` 的原始参数位置是 `0x14 - 0x0C = 0x08`，即第 2 个 4 字节参数。`10019B8B: test di,di` 仅检查该参数低 16 位符号；非负时 `10019B8E: jge 10019BBD`，保留默认 `esi=0`。负数时在 `10019B90` 至 `10019B9F` 转成 `-1 - 参数` 并以低 16 位作跳表索引；`10019BA6`、`10019BAD`、`10019BB4` 分别令 `esi` 为 `0x128`、`2`、`0x168`，其他分支令 `esi=0`。

随后 `10019BBD: push edi` 将转换后的值交给 `10014680` 检查。若 `10019BC3: test ax,ax` 为零，`10019BC6` 跳到 `10019BE0`，通过 `mov ax,bx`（`bx=0`）返回 0。检查通过才调用 `10016C30`；其返回的新 ID 在 `10019BD3: push eax` 作为下游第 3 个参数。`10019BCD: mov ecx,dword ptr [esp+10h]` 的位移扣除此前三个寄存器入栈的 12 字节后为原始 `[esp+4]`，即第 1 参数；`10019BD4: push ecx` 把它作为下游第 1 个参数。紧接着 `push edi` 传下游第 2 个参数，`push esi` 传下游第 4 个参数，调用 `10016FC0`，最后 `ret 8` 清理入口的两个参数。

结论：`bOpenArea` 接收两个 4 字节参数，由被调者 `ret 8` 清栈。**第 1 参数被原样传给 `10016FC0`，没有字符串处理、没有 `lstrlen`、没有编码转换；它不是路径字符串。把 Python 字符串指针传入会被当作整数比较，这是此前失败原因之一。**第 2 参数作为 short 检查符号并决定传往 `10016FC0` 的第 4 参数 `esi`；`10016C30` 的新 ID 是下游第 3 参数。`10014680` 检查失败时，`bOpenArea` 直接返回 0。

### 12.2 10016FC0 的四参数语义与五处早退

`10016FC0` 先在 `10016FC0: sub esp,128h` 建立 `0x128` 字节局部栈帧。结合该栈帧及其后的寄存器压栈，入口四参数分别由下列有效地址读取：第 1 参数 `[esp+8]`，第 2 参数 `[esp+0xC]`，第 3 参数 `[esp+0x14]`，第 4 参数 `[esp+0x1C]`。

五项拒绝条件及目标地址均为：

1. `10016FC6: cmp word ptr [esp+00000130h],0`、`10016FDB: jl 100175F7`：第 1 参数低 16 位小于 0 即早退。该参数来自 `bOpenArea` 第 1 参数，是整数/句柄/类型码语义，不是路径字符串。
2. `10016FE1` 读取 `[esp+0000013Ch]`（即第 3 参数），`10016FE8: cmp ax,1`、`10016FEC: jl 100175F7`：第 3 参数小于 1 早退。
3. `10016FF2: cmp ax,word ptr ds:[1008D878h]`、`10016FF9: jg 100175F7`：第 3 参数大于容量 `[0x1008D878]` 早退。
4. `10017017: cmp word ptr [eax+edx+FFFFFF26h],0`、`10017020: jle 100175F7`：ID 对应表项首 word 小于等于 0 早退。此处表项地址必须按真实步长 `0xDA` 计算，详见 12.3。
5. `10017026` 读取 `[esp+00000144h]`（即第 4 参数），`1001702E: cmp edx,4`、`10017035: ja 10017061` 是跳转至 `eax=0` 的选项处理；其后 `10017083: mov esi,40h`、`10017088: cmp edx,esi`、`1001708A: ja 100175F7` 才是第 4 参数大于 `0x40` 的第五处早退。

其中第 3 参数必须在 `[1, [0x1008D878]]` 内且对应表项首 word 必须大于 0；第 4 参数上限是 `0x40`。上述早退目标 `100175F7` 绕过后续 `100175D9` 节点分配与 `100176EA` 头插，因此这些失败路径不会建立链表节点，`link_head` 会保持为 0。真正的 `10016FC0` 参数传递次序是：`bOpenArea` 第 1 参数、`10016C30` 返回的新 ID、`bOpenArea` 转换后的第 2 参数、`esi` 控制值。

### 12.3 表项结构与步长核算（0x7A vs 0xDE 待定，以实算为准）

`10017008` 至 `10017011` 的索引计算为：`lea ecx,[eax+eax*2]` 得 `3i`；`lea ecx,[ecx+ecx*8]` 得 `27i`；`lea eax,[eax+ecx*4]` 得 `i + 4×27i = 109i`；`shl eax,1` 得 `218i = 0xDA×i`。因此实际步长是 **`0xDA`（218 字节）**，既不是 `0x7A`，也不是 `0xDE`。

错误发生在把第三条 `lea` 的结果算成 `3 + 27×4 = 111`：该指令的输入 `eax` 已经是原始索引 `i`，而 `ecx` 已是 `27i`，所以应为 `i + 27i×4 = 109i`；左移一位后是 218，而非 222（`0xDE`）。`bInitWorkArea` 的分配与拷贝处使用相同的索引运算，确认每项也是 `0xDA` 字节。

`10017017` 实际比较的是 `word ptr [表基址 + ID×0xDA - 0xDA]`，即 `word ptr [表基址 + (ID-1)×0xDA]`，是该 ID 对应记录的**偏移 0 首 word 状态字段**；指令本身只证明这是一个 word 状态/有效性值，不能据此为它命名更具体的业务含义。条件是该值必须大于 0。先前将其解释为记录内 `+0xDA` 处字段，是符号位移理解方向错误：表达式中的 `-0xDA` 用来将从 1 开始的 ID 调整为从 0 开始的记录偏移，并非记录内部偏移。

### 12.4 bInitWorkArea(ord 12, RVA 0x16960) = 容量 +0x40 的扩容函数（推翻「初始化参数」理解）

`bas60.dll` ordinal 12 的入口为 `10016960`（RVA `0x16960`）。函数开头读取 `[0x1008D878]` 当前容量；容量大于 0 时，读取 `[0x1008D8A4]` 表基址并遍历已有 `0..容量-1` 记录，保存空位索引（或容量值）。随后 `100169AA` 重新读取容量，`100169B2: lea edi,[ecx+40h]` 计算新容量 `旧容量+0x40`。从 `100169BC` 起以同样的记录索引乘数计算新容量对应字节数并调用 `10076B34` 分配；按 12.3 的核算，分配大小为 `新容量×0xDA` 字节。

分配成功后，`100169E5` 至 `10016A07` 逐项将旧表记录复制到新表（每项 `0x36` 个 dword 加 1 个 word，即 `0xDA` 字节）；`10016A1A` 起清零新增区域。之后 `10016A5D` 读取旧表基址并调用 `10076B2E` 释放旧表，`10016A6B` 写入新表基址，`10016A71` 将容量写为新容量。分配失败跳至 `10016A7A` 错误处理分支。

**推翻此前理解：`bInitWorkArea` 的唯一参数不是「初始化值」。函数体未读取入口参数 `[esp+4]`；它的作用是扩容表，每次把容量增加 `0x40`（64），重新分配 `容量×0xDA` 字节、复制旧记录并清零新增部分。** 因此 `bInitWorkArea(0)` 与 `bInitWorkArea(100)` 在本函数内执行相同行为，参数值无关；“有 init 与无 init 无差异”不能证明 init 无效，必须检查容量和表基址是否实际改变。

### 12.5 [0x1008D8A4] 表基址的两个写入点（含 1002CA1D 核实）

本轮在 `bas60.disasm.txt` 中核对到 `[0x1008D8A4]` 的两个写入指令：`10016A6B`（`bInitWorkArea` 成功路径）和 `1002CA1D`。`1002CA1D` 所在函数从 `1002C940` 开始（RVA `0x2C940`）；`bas60.exports.txt` 中没有 RVA `0x2C940` 或 `0x2CA1D` 的导出项，因此不能把这个写入点归属到某个导出 ordinal。它是该非导出函数的内部初始化路径。

该路径在 `1002C9F8` 调用 `1002CCF0` 并于 `1002C9FD` 检查返回值；未通过则跳到 `1002CB2F`，通过后才在 `1002CA11` 请求 `0xDA00` 字节分配。`1002CA1D` 将分配返回值 `edi` 写入 `[0x1008D8A4]`；若为 NULL，`1002CA23` 跳过后续初始化。非 NULL 时 `1002CA26` 将 `ebx` 设为 `0x100`，`1002CA2B` 随后才写 `[0x1008D878] = 0x100`，并从 `1002CA36` 起按 `0xDA` 步长清零 256 条记录。因此这是**有前置初始化条件的表分配/初始化路径**，不是释放后的置空；并且确实先写表基址，再写容量。分配大小 `0xDA00 = 0x100×0xDA` 与表项步长一致。

### 12.6 10014680 前置检查

`10014680` 读取唯一参数低 16 位（`10014680: mov dx,word ptr [esp+4]`），以 `eax=0x1008C2D0` 开始每次递增 8 字节扫描，直到地址达到 `0x1008C328`（`10014687` 至 `1001469A`）。若所有表项的首 word 都不等于参数，`1001469C: xor ax,ax` 后由 `1001469F: ret 4` 返回 0。若在某项匹配，`100146A2` 读取该 8 字节项偏移 `+2` 的 byte；`100146AB: test dl,dl`、`100146AD: setne al` 返回该 byte 是否非零（1 或 0），随后 `100146B0: ret 4`。

因此返回 0 的确切条件是：没有匹配到首 word，或者匹配项的 `+2` byte 为 0。它读取的是固定表 `0x1008C2D0..0x1008C327`，**不读取 `[0x1008D878]` 容量，也不读取 `[0x1008D8A4]` 表基址**。它验证的是第 2 参数经 short 化后的值是否命中且对应标志有效，而不是工作区表是否已初始化。

### 12.7 对二进制线的可执行结论（必须先调 bInitWorkArea 抬高容量）

在工作区表容量为 0、表基址为 NULL 的初始状态，按以下顺序验证：

1. **先调用 `bInitWorkArea`（参数任意），把 `[0x1008D878]` 从 0 抬到 `0x40`。** 参数不参与函数体逻辑；调用后读取容量，确认其为 `0x40`，并读取 `[0x1008D8A4]` 确认表基址非 NULL。
2. 确认所选的新 ID 满足 `1 <= ID <= [0x1008D878]`，且对应记录首 word `word ptr [表基址+(ID-1)×0xDA] > 0`；否则 `10016FC0` 会在创建节点前早退。
3. 再调 `bOpenArea(参1=非负整数, 参2=非负 short)`。参 1 是下游整数参数，不是路径；参 2 的非负值使 `esi=0`，并且必须通过 `10014680` 的固定表标志检查。
4. 读取 `[0x1008D898]`，检查是否为非 0 节点指针；同时以 `bOpenArea` 返回值及链表实际状态判定调用结果。
5. **不要再传路径字符串给 `bOpenArea`。**

容量从 0 扩到 `0x40` 是使 `[1,容量]` 范围非空的必要准备；是否真正成功还取决于 `10016C30` 产生的新 ID 对应记录首 word 大于 0，以及 `10014680` 的独立前置检查通过。

## 13. 第 13 章：非交互开区入口清查与 10016FC0 参数不匹配

### 13.1 关键发现：栈偏移校正后，10016FC0 的第四参数就是位字段；不存在所称第五参数栈残留

按 x86 调用约定把函数入口 ESP 记为 `E`，并逐条计入函数 prologue 的局部栈分配和寄存器保存，不能仅用偏移差 `0x148-0x128` 数参数。`10016FC0` 首先执行 `sub esp,128h`，所以 `10016FC6: cmp word ptr [esp+00000130h],0` 访问的是 `E+8`，即第二个栈参数槽（返回地址在 `E`，第一个参数在 `E+4`）。随后函数压入 EBX/EBP/ESI/EDI 共 16 字节；因此 `10016FE1: mov eax,dword ptr [esp+0000013Ch]` 访问 `E+4`（参数 1），`10017026: movsx edx,word ptr [esp+00000144h]` 访问 `E+0Ch`（参数 3），而 `1001703E: mov eax,dword ptr [esp+00000148h]` 访问 `E+10h`（参数 4）。`10017063` 将计算值写回同一参数 4 槽。其余相关读取 `[esp+00000140h]` 对应参数 2。该对应关系也由两条返回指令交叉验证：`10017604: ret 10h`、`10017F2B: ret 10h` 均清理 16 字节，即恰好四个栈参数。

调用点 `10019BD1`–`10019BD5` 依次 `push esi`、`push edi`、`push eax`、`push ecx` 后 `call 10016FC0`，四个实参分别是 ecx、eax、edi、esi；正好满足被调函数清理的四参数栈布局。故**`bOpenArea` 与 `10016FC0` 的参数个数匹配；`[esp+0x148]` 不是第五参数，而是经四个寄存器保存后访问的第四参数。** 不存在“第五参数未初始化栈残留”这一结论。

`10016FC6` 在保存寄存器前检查的是第二参数的 word 值，若为负由 `10016FDB: jl 100175F7` 早退；它没有在后续读取该参数槽。参数 4 则在 `10017026` 决定跳表分支、在 `1001703E` 等处形成位字段。所以 `newgis` 所见 `arg1=0/256` 返回 0、`arg1=1` 建节点并弹框不能用“arg1 是该位字段”或“第五参栈残留”解释；应先明确调用者对参数序号的定义，并以调用点寄存器/栈值对应到 callee 四个槽。现有调用序列的 push 顺序和 callee 槽位证据不支持用户给出的第五参数解释。

### 13.2 位测试的真实来源（第四参数）与结构体字段映射表

参数 3 的分派见 `10017026: movsx edx,word ptr [esp+00000144h]`、`10017035: ja 10017061`、`10017037: jmp dword ptr [edx*4+10017F30h]`。各分支在 `1001703E`、`10017049`、`10017055` 读取第四参数 `[esp+00000148h]` 的 dword，并分别对 `al` 或 `ah` 执行 OR；`10017063` 将结果写回同一参数槽。后续位测试的 `al`/`ah` 来自这个第四参数值，而不是入口时首先比较的第二参数。

| 第四参数位 | 写入的局部描述字段 | 初始化常量/字段证据 |
|---|---|---|
| `al & 0x08` | `[esp+0x48] = 1` | `100170AE` / `100170BA`；常量 `[esp+0x24]=0xFF`（另一分支 `10017138` 写 `0x17FF`） |
| `al & 0x01` | `[esp+0x4D] = 1` | `100170BF` / `100170C7`；`[esp+0x49]=0x39`（`100170C1`） |
| `al & 0x10` | `[esp+0x52] = 1` | `100170CC` / `100170D8`；`[esp+0x4E]=0x400`（`100170CE`） |
| `al & 0x20` | `[esp+0x57] = 1` | `100170E6: test dl,al`（`edx` 由 `100170DD` 置为 `0x20`），`100170EA`；相邻 `[esp+0x53]=0x40`（`100170E2`） |
| `ah & 0x01` | `[esp+0x5C] = 1` | `100170EF` / `100170FC`；`[esp+0x58]=0x18`（`100170F2`） |
| `ah & 0x02` | `[esp+0x61] = 1` | `10017101` / `1001710A`；`[esp+0x5D]=0x37`（`10017104`） |
| `ah & 0x04` | `[esp+0x66] = 1` | `1001710F` / `10017118`；`[esp+0x62]=0x40`（`10017112`） |
| `ah & 0x08` | `[esp+0x6B] = 1` | `1001711D` / `10017126`；`[esp+0x67]=0x20`（`10017120`），`[esp+0x6C]=4`（`1001712B`） |
| `al & 0x40` | `[esp+0x70] = 1` | `10017199` / `100171A1`；`[esp+0x62]=0x40` |
| `al & 0x80` | `[esp+0x75] = 1` | `100171A6` / `100171B2`；`[esp+0x71]=0x28`（`100171A8`） |

第二套结构布局见 `10017138`–`100171D3`，会额外检查 `ah&0x10` 并写 `[esp+0x7A]`，以及在后续分支使用 `0x1FFF` 等常量；`100171EA` 起还有按跳表落入的其他布局。指令呈现“常量字段加可选字节标志”的描述结构填充模式，故**可能**是文件类型描述符或打开选项结构；仅凭这些写入不能确定结构体正式类型名。

### 13.3 非交互开区/载入入口全表（含路径字符串判定证据）

`vbW60Area.exports.txt` 中这些 named exports 的 ordinal/RVA 可定位至导出名；对应 `vbW60Area.disasm.txt` 显示的实现是转发 thunk。已核实的关键例子如下，出口均按 `ret N` 原文记录：

| 导出 | ordinal / RVA | thunk 栈字节 | 路径字符串证据与判断 | 类型码证据 / 弹窗风险 / 结论 |
|---|---:|---:|---|---|
| `bOpenFileArea` | #134 / `0x3290` | `ret 18h`（6 个栈字） | `10003290`–`100032AE` 只搬运栈参数并 `call 1000C17E`；thunk 本体无字符串导入调用或逐字节扫描，无法据此判定目标是否收路径 | 本 thunk 无 `10014680`/类型表引用；目标函数未由现存 disasm 对应解析。路径入口未证实，不能列为非交互首选 |
| `bOpenAreaObj` | #146 / `0x34A0` | `ret 10h`（4 个栈字） | `100034A0`–`100034B4` 搬运参数后 `call 1000C1C6`；无字符串处理指令 | 本 thunk 未直接引用校验点；下游未判定，非首选 |
| `bLoadAFile` | #156 / `0x3570` | `ret 14h`（5 个栈字） | `10003570`–`10003589` 搬运参数后 `call 1000C1FC`；无字符串处理指令 | 本 thunk 未直接引用校验点；下游未判定，非首选 |
| `bAppendFile` | #157 / `0x35A0` | `ret 4` | `100035A0`–`100035A5` 搬运一个参数后 `call 1000C202`，没有字符串处理导入调用证据 | 非路径证据，不列非交互首选 |
| `bAppendAFile` | #158 / `0x35B0` | `ret 14h`（5 个栈字） | `100035B0`–`100035C9` 搬运参数后 `call 1000C208`；无字符串处理指令 | 本 thunk 未直接引用校验点；下游未判定，非首选 |
| `bFastOpenArea` | #142 / `0x33E0` | `ret 1Ch`（7 个栈字） | `100033E0`–`10003403` 搬运参数后 `call 1000C1AE`；无字符串处理指令 | 本 thunk 未直接引用校验点；下游未判定，非首选 |
| `bOpenDbsTblArea` | #140 / `0x3310` | `ret 18h`（6 个栈字） | `10003310`–`1000332E` 搬运参数后 `call 1000C1A2`；无字符串处理指令 | 本 thunk 未直接引用校验点；下游未判定，非首选 |
| `bLoadAreaObj` | #147 / `0x34C0` | `ret 0Ch`（3 个栈字） | `100034C0`–`100034CF` 搬运参数后 `call 1000C1CC`；无字符串处理指令 | 本 thunk 未直接引用校验点；下游未判定，非首选 |
| `bSetAreaFileName` | #414 / `0x7A10` | `ret 8` | `10007A10`–`10007A1A` 读取两个参数并转发到 `1000C742`；没有字符串导入调用/逐字节扫描证据，不能仅凭导出名认定路径字符串参数 | 未证实收路径，不列非交互首选 |
| `C60_WorkArea::_LoadFile` | #990 / `0x38D0` | `ret` | `100038D0` 读取 `[ecx+0Eh]` 后调用 `1001C0C0`；无已展示的路径字符串处理导入调用 | 无法从 thunk 认定收路径 |
| `C60_WorkArea::_OpenArea` | #1006 / `0x6510` | `10006510` 起；本次摘录未覆盖完整函数及出口 | `10006510` 读取入参字并调用 `1001D7A0`；未见路径处理证据 | 不能标为非交互首选 |
| `C60_WorkArea::_SaveFile` | #1024 / `0x3950` | `ret` | `10003950` push 常量 `0x4460` 和 `[ecx+0Eh]` 后调用 `1001D4A0`；无字符串处理调用证据 | 保存入口，不据此作开区首选 |
| `C60_WorkArea::AttachArea` | #505 / `0x64D0` | `ret 4` | `100064D0`–`100064EA` 初始化/复制工作区字段并以 `ret 4` 返回；未看到路径处理调用 | 不是已证实的路径入口 |
| `C60_WorkArea::LoadAreaObjData` | #598 / `0x6490` | `ret 8` | `10006490`–`1000649F` push 参数并 `call 1001B9E0`；无路径字符串处理调用证据 | 不是已证实的路径入口 |

`w60area.dll` 导出表的实际 dump 位于 `temp/abi/r13_w60area.exports.txt`：1003 个函数，0 个 named exports，全部 `[NONAME]`。因此不能按导出名匹配 `Open/Load/New/Creat/File/Area`；本轮也没有该 DLL 的反汇编可按 nop 边界核验各 ordinal 的函数体、字符串参数、ret 栈字节或对话框调用。将这些匿名 ordinal 猜作开区入口会超出证据。`vbW60Area` 的其余候选名（如 `bOpenLinArea`、`bOpenPntArea`、`bOpenRegArea`、`bOpenNetArea`、`bOpenTblArea`、`bLoadFile`、`bFastOpenLinArea`、`bFastOpenPntArea`、`bFastOpenRegArea`）也都是转发 thunk；在已读段内只有参数搬运与内部调用，不能仅凭 thunk 推断其下游是否消费路径。

### 13.4 类型码校验点：哪些入口依赖 1008C2D0 表 / 10014680

`10014680` 本身按 8 字节步长扫描 `0x1008C2D0` 至 `0x1008C328`，参数取自 `[esp+4]`（`10014680: mov dx,word ptr [esp+4]`；循环边界比较见 `10014687`–`10014695`）。`bOpenArea` 调用路径在 `10019BBE: call 10014680`，失败分支随后检查返回值；这条路径明确依赖类型码校验。其他转发 thunk 是否经其内部目标最终进入该校验，当前证据不能定论，不能据“thunk 未直接引用”宣称下游不校验。

### 13.5 弹框来源定位（对话框 API 调用点）

`bas60.imports.txt` 的 USER32 导入序列从 IAT `0x1007AC44` 开始；按序列槽位，`CreateDialogParamA` 对应 `0x1007AC58`，`DialogBoxParamA` 对应 `0x1007AC80`。COMDLG32 IAT 从 `0x1007AFA0` 开始，`GetOpenFileNameA` 对应 `0x1007AFA8`，其导入跳板为 `1007769E`（`bas60.nobytes.txt` 的 `1007769E: jmp dword ptr ds:[1007AFA8h]`）。

已确认的对话框调用点：`10007180` 函数中 `100071A0: call dword ptr ds:[1007AC80h]` 调用 `DialogBoxParamA`。该调用前 `10007194` push `10006B10h`、`1000719A` push `1008C0A0h`，并传入 `1008D8B4h` 所指对象等参数；它是资源模板式模态对话框调用，但现有指令不能单独把模板 ID/标题确认为运行观察中的“MAPGIS 打开文件”。另一个文件对话框调用点在 `10051E23: call 1007769E`，其前置分支 `10051E1C: jne 10051E2A` 表明 `bl==0` 时走 `GetOpenFileNameA`，非零时在 `10051E2F: call 10077698` 走另一个文件对话框入口；该函数还检查 `10051E34: cmp eax,1` 处理成功返回。

`10016FC0` 的本体范围内没有上述 USER32/COMDLG32 IAT 调用；对 `100175F7`、`10017718`、`1001832E`、`1002C940` 的指令扫描也未找到对 `0x1007AC80`、`0x1007AC58` 或 `0x1007769E` 的直接调用。但现有静态调用证据没有建立上述对话框函数与 `10016FC0` 之间的直接调用链，因此不能断言 `arg1=1` 的运行弹框就是由 `10016FC0` 直接触发。`#32770` 窗口标题需要与资源/调用者关系另行对应，不能只由导入表或窗口观察替代调用链证据。

### 13.6 对二进制线的可执行结论

1. **不要把 `bOpenArea` 的第 4 参数当作路径，也不要把参数序号误判成第五参。** 预期弹框：静态证据未定位；前置：调用点按 `10019BD1`–`10019BD5` 的四次 push 顺序解码参数；判据：`10016FC0` 的 `ret 10h` 与四个实参匹配，`[esp+0x148]` 位字段取自第四参数；对 `arg1=0/256/1` 的现象不能再用第五参栈残留解释。
2. **可优先对 `bOpenFileArea` 的下游 `1000C17E` 做静态追踪，不直接把 thunk 当作路径接口。** 预期弹框：未确定；前置：由 `1000C17E` 地址继续追到实际函数体，检查路径字符串处理导入、`0x1008C2D0`/`10014680` 及对话框 API；判据：必须同时看到路径参数被字符串处理、该调用路径不经过类型码校验且不触发文件对话框，才可称非交互首选。
3. **匿名 `w60area.dll` ordinal 暂不作为开区候选。** 预期弹框：未知；前置：对 ordinal 的 RVA 定位函数边界并检查完整反汇编；判据：函数体提供路径字符串处理证据，且不引用类型码校验与文件对话框调用，方可列为候选。

## 14. 第 14 章：双安装事实与两份 bas60.dll 差异

### 14.1 本机存在两份 MapGIS 6.7 安装（MCONFIG.GIS 的 GISENV 对照 + 路径存在性实测）

本机有两份 MapGIS 6.7 安装。以下文件大小、时间、哈希及 `MCONFIG.GIS` 内容为本轮提供的实测数据；不在本轮重新取证。

| 安装 | bas60.dll 大小 / 修改时间 / SHA-256 | `MCONFIG.GIS` 的 `GISENV` 路径（5 段） |
|---|---|---|
| A：`D:\GIS\mapgis67\program` | 888,832 B；2005-04-05 16:06:20；`440FC0D0C1ACE6FC222CBDEBFAB600ED4B1F9EB56E8E98DB4928F4F3690BBA2B` | `C:\TOOLS\MAPGIS67\CLIB`；`C:\Tools\mapgis67\program`；`C:\TOOLS\MAPGIS67\SAMPLE\`；`C:\TOOLS\MAPGIS67\TEMP`；`C:\TOOLS\MAPGIS67\SLIB` |
| B：`D:\AI Playground\GIS\mapgis67\program` | 888,832 B；2005-11-25 12:50:48；`680029D3ED7A04338A6799F1E16CAB30D6E421D13E3D8C66BBECCB057A50EE24` | `D:\AI PLAYGROUND\GIS\MAPGIS67\CLIB`；`D:\AI Playground\GIS\mapgis67\program`；`D:\AI PLAYGROUND\GIS\MAPGIS67\SAMPLE`；`D:\AI PLAYGROUND\GIS\MAPGIS67\TEMP`；`D:\AI PLAYGROUND\GIS\MAPGIS67\SLIB` |

`GISENV` 原文的首段分别以 `GISENV` 起始，随后路径以反引号分隔。路径存在性实测结果：`C:\TOOLS\MAPGIS67\CLIB`、`C:\TOOLS\MAPGIS67\SLIB`、`D:\GIS\mapgis67\program\CLIB` 不存在；`D:\AI PLAYGROUND\GIS\MAPGIS67\CLIB`、`D:\AI PLAYGROUND\GIS\MAPGIS67\SLIB`、`D:\GIS\mapgis67\Slib` 存在。按提供的实测结论，A 的 5 段路径全部指向本机不存在的 `C:\TOOLS\MAPGIS67`，B 的 5 段路径全部真实存在。

### 14.2 两份 bas60.dll：859 个 ordinal 中 843 个 RVA 不同（含关键 ordinal 对照表）

对两份导出表按 ordinal→RVA 全表比对：共 859 个 `[NONAME]` ordinal，same=16、diff=843、onlyA=0、onlyB=0。下表列出关键 ordinal；RVA 差按 B−A 计算。

| ordinal | 用途 | A（2005-04）RVA | B（2005-11）RVA | B−A |
|---:|---|---:|---:|---:|
| 7 | `bLoadFile` | `0x1C0C0` | `0x1C0A0` | `-0x20` |
| 8 | `bLoadAFile` | `0x1BFE0` | `0x1BFC0` | `-0x20` |
| 12 | `bInitWorkArea` | `0x16960` | `0x16940` | `-0x20` |
| 13 | `bGetAreaNumber` | `0x16CA0` | `0x16C80` | `-0x20` |
| 16 | `bOpenArea` | `0x19B80` | `0x19B60` | `-0x20` |
| 17 | `bOpenFileArea` | `0x19FA0` | `0x19F80` | `-0x20` |
| 31 | `bSaveFile` | `0x1D4A0` | `0x1D480` | `-0x20` |
| 35 | `bIsOpenArea` | `0x1D7D0` | `0x1D7B0` | `-0x20` |
| 36 | `bIsAreaEmpty` | `0x1D7F0` | `0x1D7D0` | `-0x20` |
| 770 | `bOpenAreaObj` | `0x1A380` | `0x1A360` | `-0x20` |
| 838 | — | `0x56C00` | `0x56C40` | `+0x40` |

### 14.3 函数体抽样对比（4 组前 25 条指令逐条并列 + 同构判定）

以下逐行取自 `temp/abi/p2/bas60.nobytes.txt`（A）与 `temp/abi/r14_bas60_B.nobytes.txt`（B），每组按地址顺序列出各自前 25 条指令，A 在左、B 在右。地址整体平移不视为逻辑差异；绝对目标地址、全局数据地址另行比较。


**ord 16 / `bOpenArea`**（A `0x10019B80`；B `0x10019B60`）

| # | A（原文） | B（原文） |
|---:|---|---|
| 1 | `10019B80: push        ebx` | `10019B60: push        ebx` |
| 2 | `10019B81: push        esi` | `10019B61: push        esi` |
| 3 | `10019B82: push        edi` | `10019B62: push        edi` |
| 4 | `10019B83: mov         edi,dword ptr [esp+14h]` | `10019B63: mov         edi,dword ptr [esp+14h]` |
| 5 | `10019B87: xor         ebx,ebx` | `10019B67: xor         ebx,ebx` |
| 6 | `10019B89: xor         esi,esi` | `10019B69: xor         esi,esi` |
| 7 | `10019B8B: test        di,di` | `10019B6B: test        di,di` |
| 8 | `10019B8E: jge         10019BBD` | `10019B6E: jge         10019B9D` |
| 9 | `10019B90: or          eax,0FFFFFFFFh` | `10019B70: or          eax,0FFFFFFFFh` |
| 10 | `10019B93: sub         eax,edi` | `10019B73: sub         eax,edi` |
| 11 | `10019B95: mov         edi,eax` | `10019B75: mov         edi,eax` |
| 12 | `10019B97: movsx       eax,di` | `10019B77: movsx       eax,di` |
| 13 | `10019B9A: cmp         eax,4` | `10019B7A: cmp         eax,4` |
| 14 | `10019B9D: ja          10019BBB` | `10019B7D: ja          10019B9B` |
| 15 | `10019B9F: jmp         dword ptr [eax*4+10019BECh]` | `10019B7F: jmp         dword ptr [eax*4+10019BCCh]` |
| 16 | `10019BA6: mov         esi,128h` | `10019B86: mov         esi,128h` |
| 17 | `10019BAB: jmp         10019BBD` | `10019B8B: jmp         10019B9D` |
| 18 | `10019BAD: mov         esi,2` | `10019B8D: mov         esi,2` |
| 19 | `10019BB2: jmp         10019BBD` | `10019B92: jmp         10019B9D` |
| 20 | `10019BB4: mov         esi,168h` | `10019B94: mov         esi,168h` |
| 21 | `10019BB9: jmp         10019BBD` | `10019B99: jmp         10019B9D` |
| 22 | `10019BBB: xor         esi,esi` | `10019B9B: xor         esi,esi` |
| 23 | `10019BBD: push        edi` | `10019B9D: push        edi` |
| 24 | `10019BBE: call        10014680` | `10019B9E: call        10014660` |
| 25 | `10019BC3: test        ax,ax` | `10019BA3: test        ax,ax` |


**ord 35 / `bIsOpenArea`**（A `0x1001D7D0`；B `0x1001D7B0`）

| # | A（原文） | B（原文） |
|---:|---|---|
| 1 | `1001D7D0: mov         eax,dword ptr [esp+4]` | `1001D7B0: mov         eax,dword ptr [esp+4]` |
| 2 | `1001D7D4: push        eax` | `1001D7B4: push        eax` |
| 3 | `1001D7D5: call        10016B90` | `1001D7B5: call        10016B70` |
| 4 | `1001D7DA: neg         eax` | `1001D7BA: neg         eax` |
| 5 | `1001D7DC: sbb         eax,eax` | `1001D7BC: sbb         eax,eax` |
| 6 | `1001D7DE: neg         eax` | `1001D7BE: neg         eax` |
| 7 | `1001D7E0: ret         4` | `1001D7C0: ret         4` |
| 8 | `1001D7E3: nop` | `1001D7C3: nop` |
| 9 | `1001D7E4: nop` | `1001D7C4: nop` |
| 10 | `1001D7E5: nop` | `1001D7C5: nop` |
| 11 | `1001D7E6: nop` | `1001D7C6: nop` |
| 12 | `1001D7E7: nop` | `1001D7C7: nop` |
| 13 | `1001D7E8: nop` | `1001D7C8: nop` |
| 14 | `1001D7E9: nop` | `1001D7C9: nop` |
| 15 | `1001D7EA: nop` | `1001D7CA: nop` |
| 16 | `1001D7EB: nop` | `1001D7CB: nop` |
| 17 | `1001D7EC: nop` | `1001D7CC: nop` |
| 18 | `1001D7ED: nop` | `1001D7CD: nop` |
| 19 | `1001D7EE: nop` | `1001D7CE: nop` |
| 20 | `1001D7EF: nop` | `1001D7CF: nop` |
| 21 | `1001D7F0: push        ecx` | `1001D7D0: push        ecx` |
| 22 | `1001D7F1: push        esi` | `1001D7D1: push        esi` |
| 23 | `1001D7F2: push        edi` | `1001D7D2: push        edi` |
| 24 | `1001D7F3: mov         edi,dword ptr [esp+10h]` | `1001D7D3: mov         edi,dword ptr [esp+10h]` |
| 25 | `1001D7F7: push        edi` | `1001D7D7: push        edi` |


**ord 12 / `bInitWorkArea`**（A `0x10016960`；B `0x10016940`）

| # | A（原文） | B（原文） |
|---:|---|---|
| 1 | `10016960: sub         esp,8` | `10016940: sub         esp,8` |
| 2 | `10016963: mov         dx,word ptr ds:[1008D878h]` | `10016943: mov         dx,word ptr ds:[1008D908h]` |
| 3 | `1001696A: push        ebp` | `1001694A: push        ebp` |
| 4 | `1001696B: push        esi` | `1001694B: push        esi` |
| 5 | `1001696C: xor         esi,esi` | `1001694C: xor         esi,esi` |
| 6 | `1001696E: test        dx,dx` | `1001694E: test        dx,dx` |
| 7 | `10016971: mov         dword ptr [esp+8],esi` | `10016951: mov         dword ptr [esp+8],esi` |
| 8 | `10016975: jle         100169AA` | `10016955: jle         1001698A` |
| 9 | `10016977: mov         ebp,dword ptr ds:[1008D8A4h]` | `10016957: mov         ebp,dword ptr ds:[1008D934h]` |
| 10 | `1001697D: movsx       eax,si` | `1001695D: movsx       eax,si` |
| 11 | `10016980: lea         ecx,[eax+eax*2]` | `10016960: lea         ecx,[eax+eax*2]` |
| 12 | `10016983: lea         ecx,[ecx+ecx*8]` | `10016963: lea         ecx,[ecx+ecx*8]` |
| 13 | `10016986: lea         eax,[eax+ecx*4]` | `10016966: lea         eax,[eax+ecx*4]` |
| 14 | `10016989: cmp         word ptr [ebp+eax*2],0` | `10016969: cmp         word ptr [ebp+eax*2],0` |
| 15 | `1001698F: je          1001699D` | `1001696F: je          1001697D` |
| 16 | `10016991: inc         esi` | `10016971: inc         esi` |
| 17 | `10016992: cmp         si,dx` | `10016972: cmp         si,dx` |
| 18 | `10016995: jl          1001697D` | `10016975: jl          1001695D` |
| 19 | `10016997: mov         dword ptr [esp+8],esi` | `10016977: mov         dword ptr [esp+8],esi` |
| 20 | `1001699B: jmp         100169AA` | `1001697B: jmp         1001698A` |
| 21 | `1001699D: cmp         si,dx` | `1001697D: cmp         si,dx` |
| 22 | `100169A0: mov         dword ptr [esp+8],esi` | `10016980: mov         dword ptr [esp+8],esi` |
| 23 | `100169A4: jl          10016A92` | `10016984: jl          10016A72` |
| 24 | `100169AA: mov         ecx,dword ptr ds:[1008D878h]` | `1001698A: mov         ecx,dword ptr ds:[1008D908h]` |
| 25 | `100169B0: push        ebx` | `10016990: push        ebx` |


**ord 7 / `bLoadFile`**（A `0x1001C0C0`；B `0x1001C0A0`）

| # | A（原文） | B（原文） |
|---:|---|---|
| 1 | `1001C0C0: sub         esp,0Ch` | `1001C0A0: sub         esp,0Ch` |
| 2 | `1001C0C3: mov         eax,dword ptr [esp+10h]` | `1001C0A3: mov         eax,dword ptr [esp+10h]` |
| 3 | `1001C0C7: mov         dword ptr [esp+4],0` | `1001C0A7: mov         dword ptr [esp+4],0` |
| 4 | `1001C0CF: push        eax` | `1001C0AF: push        eax` |
| 5 | `1001C0D0: call        10016B90` | `1001C0B0: call        10016B70` |
| 6 | `1001C0D5: test        eax,eax` | `1001C0B5: test        eax,eax` |
| 7 | `1001C0D7: mov         dword ptr [esp+8],eax` | `1001C0B7: mov         dword ptr [esp+8],eax` |
| 8 | `1001C0DB: jne         1001C0E6` | `1001C0BB: jne         1001C0C6` |
| 9 | `1001C0DD: xor         ax,ax` | `1001C0BD: xor         ax,ax` |
| 10 | `1001C0E0: add         esp,0Ch` | `1001C0C0: add         esp,0Ch` |
| 11 | `1001C0E3: ret         4` | `1001C0C3: ret         4` |
| 12 | `1001C0E6: test        byte ptr [eax+00000EB7h],1Eh` | `1001C0C6: test        byte ptr [eax+00000EB7h],1Eh` |
| 13 | `1001C0ED: je          1001C0F8` | `1001C0CD: je          1001C0D8` |
| 14 | `1001C0EF: xor         ax,ax` | `1001C0CF: xor         ax,ax` |
| 15 | `1001C0F2: add         esp,0Ch` | `1001C0D2: add         esp,0Ch` |
| 16 | `1001C0F5: ret         4` | `1001C0D5: ret         4` |
| 17 | `1001C0F8: push        ebx` | `1001C0D8: push        ebx` |
| 18 | `1001C0F9: push        ebp` | `1001C0D9: push        ebp` |
| 19 | `1001C0FA: push        esi` | `1001C0DA: push        esi` |
| 20 | `1001C0FB: push        edi` | `1001C0DB: push        edi` |
| 21 | `1001C0FC: call        1003ED30` | `1001C0DC: call        1003EDD0` |
| 22 | `1001C101: push        100h` | `1001C0E1: push        100h` |
| 23 | `1001C106: call        10076B34` | `1001C0E6: call        10076BB4` |
| 24 | `1001C10B: push        20h` | `1001C0EB: push        20h` |
| 25 | `1001C10D: mov         esi,eax` | `1001C0ED: mov         esi,eax` |

**判定：逻辑已变（抽样未能支持“仅地址偏移”）。** 证据：`bOpenArea` 前 25 条中 A 调用 `10014680`、B 调用 `10014660`，且跳转目标表地址不同；`bIsOpenArea` 调用目标分别为 `10016B90` 与 `10016B70`；`bInitWorkArea` 中访问的全局地址分别为 `1008D878`/`1008D8A4` 与 `1008D908`/`1008D934`；`bLoadFile` 调用目标分别为 `10016B90` 与 `10016B70`，后续调用地址亦有差异（如 `1003ED30`/`1003EDD0`）。虽指令形态及部分控制流程相似，但外部调用目标和全局数据地址并非单纯函数起始地址平移，不能据此判为两份函数体逻辑一致。

### 14.4 对第 1~13 章结论的影响声明

> **第 1~13 章所有 RVA 结论均基于 `D:\GIS\mapgis67\program\bas60.dll`（2005-04-05，SHA-256 `440FC0D0C1ACE6FC222CBDEBFAB600ED4B1F9EB56E8E98DB4928F4F3690BBA2B`）。本机另存在 `D:\AI Playground\GIS\mapgis67\program\bas60.dll`（2005-11-25，SHA-256 `680029D3ED7A04338A6799F1E16CAB30D6E421D13E3D8C66BBECCB057A50EE24`），其 859 个 ordinal 中有 843 个 RVA 与前一份不同（低区普遍 -0x20）。若 32 位宿主实际加载的是后者，第 1~13 章的全部 RVA 必须按第 14.2 节对照表换算或重新取证后使用。**
>
> **另：A 版 `MCONFIG.GIS` 的 5 段 `GISENV` 路径全部指向本机不存在的 `C:\TOOLS\MAPGIS67`；B 版全部指向真实存在的 `D:\AI PLAYGROUND\GIS\MAPGIS67`。这解释了 P0 以来「SLIB 指向陈旧路径」现象的根源。**
### 14.5 宿主实际加载 A 版的确认与 B 版偏移作废声明

#### 14.5.1 加载 A 版的证据链

1. `MAPGIS_HOME` 在 process / User / Machine 三处全部为空（已独立实测确认）。
2. `worker_runtime.py:53-58` 的 `_mapgis_root()` 回退顺序为：`MAPGIS_HOME` → 显式入参 → `D:\GIS\mapgis67` → `D:\AI Playground\GIS\mapgis67`，取第一个含 `Program` 子目录的路径，因此必然选中 A 版。
3. `p1_region_build.py` 的 8 处（612/707/874/1064/1127/1232/1455/1585 行）均使用 `os.environ.get("MAPGIS_HOME", r"D:\GIS\mapgis67")`，同样落到 A 版。
4. `_prepare_gis_env()`（`worker_runtime.py:167-199`）使用 `ctypes.WinDLL(str(program / "bas60.dll"))` 按绝对路径加载，不经过注册表/TypeLib，因此注册表指向 B 版不影响宿主实际加载。

#### 14.5.2 B 版偏移在本项目运行时中作废

第 14.3 节记录的 B 版地址（`link_head=0x1008D928`、容量 `0x1008D908`、表基址 `0x1008D934`）只在加载 B 版 `bas60.dll` 时成立。既然宿主实际加载 A 版，B 版的 `+0x90` 数据段偏移不适用于本项目运行时；本项目运行时内存直读必须使用 A 版偏移：

- `link_head` = `base + 0x8D898`
- 容量 = `base + 0x8D878`
- 表基址 = `base + 0x8D8A4`

**第 14.3 节的 B 版对照表保留作档案，但不得用于本项目的内存直读。**

#### 14.5.3 对 14.1 定性的修正

A 版 `MCONFIG.GIS` 中记录的路径全部不存在，但这不是 P0 补丁遗漏。`_prepare_gis_env()` 在第 180 行通过内存注入 basroot 的 5 段路径，替代了原始配置路径；宿主实际运行时使用这 5 段内存注入值，不读 `MCONFIG.GIS` 的对应路径：

```python
paths = [root / "Clib", program, Path.cwd(), Path(os.getenv("TEMP")...), root / "Slib"]
```

因此，14.1 中关于「MCONFIG 指向不存在路径」的定性应修正为：**A 版 MCONFIG.GIS 的原始值不可用，但宿主通过 `_prepare_gis_env` 内存注入替代，实际运行时不读 MCONFIG 的那 5 段。**

#### 14.5.4 磁盘真实目录名与注入值的大小写对照

`D:\GIS\mapgis67` 下的真实子目录名及注入值如下：

| 槽位 | 磁盘真实目录名 / 实际值 | 注入值 | 存在 |
|---|---|---|---|
| CLIB | `CLIB` | `Clib`（`D:\GIS\mapgis67\Clib`） | 是 |
| SYS | `program` | `Program`（`D:\GIS\mapgis67\Program`） | 是 |
| CUR | 探针 workdir | `Path.cwd()` | 是 |
| TEMP | `%TEMP%` | `Path(os.getenv("TEMP")...)` | 是 |
| SLIB | `Slib` | `Slib`（`D:\GIS\mapgis67\Slib`） | 是 |

Windows `Path.is_dir()` 大小写不敏感，因此上述目录存在性校验会通过。不过，2005 年的 MapGIS 代码若以大小写敏感方式拼接路径，可能静默失败；**待二进制线诊断，本轮未验证是否影响 MapGIS 内部拼路径。**


## 15. 第 19 轮：Topo60.dll 造区 C API 全量 ABI 确认

### 15.1 _AutoMakeRegion（ord 19）完整参数与 ABI——已解出

导出表 `temp/abi/Topo60.exports.txt`：ord 19，RVA `0x1A6F0`。入口序言在 `1001A6F0–1001A6F6` 建立 EBP 帧；反汇编读到 `[ebp+08h]`、`[ebp+0Ch]`、`[ebp+10h]`、`[ebp+14h]`、`[ebp+18h]`、`[ebp+1Ch]`。最大实参偏移 `0x1C`，据此是 6 个 4 字节槽（24 字节）。两个函数出口为 `1001A72F: ret 18h` 与 `1001AB8C: ret 18h`；立即数一致，判定 `__stdcall`，24 字节参数栈，**可安全调用**。`1001ABA5: ret` 是从 `1001AB90` 起始的后继函数出口，不属于本函数；`1001AB8F` 是间隔填充 nop。

| 槽 | EBP 偏移 | ABI/现有语义线索 |
|---|---:|---|
| 1 | `+08h` | 4 字节；传入有效性间接调用 `100225A2`，结果以 `test ax,ax`、`jg` 判定。工作区/对象句柄为最佳推断。 |
| 2 | `+0Ch` | 4 字节；被作为地址读取其 `+0、+4、+8、+0Ch` 字段（`1001A950–1001A962`），因此是结构指针。 |
| 3 | `+10h` | 4 字节；整数/索引型候选；传给 `10019E60`，其后续是否按 short 处理尚未由当前片段完全确证。 |
| 4 | `+14h` | 4 字节；传给 `10019E60`，并在处理路径上与第 3 槽配合使用；更细类型未确证。 |
| 5 | `+18h` | 4 字节指针；空值判断后在 `1001A70C` 写 `dword ptr [esi+5]=0`。 |
| 6 | `+1Ch` | 4 字节整数/标志候选；`1001AA91–1001AA96` 检查是否为零并选择分支。 |

### 15.2 _TopoCheck（ord 6）与 _ItsafCrossClip（ord 11）——已解出

| 导出 | 入口 | 出口（地址及指令） | 参数栈 | 调用约定与判定 |
|---|---:|---|---:|---|
| `_TopoCheck` ord 6 | `0xD020` | `1000D054: ret 8`；`1000D06E: ret 8` | 8 字节，2 个 4 字节槽 | `__stdcall`；出口一致，**可安全调用**。 |
| `_ItsafCrossClip` ord 11 | `0x1AF90` | `1001B214: ret 14h`；`1001B221: ret 14h` | 20 字节，5 个 4 字节槽 | `__stdcall`；出口一致，**可安全调用**。 |

### 15.3 AutoLinkLine（ord 36）与 _Topo（ord 20）——逐条累加解出

**`AutoLinkLine`（RVA `0xFA20`）**：`1000FA20: sub esp,8Ch` 后偏移 `0x8C`；`1000FA26: push ebx` 加 4，累计 `0x90`；`1000FA27: push edi` 加 4，累计 `0x94`。此时 `1000FA28` 的 `[esp+9Ch]` 对应函数入口栈 `S+8`（第 2 槽；`S` 为入口 ESP，`[S]` 是返回地址）。之后 `1000FA3F/1000FA41` 两次 push 0，累计偏移 `0x9C`；所以 `1000FA41–1000FA4F` 的 `[esp+ACh]`、`[esp+A8h]`、`[esp+A0h]` 依次映射入口 `S+0x10`（槽 4）、`S+0x0C`（槽 3）、`S+4`（槽 1）。终出口 `1000FFF6: ret 18h` 与 `10010004: ret 18h`，中间分支是 `1000FFF9`，随后恢复寄存器与局部栈。判定 24 字节、6 个 4 字节参数、`__stdcall`，出口一致，**可安全调用**。参数用途线索：槽 1、2、3、4 分别参与 `100128C0` 的传参/数据处理（槽 2 在入口取出存入 EDI）；槽 5、6 的用途仅凭入口参数槽量无法定型，具体类型不臆断。

**`_Topo`（RVA `0xF900`）**：入口 `1000F900: sub esp,0Ch` 累计 `0x0C`；`1000F903: push ebp` → `0x10`；`1000F904: push esi` → `0x14`；`1000F905: push edi` → `0x18`；`1000F906: push 10025180h` → `0x1C`；`1000F90B` 的 call 返回后栈平衡不变。于是 `1000F914: [esp+24h]` 映射入口 `S+8`，即第 2 槽。随后 `1000F910` 另 push 0、`1000F918` push edi 和 `1000F91E` 再 push edi，临时深度分别加 4；这些 call 入参不能按原入口槽误读。出口 `1000FA12: ret 10h`，此前 `1000FA0F: add esp,0Ch`，出口后至少连续 2 个 nop（`1000FA15–1000FA16`）。故参数栈 16 字节、4 槽、`__stdcall`，**可安全调用**。已见槽 2 被用作 `edi`（`1000F914–1000F919`）传递至处理调用；其余槽类型和精确语义未由上述入口取参锚点充分确认。

### 15.4 _AutoMakeRegion 6 个参数语义推断（实证 vs 推断）

| 参数 | 结论 | 依据与证据等级 |
|---|---|---|
| 1 | 工作区/对象句柄 | **实证**：`1001A70F` 取出并在 `1001A71C` 调 `100225A2`；测试返回 AX，只有正值继续。句柄语义为**高置信推断**。 |
| 2 | 指向四字段结构的指针 | **实证**：`1001A950` 取该值为 EAX，`1001A958–1001A962` 读取 `[eax+4]`、`[eax+8]`、`[eax+0Ch]`、`[eax]`。具体结构名与字段含义未证。 |
| 3 | 4 字节标量，可能是数目/索引或枚举 | **实证**：作为值传给 `10019E60`（`1001A743–1001A74D`），并于 `1001A78C` 读入 ECX；精确用途/short 类型未证，未观察到可据此断言其调用 ABI 槽宽为 2 字节的证据。 |
| 4 | 4 字节标量或指针候选 | **实证**：`1001A798` 读取并作为实参传递；具体类型未定。 |
| 5 | 输出结构指针 | **实证**：`1001A6FE` 读取、`1001A703` 判空、`1001A70C` 清写偏移 `+5`。之后把 `esi+5` 当计数字段使用；按该计数访问变长记录，记录中可见 `+1` 处清零、`+5/+9` 两个 dword 写入（`1001A9C6–1001AA48`）。据此可推为带计数及记录数组的输出结构，但总布局/容量/字段语义仍是**推断**。 |
| 6 | 4 字节布尔/模式标志 | **实证**：`1001AA91–1001AA96` 检测零与非零并分流。布尔/模式标志是**推断**。 |

`100225A2` 的真实代码是 `100225A2: jmp dword ptr ds:[10023304h]`，属于 IAT 间接跳板；当前静态转储没有 IAT 实际目标代码。因此只能实证它把控制权交给导入目标、调用者要求其返回 AX>0；无法从此处证明目标具体查验的字段或返回正值条件。输出结构可证的只是偏移 `+5` 起被当作 4 字节计数（首次清零、随后读写）；它不是足以还原 C 结构定义的完整证据。

### 15.5 订正：_ItsafCrossClip 的第三个出口属下一个函数

`1001B22D–1001B22F` 为三个 nop；`1001B230: push ebp` 是紧接着的函数入口，`1001B231: mov ebp,esp` 建帧。`1001B250: ret` 属于该后继函数，不属于 `_ItsafCrossClip`。故本函数只有 `1001B214`、`1001B221` 两个 `ret 14h` 出口，不存在 20/0 字节恢复冲突。

### 15.6 轨道 A：运行时 LoadTypeLibEx 提取结果（coclass 实现的接口）

使用 64 位 venv Python 执行 `temp/abi/r19_extract_typelib.py`；脚本仅调用 `oleaut32!LoadTypeLibEx`，传入 `REGKIND_NONE=0`，并从 `ITypeLib/ITypeInfo` vtable 读取函数描述（包括 `oVft`、参数 VARTYPE/flags）及 coclass `GetRefTypeOfImplType`、`GetImplTypeFlags` 结果。输出文件：`temp/abi/r19_coclass_impl.json`。对 MapGisBasCom1.dll 的实际结果：

| coclass | 实现接口（IID；impl flags） | 实现 `IWorkArea`（IID `{11257910-7E9C-4B29-8D35-4E2613C732C9}`） |
|---|---|---|
| `PntArea` | `IPntArea` `{2AE04736-0BD6-43BC-B0EB-F3665C45F970}`（1）；`IAi` `{38353229-EC9D-4711-B0DA-7B1287D1C3A4}`（0） | 否 |
| `LinArea` | `ILinArea` `{1F6C4870-83A1-4097-861D-348DAFDB8BE6}`（1）；`IAi` `{38353229-EC9D-4711-B0DA-7B1287D1C3A4}`（0） | 否 |
| `RegArea` | `IRegArea` `{C4998416-DAB4-4A86-8FE0-324BC01CA018}`（1）；`IAi` `{38353229-EC9D-4711-B0DA-7B1287D1C3A4}`（0） | 否 |

**结论：这三个 Area coclass 均未在其 TypeLib 实现接口列表中实现该 IID 的 `IWorkArea`。** 三文件均通过 `REGKIND_NONE` 加载；完整提取结果（包括全部类型和函数描述）在 JSON 中。提取器本身不触碰注册表。

### 15.7 basfile.dll 51 个具名导出全表

输入为 `D:\GIS\mapgis67\programasfile.dll`；`dumpbin /exports` 实跑输出保存于 `temp/abi/r19_basfile.exports.txt`。下表的 RVA 与名字逐项取自该输出；含 Open/Load/Save/File 的名称已重点标记。

| Ordinal | RVA | 名称 | 标记 |
|---:|---:|---|---|
| 2 | `0x000010d0` | <code>??0CMapGisFile&#64;&#64;QAE@ABV0&#64;&#64;Z</code> | **重点（命中 Open/Load/Save/File）**
| 3 | `0x00001320` | <code>??0CMapGisFile&#64;&#64;QAE@DIPBDI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 4 | `0x000014e0` | <code>??0CMapGisFile&#64;&#64;QAE@H@Z</code> | **重点（命中 Open/Load/Save/File）**
| 5 | `0x00001760` | <code>??0CMapGisFile&#64;&#64;QAE@PADID@Z</code> | **重点（命中 Open/Load/Save/File）**
| 6 | `0x000015e0` | <code>??0CMapGisFile&#64;&#64;QAE@PAVCFile&#64;&#64;@Z</code> | **重点（命中 Open/Load/Save/File）**
| 7 | `0x00001660` | <code>??0CMapGisFile&#64;&#64;QAE@PBDI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 8 | `0x00001270` | <code>??0CSmartFile&#64;&#64;QAE@ABV0&#64;&#64;Z</code> | **重点（命中 Open/Load/Save/File）**
| 9 | `0x000022b0` | <code>??0CSmartFile&#64;&#64;QAE@DIPBDI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 10 | `0x00002350` | <code>??0CSmartFile&#64;&#64;QAE@H@Z</code> | **重点（命中 Open/Load/Save/File）**
| 11 | `0x00002220` | <code>??0CSmartFile&#64;&#64;QAE@PADID@Z</code> | **重点（命中 Open/Load/Save/File）**
| 12 | `0x000023e0` | <code>??0CSmartFile&#64;&#64;QAE@PAVCFile&#64;&#64;@Z</code> | **重点（命中 Open/Load/Save/File）**
| 13 | `0x00002470` | <code>??0CSmartFile&#64;&#64;QAE@PBDI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 14 | `0x000017c0` | <code>??1CMapGisFile&#64;&#64;UAE@XZ</code> | **重点（命中 Open/Load/Save/File）**
| 15 | `0x00002500` | <code>??1CSmartFile&#64;&#64;UAE@XZ</code> | **重点（命中 Open/Load/Save/File）**
| 16 | `0x00001160` | <code>??4CMapGisFile&#64;&#64;QAEAAV0@ABV0&#64;&#64;Z</code> | **重点（命中 Open/Load/Save/File）**
| 17 | `0x00001290` | <code>??4CSmartFile&#64;&#64;QAEAAV0@ABV0&#64;&#64;Z</code> | **重点（命中 Open/Load/Save/File）**
| 18 | `0x00003204` | <code>??_7CMapGisFile&#64;&#64;6B@</code> | **重点（命中 Open/Load/Save/File）**
| 19 | `0x0000322c` | <code>??_7CSmartFile&#64;&#64;6B@</code> | **重点（命中 Open/Load/Save/File）**
| 20 | `0x000011f0` | <code>??_FCMapGisFile&#64;&#64;QAEXXZ</code> | **重点（命中 Open/Load/Save/File）**
| 21 | `0x000012a0` | <code>??_FCSmartFile&#64;&#64;QAEXXZ</code> | **重点（命中 Open/Load/Save/File）**
| 22 | `0x00001fb0` | <code>?CanExchangeData@CMapGisFile&#64;&#64;UAEFXZ</code> | **重点（命中 Open/Load/Save/File）**
| 23 | `0x00002540` | <code>?CanExchangeData@CSmartFile&#64;&#64;QAEFXZ</code> | **重点（命中 Open/Load/Save/File）**
| 24 | `0x00001d80` | <code>?ExchangeData@CMapGisFile&#64;&#64;UAEFD@Z</code> | **重点（命中 Open/Load/Save/File）**
| 25 | `0x00002650` | <code>?ExchangeData@CSmartFile&#64;&#64;QAEFD@Z</code> | **重点（命中 Open/Load/Save/File）**
| 26 | `0x00002550` | <code>?GetCurMediaMode@CSmartFile&#64;&#64;QAEDXZ</code> | **重点（命中 Open/Load/Save/File）**
| 27 | `0x00001a00` | <code>?GetLength@CMapGisFile&#64;&#64;UAEKXZ</code> | **重点（命中 Open/Load/Save/File）**
| 28 | `0x000025d0` | <code>?GetLength@CSmartFile&#64;&#64;QAEKXZ</code> | **重点（命中 Open/Load/Save/File）**
| 29 | `0x00002670` | <code>?GetMapGisFilePtr@CSmartFile&#64;&#64;QAEPAVCMapGisFile&#64;&#64;XZ</code> | **重点（命中 Open/Load/Save/File）**
| 30 | `0x00001950` | <code>?GetPosition@CMapGisFile&#64;&#64;UBEKXZ</code> | **重点（命中 Open/Load/Save/File）**
| 31 | `0x00002580` | <code>?GetPosition@CSmartFile&#64;&#64;QAEKXZ</code> | **重点（命中 Open/Load/Save/File）**
| 32 | `0x00002520` | <code>?IsOK@CSmartFile&#64;&#64;QAEFXZ</code> | **重点（命中 Open/Load/Save/File）**
| 33 | `0x00001a30` | <code>?Read@CMapGisFile&#64;&#64;UAEIPAXI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 34 | `0x000025e0` | <code>?Read@CSmartFile&#64;&#64;QAEIPAXI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 35 | `0x00001d30` | <code>?ReadMemPtr@CMapGisFile&#64;&#64;UAEPAXI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 36 | `0x00002610` | <code>?ReadMemPtr@CSmartFile&#64;&#64;QAEPAXI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 37 | `0x000018d0` | <code>?Seek@CMapGisFile&#64;&#64;UAEJJI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 38 | `0x00002590` | <code>?Seek@CSmartFile&#64;&#64;QAEJJI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 39 | `0x000018b0` | <code>?SeekToBegin@CMapGisFile&#64;&#64;QAEXXZ</code> | **重点（命中 Open/Load/Save/File）**
| 40 | `0x00002570` | <code>?SeekToBegin@CSmartFile&#64;&#64;QAEXXZ</code> | **重点（命中 Open/Load/Save/File）**
| 41 | `0x00001870` | <code>?SeekToEnd@CMapGisFile&#64;&#64;QAEKXZ</code> | **重点（命中 Open/Load/Save/File）**
| 42 | `0x00002560` | <code>?SeekToEnd@CSmartFile&#64;&#64;QAEKXZ</code> | **重点（命中 Open/Load/Save/File）**
| 43 | `0x00001980` | <code>?SetLength@CMapGisFile&#64;&#64;UAEXK@Z</code> | **重点（命中 Open/Load/Save/File）**
| 44 | `0x000025b0` | <code>?SetLength@CSmartFile&#64;&#64;QAEXK@Z</code> | **重点（命中 Open/Load/Save/File）**
| 45 | `0x00001b20` | <code>?Write@CMapGisFile&#64;&#64;UAEXPBXI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 46 | `0x00002630` | <code>?Write@CSmartFile&#64;&#64;QAEXPBXI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 47 | `0x00001fc0` | <code>?new_CMapGisFile&#64;&#64;YAPAVCMapGisFile&#64;&#64;DIPBDI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 48 | `0x00002040` | <code>?new_CMapGisFile&#64;&#64;YAPAVCMapGisFile&#64;&#64;H@Z</code> | **重点（命中 Open/Load/Save/File）**
| 49 | `0x000021a0` | <code>?new_CMapGisFile&#64;&#64;YAPAVCMapGisFile&#64;&#64;PADID@Z</code> | **重点（命中 Open/Load/Save/File）**
| 50 | `0x000020b0` | <code>?new_CMapGisFile&#64;&#64;YAPAVCMapGisFile&#64;&#64;PAVCFile&#64;&#64;@Z</code> | **重点（命中 Open/Load/Save/File）**
| 51 | `0x00002120` | <code>?new_CMapGisFile&#64;&#64;YAPAVCMapGisFile&#64;&#64;PBDI@Z</code> | **重点（命中 Open/Load/Save/File）**
| 1 | `0x00002680` | `basfile_TestFun` | **重点（命中 Open/Load/Save/File）**

### 15.8 P1 造区的最短可行调用序列（基于已解出 ABI）

以下是 ABI 层面的最短次序，不虚构 `_AutoMakeRegion` 各业务参数具体值；执行造区仍须由调用方提供经验证的有效数据。

1. 在调用方分配并零初始化 `C60_WorkArea` 对象存储，调用 `bas60.dll` 的 <code>??0C60_WorkArea&#64;&#64;QAE@XZ</code>（RVA `0x3850`）构造对象。构造函数无显式参数，`this` 按 x86 MSVC `__thiscall` 放入 ECX；判据是构造完成、对象内存可用。
2. 将该 work-area/对象句柄作为 `_AutoMakeRegion` 第 1 槽候选传入；其余 5 槽依次为第 2 槽结构指针、第 3/4 槽标量候选、第 5 槽可写输出结构、第 6 槽模式/标志候选。按 6 个 32 位槽由右向左压栈（24 字节），以 `__stdcall` 调 ord 19 / RVA `0x1A6F0`；返回时被调者清 24 字节。判据：函数内部有效性目标 `100225A2` 返回 AX>0 才进入主处理；失败早退也同样清 24 字节。输出结构按 `+5` 计数槽至少需满足目标实际布局与容量要求，不能仅据本反汇编自行猜造。
3. 对造区处理结果调用 `_TopoCheck` ord 6 / RVA `0xD020`，传入两个经该函数真实接口语义确认的 32 位参数；压入 8 字节、`__stdcall`。判据：任一出口均清 8 字节；其业务成功/失败返回值约定未由本轮出口 ABI 取证确定，应由调用层的已知契约判读。

本节只定义最短的构造→造区→拓扑检查 ABI 次序；没有把不明的参数用途伪装成已验证签名，也不表示凭当前证据已具备生产调用所需的数据结构定义。

## 16. 第 20 轮：IAi 接口全解、Load 来源穷举与 Topo 参数槽分析

本章只读取已有 JSON、反汇编及导入表文本，没有重新装载类型库或执行目标程序。类型库来源为 `temp/abi/r19_coclass_impl.json`；指令来源为 `temp/abi/Topo60.disasm.txt`（下文行号从 1 开始，VA 基址为 `0x10000000`）。完整遍历结果保存于 `temp/abi/r20_typelib_findings.json`。栈槽数与逻辑参数数在本章区分：一个 double 占两个 DWORD 槽。

### 16.1 IAi 接口完整方法表（IID 38353229-EC9D-4711-B0DA-7B1287D1C3A4）

实证来源：JSON 的 `MapGisBasCom1.dll` → `types[name=IAi]`（定义始于行 34601），`typekind=4`。oVft 单位为字节，原样保留提取值；这里的 8 字节间距不能直接当作目标 x86 DLL 的本机虚表偏移。PTR 只表示 `vt=26`，不补造指向类型或返回类型；`vt=23` 记为 UINT，与 `vt=19` 的 UI4 区分。

| 成员 | memid | oVft | invkind | 全部参数（原顺序） |
|---|---:|---:|---|---|
| `QueryInterface` | 1610612736 | 0 | 1（FUNC） | `riid: PTR[in]`, `ppvObj: PTR[out]` |
| `AddRef` | 1610612737 | 8 | 1（FUNC） | 无参 |
| `Release` | 1610612738 | 16 | 1（FUNC） | 无参 |
| `GetTypeInfoCount` | 1610678272 | 24 | 1（FUNC） | `pctinfo: PTR[out]` |
| `GetTypeInfo` | 1610678273 | 32 | 1（FUNC） | `itinfo: UINT[in]`, `lcid: UI4[in]`, `pptinfo: PTR[out]` |
| `GetIDsOfNames` | 1610678274 | 40 | 1（FUNC） | `riid: PTR[in]`, `rgszNames: PTR[in]`, `cNames: UINT[in]`, `lcid: UI4[in]`, `rgdispid: PTR[out]` |
| `Invoke` | 1610678275 | 48 | 1（FUNC） | `dispidMember: I4[in]`, `riid: PTR[in]`, `lcid: UI4[in]`, `wFlags: UI2[in]`, `pdispparams: PTR[in]`, `pvarResult: PTR[out]`, `pexcepinfo: PTR[out]`, `puArgErr: PTR[out]` |
| `ai` | 0 | 56 | 2（PROPERTYGET） | 无参 |
| `Attach` | 2 | 64 | 1（FUNC） | `ai: I2[in]`, `freeAiFlg: I2[in,optional,has_default]` |
| `Detach` | 3 | 72 | 1（FUNC） | 无参 |

原始参数标志 `1=in`、`2=out`、`49=0x31=in+optional+has_default`。JSON 未记录默认值本身，不填写具体默认值。**IAi 的业务成员只有 ai / Attach / Detach，没有 Load。**

### 16.2 实现 IAi 的 coclass 清单

实证来源：同一 JSON 的 `implemented_interfaces`。五个 Area 类业务接口均为 `flags=1`，IAi 均为 `flags=0`。IAi 是共同实现接口，不据此断言业务接口以 IAi 为父接口。

| coclass | CLSID | 完整实现接口清单 | JSON 定义行 |
|---|---|---|---:|
| `PntArea` | `{815B7C63-500E-4D86-BFFD-35677B9CEC53}` | `IPntArea`, `IAi` | 41152 |
| `LinArea` | `{C18776C2-9AF5-4A6F-88C9-7F96F2E6DDF8}` | `ILinArea`, `IAi` | 42737 |
| `RegArea` | `{6F5430C6-5A6D-4D4C-88C4-CAFFAFF66AF1}` | `IRegArea`, `IAi` | 44226 |
| `NetArea` | `{6E94D263-D368-4B54-B25D-D9284DCFF1B4}` | `INetArea`, `IAi` | 45995 |
| `TblArea` | `{C398C95F-B378-455C-89F1-8404CA007DF6}` | `ITblArea`, `IAi` | 33462 |
| `WorkArea` | `{3ECB6564-8DC5-4480-93F2-0FFDFF1132A9}` | 仅 `IWorkArea` | 32415 |
| `VectWorkArea` | `{F9A4A1F0-0BB2-4678-A229-3E14176648D7}` | 仅 `IVectWorkArea` | 32890 |

本 JSON 没有 coclass 同时列出 IWorkArea 和 IAi；这不妨碍 Area 业务接口自身包含 Load。

### 16.3 全库 Load 方法穷举（VB6 area.Load() 来源判定）

遍历本 JSON 全部 **3 个 component、270 个 type、3271 个 function**，按 `function.name.casefold() == 'load'` 筛选，实际命中 **9 个**，全部位于 `MapGisBasCom1.dll`。“全库”限于该 JSON 的三个组件。行号指向各方法的 `name: Load`。

| 所属接口 | IID | memid | oVft | invkind | 参数组 | JSON 行 |
|---|---|---:|---:|---|---|---:|
| `IField_Head` | `{6F7478AA-46F1-48C8-9EFF-8E46DE9B6E41}` | 14 | 208 | 1（FUNC） | A | 9852 |
| `IRecord_Head` | `{DFD8B9C5-B4CF-4EE6-A952-5193043BA6AF}` | 10 | 144 | 1（FUNC） | A | 10237 |
| `IWorkArea` | `{11257910-7E9C-4B29-8D35-4E2613C732C9}` | 10015 | 208 | 1（FUNC） | B | 32793 |
| `IVectWorkArea` | `{416816AC-53E6-4FE0-9D06-E991A2C00DA0}` | 10015 | 208 | 1（FUNC） | B | 33268 |
| `ITblArea` | `{52BC6562-D49A-498C-B946-53EE613F04D6}` | 10015 | 208 | 1（FUNC） | B | 33846 |
| `IPntArea` | `{2AE04736-0BD6-43BC-B0EB-F3665C45F970}` | 10015 | 208 | 1（FUNC） | B | 41536 |
| `ILinArea` | `{1F6C4870-83A1-4097-861D-348DAFDB8BE6}` | 10015 | 208 | 1（FUNC） | B | 43121 |
| `IRegArea` | `{C4998416-DAB4-4A86-8FE0-324BC01CA018}` | 10015 | 208 | 1（FUNC） | B | 44610 |
| `INetArea` | `{284F2B3D-CCA3-4198-A8B1-75313038EEC7}` | 10015 | 208 | 1（FUNC） | B | 46379 |

参数组 A 完整顺序：`buf: PTR[in] (vt=26, flags=1)`、`nBufSize: I4[in] (vt=3, flags=1)`。参数组 B 完整顺序：`fName`、`szDSN`、`szLOG`、`szPSW`，四者全部为 `BSTR[in,optional,has_default] (vt=8, flags=49)`。原始参数逐条保存于 `r20_typelib_findings.json` 的 `loads`。

**明确判定：VB6 的 area.Load() 能在 6.7 类型库中对应到具体 Area 接口方法。** 若 area 是 RegArea，则来源候选为 `IRegArea::Load`；若为 PntArea / LinArea / NetArea / TblArea，则分别对应 `IPntArea::Load` / `ILinArea::Load` / `INetArea::Load` / `ITblArea::Load`。五个 coclass 的默认业务接口实际列出了该方法。字段头、记录头的 Load 有两个必选缓冲区参数，不是无参写法的首选解释。变量名 area 本身不能唯一确定 VB6 实际声明的类，也不能证明执行成功。

“IPntArea / ILinArea / IRegArea 均无 Load”与 JSON 不符，“全库只有 IWorkArea::Load”也不成立；**不能作出“实证链不可复用”的否定结论**。当前实证支持方法归属可对应，尚不等于确认完整运行链。

### 16.4 _AutoMakeRegion 第 2 参数四字段结构的语义

实证：`0x1001A743–0x1001A74D`（反汇编行 35924–35930）将 `[ebp+0Ch]` 原指针作为第二实参传给 `0x10019E60`；`0x1001A950–0x1001A96E`（行 36112–36126）另一次按 DWORD 拆装后调用 `0x100145D0`：

```text
1001A950 mov eax,dword ptr [ebp+0Ch]
1001A953 push 0
1001A955 mov ecx,dword ptr [eax+0Ch]
1001A958 mov edx,dword ptr [eax+8]
1001A95B push ecx
1001A95C mov ecx,dword ptr [eax+4]
1001A95F push edx
1001A960 mov edx,dword ptr [eax]
1001A962 mov eax,dword ptr [esp+58h]
1001A966 push ecx
1001A967 mov ecx,dword ptr [esp+2Ch]
1001A96B push edx
1001A96C push eax
1001A96D push ecx
1001A96E call 100145D0
```

设结构指针为 P，内部调用逻辑参数为 `(顶点数据候选, 数量候选, qword(P+0), qword(P+8), 0)`，共 28 字节；接收函数 `100146D9` / `100146E6` 的 `ret 1Ch`（行 27608 / 27616）与之吻合。两个坐标按值传递，不能因为搬运使用整数寄存器就解释成四个整数或指针。

| 32 位字段 | 读取与转发实证 | 接收后的用途实证 | 最佳语义推断 |
|---|---|---|---|
| `P+0` | `1001A960 mov edx,[eax]` → `1001A96B push edx` | 与 P+4 合为接收帧 `[ebp+10h]`；`1001460D fld qword ptr [ebp+10h]` | **推断**：参考点 X 的 double 低 32 位，不是独立整数 |
| `P+4` | `1001A95C mov ecx,[eax+4]` → `1001A966 push ecx` | 同一 qword 高位；`10014615 fld qword ptr [ecx]`、`10014617 fcomp st(2)` 与顶点分量比较 | **推断**：参考点 X 的 double 高 32 位 |
| `P+8` | `1001A958 mov edx,[eax+8]` → `1001A95F push edx` | 与 P+0Ch 合为接收帧 `[ebp+18h]`；`100145DD fld qword ptr [ebp+18h]`、`100145E0 fcom qword ptr [ecx+8]` | **推断**：参考点 Y 的 double 低 32 位 |
| `P+0Ch` | `1001A955 mov ecx,[eax+0Ch]` → `1001A95B push ecx` | 同一 qword 高位；随上述 Y 比较决定跨越分支 | **推断**：参考点 Y 的 double 高 32 位 |

接收端证据位于行 27510–27535。`10014642–10014661` 进一步执行 `fld` / `fsubr` / `fsub` / `fdivp` / `fmulp` / `fsubp` / `fcom`，进行浮点线段插值与比较；`100146C1 add ecx,10h`（行 27597）逐个前进 16 字节顶点。**实证**为两个 64 位浮点量参与顶点比较与交点计算；**推断**为二维参考点 `(x,y)` 与射线交点计数，而不是四标量包围框。

另一路：`10019ED3 mov edi,[ebp+0Ch]`（行 35108）取同一结构指针；`10019EFA–10019F14`（行 35123–35136）按 `+0Ch,+8,+4,+0` 搬运并调用 `100145D0`，末参数为可写交点缓冲区。`10019F37 fld qword ptr [ecx+2]` / `10019F3A fsub qword ptr [edi]`（行 35146–35147）把交点标量减去结构首个 double；交点记录还带 16 位方向字段。造区函数 `1001A973–1001A981`（行 36127–36133）检查交点计数奇偶性，偶数时清零 EBX。**推断**：参考点参与交点排序、筛选及奇偶包含判断；X/Y 名称与单位未获源码或类型声明确认。

向上检索实证：对整份 `Topo60.disasm.txt` 按不区分大小写的直接调用模式 `\bcall\s+1001A6F0\b` 穷举，命中 **0**；全文地址 `1001A6F0` 只出现于行 35890 的入口。因此该文本没有可列出的“构造 16 字节结构并直接调用 _AutoMakeRegion”的内部调用方。此结果不排除间接调用、通过导出地址调用或 DLL 外部调用，不能声称所有调用方不存在。

### 16.5 _Topo / AutoLinkLine 参数槽用途

统一用 S 表示函数入口 ESP；槽 1 为 `[S+4]`，槽 2 为 `[S+8]`，依此类推。调用参数按被调者接收顺序列出。

**_Topo：4 个 DWORD 槽，实证支持 3 个逻辑参数（两个工作区候选和一个 double）。** 来源：反汇编行 20695–20800。

| 原始槽 | 动态 ESP 取值与转发实证 | 用途推断 |
|---|---|---|
| 1 `[S+4]` | 序言后 ESP=`S-18h`；`1000F928 mov esi,[esp+1Ch]`。`1000F930` / `1000F94F` → `10022548(ESI,0/2,&局部值)`；`1000F96E` / `1000F97B` / `1000F9DB` → `10022710(ESI,400h/1000h,2/1)`；`1000F98F` → 内核 `100128C0` 第 1 槽；`1000F9B1` → `10022590(ESI,&局部值,&局部值)`；`1000F9E2` → `1000BE80(ESI,缓冲区)`；`1000F9F3` → `1000C6C0(EDI,ESI,缓冲区,局部值)` | **推断**：输入线工作区标识，亦接受内部状态/选项设置；未证明为对象内存指针 |
| 2 `[S+8]` | `1000F910 push 0` 后 ESP=`S-1Ch`；`1000F914 mov edi,[esp+24h]`。`1000F919` → `100225C0(EDI,0)`；`1000F91F` → `10022626(EDI)`；`1000F942` / `1000F961` → `100225F0(EDI,0/2,局部值)`；`1000F98F` → 内核第 2 槽；`1000F99B` → `1000BEE0(EDI,上下文)`；`1000F9A1` → `1002280C(EDI)`；`1000F9F3` → `1000C6C0` 第 1 槽 | **推断**：输出拓扑工作区标识，从初始化及接收结果判别方向 |
| 3 `[S+0Ch]` | `1000F980 push ebp`、`1000F981 push 0` 后 ESP=`S-20h`；`1000F987 mov edx,[esp+2Ch]` → `1000F98C push edx` → 内核第 3 槽 | **实证**：与槽 4 合为内核 `[ebp+10h]` qword 低位；**推断**：距离容差低 32 位 |
| 4 `[S+10h]` | 同一 ESP 下 `1000F983 mov ecx,[esp+30h]` → `1000F98B push ecx` → 内核第 4 槽 | **实证**：上述 qword 高位；**推断**：距离容差高 32 位 |

主调用 `1000F980–1000F98F` 的完整压栈顺序为 `push ebp; push 0; push ecx; push edx; push edi; push esi; call 100128C0`，接收顺序为 `(槽1,槽2,槽3,槽4,0,上下文)`。EBP 是 `1000F90B call 1000B920` 返回后由 `1000F912 mov ebp,eax` 保存的上下文，不能误认成栈帧指针。内核 `10012BFA fld qword ptr [ebp+10h]`、`10012BFD fadd qword ptr [eax+8]`、`10012C31 fsub qword ptr [ebp+10h]`（行 25137–25155）将槽 3/4 合成浮点量用于坐标加减，再交给 `10012820`；**推断**为距离容差。

**AutoLinkLine：6 个 DWORD 槽，实证支持 4 个逻辑参数（两个工作区候选和两个 double）。** 来源：反汇编行 20812–21344。

| 原始槽 | 动态 ESP 取值与转发实证 | 用途推断 |
|---|---|---|
| 1 `[S+4]` | 序言 ESP=`S-94h`，再 `1000FA3D push 0` / `1000FA3F push 0` 后 ESP=`S-9Ch`；`1000FA4F mov edx,[esp+A0h]` → `1000FA59 push edx` → `1000FA5A call 100128C0` 第 1 槽 | **推断**：输入线工作区标识；外层读取后只转发内核 |
| 2 `[S+8]` | `1000FA28 mov edi,[esp+9Ch]`（ESP=`S-94h`）；`1000FA32` → `100225C0(EDI,0)`；`1000FA38` → `10022626(EDI)`；`1000FA5A` → 内核第 2 槽；`1000FA73` → `100225EA(EDI,&局部值,&局部值)`；`1000FB4D` / `1000FBB1` / `1000FD58` / `1000FDD8` / `1000FE43` → `100225B4` 读取线数据；`1000FF2A`、`1000FF86`、`1000FF95`、`1000FFA2`、`1000FFAD`、`1000FFB8` 依次调 `100225DE`、`10022728`、`1002269E`、`10022734`、`10022596`、`10022746`，EDI 均为第 1 槽 | **推断**：输出且被继续拼接、改写的线工作区标识 |
| 3 `[S+0Ch]` | 两次压零后 `1000FA48 mov ecx,[esp+A8h]` → `1000FA57 push ecx` → 内核第 3 槽 | **实证**：与槽 4 合为内核 `[ebp+10h]` 的 double 低位；**推断**：拓扑预处理距离容差低位 |
| 4 `[S+10h]` | 同一 ESP 下 `1000FA41 mov eax,[esp+ACh]` → `1000FA56 push eax` → 内核第 4 槽 | **实证**：同一 double 高位；**推断**：距离容差高位 |
| 5 `[S+14h]` | 循环中额外保存 ESI、EBP 后 ESP=`S-9Ch`；`1000FC13 fcom qword ptr [esp+B0h]`、`1000FC2D fcomp qword ptr [esp+B0h]` 合并读取槽 5/6 | **实证**：64 位浮点比较阈值低位；**推断**：连接方向角容差低位，不是独立指针或整数 |
| 6 `[S+18h]` | 与槽 5 同一次 qword 读取，没有作为独立实参压给其它函数 | **实证**：同一浮点阈值高位；**推断**：方向角容差高位，单位未确定 |

`1000FA3D–1000FA5A` 的完整压栈顺序为 `push 0; push 0; push eax; push ecx; push edi; push edx; call 100128C0`，内核接收 `(槽1,槽2,槽3,槽4,0,0)`。槽 5/6 由外层用于连接判断：`1000FB6C` / `1000FB95` / `1000FBD4` / `1000FBFD` 调 `100142A0`，参数为相邻、间距 16 字节的顶点地址。随后 `1000FC09 fld [esp+54h]`、`1000FC0D fsub [esp+4Ch]`、`1000FC11 fabs` 与槽 5/6 比较；`1000FC25` 读取常量、`1000FC2B fsub st,st(1)` 后再次比较（行 20978–20993）。**实证**为端部方向计算结果之差的绝对值阈值及常量减差值比较；**推断**为方向角容差与周期差判断，不擅自确定角度单位或常量值。

以上 `100225xx` / `100226xx` / `100227xx` 中多处为导入跳板：`10022548`、`100225B4`、`100225C0`、`100225EA`、`100225F0`、`10022626`、`10022710` 的 `jmp [IAT]` 见反汇编行 46962、46980、46982、46989、46990、46999、47038。按 `Topo60.imports.txt` 行 248–330 的 bas60 IAT 首地址 `100232C8` 及各项 4 字节间距，分别对应 `bas60.dll` ordinal `98 / 1551 / 88 / 178 / 105 / 6 / 768`；保留地址及序号，不伪造业务名称。

方向计算的进一步实证：`100142B3–100142BB` 对两点坐标作差，`100142BD fpatan`（反汇编行 27162–27166）计算反正切；`100142DF` / `100142E5` 再乘两个常量（行 27176–27177）。因此角度用途有直接指令支持，缩放后的具体单位仍不补造。

### 16.6 对 P1 路线的影响判断

1. **方法归属修正**：Area 默认业务接口实际存在 Load，VB6 的方法写法有类型库对应；IAi 无 Load 不等于 Area 无 Load。成员与 coclass 关系仍不能证明具体 VB6 示例的变量声明、默认值及运行结果。
2. **结构解释修正**：_AutoMakeRegion 第 2 参数的四次 DWORD 搬运实际组成两个 double；最佳解释为二维参考点。四标量包围框或四指针的解释不符合接收端浮点指令。
3. **栈槽解释修正**：_Topo 的 16 字节对应两个工作区候选和一个 double；AutoLinkLine 的 24 字节对应两个工作区候选和两个 double。清栈字节数本身不能证明各有 4 个和 6 个业务参数。
4. **适用范围**：本轮只补文档，不更改纯 Python 单进程架构，不实现或执行目标接口调用；工作区表示、容差单位和二维点字段名仍标作推断。

## 17. 第 24 轮：_SaveAFile 参数契约、造区序列与区属性关联

本章只追加静态文本取证。Q1、Q2、Q3 采用本轮派单已解结果，未执行目标程序、调用 DLL、注册 COM 或运行 pytest。VA 来自既有转储；RVA 为 VA 减去模块基址 `0x10000000`。未闭合的参数语义、映射及运行结果均标注“未证实”。

### 17.1 _SaveAFile 参数语义（含 p2 空串分支与 0xACD 类型码实证）

采用 Q1：`bas60.dll` ord 1019，RVA `0x3970`；签名 `short __thiscall C60_WorkArea::_SaveAFile(char *p1,char *p2,char *p3,char *p4)`。ECX 为 this，四个显式参数各占 DWORD 槽。来源：`temp/abi/p2/bas60.nobytes.txt`，`10003970–10003993`。

| 参数 | 语义 | 证据边界 |
|---|---|---|
| p1 | 文件路径，零结尾 char 缓冲区 | UTF-8 → GB18030 是项目边界约定，不是反汇编确认的编码算法 |
| p2 | `szDSN`；NULL 或空串为本地文件，非空为数据源 | Q1 已解分支；不是扩展名转换开关 |
| p3 | `szLOG`，登录名 | 采用 Q1 命名，与 `IWorkArea::Load(fName,szDSN,szLOG,szPSW)` 顺序一致 |
| p4 | `szPSW`，口令 | 采用 Q1 命名，未验证真实数据源凭据 |

以下指令摘录 Q1，来源均为 `temp/abi/p2/bas60.nobytes.txt`：

```asm
10003970: mov eax,dword ptr [esp+10h]
10003974: mov edx,dword ptr [esp+0Ch]
10003978: push eax
10003979: mov eax,dword ptr [esp+0Ch]
1000397D: push edx
1000397E: mov edx,dword ptr [esp+0Ch]
10003982: push eax
10003983: mov ax,word ptr [ecx+0Eh]
10003987: push 4460h
1000398C: push edx
1000398D: push eax
1000398E: call 1001CED0
10003993: ret 10h
```

内部为 `1001CED0(ai,p1,0x4460,p2,p3,p4)`。三次 `[esp+0Ch]` 因 push 改变而指代不同外层参数；ai 取 `this+0Eh` 的 word。`0x4460` 为硬编码常量，与既有工作区字段值相同；其“工作区类型标识”解释仍**未证实**。

| 分支 | 地址与证据（同一源文件，采用 Q1） | 结论 |
|---|---|---|
| 查 ai | `1001CEF0 call 10016B90`；`1001CEF9 jne 1001CF07`；失败路径 `1001CEFB xor ax,ax`、`1001CF04 ret 18h` | 无有效对象返回 0 |
| p2=NULL | `1001CF07 mov edx,[esp+34h]`、`1001CF0B test edx,edx`、`1001CF0D je 1001CF3C` | 本地路径 |
| p2=空串 | `1001CF16 repne scas byte ptr es:[edi]`，长度计算后 `1001CF1B je 1001CF3C` | 与 NULL 汇合 |
| p2 非空 | `1001CF1D–1001CF2E` 压 p4/p3/p2 并调用 `100574D0`，内部再调用 `10056C80` | 数据源相关路径 |
| 状态检查 | `1001CF3C test byte ptr [ebp+00000EB7h],1Eh`、`1001CF43 je 1001CF51` | 状态位不合条件返回 0 |
| 缓冲分配 | `1001CF51 push 0A06h`，后续调用 `10076B34` | 本地保存缓冲区 |
| 类型读取 | `1001D201 movsx eax,byte ptr [ebp+00000ACDh]` | 使用已有对象类型码 |
| 类型比较 | `1001D2D1 cmp byte ptr [ebp+00000ACDh],2`；`1001D30D cmp byte ptr [ebp+00000ACDh],4` | 保存依类型分支，改扩展名不等于造区 |

内部退出点 `1001CF04/1001CF39/1001CF4E/1001CF71/1001D1E1` 均 `ret 18h`，对应六槽；外层 `ret 10h` 清四个显式参数。以上地址采用 Q1 对同一文件的实读结果。

### 17.2 _LoadAFile 与 _SaveAFile 的内部差异对照

来源：`temp/abi/p2/bas60.nobytes.txt`，采用 Q1。Load 内核 RVA `0x1BFE0`，Save 内核 RVA `0x1CED0`。

| 项目 | Load：`1001BFE0` | Save：`1001CED0` |
|---|---|---|
| ai | `1001BFE1 mov ebx,[esp+0Ch]`，内部第 2 参 | `1001CED3 mov eax,[esp+1Ch]`，序言折算后为内部第 1 参 |
| 查工作区 | `1001BFE7 call 10016B90` | `1001CEF0 call 10016B90` |
| 状态检查 | `1001BFFA test byte ptr [esi+00000EB7h],1Eh` | `1001CF3C test byte ptr [ebp+00000EB7h],1Eh` |
| 类型字段 | `1001C00B movsx eax,byte ptr [esi+00000ACDh]` | `1001D201 movsx eax,byte ptr [ebp+00000ACDh]` |
| 分派 | `1001C012 cmp eax,6`、`1001C015 ja 1001C034`、`1001C017 jmp dword ptr [eax*4+1001C098h]` | 明确比较类型码 2/4 |
| 载入目标 | `1001C01E call 100592D0`、`1001C026 call 1005A430`、`1001C02E call 1005AD50` | 依已有对象类型保存，未见改扩展名即造区的证据 |
| 数据源参数 | `1001C034 mov edx,[esp+14h]`，Q1 已给空值分流 | p2 空串/NULL 为本地，非空进入 `100574D0` |
| 清栈 | Q1 确认内部六槽、`ret 18h` | 五个所列退出点均 `ret 18h` |

按类型分派是实证；0..6 索引不能独立证明各业务名称。仅改为 `.wp` 不生成区拓扑，是结合 Q1 现象作出的解释；类型码完整映射见 17.6。

### 17.3 _AutoMakeRegion 第 2 参 = 二维参考点（前轮结论摘录）

采用 Q2：第 2 参 `[ebp+0Ch]` 指向 16 字节数据，内容为两个连续 double，按二维参考点 `(x,y)` 使用，不是四标量或四指针。来源：`temp/abi/Topo60.disasm.txt`，`1001A950–1001A96E` 四次 DWORD 搬运，接收端 `1001460D fld qword ptr [ebp+10h]` 与 `100145DD fld qword ptr [ebp+18h]` 合读；既有第 16.4 节记录相同证据。

建议布局为偏移 `+0/+8` 的两个 64 位浮点数，总长 16 字节。X/Y 字段名、单位及参考点应在图形内还是外仍**未证实**；不能认定 `(0.0,0.0)` 是通用有效值。

### 17.4 造区最小必要调用序列（含「_AutoMakeRegion 不自动调用 _Topo/AutoLinkLine」实证）

采用 Q3 的外部排序结论：**有效线工作区 → `_Topo` 线拓扑预处理 → `_TopoCheck` 查错 → `_AutoMakeRegion` 造区 → 区属性关联 → 对含区数据的工作区调用 `_SaveAFile` 保存 `.wp`。** 三连分别占 4、2、6 个 DWORD 栈槽；`_Topo` 的 4 槽实际为两个工作区候选和一个 double，并非四个独立业务标量。

来源：`temp/abi/Topo60.disasm.txt`；导出 RVA 来源：`temp/abi/Topo60.exports.txt`。`_Topo` RVA `0xF900`，`1000FA12 ret 10h`；`_TopoCheck` RVA `0xD020`，`1000D054/1000D06E/1000D46A` 均 `ret 8`；`_AutoMakeRegion` RVA `0x1A6F0`，`1001A72F/1001AB8C` 均 `ret 18h`。

Q3 已实读 `_AutoMakeRegion` 全部去重 call 目标：`100145D0 10019E60 10019FF0 10021DA0 10021DA6 100222F0 10022572 1002259C 100225A2 100225A8 100225B4 10022698 1002269E 100226C8 100226D4`。其中没有 `_Topo` 的 `1000F900`、`AutoLinkLine` 的 `1000FA20`、`_TopoCheck` 的 `1000D020`。据此采用“`_AutoMakeRegion` 不自动做线转弧段与查错，外部必须按序调用”的已给定结论；该清单没有穷举导入目标的传递调用，也不能证明任意输入都必须重复全部预处理。

`AutoLinkLine` 是外部连接预处理候选；是否须在三连之前额外调用、与 `_Topo` 的精确排序、输入输出能否共用工作区均**未证实**。三连完整运行并产出非空区文件也**未证实**。`_TopoCheck` 的 0 还可能来自无效输入或记录不足，不能只凭 0 判通过：`1000D045–1000D054`、`1000D060–1000D06E` 是早退证据。逐槽参数见 17.7。

### 17.5 区属性关联挂接点（Q4）

**Q4 结论：造区后区属性关联的最短成功路径未证实。** 已定位“新增字段/表记录”和“组合既有属性并写回目标记录”两类入口；追加表记录不等于已与新造区号关联。

| 入口 | 导出、ABI 与实读调用链 | 可证行为 |
|---|---|---|
| `_AppendStruFld` | `temp/abi/bas60.exports.txt` 行 187：ord 790 / RVA `0x5740`；`short __thiscall C60_WorkArea::_AppendStruFld(short,short,CFIELD_HEAD*)`；`temp/abi/p2/bas60.nobytes.txt` 行 7676–7685：`10005748` 取 `this+0Eh`，`10005754 call 1000C290`，`10005759 ret 0Ch` | 内部 `(ai,short参数1,short参数2,字段头指针)`；`1000C29C push 0FFFFFFFFh`、`1000C2A6 call 1000C1E0`、`1000C2AB ret 10h`，附加尾位置 -1 |
| `_AppendTblRcd` | 同一 exports 行 188：ord 791 / RVA `0x5940`；`long __thiscall C60_WorkArea::_AppendTblRcd(CATT_STRU*,char*)`；同一反汇编行 7947–7954：`10005949` 取 ai，`1000594F call 10012650`，`10005954 ret 8` | 内部 `(ai,属性结构指针,记录字节指针)`，没有独立区号参数 |
| `AttCombine` 构造器 | `temp/abi/Topo60.exports.txt` 行 21：ord 73 / RVA `0x1120`，五个 short；`temp/abi/Topo60.disasm.txt` 行 133 起，`100011A3 ret 14h` | 参数 1/2/3/4/5 依次写入 `this+12h/+10h/+0Eh/+0Ch/+14h`；业务名称未证实 |
| `AttCombine::CombineAtt` | 同一 exports 行 25：ord 77 / RVA `0x11D0`；`short __thiscall (long,long,long,char*)`；同一反汇编行 216–343 | 本方法止于 `1000130B ret 10h`；`10001310` 已是后继函数，`100013BC ret` 不属于它，旧章的 16/0 字节出口冲突不适用 |

`_AppendStruFld` 内核（`temp/abi/p2/bas60.nobytes.txt`，`1000C1E0–1000C280`）：`1000C1F3 call 1000B910` 取结构；`1000C20F test di,di`、`1000C218 cmp di,bx` 与 `1000C21D mov bx,word ptr [eax+8]` 将负位置或越界位置归到尾部；`1000C223 push 16h` 分配临时结构，`1000C253` 间接调用修改操作，`1000C26C call 1000BD50` 写回变化。内部末参数 -1 不能误填为外层第二个 short。

`_AppendTblRcd` 内核（同文件行 26349–26373）：`10012656 call 10016B90` 查 ai；`10012663 mov al,byte ptr [eax+9Eh]`、`1001266D not al`、`1001266F and al,1` 计算标志；`1001267D–10012685` 向 `10011340` 传 `(ai,7,-1,记录字节指针,属性结构指针,标志)`。它经通用写入函数追加记录；“返回记录号必等于新造区号”和参数 7 的完整业务含义均**未证实**。

`CombineAtt` 参数证据（`temp/abi/Topo60.disasm.txt`）：分配 8 字节并保存四寄存器后 ESP=`S-18h`。`100011DF mov ebp,[esp+28h]` 取第 4 参；`100011F6 mov eax,[esp+1Ch]`、`1000126F mov eax,[esp+20h]` 分别取第 1/2 参并要求大于零。第 4 参非空时，`10001209/10001282` 直接使用缓冲区；为空时，`10001226/1000129F` 调 `1002255A` 获取记录候选。`1000124B/10001266/100012C4/100012DF` 按保存的偏移和长度复制片段；`100012EE mov eax,[esp+24h]` 取第 3 参，`100012F2–100012FF` 将 `(this+0Eh的word,this+0Ch的word,第3参,this+8的指针,this+4的合成缓冲区)` 传给 `10022554`。前两 long 为源记录标识、第 3 long 为目标记录标识、第 4 参为可选源记录字节，是**未证实**的业务解释。

导入定位：`temp/abi/Topo60.disasm.txt` 行 46962–46965，`10022548/1002254E/10022554/1002255A` 分别跳 IAT `100232C8/100232CC/100232D0/100232D4`；`temp/abi/Topo60.imports.txt` 行 248 起列 IAT 基址与 ordinal `98/830/121/114`；`temp/abi/bas60.exports.txt` 对应 RVA `0xB910/0x561B0/0x12420/0x109C0`。这些事实不证明自动创建缺字段或新增造区记录。该 exports 行 218–219 的 `_GetAtt` ord 854 / RVA `0x57A0` 与 `_GetAttStru` ord 855 / RVA `0x5600` 是读取属性及结构的具名候选；单凭名称不能证明挂接。

候选顺序 A：造区取得区标识 → `_GetAttStru` 取目标结构 → 缺字段时 `_AppendStruFld` → 重新取实际结构并组织记录 → `_AppendTblRcd` → 核对区标识与记录标识的关联。关联操作、两个 short 的确值及“追加即挂接”均**未证实**。

候选顺序 B：取得源/目标结构及记录标识 → 五个 short 构造 `AttCombine` → `CombineAtt(源记录1,源记录2,目标记录,源记录字节或NULL)`。构造参数业务顺序、是否须先追加目标记录、区号如何映射均**未证实**，不能认定比 A 更短。`AttCom.dll::ILinkAtt::DoLinkAtt` 仅是派单给定候选，本轮无其调用链证据，挂接作用与调用顺序**未证实**。

### 17.6 [obj+0xACD] 类型码取值表

在 `temp/abi/p2/bas60.nobytes.txt` 全文检索包含 `0ACDh` 的直接写操作，得到四处；不包含别名地址、整体内存复制或间接调用的潜在写入。

| 写入 VA | RVA | 实读指令 | 写入值来源 |
|---|---|---|---|
| `10017682` | `0x17682` | `mov byte ptr [ebx+00000ACDh],al` | 行 34188；`1001766D mov eax,[esp+144h]` 的低字节；`1001767B` 同时把 AX 写入 `obj+ACEh`，不是该点硬编码业务类型 |
| `1001852C` | `0x1852C` | `mov byte ptr [ebp+00000ACDh],0FFh` | 行 35507；直接初始化为 `0xFF`，业务语义未证实 |
| `1001859E` | `0x1859E` | `mov byte ptr [ebp+00000ACDh],al` | 行 35539；`10018598 mov al,[esp+38h]`；入口 `10018270` 减 ESP `18h` 并保存四寄存器，平衡后的该槽对应第 4 个参数低字节 |
| `10056DC9` | `0x56DC9` | `mov byte ptr [ebp+00000ACDh],bl` | 行 127147；`10056D8C mov ebx,[esp+28h]` 的低字节，`10056DC2` 同时把 BX 写入 `obj+ACEh`；后有 `10056DF4 movsx eax,bx`、`10056DF7 cmp eax,6` |

| 候选值 | 派单列举映射 | 确认状态 | 证据限制 |
|---|---|---|---|
| `0` | 线 | **未证实** | 未闭合“线”名称与写入常量 0 的对应；不能由跳表索引命名 |
| `1` | 点 | **未证实** | 未将动态值来源闭合到具名点工作区构造或载入入口 |
| `2` | 区 | **未证实** | Save 在 `1001D2D1` 比较 2 仅证明分支存在 |
| `4` | 网 | **未证实** | Save 在 `1001D30D` 比较 4 仅证明分支存在 |
| `0xFF` | 初始化值 | **实证：值；业务语义未证实** | `1001852C` 直接写入，后由 `1001859E` 的参数值覆盖 |

已找到写入点，不能写“未找到写入点，取值仅由载入函数设置”。已证的是类型分派字段及赋值来源；“线=0、点=1、区=2、网=4”完整映射**未证实**，造区是否自动改同一对象的该字节也**未证实**。

### 17.7 对二进制线的可执行参数组合建议

以下仅组织二进制调用参数，本轮不执行。未知槽的默认值及输出结构尚未闭合，因此不把候选写成已验证的运行配方。

`fileWP` 为完整 `.wp` 输出路径的 GB18030 零结尾缓冲区地址；`empty` 为有效单零字节缓冲区地址。ECX 须为真实 `C60_WorkArea` 对象，不能用 ai 整数代替 this。

| 组合 | `_SaveAFile(p1,p2,p3,p4)` | 前提及非空判断 |
|---|---|---|
| A，首选 | `(fileWP,empty,empty,empty)` | **实际完成造区且工作区已有区数据时，最可能产出非空文件**；p2 空串的本地分支已证，非空结果未证实 |
| B | `(fileWP,NULL,NULL,NULL)` | p2 NULL 与 A 汇合到本地分支；p3/p4 全 NULL 的完整保存结果未证实 |
| C | `(fileWP,empty,NULL,NULL)` | p2 空串进入本地分支已证；p3/p4 下游 NULL 兼容性及非空结果未证实 |
| D | `(fileWP,有效DSN,有效登录名,有效口令)` | p2 非空转入 `100574D0`；不据此承诺本地非空 `.wp`，真实数据源契约未证实 |

三连完整栈槽表如下。S 为函数入口 ESP；来源：`temp/abi/Topo60.disasm.txt`，已有第 15.1–15.3、16.5 节支持清栈与 double 合并解释。

| 步骤 | 槽/位置 | 应传内容 | 证据与边界 |
|---|---|---|---|
| 1 `_Topo`，4 槽 | 1 `[S+4]` | 有效输入线工作区标识候选 `aiLine` | 工作区业务解释未证实，不传 Python 对象地址 |
| 1 `_Topo`，4 槽 | 2 `[S+8]` | 有效输出弧段/线工作区标识候选 `aiArc` | `1000F914` 取出并转发；能否与 aiLine 相同未证实 |
| 1 `_Topo`，4 槽 | 3 `[S+0Ch]` | double 容差的低 32 位 | 与槽 4 合为一个 double；数值和单位未证实，沿用调用方已确认值 |
| 1 `_Topo`，4 槽 | 4 `[S+10h]` | 同一 double 的高 32 位 | 不另填独立标量；`1000FA12 ret 10h` |
| 2 `_TopoCheck`，2 槽 | 1 `[S+4]` | 上一步有效 `aiArc` 候选 | `1000D02A` 取参、`1000D040` 转发到 `100225EA`；业务名称为推断 |
| 2 `_TopoCheck`，2 槽 | 2 `[S+8]` | 可写查错记录缓冲区地址，不传 NULL | `1000D106` 取该参，`1000D11F/1000D125` 直接写入；`1000D407` 步长 `1Dh`、`1000D40D cmp ebx,7D0h` 支持候选容量至少 58000 字节，完整容量契约与布局未证实 |
| 3 `_AutoMakeRegion`，6 槽 | 1 `[ebp+8]` | 经预处理与查错的有效 `aiArc` 候选 | `1001A70F–1001A725` 要求导入检查 AX 为正；业务类型未证实 |
| 3 `_AutoMakeRegion`，6 槽 | 2 `[ebp+0Ch]` | 16 字节 `(double x,double y)` 参考点地址 | Q2 已解；不能传四个指针或将 double 直接塞入多个外层槽 |
| 3 `_AutoMakeRegion`，6 槽 | 3 `[ebp+10h]` | 调用方既有契约确定的 4 字节值 | `1001A78C` 读取、`1001A7A1` 转发给 `10019FF0`；语义和默认值未证实，不擅填 0 或区工作区标识 |
| 3 `_AutoMakeRegion`，6 槽 | 4 `[ebp+14h]` | 调用方既有契约确定的 4 字节值 | `1001A798` 读取、`1001A7A0` 转发给 `10019FF0`；语义和默认值未证实，不擅填 NULL |
| 3 `_AutoMakeRegion`，6 槽 | 5 `[ebp+18h]` | 候选 NULL；需要输出时用完整布局/容量已确认的可写结构地址 | `1001A703–1001A70C` 仅证明入口判空和非空时清 `+5` 计数；全路径 NULL 兼容性及容量未证实 |
| 3 `_AutoMakeRegion`，6 槽 | 6 `[ebp+1Ch]` | 候选模式 0，效果未证实 | 既有 `1001AA91–1001AA96` 仅证零/非零分支，0 不是已确认官方默认 |

`_Topo` 逻辑形状为 `(aiLine,aiArc,double容差)`；`_AutoMakeRegion` 是六个 DWORD 参数，不能按槽数互换。若外部需要 `AutoLinkLine`，其六槽按 `(ai输入,ai输出,double距离容差,double方向阈值)` 组织，两个 double 各占两槽；来源为同一 Topo60 转储 `1000FA28–1000FA5A` 的转发及 `1000FC13/1000FC2D` 的 qword 比较。容差数值、角度单位及与三连的完整排序均未证实。

按本轮给定 Q1 现象解释，明确记录：**「仅在载入线数据、未造区的情况下调用 `_SaveAFile` 保存 `.wp`，因 `[obj+0xACD]` 为线类型且无区数据，产出 0 字节属预期行为」**。本句采用派单已有结论；本轮没有复现输出，静态证据尚未独立证明完整数值映射，也不能把它当作全部保存失败的唯一原因。

## 18. 第 30 轮：_OpenArea 参数位锁死（RVA 0x6510）

本轮仅做 Q1 静态复核：实读既有导出表和反汇编文本，没有运行 pytest、目标 exe、DLL、COM 或真机探针。以下行号从 1 开始。指令主来源为 `temp/abi/p2/bas60.nobytes.txt`，简称 D；导出来源为 `temp/abi/bas60.exports.txt`，简称 X。D 中地址为 VA，静态基址为 `0x10000000`；RVA 为 VA 减基址，运行时加实际模块基址。

### 18.1 关键纠错：_OpenArea 是 ordinal 1006 / RVA 0x6510，不是 0x19B80

X 行 300 实读：`1006 118 00006510 ?_OpenArea@C60_WorkArea`，完整后缀为 <code>&#64;&#64;QAEFFFF@Z</code>。X 行 413 实读：`16 00019B80 [NONAME]`。成员 `_OpenArea` 是 ordinal 1006 / RVA `0x6510` / 入口 `10006510`；ordinal 16 / RVA `0x19B80` / `10019B80` 是下层两参数内核。此前把 `0x19B80` 当作成员 `_OpenArea` 的分析在此撤销。

还须纠正“四个 F 就是四个 short 参数”的误读：`QAE` 后第一个 `F` 是 short 返回类型，剩余三个 `F` 才是三个 short 参数。实际签名是 `short __thiscall C60_WorkArea::_OpenArea(short, short, short)`。D 行 9496、9499、9506、9513 的栈读取与行 9522 的 `ret 0Ch` 一致：三个 short 在 x86 调用边界各占 4 字节槽。没有“修饰名与机器码不一致”的证据；“手工汇编”“不同版本修饰名”均未证实。旧第 11.1 节四参数反修饰记录由本节纠正，旧章字节保留。

### 18.2 _OpenArea 完整反汇编与栈偏移推导（ret 0Ch = 3 个 DWORD）

完整函数来源：D 行 9496–9522，逐条实读如下：

```asm
10006510: mov         ax,word ptr [esp+0Ch]
10006515: push        esi
10006516: push        edi
10006517: mov         edi,dword ptr [esp+0Ch]
1000651B: mov         esi,ecx
1000651D: push        edi
1000651E: mov         word ptr [esi+6],ax
10006522: call        1001D7A0
10006527: test        ax,ax
1000652A: je          1000653A
1000652C: mov         ecx,dword ptr [esp+10h]
10006530: mov         word ptr [esi+0Ch],0
10006536: push        ecx
10006537: push        edi
10006538: jmp         1000654B
1000653A: push        0
1000653C: call        10016960
10006541: mov         edx,dword ptr [esp+10h]
10006545: mov         word ptr [esi+0Ch],ax
10006549: push        edx
1000654A: push        eax
1000654B: call        10019B80
10006550: mov         word ptr [esi+0Eh],ax
10006554: mov         byte ptr [esi+10h],1
10006558: pop         edi
10006559: pop         esi
1000655A: ret         0Ch
```

E 为成员入口 ESP；`[E]` 是返回地址，三个实参在 `E+4/E+8/E+0Ch`，this 在 ECX。下表 call 的执行后 ESP 指被调函数正常返回后。**`1001D7A0` 的 `ret 4` 清理校验参数，故 `10006527` 起 ESP 已恢复为 `E-8`，不是 `E-0Ch`。**

| D 行 | 地址与指令 | 执行前 ESP | 执行后 ESP | 实际读取、压栈或用途 |
|---:|---|---|---|---|
| 9496 | `10006510 mov ax,[esp+0Ch]`（word） | E | E | `E+0Ch`，arg3 低 16 位 |
| 9497 | `10006515 push esi` | E | E-4 | 保存 ESI |
| 9498 | `10006516 push edi` | E-4 | E-8 | 保存 EDI |
| 9499 | `10006517 mov edi,[esp+0Ch]`（dword） | E-8 | E-8 | `E-8+0Ch=E+4`，arg1 |
| 9500 | `1000651B mov esi,ecx` | E-8 | E-8 | 保存 this |
| 9501 | `1000651D push edi` | E-8 | E-0Ch | 校验参数 arg1 |
| 9502 | `1000651E mov [esi+6],ax`（word） | E-0Ch | E-0Ch | `this+6=low16(arg3)` |
| 9503 | `10006522 call 1001D7A0` | E-0Ch | E-8 | 被调入口 `E-10h`，`ret 4` 清参数 |
| 9504 | `10006527 test ax,ax` | E-8 | E-8 | 判断校验返回 AX |
| 9505 | `1000652A je 1000653A` | E-8 | E-8 | AX=0 进入 B，否则 A |
| 9506 | A：`1000652C mov ecx,[esp+10h]`（dword） | E-8 | E-8 | `E-8+10h=E+8`，是 arg2 |
| 9507 | A：`10006530 mov [esi+0Ch],0`（word） | E-8 | E-8 | 自有工作区 ID 字段置零 |
| 9508 | A：`10006536 push ecx` | E-8 | E-0Ch | 内核第二参数 arg2 |
| 9509 | A：`10006537 push edi` | E-0Ch | E-10h | 内核第一参数 arg1 |
| 9510 | A：`10006538 jmp 1000654B` | E-10h | E-10h | 内核实参 `(arg1,arg2)` |
| 9511 | B：`1000653A push 0` | E-8 | E-0Ch | 初始化函数参数 0 |
| 9512 | B：`1000653C call 10016960` | E-0Ch | E-8 | 被调入口 `E-10h`，`ret 4` 清参数 |
| 9513 | B：`10006541 mov edx,[esp+10h]`（dword） | E-8 | E-8 | `E-8+10h=E+8`，是 arg2 |
| 9514 | B：`10006545 mov [esi+0Ch],ax`（word） | E-8 | E-8 | 保存分配的工作区 ID 低 16 位 |
| 9515 | B：`10006549 push edx` | E-8 | E-0Ch | 内核第二参数 arg2 |
| 9516 | B：`1000654A push eax` | E-0Ch | E-10h | 内核第一参数：分配返回值 |
| 9517 | `1000654B call 10019B80` | E-10h | E-8 | 被调入口 `E-14h`，两出口均 `ret 8` |
| 9518 | `10006550 mov [esi+0Eh],ax`（word） | E-8 | E-8 | 保存内核返回 ai |
| 9519 | `10006554 mov [esi+10h],1`（byte） | E-8 | E-8 | 无条件写 1 |
| 9520 | `10006558 pop edi` | E-8 | E-4 | 恢复 EDI |
| 9521 | `10006559 pop esi` | E-4 | E | 恢复 ESI |
| 9522 | `1000655A ret 0Ch` | E | E+10h | 弹返回地址 4 字节、清参数 12 字节 |

清栈佐证：D 行 43124、43126 的 `1001D7B8/1001D7BE` 都 `ret 4`；行 33198、33203 的 `10016AB9/10016AC4` 都 `ret 4`；行 37430、37435 的 `10019BDD/10019BE6` 都 `ret 8`。两路径各压两个 DWORD 给内核，返回恢复 `E-8`；忽略校验清栈将使尾部 pop 也无法正确恢复寄存器。

完整参数表如下。DWORD 是传输槽宽，逻辑类型是有符号 short，返回也按 short 读取。

| 参数 | 入口偏移 | 类型 | 实际用途 | 具体取值与前提 |
|---|---|---|---|---|
| this | ECX | 对象地址 | `1000651B` 保存到 ESI，后续写字段 | 由 `10003850` 构造的有效对象，不占显式栈槽 |
| arg1 | E+4 | DWORD 槽，低 16 位 ID | A 转发给内核第一参数；B 改用分配返回值 | A 传 1，须先分配第 1 项；0 可触发 B，不是必然失败 |
| arg2 | E+8 | DWORD 槽，低 16 位及符号有效 | 两路径都转发为内核第二参数，参与固定表及模式检查 | 传 0；固定表中 0 的标志须有效，本轮表数据未证实 |
| arg3 | E+0Ch | DWORD 槽，低 16 位有效 | 存入 `this+6`，不直接传入本层内核 | 传 0；字段后续业务含义未证实 |

### 18.3 三条推翻性结论：is_open 无条件置 1、返回值是 ai 不是成败码、arg2 未使用

标题按派单保留，但第三项“arg2 未使用”被实读推翻：**arg2 被直接读取，并参与内核判定。** 第一项也限定于正常返回路径，不能声称构造至调用全程都为 1。

1. `10006554` 在内核正常返回后无条件写 `byte[this+10h]=1`，没有根据 AX 再分支（D 行 9519）。构造函数 `10003872` 先置该 byte 为 0（D 行 4006）。`is_open==1` 只证明到达赋值位置，不能证明成功，且应按 byte 读取。
2. `10006550` 保存 AX，之后仅写 byte、pop、ret，没有再改 AX（D 行 9518–9522）。有效 short 返回值等于 `word[this+0Eh]` 中的 ai，不是独立布尔码；ai 非零不足以证明实际节点存在。`10019BE1 mov ax,bx`、`100175FA xor ax,ax` 只更新低 16 位（D 行 37432、34149），误用 c_int32 还可能把 EAX 高位残留当成非零结果。
3. `1000652C/10006541` 都在 ESP=`E-8` 时读 `[esp+10h]=E+8`，即 arg2（D 行 9506、9513）。设 K 为内核入口 ESP；保存三个寄存器后，`10019B83 mov edi,[esp+14h]` 读 `K+8`，正是 arg2。`10019B8B test di,di` 及负数转换分支使用它，`10019BBD push edi`、`10019BBE call 10014680` 用它查固定表（D 行 37394–37418）。因此“未读”“完全未间接使用”均不成立。

内核向 `10016FC0` 转发 `(工作区ID,新ai,转换后的arg2,控制值esi)`。`10019BC8 call 10016C30` 取得新 ai；`10019BCD` 在 ESP=`K-0Ch` 时读 `[esp+10h]=K+4`，即内核第一参数。`10019BD1 push esi`、`10019BD2 push edi`、`10019BD3 push eax`、`10019BD4 push ecx` 逆序压栈后，`10019BD5 call 10016FC0`（D 行 37420–37426）。arg3 不在这四个实参中；没有证据显示下层反向读取成员的其他入口栈槽。

### 18.4 A 路径与 B 路径的分叉条件（arg1 ∈ [1, 容量]）

校验函数来源 D 行 43118–43126：`1001D7A0` 取低 16 位，`1001D7A5 cmp ax,1` / `1001D7A9 jl 1001D7BB` 排除小于 1 的值，`1001D7AB cmp ax,word[1008D878h]` / `1001D7B2 jg 1001D7BB` 排除超过容量的值；有效时 `1001D7B4 mov ax,1`，否则 `1001D7BB xor ax,ax`，两个出口都清 4 字节。这只检查有符号范围，不证明表项已分配。

A 路径：arg1 低 16 位在 `[1,word[1008D878h]]` 内，`this+0Ch=0`，内核收到 `(arg1,arg2)`。B 路径：校验返回零，先执行 `10016960(0)`，`this+0Ch=low16(分配返回值)`，内核收到 `(分配返回值,arg2)`；原始 arg1 不再作为内核第一参数（D 行 9504–9517）。

**`10016960` 返回的是分配的工作区 ID，不是容量；B 也不必定扩容。** `1001697D–100169A4` 搜索首 word 为零的空槽，找到空槽可直接跳 `10016A92`，不扩容（D 行 33096–33109）；无空槽时才经 `100169B2 lea edi,[ecx+40h]` 增容，`10016A71` 写回容量（D 行 33113、33175）。

返回 ID 的证据：`10016A92 movsx eax,si` 取零起点槽索引，`10016AA4 inc esi`、`10016AA5 inc eax` 得到一基 ID，`10016AA6` 写 ID 到表项首 word，`10016AB0` 将入口参数写入表项 `+8`，`10016AB9 ret 4` 返回（D 行 33184–33198）。`10016A95` 的 `[esp+14h]` 在局部 8 字节及两个寄存器共 16 字节占用下正是入口参数。因此旧第 12.4 节“参数未读、只扩容”的说法也由本节纠正。失败出口 `10016ABD xor ax,ax` / `10016AC4 ret 4` 返回 short 零（D 行 33200–33203）。

下层检查的不是原始 arg1：设 N 为 `10016FC0` 入口 ESP，`10016FC0 sub esp,128h` 后，`10016FC6 cmp word[esp+130h],0` 检查 `N+8`，即新 ai；保存四个寄存器后 ESP=`N-138h`，`10016FE1 mov eax,[esp+13Ch]` 读 `N+4`，即实际工作区 ID。`10016FE8 cmp ax,1`、`10016FEC jl 100175F7`、`10016FF2` 容量比较、`10016FF9 jg 100175F7` 检查这个实际 ID。`10017017 cmp word[eax+edx-0DAh],0` / `10017020 jle 100175F7` 再检查表项首 word；`10017026` 的 `[esp+144h]=N+0Ch` 才是转换后的 arg2（D 行 33715–33738）。B 中原始 arg1=0 已被替换，不能据它断言下层必然早退。

### 18.5 对二进制线异常记录的判定

**明确判定：可能 2 的“B 路径内核第一参数被替换”成立，可解释现象；但替换值是新分配的工作区 ID，不是容量。可能 1 未证实；可能 3 在已读函数的正常返回路径上排除。**

核心链为：`arg1=0 → 校验返回0 → 10016960(0)分配工作区 → 10006549先push arg2 → 1000654A再push 分配ID → 10019B80(分配ID,arg2)`（D 行 9499–9517、33184–33198）。因此“原始 arg1=0 原样传给内核、ai必然为0”的前提错误。`this+0Ch` 保存工作区 ID，`this+0Eh` 保存打开节点 ai，不能混称容量或同一个标识。

`10019B80` 只有两条正常返回路线（D 行 37394–37435）：固定表检查通过，执行 `10019BC8 call 10016C30`、`10019BD5 call 10016FC0`，由 `10019BDD ret 8` 返回；检查失败则 `10019BE0 pop edi`、`10019BE1 mov ax,bx`、`10019BE4 pop esi`、`10019BE5 pop ebx`、`10019BE6 ret 8`，其中 BX 已由 `10019B87 xor ebx,ebx` 清零。故没有“不进 10016FC0 却返回非零 short”的分支。仅 EAX 高位残留非零不属于有效 short 非零。

在没有 ai 节点的初态下，`10016C30` 从 `1008D898h` 取链表头，EDX 初始为零，空链表到 `10016C56` 后，`10016C57 lea eax,[edx+1]` 返回 1（D 行 33347–33366）。B 分配的有效工作区 ID 可以通过内核范围及表项校验；若 arg2 固定表检查和其余条件通过，内核可返回新 ai=1，成员随后得到 `ret(short)=1`、`this+0Eh=1`、`byte[this+10h]=1`。这与派单两条记录相容，不必先假设参数错位。

记录 `_OpenArea(this,0,0)`、`(this,0,1)` 各只列两个显式值，真实成员有三个显式参数。实际第三槽、桥接实现、目标是否确为 RVA `0x6510`、固定表中值 0/1 的标志及运行前链表状态，未由本轮原始调用日志独立证实；记录现象采用派单给定事实。故本轮证明 B 路径可解释现象，不能追认当时完整实参。若旧代码按普通 stdcall 把 this 压栈却不装入 ECX，会产生另一项 ABI 错误；旧探针是否如此属于未证实。

### 18.6 可直接照抄的调用形态与替代判据

以下仅给下一轮二进制线的静态调用契约，本轮没有执行。成员入口为 `实际bas60基址+0x6510`；构造入口为 `实际bas60基址+0x3850`（X 行 300，D 行 3997–4007）。原生成员返回 short，this 装入 ECX，显式参数压栈顺序为 `arg3=0 → arg2=0 → arg1=1`，各占 4 字节，由成员清 12 字节。完整逻辑调用为 `_OpenArea(this,1,0,0)`，不能再省写为两个显式参数。

必须先做：沿用二进制线既有对象存储，以 ECX=this 调构造函数，确认 `word[this+0Eh]=0`、`byte[this+10h]=0`（`1000386E/10003872`，D 行 4005–4006）。再执行 `10016960(0)` 分配实际工作区，保留 short 返回 ID；不能只当作“扩容已完成”。本节固定取值 `(1,0,0)` 的前提是分配结果为 1、`word[base+0x8D878]>=1`、`dword[base+0x8D8A4]` 非零、表第 1 项首 word>0。分配结果是否为 1 依赖空槽状态，本轮未运行，不能保证。

arg2=0 还须经固定表检查：`10014680` 扫描 `[1008C2D0h,1008C328h)`，每项 8 字节，首 word 匹配且 `+2` byte 非零才返回 1（D 行 29704–29719）。本轮未读取该表数据，值 0 有效性未证实；故 `(1,0,0)` 是明确参数布局及取值的候选调用，业务成功未证实。

Python/ctypes 必须区分原生成员和已有调用桥：成员只有三个显式 4 字节槽，返回用 `ctypes.c_int16`；普通 `WINFUNCTYPE` 不会把首参数自动放入 ECX。已有 thiscall 桥若向 Python 暴露 stdcall 的 `(this,arg1,arg2,arg3)`，类型及具体调用如下。`bridge_address`、`this_address` 是函数的两个输入参数，分别为已有桥地址、已构造对象地址；此处不创建或执行桥代码。

```python
import ctypes

OpenAreaBridge = ctypes.WINFUNCTYPE(
    ctypes.c_int16,
    ctypes.c_void_p,
    ctypes.c_int32,
    ctypes.c_int32,
    ctypes.c_int32,
)

def open_area_q1(bridge_address, this_address):
    return OpenAreaBridge(bridge_address)(this_address, 1, 0, 0)
```

桥须把 this 装入 ECX，转发三个 DWORD 槽并调用 `base+0x6510`；外层桥按其 stdcall 四参数契约清 16 字节。该外层桥实现本轮未证实，不能把 `base+0x6510` 直接作为 `bridge_address`。若已有桥使用 cdecl，此 stdcall 声明不适用；本章不追认旧探针桥接口。c_int32 用于明确槽宽，三个参数有效逻辑类型仍是 short；具体 1/0/0 无符号扩展歧义。

**判据不能用 `ret != 0` 或 `is_open == 1`。** 以对象写入一致性加实际 ai 存在性替代，全部成立才记为“已建立有效 ai 候选”，不据此声称文件已载入或已造区：

| 检查对象 | `(1,0,0)` 调用后的预期与依据 |
|---|---|
| 返回值与 ai | 返回按有符号 short 读取；`word[this+0Eh]` 按有符号 short 解释后>0，且与返回 short 一致；`10006550`，D 行 9518 |
| 参数写入 | `word[this+6]==0`，对应 arg3；`1000651E`，D 行 9502。只是参数回写，不是成功标志 |
| 所有权字段 | A 路径 `word[this+0Ch]==0`；若采用原始 arg1=0 的 B 路径，则应等于内部分配的正工作区 ID；`10006530/10006545`，D 行 9507、9514。不是容量 |
| 实际节点 | 从 `dword[base+0x8D898]` 的链表确认首 word 等于 ai 的节点存在，按节点 `+8` 找后继，不能只确认链表头非零；`10016BD0/10016BDE/10016BE3/10016BE6/10016BED`，D 行 33311–33320。节点入链见 `100176EA/100176F5`，D 行 34215、34218 |
| is_open | 可记录 `byte[this+10h]`，不作为成功判据；`10006554` 无条件写 1，D 行 9519 |

`this+6`、`this+0Ch` 与 ai 的组合只能核对参数及分支写入，不能替代实际节点存在性。文件载入、线数/区数及保存结果有效性均未由本轮 Q1 静态取证证明；本轮没有运行这些探针。
## 19. 第 31 轮：AutoLinkLine / _TopoCheck 参数契约锁定

### 19.1 复核：AutoLinkLine 是 6 参数，newgis 推导成立

以 `AutoLinkLine` 入口 ESP 为 `E`。`Topo60.disasm.txt` 第 20812–20815 行显示 `1000FA20 sub esp,8Ch`、`1000FA26 push ebx`、`1000FA27 push edi`，故 `1000FA28` 执行时 ESP=`E-0x94`，`[esp+0x9C]=[E+8]`，EDI 保存第 2 槽。第 20822–20829 行的两次 `push 0` 后，`1000FA41 [esp+0xAC]=[E+0x10]`（第 4 槽）、`1000FA48 [esp+0xA8]=[E+0x0C]`（第 3 槽）、`1000FA4F [esp+0xA0]=[E+4]`（第 1 槽）。第 20830–20834 行依次压入 p4、p3、p2、p1；前面压入的两个零是 p5、p6。`1000FFF6 ret 18h` 与 `10010004 ret 18h`（第 21339、21344 行）均清 24 字节，即 6 个 4 字节槽。偏移复算与本节给定推导一致。

### 19.2 _ClearTopo 六参数逐项消费（p1=ID、p2=对象指针、p3+p4=double、p5/p6=0）

`AutoLinkLine` 在 `Topo60.disasm.txt` 第 20830–20834 行调用 `100128C0` 时，实参槽顺序是 `(p1,p2,p3,p4,p5,p6)=(ai,this,double低32位,double高32位,0,0)`。在 `_ClearTopo` 的 EBP 帧中，`[ebp+8]` 是 p1（`100128D3`，第 24864 行），`[ebp+0Ch]` 是 p2（`10012911`，第 24890 行），`[ebp+10h]` 起的 qword 覆盖 p3、p4（`10012BFA`，第 25137 行；另见 `10012C31`、`10012CFC`、`10012D0D`、`10012EA9`、`10012FE5`、`1001310F`，第 25155、25221、25228、25359、25466、25566 行）。因此 p3/p4 是一个 64 位 double 的两个栈槽，不是两个独立 double。

p2 在 `10012911–10012923`（第 24890–24897 行）被转交给 `100225C0`、`10022626`，是传入的第二对象/this 槽；调用方把它作为对象指针传入。调用方明确将 p5、p6 都压为零（第 20822–20834 行）；函数内可见 `[ebp+1Ch]` 的读取点 `10012A49`、`10012BC4`（第 24993、25120 行），p5 的直接读取未在本段反汇编中检出，故不推断 p5 的语义。`ret 18h` 的三个可见返回点是 `100128FB`、`1001290E`（第 24880、24889 行）及公共完成点 `100137BB`（第 26158 行），均清 24 字节。

### 19.3 bas60 ord 175 的 ID 查表实证（p1 为 ID 的决定性证据）

`Topo60.disasm.txt` 第 24871 行的 `100128E8 call 100225A2` 以 p1 为实参；本轮提供的映射将该调用对应到 `bas60` ord 175、VA `10050020`（基址 `10000000` 下 RVA `0x50020`）。`bas60.nobytes.txt` 第 117110–117153 行实读到：`10050020` 从 `[esp+4]` 取首参，调用 `10016B90`，以空指针检查返回值；随后读取对象 `+10h` 的 word，并在 `1005004E` 读取对象类型码 `+0ACDh`。同文件第 33291–33323 行显示 `10016B90` 将输入收为 word，先与全局链头 `1008D8A0` 比较，再从 `1008D898` 链头沿节点 `+8` 逐项比较节点首 word。故传给该入口的 p1 是 word ID，不是对象地址。

### 19.4 _TopoCheck p1=ID、p2=58000 字节输出缓冲区（29 字节/条 × 2000）

`Topo60.disasm.txt` 第 16922–16934 行显示 `1000D020` 分配 `0x409C` 栈空间，并在 `1000D02A` 由 `[esp+40A0h]` 取 p1；按该处栈帧换算为入口 `[E+4]`。`1000D106`（第 16998 行）及 `1000D1BB`、`1000D305`（第 17055、17162 行）都从 `[esp+40B4h]` 取 p2；结合 `1000D020–1000D095` 栈分配、保存寄存器及前置 helper 清理，换算为入口 `[E+8]`。其中 `100225EA` 是 IAT 跳板（第 46989 行）；其对应 bas60 ord 178 / VA `10050230` 的实现见 `bas60.nobytes.txt` 第 117306 行起：取首参后调用 `10016B90` 查 word ID，未命中时返回 AX=0（`10050230–1005023C`）。因此 p1 是 ID 槽。

`1000D106–1000D11F`（第 16998–17010 行）计算写入地址：`p2 + ebx + 4*(8*ebx-ebx) = p2 + 29*ebx`，并写记录首字节；`1000D121–1000D15E`（第 17011–17028 行）继续写记录字段。另一记录路径在 `1000D305–1000D39C`（第 17162–17238 行）同样使用 `p2+29*ebx`，尾部字段写至记录偏移 `+28`。`1000D407` 的记录步长 `1Dh`、`1000D40D` 的上限 `7D0h`（第 17248–17250 行），即 29 字节 × 2000 条 = 58000 字节；这个容量覆盖至最后一条记录的偏移 `+28`。正确调用必须给 p2 提供至少 58000 个可写字节。

### 19.5 两个函数恒返回 0 的真因对照表

以下解释的是先前错误实参造成的早退，不表示函数对所有输入恒返回 0。`AutoLinkLine` 的真实槽序为 `(ai,this,double低32位,double高32位,0,0)`；错传 p1=0 时，`_ClearTopo` 将该零值交给 ID 校验入口，`100128ED test ax,ax` 后走 `100128F2 xor ax,ax`、`100128FB ret 18h`（`Topo60.disasm.txt` 第 24871–24880 行），返回 0。`_TopoCheck` 的真实槽序为 `(ai,errbuf)`；错将对象指针放 p1 时，`100225EA` 对应的 ID 查询实现未命中则返回零，`1000D045 test ax,ax` 后走 `1000D04B xor eax,eax`、`1000D054 ret 8`（第 16934–16943 行）。若控制流未在该早退结束，p2=ai 或 0 又不是 58000 字节缓冲区，输出写入可能越界。

| 函数 | 错误实参 | 静态失败机制 | 依据 |
|---|---|---|---|
| `AutoLinkLine` | `(0, ai, ai, 0, 0, 0)` | p1=0 被按 ID 校验，早退返回 0 | `Topo60.disasm.txt` 第 24871–24880 行；`bas60.nobytes.txt` 第 117110–117153、33291–33323 行 |
| `_TopoCheck` | `(this, ai)` 或 `(this, 0)` | p1 被按 ID 查表；未命中早退为 0；p2 不满足输出缓冲区大小 | `Topo60.disasm.txt` 第 16922–16950、16998–17010 行；`bas60.nobytes.txt` 第 117306 行起及 33291–33323 行 |

### 19.6 _AutoMakeRegion 第 2 参填充来源（Q2 补完）

`Topo60.disasm.txt` 全文未检出以 `1001A6F0` 为目标的内部直接 `call` 或 `jmp`；该地址在第 35890 行是函数入口。反汇编中存在寄存器/IAT 间接调用，但没有能把其目标静态绑定到 `1001A6F0` 的证据，故不能排除未解析的间接调用方，也没有可引用的内部构造点。当前结论：**无内部直接调用方；没有证据证明间接调用方构造该结构；调用方需自行构造并传入。**

第二参确为指向 16 字节结构的指针，结构内容是两个 double：函数 `1001A6F0` 将 `[ebp+0Ch]` 作为地址传给 `10019E60`（第 35923–35930 行）；在 `1001A950–1001A96E`（第 36112–36126 行）从该地址 `P` 读取 `P+0、P+4、P+8、P+0Ch` 四个 DWORD，并将相邻 DWORD 组成两个 qword 传给 `100145D0`。被调函数 `100145D0` 的 `100145DD fld qword ptr [ebp+18h]` 与 `1001460D fld qword ptr [ebp+10h]`（`Topo60.disasm.txt` 第 27512、27529 行）分别读取这两个 qword。未发现内部 `_AutoMakeRegion` 调用点，故未发现其 16 字节实参的内部填充代码。

### 19.7 _ClearTopo 的 al==2 分流语义

`Topo60.disasm.txt` 第 24895–24916 行显示，`10012923` 调 `1002265C` 后，`10012928 cmp al,2`：AL 不等于 2 跳到公共 `1001294B`；AL 等于 2 则先调用 `10022548`，实参为 `(edi,2,&local)`。只有该次 AX>0（`10012939–1001293C`）才再以 `(esi,2,local)` 调 `100225F0`，之后汇合至 `1001294B`。公共路径再以 `(edi,0,&local)` 调 `10022548`（`1001294B–10012953`）。两个 `10022548` 调用最终经 IAT 槽 `100232C8h`（跳板 `10022548`，第 46962 行）。

因此可证的是：返回码 AL=2 时，在公共 selector=0 路径前多做一组 selector=2 的查询及条件更新；其他返回码跳过这组处理。该控制流与“按类型码差异化预处理”一致，但 `AL==2` 是否专指“区类型”未证实；当前反汇编没有给出类型码 2 的业务名称。`1002265C` 也是 IAT 跳板（`Topo60.disasm.txt` 第 47008 行），其导入目标在本文件中未解析，不据此命名类型。

### 19.8 可直接照抄的三个函数调用形态

下列仅给出静态确认的槽序与缓冲区构造；不代表本轮执行或确认了导出绑定、FFI 调用约定、业务参数取值及业务成功。

| 函数 | 调用形态 | 状态 |
|---|---|---|
| `AutoLinkLine` | `bits = struct.unpack("<Q", struct.pack("<d", distance))[0]`；`AutoLinkLine(ai, this, bits & 0xFFFFFFFF, bits >> 32, 0, 0)` | **实证**：6 个槽及 double 拆槽；实际调用未执行 |
| `_TopoCheck` | `errbuf = (ctypes.c_ubyte * 58000)()`；`_TopoCheck(ai, ctypes.addressof(errbuf))` | **实证**：2 个槽，p1=ID、p2 至少 58000 字节；实际调用未执行 |
| `_AutoMakeRegion` | `refpt_16b = (ctypes.c_double * 2)(x, y)`；`outbuf_256b = (ctypes.c_ubyte * 256)()`；`_AutoMakeRegion(ai, ctypes.addressof(refpt_16b), p3, p4, ctypes.addressof(outbuf_256b), 0)` | **未证实**：6 个槽及第 2 参两 double 指针有静态证据；p3/p4 取值、256 字节是否足够、p6=0 是否有效、实际调用均未证实 |

`_AutoMakeRegion` 的 `ret 18h`（`1001A72F`、`1001AB8C`；`Topo60.disasm.txt` 第 35918、36304 行）证明 6 个 DWORD 槽；第 5 槽指针在 `1001A6FE–1001A70C` 被判空并写入偏移 `+5`（第 35896–35902 行），但不证明输出区只需或足够 256 字节。以上调用表达的是参数布局，不代表调用安全性已验证。

## 20. 第 32 轮：COM 类型库完整转储与注册状态

### 20.1 类型库规模：3 个组件 / 270 个类型

取证日期：2026-12-05。本轮仅解析既有 JSON、读取组件文件计算 SHA256，并以只读权限查询 HKCR 的 32 位与 64 位视图；没有加载或注册 COM/OCX，没有实例化对象，没有运行目标程序或 pytest。

主来源为 `temp/abi/r19_coclass_impl.json`，完整结构逐字节复制至 `temp/abi/typelib_full.json`；270 个 type 的全部原字段、3271 条 functions 记录及 implemented_interfaces 均保留，没有只选 decoded 项。可读全量转储为 `temp/abi/typelib_full.txt`。

| 组件 | type 数 | function 记录数 | coclass 数 | TypeLib GUID |
| --- | --- | --- | --- | --- |
| EditView.ocx | 13 | 418 | 2 | {5A187E03-1FE4-11D3-9C2F-000021DF30C1} |
| MapGisBasCom1.dll | 233 | 2639 | 105 | {82E60E0D-D83A-44D1-9971-D96DCB1781BC} |
| MapGisMapCom.dll | 24 | 214 | 12 | {A060DC63-A02B-476A-8D94-089205E445F5} |

原 r19 JSON 的 function 字段仅包含 `name/memid/oVft/invkind/parameters`，没有返回类型。所有表格及可读转储中的“返回 vt”均实读补充来源 `docs/research/r2-local-evidence/comtypes-typelib-crosscheck.json` 的 `components[component].types[type_index,guid].functions[name,memid,invkind_raw].return_type.vt`，不反写全量 JSON。全部 3271 条记录均匹配；439 条记录存在空参数名 `"` 与补充来源 `null` 的表示差异，原始参数名仍保留；参数顺序、vt、flags 全部一致。三个当前组件的文件 SHA256 均与补充来源一致，见 `temp/abi/r32_sources.txt`。

下文每个 `oVft/memid/invkind/参数 vt` 均来自 `temp/abi/r19_coclass_impl.json` 对应组件、type index 与方法记录，返回 vt 来自上述补充来源；方法表按原 functions 顺序完整列出，包含 IUnknown/IDispatch 条目及属性访问器。r19 的虚表偏移使用 8 字节步长，补充来源为 x86 提取视图并使用 4 字节步长；例如 Load 分别为 208 与 104、Save 分别为 216 与 108。本章按要求保留 208/216，不将其直接用于 x86 本机调用。

参数 flags 的原始整数见可读转储；本章 `1=in`、`2=out`、`49=in+optional+has_default`。默认值本身没有保存在这些记录中，具体默认值未证实。`vt=26` 只表示 PTR，只有补充来源明确给出指向类型时才写出所指类型。

### 20.2 IWorkArea 完整方法表（31 个方法）

来源：`temp/abi/r19_coclass_impl.json` → `MapGisBasCom1.dll` → `types[index=177,name=IWorkArea]`；IID `{11257910-7E9C-4B29-8D35-4E2613C732C9}`；共 31 条方法记录。返回 vt 的补充来源及匹配规则见 20.1。

| oVft | memid | 方法名 | invkind | 返回 vt | 参数（名:vt） |
| ---: | ---: | --- | ---: | ---: | --- |
| 0 | 1610612736 | QueryInterface | 1 | 24 | riid:vt=26；ppvObj:vt=26 |
| 8 | 1610612737 | AddRef | 1 | 19 | 无参 |
| 16 | 1610612738 | Release | 1 | 19 | 无参 |
| 24 | 1610678272 | GetTypeInfoCount | 1 | 24 | pctinfo:vt=26 |
| 32 | 1610678273 | GetTypeInfo | 1 | 24 | itinfo:vt=23；lcid:vt=19；pptinfo:vt=26 |
| 40 | 1610678274 | GetIDsOfNames | 1 | 24 | riid:vt=26；rgszNames:vt=26；cNames:vt=23；lcid:vt=19；rgdispid:vt=26 |
| 48 | 1610678275 | Invoke | 1 | 24 | dispidMember:vt=3；riid:vt=26；lcid:vt=19；wFlags:vt=18；pdispparams:vt=26；pvarResult:vt=26；pexcepinfo:vt=26；puArgErr:vt=26 |
| 56 | 10001 | type | 2 | 29 | 无参 |
| 64 | 10002 | Name | 2 | 8 | 无参 |
| 72 | 10002 | Name | 4 | 24 | 空名（原文为空）:vt=8 |
| 80 | 10003 | Changed | 2 | 11 | 无参 |
| 88 | 10003 | Changed | 4 | 24 | 空名（原文为空）:vt=11 |
| 96 | 10004 | ShowErrMsg | 2 | 11 | 无参 |
| 104 | 10004 | ShowErrMsg | 4 | 24 | 空名（原文为空）:vt=11 |
| 112 | 10005 | Warning | 2 | 11 | 无参 |
| 120 | 10005 | Warning | 4 | 24 | 空名（原文为空）:vt=11 |
| 128 | 10006 | Compact | 2 | 11 | 无参 |
| 136 | 10006 | Compact | 4 | 24 | 空名（原文为空）:vt=11 |
| 144 | 10007 | Empty | 2 | 11 | 无参 |
| 152 | 10008 | LastErrCode | 2 | 3 | 无参 |
| 160 | 10009 | rect | 2 | 26 | 无参 |
| 168 | 10010 | RefreshRect | 1 | 24 | 无参 |
| 176 | 10011 | GetAreaFClass | 1 | 2 | 无参 |
| 184 | 10012 | SetAreaFClass | 1 | 11 | fclass:vt=2 |
| 192 | 10013 | GetAreaAlias | 1 | 11 | fAlias:vt=26 |
| 200 | 10014 | SetAreaAlias | 1 | 11 | fAlias:vt=8 |
| 208 | 10015 | Load | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 216 | 10016 | Save | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 224 | 10017 | SaveAs | 1 | 11 | 无参 |
| 232 | 10018 | Clear | 1 | 11 | 无参 |
| 240 | 10019 | Clone | 1 | 26 | 无参 |

### 20.3 IVectWorkArea / IPntArea / ILinArea / IRegArea / ITblArea 完整方法表

#### IVectWorkArea（40 个方法）

来源：`temp/abi/r19_coclass_impl.json` → `MapGisBasCom1.dll` → `types[index=180,name=IVectWorkArea]`；IID `{416816AC-53E6-4FE0-9D06-E991A2C00DA0}`；共 40 条方法记录。返回 vt 的补充来源及匹配规则见 20.1。

| oVft | memid | 方法名 | invkind | 返回 vt | 参数（名:vt） |
| ---: | ---: | --- | ---: | ---: | --- |
| 0 | 1610612736 | QueryInterface | 1 | 24 | riid:vt=26；ppvObj:vt=26 |
| 8 | 1610612737 | AddRef | 1 | 19 | 无参 |
| 16 | 1610612738 | Release | 1 | 19 | 无参 |
| 24 | 1610678272 | GetTypeInfoCount | 1 | 24 | pctinfo:vt=26 |
| 32 | 1610678273 | GetTypeInfo | 1 | 24 | itinfo:vt=23；lcid:vt=19；pptinfo:vt=26 |
| 40 | 1610678274 | GetIDsOfNames | 1 | 24 | riid:vt=26；rgszNames:vt=26；cNames:vt=23；lcid:vt=19；rgdispid:vt=26 |
| 48 | 1610678275 | Invoke | 1 | 24 | dispidMember:vt=3；riid:vt=26；lcid:vt=19；wFlags:vt=18；pdispparams:vt=26；pvarResult:vt=26；pexcepinfo:vt=26；puArgErr:vt=26 |
| 56 | 10001 | type | 2 | 29 | 无参 |
| 64 | 10002 | Name | 2 | 8 | 无参 |
| 72 | 10002 | Name | 4 | 24 | 空名（原文为空）:vt=8 |
| 80 | 10003 | Changed | 2 | 11 | 无参 |
| 88 | 10003 | Changed | 4 | 24 | 空名（原文为空）:vt=11 |
| 96 | 10004 | ShowErrMsg | 2 | 11 | 无参 |
| 104 | 10004 | ShowErrMsg | 4 | 24 | 空名（原文为空）:vt=11 |
| 112 | 10005 | Warning | 2 | 11 | 无参 |
| 120 | 10005 | Warning | 4 | 24 | 空名（原文为空）:vt=11 |
| 128 | 10006 | Compact | 2 | 11 | 无参 |
| 136 | 10006 | Compact | 4 | 24 | 空名（原文为空）:vt=11 |
| 144 | 10007 | Empty | 2 | 11 | 无参 |
| 152 | 10008 | LastErrCode | 2 | 3 | 无参 |
| 160 | 10009 | rect | 2 | 26 | 无参 |
| 168 | 10010 | RefreshRect | 1 | 24 | 无参 |
| 176 | 10011 | GetAreaFClass | 1 | 2 | 无参 |
| 184 | 10012 | SetAreaFClass | 1 | 11 | fclass:vt=2 |
| 192 | 10013 | GetAreaAlias | 1 | 11 | fAlias:vt=26 |
| 200 | 10014 | SetAreaAlias | 1 | 11 | fAlias:vt=8 |
| 208 | 10015 | Load | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 216 | 10016 | Save | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 224 | 10017 | SaveAs | 1 | 11 | 无参 |
| 232 | 10018 | Clear | 1 | 11 | 无参 |
| 240 | 10019 | Clone | 1 | 26 | 无参 |
| 248 | 11001 | SetMMDPath | 1 | 11 | mmdPath:vt=8 |
| 256 | 11002 | GetMMDPath | 1 | 11 | mmdPath:vt=26 |
| 264 | 11003 | ModMMDPath | 1 | 11 | 无参 |
| 272 | 11004 | GetTicNum | 1 | 2 | 无参 |
| 280 | 11005 | GetTicList | 1 | 11 | lst:vt=26 |
| 288 | 11006 | AppendTicDot | 1 | 11 | tic:vt=26 |
| 296 | 11007 | ReplaceTicList | 1 | 11 | lst:vt=26 |
| 304 | 11008 | ClearAllTicDot | 1 | 11 | 无参 |
| 312 | 11009 | CopyTicDots | 1 | 11 | ai:vt=26 |

#### IPntArea（98 个方法）

来源：`temp/abi/r19_coclass_impl.json` → `MapGisBasCom1.dll` → `types[index=209,name=IPntArea]`；IID `{2AE04736-0BD6-43BC-B0EB-F3665C45F970}`；共 98 条方法记录。返回 vt 的补充来源及匹配规则见 20.1。

| oVft | memid | 方法名 | invkind | 返回 vt | 参数（名:vt） |
| ---: | ---: | --- | ---: | ---: | --- |
| 0 | 1610612736 | QueryInterface | 1 | 24 | riid:vt=26；ppvObj:vt=26 |
| 8 | 1610612737 | AddRef | 1 | 19 | 无参 |
| 16 | 1610612738 | Release | 1 | 19 | 无参 |
| 24 | 1610678272 | GetTypeInfoCount | 1 | 24 | pctinfo:vt=26 |
| 32 | 1610678273 | GetTypeInfo | 1 | 24 | itinfo:vt=23；lcid:vt=19；pptinfo:vt=26 |
| 40 | 1610678274 | GetIDsOfNames | 1 | 24 | riid:vt=26；rgszNames:vt=26；cNames:vt=23；lcid:vt=19；rgdispid:vt=26 |
| 48 | 1610678275 | Invoke | 1 | 24 | dispidMember:vt=3；riid:vt=26；lcid:vt=19；wFlags:vt=18；pdispparams:vt=26；pvarResult:vt=26；pexcepinfo:vt=26；puArgErr:vt=26 |
| 56 | 10001 | type | 2 | 29 | 无参 |
| 64 | 10002 | Name | 2 | 8 | 无参 |
| 72 | 10002 | Name | 4 | 24 | 空名（原文为空）:vt=8 |
| 80 | 10003 | Changed | 2 | 11 | 无参 |
| 88 | 10003 | Changed | 4 | 24 | 空名（原文为空）:vt=11 |
| 96 | 10004 | ShowErrMsg | 2 | 11 | 无参 |
| 104 | 10004 | ShowErrMsg | 4 | 24 | 空名（原文为空）:vt=11 |
| 112 | 10005 | Warning | 2 | 11 | 无参 |
| 120 | 10005 | Warning | 4 | 24 | 空名（原文为空）:vt=11 |
| 128 | 10006 | Compact | 2 | 11 | 无参 |
| 136 | 10006 | Compact | 4 | 24 | 空名（原文为空）:vt=11 |
| 144 | 10007 | Empty | 2 | 11 | 无参 |
| 152 | 10008 | LastErrCode | 2 | 3 | 无参 |
| 160 | 10009 | rect | 2 | 26 | 无参 |
| 168 | 10010 | RefreshRect | 1 | 24 | 无参 |
| 176 | 10011 | GetAreaFClass | 1 | 2 | 无参 |
| 184 | 10012 | SetAreaFClass | 1 | 11 | fclass:vt=2 |
| 192 | 10013 | GetAreaAlias | 1 | 11 | fAlias:vt=26 |
| 200 | 10014 | SetAreaAlias | 1 | 11 | fAlias:vt=8 |
| 208 | 10015 | Load | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 216 | 10016 | Save | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 224 | 10017 | SaveAs | 1 | 11 | 无参 |
| 232 | 10018 | Clear | 1 | 11 | 无参 |
| 240 | 10019 | Clone | 1 | 26 | 无参 |
| 248 | 11001 | SetMMDPath | 1 | 11 | mmdPath:vt=8 |
| 256 | 11002 | GetMMDPath | 1 | 11 | mmdPath:vt=26 |
| 264 | 11003 | ModMMDPath | 1 | 11 | 无参 |
| 272 | 11004 | GetTicNum | 1 | 2 | 无参 |
| 280 | 11005 | GetTicList | 1 | 11 | lst:vt=26 |
| 288 | 11006 | AppendTicDot | 1 | 11 | tic:vt=26 |
| 296 | 11007 | ReplaceTicList | 1 | 11 | lst:vt=26 |
| 304 | 11008 | ClearAllTicDot | 1 | 11 | 无参 |
| 312 | 11009 | CopyTicDots | 1 | 11 | ai:vt=26 |
| 320 | 1 | count | 2 | 3 | 无参 |
| 328 | 2 | logCount | 2 | 3 | 无参 |
| 336 | 3 | att | 2 | 26 | 无参 |
| 344 | 4 | extDB | 2 | 26 | 无参 |
| 352 | 5 | GetRect | 1 | 2 | pi:vt=3；rc:vt=26 |
| 360 | 6 | GetRectLayer | 1 | 2 | pi:vt=3；rc:vt=26；layer:vt=26 |
| 368 | 7 | GetLayer | 1 | 2 | pi:vt=3；lay:vt=26 |
| 376 | 8 | GetExistFlag | 1 | 2 | pi:vt=3 |
| 384 | 9 | GetInfo | 1 | 2 | pi:vt=3；inf:vt=26 |
| 392 | 10 | UpdateInfo | 1 | 2 | pi:vt=3；inf:vt=26 |
| 400 | 11 | GetType | 1 | 2 | pi:vt=3；pntType:vt=26 |
| 408 | 12 | GetDatLen | 1 | 3 | pi:vt=3 |
| 416 | 13 | Get3D | 1 | 2 | pi:vt=3；xyz:vt=26；noteDat:vt=26；inf:vt=26 |
| 424 | 14 | GetPos3D | 1 | 2 | pi:vt=3；xyz:vt=26 |
| 432 | 15 | Append3D | 1 | 3 | xyz:vt=26；noteDat:vt=8；inf:vt=26 |
| 440 | 16 | Update3D | 1 | 11 | pi:vt=3；xyz:vt=26；noteDat:vt=8；inf:vt=26 |
| 448 | 17 | UpdatePos3D | 1 | 11 | pi:vt=3；xyz:vt=26 |
| 456 | 18 | Get | 1 | 2 | pi:vt=3；xy:vt=26；noteDat:vt=26；inf:vt=26 |
| 464 | 19 | GetPos | 1 | 2 | pi:vt=3；xy:vt=26 |
| 472 | 20 | Append | 1 | 3 | xy:vt=26；noteDat:vt=8；inf:vt=26 |
| 480 | 21 | Update | 1 | 11 | pi:vt=3；xy:vt=26；noteDat:vt=8；inf:vt=26 |
| 488 | 22 | UpdatePos | 1 | 11 | pi:vt=3；xy:vt=26 |
| 496 | 23 | Del | 1 | 11 | pi:vt=3 |
| 504 | 24 | UnDel | 1 | 11 | pi:vt=3 |
| 512 | 25 | SavePart | 1 | 11 | pad:vt=26；inf:vt=26；LayerOnOffPad:vt=26 |
| 520 | 26 | CopyPart | 1 | 3 | pad:vt=26；inf:vt=26；ai1:vt=26；LayerOnOffPad:vt=26 |
| 528 | 27 | CopyAll | 1 | 3 | ai1:vt=26 |
| 536 | 28 | GetAutoGetBinDatFlag | 1 | 2 | 无参 |
| 544 | 29 | SetAutoGetBinDatFlag | 1 | 2 | flg:vt=2 |
| 552 | 30 | CopyList | 1 | 3 | lst:vt=26；ai1:vt=26；rtnNo:vt=2 |
| 560 | 31 | GetAllExistNo | 1 | 26 | 无参 |
| 568 | 32 | ModParam | 1 | 11 | pad0:vt=26；inf0:vt=26；pad1:vt=26；inf1:vt=26；LayerOnOffPad:vt=26 |
| 576 | 33 | GetMapParam | 1 | 11 | mpar:vt=26 |
| 584 | 34 | SetMapParam | 1 | 11 | mpar:vt=26 |
| 592 | 35 | ModMapParam | 1 | 11 | 无参 |
| 600 | 36 | CopyMapParam | 1 | 11 | ai1:vt=26 |
| 608 | 37 | Transform | 1 | 11 | tp:vt=26；chgParam:vt=2 |
| 616 | 38 | layer | 2 | 26 | 无参 |
| 624 | 39 | Near | 1 | 3 | xy:vt=26；LayerOnOffPad:vt=26；dis:vt=26 |
| 632 | 40 | dbGetAreaDSType | 1 | 29 | 无参 |
| 640 | 41 | dbGetAreaDSName | 1 | 2 | szDSN:vt=26 |
| 648 | 42 | dbLockAll | 1 | 11 | 无参 |
| 656 | 43 | dbUnlockAll | 1 | 11 | 无参 |
| 664 | 44 | dbLockRect | 1 | 11 | rc:vt=26 |
| 672 | 45 | dbUnlockRect | 1 | 11 | 无参 |
| 680 | 46 | dbGetLockRange | 1 | 2 | rc:vt=26 |
| 688 | 47 | dbGetLockNumByOther | 1 | 3 | 无参 |
| 696 | 48 | dbGetLockRangeByOther | 1 | 3 | rc:vt=26 |
| 704 | 49 | dbLockSingle | 1 | 11 | i:vt=3 |
| 712 | 50 | dbUnlockSingle | 1 | 11 | i:vt=3 |
| 720 | 51 | dbBeginTransaction | 1 | 2 | newTrans:vt=2 |
| 728 | 52 | dbRollbackTransaction | 1 | 2 | 无参 |
| 736 | 53 | dbCommitTransaction | 1 | 2 | commitNow:vt=2 |
| 744 | 54 | dbCreateFieldIndex | 1 | 11 | stru:vt=26；ndxFldFlag:vt=26；IsUnique:vt=2；IsClustered:vt=2；IsPadIndex:vt=2 |
| 752 | 55 | AppendFile | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 760 | 56 | GetFileName | 1 | 11 | fName:vt=26 |
| 768 | 57 | PartToList | 1 | 26 | pad:vt=26；inf:vt=26；LayerOnOffPad:vt=26 |
| 776 | 58 | SetMMDDir | 1 | 11 | 无参 |

#### ILinArea（95 个方法）

来源：`temp/abi/r19_coclass_impl.json` → `MapGisBasCom1.dll` → `types[index=211,name=ILinArea]`；IID `{1F6C4870-83A1-4097-861D-348DAFDB8BE6}`；共 95 条方法记录。返回 vt 的补充来源及匹配规则见 20.1。

| oVft | memid | 方法名 | invkind | 返回 vt | 参数（名:vt） |
| ---: | ---: | --- | ---: | ---: | --- |
| 0 | 1610612736 | QueryInterface | 1 | 24 | riid:vt=26；ppvObj:vt=26 |
| 8 | 1610612737 | AddRef | 1 | 19 | 无参 |
| 16 | 1610612738 | Release | 1 | 19 | 无参 |
| 24 | 1610678272 | GetTypeInfoCount | 1 | 24 | pctinfo:vt=26 |
| 32 | 1610678273 | GetTypeInfo | 1 | 24 | itinfo:vt=23；lcid:vt=19；pptinfo:vt=26 |
| 40 | 1610678274 | GetIDsOfNames | 1 | 24 | riid:vt=26；rgszNames:vt=26；cNames:vt=23；lcid:vt=19；rgdispid:vt=26 |
| 48 | 1610678275 | Invoke | 1 | 24 | dispidMember:vt=3；riid:vt=26；lcid:vt=19；wFlags:vt=18；pdispparams:vt=26；pvarResult:vt=26；pexcepinfo:vt=26；puArgErr:vt=26 |
| 56 | 10001 | type | 2 | 29 | 无参 |
| 64 | 10002 | Name | 2 | 8 | 无参 |
| 72 | 10002 | Name | 4 | 24 | 空名（原文为空）:vt=8 |
| 80 | 10003 | Changed | 2 | 11 | 无参 |
| 88 | 10003 | Changed | 4 | 24 | 空名（原文为空）:vt=11 |
| 96 | 10004 | ShowErrMsg | 2 | 11 | 无参 |
| 104 | 10004 | ShowErrMsg | 4 | 24 | 空名（原文为空）:vt=11 |
| 112 | 10005 | Warning | 2 | 11 | 无参 |
| 120 | 10005 | Warning | 4 | 24 | 空名（原文为空）:vt=11 |
| 128 | 10006 | Compact | 2 | 11 | 无参 |
| 136 | 10006 | Compact | 4 | 24 | 空名（原文为空）:vt=11 |
| 144 | 10007 | Empty | 2 | 11 | 无参 |
| 152 | 10008 | LastErrCode | 2 | 3 | 无参 |
| 160 | 10009 | rect | 2 | 26 | 无参 |
| 168 | 10010 | RefreshRect | 1 | 24 | 无参 |
| 176 | 10011 | GetAreaFClass | 1 | 2 | 无参 |
| 184 | 10012 | SetAreaFClass | 1 | 11 | fclass:vt=2 |
| 192 | 10013 | GetAreaAlias | 1 | 11 | fAlias:vt=26 |
| 200 | 10014 | SetAreaAlias | 1 | 11 | fAlias:vt=8 |
| 208 | 10015 | Load | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 216 | 10016 | Save | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 224 | 10017 | SaveAs | 1 | 11 | 无参 |
| 232 | 10018 | Clear | 1 | 11 | 无参 |
| 240 | 10019 | Clone | 1 | 26 | 无参 |
| 248 | 11001 | SetMMDPath | 1 | 11 | mmdPath:vt=8 |
| 256 | 11002 | GetMMDPath | 1 | 11 | mmdPath:vt=26 |
| 264 | 11003 | ModMMDPath | 1 | 11 | 无参 |
| 272 | 11004 | GetTicNum | 1 | 2 | 无参 |
| 280 | 11005 | GetTicList | 1 | 11 | lst:vt=26 |
| 288 | 11006 | AppendTicDot | 1 | 11 | tic:vt=26 |
| 296 | 11007 | ReplaceTicList | 1 | 11 | lst:vt=26 |
| 304 | 11008 | ClearAllTicDot | 1 | 11 | 无参 |
| 312 | 11009 | CopyTicDots | 1 | 11 | ai:vt=26 |
| 320 | 1 | count | 2 | 3 | 无参 |
| 328 | 2 | logCount | 2 | 3 | 无参 |
| 336 | 3 | att | 2 | 26 | 无参 |
| 344 | 4 | SavePart | 1 | 11 | pad:vt=26；inf:vt=26；LayerOnOffPad:vt=26 |
| 352 | 5 | CopyPart | 1 | 3 | pad:vt=26；inf:vt=26；ai1:vt=26；LayerOnOffPad:vt=26 |
| 360 | 6 | CopyAll | 1 | 3 | ai1:vt=26 |
| 368 | 7 | CopyList | 1 | 3 | lst:vt=26；ai1:vt=26；rtnNo:vt=2 |
| 376 | 8 | GetInfo | 1 | 11 | li:vt=3；inf:vt=26 |
| 384 | 9 | UpdateInfo | 1 | 11 | li:vt=3；inf:vt=26 |
| 392 | 10 | GetDatLen | 1 | 3 | li:vt=3 |
| 400 | 11 | GetRect | 1 | 2 | li:vt=3；rc:vt=26 |
| 408 | 12 | GetRectLayer | 1 | 2 | li:vt=3；rc:vt=26；layer:vt=26 |
| 416 | 13 | GetLayer | 1 | 2 | li:vt=3；layer:vt=26 |
| 424 | 14 | GetExistFlag | 1 | 2 | li:vt=3 |
| 432 | 15 | GetAllExistNo | 1 | 26 | 无参 |
| 440 | 16 | GetDimension | 1 | 2 | li:vt=3 |
| 448 | 17 | Get | 1 | 2 | li:vt=3；pos:vt=26；inf:vt=26；dim:vt=26 |
| 456 | 18 | Append | 1 | 3 | pos:vt=26；inf:vt=26 |
| 464 | 19 | Update | 1 | 11 | li:vt=3；pos:vt=26；inf:vt=26 |
| 472 | 20 | Get3D | 1 | 2 | li:vt=3；pos:vt=26；inf:vt=26；dim:vt=26 |
| 480 | 21 | Append3D | 1 | 3 | pos:vt=26；inf:vt=26 |
| 488 | 22 | Update3D | 1 | 11 | li:vt=3；pos:vt=26；inf:vt=26 |
| 496 | 23 | Del | 1 | 11 | li:vt=3 |
| 504 | 24 | UnDel | 1 | 11 | li:vt=3 |
| 512 | 27 | Transform | 1 | 11 | tp:vt=26 |
| 520 | 28 | ModParam | 1 | 11 | pad0:vt=26；inf0:vt=26；pad1:vt=26；inf1:vt=26；LayerOnOffPad:vt=26 |
| 528 | 30 | GetMapParam | 1 | 11 | mpar:vt=26 |
| 536 | 31 | SetMapParam | 1 | 11 | mpar:vt=26 |
| 544 | 32 | ModMapParam | 1 | 11 | 无参 |
| 552 | 33 | CopyMapParam | 1 | 11 | ai1:vt=26 |
| 560 | 34 | layer | 2 | 26 | 无参 |
| 568 | 35 | GetLength | 1 | 11 | li:vt=3；length:vt=26 |
| 576 | 37 | Near | 1 | 3 | xy:vt=26；LayerOnOffPad:vt=26；dis:vt=26 |
| 584 | 38 | dbGetAreaDSType | 1 | 29 | 无参 |
| 592 | 39 | dbGetAreaDSName | 1 | 2 | szDSN:vt=26 |
| 600 | 40 | dbLockAll | 1 | 11 | 无参 |
| 608 | 43 | dbUnlockAll | 1 | 11 | 无参 |
| 616 | 44 | dbLockRect | 1 | 11 | rc:vt=26 |
| 624 | 45 | dbUnlockRect | 1 | 11 | 无参 |
| 632 | 46 | dbGetLockRange | 1 | 2 | rc:vt=26 |
| 640 | 47 | dbGetLockNumByOther | 1 | 3 | 无参 |
| 648 | 48 | dbGetLockRangeByOther | 1 | 3 | rc:vt=26 |
| 656 | 49 | dbLockSingle | 1 | 11 | i:vt=3 |
| 664 | 50 | dbUnlockSingle | 1 | 11 | i:vt=3 |
| 672 | 51 | dbBeginTransaction | 1 | 2 | newTrans:vt=2 |
| 680 | 52 | dbRollbackTransaction | 1 | 2 | 无参 |
| 688 | 53 | dbCommitTransaction | 1 | 2 | commitNow:vt=2 |
| 696 | 54 | dbCreateFieldIndex | 1 | 11 | stru:vt=26；ndxFldFlag:vt=26；IsUnique:vt=2；IsClustered:vt=2；IsPadIndex:vt=2 |
| 704 | 55 | extDB | 2 | 26 | 无参 |
| 712 | 56 | GetAutoGetBinDatFlag | 1 | 2 | 无参 |
| 720 | 57 | SetAutoGetBinDatFlag | 1 | 2 | flg:vt=2 |
| 728 | 58 | AppendFile | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 736 | 59 | GetFileName | 1 | 11 | fName:vt=26 |
| 744 | 60 | PartToList | 1 | 26 | pad:vt=26；inf:vt=26；LayerOnOffPad:vt=26 |
| 752 | 61 | SetMMDDir | 1 | 11 | 无参 |

#### IRegArea（113 个方法）

来源：`temp/abi/r19_coclass_impl.json` → `MapGisBasCom1.dll` → `types[index=213,name=IRegArea]`；IID `{C4998416-DAB4-4A86-8FE0-324BC01CA018}`；共 113 条方法记录。返回 vt 的补充来源及匹配规则见 20.1。

| oVft | memid | 方法名 | invkind | 返回 vt | 参数（名:vt） |
| ---: | ---: | --- | ---: | ---: | --- |
| 0 | 1610612736 | QueryInterface | 1 | 24 | riid:vt=26；ppvObj:vt=26 |
| 8 | 1610612737 | AddRef | 1 | 19 | 无参 |
| 16 | 1610612738 | Release | 1 | 19 | 无参 |
| 24 | 1610678272 | GetTypeInfoCount | 1 | 24 | pctinfo:vt=26 |
| 32 | 1610678273 | GetTypeInfo | 1 | 24 | itinfo:vt=23；lcid:vt=19；pptinfo:vt=26 |
| 40 | 1610678274 | GetIDsOfNames | 1 | 24 | riid:vt=26；rgszNames:vt=26；cNames:vt=23；lcid:vt=19；rgdispid:vt=26 |
| 48 | 1610678275 | Invoke | 1 | 24 | dispidMember:vt=3；riid:vt=26；lcid:vt=19；wFlags:vt=18；pdispparams:vt=26；pvarResult:vt=26；pexcepinfo:vt=26；puArgErr:vt=26 |
| 56 | 10001 | type | 2 | 29 | 无参 |
| 64 | 10002 | Name | 2 | 8 | 无参 |
| 72 | 10002 | Name | 4 | 24 | 空名（原文为空）:vt=8 |
| 80 | 10003 | Changed | 2 | 11 | 无参 |
| 88 | 10003 | Changed | 4 | 24 | 空名（原文为空）:vt=11 |
| 96 | 10004 | ShowErrMsg | 2 | 11 | 无参 |
| 104 | 10004 | ShowErrMsg | 4 | 24 | 空名（原文为空）:vt=11 |
| 112 | 10005 | Warning | 2 | 11 | 无参 |
| 120 | 10005 | Warning | 4 | 24 | 空名（原文为空）:vt=11 |
| 128 | 10006 | Compact | 2 | 11 | 无参 |
| 136 | 10006 | Compact | 4 | 24 | 空名（原文为空）:vt=11 |
| 144 | 10007 | Empty | 2 | 11 | 无参 |
| 152 | 10008 | LastErrCode | 2 | 3 | 无参 |
| 160 | 10009 | rect | 2 | 26 | 无参 |
| 168 | 10010 | RefreshRect | 1 | 24 | 无参 |
| 176 | 10011 | GetAreaFClass | 1 | 2 | 无参 |
| 184 | 10012 | SetAreaFClass | 1 | 11 | fclass:vt=2 |
| 192 | 10013 | GetAreaAlias | 1 | 11 | fAlias:vt=26 |
| 200 | 10014 | SetAreaAlias | 1 | 11 | fAlias:vt=8 |
| 208 | 10015 | Load | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 216 | 10016 | Save | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 224 | 10017 | SaveAs | 1 | 11 | 无参 |
| 232 | 10018 | Clear | 1 | 11 | 无参 |
| 240 | 10019 | Clone | 1 | 26 | 无参 |
| 248 | 11001 | SetMMDPath | 1 | 11 | mmdPath:vt=8 |
| 256 | 11002 | GetMMDPath | 1 | 11 | mmdPath:vt=26 |
| 264 | 11003 | ModMMDPath | 1 | 11 | 无参 |
| 272 | 11004 | GetTicNum | 1 | 2 | 无参 |
| 280 | 11005 | GetTicList | 1 | 11 | lst:vt=26 |
| 288 | 11006 | AppendTicDot | 1 | 11 | tic:vt=26 |
| 296 | 11007 | ReplaceTicList | 1 | 11 | lst:vt=26 |
| 304 | 11008 | ClearAllTicDot | 1 | 11 | 无参 |
| 312 | 11009 | CopyTicDots | 1 | 11 | ai:vt=26 |
| 320 | 1 | count | 2 | 3 | 无参 |
| 328 | 2 | logCount | 2 | 3 | 无参 |
| 336 | 3 | Lin | 2 | 26 | 无参 |
| 344 | 4 | nod | 2 | 26 | 无参 |
| 352 | 5 | RegAtt | 2 | 26 | 无参 |
| 360 | 6 | LinAtt | 2 | 26 | 无参 |
| 368 | 7 | NodAtt | 2 | 26 | 无参 |
| 376 | 8 | extDB | 2 | 26 | 无参 |
| 384 | 9 | SavePart | 1 | 11 | pad:vt=26；inf:vt=26；LayerOnOffPad:vt=26 |
| 392 | 10 | CopyPart | 1 | 3 | pad:vt=26；inf:vt=26；ai1:vt=26；LayerOnOffPad:vt=26 |
| 400 | 11 | CopyAll | 1 | 3 | ai1:vt=26 |
| 408 | 12 | CopyArea | 1 | 11 | ai1:vt=26 |
| 416 | 13 | CopyList | 1 | 3 | lst:vt=26；ai1:vt=26；rtnNo:vt=2 |
| 424 | 14 | GetRect | 1 | 2 | ri:vt=3；rc:vt=26 |
| 432 | 15 | GetRectLayer | 1 | 2 | ri:vt=3；rc:vt=26；layer:vt=26 |
| 440 | 16 | GetLayer | 1 | 2 | ri:vt=3；layer:vt=26 |
| 448 | 17 | GetExistFlag | 1 | 2 | ri:vt=3 |
| 456 | 18 | GetAllExistNo | 1 | 26 | 无参 |
| 464 | 19 | ClearTopDat | 1 | 11 | 无参 |
| 472 | 20 | Get | 1 | 2 | ri:vt=3；rdat:vt=26；inf:vt=26 |
| 480 | 21 | GetInfo | 1 | 2 | ri:vt=3；inf:vt=26 |
| 488 | 22 | UpdateInfo | 1 | 2 | ri:vt=3；inf:vt=26 |
| 496 | 23 | GetCircleNum | 1 | 2 | rdat:vt=26 |
| 504 | 24 | GetEdge | 1 | 2 | rdat:vt=26；xy:vt=26；ne:vt=26 |
| 512 | 25 | GetLongEdge | 1 | 2 | rdat:vt=26；xy:vt=26；ne:vt=26；xy0:vt=26；rate:vt=5 |
| 520 | 26 | UnionArc | 1 | 11 | rdat:vt=26 |
| 528 | 27 | UnionAtoB | 1 | 11 | ra:vt=3；rb:vt=3；delCommArc:vt=2 |
| 536 | 28 | GetDatLen | 1 | 3 | ri:vt=3 |
| 544 | 29 | Append | 1 | 3 | rdat:vt=26；inf:vt=26 |
| 552 | 30 | Update | 1 | 2 | ri:vt=3；rdat:vt=26；inf:vt=26 |
| 560 | 31 | Del | 1 | 2 | ri:vt=3 |
| 568 | 32 | UnDel | 1 | 2 | ri:vt=3 |
| 576 | 33 | Split | 1 | 2 | ri:vt=3；clpArc:vt=26 |
| 584 | 34 | Transform | 1 | 11 | tp:vt=26 |
| 592 | 35 | layer | 2 | 26 | 无参 |
| 600 | 36 | GetPerimeter | 1 | 11 | ri:vt=3；perimeter:vt=26 |
| 608 | 37 | GetArea | 1 | 11 | ri:vt=3；area:vt=26 |
| 616 | 40 | DistOfPntToReg | 1 | 11 | Pnt:vt=26；ri:vt=3；minDis:vt=26；maxDis:vt=26 |
| 624 | 41 | MinDistOfPntToReg | 1 | 5 | Pnt:vt=26；ri:vt=3 |
| 632 | 42 | MaxDistOfPntToReg | 1 | 5 | Pnt:vt=26；ri:vt=3 |
| 640 | 43 | Seek | 1 | 3 | xy:vt=26；LayerOnOffPad:vt=26 |
| 648 | 45 | MathAllSubreg | 1 | 11 | 无参 |
| 656 | 46 | MathSubreg | 1 | 11 | ri:vt=3 |
| 664 | 47 | ResetLRPolyofArcTop | 1 | 3 | 无参 |
| 672 | 48 | ResetLinTopLRPolyNo | 1 | 3 | 无参 |
| 680 | 49 | IsDotIn | 1 | 2 | dot:vt=26；ri:vt=3；flg:vt=2 |
| 688 | 50 | CalculateArea | 1 | 11 | rdat:vt=26；area:vt=26；par:vt=26 |
| 696 | 51 | dbGetAreaDSType | 1 | 29 | 无参 |
| 704 | 52 | dbGetAreaDSName | 1 | 2 | szDSN:vt=26 |
| 712 | 53 | dbLockAll | 1 | 11 | 无参 |
| 720 | 54 | dbUnlockAll | 1 | 11 | 无参 |
| 728 | 55 | dbLockRect | 1 | 11 | rc:vt=26 |
| 736 | 56 | dbUnlockRect | 1 | 11 | 无参 |
| 744 | 57 | dbGetLockRange | 1 | 2 | rc:vt=26 |
| 752 | 58 | dbGetLockNumByOther | 1 | 3 | 无参 |
| 760 | 59 | dbGetLockRangeByOther | 1 | 3 | rc:vt=26 |
| 768 | 60 | dbLockSingle | 1 | 11 | type:vt=29；i:vt=3 |
| 776 | 61 | dbUnlockSingle | 1 | 11 | type:vt=29；i:vt=3 |
| 784 | 62 | dbBeginTransaction | 1 | 2 | newTrans:vt=2 |
| 792 | 63 | dbRollbackTransaction | 1 | 2 | 无参 |
| 800 | 64 | dbCommitTransaction | 1 | 2 | commitNow:vt=2 |
| 808 | 65 | dbCreateFieldIndex | 1 | 11 | attType:vt=29；stru:vt=26；ndxFldFlag:vt=26；IsUnique:vt=2；IsClustered:vt=2；IsPadIndex:vt=2 |
| 816 | 66 | GetMapParam | 1 | 11 | mpar:vt=26 |
| 824 | 67 | SetMapParam | 1 | 11 | mpar:vt=26 |
| 832 | 68 | ModMapParam | 1 | 11 | 无参 |
| 840 | 69 | CopyMapParam | 1 | 11 | ai1:vt=26 |
| 848 | 70 | ModParam | 1 | 11 | pad0:vt=26；inf0:vt=26；pad1:vt=26；inf1:vt=26；LayerOnOffPad:vt=26 |
| 856 | 71 | GetAutoGetBinDatFlag | 1 | 2 | 无参 |
| 864 | 72 | SetAutoGetBinDatFlag | 1 | 2 | flg:vt=2 |
| 872 | 73 | AppendFile | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 880 | 74 | GetFileName | 1 | 11 | fName:vt=26 |
| 888 | 75 | PartToList | 1 | 26 | pad:vt=26；inf:vt=26；LayerOnOffPad:vt=26 |
| 896 | 76 | SetMMDDir | 1 | 11 | 无参 |

#### ITblArea（74 个方法）

来源：`temp/abi/r19_coclass_impl.json` → `MapGisBasCom1.dll` → `types[index=182,name=ITblArea]`；IID `{52BC6562-D49A-498C-B946-53EE613F04D6}`；共 74 条方法记录。返回 vt 的补充来源及匹配规则见 20.1。

| oVft | memid | 方法名 | invkind | 返回 vt | 参数（名:vt） |
| ---: | ---: | --- | ---: | ---: | --- |
| 0 | 1610612736 | QueryInterface | 1 | 24 | riid:vt=26；ppvObj:vt=26 |
| 8 | 1610612737 | AddRef | 1 | 19 | 无参 |
| 16 | 1610612738 | Release | 1 | 19 | 无参 |
| 24 | 1610678272 | GetTypeInfoCount | 1 | 24 | pctinfo:vt=26 |
| 32 | 1610678273 | GetTypeInfo | 1 | 24 | itinfo:vt=23；lcid:vt=19；pptinfo:vt=26 |
| 40 | 1610678274 | GetIDsOfNames | 1 | 24 | riid:vt=26；rgszNames:vt=26；cNames:vt=23；lcid:vt=19；rgdispid:vt=26 |
| 48 | 1610678275 | Invoke | 1 | 24 | dispidMember:vt=3；riid:vt=26；lcid:vt=19；wFlags:vt=18；pdispparams:vt=26；pvarResult:vt=26；pexcepinfo:vt=26；puArgErr:vt=26 |
| 56 | 10001 | type | 2 | 29 | 无参 |
| 64 | 10002 | Name | 2 | 8 | 无参 |
| 72 | 10002 | Name | 4 | 24 | 空名（原文为空）:vt=8 |
| 80 | 10003 | Changed | 2 | 11 | 无参 |
| 88 | 10003 | Changed | 4 | 24 | 空名（原文为空）:vt=11 |
| 96 | 10004 | ShowErrMsg | 2 | 11 | 无参 |
| 104 | 10004 | ShowErrMsg | 4 | 24 | 空名（原文为空）:vt=11 |
| 112 | 10005 | Warning | 2 | 11 | 无参 |
| 120 | 10005 | Warning | 4 | 24 | 空名（原文为空）:vt=11 |
| 128 | 10006 | Compact | 2 | 11 | 无参 |
| 136 | 10006 | Compact | 4 | 24 | 空名（原文为空）:vt=11 |
| 144 | 10007 | Empty | 2 | 11 | 无参 |
| 152 | 10008 | LastErrCode | 2 | 3 | 无参 |
| 160 | 10009 | rect | 2 | 26 | 无参 |
| 168 | 10010 | RefreshRect | 1 | 24 | 无参 |
| 176 | 10011 | GetAreaFClass | 1 | 2 | 无参 |
| 184 | 10012 | SetAreaFClass | 1 | 11 | fclass:vt=2 |
| 192 | 10013 | GetAreaAlias | 1 | 11 | fAlias:vt=26 |
| 200 | 10014 | SetAreaAlias | 1 | 11 | fAlias:vt=8 |
| 208 | 10015 | Load | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 216 | 10016 | Save | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 224 | 10017 | SaveAs | 1 | 11 | 无参 |
| 232 | 10018 | Clear | 1 | 11 | 无参 |
| 240 | 10019 | Clone | 1 | 26 | 无参 |
| 248 | 1 | nCount | 2 | 3 | 无参 |
| 256 | 2 | stru | 2 | 26 | 无参 |
| 264 | 2 | stru | 4 | 24 | 空名（原文为空）:vt=26 |
| 272 | 3 | GetRcdExistFlag | 1 | 2 | rcdi:vt=3 |
| 280 | 4 | GetAllExistNo | 1 | 3 | lst:vt=26 |
| 288 | 5 | SetMMDPath | 1 | 11 | mmdPath:vt=8 |
| 296 | 6 | GetMMDPath | 1 | 11 | mmdPath:vt=26 |
| 304 | 7 | ModMMDPath | 1 | 11 | 无参 |
| 312 | 8 | Get | 1 | 2 | i:vt=3；att:vt=26 |
| 320 | 9 | GetDef | 1 | 11 | att:vt=26 |
| 328 | 10 | Write | 1 | 11 | i:vt=3；att:vt=26 |
| 336 | 11 | WriteDef | 1 | 11 | att:vt=26 |
| 344 | 12 | GetID | 1 | 3 | i:vt=3 |
| 352 | 13 | GetMaxID | 1 | 3 | 无参 |
| 360 | 14 | CopyAll | 1 | 3 | ai1:vt=26 |
| 368 | 15 | CopyList | 1 | 3 | lst:vt=26；ai1:vt=26；changeStru:vt=2；rtnNo:vt=2 |
| 376 | 16 | AppendRcd | 1 | 3 | att:vt=26 |
| 384 | 17 | DelRcd | 1 | 11 | i:vt=3 |
| 392 | 18 | UnDelRcd | 1 | 11 | i:vt=3 |
| 400 | 19 | RepLstRcdFld0 | 1 | 3 | lst:vt=26；pRepFldFlg:vt=26；attExp:vt=8；repAtt:vt=26 |
| 408 | 20 | RepLstRcdFld | 1 | 2 | lst:vt=26；titleName:vt=8 |
| 416 | 21 | ModLstRcdFldVal | 1 | 2 | lst:vt=26；fldI:vt=2；fldVal:vt=12 |
| 424 | 22 | CalculateFldVal | 1 | 11 | fldName:vt=8；calExp:vt=8；domainErrVal:vt=12 |
| 432 | 23 | dbGetAreaDSType | 1 | 29 | 无参 |
| 440 | 24 | dbGetAreaDSName | 1 | 2 | szDSN:vt=26 |
| 448 | 25 | dbLockAll | 1 | 11 | 无参 |
| 456 | 26 | dbUnlockAll | 1 | 11 | 无参 |
| 464 | 27 | dbLockSingle | 1 | 11 | i:vt=3 |
| 472 | 28 | dbUnlockSingle | 1 | 11 | i:vt=3 |
| 480 | 29 | dbGetLockNumByOther | 1 | 3 | 无参 |
| 488 | 30 | dbBeginTransaction | 1 | 2 | newTrans:vt=2 |
| 496 | 31 | dbRollbackTransaction | 1 | 2 | 无参 |
| 504 | 32 | dbCommitTransaction | 1 | 2 | commitNow:vt=2 |
| 512 | 33 | dbCreateFieldIndex | 1 | 11 | stru:vt=26；ndxFldFlag:vt=26；IsUnique:vt=2；IsClustered:vt=2；IsPadIndex:vt=2 |
| 520 | 34 | GetAutoGetBinDatFlag | 1 | 2 | 无参 |
| 528 | 35 | SetAutoGetBinDatFlag | 1 | 2 | flg:vt=2 |
| 536 | 36 | AppendFile | 1 | 11 | fName:vt=8；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| 544 | 37 | GetFileName | 1 | 11 | fName:vt=26 |
| 552 | 38 | Get1 | 1 | 26 | i:vt=3；rtl:vt=26 |
| 560 | 39 | GetAllExistNo1 | 1 | 26 | nCount:vt=26 |
| 568 | 40 | GetDef1 | 1 | 26 | rtl:vt=26 |
| 576 | 41 | dbGetAreaDSName1 | 1 | 2 | szDSN:vt=26 |
| 584 | 42 | GetFileName1 | 1 | 11 | fName:vt=26 |

**Load/Save 与继承核实。** `IVectWorkArea` 和 `ITblArea` 的 functions 都明确包含 `Load(memid=10015,oVft=208)` 与 `Save(memid=10016,oVft=216)`；两者的四个参数均为 `fName/szDSN/szLOG/szPSW:vt=8`。其余三个 Area 接口也相同。上述五个接口均逐项包含 IWorkArea 的全部 31 条同签名、同 oVft 记录，因此调用表中的共同成员已证实，并非因为源文件省略方法而凭名称假设其存在。

r19 中六个接口自身的 `implemented_interfaces=[]`；补充来源的 `implemented_types` 记录仍是 `href_raw=1,resolved=false`。这些数据不能解析出“谁以 IWorkArea 为基接口”的关系；源码层直接继承链未证实。coclass 的共同实现关系也不等于接口继承。

### 20.4 【核心】接受 BSTR 文件路径的方法专项清单

来源：`temp/abi/r19_coclass_impl.json` 全部 270 个 type 的 functions。筛选所有名称含 File/Path/Name 且首参 vt=8 的方法，另显式加入 Load/Save；同 IID、同方法名、同 memid、同 invkind、同参数的跨组件重复记录合并展示，可读全量转储保留全部出现位置。下列清单保留 fName 与其余连接参数的区别，`szDSN/szLOG/szPSW` 不当作文件路径。

**路径或文件名入参清单。** `fName/fname/strFileName/szFName/szNewFName/*FileName` 是文件名或路径形参，`mmdPath` 是 MMD 路径形参；是否要求绝对路径、扩展名、编码转换后的接受范围、MMD 路径具体指向及业务成功均未证实。

| 接口 | IID | 方法 | oVft | 路径参数名 | 其余参数 |
| --- | --- | --- | --- | --- | --- |
| _DEditView | {5A187E04-1FE4-11D3-9C2F-000021DF30C1} | LoadARastFile | 0 | fname:vt=8 | 无参 |
| IMap | {8DF7F063-8CA8-4CD1-977A-339075A4B709} | LoadMapFile | 160 | strFileName:vt=8 | 无参 |
| IMap | {8DF7F063-8CA8-4CD1-977A-339075A4B709} | SaveAsMapFile | 176 | strFileName:vt=8 | 无参 |
| IMapLegend | {94956241-B7B1-4A24-800D-D63EF1C52367} | LoadLegendFile | 184 | szFName:vt=8 | 无参 |
| IMapLegend | {94956241-B7B1-4A24-800D-D63EF1C52367} | SaveAsLegendFile | 200 | szNewFName:vt=8 | 无参 |
| IMapLegend | {94956241-B7B1-4A24-800D-D63EF1C52367} | WriteLegItemsToFile | 240 | pntFileName:vt=8；linFileName:vt=8；regFileName:vt=8 | 无参 |
| IWorkArea | {11257910-7E9C-4B29-8D35-4E2613C732C9} | Load | 208 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IWorkArea | {11257910-7E9C-4B29-8D35-4E2613C732C9} | Save | 216 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IVectWorkArea | {416816AC-53E6-4FE0-9D06-E991A2C00DA0} | Load | 208 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IVectWorkArea | {416816AC-53E6-4FE0-9D06-E991A2C00DA0} | Save | 216 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IVectWorkArea | {416816AC-53E6-4FE0-9D06-E991A2C00DA0} | SetMMDPath | 248 | mmdPath:vt=8 | 无参 |
| ITblArea | {52BC6562-D49A-498C-B946-53EE613F04D6} | Load | 208 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| ITblArea | {52BC6562-D49A-498C-B946-53EE613F04D6} | Save | 216 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| ITblArea | {52BC6562-D49A-498C-B946-53EE613F04D6} | SetMMDPath | 288 | mmdPath:vt=8 | 无参 |
| ITblArea | {52BC6562-D49A-498C-B946-53EE613F04D6} | AppendFile | 536 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IPntArea | {2AE04736-0BD6-43BC-B0EB-F3665C45F970} | Load | 208 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IPntArea | {2AE04736-0BD6-43BC-B0EB-F3665C45F970} | Save | 216 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IPntArea | {2AE04736-0BD6-43BC-B0EB-F3665C45F970} | SetMMDPath | 248 | mmdPath:vt=8 | 无参 |
| IPntArea | {2AE04736-0BD6-43BC-B0EB-F3665C45F970} | AppendFile | 752 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| ILinArea | {1F6C4870-83A1-4097-861D-348DAFDB8BE6} | Load | 208 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| ILinArea | {1F6C4870-83A1-4097-861D-348DAFDB8BE6} | Save | 216 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| ILinArea | {1F6C4870-83A1-4097-861D-348DAFDB8BE6} | SetMMDPath | 248 | mmdPath:vt=8 | 无参 |
| ILinArea | {1F6C4870-83A1-4097-861D-348DAFDB8BE6} | AppendFile | 728 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IRegArea | {C4998416-DAB4-4A86-8FE0-324BC01CA018} | Load | 208 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IRegArea | {C4998416-DAB4-4A86-8FE0-324BC01CA018} | Save | 216 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IRegArea | {C4998416-DAB4-4A86-8FE0-324BC01CA018} | SetMMDPath | 248 | mmdPath:vt=8 | 无参 |
| IRegArea | {C4998416-DAB4-4A86-8FE0-324BC01CA018} | AppendFile | 872 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| INetArea | {284F2B3D-CCA3-4198-A8B1-75313038EEC7} | Load | 208 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| INetArea | {284F2B3D-CCA3-4198-A8B1-75313038EEC7} | Save | 216 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| INetArea | {284F2B3D-CCA3-4198-A8B1-75313038EEC7} | SetMMDPath | 248 | mmdPath:vt=8 | 无参 |
| INetArea | {284F2B3D-CCA3-4198-A8B1-75313038EEC7} | AppendFile | 784 | fName:vt=8 | szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IMapGis | {5B7A6F26-E9C6-4A21-A1C7-432C4081F2DD} | GetFileMapParam | 648 | fName:vt=8 | mpar:vt=26；off0:vt=3 |
| IMapGis | {5B7A6F26-E9C6-4A21-A1C7-432C4081F2DD} | GetFileMapParam1 | 656 | fName:vt=8 | ftype:vt=29；mpar:vt=26；off0:vt=3；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IMapGis | {5B7A6F26-E9C6-4A21-A1C7-432C4081F2DD} | SetFileMapParam | 664 | fName:vt=8 | mpar:vt=26；off0:vt=3 |
| IMapGis | {5B7A6F26-E9C6-4A21-A1C7-432C4081F2DD} | SetFileMapParam1 | 672 | fName:vt=8 | ftype:vt=29；mpar:vt=26；off0:vt=3；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IMapGis | {5B7A6F26-E9C6-4A21-A1C7-432C4081F2DD} | GetFileVersion | 768 | fName:vt=8 | off0:vt=3 |
| IMapGis | {5B7A6F26-E9C6-4A21-A1C7-432C4081F2DD} | GetFileType | 800 | fName:vt=8 | off0:vt=3；ver:vt=26 |
| IMapGis | {5B7A6F26-E9C6-4A21-A1C7-432C4081F2DD} | GetFileRange | 808 | fName:vt=8 | frc:vt=26；off0:vt=3 |
| IMapGis | {5B7A6F26-E9C6-4A21-A1C7-432C4081F2DD} | GetFileRange1 | 816 | fName:vt=8 | ftype:vt=29；frc:vt=26；off0:vt=3；szDSN:vt=8；szLOG:vt=8；szPSW:vt=8 |
| IMapGis | {5B7A6F26-E9C6-4A21-A1C7-432C4081F2DD} | GetFileClass | 824 | fName:vt=8 | off0:vt=3 |
| IMapGis | {5B7A6F26-E9C6-4A21-A1C7-432C4081F2DD} | GetFileLayerPad | 832 | fName:vt=8 | LayerPad:vt=26；off0:vt=3 |
| IMapGis | {5B7A6F26-E9C6-4A21-A1C7-432C4081F2DD} | GetFileAlias | 840 | fName:vt=8 | fAlias:vt=26；off0:vt=3 |

**GetFileName 完整补列。** 下列方法的 r19 原始参数均为 `fName:vt=26,flags=2`，不是输入 `vt=8`。补充来源逐项明确给出 `PTR → BSTR(vt=8)`，即输出文件名的 `BSTR*`；返回 vt 均为 11。没有把输出指针误列为接受路径字符串的输入方法。IWorkArea 与 IVectWorkArea 的原始方法表中没有 AppendFile/GetFileName。

| 接口 | IID | 方法 | oVft | 路径参数名 | 其余参数 |
| --- | --- | --- | --- | --- | --- |
| IPntArea | {2AE04736-0BD6-43BC-B0EB-F3665C45F970} | GetFileName | 760 | fName:vt=26，flags=2（输出 BSTR*，所指 vt=8） | 无 |
| ILinArea | {1F6C4870-83A1-4097-861D-348DAFDB8BE6} | GetFileName | 736 | fName:vt=26，flags=2（输出 BSTR*，所指 vt=8） | 无 |
| IRegArea | {C4998416-DAB4-4A86-8FE0-324BC01CA018} | GetFileName | 880 | fName:vt=26，flags=2（输出 BSTR*，所指 vt=8） | 无 |
| ITblArea | {52BC6562-D49A-498C-B946-53EE613F04D6} | GetFileName | 544 | fName:vt=26，flags=2（输出 BSTR*，所指 vt=8） | 无 |
| INetArea | {284F2B3D-CCA3-4198-A8B1-75313038EEC7} | GetFileName | 792 | fName:vt=26，flags=2（输出 BSTR*，所指 vt=8） | 无 |

**名称匹配但路径语义未证实的全部余项。** 为覆盖所有含 File/Path/Name 且首参 vt=8 的记录，以下照录名称属性、字段名与名称检索项；不把 BSTR 字符串类型本身当成路径证据。

| 接口 | IID | 方法 | oVft | BSTR 参数 | 判定 |
| --- | --- | --- | --- | --- | --- |
| IMap | {8DF7F063-8CA8-4CD1-977A-339075A4B709} | MapName | 96 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| IMap | {8DF7F063-8CA8-4CD1-977A-339075A4B709} | FindLayerByName | 272 | szFName:vt=8；szDSN:vt=8 | 名称定位方法；首参是否必须为文件路径未证实 |
| IMapLegend | {94956241-B7B1-4A24-800D-D63EF1C52367} | MapLegName | 64 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| ILegendItem | {15780DE6-C332-4C63-AAF3-A31CC7D08E8C} | Name | 64 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| IField_Head | {6F7478AA-46F1-48C8-9EFF-8E46DE9B6E41} | fieldname | 64 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| IAsk_Db_Rcd | {6AE055B9-DBE6-48CE-BEBF-5FDEDA633210} | dbfldName | 80 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| IExt_Link_Db_Info | {D3ACAC8D-0555-4352-8C69-4401B5DB701D} | KeyFldName | 80 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| IExt_Link_Db_Info | {D3ACAC8D-0555-4352-8C69-4401B5DB701D} | dbsFName | 96 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| IWorkArea | {11257910-7E9C-4B29-8D35-4E2613C732C9} | Name | 72 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| IVectWorkArea | {416816AC-53E6-4FE0-9D06-E991A2C00DA0} | Name | 72 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| ITblArea | {52BC6562-D49A-498C-B946-53EE613F04D6} | Name | 72 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| IPntArea | {2AE04736-0BD6-43BC-B0EB-F3665C45F970} | Name | 72 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| ILinArea | {1F6C4870-83A1-4097-861D-348DAFDB8BE6} | Name | 72 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| IRegArea | {C4998416-DAB4-4A86-8FE0-324BC01CA018} | Name | 72 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| INetArea | {284F2B3D-CCA3-4198-A8B1-75313038EEC7} | Name | 72 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| IPntLegendItem | {AD50F1DA-02A8-4FF9-824F-1F3D8961EC65} | Name | 64 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| ILinLegendItem | {17CF2E82-8EA0-4926-91BB-9C42FBAC89CC} | Name | 64 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |
| IRegLegendItem | {17314EB5-56C7-43F0-BC3D-9B88C82FF0B3} | Name | 64 | 空名（原文为空）:vt=8 | 名称属性/字段名；文件路径语义未证实 |

核心结论：`IWorkArea::Load(fName,szDSN,szLOG,szPSW)` 与 `IWorkArea::Save(fName,szDSN,szLOG,szPSW)` 的文件路径入口已存在；六个指定接口均有同形态 Load/Save。AppendFile、SetMMDPath、GetFileName 的具体偏移以各接口表为准，不能跨接口套用。`SaveAs(oVft=224,memid=10017)` 无参，不是显式路径参数入口。

### 20.5 IAi 接口（Attach/Detach/ai）与 AttachArea 签名对照

来源：`temp/abi/r19_coclass_impl.json` → `MapGisBasCom1.dll` → `types[index=184,name=IAi]`；IID `{38353229-EC9D-4711-B0DA-7B1287D1C3A4}`，typekind=4。该接口共有 10 条记录，其中前 7 条为 IUnknown/IDispatch 成员，以下为全部 3 个业务成员；全 10 条均在可读转储中。返回 vt 仍取 20.1 的补充来源。

| oVft | memid | 方法 | invkind | 返回 vt | 参数 |
| --- | --- | --- | --- | --- | --- |
| 56 | 0 | ai | 2 | 2 | 无参 |
| 64 | 2 | Attach | 1 | 11 | ai:vt=2；freeAiFlg:vt=2 |
| 72 | 3 | Detach | 1 | 24 | 无参 |

`ai` 的 `invkind=2` 是 PROPERTYGET，补充来源对应 `invkind=propget`；PROPERTYPUT 为 4。此处更正派单表格将 2 写成 PROPERTYPUT 的文字标签，保留原始整数 2。`Attach` 的 `ai:vt=2,flags=1`，`freeAiFlg:vt=2,flags=49`，后者为可选项且记录有默认值标志，默认值本身未证实。

与派单已经确认的 `short __thiscall C60_WorkArea::AttachArea(short)` 对照：两者均含 short 工作区标识输入；IAi 另有可选 short 参数 freeAiFlg，补充来源的业务返回 vt=11，而 C++ 导出返回 short。只能确认输入标识类型相合，不能把二者视为同一调用 ABI；IAi::Attach 内部是否直接转调这个 C++ 导出未证实。

r19 的 implemented_interfaces 明确列出 PntArea/LinArea/RegArea/NetArea/TblArea 同时实现各自业务接口和 IAi。WorkArea 只列 IWorkArea；VectWorkArea 只列 IVectWorkArea。IAi 提供“将已有 short ai 挂接至支持该接口的 Area 对象”的接口入口；没有路径参数，也不创建或证明 ai 有效，不证明挂接成功、所有权释放规则或上下文一致性。

### 20.6 CLSID / TypeLib 注册状态（只读实测）

来源：`temp/abi/r32_registry.txt` 使用 64 位 Python 的 winreg，只以 `KEY_READ | KEY_WOW64_32KEY` 或 `KEY_READ | KEY_WOW64_64KEY` 打开目标键；原始结果为 `temp/abi/r32_registry_result.txt`。实测时间：2026-12-05T20:58:33.534622+08:00。119 个 coclass 在两个注册表视图共检查 238 次，CLSID 键全部不存在，无权限错误；三个 TypeLib 的根键在两种视图均不存在，不能仅凭 CLSID 下没有 TypeLib 子键代替此检查。

#### 关键 9 个 coclass

| coclass | CLSID | HKCR\CLSID 存在 | InprocServer32 路径 | TypeLib 已注册 | 备注 |
| --- | --- | --- | --- | --- | --- |
| WorkArea | {3ECB6564-8DC5-4480-93F2-0FFDFF1132A9} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| VectWorkArea | {F9A4A1F0-0BB2-4678-A229-3E14176648D7} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| PntArea | {815B7C63-500E-4D86-BFFD-35677B9CEC53} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| LinArea | {C18776C2-9AF5-4A6F-88C9-7F96F2E6DDF8} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| RegArea | {6F5430C6-5A6D-4D4C-88C4-CAFFAFF66AF1} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| NetArea | {6E94D263-D368-4B54-B25D-D9284DCFF1B4} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| TblArea | {C398C95F-B378-455C-89F1-8404CA007DF6} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Map | {F2FE2977-230D-48E5-BEEB-D8DBD5C507E2} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisMapCom.dll；只读查询 |
| EditView | {5A187E06-1FE4-11D3-9C2F-000021DF30C1} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | EditView.ocx；只读查询 |

#### 其余 110 个 coclass（完整覆盖 r19 的全部 coclass）

| coclass | CLSID | HKCR\CLSID 存在 | InprocServer32 路径 | TypeLib 已注册 | 备注 |
| --- | --- | --- | --- | --- | --- |
| MapGisCtrl | {84F2544D-8DB0-11D2-B0D6-001088008EA6} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | EditView.ocx；只读查询 |
| D_Dot | {767CBC9D-7E73-46D8-B74F-60B50025F7EC} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| L_Dot | {BA6D28A4-BA52-406E-91DE-58263F12E02A} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| D_3Dot | {8BFBEBC0-9235-40DF-BD3B-A3BBB42F164E} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| L_3Dot | {7F165483-5CEA-4BF8-B20A-F3F62D7FDFCC} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| D_Rect | {AFF21083-4908-47AD-A892-D1BC938390EF} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| D_RectSet | {5AB2B61F-7263-49E3-9562-8F4DCCB2A10C} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| D_DotSet | {48744C31-35FC-47F9-8A7B-978E97C54045} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| L_DotSet | {E1058E9A-0F77-4CAE-930F-95F2EC111473} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| D_3DotSet | {03F583F7-C1E8-4C29-9981-D2833083C6DE} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| L_3DotSet | {080886FC-8538-4CA8-8E82-B93CB6EA2480} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Win_Org | {018B4574-47D6-495B-8EA7-A8E5F03760B6} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Date_Stru | {117FD486-EC39-4CB5-A304-C55CB4474C4E} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Time_Stru | {EFE708BB-B129-4171-B96B-5C176FCC6568} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| TimeStamp_Stru | {E7896085-D793-4F9A-8412-FC4B05FB98C6} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Field_ExtHead | {1245DCFC-0981-4F0E-8648-549046D659C0} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Field_Head | {EA31FFD2-353D-403A-9B8B-7902D0441A13} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Record_Head | {9EFA4B8A-13B0-4AE9-92C2-F7D2359E0B5B} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Field | {FD06B433-B4C8-4330-AC6D-ECC0C4802939} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Record | {174CDE10-A0E6-4EEB-B67C-F2E175B69C52} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| RecordSet | {E3048A6C-D2B0-4F54-A9B7-1E86E6AD4379} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GisEnv | {FF24390D-5332-41ED-A9A3-1B7284E8C45A} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Tran_Par | {82C0FAD5-05CC-4CD1-BC8A-0D8F9390C950} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Map_Para | {86167651-8AE5-4C1D-8910-42421077E919} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Info_Sub | {A6E221D1-14DE-47CE-95EB-E8FAB9E8EC07} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Info_Note | {BD99A7C4-A6B5-4D05-8622-1E70DA0BEAA4} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Info_Cir | {77551E6D-5594-4F70-86CC-A6CFD3DC8CA8} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Info_Arc | {B901B13D-DE23-40D0-94E4-18830D43948E} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Info_Image | {5AEBA1AB-74FB-493E-A92E-5A8697936B21} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Info_Text | {1F937242-D88C-4492-9D6A-9D04BFF7186B} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Info | {01D55128-6611-49AB-972D-0B0E7574E4BC} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Pad_Note | {C178569A-D042-46AE-B0DC-2BB36DA67EC0} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Pad_Sub | {9D21693E-6A10-435F-B835-285AA961237D} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Pad_Cir | {EE232D25-EADE-4831-B75A-FF58FF0E5334} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Pad_Arc | {95786995-B9DC-436D-AD3B-A5D08B2B0B56} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Pad_Image | {153E6883-9BCA-4711-BBBE-B5E2EBC43F0D} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Pad_Text | {31DA730C-345E-4129-B4BC-5475DF360589} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt_Pad | {68C724F3-3432-4BD1-8C22-04C12C06A3BA} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Lin_Info | {72FC1102-D61F-40BD-9332-39D670420F02} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Lin_Pad | {7845B6BA-77F5-4B97-BE73-16BDABCCD6A2} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Lin_Top | {D074199C-95A1-4485-9C7A-7227F09EB70A} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Arc_Alloc_Info | {04610E7F-0F84-42A4-A303-BE5A54FC1917} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Reg_Info | {8865D679-20FD-4BB9-ADBC-79D2E7509D51} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Reg_Pad | {003EEC07-E690-49DF-B0F5-660B0891BCDA} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Net_Info | {03EB9F18-996B-4E2E-901D-72CF59C4A771} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Net_Pad | {90217A55-FBEA-4E3D-AC9E-94B037075908} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Nod_Center_Info | {30DE22DB-0E32-4515-A67C-161E45499281} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Nod_Stop_Info | {C1FE56F3-0302-47A1-812B-1DAC8B90A9B7} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Nod_Barrier_Info | {D2E4E954-DDDC-4143-B4D9-F58270DBA97D} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Pnt | {38C012B6-9A84-4B8A-AA0F-FFC28D57AB4A} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| PntSet | {37AB16B6-87D7-4977-BEE9-731FD60582B0} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Lin | {45906B52-B32B-410F-94CE-F2926047A60B} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| LinSet | {695C42B7-976F-4A21-8DF4-62C733C74CA1} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Lin3D | {3E358455-FE81-47D0-98FE-05A5F1BB9212} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Lin3DSet | {B2DF439B-8697-4EFA-A845-1700E7C73886} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Reg | {FC19F4FC-08B5-4568-9764-01BBC48EA67C} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| RegSet | {DC7631C5-2A68-4E83-97D1-313F356D0FFE} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Net | {69825A44-D14F-464A-B444-CB7ABD52E8C1} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| NetSet | {4D68AB4B-1334-47EC-8935-00BC41ED9F36} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Path | {1394AB7F-C0F4-4472-A8EC-C397AEEDF23D} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| PathSet | {0706E34A-8493-4DD0-97C9-6D3402A94A31} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GeoPnt | {4C59D9FF-C3E3-4DFB-AE34-7EEC97090345} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GeoPntSet | {6E50D585-2F12-42FE-B688-DD890A358B58} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GeoLin | {32EC79CA-F7B5-4AAF-A900-235D22585A9C} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GeoLinSet | {4EFBD77A-AC2D-4580-A7C7-CEBCA6EEA601} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GeoLin3D | {F8CB6CE8-B439-485E-A590-1AF0027C491A} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GeoLin3DSet | {1621CDB5-EB91-457A-96F5-11477760BD98} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GeoReg | {E9C62A80-92FE-4FC2-8CF6-9759CDB5D0EB} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GeoRegSet | {20CA9848-A724-4E57-9F3C-BC57C3C8AE7E} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GeoNet | {A42AB2EF-272A-48B7-B4F6-DAF5B4F965B6} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GeoNetSet | {844C1AFE-96DE-4923-8AF3-8DCEAC6CC896} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GeoPath | {60C87919-F27D-4F18-A17C-5F97F36526A0} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| GeoPathSet | {65664812-B40C-4E7C-A766-0707772F8C9A} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| LayerOnOffPad | {44335D3C-DA27-4A69-9C12-570EDE533874} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| LayerPad | {69F0D4A3-39BA-46A6-A8D5-0628796B03C8} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| IDList | {79F124E7-8354-4294-AC76-2F0EF13710A8} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| LONGList | {C361C9BE-F1D0-40CA-B68E-96295D62F8F7} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| RepFldFlag | {31E9AB5C-1F41-41C0-AB21-531C20ED8799} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Tic_Dot | {AB3AC98C-39BA-4D1D-997A-0BFE5F3278D3} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Tic_DotSet | {04A4BFE5-3378-4EDB-8EF6-3E56D5E48877} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Ask_Db_Rcd | {769C86FD-C00D-493B-8CA8-CF9EFF14DFE4} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Ext_Link_Db_Info | {B37B957F-316C-488E-A34C-9418EF2C3EA2} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Rad | {641FDA0C-BF9E-46A4-8433-9CCE566978C3} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| RadSet | {6CF2D626-1F7C-4322-A431-E0432B835983} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| ExtDbTool | {93906582-AC9F-4D40-A72E-5273A8DAA6A0} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| layer | {623742B8-CDDB-4157-B450-2E869B6D9C7D} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| PntAtt | {A62F760D-ACD6-4F78-B06E-1E7D76422DE7} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| LinAtt | {D5AFBC34-7F35-4E93-8248-E90B256E664A} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| RegAtt | {6C25E54E-B8A6-4608-A8C9-D1143DA88C81} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| NodAtt | {BA756261-30D2-4AAD-9249-311DF86E93C8} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| NetAtt | {F0766021-547D-4DEA-9FF2-2C6782CF35DD} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| NodData | {590746A7-B8C2-4F9B-BF6F-A8DFE7B533BE} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| LinData | {3070E632-5A63-45F6-A3F6-7EF3945409D1} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| PathData | {40E684E8-03A9-411E-A8BA-F3884DC434EA} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| ExpObj | {FB8F3C03-C0E5-4EB0-A8C1-0A2E70D44536} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Query | {AB059D37-81C4-4FB2-9EDB-F6C216F08330} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| MapGis | {8CFA9957-4A0F-4986-8B8F-0E46CFF871FE} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| Analysis | {9F9D6574-EFB8-4470-9E6E-E33EBDBF3E50} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| TraceDEM | {62D06D3C-711B-4140-A9BA-B75D1D548ED5} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisBasCom1.dll；只读查询 |
| MapLayout | {BEBC6176-B318-4EB1-B1D4-B847B5C56E69} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisMapCom.dll；只读查询 |
| MapSurround | {8479628E-F577-4C17-94B6-90DA3109CD49} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisMapCom.dll；只读查询 |
| MapScaleBar | {F4C8C2D2-0E15-4A92-B18B-CBB0192724AC} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisMapCom.dll；只读查询 |
| MapScaleText | {F473FECC-B607-43C7-A4D6-70B3D11E0EC6} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisMapCom.dll；只读查询 |
| MapLegend | {E823F1D0-8E0B-420B-B175-03A6D10D97FE} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisMapCom.dll；只读查询 |
| LegendItem | {65D93E7E-491B-4188-A344-E8C1D52123B5} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisMapCom.dll；只读查询 |
| MapNorthArrow | {8BC12BA4-9579-4B33-A511-13249842BB5C} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisMapCom.dll；只读查询 |
| PntLegendItem | {EFD4D2DA-D622-4DCA-9A44-82547C00F3DF} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisMapCom.dll；只读查询 |
| LinLegendItem | {DA882A9A-4E75-46F2-99AE-1EA446E67399} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisMapCom.dll；只读查询 |
| RegLegendItem | {50568263-8235-49A0-8B91-A15DA11917D1} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisMapCom.dll；只读查询 |
| MapPrintParam | {250FBB0A-CD9F-49AE-B39F-519377C49EC4} | 否（32/64 位） | 不存在（32/64 位） | 否（所属 TypeLib，32/64 位） | MapGisMapCom.dll；只读查询 |

#### TypeLib 根键及 IWorkArea Interface 键

| 组件 | HKCR\TypeLib GUID | 32 位视图 | 64 位视图 | 版本及服务器路径 |
| --- | --- | --- | --- | --- |
| EditView.ocx | {5A187E03-1FE4-11D3-9C2F-000021DF30C1} | 不存在 | 不存在 | 根键不存在，无注册版本/路径 |
| MapGisBasCom1.dll | {82E60E0D-D83A-44D1-9971-D96DCB1781BC} | 不存在 | 不存在 | 根键不存在，无注册版本/路径 |
| MapGisMapCom.dll | {A060DC63-A02B-476A-8D94-089205E445F5} | 不存在 | 不存在 | 根键不存在，无注册版本/路径 |

IWorkArea 的 `HKCR\Interface\{11257910-7E9C-4B29-8D35-4E2613C732C9}` 在 32 位与 64 位视图均不存在，原始两次读取均无错误。注册表现状与组件文件仍在磁盘上是不同事实；当前没有任何 InprocServer32 注册路径可声称指向 MapGisBasCom1.dll。

### 20.7 对 P1 的可执行结论（COM 路线可行性）

1. **路径入口已证实。** IWorkArea Load/Save 的 BSTR 参数、返回 vt=11 及同名 Area 成员已由既有类型信息实读确认。Load 的 memid=10015、Save 的 memid=10016；r19 oVft 分别为 208/216。`Load(path)` 是首参简写，完整声明还包括三个带 optional 标志的 BSTR 参数 szDSN、szLOG、szPSW；它们的默认值和业务成功未证实。
2. **本机注册激活路线不具备条件。** WorkArea CLSID、所属 TypeLib 和 IWorkArea Interface 在 32/64 位注册表视图均未注册，InprocServer32 不存在。因此本机不能依据注册状态把 `CoCreateInstance(WorkArea) → QI(IWorkArea) → Load(path)` 宣告为可行，实际激活与加载结果未证实；本轮没有执行该序列。
3. **免注册与既有 vm 结果。** 按派单给定的既有实测结论，明确记录：“需免注册激活（DllGetClassObject），且 vm 已实测 `WorkArea` 的 `type_flags=0` 不可创建”。补充来源 `docs/research/r2-local-evidence/comtypes-typelib-crosscheck.json` 的 `MapGisBasCom1.dll/types[type_index=176,name=WorkArea]` 可静态复核 type_flags=0。这里的 vm 不可创建结论来自派单，原始 vm 调用日志及失败 HRESULT 本轮未证实；type_flags=0 本身仅是类型标志，不能独立代替类工厂创建失败的运行证据。免注册序列为 `DllGetClassObject(CLSID_WorkArea,IID_IClassFactory) → IClassFactory::CreateInstance(NULL,IID_IWorkArea) → IWorkArea::Load(path,szDSN,szLOG,szPSW)`；序列中的工厂获取、对象创建与文件加载均未在本轮执行，不能因存在 Load 就认定整条 COM 路线已打通。
4. **IAi 挂接结论。** `QI(IAi) → Attach(short ai, short freeAiFlg)` 是 PntArea/LinArea/RegArea/NetArea/TblArea 接收已有 short 工作区标识的明确接口入口，因此接口层面已找到挂接方法。它不能单独解决对象不可创建、有效 ai 的取得或释放语义问题；WorkArea/VectWorkArea 未列出 IAi，不能直接套用。实际挂接成功与对 P1 原生工作区的互操作仍未证实。
5. **既有 ABI 参数形态保持。** 采用第 19 章和本轮派单的既定结果：`AutoLinkLine(id,this,dbl_lo,dbl_hi,0,0)` 中 id 为 word，两个槽合成一个 double；`_TopoCheck(id,errbuf_58000)`；`_OpenArea` 为三个 short 参数。COM 方法的存在没有改变这些原生函数的参数契约，也没有提供本轮真机调用证据。

