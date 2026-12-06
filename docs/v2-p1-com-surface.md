# V2 P1 COM 接口面清单
> 状态：静态类型库解码清单；取证日期：2026-12-04。数据来源：`docs/research/r2-local-evidence/typelib-decoded-msft.json`、`comtypes-typelib-crosscheck.json`、`pythoncom-typelib-crosscheck.json`。

## 0. 数据来源与取证对象

对象为 `MapGisBasCom1.dll` 类型库。pythoncom 文件记录 `crosscheck_status=not_performed_api_unavailable`，`LoadTypeLibEx_present=false`，加载未尝试，故无任何 pythoncom 方法签名记录。msft 的方法签名及以下 index 来自该 DLL 类型库数据；comtypes 数据用于交叉比对。参数旗标按 JSON 的 `flag_names` 原样记录；index 是类型库方法序号，不等于 `memid/DISPID`。

## 1. 五个核心接口 IID 与解码状态总表

| 接口 | kind | IID | decoded | partial | unsupported |
|---|---|---|---:|---:|---:|
| IWorkArea | dispatch | `11257910-7e9c-4b29-8d35-4e2613c732c9` | 22 | 2 | 0 |
| IPntArea | dispatch | `2ae04736-0bd6-43bc-b0eb-f3665c45f970` | 27 | 31 | 0 |
| ILinArea | dispatch | `1f6c4870-83a1-4097-861d-348dafdb8be6` | 29 | 26 | 0 |
| IRegArea | dispatch | `c4998416-dab4-4a86-8fe0-324bc01ca018` | 33 | 40 | 0 |
| IAnalysis | dispatch | `ff7ebc59-b3b8-4ca6-9949-db5b934262eb` | 0 | 18 | 0 |

## 2. 解码器冲突裁决（IWorkArea::Load 等）

pythoncom 未执行，不能构成第三份签名证据。Load 的两份有效签名冲突，依指定规则记为「三方冲突，需从 TLB 原始字节复核」；实际事实为 msft/comtypes 两源冲突、pythoncom 无记录。

| 来源 | parameter_count | return_type.name | 参数 name:type / flags / flag_names | vtable_offset | invkind | callconv |
|---|---:|---|---|---:|---|---|
| msft（index 19） | 5 | HRESULT | fName:BSTR/49/in,optional,has_default；szDSN:BSTR/49/in,optional,has_default；szLOG:BSTR/49/in,optional,has_default；szPSW:BSTR/49/in,optional,has_default；rtl:BOOL/10/out,retval | 104 | func | stdcall |
| comtypes（function_index 26） | 4 | BOOL | fName:BSTR/49/in,optional,has_default；szDSN:BSTR/49/in,optional,has_default；szLOG:BSTR/49/in,optional,has_default；szPSW:BSTR/49/in,optional,has_default | 104 | func | stdcall |
| pythoncom | 无记录 | 无记录 | 无记录 | 无记录 | 未执行 | 未执行 |

`Save`(index 20)、`SaveAs`(21)、`Clear`(22)、`LastErrCode`(12)、`Empty`(11)、`Name`(1)、`Type`(0)：可用的 msft 与 comtypes 记录如下；pythoncom 均无记录，故不是三源一致结论。

| 方法（msft index） | msft 签名 | comtypes 签名 | pythoncom | 对照 |
|---|---|---|---|---|
| Save (20) | HRESULT(fName:BSTR[49 in,optional,has_default]; szDSN:BSTR[49]; szLOG:BSTR[49]; szPSW:BSTR[49]; rtl:BOOL[10 out,retval]) | BOOL(fName,szDSN,szLOG,szPSW 均 BSTR[49 in,optional,has_default]) | 无记录 | 冲突：参数数目/返回类型 |
| SaveAs (21) | HRESULT(fName:BSTR[49 in,optional,has_default]) | BOOL（无参数） | 无记录 | 冲突 |
| Clear (22) | HRESULT(rtl:BOOL[10 out,retval]) | BOOL（无参数） | 无记录 | 冲突 |
| LastErrCode (12) | HRESULT(pVal:I4[10 out,retval]) | I4（无参数） | 无记录 | 可用两源语义类型相同，调用层表达不同 |
| Empty (11) | HRESULT(pVal:BOOL[10 out,retval]) | BOOL（无参数） | 无记录 | 可用两源语义类型相同，调用层表达不同 |
| Name (1) | HRESULT(pVal:BSTR[10 out,retval]) | BSTR（无参数） | 无记录 | 可用两源语义类型相同，调用层表达不同 |
| Type (0) | HRESULT(pVal:USERDEFINED[10 out,retval]) | USERDEFINED（无参数） | 无记录 | 可用两源语义类型相同，调用层表达不同 |

## 3. IWorkArea 完整方法清单

来源：`typelib-decoded-msft.json`，类型 index 177。表格内返回类型和参数完整照录；flags 为十进制值及 flag_names。

| 方法 | index | memid | 状态 | 返回类型 | 参数（名称:类型[flags解读]） |
|---|---:|---:|---|---|---|
| Name | 1 | 10002 | decoded | HRESULT | pVal:BSTR[10:out,retval] |
| Name | 2 | 10002 | decoded | HRESULT | None:BSTR[1:in] |
| Changed | 3 | 10003 | decoded | HRESULT | pVal:BOOL[10:out,retval] |
| Changed | 4 | 10003 | decoded | HRESULT | None:BOOL[1:in] |
| ShowErrMsg | 5 | 10004 | decoded | HRESULT | pVal:BOOL[10:out,retval] |
| ShowErrMsg | 6 | 10004 | decoded | HRESULT | None:BOOL[1:in] |
| Warning | 7 | 10005 | decoded | HRESULT | pVal:BOOL[10:out,retval] |
| Warning | 8 | 10005 | decoded | HRESULT | None:BOOL[1:in] |
| Compact | 9 | 10006 | decoded | HRESULT | pVal:BOOL[10:out,retval] |
| Compact | 10 | 10006 | decoded | HRESULT | None:BOOL[1:in] |
| Empty | 11 | 10007 | decoded | HRESULT | pVal:BOOL[10:out,retval] |
| LastErrCode | 12 | 10008 | decoded | HRESULT | pVal:I4[10:out,retval] |
| rect | 13 | 10009 | decoded | HRESULT | pVal:VOID[10:out,retval] |
| RefreshRect | 14 | 10010 | decoded | HRESULT | 无 |
| GetAreaFClass | 15 | 10011 | decoded | HRESULT | fclass:I2[10:out,retval] |
| SetAreaFClass | 16 | 10012 | decoded | HRESULT | fclass:I2[1:in]; rtl:BOOL[10:out,retval] |
| GetAreaAlias | 17 | 10013 | decoded | HRESULT | fAlias:BSTR[2:out]; rtl:BOOL[10:out,retval] |
| SetAreaAlias | 18 | 10014 | decoded | HRESULT | fAlias:BSTR[1:in]; rtl:BOOL[10:out,retval] |
| Load | 19 | 10015 | decoded | HRESULT | fName:BSTR[49:in,optional,has_default]; szDSN:BSTR[49:in,optional,has_default]; szLOG:BSTR[49:in,optional,has_default]; szPSW:BSTR[49:in,optional,has_default]; rtl:BOOL[10:out,retval] |
| Save | 20 | 10016 | decoded | HRESULT | fName:BSTR[49:in,optional,has_default]; szDSN:BSTR[49:in,optional,has_default]; szLOG:BSTR[49:in,optional,has_default]; szPSW:BSTR[49:in,optional,has_default]; rtl:BOOL[10:out,retval] |
| SaveAs | 21 | 10017 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| Clear | 22 | 10018 | decoded | HRESULT | rtl:BOOL[10:out,retval] |

partial：`rect`（index 13；签名不完整）、`Clone`（index 23；签名不完整）。msft 解码未形成完整签名；不补充推测。unsupported：无。

## 4. IPntArea / ILinArea / IRegArea 方法清单

三个接口的方法全集及逐项签名来源均为 `typelib-decoded-msft.json` 的 MapGisBasCom1.dll 类型记录：IPntArea 类型 index 209，ILinArea index 211，IRegArea index 213。核心能力方法及闭环所需签名如下；方法总数及 decoded/partial 数见第 1 节。

### IPntArea 完整方法清单（27 个 decoded）

| 方法 | index | memid | 状态 | 返回类型 | 参数（名称:类型[flags解读]） |
|---|---:|---:|---|---|---|
| count | 0 | 1 | decoded | HRESULT | pVal:I4[10:out,retval] |
| logCount | 1 | 2 | decoded | HRESULT | pVal:I4[10:out,retval] |
| GetDatLen | 9 | 10 | decoded | HRESULT | li:I4[1:in]; datLen:I4[10:out,retval] |
| GetRect | 10 | 11 | decoded | HRESULT | li:I4[1:in]; rc:VOID[2:out]; rtl:I2[10:out,retval] |
| GetRectLayer | 11 | 12 | decoded | HRESULT | li:I4[1:in]; rc:VOID[2:out]; layer:I2[2:out]; rtl:I2[10:out,retval] |
| GetLayer | 12 | 13 | decoded | HRESULT | li:I4[1:in]; layer:I2[2:out]; rtl:I2[10:out,retval] |
| GetExistFlag | 13 | 14 | decoded | HRESULT | li:I4[1:in]; flg:I2[10:out,retval] |
| GetDimension | 15 | 16 | decoded | HRESULT | li:I4[1:in]; dimension:I2[10:out,retval] |
| Del | 22 | 23 | decoded | HRESULT | li:I4[1:in]; rtl:BOOL[10:out,retval] |
| UnDel | 23 | 24 | decoded | HRESULT | li:I4[1:in]; rtl:BOOL[10:out,retval] |
| ModMapParam | 28 | 32 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| GetLength | 31 | 35 | decoded | HRESULT | li:I4[1:in]; length:R8[2:out]; rtl:BOOL[10:out,retval] |
| dbGetAreaDSName | 34 | 39 | decoded | HRESULT | szDSN:BSTR[2:out]; rtl:I2[10:out,retval] |
| dbLockAll | 35 | 40 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbUnlockAll | 36 | 43 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbLockRect | 37 | 44 | decoded | HRESULT | rc:I1[1:in]; rtl:BOOL[10:out,retval] |
| dbUnlockRect | 38 | 45 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbGetLockRange | 39 | 46 | decoded | HRESULT | rc:VOID[2:out]; rtl:I2[10:out,retval] |
| dbGetLockNumByOther | 40 | 47 | decoded | HRESULT | num:I4[10:out,retval] |
| dbLockSingle | 42 | 49 | decoded | HRESULT | i:I4[1:in]; rtl:BOOL[10:out,retval] |
| dbUnlockSingle | 43 | 50 | decoded | HRESULT | i:I4[1:in]; rtl:BOOL[10:out,retval] |
| dbBeginTransaction | 44 | 51 | decoded | HRESULT | newTrans:I2[49:in,optional,has_default]; rtl:I2[10:out,retval] |
| dbRollbackTransaction | 45 | 52 | decoded | HRESULT | rtl:I2[10:out,retval] |
| dbCommitTransaction | 46 | 53 | decoded | HRESULT | commitNow:I2[49:in,optional,has_default]; rtl:I2[10:out,retval] |
| GetAutoGetBinDatFlag | 49 | 56 | decoded | HRESULT | flg:I2[10:out,retval] |
| SetAutoGetBinDatFlag | 50 | 57 | decoded | HRESULT | flg:I2[1:in]; preFlg:I2[10:out,retval] |
| AppendFile | 51 | 58 | decoded | HRESULT | fName:BSTR[49:in,optional,has_default]; szDSN:BSTR[49:in,optional,has_default]; szLOG:BSTR[49:in,optional,has_default]; szPSW:BSTR[49:in,optional,has_default]; rtl:BOOL[10:out,retval] |
| GetFileName | 52 | 59 | decoded | HRESULT | fName:BSTR[2:out]; rtl:BOOL[10:out,retval] |
| SetMMDDir | 54 | 61 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| logCount | 1 | 2 | decoded | HRESULT | pVal:I4[10:out,retval] |
| GetRect | 4 | 5 | decoded | HRESULT | pi:I4[1:in]; rc:VOID[2:out]; rtl:I2[10:out,retval] |
| GetRectLayer | 5 | 6 | decoded | HRESULT | pi:I4[1:in]; rc:VOID[2:out]; layer:I2[2:out]; rtl:I2[10:out,retval] |
| GetLayer | 6 | 7 | decoded | HRESULT | pi:I4[1:in]; lay:I2[2:out]; rtl:I2[10:out,retval] |
| GetExistFlag | 7 | 8 | decoded | HRESULT | pi:I4[1:in]; rtl:I2[10:out,retval] |
| GetDatLen | 11 | 12 | decoded | HRESULT | pi:I4[1:in]; retLen:I4[10:out,retval] |
| Del | 22 | 23 | decoded | HRESULT | pi:I4[1:in]; rtl:BOOL[10:out,retval] |
| UnDel | 23 | 24 | decoded | HRESULT | pi:I4[1:in]; rtl:BOOL[10:out,retval] |
| GetAutoGetBinDatFlag | 27 | 28 | decoded | HRESULT | flg:I2[10:out,retval] |
| SetAutoGetBinDatFlag | 28 | 29 | decoded | HRESULT | flg:I2[1:in]; preFlg:I2[10:out,retval] |
| ModMapParam | 34 | 35 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbGetAreaDSName | 40 | 41 | decoded | HRESULT | szDSN:BSTR[2:out]; rtl:I2[10:out,retval] |
| dbLockAll | 41 | 42 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbUnlockAll | 42 | 43 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbLockRect | 43 | 44 | decoded | HRESULT | rc:I1[1:in]; rtl:BOOL[10:out,retval] |
| dbUnlockRect | 44 | 45 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbGetLockRange | 45 | 46 | decoded | HRESULT | rc:VOID[2:out]; rtl:I2[10:out,retval] |
| dbGetLockNumByOther | 46 | 47 | decoded | HRESULT | num:I4[10:out,retval] |
| dbLockSingle | 48 | 49 | decoded | HRESULT | i:I4[1:in]; rtl:BOOL[10:out,retval] |
| dbUnlockSingle | 49 | 50 | decoded | HRESULT | i:I4[1:in]; rtl:BOOL[10:out,retval] |
| dbBeginTransaction | 50 | 51 | decoded | HRESULT | newTrans:I2[49:in,optional,has_default]; rtl:I2[10:out,retval] |
| dbRollbackTransaction | 51 | 52 | decoded | HRESULT | rtl:I2[10:out,retval] |
| dbCommitTransaction | 52 | 53 | decoded | HRESULT | commitNow:I2[49:in,optional,has_default]; rtl:I2[10:out,retval] |
| AppendFile | 54 | 55 | decoded | HRESULT | fName:BSTR[49:in,optional,has_default]; szDSN:BSTR[49:in,optional,has_default]; szLOG:BSTR[49:in,optional,has_default]; szPSW:BSTR[49:in,optional,has_default]; rtl:BOOL[10:out,retval] |
| GetFileName | 55 | 56 | decoded | HRESULT | fName:BSTR[2:out]; rtl:BOOL[10:out,retval] |
| SetMMDDir | 57 | 58 | decoded | HRESULT | rtl:BOOL[10:out,retval] |

partial（31）：`att`、`extDB`、`GetInfo`、`UpdateInfo`、`GetType`、`Get3D`、`GetPos3D`、`Append3D`、`Update3D`、`UpdatePos3D`、`Get`、`GetPos`、`Append`、`Update`、`UpdatePos`、`SavePart`、`CopyPart`、`CopyAll`、`CopyList`、`GetAllExistNo`、`ModParam`、`GetMapParam`、`SetMapParam`、`CopyMapParam`、`Transform`、`layer`、`Near`、`dbGetAreaDSType`、`dbGetLockRangeByOther`、`dbCreateFieldIndex`、`PartToList`。缺失原因：msft 解码器未形成完整签名。unsupported：0。

### ILinArea 完整方法清单（29 个 decoded）

| 方法 | index | memid | 状态 | 返回类型 | 参数（名称:类型[flags解读]） |
|---|---:|---:|---|---|---|
| count | 0 | 1 | decoded | HRESULT | pVal:I4[10:out,retval] |
| logCount | 1 | 2 | decoded | HRESULT | pVal:I4[10:out,retval] |
| GetDatLen | 9 | 10 | decoded | HRESULT | li:I4[1:in]; datLen:I4[10:out,retval] |
| GetRect | 10 | 11 | decoded | HRESULT | li:I4[1:in]; rc:VOID[2:out]; rtl:I2[10:out,retval] |
| GetRectLayer | 11 | 12 | decoded | HRESULT | li:I4[1:in]; rc:VOID[2:out]; layer:I2[2:out]; rtl:I2[10:out,retval] |
| GetLayer | 12 | 13 | decoded | HRESULT | li:I4[1:in]; layer:I2[2:out]; rtl:I2[10:out,retval] |
| GetExistFlag | 13 | 14 | decoded | HRESULT | li:I4[1:in]; flg:I2[10:out,retval] |
| GetDimension | 15 | 16 | decoded | HRESULT | li:I4[1:in]; dimension:I2[10:out,retval] |
| Del | 22 | 23 | decoded | HRESULT | li:I4[1:in]; rtl:BOOL[10:out,retval] |
| UnDel | 23 | 24 | decoded | HRESULT | li:I4[1:in]; rtl:BOOL[10:out,retval] |
| ModMapParam | 28 | 32 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| GetLength | 31 | 35 | decoded | HRESULT | li:I4[1:in]; length:R8[2:out]; rtl:BOOL[10:out,retval] |
| dbGetAreaDSName | 34 | 39 | decoded | HRESULT | szDSN:BSTR[2:out]; rtl:I2[10:out,retval] |
| dbLockAll | 35 | 40 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbUnlockAll | 36 | 43 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbLockRect | 37 | 44 | decoded | HRESULT | rc:I1[1:in]; rtl:BOOL[10:out,retval] |
| dbUnlockRect | 38 | 45 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbGetLockRange | 39 | 46 | decoded | HRESULT | rc:VOID[2:out]; rtl:I2[10:out,retval] |
| dbGetLockNumByOther | 40 | 47 | decoded | HRESULT | num:I4[10:out,retval] |
| dbLockSingle | 42 | 49 | decoded | HRESULT | i:I4[1:in]; rtl:BOOL[10:out,retval] |
| dbUnlockSingle | 43 | 50 | decoded | HRESULT | i:I4[1:in]; rtl:BOOL[10:out,retval] |
| dbBeginTransaction | 44 | 51 | decoded | HRESULT | newTrans:I2[49:in,optional,has_default]; rtl:I2[10:out,retval] |
| dbRollbackTransaction | 45 | 52 | decoded | HRESULT | rtl:I2[10:out,retval] |
| dbCommitTransaction | 46 | 53 | decoded | HRESULT | commitNow:I2[49:in,optional,has_default]; rtl:I2[10:out,retval] |
| GetAutoGetBinDatFlag | 49 | 56 | decoded | HRESULT | flg:I2[10:out,retval] |
| SetAutoGetBinDatFlag | 50 | 57 | decoded | HRESULT | flg:I2[1:in]; preFlg:I2[10:out,retval] |
| AppendFile | 51 | 58 | decoded | HRESULT | fName:BSTR[49:in,optional,has_default]; szDSN:BSTR[49:in,optional,has_default]; szLOG:BSTR[49:in,optional,has_default]; szPSW:BSTR[49:in,optional,has_default]; rtl:BOOL[10:out,retval] |
| GetFileName | 52 | 59 | decoded | HRESULT | fName:BSTR[2:out]; rtl:BOOL[10:out,retval] |
| SetMMDDir | 54 | 61 | decoded | HRESULT | rtl:BOOL[10:out,retval] |

partial（26）：`att`、`SavePart`、`CopyPart`、`CopyAll`、`CopyList`、`GetInfo`、`UpdateInfo`、`GetAllExistNo`、`Get`、`Append`、`Update`、`Get3D`、`Append3D`、`Update3D`、`Transform`、`ModParam`、`GetMapParam`、`SetMapParam`、`CopyMapParam`、`layer`、`Near`、`dbGetAreaDSType`、`dbGetLockRangeByOther`、`dbCreateFieldIndex`、`PartToList`、`extDB`。缺失原因：msft 解码器未形成完整签名。unsupported：0。

### IRegArea 完整方法清单（33 个 decoded）

| 方法 | index | memid | 状态 | 返回类型 | 参数（名称:类型[flags解读]） |
|---|---:|---:|---|---|---|
| count | 0 | 1 | decoded | HRESULT | pVal:I4[10:out,retval] |
| logCount | 1 | 2 | decoded | HRESULT | pVal:I4[10:out,retval] |
| GetDatLen | 9 | 10 | decoded | HRESULT | li:I4[1:in]; datLen:I4[10:out,retval] |
| GetRect | 10 | 11 | decoded | HRESULT | li:I4[1:in]; rc:VOID[2:out]; rtl:I2[10:out,retval] |
| GetRectLayer | 11 | 12 | decoded | HRESULT | li:I4[1:in]; rc:VOID[2:out]; layer:I2[2:out]; rtl:I2[10:out,retval] |
| GetLayer | 12 | 13 | decoded | HRESULT | li:I4[1:in]; layer:I2[2:out]; rtl:I2[10:out,retval] |
| GetExistFlag | 13 | 14 | decoded | HRESULT | li:I4[1:in]; flg:I2[10:out,retval] |
| GetDimension | 15 | 16 | decoded | HRESULT | li:I4[1:in]; dimension:I2[10:out,retval] |
| Del | 22 | 23 | decoded | HRESULT | li:I4[1:in]; rtl:BOOL[10:out,retval] |
| UnDel | 23 | 24 | decoded | HRESULT | li:I4[1:in]; rtl:BOOL[10:out,retval] |
| ModMapParam | 28 | 32 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| GetLength | 31 | 35 | decoded | HRESULT | li:I4[1:in]; length:R8[2:out]; rtl:BOOL[10:out,retval] |
| dbGetAreaDSName | 34 | 39 | decoded | HRESULT | szDSN:BSTR[2:out]; rtl:I2[10:out,retval] |
| dbLockAll | 35 | 40 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbUnlockAll | 36 | 43 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbLockRect | 37 | 44 | decoded | HRESULT | rc:I1[1:in]; rtl:BOOL[10:out,retval] |
| dbUnlockRect | 38 | 45 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbGetLockRange | 39 | 46 | decoded | HRESULT | rc:VOID[2:out]; rtl:I2[10:out,retval] |
| dbGetLockNumByOther | 40 | 47 | decoded | HRESULT | num:I4[10:out,retval] |
| dbLockSingle | 42 | 49 | decoded | HRESULT | i:I4[1:in]; rtl:BOOL[10:out,retval] |
| dbUnlockSingle | 43 | 50 | decoded | HRESULT | i:I4[1:in]; rtl:BOOL[10:out,retval] |
| dbBeginTransaction | 44 | 51 | decoded | HRESULT | newTrans:I2[49:in,optional,has_default]; rtl:I2[10:out,retval] |
| dbRollbackTransaction | 45 | 52 | decoded | HRESULT | rtl:I2[10:out,retval] |
| dbCommitTransaction | 46 | 53 | decoded | HRESULT | commitNow:I2[49:in,optional,has_default]; rtl:I2[10:out,retval] |
| GetAutoGetBinDatFlag | 49 | 56 | decoded | HRESULT | flg:I2[10:out,retval] |
| SetAutoGetBinDatFlag | 50 | 57 | decoded | HRESULT | flg:I2[1:in]; preFlg:I2[10:out,retval] |
| AppendFile | 51 | 58 | decoded | HRESULT | fName:BSTR[49:in,optional,has_default]; szDSN:BSTR[49:in,optional,has_default]; szLOG:BSTR[49:in,optional,has_default]; szPSW:BSTR[49:in,optional,has_default]; rtl:BOOL[10:out,retval] |
| GetFileName | 52 | 59 | decoded | HRESULT | fName:BSTR[2:out]; rtl:BOOL[10:out,retval] |
| SetMMDDir | 54 | 61 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| logCount | 1 | 2 | decoded | HRESULT | pVal:I4[10:out,retval] |
| GetRect | 4 | 5 | decoded | HRESULT | pi:I4[1:in]; rc:VOID[2:out]; rtl:I2[10:out,retval] |
| GetRectLayer | 5 | 6 | decoded | HRESULT | pi:I4[1:in]; rc:VOID[2:out]; layer:I2[2:out]; rtl:I2[10:out,retval] |
| GetLayer | 6 | 7 | decoded | HRESULT | pi:I4[1:in]; lay:I2[2:out]; rtl:I2[10:out,retval] |
| GetExistFlag | 7 | 8 | decoded | HRESULT | pi:I4[1:in]; rtl:I2[10:out,retval] |
| GetDatLen | 11 | 12 | decoded | HRESULT | pi:I4[1:in]; retLen:I4[10:out,retval] |
| Del | 22 | 23 | decoded | HRESULT | pi:I4[1:in]; rtl:BOOL[10:out,retval] |
| UnDel | 23 | 24 | decoded | HRESULT | pi:I4[1:in]; rtl:BOOL[10:out,retval] |
| GetAutoGetBinDatFlag | 27 | 28 | decoded | HRESULT | flg:I2[10:out,retval] |
| SetAutoGetBinDatFlag | 28 | 29 | decoded | HRESULT | flg:I2[1:in]; preFlg:I2[10:out,retval] |
| ModMapParam | 34 | 35 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbGetAreaDSName | 40 | 41 | decoded | HRESULT | szDSN:BSTR[2:out]; rtl:I2[10:out,retval] |
| dbLockAll | 41 | 42 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbUnlockAll | 42 | 43 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbLockRect | 43 | 44 | decoded | HRESULT | rc:I1[1:in]; rtl:BOOL[10:out,retval] |
| dbUnlockRect | 44 | 45 | decoded | HRESULT | rtl:BOOL[10:out,retval] |
| dbGetLockRange | 45 | 46 | decoded | HRESULT | rc:VOID[2:out]; rtl:I2[10:out,retval] |
| dbGetLockNumByOther | 46 | 47 | decoded | HRESULT | num:I4[10:out,retval] |
| dbLockSingle | 48 | 49 | decoded | HRESULT | i:I4[1:in]; rtl:BOOL[10:out,retval] |
| dbUnlockSingle | 49 | 50 | decoded | HRESULT | i:I4[1:in]; rtl:BOOL[10:out,retval] |
| dbBeginTransaction | 50 | 51 | decoded | HRESULT | newTrans:I2[49:in,optional,has_default]; rtl:I2[10:out,retval] |
| dbRollbackTransaction | 51 | 52 | decoded | HRESULT | rtl:I2[10:out,retval] |
| dbCommitTransaction | 52 | 53 | decoded | HRESULT | commitNow:I2[49:in,optional,has_default]; rtl:I2[10:out,retval] |
| AppendFile | 54 | 55 | decoded | HRESULT | fName:BSTR[49:in,optional,has_default]; szDSN:BSTR[49:in,optional,has_default]; szLOG:BSTR[49:in,optional,has_default]; szPSW:BSTR[49:in,optional,has_default]; rtl:BOOL[10:out,retval] |
| GetFileName | 55 | 56 | decoded | HRESULT | fName:BSTR[2:out]; rtl:BOOL[10:out,retval] |
| SetMMDDir | 57 | 58 | decoded | HRESULT | rtl:BOOL[10:out,retval] |

partial（40）：`Lin`、`nod`、`RegAtt`、`LinAtt`、`NodAtt`、`extDB`、`SavePart`、`CopyPart`、`CopyAll`、`CopyArea`、`CopyList`、`GetAllExistNo`、`Get`、`GetInfo`、`UpdateInfo`、`GetCircleNum`、`GetEdge`、`GetLongEdge`、`UnionArc`、`Append`、`Update`、`Split`、`Transform`、`layer`、`DistOfPntToReg`、`MinDistOfPntToReg`、`MaxDistOfPntToReg`、`Seek`、`IsDotIn`、`CalculateArea`、`dbGetAreaDSType`、`dbGetLockRangeByOther`、`dbLockSingle`、`dbUnlockSingle`、`dbCreateFieldIndex`、`GetMapParam`、`SetMapParam`、`CopyMapParam`、`ModParam`、`PartToList`。缺失原因：msft 解码器未形成完整签名。unsupported：0。

## 5. IAnalysis 方法名全表（含 partial 名单）

来源：`typelib-decoded-msft.json`，类型 index 226，18 个方法均为 partial，decoded=0，unsupported=0。下表仅列已解出的名称与索引，不推断签名。

| 方法名 | index | 状态 | 缺失原因 |
|---|---:|---|---|
| OverlayRegReg | 0 | partial | 完整签名未解码 |
| OverlayLinReg | 1 | partial | 完整签名未解码 |
| OverlayPntReg | 2 | partial | 完整签名未解码 |
| OverlayPntLin | 3 | partial | 完整签名未解码 |
| OverlayRegPnt | 4 | partial | 完整签名未解码 |
| ClipPnt | 5 | partial | 完整签名未解码 |
| ClipLin | 6 | partial | 完整签名未解码 |
| ClipReg | 7 | partial | 完整签名未解码 |
| ClipRegGraph | 8 | partial | 完整签名未解码 |
| OneLinBuffer | 9 | partial | 完整签名未解码 |
| OneRegBuffer | 10 | partial | 完整签名未解码 |
| OnePntBuffer | 11 | partial | 完整签名未解码 |
| TotalLinBuffer | 12 | partial | 完整签名未解码 |
| TotalRegBuffer | 13 | partial | 完整签名未解码 |
| TotalPntBuffer | 14 | partial | 完整签名未解码 |
| ListLinBuffer | 15 | partial | 完整签名未解码 |
| ListRegBuffer | 16 | partial | 完整签名未解码 |
| ListPntBuffer | 17 | partial | 完整签名未解码 |

这些名称中出现 overlay、clip 和 buffer 操作，但没有可用签名证明其具备拓扑/造区等价能力；仅凭方法名不能确认造区能力。

## 6. dispatch 调用路径与 DISPPARAMS 约定

五个接口均为 dispatch，不能按接口方法 vtable 直调，必须使用 `IDispatch::GetIDsOfNames` + `IDispatch::Invoke`。参数打包进 `DISPPARAMS` 的 `VARIANTARG` 数组并逆序排列。Load 四个 BSTR 的声明正序为 `fName, szDSN, szLOG, szPSW`，`rgvarg` 顺序应为 `szPSW, szLOG, szDSN, fName`。调用方必须先 `GetIDsOfNames` 获取 `DISPID`，不能拿 index 当 DISPID（除非已验证 index == memid）。若返回 BOOL，从 `pVarResult` 读取；若返回 HRESULT，检查 `Invoke` 返回值。Load 返回类型仍未裁决。

## 7. _DEditView index → 槽位映射（C 路线备用）

EditView.ocx / `_DEditView` / IID `5a187e04-1fe4-11d3-9c2f-000021df30c1`，281 方法仅 2 decoded。下表为派单给出的实读数据。

| 方法 | index | memid | 状态 |
|---|---:|---:|---|
| MakeRegion | 39 | 66 | unsupported |
| SaveCurLayLin | 127 | 154 | unsupported |
| SaveCurLayReg | 128 | 155 | unsupported |
| OpenAllLay | 133 | 160 | unsupported |
| CloseAllLay | 134 | 161 | unsupported |
| Topo | 163 | 190 | unsupported |
| TopoCheck | 164 | 191 | unsupported |
| MakeLineArc | 222 | 249 | unsupported |
| LineTopoCheck | 240 | 267 | unsupported |
| AutoLinkAllLin | 246 | 273 | unsupported |
| MakeGraphRegion | 247 | 274 | unsupported |

## 8. P1 最小闭环调用序列建议

| 步骤 | 调用方式、参数 | 预期返回值 | 失败判据 |
|---|---|---|---|
| 1. 免注册激活 | 激活层使用既有免注册机制创建对象 | 获得有效 COM 对象/IUnknown | 激活失败或空对象 |
| 2. QueryInterface(IWorkArea) | COM QueryInterface，IID `11257910-7e9c-4b29-8d35-4e2613c732c9` | `S_OK` 并获得 IWorkArea/IDispatch | 非 S_OK 或接口为空 |
| 3. Load(路径副本) | dispatch；GetIDsOfNames("Load") 后 Invoke；四个 BSTR 候选参数按正序声明、rgvarg 逆序；签名冲突未决 | BOOL 方案由 pVarResult 读；HRESULT 方案检查 Invoke 返回值，当前不能择定 | 名称解析或 Invoke 失败；按最终核定签名判定返回失败 |
| 4. 读 Type/Name/Empty/LastErrCode | 每个名称分别 GetIDsOfNames + Invoke，无输入参数；均为 dispatch | Type、Name(BSTR)、Empty(BOOL)、LastErrCode(I4) 的属性值 | Invoke 失败、VARIANT 类型不符；LastErrCode 作为错误线索 |
| 5. QueryInterface(ILinArea) | COM QueryInterface，IID `1f6c4870-83a1-4097-861d-348dafdb8be6` | `S_OK` 并获得 ILinArea/IDispatch | 非 S_OK 或接口为空 |
| 6. count | dispatch GetIDsOfNames("count") + Invoke；无输入；ILinArea index 0、memid 1，retval I4 | 非负 I4 计数 | Invoke 失败、非 I4 或负数 |
| 7. Clear | dispatch GetIDsOfNames("Clear") + Invoke；无输入；IWorkArea index 22、memid 10018 | msft 为 HRESULT + retval BOOL；comtypes 为 BOOL；应按核实后的 ABI 读取 | Invoke 失败或返回值指示失败 |

接口方法均走 dispatch；QueryInterface 属 COM 基础接口操作而非接口 vtable 方法调用。激活方法本身不属于此类型库签名。

## 9. 遗留与未决

1. pythoncom 类型库 API 不可用且未加载类型库，第三方签名缺失。
2. IWorkArea::Load 的参数数目和返回类型在 msft/comtypes 间冲突，需从 TLB 原始字节复核。
3. 三个方法清单存在大量 partial 项，不能补齐签名；IAnalysis 的 18 项全部 partial。
4. 本轮未运行 pytest、exe、DLL 调用、regsvr32 或 DogServer67.exe。


## 10. 第 17 轮补录：Area 接口完整清单与槽位规律订正

### 10.1 【订正】idx+7 槽位规律只对 IWorkArea 成立（ILinArea/IRegArea 为 idx+40）

订正 newgis 的 idx+7 规律，实际 ILinArea/IRegArea 为 idx+40。根据 MapGisBasCom1.dll 的 `typelib-decoded-msft.json` 方法 index 与 `comtypes-typelib-crosscheck.json` 的 vtable_offset（slot=vtable_offset/4）逐方法实算：IWorkArea 差值为 7，ILinArea/IRegArea 差值为 40。ILinArea::AppendFile idx=51、offset=364、slot=91；IPntArea offset=376、slot=94；IRegArea idx=69、offset=436、slot=109。

### 10.2 _DEditView 槽位法可行性判定（dispatch 接口是否有稳定槽位）

EditView.ocx 的 `_DEditView` 在 `typelib-decoded-msft.json` 中 type_flags=4112、kind=dispatch；其 comtypes 条目中的 vtable_offset 为 0（dispatch 描述，不是可用的实现槽位）。该接口为 dispatch，无稳定 vtable 槽位，C 路线的槽位法不适用。不得以 idx+7 推算；该结论对应上述两个 JSON 的 EditView.ocx / `_DEditView` 项。

### 10.3 ILinArea 完整方法清单

### ILinArea（IID `1f6c4870-83a1-4097-861d-348dafdb8be6`）

| 方法 | idx | memid | vtable_offset | slot | 状态 | 返回 | 参数（名称:类型[flag_names]） |
|---|---:|---:|---:|---:|---|---|---|
| `count` | 0 | 1 | 160 | 40 | decoded | HRESULT | pVal:I4[out,retval] |
| `logCount` | 1 | 2 | 164 | 41 | decoded | HRESULT | pVal:I4[out,retval] |
| `att` | 2 | 3 | 168 | 42 | partial | — | — |
| `SavePart` | 3 | 4 | 172 | 43 | partial | — | — |
| `CopyPart` | 4 | 5 | 176 | 44 | partial | — | — |
| `CopyAll` | 5 | 6 | 180 | 45 | partial | — | — |
| `CopyList` | 6 | 7 | 184 | 46 | partial | — | — |
| `GetInfo` | 7 | 8 | 188 | 47 | partial | — | — |
| `UpdateInfo` | 8 | 9 | 192 | 48 | partial | — | — |
| `GetDatLen` | 9 | 10 | 196 | 49 | decoded | HRESULT | li:I4[in], datLen:I4[out,retval] |
| `GetRect` | 10 | 11 | 200 | 50 | decoded | HRESULT | li:I4[in], rc:VOID[out], rtl:I2[out,retval] |
| `GetRectLayer` | 11 | 12 | 204 | 51 | decoded | HRESULT | li:I4[in], rc:VOID[out], layer:I2[out], rtl:I2[out,retval] |
| `GetLayer` | 12 | 13 | 208 | 52 | decoded | HRESULT | li:I4[in], layer:I2[out], rtl:I2[out,retval] |
| `GetExistFlag` | 13 | 14 | 212 | 53 | decoded | HRESULT | li:I4[in], flg:I2[out,retval] |
| `GetAllExistNo` | 14 | 15 | 216 | 54 | partial | — | — |
| `GetDimension` | 15 | 16 | 220 | 55 | decoded | HRESULT | li:I4[in], dimension:I2[out,retval] |
| `Get` | 16 | 17 | 224 | 56 | partial | — | — |
| `Append` | 17 | 18 | 228 | 57 | partial | — | — |
| `Update` | 18 | 19 | 232 | 58 | partial | — | — |
| `Get3D` | 19 | 20 | 236 | 59 | partial | — | — |
| `Append3D` | 20 | 21 | 240 | 60 | partial | — | — |
| `Update3D` | 21 | 22 | 244 | 61 | partial | — | — |
| `Del` | 22 | 23 | 248 | 62 | decoded | HRESULT | li:I4[in], rtl:BOOL[out,retval] |
| `UnDel` | 23 | 24 | 252 | 63 | decoded | HRESULT | li:I4[in], rtl:BOOL[out,retval] |
| `Transform` | 24 | 27 | 256 | 64 | partial | — | — |
| `ModParam` | 25 | 28 | 260 | 65 | partial | — | — |
| `GetMapParam` | 26 | 30 | 264 | 66 | partial | — | — |
| `SetMapParam` | 27 | 31 | 268 | 67 | partial | — | — |
| `ModMapParam` | 28 | 32 | 272 | 68 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `CopyMapParam` | 29 | 33 | 276 | 69 | partial | — | — |
| `layer` | 30 | 34 | 280 | 70 | partial | — | — |
| `GetLength` | 31 | 35 | 284 | 71 | decoded | HRESULT | li:I4[in], length:R8[out], rtl:BOOL[out,retval] |
| `Near` | 32 | 37 | 288 | 72 | partial | — | — |
| `dbGetAreaDSType` | 33 | 38 | 292 | 73 | partial | — | — |
| `dbGetAreaDSName` | 34 | 39 | 296 | 74 | decoded | HRESULT | szDSN:BSTR[out], rtl:I2[out,retval] |
| `dbLockAll` | 35 | 40 | 300 | 75 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbUnlockAll` | 36 | 43 | 304 | 76 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbLockRect` | 37 | 44 | 308 | 77 | decoded | HRESULT | rc:I1[in], rtl:BOOL[out,retval] |
| `dbUnlockRect` | 38 | 45 | 312 | 78 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbGetLockRange` | 39 | 46 | 316 | 79 | decoded | HRESULT | rc:VOID[out], rtl:I2[out,retval] |
| `dbGetLockNumByOther` | 40 | 47 | 320 | 80 | decoded | HRESULT | num:I4[out,retval] |
| `dbGetLockRangeByOther` | 41 | 48 | 324 | 81 | partial | — | — |
| `dbLockSingle` | 42 | 49 | 328 | 82 | decoded | HRESULT | i:I4[in], rtl:BOOL[out,retval] |
| `dbUnlockSingle` | 43 | 50 | 332 | 83 | decoded | HRESULT | i:I4[in], rtl:BOOL[out,retval] |
| `dbBeginTransaction` | 44 | 51 | 336 | 84 | decoded | HRESULT | newTrans:I2[in,optional,has_default], rtl:I2[out,retval] |
| `dbRollbackTransaction` | 45 | 52 | 340 | 85 | decoded | HRESULT | rtl:I2[out,retval] |
| `dbCommitTransaction` | 46 | 53 | 344 | 86 | decoded | HRESULT | commitNow:I2[in,optional,has_default], rtl:I2[out,retval] |
| `dbCreateFieldIndex` | 47 | 54 | 348 | 87 | partial | — | — |
| `extDB` | 48 | 55 | 352 | 88 | partial | — | — |
| `GetAutoGetBinDatFlag` | 49 | 56 | 356 | 89 | decoded | HRESULT | flg:I2[out,retval] |
| `SetAutoGetBinDatFlag` | 50 | 57 | 360 | 90 | decoded | HRESULT | flg:I2[in], preFlg:I2[out,retval] |
| `AppendFile` | 51 | 58 | 364 | 91 | decoded | HRESULT | fName:BSTR[in,optional,has_default], szDSN:BSTR[in,optional,has_default], szLOG:BSTR[in,optional,has_default], szPSW:BSTR[in,optional,has_default], rtl:BOOL[out,retval] |
| `GetFileName` | 52 | 59 | 368 | 92 | decoded | HRESULT | fName:BSTR[out], rtl:BOOL[out,retval] |
| `PartToList` | 53 | 60 | 372 | 93 | partial | — | — |
| `SetMMDDir` | 54 | 61 | 376 | 94 | decoded | HRESULT | rtl:BOOL[out,retval] |

来源：`typelib-decoded-msft.json`（type index 211，签名/index）；`comtypes-typelib-crosscheck.json`（同接口，按 name+memid 对照 vtable_offset）。

### 10.4 IPntArea 完整方法清单

### IPntArea（IID `2ae04736-0bd6-43bc-b0eb-f3665c45f970`）

| 方法 | idx | memid | vtable_offset | slot | 状态 | 返回 | 参数（名称:类型[flag_names]） |
|---|---:|---:|---:|---:|---|---|---|
| `count` | 0 | 1 | 160 | 40 | decoded | HRESULT | pVal:I4[out,retval] |
| `logCount` | 1 | 2 | 164 | 41 | decoded | HRESULT | pVal:I4[out,retval] |
| `att` | 2 | 3 | 168 | 42 | partial | — | — |
| `extDB` | 3 | 4 | 172 | 43 | partial | — | — |
| `GetRect` | 4 | 5 | 176 | 44 | decoded | HRESULT | pi:I4[in], rc:VOID[out], rtl:I2[out,retval] |
| `GetRectLayer` | 5 | 6 | 180 | 45 | decoded | HRESULT | pi:I4[in], rc:VOID[out], layer:I2[out], rtl:I2[out,retval] |
| `GetLayer` | 6 | 7 | 184 | 46 | decoded | HRESULT | pi:I4[in], lay:I2[out], rtl:I2[out,retval] |
| `GetExistFlag` | 7 | 8 | 188 | 47 | decoded | HRESULT | pi:I4[in], rtl:I2[out,retval] |
| `GetInfo` | 8 | 9 | 192 | 48 | partial | — | — |
| `UpdateInfo` | 9 | 10 | 196 | 49 | partial | — | — |
| `GetType` | 10 | 11 | 200 | 50 | partial | — | — |
| `GetDatLen` | 11 | 12 | 204 | 51 | decoded | HRESULT | pi:I4[in], retLen:I4[out,retval] |
| `Get3D` | 12 | 13 | 208 | 52 | partial | — | — |
| `GetPos3D` | 13 | 14 | 212 | 53 | partial | — | — |
| `Append3D` | 14 | 15 | 216 | 54 | partial | — | — |
| `Update3D` | 15 | 16 | 220 | 55 | partial | — | — |
| `UpdatePos3D` | 16 | 17 | 224 | 56 | partial | — | — |
| `Get` | 17 | 18 | 228 | 57 | partial | — | — |
| `GetPos` | 18 | 19 | 232 | 58 | partial | — | — |
| `Append` | 19 | 20 | 236 | 59 | partial | — | — |
| `Update` | 20 | 21 | 240 | 60 | partial | — | — |
| `UpdatePos` | 21 | 22 | 244 | 61 | partial | — | — |
| `Del` | 22 | 23 | 248 | 62 | decoded | HRESULT | pi:I4[in], rtl:BOOL[out,retval] |
| `UnDel` | 23 | 24 | 252 | 63 | decoded | HRESULT | pi:I4[in], rtl:BOOL[out,retval] |
| `SavePart` | 24 | 25 | 256 | 64 | partial | — | — |
| `CopyPart` | 25 | 26 | 260 | 65 | partial | — | — |
| `CopyAll` | 26 | 27 | 264 | 66 | partial | — | — |
| `GetAutoGetBinDatFlag` | 27 | 28 | 268 | 67 | decoded | HRESULT | flg:I2[out,retval] |
| `SetAutoGetBinDatFlag` | 28 | 29 | 272 | 68 | decoded | HRESULT | flg:I2[in], preFlg:I2[out,retval] |
| `CopyList` | 29 | 30 | 276 | 69 | partial | — | — |
| `GetAllExistNo` | 30 | 31 | 280 | 70 | partial | — | — |
| `ModParam` | 31 | 32 | 284 | 71 | partial | — | — |
| `GetMapParam` | 32 | 33 | 288 | 72 | partial | — | — |
| `SetMapParam` | 33 | 34 | 292 | 73 | partial | — | — |
| `ModMapParam` | 34 | 35 | 296 | 74 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `CopyMapParam` | 35 | 36 | 300 | 75 | partial | — | — |
| `Transform` | 36 | 37 | 304 | 76 | partial | — | — |
| `layer` | 37 | 38 | 308 | 77 | partial | — | — |
| `Near` | 38 | 39 | 312 | 78 | partial | — | — |
| `dbGetAreaDSType` | 39 | 40 | 316 | 79 | partial | — | — |
| `dbGetAreaDSName` | 40 | 41 | 320 | 80 | decoded | HRESULT | szDSN:BSTR[out], rtl:I2[out,retval] |
| `dbLockAll` | 41 | 42 | 324 | 81 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbUnlockAll` | 42 | 43 | 328 | 82 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbLockRect` | 43 | 44 | 332 | 83 | decoded | HRESULT | rc:I1[in], rtl:BOOL[out,retval] |
| `dbUnlockRect` | 44 | 45 | 336 | 84 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbGetLockRange` | 45 | 46 | 340 | 85 | decoded | HRESULT | rc:VOID[out], rtl:I2[out,retval] |
| `dbGetLockNumByOther` | 46 | 47 | 344 | 86 | decoded | HRESULT | num:I4[out,retval] |
| `dbGetLockRangeByOther` | 47 | 48 | 348 | 87 | partial | — | — |
| `dbLockSingle` | 48 | 49 | 352 | 88 | decoded | HRESULT | i:I4[in], rtl:BOOL[out,retval] |
| `dbUnlockSingle` | 49 | 50 | 356 | 89 | decoded | HRESULT | i:I4[in], rtl:BOOL[out,retval] |
| `dbBeginTransaction` | 50 | 51 | 360 | 90 | decoded | HRESULT | newTrans:I2[in,optional,has_default], rtl:I2[out,retval] |
| `dbRollbackTransaction` | 51 | 52 | 364 | 91 | decoded | HRESULT | rtl:I2[out,retval] |
| `dbCommitTransaction` | 52 | 53 | 368 | 92 | decoded | HRESULT | commitNow:I2[in,optional,has_default], rtl:I2[out,retval] |
| `dbCreateFieldIndex` | 53 | 54 | 372 | 93 | partial | — | — |
| `AppendFile` | 54 | 55 | 376 | 94 | decoded | HRESULT | fName:BSTR[in,optional,has_default], szDSN:BSTR[in,optional,has_default], szLOG:BSTR[in,optional,has_default], szPSW:BSTR[in,optional,has_default], rtl:BOOL[out,retval] |
| `GetFileName` | 55 | 56 | 380 | 95 | decoded | HRESULT | fName:BSTR[out], rtl:BOOL[out,retval] |
| `PartToList` | 56 | 57 | 384 | 96 | partial | — | — |
| `SetMMDDir` | 57 | 58 | 388 | 97 | decoded | HRESULT | rtl:BOOL[out,retval] |

来源：`typelib-decoded-msft.json`（type index 209，签名/index）；`comtypes-typelib-crosscheck.json`（同接口，按 name+memid 对照 vtable_offset）。

### 10.5 IRegArea 完整方法清单

### IRegArea（IID `c4998416-dab4-4a86-8fe0-324bc01ca018`）

| 方法 | idx | memid | vtable_offset | slot | 状态 | 返回 | 参数（名称:类型[flag_names]） |
|---|---:|---:|---:|---:|---|---|---|
| `count` | 0 | 1 | 160 | 40 | decoded | HRESULT | pVal:I4[out,retval] |
| `logCount` | 1 | 2 | 164 | 41 | decoded | HRESULT | pVal:I4[out,retval] |
| `Lin` | 2 | 3 | 168 | 42 | partial | — | — |
| `nod` | 3 | 4 | 172 | 43 | partial | — | — |
| `RegAtt` | 4 | 5 | 176 | 44 | partial | — | — |
| `LinAtt` | 5 | 6 | 180 | 45 | partial | — | — |
| `NodAtt` | 6 | 7 | 184 | 46 | partial | — | — |
| `extDB` | 7 | 8 | 188 | 47 | partial | — | — |
| `SavePart` | 8 | 9 | 192 | 48 | partial | — | — |
| `CopyPart` | 9 | 10 | 196 | 49 | partial | — | — |
| `CopyAll` | 10 | 11 | 200 | 50 | partial | — | — |
| `CopyArea` | 11 | 12 | 204 | 51 | partial | — | — |
| `CopyList` | 12 | 13 | 208 | 52 | partial | — | — |
| `GetRect` | 13 | 14 | 212 | 53 | decoded | HRESULT | ri:I4[in], rc:VOID[out], rtl:I2[out,retval] |
| `GetRectLayer` | 14 | 15 | 216 | 54 | decoded | HRESULT | ri:I4[in], rc:VOID[out], layer:I2[out], rtl:I2[out,retval] |
| `GetLayer` | 15 | 16 | 220 | 55 | decoded | HRESULT | ri:I4[in], layer:I2[out], rtl:I2[out,retval] |
| `GetExistFlag` | 16 | 17 | 224 | 56 | decoded | HRESULT | ri:I4[in], flg:I2[out,retval] |
| `GetAllExistNo` | 17 | 18 | 228 | 57 | partial | — | — |
| `ClearTopDat` | 18 | 19 | 232 | 58 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `Get` | 19 | 20 | 236 | 59 | partial | — | — |
| `GetInfo` | 20 | 21 | 240 | 60 | partial | — | — |
| `UpdateInfo` | 21 | 22 | 244 | 61 | partial | — | — |
| `GetCircleNum` | 22 | 23 | 248 | 62 | partial | — | — |
| `GetEdge` | 23 | 24 | 252 | 63 | partial | — | — |
| `GetLongEdge` | 24 | 25 | 256 | 64 | partial | — | — |
| `UnionArc` | 25 | 26 | 260 | 65 | partial | — | — |
| `UnionAtoB` | 26 | 27 | 264 | 66 | decoded | HRESULT | ra:I4[in], rb:I4[in], delCommArc:I2[in,optional,has_default], rtl:BOOL[out,retval] |
| `GetDatLen` | 27 | 28 | 268 | 67 | decoded | HRESULT | ri:I4[in], datLen:I4[out,retval] |
| `Append` | 28 | 29 | 272 | 68 | partial | — | — |
| `Update` | 29 | 30 | 276 | 69 | partial | — | — |
| `Del` | 30 | 31 | 280 | 70 | decoded | HRESULT | ri:I4[in], rtl:I2[out,retval] |
| `UnDel` | 31 | 32 | 284 | 71 | decoded | HRESULT | ri:I4[in], rtl:I2[out,retval] |
| `Split` | 32 | 33 | 288 | 72 | partial | — | — |
| `Transform` | 33 | 34 | 292 | 73 | partial | — | — |
| `layer` | 34 | 35 | 296 | 74 | partial | — | — |
| `GetPerimeter` | 35 | 36 | 300 | 75 | decoded | HRESULT | ri:I4[in], perimeter:R8[], rtl:BOOL[out,retval] |
| `GetArea` | 36 | 37 | 304 | 76 | decoded | HRESULT | ri:I4[in], area:R8[out], rtl:BOOL[out,retval] |
| `DistOfPntToReg` | 37 | 40 | 308 | 77 | partial | — | — |
| `MinDistOfPntToReg` | 38 | 41 | 312 | 78 | partial | — | — |
| `MaxDistOfPntToReg` | 39 | 42 | 316 | 79 | partial | — | — |
| `Seek` | 40 | 43 | 320 | 80 | partial | — | — |
| `MathAllSubreg` | 41 | 45 | 324 | 81 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `MathSubreg` | 42 | 46 | 328 | 82 | decoded | HRESULT | ri:I4[in], rtl:BOOL[out,retval] |
| `ResetLRPolyofArcTop` | 43 | 47 | 332 | 83 | decoded | HRESULT | rtl:I4[out,retval] |
| `ResetLinTopLRPolyNo` | 44 | 48 | 336 | 84 | decoded | HRESULT | rtl:I4[out,retval] |
| `IsDotIn` | 45 | 49 | 340 | 85 | partial | — | — |
| `CalculateArea` | 46 | 50 | 344 | 86 | partial | — | — |
| `dbGetAreaDSType` | 47 | 51 | 348 | 87 | partial | — | — |
| `dbGetAreaDSName` | 48 | 52 | 352 | 88 | decoded | HRESULT | szDSN:BSTR[out], rtl:I2[out,retval] |
| `dbLockAll` | 49 | 53 | 356 | 89 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbUnlockAll` | 50 | 54 | 360 | 90 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbLockRect` | 51 | 55 | 364 | 91 | decoded | HRESULT | rc:I1[in], rtl:BOOL[out,retval] |
| `dbUnlockRect` | 52 | 56 | 368 | 92 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbGetLockRange` | 53 | 57 | 372 | 93 | decoded | HRESULT | rc:VOID[out], rtl:I2[out,retval] |
| `dbGetLockNumByOther` | 54 | 58 | 376 | 94 | decoded | HRESULT | num:I4[out,retval] |
| `dbGetLockRangeByOther` | 55 | 59 | 380 | 95 | partial | — | — |
| `dbLockSingle` | 56 | 60 | 384 | 96 | partial | — | — |
| `dbUnlockSingle` | 57 | 61 | 388 | 97 | partial | — | — |
| `dbBeginTransaction` | 58 | 62 | 392 | 98 | decoded | HRESULT | newTrans:I2[in,optional,has_default], rtl:I2[out,retval] |
| `dbRollbackTransaction` | 59 | 63 | 396 | 99 | decoded | HRESULT | rtl:I2[out,retval] |
| `dbCommitTransaction` | 60 | 64 | 400 | 100 | decoded | HRESULT | commitNow:I2[in,optional,has_default], rtl:I2[out,retval] |
| `dbCreateFieldIndex` | 61 | 65 | 404 | 101 | partial | — | — |
| `GetMapParam` | 62 | 66 | 408 | 102 | partial | — | — |
| `SetMapParam` | 63 | 67 | 412 | 103 | partial | — | — |
| `ModMapParam` | 64 | 68 | 416 | 104 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `CopyMapParam` | 65 | 69 | 420 | 105 | partial | — | — |
| `ModParam` | 66 | 70 | 424 | 106 | partial | — | — |
| `GetAutoGetBinDatFlag` | 67 | 71 | 428 | 107 | decoded | HRESULT | flg:I2[out,retval] |
| `SetAutoGetBinDatFlag` | 68 | 72 | 432 | 108 | decoded | HRESULT | flg:I2[in], preFlg:I2[out,retval] |
| `AppendFile` | 69 | 73 | 436 | 109 | decoded | HRESULT | fName:BSTR[in,optional,has_default], szDSN:BSTR[in,optional,has_default], szLOG:BSTR[in,optional,has_default], szPSW:BSTR[in,optional,has_default], rtl:BOOL[out,retval] |
| `GetFileName` | 70 | 74 | 440 | 110 | decoded | HRESULT | fName:BSTR[out], rtl:BOOL[out,retval] |
| `PartToList` | 71 | 75 | 444 | 111 | partial | — | — |
| `SetMMDDir` | 72 | 76 | 448 | 112 | decoded | HRESULT | rtl:BOOL[out,retval] |

来源：`typelib-decoded-msft.json`（type index 213，签名/index）；`comtypes-typelib-crosscheck.json`（同接口，按 name+memid 对照 vtable_offset）。

### 10.6 INetArea / ITblArea 方法清单

### INetArea（IID `284f2b3d-cca3-4198-a8b1-75313038eec7`）

| 方法 | idx | memid | vtable_offset | slot | 状态 | 返回 | 参数（名称:类型[flag_names]） |
|---|---:|---:|---:|---:|---|---|---|
| `count` | 0 | 1 | 160 | 40 | decoded | HRESULT | pVal:I4[out,retval] |
| `logCount` | 1 | 2 | 164 | 41 | decoded | HRESULT | pVal:I4[out,retval] |
| `Lin` | 2 | 3 | 168 | 42 | partial | — | — |
| `nod` | 3 | 4 | 172 | 43 | partial | — | — |
| `NetAtt` | 4 | 5 | 176 | 44 | partial | — | — |
| `LinAtt` | 5 | 6 | 180 | 45 | partial | — | — |
| `NodAtt` | 6 | 7 | 184 | 46 | partial | — | — |
| `extDB` | 7 | 8 | 188 | 47 | partial | — | — |
| `SavePart` | 8 | 9 | 192 | 48 | partial | — | — |
| `CopyPart` | 9 | 10 | 196 | 49 | partial | — | — |
| `CopyAll` | 10 | 11 | 200 | 50 | partial | — | — |
| `CopyArea` | 11 | 12 | 204 | 51 | partial | — | — |
| `CopyList` | 12 | 13 | 208 | 52 | partial | — | — |
| `GetRect` | 13 | 14 | 212 | 53 | decoded | HRESULT | ri:I4[in], rc:VOID[out], rtl:I2[out,retval] |
| `GetRectLayer` | 14 | 15 | 216 | 54 | decoded | HRESULT | ni:I4[in], rc:VOID[out], layer:I2[out], rtl:I2[out,retval] |
| `GetLayer` | 15 | 16 | 220 | 55 | decoded | HRESULT | ni:I4[in], layer:I2[out,retval] |
| `GetExistFlag` | 16 | 17 | 224 | 56 | decoded | HRESULT | ni:I4[in], flg:I2[out,retval] |
| `GetAllExistNo` | 17 | 18 | 228 | 57 | partial | — | — |
| `ClearTopDat` | 18 | 19 | 232 | 58 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `GetArcAllocInfo` | 19 | 20 | 236 | 59 | partial | — | — |
| `SetArcAllocInfo` | 20 | 21 | 240 | 60 | partial | — | — |
| `Get` | 21 | 22 | 244 | 61 | partial | — | — |
| `GetInfo` | 22 | 23 | 248 | 62 | partial | — | — |
| `UpdateInfo` | 23 | 24 | 252 | 63 | partial | — | — |
| `Append` | 24 | 25 | 256 | 64 | partial | — | — |
| `Update` | 25 | 26 | 260 | 65 | partial | — | — |
| `Del` | 26 | 27 | 264 | 66 | decoded | HRESULT | ni:I4[in], rtl:BOOL[out,retval] |
| `UnDel` | 27 | 28 | 268 | 67 | decoded | HRESULT | ni:I4[in], rtl:BOOL[out,retval] |
| `GetDatLen` | 28 | 29 | 272 | 68 | decoded | HRESULT | ni:I4[in], datLen:I4[out,retval] |
| `SetAllocatedArcs` | 29 | 30 | 276 | 69 | partial | — | — |
| `GetAllocatedArcsNum` | 30 | 31 | 280 | 70 | decoded | HRESULT | arcNum:I4[out,retval] |
| `GetAllocatedArcs` | 31 | 32 | 284 | 71 | partial | — | — |
| `layer` | 32 | 33 | 288 | 72 | partial | — | — |
| `GetLength` | 33 | 34 | 292 | 73 | decoded | HRESULT | ni:I4[in], length:R8[out], rtl:BOOL[out,retval] |
| `Transform` | 34 | 37 | 296 | 74 | partial | — | — |
| `dbGetAreaDSType` | 35 | 39 | 300 | 75 | partial | — | — |
| `dbGetAreaDSName` | 36 | 40 | 304 | 76 | decoded | HRESULT | szDSN:BSTR[out], rtl:I2[out,retval] |
| `dbLockAll` | 37 | 41 | 308 | 77 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbUnlockAll` | 38 | 43 | 312 | 78 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbLockRect` | 39 | 44 | 316 | 79 | decoded | HRESULT | rc:I1[in], rtl:BOOL[out,retval] |
| `dbUnlockRect` | 40 | 45 | 320 | 80 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbGetLockRange` | 41 | 46 | 324 | 81 | decoded | HRESULT | rc:VOID[out], rtl:I2[out,retval] |
| `dbGetLockNumByOther` | 42 | 47 | 328 | 82 | decoded | HRESULT | num:I4[out,retval] |
| `dbGetLockRangeByOther` | 43 | 48 | 332 | 83 | partial | — | — |
| `dbLockSingle` | 44 | 49 | 336 | 84 | partial | — | — |
| `dbUnlockSingle` | 45 | 50 | 340 | 85 | partial | — | — |
| `dbBeginTransaction` | 46 | 51 | 344 | 86 | decoded | HRESULT | newTrans:I2[in,optional,has_default], rtl:I2[out,retval] |
| `dbRollbackTransaction` | 47 | 52 | 348 | 87 | decoded | HRESULT | rtl:I2[out,retval] |
| `dbCommitTransaction` | 48 | 53 | 352 | 88 | decoded | HRESULT | commitNow:I2[in,optional,has_default], rtl:I2[out,retval] |
| `dbCreateFieldIndex` | 49 | 54 | 356 | 89 | partial | — | — |
| `GetMapParam` | 50 | 55 | 360 | 90 | partial | — | — |
| `SetMapParam` | 51 | 56 | 364 | 91 | partial | — | — |
| `ModMapParam` | 52 | 57 | 368 | 92 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `CopyMapParam` | 53 | 58 | 372 | 93 | partial | — | — |
| `ModParam` | 54 | 59 | 376 | 94 | partial | — | — |
| `Path` | 55 | 60 | 380 | 95 | partial | — | — |
| `GetAutoGetBinDatFlag` | 56 | 61 | 384 | 96 | decoded | HRESULT | flg:I2[out,retval] |
| `SetAutoGetBinDatFlag` | 57 | 62 | 388 | 97 | decoded | HRESULT | flg:I2[in], preFlg:I2[out,retval] |
| `AppendFile` | 58 | 63 | 392 | 98 | decoded | HRESULT | fName:BSTR[in,optional,has_default], szDSN:BSTR[in,optional,has_default], szLOG:BSTR[in,optional,has_default], szPSW:BSTR[in,optional,has_default], rtl:BOOL[out,retval] |
| `GetFileName` | 59 | 64 | 396 | 99 | decoded | HRESULT | fName:BSTR[out], rtl:BOOL[out,retval] |
| `PartToList` | 60 | 65 | 400 | 100 | partial | — | — |
| `SetMMDDir` | 61 | 66 | 404 | 101 | decoded | HRESULT | rtl:BOOL[out,retval] |

来源：`typelib-decoded-msft.json`（type index 215，签名/index）；`comtypes-typelib-crosscheck.json`（同接口，按 name+memid 对照 vtable_offset）。

### ITblArea（IID `52bc6562-d49a-498c-b946-53ee613f04d6`）

| 方法 | idx | memid | vtable_offset | slot | 状态 | 返回 | 参数（名称:类型[flag_names]） |
|---|---:|---:|---:|---:|---|---|---|
| `nCount` | 0 | 1 | 124 | 31 | decoded | HRESULT | pVal:I4[out,retval] |
| `stru` | 1 | 2 | 132 | 33 | partial | — | — |
| `stru` | 2 | 2 | 132 | 33 | partial | — | — |
| `GetRcdExistFlag` | 3 | 3 | 136 | 34 | decoded | HRESULT | rcdi:I4[in], rtl:I2[out,retval] |
| `GetAllExistNo` | 4 | 4 | 140 | 35 | partial | — | — |
| `SetMMDPath` | 5 | 5 | 144 | 36 | decoded | HRESULT | mmdPath:BSTR[in], rtl:BOOL[out,retval] |
| `GetMMDPath` | 6 | 6 | 148 | 37 | decoded | HRESULT | mmdPath:BSTR[in], rtl:BOOL[out,retval] |
| `ModMMDPath` | 7 | 7 | 152 | 38 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `Get` | 8 | 8 | 156 | 39 | partial | — | — |
| `GetDef` | 9 | 9 | 160 | 40 | partial | — | — |
| `Write` | 10 | 10 | 164 | 41 | partial | — | — |
| `WriteDef` | 11 | 11 | 168 | 42 | partial | — | — |
| `GetID` | 12 | 12 | 172 | 43 | decoded | HRESULT | i:I4[in], pid:I4[out,retval] |
| `GetMaxID` | 13 | 13 | 176 | 44 | decoded | HRESULT | max_id_Val:I4[out,retval] |
| `CopyAll` | 14 | 14 | 180 | 45 | partial | — | — |
| `CopyList` | 15 | 15 | 184 | 46 | partial | — | — |
| `AppendRcd` | 16 | 16 | 188 | 47 | partial | — | — |
| `DelRcd` | 17 | 17 | 192 | 48 | decoded | HRESULT | i:I4[in], rtl:BOOL[out,retval] |
| `UnDelRcd` | 18 | 18 | 196 | 49 | decoded | HRESULT | i:I4[in], rtl:BOOL[out,retval] |
| `RepLstRcdFld0` | 19 | 19 | 200 | 50 | partial | — | — |
| `RepLstRcdFld` | 20 | 20 | 204 | 51 | partial | — | — |
| `ModLstRcdFldVal` | 21 | 21 | 208 | 52 | partial | — | — |
| `CalculateFldVal` | 22 | 22 | 212 | 53 | decoded | HRESULT | fldName:BSTR[in], calExp:BSTR[in], domainErrVal:VARIANT[in], rtl:BOOL[out,retval] |
| `dbGetAreaDSType` | 23 | 23 | 216 | 54 | partial | — | — |
| `dbGetAreaDSName` | 24 | 24 | 220 | 55 | decoded | HRESULT | szDSN:BSTR[out], rtl:I2[out,retval] |
| `dbLockAll` | 25 | 25 | 224 | 56 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbUnlockAll` | 26 | 26 | 228 | 57 | decoded | HRESULT | rtl:BOOL[out,retval] |
| `dbLockSingle` | 27 | 27 | 232 | 58 | decoded | HRESULT | i:I4[in], rtl:BOOL[out,retval] |
| `dbUnlockSingle` | 28 | 28 | 236 | 59 | decoded | HRESULT | i:I4[in], rtl:BOOL[out,retval] |
| `dbGetLockNumByOther` | 29 | 29 | 240 | 60 | decoded | HRESULT | num:I4[out,retval] |
| `dbBeginTransaction` | 30 | 30 | 244 | 61 | decoded | HRESULT | newTrans:I2[in,optional,has_default], rtl:I2[out,retval] |
| `dbRollbackTransaction` | 31 | 31 | 248 | 62 | decoded | HRESULT | rtl:I2[out,retval] |
| `dbCommitTransaction` | 32 | 32 | 252 | 63 | decoded | HRESULT | commitNow:I2[in,optional,has_default], rtl:I2[out,retval] |
| `dbCreateFieldIndex` | 33 | 33 | 256 | 64 | partial | — | — |
| `GetAutoGetBinDatFlag` | 34 | 34 | 260 | 65 | decoded | HRESULT | flg:I2[out,retval] |
| `SetAutoGetBinDatFlag` | 35 | 35 | 264 | 66 | decoded | HRESULT | flg:I2[in], preFlg:I2[out,retval] |
| `AppendFile` | 36 | 36 | 268 | 67 | decoded | HRESULT | fName:BSTR[in,optional,has_default], szDSN:BSTR[in,optional,has_default], szLOG:BSTR[in,optional,has_default], szPSW:BSTR[in,optional,has_default], rtl:BOOL[out,retval] |
| `GetFileName` | 37 | 37 | 272 | 68 | decoded | HRESULT | fName:BSTR[out], rtl:BOOL[out,retval] |
| `Get1` | 38 | 38 | 276 | 69 | partial | — | — |
| `GetAllExistNo1` | 39 | 39 | 280 | 70 | partial | — | — |
| `GetDef1` | 40 | 40 | 284 | 71 | partial | — | — |
| `dbGetAreaDSName1` | 41 | 41 | 288 | 72 | decoded | HRESULT | szDSN:VARIANT[out], rtl:I2[out,retval] |
| `GetFileName1` | 42 | 42 | 292 | 73 | decoded | HRESULT | fName:VARIANT[out], rtl:BOOL[out,retval] |

来源：`typelib-decoded-msft.json`（type index 182，签名/index）；`comtypes-typelib-crosscheck.json`（同接口，按 name+memid 对照 vtable_offset）。

`AppendFile` 三接口签名一致：BOOL 返回，fName/szDSN/szLOG/szPSW 均为 BSTR，全部 in/optional/has_default；`GetFileName` 为 BOOL、fName:PTR[out]；count/logCount 均 pc=0、返回 I4、offset=160/164（slot 40/41）。未见替换式 Load、Save 或通用 Clear；`ClearTopDat` 仅 IRegArea，意为清理拓扑数据，不等于通用 Clear。表中各项状态依据 decoded JSON；partial/unsupported 的具体未解项未推断签名。

### 10.7 Area 接口能否造区（结论）

IRegArea 名称含 Reg/Topo/Make/Build/Area 的候选方法及状态、签名详见 IRegArea 完整表（包括 UnionAtoB idx 26、UnionArc idx 25、MathAllSubreg idx 41、MathSubreg idx 42、ResetLRPolyofArcTop idx 43、ResetLinTopLRPolyNo idx 44）；逐项状态列反映签名是否 decoded。Area 接口没有替换载入、保存或造区的 decoded 方法。Area 接口只能载入/查询，不能造区，造区必须回到 `_DEditView` 或 DLL 层。

## 11. 第 18 轮：外部简报核验、Area 接口全清单与 ai 偏移追踪

### 11.1 bas60.dll 命名导出实证：_LoadAFile / _SaveAFile / _OpenArea 等 13 个符号

来源：`temp/abi/bas60.exports.txt` 的 bas60 命名导出表及反修饰记录（RVA）。以下为 ordinal、hint、RVA 和完整反修饰签名：

| ordinal | hint | RVA | 修饰名 | 反修饰签名 |
|---:|---:|---:|---|---|
| 989 | 10E | `0x038E0` | `?_LoadAFile@C60_WorkArea&#64;&#64;QAEFPAD000@Z` | `short __thiscall C60_WorkArea::_LoadAFile(char *, char *, char *, char *)` |
| 1019 | 11F | `0x03970` | `?_SaveAFile@C60_WorkArea&#64;&#64;QAEFPAD000@Z` | `short __thiscall C60_WorkArea::_SaveAFile(char *, char *, char *, char *)` |
| 1006 | 118 | `0x06510` | `?_OpenArea@C60_WorkArea&#64;&#64;QAEFFFF@Z` | `short __thiscall C60_WorkArea::_OpenArea(short, short, short, short)` |
| 990 | 10F | `0x038D0` | `?_LoadFile@C60_WorkArea&#64;&#64;QAEFXZ` | `short __thiscall C60_WorkArea::_LoadFile(void)` |
| 1024 | 122 | `0x03950` | `?_SaveFile@C60_WorkArea&#64;&#64;QAEFXZ` | `short __thiscall C60_WorkArea::_SaveFile(void)` |
| 1025 | 123 | `0x03960` | `?_SaveFileAs@C60_WorkArea&#64;&#64;QAEFXZ` | `short __thiscall C60_WorkArea::_SaveFileAs(void)` |
| 505 | 4A | `0x064D0` | `?AttachArea@C60_WorkArea&#64;&#64;QAEFF@Z` | `short __thiscall C60_WorkArea::AttachArea(short)` |
| 759 | 9E | `0x03920` | `?_AppendAFile@C60_WorkArea&#64;&#64;QAEFPAD000@Z` | `short __thiscall C60_WorkArea::_AppendAFile(char *, char *, char *, char *)` |
| 760 | 9F | `0x03910` | `?_AppendFile@C60_WorkArea&#64;&#64;QAEFXZ` | `short __thiscall C60_WorkArea::_AppendFile(void)` |
| 761 | A0 | `0x04060` | `?_AppendLin@C60_WorkArea&#64;&#64;QAEJPAXJ0@Z` | `long __thiscall C60_WorkArea::_AppendLin(void *, long, void *)` |
| 789 | A6 | `0x04E20` | `?_AppendReg@C60_WorkArea&#64;&#64;QAEJPAJJPAX@Z` | `long __thiscall C60_WorkArea::_AppendReg(void *, long, long, void *)` |
| 788 | A5 | `0x05490` | `?_AppendPnt@C60_WorkArea&#64;&#64;QAEJPAXPADF0@Z` | `long __thiscall C60_WorkArea::_AppendPnt(void *, char *, short, void *)` |
| 790 | A7 | `0x05740` | `?_AppendStruFld@C60_WorkArea&#64;&#64;QAEFFFPAVCFIELD_HEAD&#64;&#64;@Z` | `short __thiscall C60_WorkArea::_AppendStruFld(short, short, short, class CFIELD_HEAD *)` |
| 791 | A8 | `0x05940` | `?_AppendTblRcd@C60_WorkArea&#64;&#64;QAEJPAVCATT_STRU&#64;&#64;PAD@Z` | `long __thiscall C60_WorkArea::_AppendTblRcd(class CATT_STRU *, char *)` |

以上实际为 14 个导出符号。`_LoadAFile` 为 `C60_WorkArea` 成员，this 经 ECX 传递，四个显式形参均为 `char *`；修饰码 `PAD000` 对应四个指针参数，不含 `short ai`。VB 包装 `bLoadAFile` 的参数顺序不同不构成反证。

### 11.2 外部简报 9 条逐条核验结论（3 对 / 4 冲突 / 2 可静态验证）

| # | 简报主张 | 结论 | 证据 |
|---:|---|---|---|
| 1 | 无公开原厂文档 | 支持 | `docs/status/sdk.md`（2026-12-02）记载两份安装均无公开 C SDK 头文件（`.h/.idl/.tlb`）或 COFF 导入库；结论限于本机安装与本轮所述 SDK 范围。 |
| 2 | 组件真实存在（如 `MapGisMapCom.dll`） | 支持 | `Test-Path`/文件核对：`D:\GIS\mapgis67\program\MapGisMapCom.dll` 与 `D:\AI Playground\GIS\mapgis67\program\MapGisMapCom.dll` 均存在，大小均为 147456 字节。 |
| 3 | `short ai` 是工作区索引，存在 COM this 偏移处 | 部分支持，字段语义尚未定 | `bas60` `0x10019B80` 取新 ID 后传入 `0x10016FC0`；`C60_WorkArea` 方法在 `this+0x0C/0x0E` 写入 short。没有静态证据把这些字段直接命名为 `ai`，详见 11.4。 |
| 4 | `MapGISDbsCom.dll` / `MapGIS67.ocx` 等存在 | 与本机实测冲突 | 两个安装的 `program` 目录中 `MapGISDbsCom.dll` 与 `MapGIS67.ocx` 均不存在（`Test-Path` 为 False）；不能据“等”推断其他构件。 |
| 5 | `TopoCheck` 是跨代噪音 | 反驳 | `EditView.ocx` 类型库的 `_DEditView` 已实测 `TopoCheck`，idx=164、memid=191（本文件第 7 节所列），故不是仅由跨代符号造成的噪音。 |
| 6 | `LinArea.Load` 存在 | 与实测冲突 | `ILinArea` 的 55 项全集中无 `Load`；仅有文件导入方法 `AppendFile`（idx=51）。详见 11.5–11.6。 |
| 7 | `Gistopo.h` 存在 | 与搜索结果冲突 | 在 `D:\` 可见盘符范围递归搜索 `*.h` 文件内容，没有文件命中 `Gistopo`；范围限定于本机当前可访问 D 盘。 |
| 8 | `_LoadAFile(char *datName, short ai, ...)` | 与导出签名冲突 | `bas60.exports.txt` ordinal 989、RVA `0x038E0` 的反修饰签名是四个 `char *`，无 short 参数；首参路径用途是解释推测，不作为签名事实。 |
| 9 | 工作目录强依赖 `program\` | 未获静态支持 | 只读扫描 `MapEnv.exe` 的字符串未发现 `MAPGIS`、`PROGRAM`、`SLIB`、`CLIB`、`TEMP`、`PATH` 环境变量名，也未识别赋值模板；证据不足以证明其设置这些变量或工作目录强依赖。 |

### 11.3 MapEnv.exe 字符串提取与环境变量清单（未运行该程序）

对 `D:\GIS\mapgis67\program\MapEnv.exe`（16384 字节）仅进行二进制静态字符串扫描，未执行该程序。扫描结果保存于 `temp/abi/r18_mapenv_strings.txt`。可读字符串包括 `GetActiveWindow`、`GetModuleHandleA`、`GetStartupInfoA`、`KERNEL32.dll`、`MSVCRT.dll`、`USER32.dll`、`bas60.dll` 等；未检出 `MAPGIS`、`PROGRAM`、`SLIB`、`CLIB`、`TEMP`、`PATH` 作为环境变量名，亦无可确认的 `%s` 赋值模式。因此本轮可列出的环境变量清单为空，赋值模式无法从扫描到的常量推断。该结果不等同于证明程序运行时不会动态构造变量名。

### 11.4 short ai 在 this 中的候选偏移（静态推断）

依据只读反汇编 `temp/iat_impl_disasm.txt` 与 `temp/abi/bas60.disasm.txt`：

- `bOpenArea` 实现 RVA `0x19B80`（VA `0x10019B80`）调用 `0x10016C30`，其返回值留在 EAX；随后压入的调用实参顺序为 `push esi`、`push edi`、`push eax`、`push ecx`，再调用 `0x10016FC0`（VA `0x10016FC0`）。据调用栈顺序，`0x10016FC0` 的第二个栈参数为 EAX，即 `0x10016C30` 返回的新 ID。ID 以 EAX 传递，不能仅凭此处断言其内部宽度；其作为 `short` 的证据来自下述低 16 位使用及存储。
- 链表查找函数 `0x10016B90` 的已有反汇编证据显示按低 16 位 word ID 查找。`0x10016C30` 被 `bOpenArea` 当作该 ID 来源使用。
- `LoadAreaObjData` 的实际导出记录在 `temp/exp_A.txt` 是 ordinal 598、RVA `0x6490`，名称为 `?LoadAreaObjData@C60_WorkArea&#64;&#64;QAEFPAVCMapGisFile&#64;&#64;J@Z`；它**不是**派单所写的 RVA `0x6490`：该地址实际是 `SaveAreaObjData`（ordinal 626）。实际 `LoadAreaObjData` 位于 RVA `0x6470`。因此不把 `0x6490` 的字段读取误写成 LoadAreaObjData。
- RVA `0x64D0` 的 `AttachArea`（VA `0x100064D0`）先把 `0x4460` 写入 `[ecx+4]`、`[ecx+6]`，再把参数 short 写入 `[ecx+0x0E]`（指令 `0x100064E6: mov ax,word ptr [esp+4]`；`0x100064EA: mov word ptr [ecx+0Eh],ax`）。
- RVA `0x6510` 的 `_OpenArea` 在 `0x1000651E` 写入 `[this+0x06]`；成功与失败分支分别在 `0x10006530` 将零写入 `[this+0x0C]`，或在 `0x10006545` 将 `0x10016960` 的 AX 返回值写入 `[this+0x0C]`；随后 `0x10006550` 将 `0x10019B80` 返回的 AX 写入 `[this+0x0E]`，`0x10006554` 写 byte `[this+0x10]=1`。
- RVA `0x6490` 的 `SaveAreaObjData` 在 `0x10006490` 读取 `word ptr [ecx+0x0E]`，随后传给 `0x1001B9E0`；这支持 `+0x0E` 是被下游使用的 16 位状态/索引候选，但不单独证明其语义。

所核对三个代码窗口内的 `mov word ptr [this+N], ax/bx/dx` 写入汇总：`AttachArea`：`N=0x04`、`0x06`、`0x0E`（前两项写 AX 的 `0x4460`，最后一项写参数 AX）；`_OpenArea`：`N=0x06`、`0x0C`、`0x0E`（`0x0C` 分支写值，`0x0E` 写调用返回 AX）；`LoadAreaObjData` 实际 RVA `0x6470` 未见上述形式的 word 写入。注意 `_OpenArea` RVA `0x6510` 反修饰为四个 short，但可见实现直接取其中参数写 `+0x06`，再通过辅助调用/返回设置 `+0x0C`、`+0x0E`；当前静态片段不能将四个 short 与字段逐一等同。

**候选结论：**`this+0x0E` 是 `ai`/工作区索引候选（由 `AttachArea(short)` 直接写入，且 `SaveAreaObjData` 读取并使用）；`this+0x0C` 是另一个由 `_OpenArea` 辅助调用产生的 short 状态候选；`this+0x06` 是 `_OpenArea` 接收的 short 字段候选。以上均为**静态推断，需运行时确认**，不能将候选字段确定命名为 `ai`。

### 11.5 ILinArea / IPntArea / IRegArea 全方法清单

依据本文件第 10.3–10.5 节的全表及 `typelib-decoded-msft.json` 对应 type index（ILinArea 211、IPntArea 209、IRegArea 213），下列按 idx 列出方法名与状态；`partial` 项亦逐项列全，接口数据中的 `unsupported` 均为 0。

**ILinArea（55 项）**：0 `count` decoded；1 `logCount` decoded；2 `att` partial；3 `SavePart` partial；4 `CopyPart` partial；5 `CopyAll` partial；6 `CopyList` partial；7 `GetInfo` partial；8 `UpdateInfo` partial；9 `GetDatLen` decoded；10 `GetRect` decoded；11 `GetRectLayer` decoded；12 `GetLayer` decoded；13 `GetExistFlag` decoded；14 `GetAllExistNo` partial；15 `GetDimension` decoded；16 `Get` partial；17 `Append` partial；18 `Update` partial；19 `Get3D` partial；20 `Append3D` partial；21 `Update3D` partial；22 `Del` decoded；23 `UnDel` decoded；24 `Transform` partial；25 `ModParam` partial；26 `GetMapParam` partial；27 `SetMapParam` partial；28 `ModMapParam` decoded；29 `CopyMapParam` partial；30 `layer` partial；31 `GetLength` decoded；32 `Near` partial；33 `dbGetAreaDSType` partial；34 `dbGetAreaDSName` decoded；35 `dbLockAll` decoded；36 `dbUnlockAll` decoded；37 `dbLockRect` decoded；38 `dbUnlockRect` decoded；39 `dbGetLockRange` decoded；40 `dbGetLockNumByOther` decoded；41 `dbGetLockRangeByOther` partial；42 `dbLockSingle` decoded；43 `dbUnlockSingle` decoded；44 `dbBeginTransaction` decoded；45 `dbRollbackTransaction` decoded；46 `dbCommitTransaction` decoded；47 `dbCreateFieldIndex` partial；48 `extDB` partial；49 `GetAutoGetBinDatFlag` decoded；50 `SetAutoGetBinDatFlag` decoded；51 `AppendFile` decoded；52 `GetFileName` decoded；53 `PartToList` partial；54 `SetMMDDir` decoded。

**IPntArea（58 项）**：0 `count` decoded；1 `logCount` decoded；2 `att` partial；3 `extDB` partial；4 `GetRect` decoded；5 `GetRectLayer` decoded；6 `GetLayer` decoded；7 `GetExistFlag` decoded；8 `GetInfo` partial；9 `UpdateInfo` partial；10 `GetType` partial；11 `GetDatLen` decoded；12 `Get3D` partial；13 `GetPos3D` partial；14 `Append3D` partial；15 `Update3D` partial；16 `UpdatePos3D` partial；17 `Get` partial；18 `GetPos` partial；19 `Append` partial；20 `Update` partial；21 `UpdatePos` partial；22 `Del` decoded；23 `UnDel` decoded；24 `SavePart` partial；25 `CopyPart` partial；26 `CopyAll` partial；27 `GetAutoGetBinDatFlag` decoded；28 `SetAutoGetBinDatFlag` decoded；29 `CopyList` partial；30 `GetAllExistNo` partial；31 `ModParam` partial；32 `GetMapParam` partial；33 `SetMapParam` partial；34 `ModMapParam` decoded；35 `CopyMapParam` partial；36 `Transform` partial；37 `layer` partial；38 `Near` partial；39 `dbGetAreaDSType` partial；40 `dbGetAreaDSName` decoded；41 `dbLockAll` decoded；42 `dbUnlockAll` decoded；43 `dbLockRect` decoded；44 `dbUnlockRect` decoded；45 `dbGetLockRange` decoded；46 `dbGetLockNumByOther` decoded；47 `dbGetLockRangeByOther` partial；48 `dbLockSingle` decoded；49 `dbUnlockSingle` decoded；50 `dbBeginTransaction` decoded；51 `dbRollbackTransaction` decoded；52 `dbCommitTransaction` decoded；53 `dbCreateFieldIndex` partial；54 `AppendFile` decoded；55 `GetFileName` decoded；56 `PartToList` partial；57 `SetMMDDir` decoded。

**IRegArea（73 项）**：0 `count` decoded；1 `logCount` decoded；2 `Lin` partial；3 `nod` partial；4 `RegAtt` partial；5 `LinAtt` partial；6 `NodAtt` partial；7 `extDB` partial；8 `SavePart` partial；9 `CopyPart` partial；10 `CopyAll` partial；11 `CopyArea` partial；12 `CopyList` partial；13 `GetRect` decoded；14 `GetRectLayer` decoded；15 `GetLayer` decoded；16 `GetExistFlag` decoded；17 `GetAllExistNo` partial；18 `ClearTopDat` decoded；19 `Get` partial；20 `GetInfo` partial；21 `UpdateInfo` partial；22 `GetCircleNum` partial；23 `GetEdge` partial；24 `GetLongEdge` partial；25 `UnionArc` partial；26 `UnionAtoB` decoded；27 `GetDatLen` decoded；28 `Append` partial；29 `Update` partial；30 `Del` decoded；31 `UnDel` decoded；32 `Split` partial；33 `Transform` partial；34 `layer` partial；35 `GetPerimeter` decoded；36 `GetArea` decoded；37 `DistOfPntToReg` partial；38 `MinDistOfPntToReg` partial；39 `MaxDistOfPntToReg` partial；40 `Seek` partial；41 `MathAllSubreg` decoded；42 `MathSubreg` decoded；43 `ResetLRPolyofArcTop` decoded；44 `ResetLinTopLRPolyNo` decoded；45 `IsDotIn` partial；46 `CalculateArea` partial；47 `dbGetAreaDSType` partial；48 `dbGetAreaDSName` decoded；49 `dbLockAll` decoded；50 `dbUnlockAll` decoded；51 `dbLockRect` decoded；52 `dbUnlockRect` decoded；53 `dbGetLockRange` decoded；54 `dbGetLockNumByOther` decoded；55 `dbGetLockRangeByOther` partial；56 `dbLockSingle` partial；57 `dbUnlockSingle` partial；58 `dbBeginTransaction` decoded；59 `dbRollbackTransaction` decoded；60 `dbCommitTransaction` decoded；61 `dbCreateFieldIndex` partial；62 `GetMapParam` partial；63 `SetMapParam` partial；64 `ModMapParam` decoded；65 `CopyMapParam` partial；66 `ModParam` partial；67 `GetAutoGetBinDatFlag` decoded；68 `SetAutoGetBinDatFlag` decoded；69 `AppendFile` decoded；70 `GetFileName` decoded；71 `PartToList` partial；72 `SetMMDDir` decoded。

### 11.6 LinArea.Load 是否存在（结论）

`ILinArea` 的 55 个方法中没有 `Load`，也没有 `Clear`；存在的文件导入方法为 `AppendFile`（idx=51，memid=58）。三个接口均不存在名称为 `get` 且签名形式为 `(i, rcd)` 的按索引取记录方法；虽然均有名为 `Get` 的 partial 项（ILinArea idx=16、IPntArea idx=17、IRegArea idx=19），当前解码没有足够签名证据将其确认成 `(i, rcd)`。IRegArea 有 `ClearTopDat`（idx=18），但这不等于 `Clear`。结论：**LinArea.Load 不存在，简报该条与实测冲突**。

### 11.7 对 P1 的可行路径判断

本轮静态证据确认 `C60_WorkArea` 的文件加载/保存/追加成员导出真实存在，Area dispatch 接口提供 `AppendFile`，且成员对象中存在 short 字段候选；这些证据可以支撑继续按已解码 COM dispatch/导出签名收窄 P1 调用边界。它们没有证明 `ai` 的确切偏移和语义，也没有证明 `LinArea.Load` 存在；`_LoadAFile` 是四个 `char *` 的成员接口，不应据简报伪造 short 参数。`MapEnv.exe` 字符串扫描亦未证明其环境变量赋值。任何动态行为本轮均未验证。
## 12. 第 19 轮：bas60.dll ordinal 230 反汇编与 MapEnv.exe 定性订正

### 12.1 MapEnv.exe 实测导入表与字符串（34 条，无业务字符串）

依据 `temp/abi/r18_mapenv_strings.txt` 与本轮已核实的完整 PE 导入表，`D:\GIS\mapgis67\program\MapEnv.exe` 大小为 16,384 字节；字符串共 34 条，内容仅含 PE 节名、导入模块名及导入符号，没有变量名、路径、注册表键或 `.ini`/`.cfg` 文件名。导入为：`MSVCRT.dll` 13 个 C 运行时符号，`KERNEL32.dll` 的 `GetStartupInfoA`、`GetModuleHandleA`，`USER32.dll` 的 `GetActiveWindow`，以及 `bas60.dll` ordinal 230（唯一业务调用）。

### 12.2 对外部简报「MapEnv 配置环境变量」的否定结论

> **外部简报关于「通过 `MapEnv.exe` 正确配置 `MAPGIS\PROGRAM\` 环境变量」的说法已被实测否定。** 证据：`MapEnv.exe` 的完整导入表只有 `MSVCRT.dll`（13 个 C 运行时符号）、`KERNEL32.dll`（`GetStartupInfoA`、`GetModuleHandleA`）、`USER32.dll`（`GetActiveWindow`）、`bas60.dll`（ordinal 230）——**没有 `SetEnvironmentVariable`、没有 `RegSetValueEx`、没有 `WritePrivateProfile`**；全量字符串 34 条无任何业务字符串。因此「静态提取 MapEnv 设置的环境变量并在进程内注入」这一方向**已被排除**。

上述是对该 EXE 静态导入和字符串证据的结论；不把动态构造的行为当作本次实测。也没有执行 `MapEnv.exe`。

### 12.3 bas60.dll ordinal 230（RVA 0x3ED60）函数边界与 ABI

导出表记录 ordinal 230 的 RVA 为 `0x3ED60`（VA `0x1003ED60`）。在 `temp/abi/p2/bas60.nobytes.txt` 中，从该地址开始至首个满足 nop 边界条件的返回指令，函数范围为 `[0x1003ED60, 0x1003EE50)`：末条指令 `0x1003EE48: ret 4`，其后 `0x1003EE4B` 至 `0x1003EE4F` 为连续 nop 填充；紧邻下一个代码入口 `0x1003EE50`。此范围内仅有一个出口：

| 出口地址 | 指令 | 被调用者清理的参数栈字节 | ABI 判定 |
|---|---|---:|---|
| `0x1003EE48` | `ret 4` | 4 | 32 位 x86 栈传递，单个 4 字节显式参数，由被调用者清栈；按 `__stdcall` 清栈形式判定。没有证据支持 `thiscall`（未见以 ECX 传入对象参数）。 |

函数入口先以 `sub esp,944h` 建立大型局部栈帧并保存 ESI；内部调用若干 `0x100xxxxx` 地址的辅助例程，最终将辅助调用结果置于 EAX 后返回。静态可确认它执行一个带一个栈参数的初始化/构造类辅助流程，并在 `0x1003EE3C` 写入局部/返回对象内存 `[eax+4]`，返回 EAX。现有证据不足以为这个 NONAME 导出命名或确认更具体的业务语义；这里不将推断冒充导出名称。

### 12.4 ordinal 230 的副作用判定（写 MCONFIG / 写注册表 / 只改内部全局）

在上述函数边界内没有 `CreateFileA`、`WriteFile`、`fopen`、`fwrite` 调用，也没有 `MCONFIG` 或 `.GIS` 字面量引用；没有 `RegSetValueExA`、`RegCreateKeyExA`、`RegOpenKeyExA` 调用。虽然 `bas60.dll` 的全模块导入表含有文件/注册表 API，ordinal 230 这段代码的调用指令全部为对模块内地址的直接 `call`，没有对这些 API 的 IAT 间接调用。因此本函数范围内无证据表明它写入 `MCONFIG.GIS` 或注册表。

本函数范围内未出现 `mov dword ptr ds:[1008xxxxh], ...` 或其他对 `ds:[...]` 绝对全局地址的写入，故不能判定为写 bas60 内部全局；可见内存写入仅为 `0x1003EE3C: mov dword ptr [eax+4],ecx`，属于寄存器寻址对象字段写，不是 `ds:[...]` 全局写点。

`bas60.dll` 导入表确有 `basroot.dll`（IAT 起始地址 `0x1007AD84`），其表中有一批 ordinal-only 导入；但没有名为 `rt_SetSysDir`、`rt_SetEnv` 或 `rt_ModEnvFile` 的符号记录。ordinal 230 的函数体内没有对 `basroot.dll` IAT 的间接 `call`，全部调用均为直接模块内调用。因 ordinal-only 项无法仅凭此导入清单与这三个名字建立对应关系，结论限于：本函数没有可见的 basroot IAT 调用，不能据此声称调用了上述接口。

综合可见指令，本函数是带一个 4 字节栈参数、调用内部辅助例程的初始化/构造类过程；它不是静态证据支持的配置文件写入、注册表写入或全局变量设置函数。辅助函数自身的副作用不由该函数边界内的指令单独证明。

### 12.5 它写的全局变量清单（含指令地址）

| 地址 | 被写地址 | 指令 | 判定 |
|---|---|---|---|
| 无 | 无 | 函数范围内未发现 `ds:[...]` 绝对地址写指令 | 没有可列出的 bas60 全局变量写点 |

唯一可见的数据写入是 `0x1003EE3C: mov dword ptr [eax+4],ecx`，目标是由 EAX 指向对象的偏移 `+4` 字段，不是绝对全局地址；故不计入全局变量地址清单。

### 12.6 GetActiveWindow 的作用判定

`MapEnv.exe` 的导入表含 `USER32.dll!GetActiveWindow`，但 ordinal 230 函数体内没有该函数的 IAT 调用。`bas60.dll` 自身的导入表也含 `GetActiveWindow` 与 `MessageBoxA`，但本函数边界内二者均未调用；因此没有证据表明 ordinal 230 将 `GetActiveWindow` 返回值作为 `MessageBoxA` 父窗口。该父窗口用途不能归于此函数。

### 12.7 对 P1 的意义

MapEnv 静态证据排除了「由该程序设置环境变量」作为 P1 的可复用依据。ordinal 230 的已见 ABI 是单个 4 字节栈参数、被调用者清理 4 字节；现有静态代码只支持其执行内部初始化/构造类辅助流程，不支持将其解释为写 `MCONFIG.GIS`、注册表或 bas60 全局配置。不得由此推导未观察到的运行时行为。
