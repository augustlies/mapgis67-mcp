# P1 纯 Python 造区契约（v1.0 验收口径）

> 背景：C API 路线已止损，v1.0 造区改为纯 Python（pymapgis + shapely），原生内核只做读回校验。本文规定后续实现与验收应遵守的行为，不记录本轮运行验收结果。归档日期：2026-12-05（本轮环境日期）。

范围：生产入口仍为 `src/mapgis_mcp/server.py`，经 `local_backend.py` 调用 Python 几何与写入能力；不引入 MapGIS 运行时、加密狗、32 位 Python 或 COM/C++ 依赖。独立二进制线的原生读回属于验收动作，本轮不执行。原生调查结论见 `docs/v2-p1-topo-abi-archive.md`。用户给定的字节基线和样本预期直接采用，不重新取证。

## 1. 输入契约

读取复用 `local_backend._open_layer(path_str)`，返回 `(kind, fields, bounds, gdf)`。其中 `fields` 是 `(字段名, 字段类型, 长度或 None)` 的列表，几何、属性及 CRS 从返回的 GeoDataFrame 取得，`bounds` 不作为构造面的替代输入。（代码出处：`src/mapgis_mcp/local_backend.py:116`。）

造区输入为可读取的 MapGIS `.wl` 线层。不能读取的文件、空字节文件、无有效几何记录的线层均报错；不得因返回空 GeoDataFrame 而发布空输出。输入必须使用 `temp/` 或 pytest `tmp_path` 中的副本；`sdk/samples/` 与 pymapgis 内置 `LDZOFBB002.WP` 不作写入目标。（来源：项目 `AGENTS.md` 的测试隔离约束及用户派单 §2 文档 B 的异常输入要求。）

传入 `shapely.polygonize` 的必须是 `LineString` 序列；`MultiLineString` 拆为线部件，不能把 GeoDataFrame 行、坐标裸列表或 Polygon 直接当作这份契约的 polygonize 输入。沿用现有 `polygonize_full` 时同样遵守该输入约束，并保留 cuts、dangles、invalids 残余信息。（代码出处：`src/mapgis_mcp/topology.py:167`、`src/mapgis_mcp/topology.py:189`、`src/mapgis_mcp/topology.py:203`；输入形态要求来源：用户派单 §2 文档 B。）

MapGIS `.wl` 中单条闭合线表现为首尾坐标相等。契约采用可配置的 `tolerance`，默认 `1e-6`，以输入坐标单位计算端点平面距离；此默认值来自用户派单 §2 文档 B，现有函数默认值见 `src/mapgis_mcp/topology.py:172`。距离不大于 tolerance 时，须在工作副本的内存几何中把末点精确归并到首点，再送入 polygonize；不能仅作近似相等判断而留下实际缺口，也不能跨越超出 tolerance 的缺口强行闭合。

单条线没有闭合并不必然是错误：多条线的精确共享端点仍可共同围成环。对需要按 tolerance 归并的共享端点，应保留稳定的代表坐标及来源线关联；超出容差的开放线、悬挂线或不成环片段不产生区，polygonize 将其忽略，polygonize_full 的残余用于报告。整组最终没有面时必须拒绝产出。（来源：用户派单 §2 文档 B；残余报告代码出处：`src/mapgis_mcp/topology.py:203`、`src/mapgis_mcp/topology.py:208`。）

自相交处理选用 `shapely.make_valid`，不选 `buffer(0)`：本阶段处理线，零距离缓冲不能作为保持输入线语义的修复方法。make_valid 用于几何有效性规范化，其结果必须重新检查类型、非空及简单性；LineString 的 is_valid 为真也不能代替 is_simple 检查。对 make_valid 后仍自相交、非简单，或不能还原为合法 LineString 序列的输入，报错并拒绝输出。本契约将 `bowtie.WL` 明确归入拒绝并报错，不承诺由 make_valid 自动生成两个区。（选择与异常分支来源：用户派单 §2 文档 B 允许的 make_valid / 拒绝口径；依赖依据：`pyproject.toml` 的 `shapely>=2.0`。）

自相交检查须先于现有 `auto_clip` 分支中的 `unary_union`，防止自动打断交点后掩盖应拒绝的单条蝴蝶结线；不同来源线之间的合法相交仍可按 auto_clip 进行节点化。若 make_valid 作用于候选面，须只保留有效非空 Polygon 部件、保留内环，并重新核对面积；不能把修复后的线或点当作区。（现有节点化位置：`src/mapgis_mcp/topology.py:196`；此处为用户要求的自相交策略的契约约束。）

CRS 从 `gdf.crs` 透传至输出 GeoDataFrame 和写入过程，不重投影、不换坐标单位。输入 CRS 为 None 时原样保留 None，不补 EPSG、不猜测坐标系统。读回仍须保持有无 CRS 的语义与坐标数值；文件格式不能表达的具体 CRS 信息不宣称保真。（代码出处：`src/mapgis_mcp/local_backend.py:119`、`src/mapgis_mcp/local_backend.py:404`；要求来源：用户派单 §2 文档 B。）

## 2. 输出契约（.wp/.wl/.wt 字节级约束）

造区目标为新的 `.wp`，内容为有效面及逐区属性；`.wl`、`.wt` 的常量作为同一写入能力的文件类型基线，不要求一次造区额外生成线层和点层。写入复用 `pymapgis.writer.write`，既有引用位置为 `src/mapgis_mcp/native_writer.py:135`、`src/mapgis_mcp/native_writer.py:150`。不能以 JSON、GeoJSON 或其他格式仅改后缀交付。

以下偏移以文件起点为基准，u32 按小端无符号整数解释；签名首字符为反引号。每行的偏移、签名与数值均直接采用用户派单 §2 的字节表，证据文件为 `temp/p1_fixtures/minimal/verify_layer_bytes.py` 与 `temp/p1_fixtures/minimal/wp_layout_baseline.json`。

| 类型 | `[4,8)` 签名 | `0x008` u32 | `0x00C` u32 | `0x010` u32 | 证据出处 |
|---|---|---:|---:|---:|---|
| `.wl` | <code>&#96;D21</code> | 0 | 657 | 16 | `temp/p1_fixtures/minimal/verify_layer_bytes.py`；`temp/p1_fixtures/minimal/wp_layout_baseline.json`；用户给定字节表 |
| `.wt` | <code>&#96;D22</code> | 1 | 657 | 16 | `temp/p1_fixtures/minimal/verify_layer_bytes.py`；`temp/p1_fixtures/minimal/wp_layout_baseline.json`；用户给定字节表 |
| `.wp` | <code>&#96;D23</code> | 2 | 657 | 16 | `temp/p1_fixtures/minimal/verify_layer_bytes.py`；`temp/p1_fixtures/minimal/wp_layout_baseline.json`；用户给定字节表 |

用户给定的历史实测为：本机原生样本与 V1 `pymapgis.write()` 产物的头部 16 字节完全一致。该比较只覆盖 `[0,16)`；`0x010` 处 u32 占据 `[16,20)`，必须依上述字节表单独断言，不能由「头部 16 字节一致」推导它也一致。（证据：上述两个基线文件及用户派单 §2 的实测说明；区间终点由表中偏移与 u32 宽度推导。）

头部一致不代表完整区文件正确：区几何、内外环、属性记录和有效要素计数必须同时满足读回要求。软删除记录不计入有效区数；软删除仍遵守 `active_flag = 0` 或区拓扑表清零约定。（来源：项目 `AGENTS.md` 的有效记录约束；输出完整性依据：本契约第 4 节的读回与几何判据。）

原子发布顺序为：构造内存结果及属性 → 在输出同目录写隐藏临时文件 → 对临时产物作读回与几何校验 → 通过相应验收后关闭占用文件的句柄 → `os.replace` 发布。可保留 `.wp` 后缀供写入器判型，例如 `.<目标文件名>.<唯一标识>.tmp.wp`；`.tmp` 和 `.tmp.wp` 均属必须清理的临时产物。（现有写入与命名出处：`src/mapgis_mcp/native_writer.py:147`；原子发布和清理出处：`src/mapgis_mcp/native_writer.py:104`、`src/mapgis_mcp/native_writer.py:107`。）

任何读取、几何、属性编码或验收失败均不得覆盖既有目标；无既有目标时不得留下最终输出。失败分支须释放句柄并清理本次临时文件；不能把当前代码中忽略删除异常的处理视作无残留的证据。原样本始终保全。（约束来源：项目 `AGENTS.md` 原子发布条款；当前清理逻辑出处：`src/mapgis_mcp/native_writer.py:108`、`src/mapgis_mcp/native_writer.py:152`。）

## 3. 区属性关联契约

区几何与属性必须逐记录对应，不能把 polygonize 返回顺序直接当作原始线记录顺序。保留来源线 ID 到输出区记录的关联：一条闭合线对应一个区时继承其映射字段；一个来源经允许的处理形成多个区时各区继承该来源映射字段；多条线共同围成一个区时，仅自动继承所有来源值一致的映射字段，冲突值由明确的区属性映射给出，不静默取任意一条线。（来源：用户派单 §2 文档 B 的字段映射与区属性关联要求；现有线来源提取出处：`src/mapgis_mcp/topology.py:190`。）

字段映射须明确来源字段、目标字段名、目标 MapGIS 类型和固定字节长度。默认同名业务字段按原类型和原字节宽度保留；系统记录 ID 按输出记录建立，来源 ID 作为关联依据，不能覆盖输出身份。无法从 `fields` 的类型文本或 None 长度确定目标描述符时，应在写入前明确目标模式，不猜测宽度。（字段读取出处：`src/mapgis_mcp/local_backend.py:122`；二进制字段元数据取得及按名称索引出处：`src/mapgis_mcp/native_writer.py:531`、`src/mapgis_mcp/native_writer.py:535`。）

外层文档、工具参数与日志为 UTF-8，MapGIS 字符串边界显式执行 UTF-8/Unicode 与 GB18030 双向严格转换。字段名与字段值均须遵守目标字段描述符的字节约束；长度按 GB18030 编码后的字节数判断，不能按中文字符数判断。禁止以替换字符、截断多字节字符或静默忽略编码错误来适配字段。（来源：项目 `AGENTS.md` 编码约束；字段值编码出处：`src/mapgis_mcp/native_writer.py:27`。）

复用方式：为每个目标字段构造与二进制描述符一致的 `field_meta`，至少包含 `name`、`type_code`、`length`，逐区调用 `native_writer._encode_field_value(value, field_meta)`。其返回字节用于属性记录构造；通过 `pymapgis.writer.write` 写整层时也须用同一描述符预检，并对输出属性模式与读回值比对，不能认为调用 write 会自动调用该函数。（代码出处：`src/mapgis_mcp/native_writer.py:27`、`src/mapgis_mcp/native_writer.py:135`、`src/mapgis_mcp/native_writer.py:150`。）

字符串使用 `encode("gb18030", errors="strict")`；超出 `length` 时沿用 `ERR_INVALID_ARGUMENT`，不得截断；不足时补零至固定长度，None 按既有编码函数的空值规则处理。日期及数值复用该函数现有的二进制分支，不把所有类型转成文本；类型不支持、数值溢出或编码异常均中止本次发布。（代码出处：`src/mapgis_mcp/native_writer.py:32`、`src/mapgis_mcp/native_writer.py:45`、`src/mapgis_mcp/native_writer.py:58`。）

属性读回应逐区核对字段名、类型、定长宽度及值；面排序必须同步携带对应属性。既有 `build_regions_preview` 按面积和 bounds 排序，但仅返回摘要，因此不能用其摘要索引恢复完整区属性或孔洞几何。（代码出处：`src/mapgis_mcp/topology.py:204`、`src/mapgis_mcp/topology.py:205`、`src/mapgis_mcp/topology.py:219`。）

## 4. 验收判据

以下为后续 v1.0 验收时必须同时成立的条件；本轮不运行 pytest、原生入口或真机探针，不把文档落盘视为造区验收结果。

1. **pymapgis 读回与区数**：用 `pymapgis.Reader` 读取生成的 `.wp`，文件类型为区，按有效面要素计得 `region_count > 0`，并与该测试的预期区数一致。不能把空文件、空层或预览计数当作实际输出。（代码对接出处：`src/mapgis_mcp/local_backend.py:116`；验收来源：用户派单 §2 文档 B 第 4 节。）
2. **逐区有效性**：对读回的每个区调用 `shapely.is_valid`，结果必须为真；区须非空，并保留内外环语义。检查对象是输出读回的几何，而非仅写入前的内存对象。（验收来源：用户派单 §2 文档 B 第 4 节；几何候选与摘要位置：`src/mapgis_mcp/topology.py:203`、`src/mapgis_mcp/topology.py:204`。）
3. **面积一致**：按输入坐标单位的平方比较读回面积和预期面积，采用 `abs(actual_area - expected_area) <= area_tolerance`。`area_tolerance` 必须由测试用例明确给定，独立于端点距离 tolerance；不得以展示用舍入后的面积替代原始值。`ring.WP` 副本的预期面积为 100，孔洞应从外环面积扣除。（样本与数值来源：用户派单 §2 文档 B 第 5 节；样本路径：`temp/p1_fixtures/minimal/ring.WP`；现有摘要舍入位置：`src/mapgis_mcp/topology.py:205`。）
4. **原生读回非零要素数**：由二进制线提供 `verify_native_readback(path)` 入口，在独立验收端调用 `report = verify_native_readback(str(candidate_wp_path))`，其中 candidate_wp_path 是待发布 `.wp` 临时产物的实际路径；原生句柄释放后再进入原子发布。报告必须确认 `_LoadAFile` 装载成功且有效区要素数大于零；仅无异常、退出码正常或装载返回成功不能代替非零计数。该入口的定义位置及实际返回结构未证实，report 仅为接收结果的局部变量，不约定未经提供的字典键。入口不可用、超时或计数缺失时不得判定原生验收通过。（入口与期望来源：用户派单 §2 文档 B 第 4 节；历史读回依据：`docs/v2-p1-topo-abi-archive.md` 第 10 节。）
5. **原样本保全**：验收前后计算原样本 SHA-256，结果必须相同；所有读写操作使用 `temp/` 或 pytest `tmp_path` 副本，原样本包括涉及的 `sdk/samples/` 文件和 pymapgis 内置 `LDZOFBB002.WP`。本轮文档任务不重新散列或测试这些样本。（约束出处：项目 `AGENTS.md`；验收来源：用户派单 §2 文档 B 第 4 节。）
6. **发布与残留**：成功时输出完整且无本次 `.tmp`、`.tmp.wp` 残留；失败时既有目标保全、原样本哈希不变、无本次临时残留。全开放线等零区结果在写出前拒绝，不能写空文件后再把它当作成功产物。（代码对接出处：`src/mapgis_mcp/native_writer.py:104`、`src/mapgis_mcp/native_writer.py:147`；约束出处：项目 `AGENTS.md` 与用户派单 §2 文档 B。）

## 5. 测试样本与异常输入期望

下表数字与基本预期直接采用用户派单 §2 文档 B 第 5 节，不作为本轮测试结果。所有写入均在另行制作的副本上进行，不修改下表原文件。

| 样本 | 用途与处理方式 | 预期 |
|---|---|---|
| `temp/p1_fixtures/minimal/rect3.WL` | 将副本作为线输入，造区并读回 | 3 区；每区有效，属性逐区关联；Python 与原生读回满足第 4 节。区数来源：用户给定样本预期。 |
| `temp/p1_fixtures/minimal/ring.WP` | 既有区文件的读写回环与面积基线，不直接传给要求 `.wl` 的造区入口 | 读回有效面且面积 100，内外环保持。面积来源：用户给定样本预期；字节证据关联 `temp/p1_fixtures/minimal/wp_layout_baseline.json`。 |
| `temp/p1_fixtures/minimal/bowtie.WL` | 自相交蝴蝶结线；采用第 1 节的 make_valid 后简单性检查 | 明确拒绝并报错，不产出 `.wp`。拒绝应定位到来源线，不把自动节点化后出现的面当作该用例成功；本契约不采用修复后 2 区的分支。 |
| `temp/p1_fixtures/minimal/openline.WL` | 全开放线，没有可形成面的环 | 几何结果预期 0 区，必须拒绝产出；最终 `.wp` 不出现，既有目标不受影响，临时文件清理。零区预期来源：用户给定样本要求。 |
| 副本目录内构造的空文件 | 零字节输入；同样覆盖无有效几何记录的空层 | 报错，不发布输出；不在原样本路径构造或覆盖文件。来源：用户给定异常输入要求。 |

字段验收覆盖中文 GB18030 往返、定长上限内与超长输入；超长输入沿用编码函数的报错行为，不默默丢弃属性。CRS 用例检查有 CRS 与无 CRS 的透传；有残余开放线但仍存在有效闭合环时，报告残余并按有效区核对输出。（代码依据：`src/mapgis_mcp/native_writer.py:27`、`src/mapgis_mcp/topology.py:208`；契约来源：用户派单 §2 文档 B 的输入、属性与输出要求。）

## 6. 与现有代码的对接点

| 位置 | 静态可见的职责 | 本契约对接要求 |
|---|---|---|
| `src/mapgis_mcp/server.py:210` 的 `mapgis_topology_build_regions` | 接收 `input_wl_path`、`output_wp_path`、`auto_clip`、`min_line_length`、`async_mode`，转交 `mapgis.topology_build_regions` | 保持既有入口与职责。当前公开函数未列出 tolerance 参数；本文要求 tolerance 可配置，不能把它描述成当前公开参数。 |
| `src/mapgis_mcp/local_backend.py:116` 的 `_open_layer` | 返回 `(kind, fields, bounds, gdf)` | 复用读取、字段与 CRS 来源，避免绕过既有输入读取能力。 |
| `src/mapgis_mcp/local_backend.py:571` 的造区分支 | 调用 `build_regions_preview`，返回 `status="preview_only"`、`output_wp_path=None` | 此现状只提供预览，契约要求实际 `.wp`、属性关联、原子发布及读回验收；当前返回值不能充当文件产出的证据。 |
| `src/mapgis_mcp/topology.py:167` 的 `build_regions_preview` | 过滤线部件，按 auto_clip 节点化，用 `polygonize_full` 生成候选面和残余，再返回数量、面积等摘要 | 复用线处理和残余语义；实际写出必须持有完整 Polygon 与属性，不能从摘要重建面。按本契约在节点化前完成自相交拒绝检查。 |
| `src/mapgis_mcp/native_writer.py:27` 的 `_encode_field_value` | 按元数据编码字符串、日期和数值 | 按第 3 节复用固定字节宽度和 GB18030 规则；完整字段描述符来自明确的输出模式。 |
| `src/mapgis_mcp/native_writer.py:116` 的 `append_features` 及其 `.wp` 新建分支 | 引用 `pymapgis.writer.write`，同目录隐藏临时文件经 `os.replace` 发布 | 复用写入与发布机制；当前该分支构建 GeoDataFrame 时没有显式设置 CRS，不得据其存在直接宣称 CRS 透传满足本契约。 |
| `src/mapgis_mcp/native_writer.py:74` 的 `_rebuild_and_publish` | 从既有 raw、entries、sections 重建并原子发布 | 仅作既有文件重建与原子写入的代码依据，不当成通用造区函数；无残留须按第 4 节检查。 |

`src/mapgis_mcp/p1_region_build.py` 属于历史原生调查相关文件，本契约不要求调用或扩充其中的探针。`verify_native_readback(path)` 是用户指定由二进制线提供的验收入口名称，定义位置未证实，不在文档里杜撰 import 路径或把该文件当作入口归属。

依赖依据为 `pyproject.toml`：`mapgis2shp>=2.7.3,<3` 提供项目使用的 pymapgis 读取/写入包，另有 `geopandas>=1.0`、`shapely>=2.0`。这些是声明范围，不能替代当前安装版本或运行结果。本轮仅新增本契约与止损归档，不修改入口、模块、依赖声明或测试。
