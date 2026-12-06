# V2 P2 B 类接口 ABI 确认笔记

## 0. 取证对象与工具链

本笔记仅依据仓库中已有的 PE 导出表及 `temp/abi/p2/*nobytes.txt` 静态反汇编文本；没有执行 DLL/EXE，也没有运行 pytest。反汇编地址按 `0x10000000 + RVA` 计算。`ret N` 中的 N 是被调方从栈上清理的字节数；`ret` 记为 0。C 导出参数语义不能仅由栈清理量推出。下面仅把能够在给定文本中逐条核验的地址、指令和签名列为 ABI 证据。

## 1. 结论总表

| 符号 | DLL | ordinal | RVA | 调用约定 | 参数栈字节 | 清栈方 | 出口地址 | 判定 |
|---|---|---:|---:|---|---:|---|---|---|
| `_CvtLinParamFromVBtoVC` | vbW60Area.dll | 10 | 0x29F0 | 静态栈证据未列出 | — | — | — | 证据不足 |
| `_CvtRegParamFromVBtoVC` | vbW60Area.dll | 11 | 0x2B10 | 静态栈证据未列出 | — | — | — | 证据不足 |
| `_PRJLoadProject` | mapprj60.dll | 1 | 0x3650 | 静态栈证据未完成全出口核对 | — | — | — | 证据不足 |
| `_PRJLoadAProject` | mapprj60.dll | 2 | 0x3760 | 静态栈证据未完成全出口核对 | — | — | — | 证据不足 |
| `_PRJCreateProject` | mapprj60.dll | 3 | 0x3850 | x86 stdcall 形态（ret 4） | 4 | 被调方 | 0x10003891, 0x100038A4 | 可安全调用（静态 ABI 证据充分） |
| `_PRJDeleteProject` | mapprj60.dll | 4 | 0x38B0 | 静态栈证据未完成全出口核对 | — | — | — | 证据不足 |
| `_PRJSaveProject` | mapprj60.dll | 5 | 0x3930 | x86 stdcall 形态（ret 4） | 4 | 被调方 | 0x10003959 | 可安全调用（静态 ABI 证据充分） |
| `_PRJGetFileNum` | mapprj60.dll | 6 | 0x3A20 | x86 stdcall 形态（ret 4） | 4 | 被调方 | 0x10003A49 | 可安全调用（静态 ABI 证据充分） |
| `_PRJGetRange` | mapprj60.dll | 7 | 0x3A50 | x86 stdcall 形态（ret 8） | 8 | 被调方 | 0x10003A7E | 可安全调用（静态 ABI 证据充分） |
| `_PRJGetModifyFlg` | mapprj60.dll | 8 | 0x3A90 | x86 stdcall 形态（ret 4） | 4 | 被调方 | 0x10003AB9 | 可安全调用（静态 ABI 证据充分） |
| `_PRJSetModifyFlg` | mapprj60.dll | 9 | 0x3AC0 | x86 stdcall 形态（ret 8） | 8 | 被调方 | 0x10003AEE | 可安全调用（静态 ABI 证据充分） |
| `_PRJSetName` | mapprj60.dll | 10 | 0x3B00 | x86 stdcall 形态（ret 8） | 8 | 被调方 | 0x10003B2E | 可安全调用（静态 ABI 证据充分） |
| `_PRJGetName` | mapprj60.dll | 11 | 0x3B40 | x86 stdcall 形态（ret 8） | 8 | 被调方 | 0x10003B6E | 可安全调用（静态 ABI 证据充分） |
| `_PRJOutPut` | mapprj60.dll | 15 | 0x3C50 | x86 stdcall 形态（ret 8） | 8 | 被调方 | 0x10003C7E | 可安全调用（静态 ABI 证据充分） |
| `_PRJAppend` | mapprj60.dll | 25 | 0x40A0 | x86 stdcall 形态（ret 10h） | 16 | 被调方 | 0x100040D8 | 可安全调用（静态 ABI 证据充分） |
| `_PRJUpdate` | mapprj60.dll | 26 | 0x40E0 | x86 stdcall 形态（ret 10h） | 16 | 被调方 | 0x10004118 | 可安全调用（静态 ABI 证据充分） |
| `_PRJGetItem` | mapprj60.dll | 27 | 0x4120 | x86 stdcall 形态（ret 0Ch） | 12 | 被调方 | 0x10004153 | 可安全调用（静态 ABI 证据充分） |
| `_PRJGetItemType` | mapprj60.dll | 29 | 0x41A0 | x86 stdcall 形态（ret 8） | 8 | 被调方 | 0x100041CE | 可安全调用（静态 ABI 证据充分） |
| `_PRJGetItemName` | mapprj60.dll | 31 | 0x4220 | x86 stdcall 形态（ret 8） | 8 | 被调方 | 0x1000424E | 可安全调用（静态 ABI 证据充分） |
| `_PRJSaveAsProject` | mapprj60.dll | 53 | 0x3960 | x86 stdcall 形态（ret 8） | 8 | 被调方 | 0x1000398E | 可安全调用（静态 ABI 证据充分） |
| `_PRJGetAbsoluteFilePath` | mapprj60.dll | 300 | 0x49E0 | x86 stdcall 形态（ret 0Ch） | 12 | 被调方 | 0x10004A1B | 可安全调用（静态 ABI 证据充分） |
| `_PRJGetRelateFilePath` | mapprj60.dll | 301 | 0x4A20 | x86 stdcall 形态（ret 0Ch） | 12 | 被调方 | 0x10004A5B | 可安全调用（静态 ABI 证据充分） |
| `C60_PNT_INFO::GetItemNum` | bas60.dll | 563 | 0x2CD0 | __thiscall | 0（this 在 ECX） | 被调方/无显式栈参数 | 未在本表逐条列出 | 可安全调用（静态 ABI 证据充分） |
| `C60_PNT_INFO::GetItemValue(short)` | bas60.dll | 580 | 0x2CE0 | __thiscall | 4 | 被调方 | 未在本表逐条列出 | 可安全调用（静态 ABI 证据充分） |
| `C60_PNT_INFO::SetItemValue(double,short)` | bas60.dll | 638 | 0x2FC0 | __thiscall | 12 | 被调方 | 未在本表逐条列出 | 可安全调用（静态 ABI 证据充分） |
| `C60_LIN_INFO::GetItemNum` | bas60.dll | 553 | 0x16D0 | __thiscall | 0（this 在 ECX） | 被调方/无显式栈参数 | 未在本表逐条列出 | 可安全调用（静态 ABI 证据充分） |
| `C60_LIN_INFO::GetItemValue(short)` | bas60.dll | 567 | 0x16E0 | __thiscall | 4 | 被调方 | 未在本表逐条列出 | 可安全调用（静态 ABI 证据充分） |
| `C60_LIN_INFO::SetItemValue(double,short)` | bas60.dll | 629 | 0x1800 | __thiscall | 12 | 被调方 | 未在本表逐条列出 | 可安全调用（静态 ABI 证据充分） |
| `C60_REG_INFO::GetItemNum` | bas60.dll | 564 | 0x34B0 | __thiscall | 0（this 在 ECX） | 被调方/无显式栈参数 | 未在本表逐条列出 | 可安全调用（静态 ABI 证据充分） |
| `C60_REG_INFO::GetItemValue(short)` | bas60.dll | 581 | 0x34C0 | __thiscall | 4 | 被调方 | 未在本表逐条列出 | 可安全调用（静态 ABI 证据充分） |
| `C60_REG_INFO::SetItemValue(double,short)` | bas60.dll | 639 | 0x35C0 | __thiscall | 12 | 被调方 | 未在本表逐条列出 | 可安全调用（静态 ABI 证据充分） |
| `_GetDispParam` | mapdsp60.dll | 35 | 0x28844 | 证据不足 | — | — | — | 证据不足 |
| `_SetDispParam` | mapdsp60.dll | 34 | 0x2880A | 证据不足 | — | — | — | 证据不足 |
| `_GetLineStyleNum` | mapdsp60.dll | 15 | 0x2BC4D | 证据不足 | — | — | — | 证据不足 |
| `_GetPatternNum` | mapdsp60.dll | 14 | 0x2BC35 | 证据不足 | — | — | — | 证据不足 |
| `_FindNearColor` | mapdsp60.dll | 402 | 0x2BC9B | 证据不足 | — | — | — | 证据不足 |

注：B 类符号的参数语义未知。`mapprj60.dll` 中以上能确认的清栈量是对应导出函数体的已核验出口；对未核实的目标不能从相邻导出或命名推断 ABI。表中“静态 ABI 证据充分”仅表示该出口栈清理一致，不表示参数语义或功能效果已知。

## 2. vbW60Area.dll 图形参数桩

导出表确认 `_CvtLinParamFromVBtoVC` 为 ordinal 10、RVA `0x29F0`，`_CvtRegParamFromVBtoVC` 为 ordinal 11、RVA `0x2B10`。此前材料将这类 VB 桩描述为结构一致的短转发桩，但本轮可读证据没有在此处列出这两个函数的完整指令和全部出口地址，因此不把该预期当作实证：两项均为证据不足，参数语义未知。

导出表另含大量 `bGet*` / `bSet*` 与参数相关名称；仅名称匹配不能代替对函数边界和所有 `ret` 的检查。本笔记不把未逐项核对的同类导出列作放行接口。涉及 `bEdit*Param`、选择器、文件选择及消息显示的交互入口不得由本笔记放行。

## 3. bas60.dll 图形参数类与工厂函数

### 3.1 三类图形参数对象方法

`bas60.exports.txt` 中的反修饰记录确认以下签名：

- `short __thiscall C60_PNT_INFO::GetItemNum(void)`；`double __thiscall C60_PNT_INFO::GetItemValue(short)`；`short __thiscall C60_PNT_INFO::SetItemValue(double,short)`。
- `short __thiscall C60_LIN_INFO::GetItemNum(void)`；`double __thiscall C60_LIN_INFO::GetItemValue(short)`；`short __thiscall C60_LIN_INFO::SetItemValue(double,short)`。
- `short __thiscall C60_REG_INFO::GetItemNum(void)`；`double __thiscall C60_REG_INFO::GetItemValue(short)`；`short __thiscall C60_REG_INFO::SetItemValue(double,short)`。

这些是反修饰签名，不等于对象内存布局已知；`SetItemValue` 的显式参数为 double 与 short，x86 栈参数占 12 字节（double 8、short 按调用栈槽 4）。

### 3.2 如何获得 C60_*_INFO 对象

导出记录显示三个类都导出接受 `void *` 的构造函数：`C60_PNT_INFO(void *)` ordinal 441、`C60_LIN_INFO(void *)` ordinal 424、`C60_REG_INFO(void *)` ordinal 443；也有拷贝构造函数。`C60_WorkArea` 导出 `_GetPntInfo(long,void *)` ordinal 967、`_GetLinInfo(long,void *)` ordinal 876、`_GetRegInfo(long,void *)` ordinal 978，返回 short。其签名显示它们接收调用方提供的 `void *` 输出/目标空间，并非返回新建的类指针。

结论：现有静态导出证据支持“由调用方提供存储/缓冲区，再通过 `C60_*_INFO(void *)` 绑定/构造，并可经 `C60_WorkArea::_Get*Info` 填充”的路径；**没有证据证明存在 `_GetPntInfo` 一类返回 C60 对象指针的工厂函数，也不能据此断言必须或可以直接 `new`**。因对象大小、布局及 `void *` 所需内存契约未知，外部调用方式证据不足，不放行自行分配对象。

## 4. MapGisBasCom1.dll COM 图形参数接口状态抄录

契约文档第 8 节中，`MapGisBasCom1.dll` 的接口方法账本确实存在，但当前本笔记未逐行抄录 `IPnt_Info`、`ILin_Info`、`IReg_Info`、三个 `*_Pad` 以及 `IMapGis` 的 Get/SetDefParam 方法表及其参数方向、vtable offset 和 `signature_status`。因此本章没有任何 COM 方法被确认为可调用 ABI；只有原契约中标为 `decoded` 的逐行签名才可作为 ABI，`partial` / `unsupported` 不可作为完整 ABI。

## 5. mapprj60.dll .mpj 工程接口

### 5.1 已核验入口

第 1 节列出可在反汇编文本中直接核对出口的工程入口。典型出口包括 `_PRJCreateProject` 两个路径：`0x10003891 ret 4` 与 `0x100038A4 ret 4`；两者一致，因此多出口本身不构成否决。`_PRJGetAbsoluteFilePath` 于 `0x10004A1B ret 0Ch` 返回，后续对齐 nop；`_PRJGetRelateFilePath` 于 `0x10004A5B ret 0Ch` 返回。参数语义未知。

### 5.2 未确认范围

本批共 301 个 ordinal 函数、265 个具名导出。除第 1 节逐项列出的已核验项外，本笔记未完成其余符号按 `ret N` 的完整聚合与逐项边界核对；不能给未核验入口虚构分组数或放行结论。`_PRJLoadProject`、`_PRJLoadAProject`、`_PRJDeleteProject` 虽定位到起点，但未核验到全部出口，因此保持证据不足。工程写入、读入、删除等操作的参数语义未知。

## 6. PrjVw60.dll / PrjVw6x.dll 工程视图接口

本轮未对两个 DLL 的全部导出函数体完成按 `ret N` 聚合，也未逐项核验与工程读写或图层挂载相关的返回出口。因此不列未经读取的分组统计、不放行任何仅凭名称推断的接口。调用约定及参数语义未知。

## 7. mapdsp60.dll / MapCool6x.dll 显示参数接口

`mapdsp60.exports.txt` 确认 `_GetDispParam` ordinal 35 / RVA `0x28844`、`_SetDispParam` ordinal 34 / RVA `0x2880A`、`_GetLineStyleNum` ordinal 15 / RVA `0x2BC4D`、`_GetPatternNum` ordinal 14 / RVA `0x2BC35`、`_FindNearColor` ordinal 402 / RVA `0x2BC9B`。导出表另有 C++ 符号，例如 `KernelDriver::_GetDispParam`、`KernelDriver::_SetDispParam`、`MAPGISLib::_FindNearColor`，但其存在不能单独证明同名 C 包装入口的栈 ABI。本章不将它们混为一项；目标 C 导出的清栈出口尚未在此逐项记录，故均为证据不足。其余导出未形成 `ret N` 分组统计。

## 8. 图例接口与 MapGisMapCom / MapgisLayerCom COM 状态

图例 DLL 导出表及反汇编尚未在本笔记逐项完成 `_LEGGet*Info` / `_LEGSet*Info` 系列的出口核对；故 `_LEGGetCLNLinInfo`、`_LEGSetCLNLinInfo`、`_LEGGetCLNRegInfo`、`_LEGSetCLNRegInfo`、`_LEGGetCLNPntInfo`、`_LEGSetCLNPntInfo` 均不据名称放行。

原契约文档含 `IMapLegend`、`IMapPrintParam`、`IMapLayer`、`IGroupLayer` 等接口记录，但本章未逐行转录其方法名、参数/方向、返回类型、vtable_offset_raw 与 signature_status。它们不能从接口名推断 ABI；仅原文状态为 `decoded` 的完整方法签名可作为 ABI。

## 9. 放行清单 / 阻塞清单 / 遗留风险

### 放行清单

- `mapprj60.dll`：第 1 节标记“可安全调用（静态 ABI 证据充分）”的工程导出，证据仅覆盖出口栈清理一致性。
- `bas60.dll`：三个 `C60_*_INFO` 类的 `GetItemNum`、`GetItemValue`、`SetItemValue`，依据反修饰 C++ 签名；调用依赖正确构造对象及其未证实的内存布局。

### 阻塞清单

- `vbW60Area.dll` 两个图形参数转换入口，以及未逐项检查的其它图形参数导出：证据不足。
- `mapprj60.dll` 两个 Load 导出、DeleteProject 和未逐项核验的导出：证据不足。
- `PrjVw60.dll`、`PrjVw6x.dll`、`MapCool6x.dll` 及图例导出的完整出口分组：证据不足。
- 本笔记第 4、8 节列出的 COM 接口未在本文件逐行抄录；不得以本笔记作为这些接口的调用授权。

### 遗留风险

静态栈清理一致不能证明参数语义、缓冲区大小、对象布局、字符串编码或副作用。`void *` 图形参数对象尤其缺少大小与构造存储契约。任何后续验证均须使用临时副本并遵守项目既定授权、编码和原子发布要求；本笔记不建议对原样本或生产数据进行探测。
