# 原生工作区结构快照探针 R1（2026-12-06）

目的：用 32 位非 NX 宿主的实测内存快照，回答「从 `.wl` 到可造区状态，是哪一步让内核链表节点从空壳变成可用」，并给对象模型重审提供运行时证据。

证据等级：本文全部数字来自 `temp/bin-struct-probe-r1.json` 的实测快照，可复算；未调用任何拓扑/造区函数，因此**不证明**造区可跑。

## 1. 环境与执行

- 宿主：`python-3.14.10-x86\python-mapgis-nonx.exe`（PE machine=0x14C，magic=0x10B，dll_characteristics=0x8040，NX_COMPAT 位为 0）
- 父进程：项目 venv（64 位），子进程每场景独立，120s 硬超时
- MapGIS：`D:\GIS\mapgis67\Program`，SLIB 注入 + `rt_LoadEnv` 补丁；DogServer67 外部实例 pid 147860
- 样本：`temp/probe-r1/copies/rect3.WL`（源 `temp/p1_fixtures/minimal/rect3.WL`，前后 sha256 一致）
- 探针：`temp/bin_struct_probe.py`（29,722 bytes，sha256 `92EA4227…5EBD62`）
- 结果：`temp/bin-struct-probe-r1.json`（152,696 bytes，sha256 `0739E6FC…37E6AD`）
- 命令：`%LOCALAPPDATA%\mapgis67-mcp\venv\Scripts\python.exe -B temp\bin_struct_probe.py`
- 三个场景全部 `exit=0x00000000`，弹窗 0，DogServer 无新增进程（`new_process_observed=false`）

## 2. 实测序列

调用形态与既定 ABI 一致（`__thiscall` 经机器码 thunk 把 this 搬进 ECX）：
`bInitWorkArea(0)` → `??0C60_WorkArea` → `_OpenArea(1,0,0)` →（可选 `AttachArea(ai)`）→ `_LoadAFile(path,"","","")` → `_GetLinNum(&a,&b)`。

RVA 实测与归档一致：ctor `0x3850`、open `0x6510`、attach `0x64D0`、load `0x38E0`、getlinnum `0x5BB0`、isopen `0x3A70`。

| 场景 | 步骤 | ret | ai/+0x0E | link_head | node_ptr | 节点非零字节/3959 | 节点非零行 |
|---|---|---:|---:|---|---|---:|---:|
| S0 | after_ctor | — | 0 | null | null | — | — |
| S0 | after_binitworkarea | 1 | 0 | null | null | — | — |
| S0 | after_openarea | 1 | 1 | =node | 0x0169C5C8 | 460 | 46 |
| S0 | after_isopenarea | 1 | 1 | =node | 同 | 460 | 46 |
| S1 | after_openarea | 1 | 1 | =node | 0x011EC5C8 | 450 | 46 |
| S1 | after_loadafile | 1 | 1 | =node | 同 | 534（+158 字节变化，+112 新非零） | 58 |
| S1 | after_getlinnum | 1 | 1 | =node | 同 | 534 | 58 |
| S2 | after_openarea | 1 | 1 | =node | 0x0211C5C8 | 461 | 46 |
| S2 | after_attach | 1 | 1 | =node | 同 | 461（节点 0 字节变化） | 46 |
| S2 | after_loadafile | 1 | 1 | =node | 同 | 545 | 58 |

`_GetLinNum` 读回 `a=3, b=4`。调用方缓冲区与节点是两个不同对象：S1 中 workspace=`0x0168CA30`，node=`0x011EC5C8`。

## 3. 关键字段实测

- 节点 `+0x00`(u16)=1、`+0x04`=0、`+0x08`=0（`link_head==node`，next 为空）、`+0x9D`=0、`+0xACD`=0（线类型）、`+0xACE`=0、`+0xEB7`=0
- 节点 `+0x0E`：`_OpenArea` 后为 **0x0000**；`_LoadAFile` 后为 **0xFFFF**
- 节点 `+0xAC0` 区有 GBK `D7 D4 D3 C9` = 「自由」
- 节点 `+0x0660` 区有 ASCII 路径；`+0x0B00` 区有 `REC3.WL` 大写全路径
- 节点 `+0x0820` 起出现 3 组行记录（配合 `lin_num=3`），`+0x09C0…+0x0AB0` 为 `0xFF` 填充
- 缓冲区：`+0x04`=0x4460、`+0x0E`=ai、`+0x10`=is_open；`_LoadAFile` 前后缓冲区 **0 字节变化**

## 4. 三问三答（实测）

1. **`_OpenArea` 之后节点是否已经是「字段全零的空壳」？**
   否。节点非零字节 450–461，非零行 46 行，`+0x00=1`、`+0xAC0` 有「自由」、`+0x660` 有路径、`+0xACD=0`（线类型合法值），`link_head` 直接指向它。旧说的「空壳节点」与本次实测矛盾。
2. **`_LoadAFile` 对节点返回 0、对 tmp 返回 1 的原因？**
   节点 `+0x0E=0`，而 `_LoadAFile` 只把 `this+0x0E` 当 ai 传给内核（`FUN_1001bfe0`）；ai=0 时查表直接返回 0，装载被拒。缓冲区 `+0x0E=1`，所以能装。**同一个调用的输入是缓冲区，输出写进节点**：装载后节点变化 158 字节（`+0x0C..0x0F` 由 0 变 `FF FF FF FF`，`+0x820` 起新增 112 个非零字节），缓冲区 0 字节变化。
3. **`AttachArea` 是初始化还是纯字段赋值？**
   纯字段赋值。节点 0 字节变化；缓冲区 `+0x06` 被写回 0x4460，且 `+0x10`(is_open) 由 1 变 0，ai 不变（1→1）。它不是造区前置步骤。

## 4b. 与静态结构表的交叉核对（`docs/v2-p1-object-model.md`）

- 该表称节点 `+0x0E` 是计数字段（载入前 0、载入后 -1）：本次实测 `0x0000 → 0xFFFF`，一致。
- 该表称节点创建时即写 ID(+0x00)/槽位(+0x02)/类型(+0xACD)/状态位(+0xEB7)/名称(+0xAC2)：本次实测 `+0x00=1`、`+0x02=1`、`+0xACD=0`、`+0xEB7=0`、`+0xAC0` 区有 GBK「自由」，一致。
- **新增实测（该表未覆盖）**：`_OpenArea(1,0,0)` 的第三个 short 参数被写进缓冲区 `+0x06`，把构造器写入的 `0x4460` 清成 `0`（本次 after_openarea 实测 `this+0x06=0`）。按该表「B+0x04/+0x06 是版本号，>0x445f 为 6.7 新格式」，造区/保存前应传 `_OpenArea(1, type, 0x4460)` 保住版本字，或 `_OpenArea` 后补写。**这是推断链条上的待验证点**：读回路径传 0 不影响读取，但保存/追加是否因此走「新→旧」转换，需下一轮探针证伪。

## 5. Stage 2 第一枪：AutoLinkLine 实测（2026-12-06 17:04）

探针 `temp/bin_topology_probe.py`（38,446 B，sha256 `ee446108…e7bc`），结果 `temp/bin-topo-probe-r1.json`（81,469 B，sha256 `487FDA37…597380`）。

**门禁 12 项全绿（实测布尔值）**：`open_ret_positive`、`open_ret_equals_ai`、`workspace_open`、`workspace_version`（`B+0x06==0x4460`）、`lookup_nonnull`、`node_id_equals_ai`、`node_type_wl`、`load_ret_one`、`node_status_clear`、`wl_object_nonnull`、`line_count_ret_positive`、`line_count_positive`。

调用前状态：`ai=1`、`node=0x01E0xxxx`、`node+0x00=1`、`+0xACD=0`、`+0x143=0`、`+0xE5F=31515952`、`+0xE63=31515896`、`+0xEB7&0x1E=0`、`_GetLinNum=3/4`、`+0xAC2` = GBK「自由」。

`heap_valid` 从 `after_prepare_gis_env` 到 `before_topology:lookup` 每一步都是 `true`。

调用 `AutoLinkLine(ai=1, 0, 0.0001, 180.0)`（ordinal 36，RVA 64032=0xFA20，stdcall，24 字节）：

- 进程 `exit=0xC0000374`，无返回值，`heap_valid` 变 `false`
- 失败位置 `current_step=AutoLinkLine`、`phase=native_call`

**结论（实证）**：在文档给出的全部前置条件满足、堆在调用前完好的情况下，`AutoLinkLine` 仍然堆损坏。因此历史 `0xC0000374` 既不是「节点空」，也不是「ai 不对」。同时说明：`p1_region_build.py` 的默认参数映射是 `slot1=0, slot2=0, slot3=ai`（`autolink_args=[0,0,"ai",0,0,0]`），**r40 六组连槽 1 都不是合法 ID**，该矩阵不能作为任何模型结论的依据。

**待办**：槽 2 换成节点指针的对照未跑成（codex 通道被网关 safety 拦断两次：`blocked by our safety systems` 与 `possible cybersecurity risk`）。下一枪要拿到崩溃时的 **faulting EIP**（在子进程装 Vectored Exception Handler，把 `ExceptionAddress`/`EIP` 写进 JSON），才能定位是 `_ClearTopo` 的哪个解引用，而不是继续猜槽位。

## 6. 弹窗检测的有效性（重要边界）

- 64 位进程实测 `EnumWindows` 正常：`total=328, visible=19`（PowerShell 现场）。
- 32 位非 NX 子进程里同一调用返回 `enum_windows_return=false`、`top_level_windows=0`，导致「弹窗检测器自检」无法通过。
- **影响**：`native_verify` 等既有 32 位子进程里的 `detect_modal_dialogs(...)=[]` 很可能一直是空结果，以往的「零弹窗」结论不能作为强证据。本轮之后的弹窗判定应放在 64 位父进程做，并先自检能枚举到自建窗口。

## 7. 边界与下一步

- 本探针**没有**调用 `AutoLinkLine` / `_TopoCheck` / `_AutoMakeRegion` / `_SaveAFile`，所以「节点非空」只否定「空壳」假设，不证明造区可跑。
- 待验证（按 `docs/v2-p1-object-model.md` 的序列定参）：`ctor → _OpenArea(B,1,type,0x4460) → _LoadAFile(B,…) → _GetLinNum>0`，然后拓扑函数传 **ai**（不是 B 指针、不是节点指针）。第一枪建议 `AutoLinkLine(ai, node, tol…)`；若仍 `0xC0000374`，则根因不在节点内容，而在这组函数所需的其它运行时状态。
- 复现入口：`temp/dispatch-bin-struct-probe-r{1,2,3}.md` 与 `temp/codex-bin-struct-probe-r{1,2,3}.log`。
