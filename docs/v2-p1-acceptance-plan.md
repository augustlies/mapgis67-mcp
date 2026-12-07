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

## 第 35 轮：原生造区阶段二判据（三组独立判定 + 原生读回契约 + 岛口径）

### 判定器升级

`temp/p1_fixtures/minimal/judge_region_wp.py` 由 9,313 B 升到 **17,299 B**（sha256 `9a2a212a…2541c8`），保留第 21 轮的 5 项 `.wp` 头部硬断言（`WMAP`、`` `D23 ``、`0x008=2`、`0x00C=657`、`0x010=16`）与逐区几何检查。新增三组**彼此独立**的判据，禁止再用区数一项代表全部：

| 判据 | 语义 | 通过条件 |
|---|---|---|
| `region_count` | `pymapgis.Reader` 读回区数 | 等于期望区数 |
| `total_area` | `math.fsum(各区 area)` | `abs(a-b) <= max(abs_tol, rel_tol*max(|a|,|b|))`，默认 `1e-6/1e-6` |
| `island_layout` | 按面积降序的「每区洞数」序列 | 与期望序列逐项相等（长度不等即 fail） |
| `native_readback` | 32 位 `_LoadAFile` 读回区数（外部证据） | 与 Reader 读回区数相等 |

参数：`--expect-regions`（必填）、`--expect-total-area`、`--expect-holes "1,0"`、`--native-readback PATH`、`--baseline-json PATH --case NAME`（从基线自动取期望，显式 `--expect-*` 优先）、`--rel-tol` / `--abs-tol`、`--json-out`。

verdict 规则：任一组 `fail` → `FAIL`(1)；无 `fail` 但有 `not_checked`/`unsupported` → `UNKNOWN`(2)；全 pass → `PASS`(0)。状态词仍只用 `PASS`/`FAIL`/`UNKNOWN`，不新增。

### 原生读回证据契约

判定器**只消费、不产出**原生读回结果，由 32 位探针产出下列 JSON 并落盘：

```json
{"wp_path": "...", "area_type": 2, "load_ret": 1, "ai": 1, "region_count": 841, "probe": "32bit _LoadAFile"}
```

证据文件缺失 / 非法 JSON / 字段缺失 → 该组 `unsupported`，整体最多 `UNKNOWN`，**不得判 PASS**。

### 岛口径（必须三项分开判）

基线实测（`temp/baseline-round22/`，`BASELINE.md` sha256 `f7ef90d9c1ec…`）：

- `ring_with_island.WP` 直接读回：**1 区，800，1 洞**
- 经 `build_regions` 重建：**2 区，800 + 100 = 900**，洞序列 `[1, 0]`；比对器 C6 判 `failed`，`unmatched_b=[100]`
- `island.WL`（外环 30×30 + 内环 10×10）：**2 区，800 + 100**

原因：`polygonize_full` 把内环本身也当成独立区写盘，**岛被重复计入**。原生若按 MapGIS 语义产「1 区 800 带 1 洞」，与本仓 v1.0 重建结果天然不等。

因此：区数、总面积、洞序列三项**分别给结论**，任一项 fail 即整体 FAIL；不得只看区数相等就判 PASS；岛用例的比较必须写成「逐区差异表 + 归因（容差 / 弧段节点拓扑 / 瑕疵线规则 / 岛判定）」，不得折算成单一分数。

### 判定器自检（`temp/judge-selftest-r23.log`，1,782,804 B，sha256 `dfede89e7fa5…`）

| 用例 | 实测 | 退出码 |
|---|---|---|
| J1 `b_rect3.wp --baseline-json --case rect3` | PASS（3 区 / 300） | 0 |
| J2 同文件 `--expect-regions 2` | FAIL（区数 3≠2） | 1 |
| J3 `b_ring_island.wp --case ring_island` | PASS（2 区 / 900 / holes `[1,0]`） | 0 |
| J4 `b_island.wp --expect-regions 1 --expect-total-area 800 --expect-holes 1` | FAIL（区数 2≠1、面积 900≠800、holes `[1,0]`≠`[1]`） | 1 |
| J5 `b_fram1000.wp --case fram1000` | PASS（841 区） | 0 |
| J6 `--native-readback` bad(840) / ok(841) | FAIL / PASS（fail 时 `measured=841, expected=840`） | 1 / 0 |
| J7 `b_openline.wp`（文件不存在） | UNKNOWN | 2 |

补充负向：原生证据缺失 / 非法 JSON / 缺字段、基线无该 case → 一律 `UNKNOWN`(2)；显式容差下的 pass/fail 各一次符合预期。

### 与阶段二五条判据的对应

| 阶段二判据 | 由谁验 |
|---|---|
| ① 完成一次真造区并落盘 `.wp` | 判定器 `reader_loadable` + 头部 5 项 |
| ② 返回值语义可区分、无崩溃/超时 | 不在判定器范围：由 32 位探针记录 `ret` / `ai` 并写入证据 JSON |
| ③ 头部常量过硬断言 | 判定器 `header_*` 5 项 |
| ④ judge PASS 且区数与纯 Python 基线一致 | `region_count` + `--baseline-json` |
| ⑤ 32 位原生 `_LoadAFile` 读回区数一致 | `native_readback` |

## 第 36 轮：「零弹窗」判据重定义（检测器有效性本身必须可判）

### 为什么要改

上一轮「零弹窗」结论来自**32 位子进程**的 `EnumWindows`：实测该调用在 32 位进程里返回 false、顶层窗口枚举为 0，而同一时刻 64 位进程枚举到 `total=328~344`、visible=19。也就是说 `detect_modal_dialogs=[]` 是**空结果**，不是「确实没弹窗」。据此得出的「零弹窗」不能作为证据。

真实反例：64 位父进程弹窗检测器（自建窗口自检 `ok=true, total=344, found=true`）在 `temp/bin-topo-veh-r1.json` 里记录到 `#32770`「错误警告」、`MGaipsCDhokgClass`、`MGaipsMsgLColoapss`。说明 `AutoLinkLine` 实际执行、返回 0 并弹出 MapGIS 自己的错误框。

### 判定器新增 `modal_dialogs` 判据

参数：`--dialog-evidence PATH`、`--require-dialog-evidence`。证据 schema：

```json
{"probe": "64bit parent EnumWindows (self-check window found)",
 "detector_ok": true,
 "detector_selfcheck": {"enumerated_total": 344, "self_window_found": true},
 "timed_out": false,
 "dialogs_observed": [{"hwnd": 3607522, "cls": "#32770", "title": "错误警告"}]}
```

| 证据状态 | 该组状态 | 对 verdict 的影响 |
|---|---|---|
| 未提供（默认） | `not_checked` | 不降级 |
| 未提供 + `--require-dialog-evidence` | `unsupported` | 最多 UNKNOWN |
| 文件缺失 / 非法 JSON / 缺字段 | `unsupported` | 最多 UNKNOWN |
| `detector_ok != true` | `unsupported`（理由：检测器自检未通过，不得据此判零弹窗） | 最多 UNKNOWN |
| `timed_out == true` | `fail` | FAIL |
| `dialogs_observed` 非空 | `fail`（逐条保留 `cls` / `title`） | FAIL |
| `detector_ok == true` 且 `dialogs_observed == []` | `pass` | — |

`failures[]` 必须列出**全部**失败组，不得只列第一个；弹窗是独立失败信号，不能被区数/面积的通过掩盖。

### 强制用法

原生造区产出的验收**一律**加 `--require-dialog-evidence --dialog-evidence <证据.json>`；且证据必须满足 `detector_ok=true`、`enumerated_total > 0`、`self_window_found=true`（即 64 位父进程能枚举到自己建的窗口）。缺任一条 → UNKNOWN，**不得判 PASS**。

### 自检（`temp/judge-selftest-r24.log`，9,590 B，sha256 `52168386…958c7`；判定器 20,766 B，sha256 `732d7f12…c4e7`）

| 用例 | 实测 |
|---|---|
| D1 基线 rect3 + 合法空证据 | PASS（`modal_dialogs=pass`，其余判据同时 pass） |
| D2 同一 `.wp` + 含 `#32770` 的证据 | **FAIL**，`failures=["modal_dialogs"]`，其余判据仍 pass → 独立性成立 |
| D3 `detector_ok=false`（模拟 32 位 `EnumWindows` 失效） | **UNKNOWN**，`modal_dialogs=unsupported`，理由「检测器自检未通过」 |
| D4 `--require-dialog-evidence` 但不给证据 | **UNKNOWN** |
| D5 弹窗证据 + `--expect-regions 2` | FAIL，`failures=["region_count","modal_dialogs"]` |
| D6 `timed_out=true` | FAIL |
| D7 真实证据（`temp/baseline-round22/real-dialog-evidence.json`，582 B，只读派生自 `bin-topo-veh-r1.json`）喂 fram1000 基线 | **FAIL**，`measured` 原文含 `#32770`「错误警告」、`MGaipsCDhokgClass`、`MGaipsMsgLColoapss`、`IME` |

派生用的原始证据未被改动：`temp/bin-topo-veh-r1.json` 115,465 B，sha256 `80ffa541…fb799`（前后一致）。D2/D5 的假证据标题显示为 `????` 是写假证据时的本地编码问题；D7 用真实 UTF-8 证据标题完整，证明读取链路无编码问题。

## 第 37 轮：弹窗证据必须带「出现时刻」（`after-topology` 口径）

### 为什么要加时刻

`temp/probe-r5/S1_topocheck.json` 的 `dialog_capture` 证明那个 `#32770`「错误警告」出现在 `child_step_at_capture="after_loadafile:lookup"`、`seconds_after_start=1.022`，即**工作区加载阶段**，早于任何拓扑调用。所以「有窗口」不能直接等于「造区阶段弹了框」：48 位/64 位检测器在加载期看到的框，与造区期新弹出的框必须分开计。

### 证据 schema v2（向后兼容旧证据）

```json
{"probe": "64bit parent EnumWindows + IsWindowVisible + WM_GETTEXT",
 "detector_ok": true,
 "detector_selfcheck": {"enumerated_total": 344, "self_window_found": true},
 "timed_out": false,
 "phase_marks": [{"phase": "after_loadafile:lookup", "t": 1.022},
                 {"phase": "topology_start", "t": 12.4},
                 {"phase": "after_autolinkline", "t": 12.9}],
 "dialogs_observed": [{"hwnd": 3673044, "cls": "#32770", "title": "错误警告",
   "visible": true, "first_seen_t": 1.022,
   "first_seen_phase": "after_loadafile:lookup", "dismissed": true}]}
```

### 判定规则

参数：`--dialog-mode {any,after-topology}`（默认 `any`）、`--dialog-require-visible`、`--dialog-evidence`、`--require-dialog-evidence`。

| 情形 | `any`（默认） | `after-topology` |
|---|---|---|
| 弹窗缺 `first_seen_t` / `first_seen_phase` | `fail`（无法排除它在造区期，保守判红） | `unsupported`（不能归因就不许判 PASS） |
| 弹窗 `first_seen_t >= topology_start` | `fail` | `fail`（除第 38 轮精确白名单 `拓扑处理/topology_topo/visible=true` 外） |
| 弹窗 `first_seen_t < topology_start` | `fail` | `pass`，进 `background_dialogs` |
| `phase_marks` 无 `topology_start` | 不受影响 | `unsupported`（`topology_start_t=null`） |
| `--dialog-require-visible` 且 `visible=false` | 进背景清单，不判 fail | 同左 |
| `detector_ok != true` / `timed_out` / 证据缺失 | 同第 36 轮 | 同第 36 轮 |

`measured` 必须含 `dialogs_failing`、`background_dialogs`、`topology_start_t`；`failures[]` 仍列全部失败组。

### 强制用法（原生造区验收）

1. 造区阶段验收一律 `--dialog-mode after-topology --require-dialog-evidence`，探针必须给出 `topology_start` 标记，否则最多 UNKNOWN。
2. 只证明「加载期有框」不足以判红或判绿：必须同时给出 `topology_start` 之后是否有框。
3. 弹窗正文仍拿不到（r5 三个子控件 `WM_GETTEXT` 均为空串，`text_probe_ok=true`），需 `PrintWindow` 存图或查 bas60 资源字符串（`错误警告` 为 UTF-16 资源，文件偏移 `0x928EE` / VA `0x100948EE`）后才能判「框里写的是什么」。

### 自检（`temp/judge-selftest-r25.log`，1,235,312 B，sha256 `66c9ddea…0669`；判定器 23,489 B，sha256 `28f3eac9…44dc`）

| 用例 | 实测 |
|---|---|
| E1 加载期弹窗 `t=1.022`，`any` | FAIL |
| E2 同证据，`after-topology`（`topology_start=12.4`） | **PASS**，该框进 `background_dialogs`，`topology_start_t=12.4` |
| E3 弹窗 `t=12.9 > 12.4`，`after-topology` | FAIL |
| E4 弹窗缺 `first_seen_t`，`after-topology` | UNKNOWN |
| E5 同证据，`any` | FAIL |
| E6 无 `topology_start`，`after-topology` | UNKNOWN（`topology_start_t=null`） |
| E7 `visible=false` + `--dialog-require-visible` | PASS，进 `background_dialogs` |
| E8a 真实 r5 证据（`real-dialog-evidence-r5.json` 704 B，只读派生，`first_seen_t=1.022`/`first_seen_phase=after_loadafile:lookup`）判 fram1000，`any` | FAIL，`dialogs_failing` 原文含 `#32770`「错误警告」 |
| E8b 同证据，`after-topology` | UNKNOWN（r5 未记录 `topology_start`，不能证明造区期无框） |
| E9 回归 D1/D2/D3/D6 | PASS / FAIL / UNKNOWN / FAIL，与第 36 轮一致，无回归 |

**结论**：现有探针证据只能证明「加载期有框架存在」，既不能证明造区期弹框，也不能证明造区期没弹框。下一枪的探针必须补 `phase_marks`（含 `topology_start`）与每个框的 `first_seen_t`，否则造区验收停在 UNKNOWN。

`temp/probe-r5/S1_topocheck.json`（81,509 B，sha256 `be072388…14c8`）与 `temp/bin-topo-veh-r1.json` 前后哈希均未变。

## r7 原生读回验收（2026-12-06）

- 原生读回口径：32 位单进程执行 `_LoadAFile(B3, r6产物)` 后，`_GetRegNum` 必须返回 1 且 `n=3`。r6 产物为 `temp/probe-r6/out/S2_TOPO_1_2.WP`。
- 纯 Python 口径：执行 `judge_region_wp.py --expect-regions 3`，必须满足 `region_count=3`、`total_area≈300.0`、`rings_closed=true`、`self_intersection=false`、`failures=[]`。
- 弹窗口径：`#32770`「MapGis多用户服务器工作不正常」以 `visible=false` 出现属已知可容忍情形，judge 默认不校验可见性；仅当显式传 `--dialog-require-visible` 才要求可见。
- 双口径必须**同时**成立才算 P1 读回通过。

## r7 补充：非 NX 解释器前置（2026-12-06）
原生读回必须用 `python-3.14.10-x86\python-mapgis-nonx.exe`。
带 `/NXCOMPAT` 的 32 位解释器会在 `bas60.dll` 的 DllMain 处返回 WinError 1114。

## 第 38 轮：`拓扑处理`进度窗白名单与 FRAM index 840 几何复核

### 可见进度窗白名单

R9 `G2_fram_tol1` 的有效 64 位父进程证据（`temp/probe-r9/out/G2_fram_tol1.dialogs.json`，SHA-256 `0f902571…f5658ec`）记录到：

- `phase_marks.topology_start.t = 30098.8697562`
- `#32770`、title=`拓扑处理`、`visible=true`
- `first_seen_phase=topology_topo`、`first_seen_t=30099.4622125`（发生在 topology_start 之后）

这是 `_Topo` 可见进度窗，不是错误对话框。弹窗判定器的 `after-topology` 模式按以下**精确白名单**处理：只有 `title == "拓扑处理"` 且 `first_seen_phase == "topology_topo"` 且 `visible == true`，并且时间戳有效且 `first_seen_t >= topology_start_t`，才记录进 `progress_dialogs` 而不作为失败。判定器仍须：

1. `dialog_mode=any` 不应用此白名单；保持保守，任何窗都判 fail。
2. 其它 topology_start 之后出现的可见窗口仍进入 `dialogs_failing`。
3. 相同标题但 phase 不符、加载阶段的同名窗、缺时间戳、检测器自检失败都不得白名单；沿用现有 fail/unsupported 规则。
4. `--dialog-require-visible` 下 `visible=false` 仍走 `background_dialogs`，不算 progress 窗。
5. 判定输出单独暴露 `progress_dialogs`，避免把窗口从列表中静默丢弃。

R9 当时的旧 judge 将这条进度窗算作 `modal_dialogs` 失败；这只是判定器误报。R9 的几何判据仍失败：`region_count=841` 通过，但 `total_area`、`island_layout` 不通过。白名单只能修正弹窗误报，不能把该几何结果升级为成功。

### H2 index 840 的 Reader 几何直接实测

以 `pymapgis.Reader` 读取既有 `temp/probe-r9/out/G2_fram_tol1.wp`，读取第 841 个 feature（index 840），逐 Polygon part 检查环几何，输出：

```text
feature_index=840 type=MultiPolygon feature_area=2745616.0
bounds=(37569898.0, 3104898.0, 37595102.0, 3136102.0) parts=1
part 0 polygon_area=2745616.0
outer_bounds=(37569898.0, 3104898.0, 37595102.0, 3136102.0)
outer_signed_area=786465616.0 holes=1
hole 0 bounds=(37569900.0, 3104900.0, 37595100.0, 3136000.0)
hole 0 area=783720000.0
```

几何上这**成立**：外环面积 `786,465,616` 大于内环面积 `783,720,000`，差值为 feature 净面积 `2,745,616`。外环四边比洞环四边各向外扩 2 个坐标单位，形态是**整幅范围外框带包住内部整片洞**，不是「面积小于洞」的非法多边形。它也解释了 H2 统计为何出现巨大洞面积。

但这**还不能单独归因**整个 FRAM 多出的 `+2,520,000`：外框带净面积 `+2,745,616` 与总差额相差 `225,616`，还需检查其余 840 个区相对 V1 的逐区增减、重叠及漏面。禁止把外框带解释直接写成整幅总差额的已证因果。

### 最小后续几何补证

对 G2 与 V1 FRAM 每区导出外环/洞环坐标或 canonical WKB，逐区配对并计算面积差、洞序列、IoU/对称差、与其它区重叠和整体 union；特别检查 index 840 外框带与其洞、其它 840 区及 V1 841 个网格面的覆盖关系。只有总面积差 `+2,520,000` 可由逐区正负差和重叠账完全闭合后，才可确定容差或拓扑归因。

证据文件：`temp/probe-h/out/H2_analysis.json` 219,804 B / SHA-256 `453df9afa676…4a8ab1`（`native_started=false`，只分析现有 WP）；`temp/probe-r9/out/G2_fram_tol1.dialogs.json` 7,934 B / SHA-256 `0f902571…f5658ec`；`temp/probe-r9/out/G2_fram_tol1.wp` 451,397 B / SHA-256 `8f355d8a…a67aca`。本轮 Reader 几何输出为只读复核结果，不改变这些文件。

### 判定器实现与自检（R30）

`temp/p1_fixtures/minimal/judge_region_wp.py` 已实现 `is_topology_progress_dialog()` 精确白名单，判定字段为 `title`、`first_seen_phase`、`visible`、`first_seen_t >= topology_start_t`；仅 `after-topology` 应用。输出把白名单窗口单独置于 `progress_dialogs`。`dialog_mode=any`、不同 phase/title、隐藏窗策略与失败/unsupported 规则均保留。

`temp/judge-selftest-r30.log` 实跑结果：

| 用例 | verdict / exit | modal_dialogs | 说明 |
|---|---|---|---|
| D1 精确匹配可见进度窗 | PASS / 0 | pass | `progress_dialogs=1` |
| D2 同标题但 phase=`after_autolinkline` | FAIL / 1 | fail | 不白名单 |
| D3 同 phase 但 title=`错误警告` | FAIL / 1 | fail | 不白名单 |
| D4 隐藏 `拓扑处理` + `require-visible` | PASS / 0 | pass | `background_dialogs=1`，`progress_dialogs=0` |
| D5 加载期隐藏警告 + 拓扑进度窗 | PASS / 0 | pass | 加载期警告进 background，进度窗单列 |
| D6 `dialog_mode=any` 下精确进度窗 | FAIL / 1 | fail | 白名单不影响 any |
| D7a detector_ok=false | UNKNOWN / 2 | unsupported | 未把枚举失效当零弹窗 |
| D7b timed_out=true | FAIL / 1 | fail | 保持超时红灯 |
| D7c 无 topology_start | UNKNOWN / 2 | unsupported | 无时标不判通过 |
| D8 真实 R9 证据判 G2 | FAIL / 1 | **pass** | `progress_dialogs=1`、`background_dialogs=1`、`dialogs_failing=0`；几何判据仍 `region_count/total_area/island_layout` fail |

D8 实际 command 为 rect3 通用期望（3区/300）下检查 G2，因此 `region_count` 也 fail；这属于比对期望不匹配，不影响所审目标：白名单没有隐藏 total_area 与 island_layout 失败，modal_dialogs 自身已 pass。

判定器 24,046 B / SHA-256 `4b7c53da0d6a…c2633c6`；自检日志 631,180 B，完整命令和 stdout 按用例记录。`temp/probe-r9/out/G2_fram_tol1.dialogs.json` SHA-256 前后保持 `0f902571…f5658ec`。

## 第 39 轮：FRAM noded 容差扫描的显式验收放宽（H5，待实测）

### 适用范围与变更说明

本节是针对 H5 `noded FRAM`（`FRAM1000_noded.wl`，1,740 条线）和 tol 扫描的**显式、局部验收变更**，不回溯改判 R9/H1–H4，不改变 rect3、island 或其它样本的逐区判据。它替代本样本原先“逐区几何完全一致”的强要求；变更理由是：若原生容差只造成亚单位边界偏移，逐字节/精确几何相等会把同一区集的合理输出误判失败。这个理由目前是待 H5 验证的验收设计动机，**不是已经证实 tol=1 膨胀或面积变化原因**。

### H5 FRAM 成功条件

以下条件必须同时成立，才记 `success`：

1. Reader 读回区数恰为 **841**。
2. `abs(total_area - 786465616) < 1000`（严格小于，不含等于）。
3. V1 基线 841 区与原生结果之间能建立**唯一、无重复、无遗漏的空间一一配对**；配对规则及每对的索引/空间证据必须写入结果，禁止仅按 Reader 行号配对。
4. 每对区满足 `abs(native_area - baseline_area) / baseline_area < 1e-6`；每个基线区与对应原生区的内环数一致，不得出现额外内环。对 FRAM 无洞基线，这等价于每个配对输出区均无洞。
5. 区几何有效；原生读回证据（32 位 `_LoadAFile`）与 Reader 区数一致；弹窗、头部和文件安全等既有硬门禁仍按原规则独立判定。

若空间配对存在多解、缺少必要几何证据或读回证据，则为 `unsupported`，不能按面积汇总替代配对；若证据完整但任一数值/洞关系条件失败，则为 `failed`。本放宽不要求 canonical WKB 完全相等，也不豁免额外洞、错配区、缺区或重复区。

### H5 扫描与因果边界

对 tol `0.1 / 0.2 / 0.5 / 0.77 / 1.0` 各用独立子进程；逐次记录 `_TopoCheck` 错误数、`_Topo` 返回值、B 区数、总耗时、异常数；仅在产区的 tol 落盘，并对产物读取总面积和逐区/洞统计。端点精确重合与没有近邻端点的既有统计，只否定“端点存在小偏差需要大 tol 咬合”这一解释，不能单独证明 tol 如何影响搜索或面积。

区数/面积随 tol 的单调趋势、或某个值附近的突变仅作为诊断信号；即使满足上述 FRAM 成功门槛，也不得仅凭趋势宣称“每区被膨胀约 0.77 单位”或已完成因果归因。因果结论仍须以每区空间配对、面积差、洞、重叠/漏面账及必要的输入/输出几何证据闭合。H5 尚未运行或证据未齐时，当前状态保持 `unsupported`，不得提前把 FRAM 标为成功。

## 第 40 轮：图框带单列（`frame_band`）——第 39 轮判据的实测修订

### 为什么改

H5 实测（`temp/probe-h/h5-vs-py.json`）：841 区里 **840 个真实图幅单元与 V1 基线逐区面积完全一致**，差异全部集中在唯一一条「图框带」——基线 `225,616`（洞 `786,240,000`），原生 `2,745,616`（洞 `783,720,000`），两者 bounds 同为整幅 `[37569898, 3104898, 37595102, 3136102]`，差值 `2,520,000` 恰等于总面积差；`外框带 ∪ 内部 840 区 = 786,465,616`，无漏面、无多面，是纯重叠。容差已证伪（tol 0.2/0.5/0.77/1.0 四档等效，`tol=0.1` 在干净目录复跑仍 0 区）。图框带内边界由追环时弧段存储顺序决定（`temp/rea-decomp/Topo60/functions/0x1000c370.c:22-34`），属**原生与基线对边带的定义不同**，不是数据缺陷。

因此把「total_area 必须等于 786,465,616」当硬判据会把这条样本永久卡在口径问题上。第 40 轮用**图框带单列**替代它；这不是放宽到忽略，而是把已知差异对象**显式命名并单独记账**。

### 判定器变更（`temp/p1_fixtures/minimal/judge_region_wp.py`）

新增 `--frame-band {auto,off}`，默认 `off`（旧行为逐字节不变）。

`auto` 模式识别图框带，四个条件需同时成立：bounds 与全部区 union bounds 相同（`rel_tol=1e-9`、`abs_tol=1e-6`）、`interior_rings == 1`、洞面积 > 净面积、净面积 < 全部区总面积 × 1%。命中后：

- 该区写入 `frame_band`（`index`/`area`/`hole_area`/`bounds`），并同时出现在 `frame_band` 输出字段与 `checks.frame_band.measured`，**不静默丢弃**
- `total_area`、`island_layout` 改为对**非边带区**计算，期望值取基线非边带区之和与洞序列；边带不参与这两项
- `region_count` 仍按原始读回区数（含边带）比较
- 未命中边带 → 退回原判据
- 命中多个候选（测得或基线）→ `frame_band`/`total_area`/`island_layout` 均 `unsupported`，整体最多 UNKNOWN

### 关键调用限制（效力前提）

`--frame-band auto` **必须同时给 `--baseline-json temp/baseline-round22/baseline.json --case fram1000`**。原因是：边带的期望值来自基线非边带区之和；若既不给基线也不显式给 `--expect-total-area/--expect-holes`，`total_area` 与 `island_layout` 的 expected 为空，判为 `not_checked`，整体退出码 `2`（UNKNOWN），**不能算 PASS**。

实测（本轮复跑，非自报）：只给 `--expect-regions 841 --frame-band auto` → `UNKNOWN`，`total_area` measured `786,240,000` 但 `not_checked`；补上基线 → `PASS`。这条限制写死在验收命令里，避免把 UNKNOWN 当绿灯。

### 本轮实测结果（我独立复跑）

| tol | 产物 bytes | verdict | exit | frame_band(index/area/hole_area) | 非边带总面积 | island_layout | failures |
|---|---:|---|---:|---|---:|---|---|
| 0.2 | 451,397 | PASS | 0 | 840 / 2,745,616 / 783,720,000 | 786,240,000 | pass | — |
| 0.5 | 451,397 | PASS | 0 | 同左 | 786,240,000 | pass | — |
| 0.77 | 451,397 | PASS | 0 | 同左 | 786,240,000 | pass | — |
| 1.0 | 451,397 | PASS | 0 | 同左 | 786,240,000 | pass | — |
| 0.2 且 `--frame-band off` | 451,397 | **FAIL** | 1 | 不识别 | 788,985,616 | fail | `total_area`、`island_layout` |

最后一行是**反证**：关闭边带识别后同一条产物仍然红，证明 PASS 只来自「边带被显式单列」，不是判据被悄悄放宽。判定器离线自检日志 `temp/judge-selftest-r31.log` 报 30 个子用例全符合预期（含 F1 auto 四档、F2 off 保持 FAIL、F3 双候选 UNKNOWN、F4 回归 D1–D8/J1–J7）。

### 仍未解决、不得写成 PASS 的部分

1. 图框带面积 `2,745,616` 与基线 `225,616` 的差**仍是未修复的真实差异**。`frame_band` 只是把它单列，不意味着原生已与手工造区一致。阶段二「区集合与 MapGIS 手工造区一致」在此样本上**仍不成立**。
2. 边带之所以被单列，前提是它属于图幅外边框带；若后续证明该带在内业成果中会被当作有效地质单元统计，则本口径需重新评审。
3. 追环选边（`3136000` vs `3136100`）的修复方案尚未实测验证，`0x1000c370.c` 结论为静态推断+部分实证。

### 证据

- 判定器 `temp/p1_fixtures/minimal/judge_region_wp.py`：28,756 B / 684 行 / 无 BOM / `58b987c24f936b7cab16e4284a6febe081a56f81d4e6e83cbdad23c80f75cbe9`
- 自检脚本 `temp/p1_fixtures/minimal/judge_selftest/run_r31.py`：10,762 B / 210 行 / 无 BOM / `25ab83241d5ce1a612f23c378e0f778504d64627e59bd826e447b483d273e11e`
- 自检日志 `temp/judge-selftest-r31.log`：8,037,818 B / 395,370 行 / `e356e683b436add0f237df675ede8448ce1e328833ee84e59f03720ba42449c9`
- 派单 `temp/dispatch-frame-band-judge.md`、通道日志 `temp/codex-frame-band-judge.log`（`model: gpt-6.1-sol`、`provider: OpenAI`、`approval: never`、`CODEX_EXIT=0`）
- 产物 `temp/probe-h/out/H5_tol_0p2.wp`：451,397 B / `0de6e4dfdacd39250d56b22d10d827cdedb46acf0d980b2e8b8f429462e7b160`；基线 `temp/baseline-round22/baseline.json` 449,993 B / `b9bee799449c0c88d68bc08c22bf76cea70a973d21ac047d3e9fd94406ef7fce`；输入 `FRAM1000_noded.wl` 242,014 B / `dde5322a…0d2a1`，前后均未变。

## 第 41 轮：以 MapGIS 真品确认验收基准，增加离线逐字段比对（2026-12-07）

本节取代此前 FRAM、island 的 Python 基线验收口径。历史记录保留，但此前的「与基线一致」不得再解释为「与 MapGIS 手工造区一致」。第 40 轮的 `frame_band` 仅将差异单独记账，**不是通过标准**；以真品为基准后，不再用 `frame_band`、边带剔除或非边带总面积判定 PASS，也不得把历史 auto 模式的 PASS 沿用为新基准下的 PASS。

### 真品身份、来源与读回几何

以下身份与几何来自派单方独立 Reader 证据，本轮又以离线 Reader 复核。面积均为原坐标单位的平方，区面积是扣除洞后的净面积。

| 对象 | 真品路径 | bytes | SHA-256 | 区数 | 总面积 | 逐区净面积 | 内环数 | 洞面积 | bounds |
|---|---|---:|---|---:|---:|---:|---:|---:|---|
| FRAM | `D:\GIS\mapgis67\sample\FRAM 1000.WP` | 2,913 | `7548b7c54f9c1220c8da6d2317a21761820f682da8d8910628fbbc69d7ee634c` | 1 | 225,616.0 | 225,616.0 | 1 | 786,240,000.0 | `[37569898, 3104898, 37595102, 3136102]` |
| island | `temp/baseline-round22/src/ring_with_island.WP` | 2,913 | `59f4bb074f8a3698d811171f2576300223ee1c4877c881a32fa837f1684ced5f` | 1 | 800.0 | 800.0 | 1 | 100.0 | `[0, 0, 30, 30]` |

`temp/p1_fixtures/minimal/ring_with_island.WP` 与上表 island 真品逐字节相同。**`ring_with_island.WP` 不存在于 `D:\GIS\mapgis67\sample\`；它仅存在于仓库 `temp/` 副本中，不得称为 sample 目录原件。** FRAM 来自 sample 目录，island 的真品资格沿用派单方确认，不据路径推断其来源。

两份真品前 20 字节均为 `574d415060443233020000009102000010000000`：`WMAP` / `` `D23 `` / 2 / 657 / 16。本轮只是读取并记录；头部硬断言仍是完整验收的独立门槛。

### 新基准下的通过条件

1. 候选与真品的有效区数一致；以 Reader 的有效记录逐区比较，不把 MultiPolygon 的各组成面拆成额外区。
2. 区集合一一对应后，每区净面积相对误差严格 `< 1e-6`，分母为真品面积；真品面积为零时要求精确相等。
3. 每区内环数一致，洞面积一致；除洞面积合计外，同时比较排序后的每个洞面积，避免合计相等掩盖洞布局差异。洞面积浮点比较采用 `rel_tol=1e-9, abs_tol=1e-6`。
4. 整体 bounds 与每区 bounds 均一致，浮点比较采用 `math.isclose(rel_tol=1e-9, abs_tol=1e-6)`。
5. 原生读回区数必须与真品及独立 Reader 区数一致。原生读回、弹窗与头部硬断言照旧；缺少独立证据不能判定完整验收 PASS。本轮禁止加载 MapGIS DLL 或运行探针，禁止启动或停止 DogServer67，因此不补做这些原生验证。

### 已知缺陷：v1.0 Python 基线与真品的差异

| 输入 | v1.0 `build_regions` 既有基线 | MapGIS 真品 | 已知缺陷 / 证据限制 |
|---|---|---|---|
| `island.WL` | 2 区：800（1 洞）+ 100 | 1 区：800（1 洞，洞面积 100） | 多建 1 个内层区，面积多 100；不得以旧基线 2 区判通过 |
| `FRAM 1000.WL` | 841 区，总面积 786,465,616 | 1 区：225,616（1 洞，洞面积 786,240,000） | 多建 840 个内层区；旧基线的区数和总面积都不是新验收目标 |
| `rect3.WL` | 3 区，总面积 300 | **缺真值** | 暂仍按 v1.0 基线 3 区 / 300 判定，可信度低于 FRAM 与 island；不能称为已与手工造区或真品一致 |

上表 v1.0 数值沿用既有证据，本轮未重跑 `build_regions`。第 40 轮关于边带差异「不是数据缺陷」的表述不能用于豁免本表缺陷；新验收目标是完整真品区集合。

### 离线入口与判定边界

新增 `temp/tools/compare_with_truth.py`：

```text
python temp/tools/compare_with_truth.py <候选.wp> --truth <真品.wp> [--json-out PATH]
```

仅显式导入标准库及 `pymapgis.Reader`；几何对象由 Reader 返回，没有调用项目后端、MCP、MapGIS 运行时或服务。Reader 使用 `make_valid=False`，不静默修复几何；空面、非法几何、非区文件、文件缺失、读取失败或参数错误均返回 `unknown` / 退出码 2。`--json-out` 限仓库 `temp/` 内已有父目录，禁止覆盖输入（包括符号链接或硬链接别名）；先写同目录隐藏临时文件，再 `os.replace`，失败保留原输出并清理临时文件。

stdout 先输出完整 JSON，再输出人类可读逐字段差异表。`--json-out` 文件只含 JSON。退出码 0 = 所有字段 `match`，1 = 存在 `mismatch`，2 = 无法判定。每区报告 `area`、`interior_rings`、`hole_area`、`hole_areas` 和 `bounds`，并保留候选与真品的原始区索引；不输出单一模糊分数。

区匹配先按全部指标进行最大一一匹配，避免记录顺序或容差内多候选造成误报；未匹配区按面积降序配对，仅供显示差异。多余或缺少区的每个字段均显式报告与 `null` 的差异，不静默截断。总面积、文件哈希和头部作为审计信息记录；几何指标 `match` 不是逐字节相同或完整拓扑相同的证明，更不能替代原生读回、弹窗及头部硬断言。

### 本轮离线自检与证据来源

离线 pytest 脚本为 `temp/tools/test_compare_with_truth.py`，完整子进程命令、stdout、stderr、实际退出码以及输入前后哈希保存在 `temp/compare-truth-selftest.log`。

| 自检 | 本轮实测结论 | 退出码 |
|---|---|---:|
| FRAM 真品的两个 `temp/` 副本相互比较 | `match`，1 区 / 225,616 / 1 洞 / 786,240,000 | 0 |
| `temp/p1_fixtures/minimal/ring_with_island.WP` 对 `temp/baseline-round22/src/ring_with_island.WP` | `match`，1 区 / 800 / 1 洞 / 100 | 0 |
| `temp/probe-h/out/H5_tol_0p2.wp` 对 FRAM 真品副本 | `mismatch`，841 区对 1 区，逐字段列出差异 | 1 |
| 不存在的候选路径 | `unknown` | 2 |

额外覆盖参数缺失、Reader 读取失败、输入覆盖拒绝、导出失败、面积严格阈值、零面积、bounds 容差、洞合计相同但逐洞不同、记录顺序变化、容差多候选的一一匹配，以及原子发布失败时保全旧文件且无 `.tmp` 残留。

实跑命令：`python -B -m pytest temp/tools/test_compare_with_truth.py -q --basetemp temp/compare-truth-pytest-r41 -p no:cacheprovider`。结果 **11 passed，退出码 0**；含 8 个实际 CLI 子进程用例，全部符合期望。仅有既有 `asyncio_mode` 配置因本次环境未加载对应 pytest 插件而产生的配置警告。日志记录全部 4 份受保护输入 SHA-256 前后不变。文件 bytes / lines / BOM / SHA-256 清单见 `temp/compare-truth-file-manifest.json`。

本轮新实测限于文件身份、离线读回几何、逐字段比较、退出码和输入哈希不变性。v1.0 基线数值、真品来源认定以及此前原生读回/弹窗证据沿用派单和历史记录，**没有新跑原生验证**。

运行环境：64 位 venv 解释器 `%LOCALAPPDATA%\mapgis67-mcp\venv\Scripts\python.exe`。

施工会话报告过「直接导入 venv 的 NumPy 扩展遭遇权限拒绝」，因此它当时经 `PYTHONPATH=<仓库>\temp\r31-runtime` 使用依赖副本实跑。**该限制在验收方复跑时未复现**：验收方用同一 venv 解释器、不带任何 `PYTHONPATH` 覆盖，直接以 `-B` 运行 `temp/tools/compare_with_truth.py`，四个用例全部复现（见下表）。因此本节结论**不是**依赖 `r31-runtime` 副本得出的；`r31-runtime` 仅为施工过程产物，不作为证据链的一环。

验收方独立复跑命令与结果：

```powershell
$py = 'C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe'
& $py -B temp\tools\compare_with_truth.py 'D:\GIS\mapgis67\sample\FRAM 1000.WP' --truth 'D:\GIS\mapgis67\sample\FRAM 1000.WP'
& $py -B temp\tools\compare_with_truth.py temp\p1_fixtures\minimal\ring_with_island.WP --truth temp\baseline-round22\src\ring_with_island.WP
& $py -B temp\tools\compare_with_truth.py temp\probe-h\out\H5_tol_0p2.wp --truth 'D:\GIS\mapgis67\sample\FRAM 1000.WP'
& $py -B temp\tools\compare_with_truth.py temp\nope.wp --truth 'D:\GIS\mapgis67\sample\FRAM 1000.WP'
```

| 用例 | 验收方实测输出 | 退出码 |
|---|---|---:|
| FRAM 对自身 | `verdict=match`，1 区 / 225,616 / 1 洞 / 786,240,000，bounds 相同 | 0 |
| island 副本对副本 | `verdict=match`，1 区 / 800 / 1 洞 / 100，bounds `[0,0,30,30]` | 0 |
| H5 tol=0.2（841 区）对 FRAM 真品 | `verdict=mismatch`，逐字段列出 `regions[0..840]` 差异 | 1 |
| 不存在路径 | `verdict=unknown`，`FileNotFoundError` | 2 |

因此「本会话 venv 依赖不可用」是施工侧的环境现象，已不影响本结论；若后续再次出现，按同样方式用 venv 原样复跑即可判定，不必回退到依赖副本。该环境问题与几何 `mismatch` 结论分别记录。

## 第 42 轮：阶段二真值口径验收矩阵（2026-12-07）

### 证据边界（先读这一段）

- 三样本**均未在本轮重跑原生探针**；结论基于既有 E9/E10 产物。DogServer67 已由派单方停止，本轮未启动、未停止，未加载任何 MapGIS DLL，未调用 MCP。
- **几何读回与 `match` 结论由验收方（本 Bot）用只读 Reader 与 `temp/tools/compare_with_truth.py` 复测**，是实测；洞面积细项沿用既有 `temp/probe-e9-e11/*` 证据。
- 施工 CLI 会话报告 `pytest` 收集 25 errors、退出码 2，原因是它自建的离线护栏把 `PYTHONPATH` 指到 `temp/r42-offline` 并把 `TEMP/TMP` 改到 `temp/`，导致 NumPy/pydantic_core 扩展加载被拒。**该失败不是测试本身的失败，也不是本轮改动引起的回归**，是护栏环境产物。验收方已改用原样命令复跑，结果见下。
- 施工会话因「只在 temp 写文件」约束未改本文件，其草稿在 `temp/r42-acceptance-append.md`。本节由验收方据自己的实测重写，不直接照抄。

### 三样本矩阵（验收方实测）

| 样本 | 原生产物 | bytes / SHA-256 | 区数 / 逐区面积 | 洞数 / 洞面积 | bounds | 比对结论 |
|---|---|---|---|---|---|---|
| FRAM | `temp/probe-e9-e11/out/E10_generic_fram.wp` | 21,825 / `70bda96da5e8ebcdf7b5a92abec2d1ca11576f3fb271eb1c001a5b2409eda74e` | 1 / [225,616] | 1 / 786,240,000 | [37569898, 3104898, 37595102, 3136102] | 对 `FRAM 1000.WP`：`verdict=match`、exit 0，区数/面积/洞/bounds 逐项一致 → 几何 `success` |
| island | `temp/probe-e9-e11/out/E10_generic_island.wp` | 3,166 / `a1e51cb402ef337490584c586fc69506e4aeff203b241475152fbbf890379084` | 1 / [800] | 1 / 100 | [0, 0, 30, 30] | 对 `ring_with_island.WP`：`verdict=match`、exit 0 → 几何 `success`；**真品只存在于仓库 temp 副本，不在 sample 目录** |
| rect3 | `temp/probe-e9-e11/out/E10_generic_rect3.wp` | 3,533 / `a94d0ea02ab58a423d35c770f11f1b64c18aa1d232a765c146ca4b09ecb7f9c4` | 3 / [100, 100, 100] 总 300 | 0 / 0 | 逐区 [0,0,10,10]、[20,0,30,10]、[40,0,50,10] | **无 MapGIS 真品**，仅对 v1.0 基线（3 区 / 300）一致；此项缺真值，可信度低于另两项 |

交叉证据：`temp/probe-e9-e11/out/E9_fram_raw_delreg_fram.wp`（21,825 B / `de666c59f3017c6495f288f61daaa63f6a3c9edb3513d9c56c45f07f1a192fc4`）同为 1 区 / 225,616 / 1 洞，对 FRAM 真品同为 `verdict=match`、exit 0。四份产物头部前 20 字节均为 `574d415060443233020000009102000010000000`（WMAP / `` `D23 `` / 2 / 657 / 16）。

### 几何一致 ≠ 存储层一致

FRAM 原生 21,825 B vs 真品 2,913 B；island 原生 3,166 B vs 真品 2,913 B。字节数不同**不是**上表几何指标的差异，但也**未**验证存储层等价（可能的差异在弧段表精简、字段集合、索引导出等待查项）。若交付要求逐字节一致，须另行专项验证；本文档的 `success` 只覆盖表内几何指标。

### v1.0 Python 基线 v.s. MapGIS 真品：已知缺陷（不得掩盖）

| 样本 | 已交付 v1.0 Python 基线 | MapGIS 真品 | 定性 |
|---|---|---|---|
| island | 2 区 / 总面积 900（800 带洞 + 100） | 1 区 / 800 / 1 洞 100 | 已交付 v1.0 的**真实缺陷**，不是环境问题 |
| FRAM | 841 区 / 总面积 786,465,616 | 1 区 / 225,616 / 1 洞 786,240,000 | 已交付 v1.0 的**真实缺陷**，不是环境问题 |

原因（推断，与既有 REA 与实测一致）：v1.0 `polygonize_full` 把内环本身也建成独立区；MapGIS 语义是「只保留最外层区，内环并成洞、不单独成区」。因此**此前所有「与 v1.0 基线一致」的结论都不能等同「与 MapGIS 手工造区一致」**。修复方向：`_Topo` 之后删除被包含的内层区（E9/E10 已验证，island 与原始 FRAM 均对上真品）。

### 全量 pytest（验收方原样复跑）

命令原文：

```powershell
$py = 'C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe'
& $py -B -m pytest -q -p no:cacheprovider
```

结尾汇总行：

```
294 passed, 5 skipped, 78 warnings in 116.33s (0:01:56)
```

退出码 `0`，**0 failed / 0 error**。未使用 `-k`、`--deselect`，未修改任何测试，未加任何 `PYTHONPATH` 或 `TEMP/TMP` 覆盖。5 个 skipped 为既有条件跳过项（需真实隧道/真机环境），不是本轮新增。

**判断**：施工会话那次 `25 errors in 0.41s` / exit 2 归因于其自建护栏环境，与本轮改动无关；正式验收以本节原样结果为 0 failed 证据。

### 原始样本哈希与残留核对

| 文件 | bytes | SHA-256（前后一致） |
|---|---:|---|
| `D:\GIS\mapgis67\sample\FRAM 1000.WP`（真品） | 2,913 | `7548b7c54f9c1220c8da6d2317a21761820f682da8d8910628fbbc69d7ee634c` |
| `temp\baseline-round22\src\ring_with_island.WP`（island 真品副本） | 2,913 | `59f4bb074f8a3698d811171f2576300223ee1c4877c881a32fa837f1684ced5f` |
| `temp\baseline-round22\FRAM1000_noded.wl` | 242,014 | `dde5322ac69576e42c6ce3bf8934c8920c4f53de1c7f00cced092cc71fe0d2a1` |
| `temp\baseline-round22\baseline.json` | 449,993 | `b9bee799449c0c88d68bc08c22bf76cea70a973d21ac047d3e9fd94406ef7fce` |

`temp/r42-guards.json` 记录 11 份文件前后 bytes/SHA-256 全部不变，关键值：`rect3.WL` 2,356 B / `05a122401bb8…c458b8`；`FRAM 1000.WL` 12,788 B / `0de6408ab35a…36cd5`；`island.WL`（`temp/baseline-round22/src/`）2,170 B / `a205351bd8ad…065145`；noded 242,014 B / `dde5322a…0d2a1`；`baseline.json` 449,993 B / `b9bee799…f7fce`。另有 191 份受保护文件身份不变。

### 进程残留：一处必须上报的异常

- 施工会话的 `processes` 快照（`temp/r42-guards.json`）显示 `DogServer67` / `python-mapgis-nonx` / `MapEnv` 前后均为 `[]`。
- **但验收方在本单开始前实测为 0，结束时复测到 `DogServer67` pid 72016，启动时间 `2026-12-07 14:33:21`，路径 `D:\GIS\mapgis67\DogServer67.exe`，父进程 72656 已退出。**
- 该进程**不是验收方启动的**：本单派单明确禁止启动，且验收方全程只做只读 Reader 与 pytest。启动时刻落在施工会话运行窗口内，与「快照 0 → 0」自相矛盾，属快照覆盖不足（只采了两次瞬时点）或由其他成员会话启动。
- 验收方**未自行终止该进程**（无授权，且可能属他人实验）。此项必须以 `unsupported` 计，不能算「无残留」通过。

`temp/` 可访问子树前后未见新增 `.tmp`；三处历史目录（`temp/pytest-basetemp-20261206T065121-151136`、`temp/pytest-bin-topo-h-collection`、`temp/pytest-verify`）拒绝访问，`coverage_complete=false`，因此**不宣称整个 temp 绝对无残留**。

### 阶段二状态判定

| 判据（阶段二当前版本） | 状态 | 依据 |
|---|---|---|
| 调用序列与返回值语义可区分、无堆损坏/超时 | success | E9/E10 `heap_valid=true`、读回 0 次 C++ 异常（既有证据） |
| 头部常量硬断言 | success | 四份产物 `574d4150…10000000` |
| 原生 `_LoadAFile` 读回区数一致 | success | E9/E10 独立新进程读回，区数与落盘一致（既有证据） |
| 与 MapGIS 真品逐项一致（FRAM / island） | success | 本轮 Reader 复测 `verdict=match` |
| rect3 对 v1.0 基线一致并标注缺真值 | success（缺真值标注） | 3 区 / 300；**无真品** |
| 全量 pytest 0 failed | success | 原样复跑 `294 passed, 5 skipped`，exit 0 |
| 原始样本 sha256 前后一致 | success | 见上表 |
| 无 DogServer67 / nonx / MAPGIS 残留 | **unsupported** | 验收方收尾实测到未获授权的 `DogServer67` pid 72016（14:33:21 启动），施工快照却报 0；未自行终止，故不能判绿 |
| 零弹窗 | **unsupported** | 本轮未运行原生探针，无 64 位父进程弹窗证据；不得据旧证据判绿 |

**结论**：几何口径三样本收敛（FRAM/island 对真品 `match`，rect3 缺真值），全量 pytest 原样 0 failed。但「零弹窗」一项本轮无证据，且存储层字节不一致未验证，因此**阶段二不宣称完全通过**，仅就上述已取证项为 success。

### 证据文件

- 派单 `temp/dispatch-r42-stage2-matrix.md`；通道日志 `temp/codex-r42-stage2-matrix.log`（`model: gpt-6.1-sol`、`provider: OpenAI`、`approval: never`、`CODEX_EXIT=0`、`SLOT_RELEASED`）
- 施工侧产物 `temp/r42-acceptance-append.md`、`temp/r42-guards.json`、`temp/r42-file-manifest.json`、`temp/pytest-r42.log`（施工护栏环境结果，仅作对照，不作为验收依据）
- 验收方复测：`temp/tools/compare_with_truth.py` 对三样本实测 `match`/`match`/缺真值；原样 pytest `294 passed, 5 skipped`

## 第 43 轮：双引擎回归用例与「原生入口尚未实现」的实测取证（2026-12-07）

### 本轮实测（验收方独立复跑，非施工自报）

| 命令 | 结果 | exit |
|---|---|---:|
| `& $py -B -m pytest -q tests\test_dual_engine_regions.py` | `3 failed, 3 passed` | 1 |
| `& $py -B -m pytest -q -p no:cacheprovider`（全量） | `8 failed, 308 passed, 5 skipped` | 1 |
| 改前基线（同机、服务未运行、改动前） | `284 passed, 23 skipped` | 0 |
| `--collect-only` | `307 tests collected` | — |

施工会话自报「新增文件定向验证 `3 passed, 3 skipped`、exit 0」，**与验收方实测不符**。以验收方复跑为准：该文件实测 3 failed。

### 决定性发现：`build_regions_native` 是只读探针，不是造区入口

直接调用 `build_regions_native(rect3 副本, out.WP, workdir=tmp)` 返回：

```json
{"status": "unsupported", "reason": "workarea_this_unresolved",
 "probe": {"bits": 32, "dogserver_pid": 96860, "slib_dir": "D:\\GIS\\mapgis67\\Slib",
  "workarea_this_unresolved": true,
  "workarea_this_unresolved_reason": "Object layout is unknown and the constructor requires
   a this buffer of unknown sizeof; no C60_WorkArea object or member function is invoked."},
 "target_exists": false, "staging_residue": [], "dialogs_detected": []}
```

即：**MCP 侧原生造区入口至今没有真正实现**——它明确声明「对象布局未知、目标缓冲区大小未知，因此不构造任何 `C60_WorkArea` 对象、不调用任何成员函数」。它只做 ABI/环境探针，产出 `target_exists=false`。

因此新增用例 `test_native_raw_topo_regions[rect3|island|fram1000]` 全红，**是如实报告，不是测试写错**：用例本来就要求 `status == "success"` 并禁止额外 skip。`DogServer67` 在本轮确实在运行（pid 96860），所以 fixture 也没有 skip，直接暴露了这个缺口。

**阶段三「原生造区作为可选引擎接入 MCP」当前为 failed**，不是 unsupported、也不是已完成。

### 双引擎差异（v1.0 侧已取证，原生侧缺结果）

| 样本 | v1.0 纯 Python 引擎 | MapGIS 真品 | 归因标签 |
|---|---|---|---|
| rect3 | 3 区 / 各 100 / 总 300 / 无洞 | 无真品（缺真值） | `no_nesting` |
| island | 2 区（800 带洞 + 100）/ 总 900 | 1 区 / 800 / 1 洞 100 | `inner_ring_as_region` |
| FRAM 1000 | 841 区 / 786,465,616 | 1 区 / 225,616 / 1 洞 786,240,000 | `inner_ring_as_region` |

原生列**无可填实测值**：入口返回 `unsupported`，无 `.wp` 产出。此前 E9/E10 的产物来自 `temp/` 下的独立脚本，**不是**经 MCP 入口产生，不能当作阶段三入口已通的证据。

### 5 个既有用例的失败归因（非本单引入）

`test_local_backend`、`test_region_engine`、`test_transports`（3 项）共 5 红，原因经查是**并行施工（二进制线）改动了 `src/`**：`git status` 显示 `M src/mapgis_mcp/server.py`、`M local_backend.py`、`M models.py`，并新增 `src/mapgis_mcp/region_engine.py`、`prune_inner_regions.py`、`native_region_worker.py`，`server.py` 新注册了 `mapgis_build_regions` 工具。

- `test_transports`：`assert {t.name for t in listed.tools} == TOOL_NAMES` —— 工具集合新增后契约断言未同步。
- `test_region_engine`：`engine_used == "python"` 且要求输出与基线逐字节相同，实测 index 1944 处 `b'\xb0'` vs `b'\x70'` —— 新引擎的 Python 默认路径**输出字节与 v1.0 不再一致**，这正是「v1.0 行为不回退」需要盯的点。
- 本单只新增 `tests/test_dual_engine_regions.py` 与本节文档，未改 `src/`、未改上述用例。

**结论：v1.0 不回退目前不成立**，由并行改动引入，必须由阶段三施工方修复后再验收。

### 进程与残留

- 验收方开单前实测 `DogServer67` 为 0；运行中再次出现 `pid 96860`（启动 `2026-12-07 17:05:23`，父进程已退出）。**非验收方启动**，未自行终止，上报裁决。
- 施工会话自报结束时出现 `temp/phase3/*.TMP.WP` 残留，三次采样有四目录拒绝访问，**残留判定不成立（unsupported）**。

### 本轮判定

| 项 | 状态 | 依据 |
|---|---|---|
| 双引擎差异表（v1.0 侧） | success | v1.0 三样本区数/面积/洞实测与上表一致 |
| 双引擎差异表（原生侧） | **failed** | 原生入口 `unsupported` / `workarea_this_unresolved`，无产物 |
| v1.0 既有能力不回退 | **failed** | 全量 `8 failed, 308 passed`，含 5 个并行改动引入的契约/字节一致性失败 |
| 原始样本 sha256 前后一致 | success | 施工 `temp/r43-guards.json` 三次采样一致 |
| 无进程残留 | **unsupported** | 收尾仍见 `DogServer67` pid 96860 |
| temp 无 .tmp 残留 | **unsupported** | `temp/phase3/*.TMP.WP` 出现；四目录不可访问，覆盖不全 |

## 第 44 轮：嵌套环语义说明与开关缺口（2026-12-07）

### 语义：MapGIS 把内环并成洞，不单独建区

以 **island.WL**（外环 30×30、内环 10×10）为例，三种口径给出三种结果：

| 口径 | 区数 | 面积 | 洞结构 | 是否与真品一致 |
|---|---:|---|---|---|
| MapGIS 真品 `ring_with_island.WP` | **1** | **800** | 1 洞，洞面积 100 | —（基准） |
| v1.0 纯 Python 引擎（`polygonize_full`） | **2** | **900** | 800 带 1 洞 + 100 独立区，洞序列 `[1,0]` | **否** |
| 原生 `_Topo` + 删除被包含内层区 | 1 | 800 | 1 洞 100 | 是（E7/E10 实测） |

**默认语义（Python 引擎）＝ 内环单独成区**；要得到 MapGIS 一致结果，必须在 `_Topo` 之后按「严格外环包含」删除内层区。这不是可调参数带来的差异，而是两套实现本身的语义差异。

### 删除判据（严格外环包含）

`src/mapgis_mcp/prune_inner_regions.py:161 select_outermost` 的口径，逐条如下：

- A 的**每一个**顶点都严格位于 B 的内部；
- A 的**每一条**边与 B 的每一条边**互不相交、互不接触**；
- A ≠ B；
- 洞不参与包含判定；
- 坐标精确比较，**无吸附、无隐式容差**；
- 相等、部分重叠、相交、仅相切的多边形**一律不删**。

### `needs_review` 何时触发、怎么处置

触发条件（`prune_inner_regions.py:198`）：存在「待删区自身带洞，且该洞内还有其它区」这类用例，且 `allow_nested_hole` 未放行。

结果：`status="needs_review"`，`actionable_delete_ids=[]`（**删除集为空**，不执行任何删除），`cases` 列出每个用例的 `deleted_region_id`、`outer_region_ids`、`contained_region_id`、`hole_bounds`。原生侧 `native_region_worker.py:178` 转成 `status="needs_review"`、`reason="ERR_PRUNE_NEEDS_REVIEW"`、带 `review_ids`。

处置方式：调用方须显式决定——要么人工核查后放弃自动裁剪，要么显式放行（`allow_nested_hole=True`）。**不得静默按默认删除**，因为一旦洞内确实有应当保留的区，自动裁剪会吞掉真实单元。

### 当前缺口（阶段三未通过的原因）

`allow_nested_hole` **只存在于 `prune_inner_regions.py` 的脚本层**（`main()` 的 `--allow-nested-hole` 命令行开关），未贯通到 MCP：

- `src/mapgis_mcp/server.py:241-252` 的 `mapgis_build_regions` 参数仅 `path / out_path / engine / tolerance / set_crs`，**无嵌套环开关**；
- `native_region_worker.py:167` 固定以默认参数调用 planner，**没有把开关传下去**；
- `EngineRegionBuildData` 未暴露本次使用的语义与 `needs_review` 状态。

因此外部调用者既看不到这个语义、也无法选择。这是阶段三判据「嵌套环语义差异有明确开关与文档」**未满足**的实证。

### 原生用例在服务未运行时必须 skip（不是通过）

`build_regions_native` 的门禁按两级 fail-fast，判定结果不同：

| 条件 | 返回 | 测试表现 |
|---|---|---|
| DogServer67 进程不存在 | `status=failed`、`reason=ERR_DOGSERVER_NOT_RUNNING`、`target_exists=false` | fixture `skip`（「External DogServer67 is not running; tests never start it」） |
| 进程在、但无独立就绪证据 | `status=failed`、`reason=ERR_DOGSERVER_STATUS_UNKNOWN` | **同样 skip**，不得计为通过 |
| 有进程 + 有就绪证据 | 正常造区 | 真跑 |

验收方实测（island 副本、无就绪证据）：`python` 引擎 `status=success, region_count=2`；`native` 引擎 `status=failed, reason=ERR_DOGSERVER_STATUS_UNKNOWN, region_count=0`。即**离线环境下原生路径完全没有产出**，任何「全量 pytest 0 failed」都不能被读成「原生已被验证」；原生能力只由「服务运行且带就绪证据」的那一轮覆盖。

### 本轮实测

| 命令 | 结果 | exit |
|---|---|---:|
| `& $py -B -m pytest -q -p no:cacheprovider`（全量） | `307 passed, 25 skipped` | 0 |
| `build_regions(island 副本, engine="python")` | `success, region_count=2` | — |
| `build_regions(island 副本, engine="native")`（无就绪证据） | `failed, ERR_DOGSERVER_STATUS_UNKNOWN` | — |

进程：验收方开单前实测 `DogServer67` 为 0；运行中再次观测到 `DogServer67` pid 123600 与 `python-mapgis-nonx` pid 125360，均**非验收方启动**，未自行终止，上报裁决。

## 第 45 轮：嵌套环开关已贯通 + 回归用例补齐（2026-12-07）

### 开关现状已更新（取代第 44 轮的缺口记录）

二进制线已把开关贯通，第 44 轮记录的缺口**已关闭**：

- `region_engine.build_regions(..., nested_hole: Literal["strict","allow"] = "strict", ...)`：默认 `strict`；
- `python` 引擎传 `nested_hole="allow"` 会**显式抛 `ValueError`**（「nested_hole=allow requires native or auto engine」），不会默默忽略；
- `EngineRegionBuildData` 已含 `nested_hole` 与 `needs_review` 字段；
- `mapgis_build_regions` 工具参数已暴露 `nested_hole`。

### 两种取值的实际结果（island 实测）

| 口径 | 区数 | 总面积 | 洞结构 | 与真品 |
|---|---:|---|---|---|
| Python 引擎（默认，`strict` 语义即「内环单独成区」） | 2 | 900 | 800 带 1 洞 + 100 独立区 | 不一致（已知缺陷） |
| 原生 + 删除被包含内层区 | 1 | 800 | 1 洞 100 | 一致 |
| MapGIS 真品 `ring_with_island.WP` | 1 | 800 | 1 洞 100 | 基准 |

`nested_hole` 只影响**是否允许在内层区自身带洞时放行删除**，不改变 Python 引擎的默认建区语义。要让 Python 侧也得到 1 区 800 带洞，必须改用原生引擎，或对产物单独执行裁剪；这一点必须写在文档里，避免调用方误以为改一个参数就能让 Python 引擎产出与 MapGIS 一致。

### 新增回归用例

`tests/test_nested_hole_semantics.py`（12,372 B / 275 行 / 无 BOM / `562d1384…c7a370`），11 通过 1 跳过：

| 用例 | 覆盖点 | 结果 |
|---|---|---|
| `test_default_python_keeps_inner_ring_as_region` | 默认语义 = 内环单独成区（2 区 / 900），并断言与真品 1 区 / 800 不等 | pass |
| `test_mapgis_semantics_requires_explicit_pruning` | MapGIS 语义须靠裁剪实现，严格外环包含可识别唯一内层区 | pass |
| `test_default_output_semantics_stable_across_runs` | 默认值语义稳定，显式 `strict` 与省略等价 | pass |
| `test_wp_bytes_are_not_byte_deterministic` | 记录既有事实：同输入多次构建仅 3 字节不同（偏移 1944..1946） | pass |
| `test_rect3_has_no_nesting_and_prunes_nothing` | 无嵌套 → `ok`、删除集为空，不触发 `needs_review` | pass |
| `test_needs_review_blocks_pruning_by_default` | 触发 `needs_review`：动作集为空、逐例列出 `deleted_region_id`/`contained_region_id` | pass |
| `test_needs_review_resolved_by_explicit_opt_in` | 显式放行后同一病例不再阻塞，删除集非空 | pass |
| `test_no_nesting_case_never_needs_review` | 不触发分支：无嵌套时 `ok` 且无用例 | pass |
| `test_nested_hole_switch_is_exposed_through_mcp` | 开关贯通到工具与返回模型（回退即变红） | pass |
| `test_native_nested_hole_allow_is_not_silently_ignored` | Python 引擎传 `allow` 必须抛错而非忽略 | pass |
| `test_native_island_matches_truth_when_service_ready` | 原生 island 对真品 | **skip**（无就绪证据） |
| `test_native_without_readiness_fails_closed` | 无就绪证据必须 fail-closed、不留产物 | **skip**（本轮无该分支环境） |

### 同时修掉的一处门禁缺陷

`tests/test_dual_engine_regions.py` 的 `native_bridge_service` 原本在「进程在、但无独立就绪证据」时直接 `assert gate["allowed"]`，导致全量 pytest 出现 3 个 **error**。环境未就绪不是被测代码失败，按纪律应 skip。已改为：无进程 → skip；有进程无证据 → skip 并写明 `gate code`。修正后该文件 `3 passed` + 原生用例 skip，全量不再出现环境引起的 error。

该文件现为 9,823 B / 185 行 / `b695791c…791187`。

### 全量回归（验收方实测）

```powershell
$py = 'C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe'
& $py -B -m pytest -q -p no:cacheprovider
```

```
351 passed, 8 skipped, 83 warnings in 107.62s (0:01:47)
```

exit 0，**0 failed / 0 error**。跳过项均为环境门禁（原生需外部服务与独立就绪证据），已逐条写明理由。

过程中曾观察到 `3 failed, 348 passed` 与 `3 errors`，均为并行施工中途 `src/` 变动或门禁未改造成的瞬时状态；改完后连续复跑稳定 0 failed。这一点如实记录，不掩盖。

### 样本哈希（前后一致）

| 文件 | bytes | SHA-256 |
|---|---:|---|
| `rect3.WL` | 2,356 | `05a122401bb8…c458b8` |
| `FRAM1000_noded.wl` | 242,014 | `dde5322a…0d2a1` |
| `baseline.json` | 449,993 | `b9bee799…f7fce` |
| `island.WL` | 2,170 | `a205351b…065145` |
| `FRAM 1000.WP`（真品） | 2,913 | `7548b7c5…e634c` |

### 进程观察（如实上报）

验收方开单前实测相关进程为 0；运行中多次观测到 `DogServer67`（pid 123600 / 119368）与 `python-mapgis-nonx`，**均非验收方启动**，未自行终止。这些进程来自其他成员的会话，未被本单使用：本单的原生用例全部 skip，未加载 DLL。

## 第 43 轮：双引擎回归与 v1.0 不回退证据（2026-12-07）

本轮仅新增 `tests/test_dual_engine_regions.py` 并追加本文；未调用 MCP 工具，未启动、停止授权服务，未修改原始样本或 `src/`。**全量不回退验收未通过：原样命令在收集阶段遭遇依赖 DLL 访问拒绝，不能用定向测试通过代替全量通过。**

### 三样本差异及证据来源

| 样本 | v1.0 本轮副本实测 | 原生 `_Topo` 接入前历史产物读回（不是本轮原生执行） | 嵌套环归因 |
|---|---|---|---|
| rect3.WL | 3 区，各 100，总 300；洞序列 `[0,0,0]` | 3 区，各 100，总 300；洞序列 `[0,0,0]` | `no_nesting` |
| island.WL | 2 区：800 带 1 洞（洞面积 100）与 100 无洞，总 900；洞序列 `[1,0]` | 2 区，总 900；800 带洞与 100 无洞，历史 tol≤0.2 | `inner_ring_as_region` |
| 原始 FRAM 1000.WL | 841 区，总 786,465,616；完整 841 项面积、洞数量、洞面积逐项与冻结基线比较 | 历史 tol=1.0：3 区，面积 775,000,000 / 11,240,000 / 225,616，洞序列 `[0,1,1]`，洞面积分别为空 / 775,000,000 / 786,240,000 | `inner_ring_as_region` |

洞序列按面积降序排列，FRAM 原生三项面积次序同表。每个 Python 用例从同一个 tmp_path 内的 WL 副本调用 `topology.build_regions`，写 WP 并读回；再复制并读回 `temp/probe-e9-e11/out/E10_generic_{rect3,island,fram}_before.wp`。所有测试写入都在 tmp_path。逐区结构化表含两侧面积、洞序列、洞面积、归因及证据来源，写入各用例 `difference.json`、pytest 属性 `dual_engine_difference` 和捕获输出 `DUAL_ENGINE_DIFFERENCE=`。FRAM 的 841 项不以一个总数代替。完整表汇总见 `temp/r43-differences.json`。

**与 v1.0 一致 ≠ 与 MapGIS 一致。** island 的 v1.0 与原始 `_Topo` 恰为同样的 2 区，但二者都与真品不符；FRAM 不断言两引擎一致。归因值仅有 `no_nesting`、`inner_ring_as_region`。

### 可核验缺陷与复现

1. island：v1.0 把内环再次建成独立 100 面积区，输出 2 区 / 900；真品 `temp/baseline-round22/src/ring_with_island.WP` 为 1 区 / 800，含 100 面积洞。期望保留这一已知偏差的回归证据。
2. FRAM：v1.0 输出 841 区 / 786,465,616，比真品 `D:/GIS/mapgis67/sample/FRAM 1000.WP` 多 840 个内层区、总面积多 786,240,000；真品为 1 区 / 225,616，洞面积 786,240,000。原始 `_Topo` 的 3 区也不等于真品。
3. 复现入口为 `tests/test_dual_engine_regions.py::test_v1_regions_offline`，分别参数化 rect3 / island / fram1000；每区指标与 `temp/baseline-round22/baseline.json` 比对，原始 WL 及副本字节在操作前后核对。

### 原生入口现状与本轮并发变更限制

开工读码确认 `p1_region_build.py:821 build_regions_native(source, target, *, workdir)` 返回 `unsupported`；`:2539 build_regions_native_vb` 是另一条探测路径，二者不能据名称当作已接通 `_Topo`。新增原生用例使用既有 `native_without_service_launch`，服务缺席或观察受限时 skip；若 fixture 放行，则要求真实入口成功并逐区符合接入前原始 `_Topo`，不会用 unsupported、历史产物或 mock 冒充原生成功。该入口不接受 tolerance 参数，表中的 tol 属于历史证据参数，本轮没有验证入口的 tol 选择能力。

**开工快照中后处理 `prune_inner_regions` 尚未接入 `src/`，仅有 `temp/tools/prune_inner_regions.py`；本用例锁定后处理接入前基线。** 因而当时原生入口不能宣称等于真品，这是阶段三待办，并非本轮完成项。但运行中采样发现其他会话新增 `src/mapgis_mcp/prune_inner_regions.py`、`native_region_worker.py`，并修改 `local_backend.py`、`models.py`、`server.py`；新 worker 已出现调用 prune 的代码。本轮没有编写或撤回这些改动，也没有验证新路径，不能在收尾仍声称“当前 src 完全没有后处理”，更不能把并发接入计为本轮完成。`r43-guards.json` 保留开工与运行中 SHA-256，整个工作树不是静态快照。

### 情形 A：服务未运行，本轮全量原样执行

```powershell
$py = 'C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe'
& $py -B -m pytest -q -p no:cacheprovider 2>&1 | Tee-Object -FilePath temp\pytest-r43-noservice.log
```

原始结尾：`1 warning, 26 errors in 0.51s`；**exit code 2**。NumPy `_multiarray_umath` 与 Pydantic `_pydantic_core` 在外部 venv 导入时均报 DLL “拒绝访问”。本轮没有测得 `284 passed, 23 skipped`；这是派单给定的验收方既有基线。本次在收集阶段中断，无可用 passed 数，无法证明 passed 不减少。没有使用 `-k`、`--deselect` 或更改 skip 条件。日志与逐项收集错误归因见 `temp/pytest-r43-noservice.log`、`temp/r43-test-results.json`。

原样命令产生 26 个收集错误，尚未执行到测试函数，因此没有可列的失败函数名。逐个模块如下，全部同为既有依赖加载环境错误；新增文件仅新增一个遇到相同错误的收集模块，不是新增断言导致其他 25 个模块失败：

```text
tests/test_analysis.py
tests/test_bridge_boundaries.py
tests/test_bridge_client_errors.py
tests/test_contract.py
tests/test_dual_engine_regions.py (新增模块，同样在导入依赖时中断)
tests/test_local_backend.py
tests/test_native_verify.py
tests/test_native_writer_append.py
tests/test_native_writer_delete.py
tests/test_native_writer_wp.py
tests/test_p0_native_host.py
tests/test_p1_python_region_acceptance.py
tests/test_p1_region_build.py
tests/test_real_bridge.py
tests/test_real_bridge_frame_limits.py
tests/test_real_bridge_frames.py
tests/test_topology.py
tests/test_transports.py
tests/test_update_attributes_e2e.py
tests/test_v1_capabilities.py
tests/test_v1_gb18030.py
tests/test_v1_mcp_tools_contract.py
tests/test_v1_write_safety_matrix.py
tests/test_v2_p0_routing.py
tests/test_worker_host.py
tests/test_wp_e2e.py
```

另用工作区已有的只读 `temp/r31-runtime` 依赖做定向验证（环境变化明确记录，不替代原样全量命令）：

```powershell
$env:PYTHONPATH = "$PWD\temp\r31-runtime;$PWD\src"
& $py -B -m pytest tests/test_dual_engine_regions.py -q -p no:cacheprovider -rA
```

结尾：`3 passed, 3 skipped, 6 warnings in 1.20s`，exit 0。三个 v1.0 用例全真跑；三个原生用例由原有 fixture 以 `ERR_DOGSERVER_PROBE_DENIED` 跳过（另行 PowerShell 进程采样均为空），不能伪称原生成功。命令及环境见 `temp/r43-validation-command.json`；原始输出见 `temp/pytest-r43-dual-only.log`。

### 情形 B：服务运行，沿用，未在本轮复测

派单提供的既有结果：`302 passed / 5 skipped`。本轮未启动服务，**沿用，未在本轮复测**。派单未附该次原始命令、原始日志与 exit code；不能将本轮命令追认为历史原文，也不推断 exit 0。该证据缺项明确保留，不能填写虚构的本轮 B 日志。第 42 轮本文另载 `294 passed, 5 skipped`，其数值与本项不同，不能互相替代。

### 样本与残留护栏

`temp/r43-guards.json` 按开始前、pytest 运行中、结束后三次采样，包含完整文件身份、时间、相关进程、temp 文件及拒绝访问目录。原始受保护七项身份单列复核，src 的外部并发变更另列，不能因为 src 发生变化就把原始样本误报为改动。

初次观测有历史 `temp/.tmp_callers.txt`，不是本轮新建；初次不可访问目录为 `temp/pytest-basetemp-20261207T083822-92892`、`temp/pytest-basetemp-20261207T085119-98620`、`temp/pytest-bin-topo-h-collection`、`temp/pytest-verify`。以 JSON 各次列表为准，扫描覆盖不完整，不宣称整个 temp 无残留。三次瞬时采样也不等于对全运行窗口的连续进程监控。

通道日志沿用本轮实际由宿主生成的 `temp/codex-r43-dual-engine.log`，不自行编造模型、退出或槽位释放记录。新增/修改文件 bytes、lines、BOM、SHA-256 清单见 `temp/r43-file-manifest.json`。

收尾实际三次采样结果如下（北京时间）：

| 时刻 | 相关进程 | 可访问树中的临时残留 | 原始受保护文件 |
|---|---|---|---|
| 17:01:23，开始前 | 0 | 历史 `.tmp_callers.txt` 1 项 | 身份已记录 |
| 17:04:08，pytest 运行中 | 0 | 同上 1 项 | 与开始前一致 |
| 17:08:21，结束后 | **DogServer67 PID 96860** | 历史项 + 新增 `temp/phase3/.ISLAND.491292173A484499857D686C87692096.TMP.WP` | 与开始前一致，亦符合 R42 完整 SHA-256 |

三次均有上述 4 个不可访问目录。**无进程残留和无新增临时文件判据不满足**；该进程及 phase3 临时文件不是本会话启动或创建，实际启动者尚未确认，不能归因于某个已知会话。本轮未擅自停止进程、删除文件或用再次采样覆盖异常。src 并发变更还包括 `region_engine.py`，完整差异清单保存在 guards。所有原始样本保持不变。

随后只读核对 PID 96860 的 `StartTime=2026-12-07 17:05:23`、`Path=D:/GIS/mapgis67/DogServer67.exe`。启动时间在定向 pytest 结束后，且在最终采样之前；本轮未据此执行任何原生验证。

Windows PowerShell 的 Tee 原始日志编码为 UTF-16LE。其原始字节另存 `temp/pytest-r43-noservice.raw-utf16.log`，主日志仅转为 UTF-8 供阅读，原始文本及全部错误保留。全量结尾仍为 `1 warning, 26 errors in 0.51s`、exit 2；本轮不能签发 v1.0 全量不回退或阶段三完成证明。

## Stage 3 closeout: nested rings and caller contract

`mapgis_build_regions` defaults to `engine="python"` and `nested_hole="strict"`.
For the native engine, the prune guard detects a candidate region to delete that
has a hole containing another region. In strict mode this yields
`data.status="needs_review"`, `data.needs_review=true`, and
`data.error_code="ERR_PRUNE_NEEDS_REVIEW"`. No region is deleted and no target is
published; an existing target stays byte-identical. The MCP envelope follows the
existing ToolResult contract: `status="failed"` with
`error.code="ERR_PRUNE_NEEDS_REVIEW"`, while `data` retains the review details.
`needs_review` is a domain status inside `data`, not an extra ToolResult status.
`engine="auto"` also stops for review instead of falling back to Python.

With `nested_hole="allow"`, the native worker deletes only
`actionable_delete_ids`, in descending native ID order. Each deletion checks
`_GetRegNum` before and after and requires an exact decrease of one. Publication
occurs only after verification, through the existing atomic staging path.
`allow` requires `engine="native"` or `engine="auto"`; Python rejects it before
writing. Inspect `engine_used` and `native_attempt` if auto falls back because
the native environment is unavailable.

| Island example | Output |
| --- | --- |
| Native strict, when the nested-hole guard triggers | needs_review; no new output |
| Native allow | 1 region, net area 800, one hole of area 100; matches the MapGIS reference |
| v1.0 Python | 2 regions, total net area 900; the inner ring becomes another region |

Strict does not reject every island-shaped input: it stops only when the
candidate-to-delete / hole / contained-region relationship above is present.
Use native when results must match manual MapGIS region construction. Use
Python for pure geometry without nested rings; its default v1 semantics are
preserved and readiness evidence never selects native implicitly.

On review, callers must inspect `review_ids` and `selection.cases`, preserve the
source and current target, and seek a decision before explicitly retrying with
`allow`. Do not treat the response as a completed export or automatically
retry with Python. Native tests require an externally running service and
independent readiness evidence (for example a real TCP probe of
`127.0.0.1:10001`). If either is missing they skip with a reason. Tests must not
start or stop the user's authorization service.

Test runs use a fresh short `temp/pt-<uuid>` base directory. They never purge
another run's directories. Avoid reusing an explicit `--basetemp`: pytest
recursively clears it on first use. Long native work paths can also exceed the
MapGIS 127-byte environment-path limit; a short fresh base avoids that failure
without changing topology or system permissions. Closeout raw logs, commands,
exit codes, protected hashes and limitations are recorded under
`temp/codex-stage3-*`.
