# C API 路线复盘与原生读回校验交接

归档日期：2026-12-05（Asia/Shanghai）。本档归档已有实验，不授权重试造区或修改 MapGIS 安装目录。

证据分级：**实证**包括已有日志、原始内存快照、反汇编与反编译输出；**推断**表示由这些观察导出的解释或路线判断。反编译伪代码不是原始源码。下列 `100xxxxx` 地址均采用对应 DLL 的首选基址 `0x10000000`；实际进程地址须按模块基址换算，不能混用 bas60 与 Topo60 的同名地址。

## 1. 最终判定

**推断（当前路线判定）**：`C60_WorkArea` + `Topo60` 裸内存调用方式**在当前信息下不可解**。已限定的六种组合全部耗尽；继续调整这六组参数没有证据收益。卡点指向 `AutoLinkLine` 内部所需而尚未构造出的运行时状态，而不是再次选择 node、tmp 或 NULL。具体缺失字段及其因果链尚未被动态追踪证明，不能将此判定扩大成“所有 C API 调用永远不可行”。依据：`temp/r40/matrix.json`、`temp/r40/report.md`、`temp/r39/interpretation.json`。

## 2. 六组实测矩阵

**实证**：以下逐行对应 `temp/r40/matrix.json` 的同名 `group`；对应过程日志见 `temp/r40/report.md` 与 `temp/r40_run.log`。T2 的 `_LoadAFile` 没有返回值，90 秒是宿主超时界限，不是函数返回码。

| 组 | 类型码 T | AutoLinkLine 的 param2 | `_OpenArea.ret` | `_LoadAFile.ret` | `lin_num` | AutoLinkLine 结果 |
|---|---:|---|---:|---:|---:|---|
| T0_node | 0（线） | node | 1 | 1 | 3 | `0xC0000374` 堆损坏 |
| T0_tmp | 0（线） | tmp | 1 | 1 | 3 | `0xC0000374` 堆损坏 |
| T0_0 | 0（线） | 0 | 1 | 1 | 3 | `0xC0000374` 堆损坏 |
| T2_node | 2（区） | node | 1 | 90 秒超时 | — | 未到达 |
| T2_tmp | 2（区） | tmp | 1 | 90 秒超时 | — | 未到达 |
| T2_0 | 2（区） | 0 | 1 | 90 秒超时 | — | 未到达 |

- **实证**：在三组 T0 条件下，node / tmp / 0 全部堆损坏，改变 param2 没有改变失败结果。来源：矩阵的 `autolink`、`active_step`、`child_exit_hex`。
- **推断**：不能再将问题归结为简单的“对象传错”；上述有限矩阵不足以证明任意 param2 都等价，但已经排除这三种参数替换能够修复问题。来源：前三组对照。
- **实证**：T=2 载入 `.WL` 在 `_LoadAFile(tmp)` 卡住，三次均超过 90 秒，未进入 AutoLinkLine。**推断**：不能靠 `_OpenArea` 类型码 2 直接装线数据来解决造区。来源：后三组的 `timed_out=true`、`loadafile.ret=null`。

## 3. 双对象分工

### 3.1 对象 A：MapGIS 内部链表节点

- **实证**：`_OpenArea` 内核 `10016FC0` 中，`100175C4: push 0F77h`，`100175D9: call 10076B34`，分配 `0xF77 = 3959` 字节。`10076B34` 经 MFC42 ordinal 823 的 operator_new 路径转至 msvcrt malloc；清零代码为 `989*4+2+1=3959` 字节。来源：`temp/r39/report.md` C1、`temp/r39_allocation_disasm.txt`、`temp/r39_allocator_disasm.txt`。
- **实证**：`100176EA: mov dword ptr [0x1008D898], ebx` 将节点挂进全局链表。来源：`temp/r39_node_init_disasm.txt`、`temp/r39/static_excerpt.txt`。
- **实证**：节点 `+0x00` 为 u16 ID，`+0x04` 为 prev，`+0x08` 为 next；`+0xACD` 与类型码有关，`+0xEB7` 与状态位有关，`+0xAC0` 附近确有 GBK 中文字节内容。来源：`temp/r39/report.md` C2、`temp/r39/layout.json`、`temp/r39/node.bin`、`temp/r39_node_init_disasm.txt`。字段语义命名属于结合指令与对照数据的**推断**，不是完整结构体声明。
- **实证**：它不是空壳。r39 纠正了此前按调用方布局检查、误得“字段全零”的判断；`node_is_empty=false`，中文内容与非零字段都存在。来源：`temp/r39/interpretation.json`、`temp/r39/report.md`。不得继续引用被纠正的全零判断。

### 3.2 对象 B：调用方分配的 C60_WorkArea 缓冲区

- **实证**：调用方分配 `0x4000` 字节，经构造器后 vtable 为 `bas60_base+0x7B424`。`_OpenArea` 把 ai 写进 `this+0x0E`，把 `is_open=1` 写进 `this+0x10`，把 `param_3` 写进 `this+0x06`。来源：`temp/r39/layout.json`、`temp/rea-decomp/bas60/functions/0x10006510.c`。
- **实证（措辞校正）**：这些是关键状态写入，不应把“只写这三处”理解为完整写集合；同一伪代码还按参数分支写入 `this+0x0C`。来源：`0x10006510.c` 第 23–33 行与 `temp/r38_disasm_raw.txt`。
- **实证**：`_LoadAFile` 在对象字段中只读取 `this+0x0E` 作为 ai，不读取对象 A 的指针或其他对象字段。来源：`temp/rea-decomp/bas60/functions/0x100038e0.c` 第 22–25 行：

```c
FUN_1001bfe0(param_1,
    CONCAT22((short)((uint)this >> 0x10), *(undefined2 *)(this + 0xe)),
    param_2, param_3, param_4);
```

**实证**：上述 CONCAT22 是反编译器对寄存器高低位的表达；可以确认低 16 位 ai 来源，不能据此虚构一个“关联指针”。来源：该伪代码及 bas60 `_LoadAFile` 反汇编，入口 `100038E0`。

### 3.3 当前死结与边界

**实证**：拓扑内部经 `FUN_10016b90(id)` 获取对象 A；`_LoadAFile` 则经对象 B 的 `+0x0E` 获取 ai。r39 扫描结果为 `node_pointers_into_tmp: []`、`tmp_pointers_into_node: []`，未发现两者直接指针互指，也不存在统一的 +8 位移布局。来源：`temp/r39/interpretation.json`、`temp/r39/static_excerpt.txt` 中 `10016B90` 查找函数。

**推断**：当前未解决的是拓扑所需运行时状态的构造与对象协作；简单把 A 当 B 或 B 当 A 都不可行。两者已有 **B.ai → ID 查找 → A** 的间接联系，不能将“未见指针互指”误写成“完全没有关联”，也不能仅凭快照证明所有运行阶段均无指针。来源：r39 报告开头的关联说明与 r40 失败矩阵。

## 4. 已解出的参数形态：留档，不再轮换尝试

下表的栈槽数量、返回清栈量与字段访问为**实证**；名称语义中尚无头文件的部分为**推断**。`this` 经 ECX 传递，不计入 __thiscall 的栈参数个数。

| 函数 | 形态 | 依据与出处 |
|---|---|---|
| AutoLinkLine | `(id, this, dbl_lo, dbl_hi, 0, 0)`，6 参，`ret 18h` | Topo60 `10012BFA: fld qword ptr [ebp+10h]`：p3+p4 合成一个 double。`docs/v2-p1-abi-notes.md` 第 1350 行；`temp/rea-decomp/Topo60/`；r40 三组实际调用。double 为距离容差的语义是推断。 |
| `_TopoCheck` | `(id, errbuf)`，2 参，`ret 8` | Topo60 `1000D11F: mov byte ptr [ecx],al`，`ecx=p2+29*ebx`；`1000D40D cmp ebx,7D0h`，2000×29=58000 字节。`docs/v2-p1-abi-notes.md` 第 1171 行。58000 是已见写入边界对应的缓冲区下限。 |
| `_OpenArea` | `(this, short, short, short)`，3 栈参，`ret 0Ch` | `?_OpenArea@C60_WorkArea@@QAEFFFF@Z`：QAEFFFF 的第一个 F 是 short 返回值，后面三个 F 才是参数。bas60 `10006510`、`temp/r38_disasm_raw.txt`、`temp/rea-decomp/bas60/functions/0x10006510.c`。 |
| `_LoadAFile` | `(this, path, "", "", "")`，4 栈参，`ret 10h` | p2～p4 对应 DSN/LOG/PSW（结合调用链解释）；空串实际读回 rect3 的 3 条线。bas60 `100038E0` 伪代码与 `temp/r40/matrix.json`。 |
| `_SaveAFile` | `(this, path, "", "", "")`，4 栈参，`ret 10h` | 与 `_LoadAFile` 对称，内部额外传入 `0x4460`；`temp/rea-decomp/bas60/functions/0x10003970.c`。只确认参数形态，不表示已验证造区保存成功。 |

## 5. 已排除的假设

| 假设 | 结论与证据分级 | 证据出处 |
|---|---|---|
| AttachArea（RVA 0x64D0）是挂接入口 | **实证：否**。只写字段，无 call，不操作链表。 | `temp/r38_disasm_raw.txt` 的 `100064D0–100064EA`，完整函数体见下。派单“11 条指令”并非函数体精确条数。 |
| `100505D0` 是挂接入口 | **实证：否**。先查 ID，随后纯读取 `[obj+0x9D]` 的 bit3 取反。 | `temp/r39_bas60_disasm.txt` 第 120812–120823 行：call 10016B90；mov al,[eax+9Dh]；not al；shr al,3；and al,1；ret 4。 |
| RVA 0x65C0 是 AttachArea | **实证：否**。它是后续另一个匿名函数，查询状态。 | `temp/r38_disasm_raw.txt`：`100065AF: ret 4`，随后 nop 分隔，`100065C5: call 100505D0`。 |
| `FUN_10016b90` 能查到调用方缓冲区 | **实证：否（本次快照）**。查到对象 A，未见与缓冲区直接指针互指。 | `temp/r39/interpretation.json`、`temp/r39/layout.json`。 |
| 以对象 A 作 this 调 `_LoadAFile` | **实证：否（r37 条件）**。`node+0x0E=0`，ai=0，返回 0。 | `temp/r37/reopen_node/`、`temp/r37/evidence.json`、`temp/r37_run.log`。 |

**实证**：AttachArea 函数体实际为以下 7 条指令；其后的 nop 和下一函数首指令不应并入函数体。来源：`temp/r38_disasm_raw.txt` 第 9–15 行。

```asm
100064D0: mov eax,4460h
100064D5: mov byte ptr [ecx+10h],0
100064D9: mov word ptr [ecx+4],ax
100064DD: mov word ptr [ecx+6],ax
100064E1: mov ax,word ptr [esp+4]
100064E6: mov word ptr [ecx+0Eh],ax
100064EA: ret 4
```

## 6. 不要重试清单

- **实证**：`vbW60Area.dll` 的 `b*` 桩，包括 `bOpenArea`、`bLoadFile`、`bSaveFileAs`、`bRegAsk*`，属于已调查的交互式 GUI 路径；`bOpenArea(1,0)` 弹出“MAPGIS 打开文件”模态框。**推断（执行约束）**：不再将这些入口当作无界面造区方案。来源：`temp/pi-p1-vbstubs.log`、`docs/v2-p1-abi-notes.md` 中 vbW60Area 实验记录。
- **实证**：`bOpenArea` 的 arg1 / arg2 组合已经过既有矩阵调查，arg2 为文件类型码（0=WL、2=WP、9=MPJ）。**推断（执行约束）**：不重试既有组合；“已穷尽”指既有实验集合，不表示穷举所有整数。来源：`docs/v2-p1-abi-notes.md`、`temp/pi-p1-vbstubs.log`。
- **实证**：COM WorkArea coclass 的 CLSID 为 `3ECB6564-8DC5-4480-93F2-0FFDFF1132A9`，`type_flags=0`；直调 `DllGetClassObject` 返回 `0x80040111 CLASS_E_CLASSNOTAVAILABLE`，没有工厂，不能沿该路径创建。来源：`temp/abi/typelib_full.json`、`temp/pi-p1-workarea-coclass-3.log` 第 17–33 行。r39 COM 检查只读注册表且没有调用 CoCreateInstance，不得把旧 HRESULT 说成 r39 新测结果。
- **实证／推断**：已调查的 `C60_WorkArea` 各 `b*` 转发实现仍落到 `FUN_10016b90` 的 ID 查表，换转发入口不能自动构造第 3 节缺失状态。来源：`temp/r39/static_excerpt.txt`、`docs/v2-p1-abi-notes.md` 的转发链记录。此结论限定于已观察入口。

## 7. 可用成果：v1.0 原生校验基础

| 成果 | 分级与可复用范围 | 证据出处 |
|---|---|---|
| 32 位 x86 宿主 | **实证**：`worker_host.prepare_nonx_x86_python` 生成／复用 `python-mapgis-nonx.exe`，配套完整 PYTHONPATH；r40 记录 PE machine=0x14c、magic=0x10b、NX=false。 | `src/mapgis_mcp/worker_host.py` 的同名函数；`temp/r40/matrix.json` 的 `child_executable`。 |
| SLIB 注入 | **实证**：`basroot!rt_LoadEnv` 入口 RVA 44608，8 字节补丁为 `mov eax,<GISENV>; ret 4`；GISENV 五段各 128 字节覆写，三进程 `all_patched=true`、`all_slib_ok=true`。只改进程内存。 | `temp/pi-p1-nonx.log` 第 146 行 `verify_rt_loadenv_patch_repeatable`；`worker_runtime._patch_rt_loadenv` 与 `_prepare_gis_env`。 |
| 免注册 COM 激活 | **实证**：`DllGetClassObject` 直调能力可用；MapGisBasCom1.dll 共 105 候选、80 工厂、48 实例。**推断**：能力可以保留，但不能由此推出 WorkArea 可创建。 | `temp/pi-p1-regfree-2.log` 第 12、27–29 行；WorkArea 反例见上一节。 |
| 原生 `_LoadAFile` 读回 | **实证**：rect3.WL 读回 3 条线；00_图列.WL 读回 92 条线。**推断**：这是 v1.0 输出兼容性校验的核心能力，读回成功不等于拓扑正确或属性完整。 | `temp/r40/matrix.json` T0 三组；`temp/r31_run.log` 第 435、636 行 `OPENAREA_WITH_PREINIT`；本轮复核见 `temp/r41/readback.json`。 |

**推断（本轮接口边界）**：`native_verify.py` 仅在隔离的 32 位非 NX 子进程内做构造、初始化、打开、载入和计数，不调用保存或拓扑函数，不导入 p1_region_build。输入样本只读；JSON 及 DLL 临时工作文件放在仓库 temp 独立目录。JSON 先写同目录隐藏临时文件，再 `os.replace`；finally 回收子进程与临时目录。依据：`src/mapgis_mcp/native_verify.py` 与本轮验收日志 `temp/r41_run.log`。

**实证（外部声明）**：DogServer67 PID 19512 由派单方在沙箱外管理；本轮原生入口设置 `MAPGIS_DOGSERVER_EXTERNAL=1`，环境准备中的授权检查由子进程局部替换为“外部实例，未查询”，不使用 tasklist、不启动或终止 DogServer。此声明不是本轮进程查询结果。来源：`temp/dispatch-bin-p1-archive.md` 第 2 条与 `native_verify.py`。

## 8. 本轮读回复核的边界

**实证**：`temp/r41/readback.json` 中 WL 副本为 `ok=true`、`lin_num=92`；小写 `.wl` 同样通过。初始按派单固定 `_OpenArea(1,0,0)` 序列读取 WT/WP 副本时，捕获“错误”模态框；`temp/r41/wt_readback.json`、`temp/r41/wp_readback.json` 保留这次失败。首次全量验收同时启用了既有 `test_native_readback_ok`，其 `ring.WP` 失败，见 `temp/r41_run_first.log`。通用错误标题不能用来断言 DogServer 不在运行。

**实证（最终实现）**：为满足 .wl/.wt/.wp 读回及既有验收，保持 `_OpenArea` 的三个 short 参数和 ai=1 校验，仅按扩展名选择第二参数：WL=0、WT=1、WP=2，即 `(1, area_type, 0)`。本轮副本复核结果：WT 成功、内置 LDZOFBB002.WP 读回 9 个区、ring.WP 读回 1 个区，均无弹窗、无崩溃、原件及副本哈希不变，见 `temp/r41/typed_readbacks.json`。这与失败矩阵“用 T=2 装 .WL”不同，未重新运行该矩阵或任何拓扑函数。最终全量结果见 `temp/r41_run.log`。

**实证**：`temp/r41/failure_paths.json` 分别记录受控休眠导致超时、子进程主动 exit(17) 和自有 MessageBox 弹窗三条错误路径；这是生命周期验证，不是新的 MapGIS 堆损坏实验。所持有的子进程句柄均已 wait 回收，见 `temp/r41/owned_processes.json`；没有做全局进程枚举。

**推断（实现取舍）**：派单同时要求 `subprocess.run(timeout=...)` 与持有 `proc` 后在 finally 中 kill/wait；run 不向调用方暴露 Popen 句柄。本实现选择 `Popen.wait(timeout=...)` 并显式 finally kill/wait，保留相同超时结果和可核对的回收逻辑。没有为了字面同时调用两种 API 而再引入一层原生宿主。

## 9. 后续若重启 C API 路线的建议起点

**推断（建议）**：先解决对象 A / 对象 B 的运行时协作与状态初始化，明确已有的 ai 间接关联何时不足；或从 `temp/rea-decomp/bas60/functions/0x10016fc0.c` 的完整伪代码入手，追踪 3959 字节节点的分配、类型分支、依赖子对象与状态写入，并与一个成功的原生 GUI 会话对照。起始地址为 bas60 `10016FC0`，查表函数为 `10016B90`，链表头为 `1008D898`。

**推断（门槛）**：只有获得新的结构证据或可复现的正确初始化序列，才值得设计下一轮实验。继续排列已经失败的 T / param2、误用 AttachArea 或尝试不可创建的 WorkArea coclass，不构成新证据；当前保留读回能力作为独立校验入口。依据：本档第 2–7 节的实测边界。
