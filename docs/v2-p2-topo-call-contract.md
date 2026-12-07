# P1 阶段二：Topo60 造区 API 调用契约（REA 伪代码版）

日期：2026-12-06。本文只做取证，不跑 exe。地址一律为 **Topo60.dll（A 版，SHA-256 `55dae2f7…63ef1`，与安装/REA 一致）** 的 `0x10000000` 基址地址。
证据分级：**实证**＝REA 伪代码原文；**推断**＝由原文导出的解释，均已标注。

---

## 0. 一页速查

| 函数 | 地址 | 槽数 / 清栈 | 参数（按槽位） | 返回约定 | 成功判据 |
|---|---|---:|---|---|---|
| `AutoLinkLine` | `0x1000FA20` | 6 / `ret 18h` | `(id, this?, tol_lo, tol_hi, 0, 0)`（ABI 文档口径；见 §2 的保留） | **1 = 跑完；0 = `_ClearTopo` 失败**（高 16 位带错误码） | 返回 1 仅代表“执行完”，**不代表连上了线**；要看线/节点计数变化 |
| `_Topo` | `0x1000F900` | 4 / `ret 10h` | `(areaIdA, areaIdB, tol_lo, tol_hi)`；前两槽实证是 short id，3/4 槽为 double 是**推断** | **恒返回 1**（`return CONCAT22(...,1)`），失败也返回 1 | **不能用返回值判成败**；看区数/标签数/`_TopoCheck` |
| `_TopoCheck` | `0x1000D020` | 2 / `ret 8` | `(id, errbuf)`，`errbuf` ≥ **58000** 字节 | **错误条数**：0 = 无错；>0 = 错误数（上限 2000） | 返回 0 |
| `_AutoMakeRegion` | `0x1001A6F0` | 6 / `ret 18h` | `(id, point*, tol_lo, tol_hi, result*, attr*)` | **新区号（≥1）；0 = 失败** | 返回 ≥1，且区数 +1 |

> 注意约定混用：Topo60 这批是 C 风格 **1=成功**，只有 `_TopoCheck` 是 **0=成功**（错误计数）。不要套 vbW60Area 的 Long 型 0=成功。

---

## 1. `_TopoCheck(id, errbuf)`：返回错误条数

**ABI 实证**（`docs/v2-p1-abi-notes.md` §15.2）：2 个栈槽、`ret 8`、`__stdcall`。

**行为实证**（伪代码 `0x1000D020`）：

```c
iVar8 = 0;                                        // 错误计数
sVar2 = Ordinal_178(in_stack_000040a0, &param_1); // 取元素个数
if (sVar2 < 1) return 0;
if (unaff_ESI < 1) return 0;                      // 空工作区 → 0 条错误
…
if (uStack_c._2_2_ == 1) {                        // 错误类型 1：直接记一条
  puVar6 = (undefined1 *)(in_stack_00004098 + iVar8 * 0x1d);
  *puVar6 = 1;                                    // 记录类型
  *(uint *)(puVar6 + 1) = uVar14;                 // 元素号
  *(uint *)(puVar6 + 5) = …;                      // 线 1
  *(uint *)(puVar6 + 9) = …;                      // 线 2
  …
  iVar8 = iVar8 + 1;
  if (1999 < iVar8) break;                        // 上限 2000 条
}
…
return iVar8;
```

- 记录格式：**29 字节/条**（`0x1D` 步长），首字节错类型，+1 元素号，+5/+9 两条线号，+0xD…+0x19 坐标/参数。
- 缓冲区下限：`2000 × 29 = 58000` 字节（伪代码 `if (1999 < iVar8) break` 与 +0x1D 步长直接给出）。
- 早退 `return 0` 的两种情形（元素数 <1）也返回 0，**与“无错”不可区分**——判读时要同时看 `_GetLinNum > 0`。

---

## 2. `AutoLinkLine`：自动连接悬挂线

**ABI 实证**：6 槽、`ret 18h`、`__stdcall`；槽 3+4 合成一个 double（`fld qword ptr [ebp+10h]`，`docs/v2-p1-abi-notes.md` §15.3）。

**行为实证**（`0x1000FA20`）：

```c
uStack_98 = 0;
… Ordinal_88();                 // FUN_1001ae50(id, flag)：置状态位
… Ordinal_6();                  // FUN_1001aec0(id)：检查/必要时重建节点
uVar2 = _ClearTopo(/* … */);    // ← 第一件事就是清拓扑数据
if (0 < (short)uVar2) {
  … 遍历线段、按角度/距离找可配对的端点 …
  Ordinal_225();
  return CONCAT22(extraout_var,1);   // 成功
}
return uVar2 & 0xffff0000;           // 失败：低字 0，高字错误码
```

关键点：

1. **它先调 `_ClearTopo`**。所以 `AutoLinkLine` 会清掉已有弧/节点拓扑；**不要在建区之后调它**。
2. 返回 1 只表示“清拓扑成功且遍历跑完”，**不表示连上了多少条线**；成功与否要看节点数/悬挂端点数变化（bas60 侧 `FUN_10050020` 只管线数，节点数可用 `_GetNodNum` 类接口另查）。
3. 伪代码里 `Ordinal_6()` 的实参在 Ghidra 里显示为 `param_2`，而 `FUN_1001aec0` 的第一参数是 `short id`。这与 ABI 文档“槽 1=id、槽 2=this”存在**表面冲突**：更可能是反编译器把 `*(short*)(this+0x0E)` 的加载折叠掉了（该函数内部本来就要按 id 查表）。**保留两种读法**，第一枪按 ABI 文档 `(ai, B, tol_lo, tol_hi, 0, 0)`，同时在 `FUN_10016b90` 入口记录实参；若记录到的不是 `ai`，改成 `(B, ai, …)` 再试一次即可，两次就能定案。

---

## 3. `_Topo`：整幅拓扑重建（推荐的主入口）

**ABI 实证**：4 槽、`ret 10h`。

**行为实证**（`0x1000F900`，全文 88 行，结构清晰）：

```c
pCVar2 = CreatePrcsMsgWnd(&DAT_10025180);   // 进度窗（模型ess，非模态）
Ordinal_88();                                // 置状态位
Ordinal_6();                                 // 检查/重建节点
Ordinal_98(); Ordinal_105();                 // 类型 0 / 2 的元素处理
Ordinal_768(); Ordinal_768();                // 图层开关
iVar3 = _ClearTopo(/* … */);                 // 清旧拓扑
if (0 < (short)iVar3) {
  _AutoSearchPoly(param_2);                  // 从弧段搜闭合多边形
  Ordinal_109(param_2);                      // 写属性（FUN_1000c180 → FUN_1000bd50(id,3,…)）
  sVar1 = Ordinal_176(ppvStack_8, &iStack_44, &piStack_48);  // 取区表
  if (0 < sVar1) {
    pvVar4 = operator_new(iStack_44 * 0x1a);
    Ordinal_768(ppvStack_8, 0x1000, 1);
    puVar5 = _BuildLabel(ppvStack_8);        // 每区生成 label 点
    if (0 < (int)puVar5) _CombinLabel(param_2, ppvStack_8, pvVar4, iStack_44);
  }
}
DestroyPrcsMsgWnd(pCVar2);
return CONCAT22((short)((uint)uVar6 >> 0x10), 1);   // ← 恒 1
```

关键点：

1. **返回恒 1**，没有失败返回路径。成功/失败只能靠副作用判：`_GetRegNum > 0`、区数、`_TopoCheck`。
2. 它内部完成“清拓扑 → 搜多边形 → 建 label → 合并 label”，是**整幅造区**的完整流水线；不需要外部先调 `_ClearTopo`。
3. `param_1` / `param_2` 都是**短整型工作区 id**：
   - 实证：`_AutoSearchPoly(param_2)` 第一行 `if ((int)param_1 < 1) return 0;`（把参数当整数比较）；
   - 实证：`Ordinal_176(ppvStack_8, …)` = `FUN_100500d0(short id, …)`，取的是**区表**；
   - 实证：`Ordinal_109(param_2)` = `FUN_1000c180(short id, CATT_STRU*)`。
4. 内部调用点 `FUN_1000DAF0` 实证：`_Topo(uVar3, piVar5)`，两个实参都由 `Ordinal_10(handle)` 得到并当 short 用（`if ((short)piVar5 < 1)`），所以「两个 id」不是猜测。
5. 槽 3+4：`_ClearTopo` 内部确实以 `CONCAT44(param_4,param_3)` 当 double 用（实证），但 `_Topo` 里 Ghidra 把传给 `_ClearTopo` 的两个局部标成未初始化，**容差的具体来源未能静态确认**（推断：由调用方第 3/4 槽传入）。
6. 两个 id 谁是源、谁是目标（即 `_Topo(线区, 区?区)` 还是反过来）**伪代码未定**：`_BuildLabel`/`Ordinal_176` 作用在 `ppvStack_8`（≈slot1）上，`_AutoSearchPoly`/`_CombinLabel` 作用在 `param_2`（slot2）上。**推断** slot1 = 接收区/label 的区域，slot2 = 搜多边形的线区域；但同一工作区可同时持有线与区（节点内 `+0xACD` 是类型、`_GetLinNum`/`_GetRegNum` 都按同一 ai 查），所以 **`_Topo(ai, ai, …)` 很可能就是正确的整幅重建用法**。二进制线先用同 id 试，失败再试两个不同 id。

---

## 4. `_AutoMakeRegion`：按种子点造一个区（槽 2 的答案在这）

**ABI 实证**：6 槽、`ret 18h`；槽 3+4 是 double（`docs/v2-p1-abi-notes.md` §15.1）。

### 4.1 槽 2 = **造区种子点 `double[2]`（x, y）**，不是容差、不是原点

证据链（全部实证）：

1. `_AutoMakeRegion` 里槽 2 只被两处使用，且都是当作点：

```c
psStack_90 = FUN_10019e60(param_1, param_2);              // ① 建候选弧表
…
uVar4 = cross_poly((int)local_a8, iStack_78, *param_2, param_2[1], 0);   // ② 结果校验
```

2. `FUN_10019E60(id, double *point)` 内部：

```c
iVar3 = cross_poly(local_60, local_64, *param_2, param_2[1], puVar2);
…
if (*(double *)(puVar5 + 1) - *param_2 < *pdVar6) {       // 交点 x - 种子点 x = 距离
  *pdVar6 = *(double *)(puVar5 + 1) - *param_2;
  *(undefined2 *)((int)pdVar6 + -2) = *puVar5;            // 方向位
}
```

3. `cross_poly(线数据, 点数, x, y, 输出)` 的实现是**水平射线法点包含测试**：

```c
bVar3 = *(double *)(param_1 + 8) <= param_4;               // y 与首点比较
…
if (bVar3) { if (param_4 < *pdVar5) { bVar3 = false; … } }
else if (*pdVar5 <= param_4) { bVar3 = true; … }
…
dVar4 = pdVar5[-1] - (dVar2 - param_4) * ((pdVar5[-1] - pdVar5[-3]) / (dVar2 - dVar1));
if (param_3 < dVar4) {                                      // 交点 x 在查询点右侧才计
  *(double *)(puVar6 + 1) = dVar4;                          // 输出交点 x
  *puVar6 = (dVar1 <= dVar2) ? 1 : 0xffff;                  // 方向
}
```

`param_3`/`param_4` 分别就是查询点的 x/y；函数只统计“查询点右侧”的交点。这是标准的**点在多边形内**判定（奇偶规则）。

4. 造区结束时用它校验：算出的区若不包含种子点，就丢弃（`sVar1 = 0`）。

**结论**：槽 2 是**造区种子点**——落在目标区内部的一个点，用来筛出该区边界弧并验证结果。MapGIS 手工“造区”就是点区内一点。**不是容差，也不是坐标原点。**

### 4.2 其余槽位

| 槽 | 类型 | 语义 | 证据 |
|---:|---|---|---|
| 1 | `short` | 工作区 id（ai） | 第一句 `Ordinal_175(param_1, …)` = `FUN_10050020(short id,…)` 取线数；`<1` 直接 `return 0` |
| 2 | `double*` | **种子点 `double[2]`**（x, y） | §4.1 |
| 3+4 | `double` | 距离容差（工作区坐标单位） | `FUN_10019ff0(param_1, arc, (double)CONCAT44(param_4,param_3), &dir)`；内部与距离 `fVar8` 比较、并用作 ±容差包围盒 |
| 5 | `void*` | 结果缓冲：`+5` 为 4 字节计数，记录步长 `0x1D`，首字节类型码；可为 `NULL` | `if (param_5 != 0) *(undefined4 *)(param_5 + 5) = 0;` 及写入 `(iVar9+1)*0x1d + param_5` |
| 6 | `void*` | 新区属性/参数（可 `NULL`，为空时用 `rand()` 生成一个初值） | `if (param_6 == 0) { … rand(); … param_6 = Ordinal_821(0); }` |

返回：`return iVar8;`，`iVar8` 来自 `Ordinal_47(...)`（→ `FUN_10021CA0` → `FUN_10021C70` 返回 `abs(...)`）。
`FUN_10021C70` 是建区内核，返回**新区号/区号绝对值**；失败为 0。所以 **`_AutoMakeRegion` 返回 ≥1 = 成功且就是新区号**。

### 4.3 调用前提

- 槽 1 的工作区必须已有线：`Ordinal_175(param_1,…)` 返回 <1 就 `return 0`。
- 种子点必须在**闭合边界内**，否则最后校验会丢弃结果（返回 0 或未建区）。
- 容差是距离量纲：对 0..1 范围的测试数据，`1e-6` 可能过小；建议先用 `1e-3` 与 `1.0` 各打一枪（**推断**，容差单位未由伪代码证明）。

---

## 5. 正确调用先后（按伪代码依赖）

```text
可选预检：_TopoCheck(ai, errbuf≥58000)        → 0 条错误
（数据有悬挂线时）AutoLinkLine(id, B, tol, tol, 0, 0) → 1
造区二选一：
  A. 整幅：_Topo(ai, ai, tol, tol)            → 恒 1（看区数）
  B. 单区：_AutoMakeRegion(ai, &pt, tol, tol, NULL, NULL) → 新区号
落盘：_SaveAFile(B, out.wp, "", "", "")       → 1（注意 B+0x06 必须是 0x4460）
校验：_GetRegNum(B) > 0；native 读回区数；头部常量断言
```

依赖关系（实证）：

- `AutoLinkLine` 与 `_Topo` **都会先调 `_ClearTopo`**，所以二者不能“建完区再连一遍”；顺序只能是先连/清，后建。
- `_AutoMakeRegion` **不调 `_ClearTopo`**，可在 `_TopoCheck` 之后直接单区造；但它不清理已有区，重复调用会叠加。
- `_Topo` 内部已包含 `_AutoSearchPoly` + `_BuildLabel` + `_CombinLabel`，不要再手工补；否则 label 可能重复。

---

## 6. 给二进制线的第一枪参数（可直接照抄）

基于 `rect3.WL`（3 条线围成 3 个 100 面积方块）与已确认的 `ai=1`：

```text
1) AutoLinkLine(1, B, tol_lo, tol_hi, 0, 0)
   tol 建议：先 1e-6，再 1e-3、1.0 各一次；观察 0xC0000374 是否消失
   期望：返回 1；线数不变（3）；节点数应减少或不变

2) _TopoCheck(1, errbuf)   // errbuf 58000 B
   期望：0（干净数据）或 >0（错误条数，可读记录）

3) _AutoMakeRegion(1, &pt, tol_lo, tol_hi, NULL, NULL)
   pt = 某个方块内部的点，例如 (50, 50)
   期望：返回 1（新区号），区数 3→4
   备注：若只想验证机制，先造 1 个区，不要一上来整幅

4) _Topo(1, 1, tol_lo, tol_hi)   // 整幅 3 区
   期望：返回 1；_GetRegNum==3（rect3 三条线围 3 区）
```

`B` 是 `_OpenArea(1,0,0x4460)` 的那个 C60_WorkArea；**拓扑槽位传 ai=1，不传 B 指针**（`_AutoMakeRegion` 槽 1、`_Topo` 两槽都已实证按 short id 用）。

---

## 7. 未定项（别当结论用）

1. `AutoLinkLine` 的槽 1/槽 2 谁放 id、谁放 `this`：ABI 文档（反汇编）说槽 1=id；伪代码里 `Ordinal_6` 的实参看起来是槽 2。**用 `FUN_10016b90` 入口实参一次性定案**，别猜。
2. `_Topo` 两个 id 的源/目标方向未定；**先试 `_Topo(ai, ai)`**。
3. `_Topo` 的进度窗 `CreatePrcsMsgWnd` 是否可见：伪代码只证明创建，未证明可见；用有效弹窗检测器确认（先自检检测器）。
4. 容差量纲/单位未证；本文只给出“距离量纲”与建议试值。
5. `_AutoMakeRegion` 槽 5 的缓冲上限：伪代码只见到 `+5` 计数与 `0x1D` 步长，未见 2000 条上限；按 `_TopoCheck` 的 58000 B 给，足够覆盖常见情形。

---

## 8. 证据地址速查（Topo60 A 版）

| 地址 | 函数 | 本文用途 |
|---:|---|---|
| `0x1000FA20` | `AutoLinkLine` | §2 |
| `0x1000F900` | `_Topo` | §3 |
| `0x1000D020` | `_TopoCheck` | §1 |
| `0x1001A6F0` | `_AutoMakeRegion` | §4 |
| `0x100128C0` | `_ClearTopo` | 二者共用的清理 |
| `0x10019E60` | `FUN_10019e60` | 用种子点筛弧 |
| `0x10019FF0` | `FUN_10019ff0` | 按容差追踪边界 |
| `0x100145D0` | `cross_poly` | 射线法点包含 |
| `0x1000BEE0` | `_AutoSearchPoly` | 搜闭合多边形 |
| `0x1000BE80` | `_BuildLabel` | 每区建 label |
| `0x1000C6C0` | `_CombinLabel` | 合并 label |
| `0x10021C70` | `FUN_10021c70` | 建区内核，返回区号 |

---

## 9. 追加：实测 `0xC0000374` 的静态预测（2026-12-06，纯 REA 只读）

背景：二进制线在 `ai=1`、12 项门禁全绿、调用前 `HeapValidate=true` 的前提下，调
`AutoLinkLine(1, 0, 1e-4, 180)` 仍以 `0xC0000374` 退出，堆当场变坏。本节用伪代码找预测点。
证据分级：**实证**＝伪代码原文；**推断**＝预测，附可证伪判据。

### 9.1 分配器审计：跨 CRT `free` 假设**不成立**（实证）

直接解析两 DLL 的 PE 导入表（`D:\GIS\mapgis67\program`，A 版）：

| DLL | MSVCRT 导入 | MFC42 导入 | KERNEL32 相关 | 静态 CRT |
|---|---:|---:|---|---|
| bas60.dll | 42 个，含 `malloc`/`free` | 252 | `GlobalAlloc/GlobalFree/LocalAlloc/LocalFree` | 无 |
| Topo60.dll | 23 个，含 `malloc`/`free` | 110 | `GlobalAlloc/GlobalFree/LocalAlloc/LocalFree` | 无 |

结论：两者都动态链接 **同一个 MSVCRT.dll**，没有各自静态 CRT；`operator new/delete` 经 MFC42（其底层同样走 MSVCRT 堆）。因此 **bas60 分配、Topo60 `free` 这类“跨模块 free”在这两个模块之间本身不会触发堆损坏**——该假设在导入表层面被否掉。

**但仍有一个真实的混合族风险**：同一份代码里同时存在 `GlobalAlloc/GlobalFree`（全局堆）与 `operator_new/delete`（CRT 堆）。若把 `GlobalAlloc` 的句柄交给 `free`，或把 `malloc` 指针交给 `GlobalFree`，`GlobalFree` 会直接报 `STATUS_HEAP_CORRUPTION`。§9.2 就是这条路径。

### 9.2 关键发现：`Ordinal_6` 不是“检查”，是**关闭/销毁并重建节点**

`AutoLinkLine` 开头两步（实证，`0x1000FA20`）：

```c
… Ordinal_88();      // bas60 #88 = FUN_1001ae50(id, flag)：只改 +0xEB7 的 bit0
… Ordinal_6();       // bas60 #6  = FUN_1001aec0(id)：见下
uVar2 = _ClearTopo(…);
```

`FUN_1001aec0`（bas60 `0x1001AEC0`，实证）：

```c
psVar3 = FUN_10016b90((short)param_1);
if (psVar3 == 0) return 0;
if ((*(byte *)((int)psVar3 + 0xeb7) & 0x1e) != 0) return 0;
cVar1 = *(char *)((int)psVar3 + 0xacd);       // 类型
sVar2 = psVar3[1];                             // 槽位
iVar4 = FUN_1001a780(param_1);                 // ← 销毁节点（含释放附属缓冲）
sVar5 = (short)iVar4;
if ((sVar5 != 2) && (sVar5 != 0)) {
  sVar2 = FUN_10016fc0(CONCAT22(…, sVar2), param_1, (short)cVar1, 0);  // 同一 ID 重建空节点
  if (0 < sVar2) sVar5 = 1;
}
return sVar5;
```

`FUN_1001a780`（bas60 `0x1001A780`，实证）的销毁段，逐项释放：

```c
puVar10 = (undefined4 *)((int)psVar4 + 0xc5f);
iVar9 = 0x40;
do {
  if (puVar10[0x40] != 0) GlobalUnlock((HGLOBAL)*puVar10);   // +0xD5F 是锁标记
  if ((HGLOBAL)*puVar10 != (HGLOBAL)0x0) GlobalFree((HGLOBAL)*puVar10);  // 0x40 个全局句柄
  puVar10 = puVar10 + 1;
} while (--iVar9);
…
if (*(int *)((int)psVar4 + 0xebd) != 0) GlobalUnlock(*(HGLOBAL *)((int)psVar4 + 0xeb9));
if (*(HGLOBAL *)((int)psVar4 + 0xeb9) != (HGLOBAL)0x0) GlobalFree(*(HGLOBAL *)((int)psVar4 + 0xeb9));
…
operator_delete(psVar4);                        // 节点本体
```

是否走到销毁由 `FUN_1001a690`（bas60 `0x1001A690`，实证）决定：

```c
if ((*(int *)((int)psVar2 + 0x143) != 0) && ((*(byte *)((int)psVar2 + 0x9d) & 0xc0) != 0x40))
  return 0;
cVar10 = (*(byte *)((int)psVar2 + 0xeb7) & 1) != 0;      // 是否“已修改”
…
if (cVar10 == '\0') return 0;                             // 未修改 → 返回 0 → 继续销毁
```

**推论（推断，高置信）**：`_LoadAFile` 之后若 `+0xEB7 & 1 == 0`（未置“已修改”）且 `+0x143 == 0`，
`Ordinal_6(ai)` 会**先销毁节点再重建一个空节点**。即使不崩，后续 `_ClearTopo` 也会因线数为 0 直接返回——这与“造区没结果”的现象一致；而销毁段里的 `GlobalFree` 是对 **0x40 个全局句柄 + +0xEB9 句柄**的批量释放，只要有一个不是 `GlobalAlloc` 句柄（或已被释放/加锁），就会抛 `STATUS_HEAP_CORRUPTION`。

> 这条也回答了“拓扑附属结构是否未建立”：**不是缺指针，而是第一步就把刚载入的节点拆了**。`+0x143`、`+0xEB7` 这两个字节是生死开关。
>
> **安全提醒（推断）**：若 `+0xEB7 & 1` 已置（“已修改”），`FUN_1001a690` 会走保存分支（`FUN_1001d4a0(param_1, 0x4460)`）再关闭。二进制线下一次探测务必确认 `_LoadAFile` 用的是**副本路径**，否则这一步可能把内容写回原始 `.wl`，违反“原始样本零改动”。探测前先记录样本 sha256，探测后再核。

### 9.3 最可能的三个崩溃点（按概率排序，均为推断）

#### H1（最高）：`Ordinal_6 → FUN_1001a780` 的批量 `GlobalFree` 段

- 地址：bas60 `0x1001A780`–`0x1001AB9F` 内，销毁段（`+0xC5F` 的 0x40 循环、`+0xEB9`）。
- 依据：`AutoLinkLine` 第 2 步就调它；销毁段对 0x40 个 `HGLOBAL` 逐个 `GlobalFree`，且 `+0xEB9` 只有 `FUN_10018270` 会写（我们的序列不经过它，但 `_LoadAFile` 走的是 `FUN_100592d0` 一族，句柄来源需要实测核对）。
- 预测：故障 EIP 在 `ntdll!RtlFreeHeap` / `GlobalFree` 内，**调用者帧在 bas60 `0x1001A780` 区间**；`AutoLinkLine` 帧只作为祖父帧出现。
- 可证伪判据：若最上层 bas60 帧不是 `0x1001A7xx–0x1001ABxx`，或 EIP 在 Topo60 的 `0x1000Fxxx/0x10012xxx`，则 H1 被否。
- **最小判别实验**：不调 AutoLinkLine，只调一次 `Ordinal_6(ai)`（bas60 `0x1001AEC0`）。若同样 `0xC0000374` → H1 成立；若返回 1/2 且不崩，看 `_GetLinNum` 是否从 3 变 0（变 0 = 确实重建了空节点，同样是大问题）。

#### H2：`_ClearTopo` 端点合并数组的“多写 1 个 dword”

- 地址：Topo60 `0x100128C0`–`0x100137BD`，组数组分配与写入在 `0x100133xx` 一带（伪代码第 240 行分配、第 260–276 行写入、第 469–471 行释放）。
- 依据：分配 `operator_new(((int)piVar11 * 0x3fffffff + iVar26) * 4 + 4)`，按 32 位回绕化简为 `(n_hi - n_lo + 1) * 4` 字节；随后 `*ppvVar10 = …` 写下标 0，循环里 `*ppvStack_178 = piStack_198` 从下标 1 写到 `n_hi`，最多写 `(n_hi - n_lo + 1)` 个 dword，**比分配多 1 个**，越界 4 字节踩下一块堆头。
- 预测：崩溃在 `_ClearTopo` 的 `operator_delete` 三连（`ppvVar14/ppvVar12/ppvVar10`，伪代码 469–471）或更晚的堆校验；EIP 在 MSVCRT `free`，调用者帧在 Topo60 `0x100128C0–0x100137BD`。
- 可证伪判据：若 EIP 的调用者帧在 bas60，或崩溃发生在 `_ClearTopo` 进入之前，则 H2 被否。另：把 `AutoLinkLine` 与 `_ClearTopo` 分开调用（先只调 `_TopoCheck`，它不进 `_ClearTopo`）可作对照。

#### H3：`AutoLinkLine` 尾部的 `operator_delete(ppppuVar4)`

- 地址：`0x1000FA20–0x10010006`，释放点在函数尾部（`Ordinal_225()` 之前，约 `0x1000FFxx`）。
- 依据：`ppppuVar4 = operator_new(...)`（伪代码 146 行），中间多个分支把 `ppppuVar4` 改成 `ppppuVar13` / `ppppuVar17`（栈指针或保存值），最后统一 `operator_delete(ppppuVar4)`。只要有分支没恢复成原始分配指针，就是非法释放。
- 预测：EIP 在 MSVCRT `free`，调用者帧在 `AutoLinkLine` 尾部（`0x1000FFxx`），**栈上没有 `_ClearTopo` 帧**。
- 可证伪判据：若调用者帧是 `_ClearTopo`/`FUN_1001A780`，或崩溃发生在函数入口附近，则 H3 被否。

> 注：`AutoLinkLine` 的 `unaff_EDI`/`unaff_EBP` 是调用方寄存器传入的计数（MapGIS 内部自定义寄存器约定），不是我们外部调用能控制的；这也是“从外部按 stdcall 传参”与“MapGIS 内部调用”不完全等价的原因之一。

### 9.4 槽位结论（实证 + 推断）

- **实证**：`AutoLinkLine` 的槽 2 值在函数内被交给 `Ordinal_6`/`Ordinal_88` 一族，而这些 bas60 函数的第一个参数是 **short id**（`FUN_1001aec0` 第一句 `FUN_10016b90((short)param_1)`；`FUN_1001ae50` 同）。因此 **槽 2 必须是合法 ai（或其低 16 位是合法 ai），传 0 或节点指针都不对**。
- 推断：ABI 文档“槽 1=id、槽 2=this”与伪代码的表面冲突，最可能是反编译器把 `*(short*)(this+0x0E)` 的加载折叠进了 `param_2`；这不影响“槽 2 喂给的是 id”这一实测线索。
- 建议实参组合（按优先级）：
  1. **先单测 `Ordinal_6(ai)`**（见 H1 的判别实验），不要直接再打 AutoLinkLine；
  2. `AutoLinkLine(ai, ai, tol, tol, 0, 0)`——两个槽都给同一个 ai；
  3. 若仍崩，再按 ABI 文档试 `AutoLinkLine(ai, B, tol, tol, 0, 0)`（B 为 C60_WorkArea 缓冲区），但需在 `FUN_10016b90` 入口记录实参，确认低 16 位是否为 ai。

### 9.5 关于“固定容量缓冲”的核查

- `_TopoCheck` 的 58000 B（2000×29）只用于错误记录；`AutoLinkLine`/`_ClearTopo` 不写它，**与本轮崩溃无关**（实证：两函数体内无 `*0x1d` 步长写入）。
- `_ClearTopo` 的缓冲全部按“线数/端点数”动态分配（`(unaff_EDI+1)*0x2A`、`unaff_EDI*4`、`unaff_EDI*8`），没有固定 58000 B 常量。真正的越界风险是 §9.3-H2 的“多 1 个 dword”，不是容量常量用错。
- `FUN_1001e650`（`Ordinal_1553` 内核）自分配自释放 `param_4*0x18`，同模块同堆，未发现跨模块 free。

---

### 9.6 本轮结论一句话

静态上最可疑的是 **`Ordinal_6` 在 `AutoLinkLine` 开头把节点销毁重建**（`FUN_1001aec0 → FUN_1001a780`，含 0x40 个 `GlobalFree`）。实测（§9.7）确认它**确实清空了节点**（线数 3→0），但单测不崩；`0xC0000374` 只出现在槽 2 传非法 id 的调用里。下一枪按 §9.7 的「两个工作区」打。

---

### 9.7 实测回填（2026-12-06 17:46，`temp/bin-topo-veh-r1.json`）

Chief 跑出的结果校正了 §9 的预测：**`Ordinal_6` 确实销毁并重建了节点（H1 机制成立），但单测不崩**；`0xC0000374` 只出现在槽 2=0 的那一枪。

#### 9.7.1 原始数字（JSON 原文，不是转述）

| 字段 | Ordinal_6 调用前 | 调用后 |
|---|---|---|
| `lifecycle.node_ptr` | 29737104 | 29737104 |
| `lifecycle.link_head` | `0x01C5C090` | `0x01C5C090` |
| `+0xC5F` 非零句柄 | 6 个：`0x03F90034/1C/3C/24/2C/14` | 6 个，值/位置全部改变 |
| `_GetLinNum`（`lin_num` / `lin_after`） | `ret=1, n=3, m=4`（`lin_num`） | `ret=1, n=0, m=1`（`lin_after`） |
| `Ordinal_6` 返回 | — | `1` |
| `AutoLinkLine` 返回 | — | `0x00000000` |

**三条读法**：

1. `lin_after.n = 0`：调用后**线数从 3 变 0**，节点被清空；`lin_num.n = 3` 是调用前的字段——**不能用它证明“数据还在”**。
2. `node_ptr/link_head` 前后相同**不能证明没销毁**：同尺寸块 free 后立刻 malloc，Windows 堆通常把同一地址还回来；句柄表值前后不同才是“重建”的痕迹。
3. 因此 **H1 的“销毁并重建”成立**；“H1 被证伪”的判据（EIP 落在 `0x1001A780`）没有机会触发，是因为单测这一枪根本没崩，不是因为没有销毁。

#### 9.7.2 新模型：`AutoLinkLine(srcId, dstId)`，`Ordinal_6` 作用于 dst

- AutoLinkLine 开头的 `Ordinal_88/6` 拿到的是**槽 2**（目标区 id）；`_ClearTopo` 用槽 1 作源。
- `(1,1)`：dst=src，`Ordinal_6` 把源区重置为空 → 没有线可清/可连 → 返回 0。
- `(1,0)`：dst=0 非法 id → 上一轮 `0xC0000374`。
- 这解释了“不崩但失败”：**不是不能跑，是把源区自己重置了**。

> 判据（可证伪）：给槽 2 一个独立合法工作区（B2 新建、ai=2），`AutoLinkLine(1,2,0.001,180.0)` 后 B1 的 `_GetLinNum` 应仍为 3，B2 的线数应 >0；若 B1 仍被清零，则该模型错。

#### 9.7.3 返回 0 且高 16 位为空的来源

```c
uVar2 = _ClearTopo(…);
if (0 < (short)uVar2) { …遍历…; return CONCAT22(extraout_var,1); }
return uVar2 & 0xffff0000;                 // 失败：低字 0
```

- `_ClearTopo` 的两个早退都是 `return (uint)uVar16 << 0x10;`，`uVar16` 是 `Ordinal_175` 返回值的高 16 位：
  - `if ((short)uVar7 < 1)`：`Ordinal_175` 取源区线数，失败/0 时走这里；
  - `if (unaff_ESI < 1)`：`unaff_ESI` 是调用方寄存器传入的线数；**源区被重置为空后它就是 0**，这条直接返回 0 → AutoLinkLine 取失败分支返回 0，高 16 位自然也为空。
- `_ClearTopo` 正常收尾在伪代码里是 `return CONCAT22(extraout_var, uStack_140._4_2_)`——把 double 局部的高 16 位当低字，是反编译产物，**不能拿它判错误码**。判成败应看 `_GetLinNum` / 区数 / `_TopoCheck`。

#### 9.7.4 「错误警告」：加载阶段的框，与 AutoLinkLine 无关（r5 已定，原归因撤回）

- 二进制线 r5 三个场景**各出现一次**，抓取时刻分别是 `after_loadafile:lookup`、`after_load_BaseExt.dll`、`after_load_bas60.dll`——**全部在拓扑调用之前**。它不是 AutoLinkLine/`Ordinal_6` 弹的；本节上一版“要确认它出现在 `Ordinal_6` 还是 `AutoLinkLine` 阶段”的问法作废。
- 三个子控件（Button + 两个 Static）用 `WM_GETTEXT` 读出都是空串（`text_probe_ok=true`），正文是自绘或非标准控件，`GetWindowText` 拿不到；要拿只能 `GetWindowDC`+`PrintWindow` 存图，或查 bas60 资源字符串。
- 标题 `错误警告` 在 bas60.dll 是 **UTF-16** 资源字符串（`.rsrc`，文件偏移 `0x928EE` / VA `0x100948EE`）；bas60 导入 `DialogBoxParamA`/`CreateDialogParamA`，有 13 个函数引用模板对话框。
- 结论：这是**加载期的背景噪声**，不作拓扑成败判据。判定器若要区分，按“出现时刻晚于拓扑调用开始”过滤（测试发行已提出 `dialogs_after_topology_only`）。

#### 9.7.5 下一枪（按优先级）

1. **两个工作区**：B1 `_OpenArea(1,0,0x4460)` + `_LoadAFile(rect3.WL)`（ai=1，线数 3）；B2 `_OpenArea(0,2,0x4460)`（ai=2，**区类型**；第 1 参传 0 强制新槽位，传 1 在已有 B1 时会复用槽 1）。调 `AutoLinkLine(1,2,0.001,180.0)`，再看 `_Topo(1,2,0.001,0.001)`。
   判据：不崩；B1 线数仍 3；B2 区数 >0（B2 上 `_GetRegNum` 的 `ret=1`）；`_TopoCheck(1, errbuf)` 仍 0 条错误。
2. 若 B2 区数仍 0：先换 `_Topo(2,1)`（两槽的源/目标方向尚未由伪代码定死），再看 MapGIS 自建的 `^^^xxxx.0~7` 文件数值变化；「错误警告」框不再作为线索（见 §9.7.4）。
3. `_TopoCheck(1, errbuf)` 可并行做阴性对照：它不走 `_ClearTopo`/`Ordinal_6`，能独立验证源区在拓扑调用后是否完好。

---

### 9.8 r5 实测回填（`temp/probe-r5/`，2026-12-06）

三个场景 `S1_topocheck` / `S2_topo` / `S3_automakeregion` 全部 `exit=0x00000000`、`heap_valid=true`、`gate.all_green=true`、`lin_num={ret:1,n:3,m:4}`，但**没有区、没有 .wp**。

#### 9.8.1 三条实测事实

1. `_TopoCheck(1, buf58000) → 0`：0 条错误，返回值=错误条数的语义确认。
2. `_Topo(1,1,1e-3,1e-3) → 1`（恒 1），区数没变。按 §9.7.2：`(1,1)` 让 `Ordinal_6` 清空了源区，`_Topo` 在空区上跑，**返回 1 不代表成功**。
3. `_AutoMakeRegion(1,&(50,50),1e-3,1e-3,NULL,NULL) → 0`：失败。`_GetRegNum(1,…)` 全程 `ret=0`——**这是调用失败，不是“0 个区”**：`FUN_100500d0` 在 `node+0xACD != 2` 时直接返回 0（类型检查），所以在类型 0 线工作区上读区数本就无效。

#### 9.8.2 判据修正

| 判据 | 修正后 |
|---|---|
| 区数 | 只能在 **type=2 工作区**（B2）上读；`_GetRegNum`/`Ordinal_176` 都要求 `node+0xACD==2`，否则 `ret=0` = 调用失败 |
| `_Topo` 返回 | 恒 1，**不能当成功**；看目标区（B2）的区数/线数 + `^^^xxxx.0~7` 数值变化 |
| `_AutoMakeRegion` 返回 0 | 候选：源区被清空（(1,1) 时）／槽 5 传 NULL／种子点不在边界内；r5 未分离，B2 + 真实 512 B 缓冲可分离 |

#### 9.8.3 B2 双工作区（下一枪的完整参数）

```text
B1: _OpenArea(B1, 1, 0, 0x4460) + _LoadAFile(B1, rect3.WL 副本)   → ai=1，_GetLinNum=3
B2: _OpenArea(B2, 0, 2, 0x4460)                                   → ai=2，type=2，不 LoadAFile
AutoLinkLine(1, 2, 0.001, 180.0)      → 记返回
_TopoCheck(1, buf58000)               → 期望 0
_Topo(1, 2, 0.001, 0.001)             → 记返回；在 B2 上读区数（_GetRegNum(2)）
_AutoMakeRegion(1, &(50,50), 1e-3, 1e-3, realbuf512, NULL)        → 记返回与槽 5 前 32 字节
```

- B2 的第 1 参传 **0**：`FUN_1001d7a0(0)` 返回 0 → 走新槽位分配；传 1 在已有 B1 时会复用槽 1（`B+0x0C=0`），两个节点共槽，语义未证。
- 若 `_Topo(1,2)` 后 B2 区数仍 0，再试 `_Topo(2,1)`（两槽的源/目标方向伪代码未定死）。
- 若 `_GetRegNum(2)` 的 `ret=1` 且 `n>0`，再 `_SaveAFile` 到副本目录并交判定器（带 `--require-dialog-evidence`）。

#### 9.8.4 附带证据

- MapGIS 在副本目录自建 `^^^xxxx.0~7`：S1 `228/242/478/0/55/392/0/0` → S2 `57/2/439/0/55/392/0/0`，说明拓扑确实进入了并改写内部状态。
- 弹窗观测只作背景：见 §9.7.4（加载期出现，非拓扑引发）。

---

## 10. `_Topo` 数据流、岛、规模、`_AutoMakeRegion`、容差（r6 后取证）

### 10.1 `_Topo(A,B)` 的真实语义（实证 + 反汇编槽位）

**槽位实证**（`temp/abi/Topo60.disasm.txt`，`0x1000F900` 起）：

| 指令 | 含义 |
|---|---|
| `1000F914: mov edi,[esp+24h]` | `edi = 入口 S+8 = 槽 2`（B） |
| `1000F928: mov esi,[esp+1Ch]` | `esi = 入口 S+4 = 槽 1`（A） |
| `1000F98D/F98E: push edi / push esi` | `_ClearTopo(A, B, …)` |
| `1000F9B0: push esi` → `10022590` | `Ordinal_176(A, …)` 取区表 |
| `1000F9E1: push esi` → `_BuildLabel` | 标签建在 **A** 上 |
| `1000F9F1/F9F2: push esi / push edi` → `_CombinLabel` | `_CombinLabel(B, A, labels, count)` |

**数据流（实证）**：

1. `_ClearTopo(A,B)`：`Ordinal_1551(param_1=A, i, …)` 读 A 的线，`Ordinal_1552(param_2=B, …)` 写到 B（`0x100128C0` 第 160–300 行）。
2. `_AutoSearchPoly(B)`：从 B 的弧段成环，每环调 `FUN_1000c3f0(B, ringArcList)` → `Ordinal_47(...)` 建区（`0x1000C3F0` 尾部）。
3. 区数累加在 `FUN_100217c0`：`*(int*)(node+0x573) += 1; *(int*)(node+0x571) += 1;`（`0x100217C0` 第 182–185 行）。
4. 之后 `Ordinal_176(A)`/`_BuildLabel(A)`/`_CombinLabel(B,A,…)` 都作用在 **A** 上；A 是 type=0 时 `FUN_100500d0` 的 `node+0xACD==2` 检查失败 → 返回 0 → **标签/合并整段被跳过**。

**回答“B 线数 0→3 是谁搬的”**：是 `_Topo` 自己的 `_ClearTopo(A,B)` 搬的。`AutoLinkLine(1,2)` 也搬线（S1：A 3→3、B 0→3、但 B 区数 0），但它不造区；S2 没调 AutoLinkLine，B 仍 0→3，证明是 `_Topo` 搬的。

### 10.2 岛与内环：`_Topo` 逐环建区；**并洞不在 `_CombinLabel` 里**（实证 + 已撤回错误）

- **实证**：`FUN_1000C3F0` 对每个闭合环调一次 `Ordinal_47` 建区；函数内只检查“环闭合（`Ordinal_667==1`）”和“面积/长度比 > 1e-7”，**没有任何包含关系/内环判定**。所以外环和内环各成一区。
- **已撤回（原表述错误）**：本节早前写“真正做内环并入外环的是 `_CombinLabel`（`0x1000C6C0`）：`Ordinal_45(param_2, inner)` 删内区、`Ordinal_46` 合并”。后续 REA 复核否掉了它——`_CombinLabel` 的匹配成功路径是 `#45`(bas60 `0x100211C0` = `_GetRegInfo`，读 0x28 字节区记录) → `#46`(`0x100212D0` = `_UpdateRegInfo`，写回区参数) → `#114`(读属性) → `#121`(写属性)，**没有任何删区或改环表操作**；`Ordinal_45/46` 不是“删内区/并洞”。证据：`0x1000c6c0.c:97-124` 与 `temp/codex-delreg-semantics-storage.out` A 节。
- **实证（E1 也无效）**：`_CombinLabel` 第四参是候选表排他上界，有效编号 `1..param_4-1`（`0x1000c6c0.c:55-69`）；r8 E1 传 `count=1` → 循环一次未执行。且它尾部固定返回 1（`:133`），ret=1 不代表匹配发生。
- **实证（tol 决定是否 2 区）**：同一 `island.WL`，tol=1e-3 得 1 区 900（内环未成区），tol=0.2/0.5/1.0 得 **2 区（800 带洞 + 100 独立区）**（`temp/probe-h/`）。所以“内环一律不建区”不成立，早期 1 区 900 是低容差下的结果。
- **结论（复现真品的正确路径，已实测）**：MapGIS 真品在**文件层面**表现为“1 区、净面积 800、1 个洞 100”（环表含两环）；我们的复现方式是 `_Topo` 之后**删除被严格包含的内层区**，外区保留洞环（E9/E10 实测与真品零误差；`temp/tools/prune_inner_regions.py`，含 `needs_review` 护栏）。这是**结果复现**，不是复刻某个内部“并洞”函数——Topo60 里没有找到这样的函数。
- **不要再做**：手工补 `_CombinLabel`（B,B,labels,count）试图并洞——它不承担该职责，r8 已测过无效。

### 10.3 规模与耐受（FRAM 1000：67 线、841 区）

- **实证（固定上限）**：`_AutoSearchPoly` 的环弧数组 `operator_new(0x1FFFC)`（131,068 B ≈ 32,767 个 dword），并有显式上限 `if (32000 < iVar4) goto LAB_1000c189;`——单环最多 32,000 条弧。FRAM 只有 67 条线，远低于上限。
- **实证（按规模分配）**：`operator_new(unaff_ESI * 0x18)`（每弧 24 B 的包围盒/方向表）、`operator_new(unaff_ESI)`（每弧 1 B 标记）。`unaff_ESI` 是弧数。
- **实证（无递归）**：`_Topo`/`_ClearTopo`/`_AutoSearchPoly` 都是循环 + 线性扫描；`_CombinLabel` 才有 bbox 内二次扫描（`SortArcLst` + `SearchLstLow`），而它在我们的 A/B 配置下被跳过。
- **推断**：841 区的耗时主要在 `FUN_1000C3F0` 的每区 `Ordinal_246`（取点）/`Ordinal_218`/`219`（面积/长度）/`Ordinal_114`/`204`/`121`（属性），量级是 O(区数 × 环弧数)，不是 O(n²)。建议 `_Topo` 超时 **300 s**，前面先跑 `_TopoCheck`（58,000 B），并在超时前记录 `^^^` 文件大小变化判断进度。
- 历史 90 s 超时是 `_LoadAFile` 用错类型（T=2 装 .WL），不是 `_Topo`；不要把旧超时套到 FRAM 上。

### 10.4 `_AutoMakeRegion` 返回 0 的真实原因（实证）

- **实证（种子点越界）**：rect3 三个区的实际范围是 `[0,0,10,10]`、`[20,0,30,10]`、`[40,0,50,10]`（`temp/baseline-round22/baseline.json`）。传的种子点 `(50,50)` **不在任何区内**（第三个区的 x 上限 50、y 上限 10）。`_AutoMakeRegion` 末尾用 `cross_poly(…, *param_2, param_2[1], 0)` 做奇偶校验，点不在环内 → `sVar1 = 0` → 返回 0。
- **实证（类型不是原因）**：建区内核 `FUN_100217C0` **没有** `node+0xACD==2` 检查；它只查 `+0xEB7 & 0x1E`、`+0x143`，然后 `+0x571/+0x573` 自增。所以 type=0 的工作区也能建区（只是建完 `_GetRegNum` 读不到）。
- **实证（outbuf 不是原因）**：槽 5 只在 `param_5 != 0` 时写计数（`+5`）与 29 B 记录；r6b 传了真实 512 B 仍返回 0，因为种子点还是 `(50,50)`。
- **修正调用（至多 2 组）**：
  1. `_AutoMakeRegion(1, &(5,5), 1e-3, 1e-3, buf, NULL)`——在 A 上建区；A 有线，点在第一格内。**但建出来的区在 A（type 0），`_GetRegNum(1)` 读不到**（类型检查），只能靠 `node+0x571` 或保存后读 `.wp`。
  2. `_Topo(1,2,1e-3,1e-3)` 之后 `_AutoMakeRegion(2, &(5,5), …)`——B 是 type 2 且已被 `_Topo` 搬进 3 条线（`Ordinal_175(2)≥1`），区可正常计数；若该点所在区已存在，可能返回已有区号或叠加，需记录 `_GetRegNum(2)` 前后值。
- 槽 5 结构（实证）：`+5` 是 4 B 计数，记录从 `+0x1D` 起、每条 29 B（首字节类型码）；单区通常 1–2 条，给 512 B 足够，给 58,000 B 更稳。

### 10.5 容差语义与 FRAM 的建议值

- **实证**：`tol` 是**工作区坐标单位的距离**。`FUN_10019FF0` 里 `fVar8` 是点到边界/端点的距离，直接 `if (fVar8 < (float10)param_3)`；`_ClearTopo` 里也用它做 ±tol 的端点合并窗口。
- **实证（FRAM 量纲）**：坐标 x∈[37,569,900, 37,595,100]、y∈[3,104,900, 3,136,100]，格网边长 100 单位（`baseline.json` bounds）。
- **建议**：
  - FRAM 是**合成精确格网**，端点严格重合，`1e-3` 够用；先按 `1e-3` 跑，若 `_TopoCheck` 报端点/悬挂错误再升到 `0.01`。
  - 真实手工数字化数据（尤其 1:5 万）常见 0.05–0.5 图面单位的缺口，建议 **0.01–0.1**，并以 `_TopoCheck` 的错误条数与 `^^^` 节点数变化调参；不要照搬 Python 侧的 `1e-6`。
  - 容差过大（如 1.0）会把相邻图幅的边误合并，FRAM 上会出现区数 < 841，可直接证伪。

---

## 11. FRAM 0 区、island 1 区 900、GUI 路径（r7 后取证）

### 11.1 FRAM 1000 秒返回 0 区：缺“线在交点打断”的前置（实证 + 推断）

**实测（`temp/probe-r7/R4_fram.json`）**：A 线 67、B 线 0→67、B 区 0、`_Topo` 0.729 s 返回 1。说明 `_ClearTopo` 把 67 条线都搬进了 B，`_AutoSearchPoly` 一个环都没找到——不是搬运失败，是**没有可成环的节点**。

**实证（只认端点）**：

- `_ClearTopo` 的端点合并只处理**坐标重合的端点**（`FUN_10012820` 在 ±tol 窗口内二分查找），不处理“两条线在中途相交”。
- `_AutoSearchPoly` 的连通表由 `Ordinal_28`（`FUN_10020F10`）按弧段**首尾节点**建立；`FUN_1000C2B0(param_1=表, arcNo, 方向字节)` 只沿 `+0x18` 记录里的两端连接走（`param_1 + 0xc + i*0x18 == 0` 等）。中途相交的两条长线没有共享端点，表里就不相连。
- 所以 FRAM 的 29×29 交叉格网在没有打断时没有任何闭合面；0.73 s 是“遍历了 67 条线、没找到环”的时间，不是超时。

**实证（Topo60 没有“整区自动打断”的导出）**：

| 导出 | 地址 | 语义 |
|---|---|---|
| `_ItsafCrossClip(id, lineNo)` | `0x1001AF90` | 取单条线（`Ordinal_1551(id,lineNo)`），只处理**自交**并打断 |
| `_LineItsafCross(points,n,out,max)` | `0x1000F060` | 纯几何：单条折线自交检测，不写回 |
| `_ClipTwoArcs(...)` | `0x10014F00` | 两弧求交打断，15 个参数；库内唯一调用者是 `_UnionRegAB`（`0x10017E50`），不是“全区遍历” |
| `_ClipArcLib(id)` | `0x10009CA0` | 按范围/裁剪框裁弧，`Ordinal_144/783/115/1552`，不是交点结点化 |

> 结论（推断，高置信）：**FRAM 必须在 `_Topo` 之前把线在交点处打断**。Topo60 的 C 导出不提供“整区一次性结点化”，这一步在 MapGIS 编辑器（`maped60.dll`）里做；C API 路线要自己补。

**建议前置序列（至多 2 组）**：

1. **调用方打断（首选）**：读出 A 的 67 条线 → 在所有两两交点处切段 → 把切好的段作为新线写进一个干净 A（`_AppendLin`/等效建线），再 `_Topo(1,2,1e-3,1e-3)`。
   判据：A 线数从 67 变为 **>67**（29×29 格网理论约 1600+ 段）；B 区数应为 **841**；judge `region_count=841`、`total_area` 与基线一致。
2. **原生兜底**：先对每条线调 `_ItsafCrossClip(ai, lineNo)` 处理自交，再做调用方两两打断，最后 `_Topo`。
   判据同上；若只做 `_ItsafCrossClip` 后 B 仍 0，说明瓶颈是**线间**相交而非自交（预期如此）。

**可证伪**：若按 1 打断后 B 仍 0 区，则“只认端点”模型不成立，另有前置（如 `_SameArcLineCheck`/`_CleanNode` 必须先生效）。

### 11.2 island 在 tol=1e-3 下 1 区 900（容差相关；早期推断已更正）

**实测（`temp/probe-r7/R3_island.json`）**：tol=1e-3 时 A 线 2、B 线 0→2、B 区 **1**；Reader 读回 `area=900.0`、`interior_rings=0`、`island_layout=[0]`。

- 900 是外环 30×30 的**整面积**；如果内环 100 作为洞，Reader 应给 800 且 `interior_rings=1`。该次结果两者都不是 → 在 **tol=1e-3** 下内环既没成区、也没成洞。
- **后续实测（更正）**：同一 `island.WL` 在 tol=0.2/0.5/1.0 下得 **2 区（800 带洞 + 100）**（`temp/probe-h/`，E10 通过）。所以“内环永远被丢”不成立；tol=1e-3 的结果是容差相关，不是建区语义。
- **已撤回**：本节早前写“内环在 `FUN_1000C3F0` 的面积/长度比检查处被拒（顺时针环为负）”。反证有两条：r8 E2 把内环方向反转后**仍是 1 区 900**（方向不是原因）；tol=0.2 下内环**正常成区**（并没有被该检查拒绝）。该推断作废。
- **已撤回**：早前建议“`_Topo` 后手工 `Ordinal_176(B)` → `_BuildLabel(B)` → `_CombinLabel(B,B,…)` 补洞”。REA 复核表明 `_CombinLabel` 只按 label 转移区参数/属性，不删区、不改环表，补不出洞；**不要再走这条路**。正确路径见 §10.2 末条（删除被严格包含的内层区）。

### 11.3 手工造区的 GUI 等价路径（实证集合 + 推断顺序）

**实证（导入表）**：`maped60.dll`（编辑器）直接导入 30 个 Topo60 导出：

```text
#6 _TopoCheck   #18 _SameArcLineCheck  #20 _Topo        #14 _CleanNode
#15 _UnionRegAB #4 _ClearTopo          #12 _ClipArcLib  #2 _PolygonCover
#10 _ItsafCrossCheck #13 _LineItsafCross #11 _ItsafCrossClip #17 _ArcClipReg
#36 AutoLinkLine #19 _AutoMakeRegion   #35 CreateLabel  #66 CombinLabelArea
#69/#70/#71 CreatePrcsMsgWnd/DispNotice/DestroyPrcsMsgWnd  #30 _UserBreak
#59 BufferAll  #60 Clean_buf  #61 parallel_l  #68 reduce
#44-#49 点/线/区选择函数
```

`vbW60Area.dll` 只导入 `w60area.dll`（125 项），**不直接导入 Topo60**；所以 VB 的 `b*` 包装层不暴露序列，真正的编辑器路径在 `maped60`。

**推断（顺序，未由反汇编证实）**：

```text
_SameArcLineCheck(ai)        // 查重复线
→ _ItsafCrossClip(ai, line)  // 逐线自交打断（编辑器侧还会做线间打断，Topo60 无此导出）
→ _ClipArcLib(ai)            // 按范围裁弧
→ _CleanNode(ai, tol)        // 节点清理/合并
→ _TopoCheck(ai, buf)        // 检查
→ _Topo(1, 2, tol, tol)      // 重建
→ _AutoMakeRegion(ai, &pt, …) / CombinLabelArea(...)   // 手工补区/合并标签
```

**结论**：手工造区并不只调 `_Topo`；编辑器在它之前做了**线间打断**和节点清理。这正好解释 FRAM：C API 只调 `_Topo`，等于跳过了编辑器最关键的“自动剪断”步骤。


