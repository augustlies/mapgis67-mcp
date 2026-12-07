# P1 阶段一：C60_WorkArea 与链表节点的对象模型（REA 证据版）

日期：2026-12-06（Asia/Shanghai）。本文只做取证与结构判定，不改源码、不跑 exe、不调用任何原生函数。
所有地址均为 **bas60.dll A 版（SHA-256 `440FC0D0…0BBA2B`，`D:\GIS\mapgis67\program\bas60.dll`）** 的 `0x10000000` 基址地址；该版本就是 `worker_runtime._mapgis_root()` 实际加载、也是 REA 反编译所用的版本（见 `docs/v2-p1-abi-notes.md` §14.5）。
证据分级：**实证**＝PE 导出表 / REA 伪代码 / 已有日志原文；**推断**＝由实证导出的解释，均单独标注。

---

## 0. 三个必答问题的结论（先给答案）

| 问题 | 结论 | 证据等级 |
|---|---|---|
| 「拓扑函数走 `FUN_10016b90(id)` 只拿到字段全零的空壳链表节点」是否真实存在？ | **半真半假。** “走 ID 查表”是真实的；“空壳/全零”不成立。节点在创建时就写入 ID/槽位/类型/名称，载入后还有计数与文件对象指针。之所以看起来全零，是**用 C60_WorkArea 的偏移去读节点**：`+4/+6` 是 prev 指针的高低半字、`+0xC/+0xE` 是载入前为 0 的计数字段。旧结论已在 r39 被 `node_is_empty=false` 纠正（`docs/v2-p1-capi-postmortem.md` §3.1）。 | 实证（REA + r39） |
| `_LoadAFile` 对节点返回 0、对 tmp 返回 1 的真实原因 | `_LoadAFile` 只把 `*(short*)(this+0x0E)` 当 **ai** 去查表。tmp 是 C60_WorkArea，`_OpenArea` 已把 ai 写进 `+0x0E`（=1）→ 查到节点 → 载入返回 1。节点本身在 `+0x0E` 放的是计数字段（载入前 0、载入后被置 -1），不是 ai → `FUN_10016b90(0/-1)` 返回 NULL → `_LoadAFile` 直接 return 0。**不是“节点没数据”，是把节点当门面对象用了。** | 实证 |
| 对象模型不匹配是否成立 | **成立，但要改写表述。** A（3959 字节节点）与 B（调用方 C60_WorkArea，只用前 0x11 字节）不可互换；但两者不是无关，而是 **B+0x0E(ai) → A+0x00(ID)** 的严格句柄关系。拓扑层是 **按 ID 的 C API**，不是按对象指针。 | 实证（结构）/ 推断（拓扑槽位语义） |

---

## 1. 证据基线与复现命令

### 1.1 版本基线（实证）

| 项 | 值 |
|---|---|
| 运行时/REA 基线 | bas60 A 版 `440fc0d0c1ace6fc222cbdebfab600ed4b1f9eb56e8e98db4928f4f3690bba2b`，`D:\GIS\mapgis67\program\bas60.dll` |
| Topo60 | `55dae2f72b67d04dbf78791cfd3fe1c4ee65dc93455a325902979de104363ef1`（REA 与安装一致） |
| 另一份 bas60 | B 版 `680029d3…50ee24`，`D:\AI Playground\GIS\mapgis67\program\bas60.dll`；导出 RVA 普遍比 A 版 **-0x20**。**不要拿 B 版地址做运行时内存直读。** |

复现：

```text
$ sha256sum "/d/GIS/mapgis67/program/bas60.dll" "/d/AI Playground/GIS/mapgis67/program/bas60.dll"
440fc0d0c1ace6fc222cbdebfab600ed4b1f9eb56e8e98db4928f4f3690bba2b  /d/GIS/mapgis67/program/bas60.dll
680029d3ed7a04338a6799f1e16cab30d6e421d13e3d8c66bbeccb057a50ee24  /d/AI Playground/GIS/mapgis67/program/bas60.dll

$ python -c "import json;print(json.load(open('temp/rea-decomp/bas60/decompile-index.json'))['target_sha256'])"
440fc0d0c1ace6fc222cbdebfab600ed4b1f9eb56e8e98db4928f4f3690bba2b
```

A 版 PE 导出表与 REA 地址逐条一致（实证，直接用 PE 导出目录解析）：

```text
A rva=0x38d0 va=0x100038d0 ord=990 ?_LoadFile@C60_WorkArea@@QAEFXZ
A rva=0x38e0 va=0x100038e0 ord=989 ?_LoadAFile@C60_WorkArea@@QAEFPAD000@Z
A rva=0x4060 va=0x10004060 ord=761 ?_AppendLin@C60_WorkArea@@QAEJPAXJ0@Z
A rva=0x5bb0 va=0x10005bb0 ord=877 ?_GetLinNum@C60_WorkArea@@QAEFPAJ0@Z
A rva=0x64d0 va=0x100064d0 ord=505 ?AttachArea@C60_WorkArea@@QAEFF@Z
A rva=0x64f0 va=0x100064f0 ord=512 ?DetachArea@C60_WorkArea@@QAEFXZ
A rva=0x6510 va=0x10006510 ord=1006 ?_OpenArea@C60_WorkArea@@QAEFFFF@Z
```

### 1.2 伪代码来源

```text
python temp/rea_lookup.py bas60 _OpenArea --show
python temp/rea_lookup.py bas60 _LoadAFile --show
python temp/rea_lookup.py bas60 _AppendLin --show
python temp/rea_lookup.py bas60 _GetLinNum --show
python temp/rea_lookup.py bas60 AttachArea --show
python temp/rea_lookup.py bas60 0x10016b90 --show
python temp/rea_lookup.py bas60 0x1002ef20 --show
```

### 1.3 关于 `bOpenArea`

- `vbW60Area.dll::bOpenArea`（#133，RVA `0x3270`）**不在本轮 REA 批次**（只导出了 bas60 / Topo60），没有它的伪代码；它是交互式 GUI 包装，`bOpenArea(1,0)` 会弹“打开文件”模态框（`docs/v2-p1-capi-postmortem.md` §6）。
- **bas60 自己也有一个 C 级 `bOpenArea`（ordinal 16，A 版 RVA `0x19B80` = `FUN_10019b80`）**，它才是 `_OpenArea` 内部真正调用的内核，伪代码完整可得，见 §3.3。本文讨论的都是这个。

---

## 2. 两个对象的结构对照表

### 2.1 对象 B：调用方 `C60_WorkArea`（门面/句柄）

调用方分配 `0x4000` 字节（r39 快照实证），但实际只用到前 `0x11` 字节。
构造器：`0x10003850`（`??0C60_WorkArea@@QAE@XZ`）；拷贝构造：`0x10003760`；析构：`0x10003880`。

| 偏移 | 类型 | 含义 | 证据函数 | 伪代码摘录 |
|---:|---|---|---|---|
| `+0x00` | `void*` | vtable 指针 | `0x10003850` | `*(undefined ***)this = &_vftable_;` |
| `+0x04` | `short` | 当前/源数据版本（6.7=`0x4460`）；`_Cvt_Lin` 用 `>0x445f` 判定新旧格式 | `0x10003850`、`0x10003a90` | `*(undefined2 *)(this + 4) = 0x4460;` / `if (0x445f < *(short *)(this + 4))` |
| `+0x06` | `short` | 目标版本，由 `_OpenArea` 第 3 参数写入；与 `+0x04` 相等时 `_AppendLin` 走免转换快路径 | `0x10006510`、`0x10004060` | `*(short *)(this + 6) = param_3;` / `if (*(short *)(this + 4) == *(short *)(this + 6))` |
| `+0x08` | `void*` | 坐标转换临时缓冲区（`_Cvt_Lin` 分配/释放） | `0x10003a90` | `*(double **)(this + 8) = pdVar1;` |
| `+0x0C` | `short` | `_OpenArea` 在调用方传入无效槽位时新分配的槽号；复用有效槽位时为 0 | `0x10006510` | `*(short *)(this + 0xc) = (short)_param_1;` |
| `+0x0E` | `short` | **ai：工作区 ID**。所有成员函数靠它查节点 | `0x10006510`、`0x100038e0`、`0x10005bb0` | `*(short *)(this + 0xe) = sVar1;` / `FUN_10050020(*(short *)(this + 0xe), …)` |
| `+0x10` | `byte` | `is_open`：`_OpenArea` 置 1；`AttachArea`/`DetachArea` 置 0 | `0x10006510`、`0x100064d0`、`0x100064f0` | `this[0x10] = (C60_WorkArea)0x1;` |

构造器原文（`0x10003850`）：

```c
*(undefined ***)this = &_vftable_;
*(undefined2 *)(this + 0xc) = 0;
*(undefined4 *)(this + 8) = 0;
*(undefined2 *)(this + 4) = 0x4460;
*(undefined2 *)(this + 6) = 0x4460;
*(undefined2 *)(this + 0xe) = 0;
this[0x10] = (C60_WorkArea)0x0;
```

### 2.2 对象 A：全局链表节点（真正的数据载体）

由 `FUN_10016fc0`（A 版 `0x10016fc0`）创建：`operator_new(0xF77)`=3959 字节，先全零（989 个 dword + 2 字节 + 1 字节），再按参数写字段，最后头插/尾插进全局链表。
链表头 `DAT_1008d898`（A 版 `0x1008D898`），节点数 `DAT_1008d89c`，槽位表 `DAT_1008d8a4`（stride `0xDA`），槽位容量 `DAT_1008d878`。

| 偏移 | 类型 | 含义 | 证据函数 | 伪代码摘录 |
|---:|---|---|---|---|
| `+0x00` | `short` | **节点 ID = ai**（新 ID 由 `FUN_10016c30` 取“当前最大+1”） | `0x10016fc0`、`0x10016c30` | `*(short *)piVar9 = (short)param_2;` |
| `+0x02` | `short` | 槽位号（1 基，`DAT_1008d8a4` 下标） | `0x10016fc0`、`0x10016cf0` | `*(short *)((int)piVar9 + 2) = sVar5;` / `if (puVar1[1] == param_1)` |
| `+0x04` | `void*` | 链表 prev | `0x10016fc0` | `piVar9[1] = (int)local_118;` |
| `+0x08` | `void*` | 链表 next（`FUN_10016b90` 沿它遍历） | `0x10016fc0`、`0x10016b90` | `psVar1 = *(short **)(psVar1 + 4);` |
| `+0x0C` | `int` | 子区/派生链计数或哨兵；载入成功后 `+0xC/+0xE` 两个 short 都被置 `-1` | `0x1001bfe0`、`0x10050020` | `psVar3[6] = -1; psVar3[7] = -1;` / `*(int *)(psVar2 + 6) < 1` |
| `+0x10` | `short` | 子区/派生区 ID；>0 时按它继续查下一节点 | `0x1001bfe0`、`0x10050020` | `if (0 < psVar3[8]) { …; psVar3[8] = 0; }` |
| `+0x143` | `int` | 未落盘/编辑缓冲标志；非 0 时取“先 flush”分支 | `0x1000b910`、`0x1000bd50` | `if (*(int *)((int)psVar3 + 0x143) == 0)` |
| `+0x760` | `char[]` | 临时文件路径（`_splitpath` 结果） | `0x10016fc0` | `_splitpath(pcVar19, … , (char *)(piVar9 + 0x1d8), …)` |
| `+0x7E0` | 64 B | 清零区 | `0x10016fc0` | `piVar20 = piVar9 + 0x1f8; … *piVar20 = 0;` |
| `+0x9C0..0xABF` | 256 B | 初始化为 `-1` 的 0x40 个 dword | `0x10016fc0` | `piVar20 = piVar9 + 0x270; … *piVar20 = -1;` |
| `+0xAC0` | `int` | `geomap.dic` 记录下标 | `0x10016fc0`、`0x1002ef20` | `FUN_1002ef20((short)piVar9[0x2b0], (undefined2 *)((int)piVar9 + 0xac2));` |
| `+0xAC2` | `byte[11]` | 从 `geomap.dic` 读出的 11 字节记录（下标×`0xB`，第 11 字节置 0） | `0x1002ef20` | `_llseek(uVar4, param_1 * 0xb, 0); _lread(uVar4, param_2, 0xb); *(undefined1 *)((int)param_2 + 10) = 0;` |
| `+0xACD` | `byte` | **区类型码**（0=WL，1=WT，2=WP；另见 4/5/6 分支） | `0x10016fc0`、`0x1001bfe0` | `*(char *)((int)piVar9 + 0xacd) = (char)param_3;` |
| `+0xACE` | `short` | 同一类型码的 short 副本 | `0x10016fc0` | `*(short *)((int)piVar9 + 0xace) = param_3;` |
| `+0xAD0` | `short` | 由 `FUN_10015850()` 返回的类型附加码 | `0x10016fc0` | `*(undefined2 *)(piVar9 + 0x2b4) = uVar7;` |
| `+0xAD6` | `int` | 与文件对象 `+0xE63` 配对同步的值 | `0x1000b910` | `*(undefined4 *)(*(int *)((int)psVar3 + 0xe63) + 10) = *(undefined4 *)(psVar3 + 0x56b);` |
| `+0xAFE` | `char[]` | 名称/别名串（按名查区时逐字节比较） | `0x10016df0` | `puVar4 = puVar2 + 0x57f;` |
| `+0xE5F` | `void*` | WT（类型 1）的文件对象指针 | `0x1000b910`、`0x1000bd50` | `piVar5 = *(int **)((int)psVar2 + 0xe5f);` |
| `+0xE63` | `void*` | WL（类型 0/5/6）的文件对象指针 | 同上 | `piVar5 = *(int **)((int)psVar3 + 0xe63);` |
| `+0xE67` | `void*` | WP（类型 2/4）的文件对象指针 | 同上 | `piVar5 = *(int **)((int)psVar3 + 0xe67);` |
| `+0xEB7` | `byte` | 状态位。`&0x1E != 0` 时载入/修改类函数直接拒绝；`&0xE1` 清零 | `0x10016fc0`、`0x1001bfe0`、`0x1001ae50` | `*(byte *)((int)piVar9 + 0xeb7) = *(byte *)((int)piVar9 + 0xeb7) & 0xe1;` / `if ((*(byte *)((int)psVar3 + 0xeb7) & 0x1e) != 0) return …;` |

### 2.3 两者的唯一关联

```text
C60_WorkArea(B) +0x0E  ──ai(short)──►  FUN_10016b90(ai)  ──►  节点(A) +0x00(ID)
                                                        └──►  A+0xACD 类型、+0xE63 等文件对象
```

- B 里没有任何指向 A 的指针；A 里也没有回指 B 的指针（r39 快照同样结论）。
- 所有 `C60_WorkArea` 成员都先 `FUN_10016b90(*(short*)(this+0x0E))` 再干活，实例：
  - `_GetLinNum` `0x10005bb0`：`uVar1 = FUN_10050020(*(short *)(this + 0xe), param_1, param_2);`
  - `_LoadAFile` `0x100038e0`：`FUN_1001bfe0(param_1, CONCAT22(…, *(undefined2 *)(this + 0xe)), …)`
  - `_AppendAFile` `0x10003920`、`_SaveAFile` `0x10003970`、`_SaveFile` `0x10003950`、`_IsOpenArea` `0x10003a70` 同样只取 `+0x0E`。

---

## 3. 关键链路与伪代码摘录

### 3.1 `FUN_10016b90`：ID → 节点（查表）

```c
short * FUN_10016b90(short param_1)
{
  if (param_1 < 1) return (short *)0x0;                 // 0/负数直接 NULL
  EnterCriticalSection(&DAT_1008d880);
  psVar1 = DAT_1008d8a0;
  if (param_1 == DAT_1008c2c8) return psVar1;           // 上次命中的缓存
  psVar1 = DAT_1008d898;                                // 链表头
  while (1) {
    DAT_1008d8a0 = psVar1;
    if (psVar1 == 0) { DAT_1008c2c8 = 0xffff; return 0; }
    if (*psVar1 == param_1) break;                      // 比较 +0x00 的 short ID
    psVar1 = *(short **)(psVar1 + 4);                   // next 在 +0x08
  }
  DAT_1008c2c8 = param_1;
  LeaveCriticalSection(&DAT_1008d880);
  return psVar1;
}
```

**要点**：返回 NULL 是“ID 无效/未建节点”，不是“节点字段为零”。ID 有效时返回的就是 `FUN_10016fc0` 建好的完整节点。

### 3.2 `_OpenArea` → `bOpenArea` → `FUN_10016fc0`：建节点并拿到 ai

`_OpenArea`（`0x10006510`，`__thiscall (this, short, short, short)`，`ret 0Ch`）：

```c
*(short *)(this + 6) = param_3;                 // 目标版本
sVar1 = FUN_1001d7a0(param_1);                  // 1..DAT_1008d878 内返回 1
if (sVar1 == 0) {                               // 槽位无效 → 新分配
  _param_1 = FUN_10016960(0);
  *(short *)(this + 0xc) = (short)_param_1;
} else {
  *(undefined2 *)(this + 0xc) = 0;              // 复用已有槽位
}
sVar1 = FUN_10019b80(_param_1, param_2);        // ← bas60 bOpenArea(#16)
*(short *)(this + 0xe) = sVar1;                 // ai
this[0x10] = (C60_WorkArea)0x1;                 // is_open
return sVar1;
```

`bOpenArea`（bas60 #16 `0x10019b80`，`__cdecl`，2 参）：

```c
undefined2 FUN_10019b80(undefined4 param_1, short param_2)
{
  uVar4 = 0;
  if (param_2 < 0) {                            // 负数 = 带访问标志的类型写法
    param_2 = -1 - param_2;
    switch (param_2) { case 0: uVar4 = 0x128; case 1: uVar4 = 2; case 2: case 4: uVar4 = 0x168; }
  }
  uVar2 = FUN_10014680(param_2);                // 类型表校验
  if ((short)uVar2 == 0) return 0;
  pCVar3 = (CATT_STRU *)FUN_10016c30(extraout_ECX);   // 新 ID = 当前最大 + 1
  uVar1 = FUN_10016fc0(param_1, pCVar3, param_2, uVar4); // (槽位, 新ID, 类型, 访问标志)
  return uVar1;                                 // 返回的就是 ai
}
```

`FUN_10016fc0` 建节点（`0x10016fc0`）关键段：

```c
piVar9 = operator_new(0xf77);                   // 3959 字节
for (iVar22 = 0x3dd; iVar22 != 0; iVar22--) *piVar20++ = 0;   // 全零
*(undefined2 *)piVar20 = 0; *(undefined1 *)((int)piVar20 + 2) = 0;
*(short *)((int)piVar9 + 2) = sVar5;            // +0x02 槽位
*(short *)piVar9 = (short)param_2;              // +0x00 ID
…
*(short *)((int)piVar9 + 0xace) = param_3;      // +0xACE 类型
*(char  *)((int)piVar9 + 0xacd) = (char)param_3;// +0xACD 类型
*(byte  *)((int)piVar9 + 0xeb7) &= 0xe1;        // +0xEB7 状态位
FUN_1002ef20((short)piVar9[0x2b0], (undefined2 *)((int)piVar9 + 0xac2)); // 读 geomap.dic
…
if (local_118 == 0) { DAT_1008d898 = piVar9; piVar9[1] = 0; piVar9[2] = (int)local_120; }
else { local_118[2] = (int)piVar9; piVar9[1] = (int)local_118; … }       // 挂链
_DAT_1008d89c = _DAT_1008d89c + 1;
return CONCAT11(local_108._1_1_, (byte)local_108);   // 返回低 16 位 = param_2 = ID
```

> 结论（实证）：`_OpenArea.ret == B+0x0E == 节点+0x00`。三者必须是同一个 short。

### 3.3 `_LoadAFile` → `FUN_1001bfe0`：载入

```c
// _LoadAFile 0x100038e0
uVar1 = FUN_1001bfe0(param_1, (CATT_STRU *)CONCAT22((short)((uint)this >> 0x10),
                          *(undefined2 *)(this + 0xe)), param_2, param_3, param_4);
```

```c
// FUN_1001bfe0 0x1001bfe0（第 2 参数的真实内容就是 ai 的低 16 位）
psVar3 = FUN_10016b90((short)param_2);
if (psVar3 == (short *)0x0) return 0;                        // ← 节点用法返回 0 的位置
if ((*(byte *)((int)psVar3 + 0xeb7) & 0x1e) != 0) return …;  // 已占用/已打开
switch (*(undefined1 *)((int)psVar3 + 0xacd)) {
  case 0: case 5: case 6: FUN_100592d0(psVar3); break;       // WL 载入内核
  case 1: FUN_1005a430(psVar3); break;                       // WT
  case 2: FUN_1005ad50();                                    // WP
}
…
psVar3[6] = -1; psVar3[7] = -1;                              // +0x0C/+0x0E 置 -1
if (0 < psVar3[8]) { FUN_1001a780(…); psVar3[8] = 0; }       // +0x10 子区
```

### 3.4 `_GetLinNum` → `FUN_10050020`：取线数

```c
// _GetLinNum 0x10005bb0
uVar1 = FUN_10050020(*(short *)(this + 0xe), param_1, param_2);
```

```c
// FUN_10050020 0x10050020
psVar2 = FUN_10016b90(param_1);
while (1) {
  if (psVar2 == 0) return 0;
  if ((psVar2[8] < 1) || (*(int *)(psVar2 + 6) < 1)) break;   // +0x10 / +0x0C 守卫
  psVar2 = FUN_10016b90(psVar2[8]);
}
cVar1 = *(char *)((int)psVar2 + 0xacd);
if (cVar1 == 0 || cVar1 == 2 || cVar1 == 4) {
  if (*(int *)((int)psVar2 + 0x143) != 0) return FUN_10059210(psVar2, param_2, param_3);
  if (param_2 != 0) *param_2 = *(undefined4 *)(psVar2 + 0x569);   // 线数
  if (param_3 != 0) { psVar2 = *(short **)(psVar2 + 0x56b); *param_3 = psVar2; }
  return 1;
}
```

### 3.5 `_AppendLin` 与 `_Cvt_Lin`：`+0x04/+0x06` 是版本号

```c
// _AppendLin 0x10004060
if (*(short *)(this + 4) == *(short *)(this + 6)) {           // 同版本 → 免转换
  lVar2 = FUN_1001e5f0(*(short *)(this + 0xe), param_1, param_2, (int)param_3, 2);
  return lVar2;
}
sVar1 = _Cvt_Lin(this, param_1, param_2, (void **)&param_2, 1);   // 异版本 → 转换
…
sVar1 = (** (code **)(*(int *)this + 8))(param_3, CONCAT22(extraout_var, *(undefined2 *)(this + 6)));
```

```c
// _Cvt_Lin 0x10003a90
if (0x445f < *(short *)(this + 4)) {
  if (0x445f < *(short *)(this + 6)) goto LAB_10003ab5;      // 新→新：不转换
  …
}
if (0x445f < *(short *)(this + 6)) { … }                      // 旧→新
// 旧格式点 8 字节（float×2），新格式 16 字节（double×2）
```

`_SaveFile`/`_SaveFileAs`/`_SaveAFile` 都显式传 `0x4460`：

```c
uVar1 = FUN_1001d4a0((CATT_STRU *)CONCAT22(…, *(undefined2 *)(this + 0xe)), 0x4460);
uVar1 = FUN_1001ced0(…, param_1, 0x4460, param_2, param_3, param_4);
```

> 推论（推断，可证伪）：`_OpenArea` 第 3 参数应传 `0x4460`。现有探针按 `(1, area_type, 0)` 调用（`docs/v2-p1-capi-postmortem.md` §8），即 `B+0x06=0`，会被 `_Cvt_Lin` 当成“新→旧”目标版本。验证方法：`_OpenArea(1,0,0x4460)` 后 `B+0x06==0x4460`；再调 `_AppendLin` 时断点 `0x10003a90` 不应命中。

### 3.6 `AttachArea` / `DetachArea`：只写字段，不建节点

```c
// AttachArea 0x100064d0 (ret 4)
this[0x10] = (C60_WorkArea)0x0;
*(undefined2 *)(this + 4) = 0x4460;
*(undefined2 *)(this + 6) = 0x4460;
*(short *)(this + 0xe) = param_1;        // 直接把调用方给的 ai 写进去
return param_1;

// DetachArea 0x100064f0
// 同上去掉 param_1，只把 +0x10 清 0、+0x04/+0x06 置 0x4460
```

> 这解释了一个坑：`AttachArea(B, id)` 只是把 id 写进 B，**不会创建/校验节点**；id 不存在时后续所有方法都会查表失败。

### 3.7 `FUN_1002ef20`：读 `geomap.dic` 的 11 字节记录

```c
iVar2 = FUN_1003ed20();                       // 取 MapGIS 目录
… 拼出 <dir>\geomap.dic …
uVar4 = _lopen(local_80, 0);
if ((int)uVar4 < 0) return uVar4 & 0xffff0000;
_llseek(uVar4, param_1 * 0xb, 0);             // 下标 × 11
_lread(uVar4, param_2, 0xb);                  // 读 11 字节
_lclose(uVar4);
*(undefined1 *)((int)param_2 + 10) = 0;       // 第 11 字节截断
return 1;
```

> 它不是“查节点”，是节点初始化时按 `+0xAC0` 的下标取名称记录，写入 `+0xAC2`。

---

## 4. 三个问题的完整论证

### 4.1 「空壳节点」是读法错误，不是节点为空

**实证链：**

1. 节点创建时写入：`+0x00` ID、`+0x02` 槽位、`+0xACD/+0xACE` 类型、`+0xEB7` 状态位、`+0xAC2` 名称记录、`+0x760` 临时路径（`0x10016fc0`）。
2. 节点载入后写入：`+0x0C/+0x0E = -1`、类型相关文件对象指针 `+0xE5F/+0xE63/+0xE67`（`0x1001bfe0` 及其分派函数）。
3. r39 快照：`node_is_empty=false`，`+0xAC0` 附近有 GBK 中文内容（`docs/v2-p1-capi-postmortem.md` §3.1）。
4. 用 B 的偏移读 A：`+0x04/+0x06` 是 prev 指针的两个半字（单节点时为 0），`+0x08` 是 next（0），`+0x0C/+0x0E` 载入前为 0，`+0x10` 为 0 → **看起来“全零”**。这正是旧判断的来源。

**结论：** “拓扑拿到的节点是空壳”不成立；真实失败模式只有两种——**ID 传错 → 查表 NULL**，或**把节点指针当 `this` 传给成员函数 → `this+0x0E` 不是 ai → 查表 NULL**。两种都表现为“所有方法返回 0”，不是“节点字段为零”。

### 4.2 `_LoadAFile` 返回 0 / 1 的机制

| 传入的 `this` | `*(short*)(this+0x0E)` | `FUN_10016b90` | 返回 |
|---|---:|---|---:|
| 节点 A（r37 的 `node+0x0E=0`） | 0 | NULL（`param_1 < 1` 直接返回 0） | 0 |
| 载入过的节点 A（`+0x0E` 被置 `-1`） | `-1` | NULL | 0 |
| C60_WorkArea B（`_OpenArea` 后） | ai（如 1） | 命中节点 | 1（载入成功） |

> 这就是“对节点返回 0、对 tmp 返回 1”的全部原因：**`_LoadAFile` 的入口判据是 `this+0x0E` 能不能查到节点**，与节点里有没有数据无关。

### 4.3 从 .wl 到可造区状态：必需初始化序列（每步带判据）

以下按 C++ 门面路线给出（32 位宿主现有 `native_verify` 就是这条路）。`type`：WL=0、WT=1、WP=2；`ai` 一律用 `B+0x0E` 的 short。

| # | 调用 | 为什么必需 | 判据（全部为真才进入下一步） |
|---:|---|---|---|
| 0 | 载入 basroot/bas60、注入 GISENV | 既有 P0 能力 | 模块基址已知；`rt_LoadEnv` 补丁生效（沿用现有探针） |
| 1 | `C60_WorkArea::C60_WorkArea(B)`（`0x10003850`） | 建立 vtable 与 `+0x04/+0x06` 版本字段；后续虚调用依赖 `+0x00` | `*(void**)B == bas60_base+0x7B424`；`*(short*)(B+4)==*(short*)(B+6)==0x4460`；`B[0x10]==0` |
| 2 | `_OpenArea(B, 0, type, 0x4460)`（`0x10006510`） | 分配槽位、创建节点、把 ai 写进 `B+0x0E`；没有它所有方法查表 NULL | `ret >= 1`；`ret == *(short*)(B+0x0E)`；`B[0x10]==1`；`*(short*)(B+6)==0x4460`；`FUN_10016b90(ai) != 0`；`node+0x00 == ai`；`node+0xACD == type` |
| 3 | `_LoadAFile(B, wl_path, "", "", "")`（`0x100038e0`） | 把 .wl 读进节点，建类型对应的文件对象与计数 | `ret == 1`；`node+0xEB7 & 0x1E == 0`；类型对象指针非空（WL→`+0xE63`，WT→`+0xE5F`，WP→`+0xE67`）；`_GetLinNum(B,&n,&m) >= 1` 且 `n>0` |
| 4 | 拓扑：`AutoLinkLine(ai, …)` / `_Topo(ai, …)` / `_AutoMakeRegion(ai, …)` | 真正造区 | 调用前再确认 `FUN_10016b90(ai) != 0`、`node+0x143 == 0`、类型对象指针非空 |

补充（实证，bas60 侧）：Topo60 的 C 导出通过 ordinal 调 bas60，**被调函数第一件事就是 `FUN_10016b90(短整型 ID)`**：

- `Ordinal_175` = `FUN_10050020`（取线数）——`_AutoMakeRegion` 开头 `Ordinal_175(param_1, …)`，`param_1` 就是 ID；线数 <1 直接返回 0。
- `Ordinal_88` = `FUN_1001ae50(id, byte)`：`psVar2 = FUN_10016b90(param_1); if (!psVar2) return 0;`
- `Ordinal_6` = `FUN_1001aec0(id)`、`Ordinal_98` = `FUN_1000b910(id,…)`、`Ordinal_105` = `FUN_1000bd50(id,…)`、`Ordinal_768` = `FUN_10019c50(id,…)` 同样以 `FUN_10016b90(param_1)` 开头。

> 所以“拓扑走 ID 查表”成立；**传的必须是 ai，不是 B 指针、更不是 A 指针**。

---

## 5. 给二进制线的最小验证规格（每步记录什么）

在 32 位非 NX 宿主里，按 §4.3 走，每步落盘以下快照（JSON）：

1. `B[0x00..0x20]` 十六进制；`vtable` 与 `bas60_base+0x7B424` 比较。
2. `ai = *(short*)(B+0x0E)`；`node = FUN_10016b90(ai)`（直接调 bas60 内部函数需按 A 版 `0x10016b90` 取址；若不便，用 `_GetLinNum` 的返回值间接判定）。
3. `node[0x00..0x18]`、`node+0x143`、`node+0xAC0`、`node+0xAC2`(11B)、`node+0xACD`、`node+0xACE`、`node+0xAFE`、`node+0xE5F/0xE63/0xE67`、`node+0xEB7`。
4. `_OpenArea` / `_LoadAFile` / `_GetLinNum` 的原始返回值（short）。
5. 调用拓扑前，记录**实际压栈的 ID**，并核对它等于 `B+0x0E`。
6. 失败时记录 `child_exit_hex`、最后一条成功步骤、以及 `node+0xEB7` 与类型对象指针是否为空。

**判定规则**（重要，避免再次把“参数错”记成“模型错”）：

- 若 `node == NULL`：先修 ID（步骤 2），不是节点模型问题。
- 若 `node != NULL` 但类型对象指针为空：`_LoadAFile` 没有真正完成该类型载入，检查 `type` 与 `node+0xACD` 是否一致、`+0xEB7` 是否被拒。
- 若前两步都正常而拓扑仍崩：把 `AutoLinkLine` 的 6 个槽位按 ABI 文档（`docs/v2-p1-abi-notes.md` §15.3）逐个用**正确类型**构造，尤其注意 `_AutoMakeRegion` 槽 2 已证是 `double[2]` 点（`FUN_10019e60` 里 `cross_poly(local_60, local_64, *param_2, param_2[1], …)`），不是对象指针。

---

## 6. 未决与风险（不许当成已证）

1. **`AutoLinkLine` / `_Topo` 的槽 2 语义未定**（推断）：`_ClearTopo` 的伪代码在多处把 `param_2` 当对象/ID 混用，且 Ghidra 对 6 参 stdcall 的实参恢复不可靠（`docs/v2-p1-abi-notes.md` §15.3 已警告“临时深度不能按入口槽误读”）。r40 矩阵只变了槽 2、且 node/tmp/0 三个值都没有被证明是类型正确的输入，因此**该矩阵不能推出“对象模型不匹配”**，只能推出“这三种填法都不行”。
2. **`_AutoMakeRegion` 槽 2 = `double[2]`** 是实证（`0x10019e60` 直接用 `*param_2`、`param_2[1]` 参与 `cross_poly`）；槽 3/4 是容差 double（`CONCAT44(param_4,param_3)`）；槽 5 是带 `+5` 偏移的输出结构；槽 6 未定。
3. **`vbW60Area.dll::bOpenArea`（#133）** 没有伪代码，且属于 GUI 路径，不建议再投入；bas60 的 `bOpenArea`（#16）才是内核。
4. **`+0x04/+0x06` 版本号**：`0x4460` = 6.7 新格式，`_Cvt_Lin` 以 `>0x445f` 判定。`_OpenArea` 第 3 参数传 0 会让追加/保存走“新→旧”转换分支；对拓扑是否致命**未证**，但属于明显应修正项。
5. 所有地址以 **A 版 bas60** 为准；若宿主改指向 B 版（`D:\AI Playground\GIS\mapgis67`），全部地址需 -0x20，全局数据地址也不同（§14.3）。

---

## 7. 证据函数地址速查（A 版，0x10000000 基址）

| 地址 | 函数 | 用途 |
|---:|---|---|
| `0x10003850` | `C60_WorkArea::C60_WorkArea` | 门面构造，写 vtable/`0x4460` |
| `0x100038e0` | `_LoadAFile` | 载入文件（读 `this+0x0E`） |
| `0x10004060` | `_AppendLin` | 追加线（比较 `+0x04/+0x06`） |
| `0x10005bb0` | `_GetLinNum` | 取线数（读 `this+0x0E`） |
| `0x100064d0` | `AttachArea` | 只写 `+0x0E`，不建节点 |
| `0x100064f0` | `DetachArea` | 清 `+0x10` |
| `0x10006510` | `_OpenArea` | 建节点、写 ai、置 `is_open` |
| `0x10003a90` | `_Cvt_Lin` | 版本转换 |
| `0x10016b90` | `FUN_10016b90` | ID → 节点 |
| `0x10016c30` | `FUN_10016c30` | 取下一个 ID |
| `0x10016fc0` | `FUN_10016fc0` | 分配/初始化/挂链 3959 字节节点 |
| `0x10016960` | `FUN_10016960` | 分配槽位 |
| `0x10019b80` | `bOpenArea`（bas60 #16） | 建节点内核，返回 ai |
| `0x1001bfe0` | `FUN_1001bfe0` | 载入内核（按 `+0xACD` 分派） |
| `0x10050020` | `FUN_10050020` | 取线数内核 |
| `0x1002ef20` | `FUN_1002ef20` | 读 `geomap.dic` 11 字节记录 |
| `0x10016df0` | `FUN_10016df0` | 按名称查节点 |
| `0x1001ae50` | `FUN_1001ae50`（bas60 #88） | 设置状态位（ID 入参） |
| `0x1001aec0` | `FUN_1001aec0`（bas60 #6） | 检查/必要时重建（ID 入参） |
| `0x1000b910` | `FUN_1000b910`（bas60 #98） | 取类型文件对象（ID 入参） |
| `0x1000bd50` | `FUN_1000bd50`（bas60 #105） | 写属性/取对象（ID 入参） |
| `0x10019c50` | `FUN_10019c50`（bas60 #768） | 图层开关（ID 入参） |
| `0x10019e60` | `FUN_10019e60`（Topo60） | 用 `double[2]` 点筛选弧段 |
