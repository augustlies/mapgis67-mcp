# V2 P1「真拓扑造区闭环」验收方案

> 状态：P1 预备验收方案；不是原生接口已打通或真机已验收的声明。夹具测量以 `temp/p1_fixtures/manifest.json` 为准。所有命令使用指定 venv。

## 1. 文档定位与核心边界

本方案承接 `docs/v2-dual-engine-routing.md` 的双引擎路由、`docs/v2-p1-region-build-design.md` 的造区流程及 ABI 门禁、`docs/v2-native-interface-contract.md` 的符号/原型证据，并遵循 `src/mapgis_mcp/models.py` 的 `RegionBuildData`、`ToolResult`、`ErrorCode` 模型。64 位控制面为 `server.py`/`local_backend.py`，不得加载 32 位 DLL；仅经 `127.0.0.1` 回环 JSON-RPC 调用隔离的 32 位 x86 `WorkerHost`。宿主负责授权检查、SLIB、工作区、原生拓扑/保存/属性与弹窗看门狗，控制面负责路由、输入输出路径约束、作业结果和发布协调。

P1 实装有 B 类接口前置门禁：所有未反修饰 C 导出及 `[NONAME]` ordinal，先按原生接口契约执行 `dumpbin /exports`、`dumpbin /disasm`，确认入口、栈帧、参数及调用约定，再在隔离宿主验证。COM `partial/unsupported` 同样不可调用。门禁未通过即阻塞。V1 `build_regions_preview` 仅为 Python 预览，严禁伪装真机造区或落盘 `.wp`；真机结果必须 `simulated=false`，并有独立读回证据。

## 2. 真机前置环境与安全护栏核验清单

- [ ] 每次原生调用前确认 `D:\Gis\mapgis67\DogServer67.exe` 进程就绪；缺失时不探活、不加载 DLL，返回 `ERR_SDK_DONGLE_NOT_FOUND`。
- [ ] 先将系统库目录设置为 `D:\GIS\mapgis67\Slib`（须含 `Subgraph.lib`），路径显式 UTF-8→GB18030 后传入，读回并逐字节/解码核验。禁止依赖 basroot.dll 陈旧默认 `C:\TOOLS\MAPGIS67\SLIB`，避免“不能打开子图库，请重新设置系统库目录”模态框；设置接口本身未解码前不得调用。
- [ ] `#32770` 看门狗全程覆盖初始化、线转弧段、剪断查错、拓扑造区、保存、属性关联及关闭。捕获后记录标题/PID/时间、发送 `WM_CLOSE`、中止任务并隔离宿主，返回 `ERR_MODAL_DIALOG_BLOCKED`；不可把关窗当成功。严禁调用设计文档黑名单中的文件选择、进度/通知、属性统计/编辑等交互 API。
- [ ] 所有读写只用 `temp/p1_fixtures/` 的派生副本或 pytest `tmp_path`。`sdk/samples/` 原件及本目录四个只读基准副本测试前后 SHA-256 不变；写入只落同目录隐藏 staging，成功校验后 `os.replace`。

## 3. P1 真实 `.wl` 样本夹具清单

下表为 venv Python 对副本实际读取的 V1 基线；拓扑错误按规则统计，面积单位沿用输入坐标单位平方。

| 文件 | 字节 | SHA-256 | 要素 | bounds [xmin,ymin,xmax,ymax] | V1 错误（总数；悬挂/自交/短线/重叠） | 预览（区/残线/面积） | P1 用途 |
|---|---:|---|---:|---|---|---|---|
| `06_ZK.WL` | 48220 | `21edbf24ad36bedf65afb2ade930c680f83dada510582da384f8cd5f7273f36a` | 55 | [5950.70705, 40912.29562, 6736.17045, 41726.8363] | 0；0/0/0/0 | 55 / 0 / 390.60685 | 干净闭合正向基线 |
| `04_TC.WL` | 31206 | `aeb359ad06361fc8838ca44d60d94d60259badedff318130657369dc41ff7db3` | 32 | [5680.0167, 40844.06528, 6766.07088, 41494.36194] | 22；20/2/0/0 | 24 / 14 / 4548.036175 | 混合缺陷、剪断与残线 |
| `00_图列.WL` | 19270 | `59d652184c75d207008a94b18c5027e6348cea29ddce83939886982ed413099e` | 92 | [551.245731102292, 111.86168573263436, 651.3752306950678, 668.49005677879] | 91；90/1/0/0 | 62 / 59 / 8708.253775 | 设计指定 MVP 与复杂缺陷 |
| `02_PM.WL` | 15834 | `3e65da80c6721b7e27838bcf8f045669811804fe91cda3d45c283ed347006311` | 34 | [6099.62121, 40300.68493, 6666.23834, 41722.5977] | 68；68/0/0/0 | 0 / 34 / 0 | 纯开放线负向边界 |

清单为 V1 观测基线，不是原生结果承诺。属性用例须从夹具另复制到 `tmp_path`，在该派生副本显式定义字段名、类型和字节长度，并写入中文值；按 GB18030 实际编码字节数校验定长（而非字符数），再读回验证 UTF-8 解码一致。测试超长值应拒绝且不发布；不得改写基准夹具或样本原件。

## 4. P1 端到端验收用例矩阵

通用断言：结果必须通过 `ToolResult[RegionBuildData]` 校验；成功时 `status="succeeded"`、`error is None`、`simulated is False`、`data.output_wp_path` 指向发布文件、`data.regions_created` 与 V1 Reader 读回区数一致且大于零。异步调用允许先有 `job_id`/pending，最终轮询到终态。失败时 `status="failed"` 且 `error.code` 为约定 `ErrorCode`，不允许成功空壳。读回用 V1 `pymapgis.Reader` 检查区数、拓扑表、每个 geometry 有效性及属性字段/记录；预览数量只作输入预期参考，不替代真机断言。

| 用例 | 输入及模式/参数 | 预期输出与读回断言 |
|---|---|---|
| P1-01 正向基线 | `06_ZK.WL` 派生 tmp_path 副本；`MAPGIS_BACKEND=hybrid`，`topology_build_regions(auto_clip=True,min_line_length=0,async_mode=False)`，显式原生路由 | 线转弧段→真拓扑→原子 `.wp`；通用成功断言成立，55 个闭环预期与实际造区数/读回区数一致；确认拓扑表存在且 geometry 有效。 |
| P1-02 混合缺陷与自动剪断/残线 | 分别用 `04_TC.WL`、`00_图列.WL` 副本，比较 `auto_clip=True/False`，另设有依据的 `min_line_length` 阈值 | 记录每组 `RegionBuildData.regions_created` 与 `unclosed_residuals`（`TopologyError.code/ent_ids/coordinate`），过滤阈值前后可解释；确认有效可成区数量及残线如实报告，不能把 V1 预览冒充宿主结果。基线参考 24/14、62/59。 |
| P1-03 纯开放线负向边界 | `02_PM.WL` 副本，hybrid SDK，默认剪断参数 | 不得报告伪造成功区；明确失败 `ErrorCode` 或终态 0 区并无有效 `.wp` 发布。目标不存在时无目标/半成品；目录无 staging。V1 基线 0 区、34 残线。 |
| P1-04 区属性关联与 GB18030 | P1-01 输出仍在 staging；派生测试字段定义（中文字段名/中文定长属性值、关联键） | 验证编码往返无乱码、字段长度按 GB18030 字节计算；超长拒绝且不发布；读回确认字段、记录与几何关联正确。属性流程不得打开统计/编辑弹窗。 |
| P1-05 原子发布与异常回滚 | tmp_path 输入及同目录 staging/目标；注入目标只读、写失败和中途异常 | staging 为隐藏临时名，成功才 `os.replace`；失败保留原目标字节哈希，宿主工作区已关闭/Detach/释放，零 `.tmp`/staging 残留；工具返回失败及明确错误，绝不返回假成功。 |
| P1-06 授权缺失与 `#32770` | 隔离环境分别停止 DogServer67、受控触发 SDK 对话框 | 未授权立即 `ERR_SDK_DONGLE_NOT_FOUND` 且不探活；看门狗超时内关闭对话框、隔离宿主，返回 `ERR_MODAL_DIALOG_BLOCKED`，输出不发布、资源清理。 |
| P1-07 V1 零回退与路由兼容 | `MAPGIS_BACKEND=local` 与 `hybrid`；既有快读/导出/属性读写及 P0 路由、宿主回归 | local 维持纯 Python；hybrid 的快读/导出/基础属性行为不回退，只有 SDK 能力转发。全量 pytest（含 P0 路由/宿主回归）0 failed；不得因缺真机环境跳过并宣称通过。 |

## 5. 实跑步骤、门禁指标与阻塞说明

当前为预备方案；没有已实现的真机造区链时 P1-01 至 P1-06 状态均为阻塞/未验收。解阻必须先完成 x86 宿主与授权/SLIB门禁、B 类反汇编和 ABI/结构验证，再运行真机用例。

在仓库根目录运行（参数按实现提供的探活入口调整；禁止把预览命令当探活）：

```powershell
$py = 'C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe'
& $py -X utf8 -m pytest -q
$env:MAPGIS_BACKEND = 'hybrid'
& $py -X utf8 -m mapgis_mcp.server --transport http --host 127.0.0.1 --port 8000
# 真机探活须经已实现的 diagnose(check_dongle=True)/WorkerHost 接口执行并保存 JSON 证据
```

门禁指标：授权可用、SLIB 设置并读回准确、全链路无未处理模态框、SDK 成功结果 `simulated=false`、`.wp` 独立读回区数/拓扑/几何（及属性用例字段）一致、原子替换成功、失败回滚无残留、原件哈希不变、pytest 0 failed。若 32 位宿主 SLIB（`basroot.dll`）或 `Topo60.dll` B 类接口尚未完成反汇编解码，P1 必须保持明确阻塞态，不得跳过真机核验或以 V1 polygonize 代替。

交付自检：
1. 用指定 venv 对 `sdk/samples/` 四原件与夹具逐一 SHA-256 比对，并核验 manifest 所有 `sha256_match=true`。
2. 核对 `git status --short` 仅出现本方案允许新增的文档/夹具；不得触及 `src/`、`tests/`、`pyproject.toml`、其他既有 docs 或 `sdk/samples/`。
3. 验证 `temp/p1_fixtures/manifest.json` 可按 UTF-8 解析，记录样本数量、字节数、哈希、测量值和角色均完整。

## 第 19 轮：极简夹具与 `.wp` 字节级验真

本轮新增三个独立极简 `.WL` 线夹具，均由 `geopandas.GeoDataFrame` + `pymapgis.write` 写入 `temp/p1_fixtures/minimal/`，并由 `pymapgis.Reader` 读回检查。

| 文件 | 要素数 | 预期造区数 | 用于验证什么 |
|---|---:|---:|---|
| `minimal/rect3.WL` | 3 | 3 | 三个互不相交的闭合矩形环，正向最小造区输入 |
| `minimal/bowtie.WL` | 2 | 1 | 蝴蝶结自相交线与正常闭合矩形并存，验证拓扑查错可报告自相交 |
| `minimal/openline.WL` | 2 | 0 | 两条开放线，不应产生区；验证首尾不闭合的负向边界 |

`.wp` 验真由 `temp/p1_fixtures/minimal/verify_wp_bytes.py` 提供，只读检查如下：

| 检查项 | 判定 |
|---|---|
| `exists` | 文件存在且大小 > 0 |
| `header_magic` | 前 4 字节 == `b"WMAP"` |
| `header_signature` | 第 4..8 字节 == `` b"`D23" `` |
| `header_const_words` | 第 8..16 字节 == `02 00 00 00 91 02 00 00 10 00 00 00` |
| `reader_loadable` | `pymapgis.Reader(path).geodataframe` 不抛异常 |
| `region_count` | 读回要素数 == `expected_regions` |
| `geometry_valid` | 所有几何 `is_valid` 为真 |
| `geometry_type` | 所有几何类型 ∈ `{Polygon, MultiPolygon}` |
| `no_zero_area` | 所有几何 `area > 0` |
| `no_tmp_residue` | 同目录无 `*.tmp` / `.*.tmp` |

实测头部常量 `header_bytes_0_15_hex` 为 `574d4150604432330200000091020000`（`WMAP` + `` `D23 `` + `02000000` + `91020000` + `10000000`）。相同头部已在两个本机原生参考样本中实测：`D:\GIS\mapgis67\sample\FRAM 1000.WP`（2,913 B，SHA-256 `7548b7c54f9c1220c8da6d2317a21761820f682da8d8910628fbbc69d7ee634c`）及 `pymapgis.testing.testdata_path("LDZOFBB002.WP")` 所指文件（21,426 B，SHA-256 `b4350f354e77f7cebcc8d90c97022e7534e8f4fea6e77126df0ffb00e16f5433`）。本轮 V1 Writer 的三矩形区往返实测写出 3,333 B，头 16 字节与原生参考一致，Reader 读回 3 区且几何有效；完整测量数据见 `temp/p1_fixtures/minimal/wp_layout_baseline.json`。

**本轮只做头部常量与 Reader 读回校验，不声称已解析弧段/拓扑/属性块内部布局。** 待真造区产出首个 `.wp` 后，再以该产出与本机原生样本做逐块差分。

## 第 20 轮：极简合成样本与可验证字节级验真

本轮在 `temp/p1_fixtures/minimal/` 使用 V1 `pymapgis.write()` 生成 6 个合成图层，以 `pymapgis.Reader` 读回；软删除仅作用于独立副本。`temp/p1_fixtures/minimal/verify_layer_bytes.py` 为纯只读验真器。

### 三种图层的头部常量

| 类型 | 魔数（前 8 字节） | 第 8 字节 | `0x008` u32 | `0x00C` u32 | `0x010` u32 |
|---|---|---|---|---|---|
| `.wl` | `WMAP` + `` `D21 `` | `0x31` | **0** | **657 (0x291)** | 16 |
| `.wt` | `WMAP` + `` `D22 `` | `0x32` | **1** | **657 (0x291)** | 16 |
| `.wp` | `WMAP` + `` `D23 `` | `0x33` | **2** | **657 (0x291)** | 16 |

硬断言为 `[0,4)` == `b"WMAP"`；`[4,8)` 分别为 `` b"`D21" `` / `` b"`D22" `` / `` b"`D23" ``；`[8,12)` LE u32 为 0/1/2；`[12,16)` LE u32 为 657；`[16,20)` LE u32 为 16。

### 合成样本用途与读回

| 文件 | 用途 | Reader 实测 |
|---|---|---|
| `single_point.WT` | 单点 `(100, 200)`，`ID=1` | 1 要素，Point |
| `two_points.WT` | 两点 `(0,0)`、`(10,10)`，`ID=1/2` | 2 要素，Point |
| `single_line.WL` | 单条 `(0,0)→(100,0)`，`ID=1` | 1 要素，LineString，不闭合 |
| `ring.WP` | 一个闭合方形环，`ID=1` | 1 区，面积 100 |
| `ring_with_island.WP` | 外环 30×30，内环 10×10（带岛），`ID=1` | 1 区，MultiPolygon 读回，面积 800 |
| `soft_deleted.WP` | 三个区的独立副本上 `delete_features(compact=False)` 删除 `ID=2` | Reader 读回 2 要素（ID 1、3）；`active_records` 3→2；`logN` 与 `active_flag` 均 `not_exposed_by_pymapgis` |

软删除操作前后 SHA-256、Reader 读回要素数及副本未修改核验均记录于 `temp/p1_fixtures/minimal/soft_deleted_evidence.json`；每次重新构建可能产生不同的完整文件 SHA-256。Reader 未暴露 `logN`/`active_flag`，不得由读回行数推断其底层字段或布局。

### `verify_layer_bytes` 检查项

| 检查项 | 判定 |
|---|---|
| `exists` | 文件存在且 size > 0 |
| `magic_wmap` | `[0,4)` == `b"WMAP"` |
| `magic_signature` | `[4,8)` 等于相应图层签名 `` b"`D21" `` / `` b"`D22" `` / `` b"`D23" `` |
| `file_flag` | `[8,12)` LE u32 == wl/wt/wp 对应的 0/1/2 |
| `word_0c` | `[12,16)` LE u32 == 657 |
| `word_10` | `[16,20)` LE u32 == 16 |
| `reader_loadable` | `pymapgis.Reader(path).geodataframe` 不抛异常 |
| `feature_count` | Reader 读回要素数 == `expected_features` |
| `geometry_type` | wl 为 LineString/MultiLineString；wt 为 Point/MultiPoint；wp 为 Polygon/MultiPolygon |
| `no_tmp_residue` | 同目录无 `*.tmp` / `.*.tmp` |

验真器在 docstring 与每个返回结果的 `notes` 中明示其限制：本函数只校验已验证的头部常量与 Reader 读回结果。固定区长度（57/93 B）、40 B 区信息块、24 B 拓扑块、`rdat[0]`、正负弧段号分隔符、`0x09–0x0C` 颜色字段等外部报告声称的布局，在本机样本上**未获得字节级验证**，故不纳入断言。待真造区产出首个 `.wp` 后，以产出与本机原生样本做逐字节差分，再行确认。

### 未验证布局清单

下列内容均为外部报告声称，但本机实测不支持或无法验证，不作为硬断言：

| 报告声称 | 实测结果 | 处置 |
|---|---|---|
| `.wt` 固定区 **93 B**、`.wl`/`.wp` 固定区 **57 B** | 在 `0x30` 之后到 `0x80` 区间**全部为 0x00**，采样样本中**无法从字节层面定位固定区边界** | **不得断言固定区长度**；只记为「报告声称，未经验证」 |
| `0x09–0x0C` 颜色字段类型 | 该区间位于魔数 `` `D2x `` 内部，实测为 ASCII `'D'`/`'2'`/`'1'`/`'2'` 等**魔数字节**，不是颜色字段 | **报告此项与本机样本冲突**，不得使用 |
| `rdat[0]`、正负弧段号与 `0` 分隔符、24 B 拓扑块、40 B 区信息块 | **无任何本机实测依据** | **不得写入任何硬断言**，只能在文档里标为「外部报告声称，待真造区产出后差分验证」 |

**本机实测支持的只有 `[0,20)` 的头部常量与 Reader 读回，不含任何块级布局。**

## 第 21 轮：造区判定器与零区负向断言

本轮交付造区结果的统一判定器，并据实测修订负向边界判法。

### 判定器 `judge_region_wp.py`

位置 `temp/p1_fixtures/minimal/judge_region_wp.py`，只依赖 venv 的 `pymapgis` 与标准库（`shapely` 可选导入）。stdout 输出单个 JSON，诊断走 stderr。

三行用法：

```powershell
$py = 'C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe'
& $py temp\p1_fixtures\minimal\judge_region_wp.py <wp路径> --expect-regions N [--json-out <结果json路径>]
# 退出码：0=全 pass，1=任一 fail，2=无法判定（含 not_checked 项、文件不可读、参数错误、json-out 写失败）
```

判定项共 12 项，逐项给出 `status` 与实测值，不只给总评：

| # | 检查项 | 判定 |
|---|---|---|
| 1 | `header_magic` | `[0,4)` == `b"WMAP"` |
| 2 | `header_signature` | `[4,8)` == `` b"`D23" `` |
| 3 | `word_008` | `[8,12)` LE u32 == 2 |
| 4 | `word_00c` | `[12,16)` LE u32 == 657 |
| 5 | `word_010` | `[16,20)` LE u32 == 16 |
| 6 | `reader_loadable` | `pymapgis.reader.Reader(path)` 不抛异常 |
| 7 | `region_count` | 读回要素数 == `--expect-regions` |
| 8 | `geometry_valid` | 每区 `is_valid` 为真 |
| 9 | `rings_closed` | 每区外环与全部内环 `is_ring` 为真 |
| 10 | `area_positive` | 每区 `area > 0` |
| 11 | `self_intersection` | 每区所有环 `is_simple` 为真；`shapely` 未安装时该项为 `not_checked`，**不得记 pass** |
| 12 | `no_tmp_residue` | 同目录无 `*.tmp` / `.*.tmp` |

`not_checked` 语义：既不是 pass 也不是 fail，存在即整体退出码为 `2`。这样"未判定"永远不会被当成"通过"。

`--json-out <path>` 把与 stdout 相同的 JSON 以 UTF-8 无 BOM 落盘（结尾带换行，不产生 `.tmp` 残留），供二进制线与 CI 取证比对；写失败时 stderr 输出 `JSON_OUT_WRITE_FAILED: <类型>: <消息>` 并退出码 `2`，不改变原判定结果。

### 零区负向断言（修订 P1-03 判法）

**实测结论：V1 纯 Python 能产出合法的 0 区 `.wp`。** 依据 `temp/p1_fixtures/minimal/judge_selftest/zero_regions.WP`：

| 项目 | 实测值 |
|---|---|
| 生成方式 | `pymapgis.write(GeoDataFrame({'ID': []}, geometry=[]), path, geometry_type='POLYGON')` |
| 字节数 | 2388 |
| SHA-256 | `6789425DD3E5060A60CA1DB70F0FE5B9939053C779997FEB179C577927A4901D` |
| 头部 `[0,20)` hex | `574D415060443233020000009102000010000000` |
| 头部常量 | `WMAP` + `` `D23 `` + `0x008`=2 + `0x00C`=657 + `0x010`=16（五项全符合 `.wp` 标准） |
| 判定器结果 | `verdict=PASS`、`exit_code=0`、`region_count=0` |

注：不带 `geometry_type='POLYGON'` 时 `pymapgis.write` 会抛
`WriterError: cannot detect the geometry type of an empty GeoDataFrame`，故 0 要素写出**必须显式指定几何类型**。

由此修订 P1-03「纯开放线负向边界」的判定：**不得只判"未产生文件"**。负向用例必须判「**产出文件合法（第 1–5 项头部常量全通过）+ `region_count == 0`**」，即 `judge_region_wp.py <wp> --expect-regions 0` 退出码为 `0`。

理由：只判"没产文件"无法区分「拓扑正确地判定为 0 区」与「整条链路失败、什么都没写出来」；要求产出合法空文件，才能把"正确地产出 0 区"与"链路崩溃"分开。

真机造区链接通后，`02_PM.WL`（V1 基线 0 区、34 残线）须按此判法验收；若真机侧确实选择不落盘而是显式返回 `status=failed` 或 0 区并附明确 `ErrorCode`，则须在文档中记录该选择与依据，不得两种判法混用。

### 边界说明

`zero_regions.WP` 由 V1 写出，用于证明**判定器本身**能正确处理 0 区并给出正确退出码；它**不是**真机造区产出，不构成 P1 真机验收已通过的证据。真机 `.wp` 产出后仍须按第 4 节通用断言独立读回，且原件与基准夹具哈希不变。

## 第 33 轮：P1 新验收定义（纯 Python 造区 + 双重读回）

纯 Python 造区产出的 `.wp`，只有在 **`pymapgis` 读回**与 **32 位 MapGIS 6.7 原生 `_LoadAFile` 读回**都通过时，才算 P1 达成。

旧定义要求「真机 Topo60 原生造区」；该路线已按用户拍板止损并归档，本定义改为「纯 Python 生产 + 原生校验」。

### 验收判据

| 环节 | 判据 |
|---|---|
| 纯 Python 造区 | 输出 `.wp` 存在且非空；`regions_created == 预期区数`（`rect3.WL` = 3） |
| 头部常量 | `[0,4)`=`WMAP`、`[4,8)`=`` `D23 ``、`0x008`=2、`0x00C`=657、`0x010`=16 |
| `pymapgis` 读回 | `region_count > 0` 且 `== 预期`；几何全部 `is_valid`；面积 > 0 |
| 原生 `_LoadAFile` 读回 | `verify_native_readback(path)["ok"] is True` 且 `reg_num > 0` |
| 写操作安全 | 输出只写 `tmp_path`；输入副本与 `sdk/samples/` 原件 SHA-256 前后一致 |
| 异常输入 | 未闭合线 → `regions_created == 0` 且有残线；自相交 → 明确报告；路径不存在 → 明确错误 |

### 当前实现状态

- `local_backend.mapgis.topology_build_regions` **目前仍为 `preview_only`，不落盘**（`output_wp_path: None`），故「造区落盘」两项用例当前为 `skip`。
- `mapgis_mcp.native_verify.verify_native_readback` **尚未实现**，故原生读回用例当前为 `skip`。
- 一旦上述两项实现落地，`tests/test_p1_python_region_acceptance.py` 中对应的 skip 分支会自动转为真断言，**无需改测试**。

### 本机实测基线

- `rect3.WL` SHA-256 = `05a122401bb803f7631c55f35bee2554849e4cc0b7d839d973ff8bb831c458b8`。
- `ring.WP` 预期面积：`100.0`。

## 第 34 轮：原生读回假红灯根因（沙箱内加密狗探测被拒）

### 现象

在 codex `workspace-write` 沙箱内运行 `tests/test_p1_python_region_acceptance.py::test_native_readback_ok`，
`verify_native_readback("temp/p1_fixtures/minimal/ring.WP")` 返回：

```json
{"ok": false, "reason": "ERR_MODAL_DIALOG_BLOCKED",
 "dialogs": [{"class_name": "#32770", "title": "错误", "dismissed": false}],
 "file_size": 2699, "slib_dir": "D:\\GIS\\mapgis67\\Slib", "crashed": false}
```

即：MapGIS 弹出了标题为「错误」的 `#32770` 对话框，看门狗拦截后返回 `ERR_MODAL_DIALOG_BLOCKED`。

### 沙箱外对照实测

同一函数在沙箱外由派单方独立实测：

| 对象 | 结果 |
|---|---|
| 原生 `FRAM 1000.WP` 副本 | `ok=true, reg_num=1`，零弹窗 |
| 夹具 `ring.WP` | **`ok=true, reg_num=1`**，零弹窗 |

沙箱外复跑 `tests/test_p1_python_region_acceptance.py` → `4 passed, 2 skipped`，`test_native_readback_ok` 通过。

### 头部逐字节比对

`ring.WP` 与原生 `FRAM 1000.WP` 前 64 字节**完全一致**：
`57 4D 41 50 60 44 32 33` + `02 00 00 00` + `91 02 00 00` + `10 00 00 00`。

### 根因（两层）

**第一层：进程探测被沙箱拒绝。**
`src/mapgis_mcp/worker_runtime.py:87` 的 `_dog_processes()` 通过
`subprocess.check_output(["tasklist", "/FI", "IMAGENAME eq DogServer67.exe", ...])` 探测加密狗进程。
codex `workspace-write` 沙箱内 `tasklist` 被拒绝访问，该函数的
`except (OSError, subprocess.SubprocessError)` 吞掉异常并**返回空列表 `[]`**，
上层据此判定「DogServer67 未运行」。

**第二层（关键，此前的分析均遗漏）：父进程的 monkey-patch 不跨越子进程。**
`src/mapgis_mcp/native_verify.py:148-157` 用 `external_dogserver` 覆盖了
`worker_runtime.ensure_dogserver`（返回 `external=True, running=None, checked=False`），
但该覆盖**只存在于父进程**。真机调用发生在**32 位子进程**中，子进程重新 `import worker_runtime`，覆盖失效。

`native_verify.py:52` 虽把 `MAPGIS_DOGSERVER_EXTERNAL="1"` 传给子进程，但
**`worker_runtime.py` 全文没有任何一处读取该变量**（全仓仅 `p1_region_build.py` 有 9 处消费）。
因此子进程仍走真实 `ensure_dogserver` → 进程探测失败 → 误判授权不可用 → MapGIS 初始化失败弹框。

### 结论

- 弹「错误」框**不是** MapGIS 拒绝纯 Python 产出的 `.wp` 内容。
- 该 `.wp` 头部与原生样本逐字节相同，沙箱外原生读回 `reg_num=1`。
- 这是**环境探测缺陷**造成的**假红灯**。

### 处置要求（待办，尚未落地）

1. 外部模式（`MAPGIS_DOGSERVER_EXTERNAL="1"`）下，**`worker_runtime.ensure_dogserver` 自身**必须读取该变量并跳过进程探测与启动尝试，不能只依赖父进程 monkey-patch。
2. **严禁 `ensure_dogserver(launch=True)`**，严禁自行启动 `DogServer67`。
3. 探测被拒时**不得伪装成「授权不可用」**，应给出可区分的 `reason`（例如 `ERR_DOGSERVER_PROBE_DENIED`），使调用方能分辨「环境探测被拒」与「MapGIS 真的拒绝文件」。
4. 不得借修复放宽判据：`ok=True` 仍须同时满足读回成功且要素数 > 0。

### 纪律

**不得用 skip 掩盖真实失败**：仅当「原生校验入口不存在」时允许 `skip`；读回失败必须让测试变红。

### 附带核验

- **架构约束**：`src/mapgis_mcp/server.py:210-217` 的 `mapgis_topology_build_regions` 只有一行
  `return await execute(...)` 转发，无业务逻辑，符合「`server.py` 只做 MCP 协议路由与参数校验」。
- **当前实现状态**：`src/mapgis_mcp/local_backend.py:582` 仍返回 `"status": "preview_only"`、
  `"output_wp_path": None`；`src/mapgis_mcp/topology.py` 仅有 `build_regions_preview`、无落盘函数。
  故「纯 Python 造区落盘」**尚未实现**，`tests/test_p1_python_region_acceptance.py` 中两个造区用例仍为 `SKIP`。
