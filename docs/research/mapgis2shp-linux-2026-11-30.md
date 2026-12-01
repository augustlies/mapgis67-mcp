# MapGIS Linux SDK 旁路验证（2026-11-30）

## 来源与包名

- PyPI `mapgis2shp` 2.7.3 的上游是 `leecugb/mapgis2shp`，许可证为 Apache-2.0，要求 Python 3.9+。该 distribution 的 Python import 名为 `pymapgis`。仓库 README 将它称为同一作者 2022 年早期 `pymapgis` 单文件读取器的成熟后继项目。
- PyPI 上另有 `pymapgis` 1.0.2，MIT 许可证，项目地址为 `pymapgis/core`。它是另一个 GIS 工具包，与 MapGIS 6.x/67 Reader 无关。不要把该 PyPI distribution 当作本项目依赖。
- 本次样本来自 `mapgis2shp` 上游发布的七个 MapGIS WT/WL/WP 测试图层。上游 `DATA_ATTRIBUTION.md` 和 fixture manifest 将其描述为基于 USGS Open-File Report 01-031 公有领域数据加工，并记载上游在 2026-11-13 确认该加工样本适合随包分发。上游说明 USGS 数据访问限制为 None，同时保留来源归属与免责声明。样本不是全国地质资料馆 JWD 原始数据，也不是官方 MapGIS 原生导出。

来源链接

- [mapgis2shp on PyPI](https://pypi.org/project/mapgis2shp/)
- [mapgis2shp upstream repository](https://github.com/leecugb/mapgis2shp)
- [upstream data attribution](https://github.com/leecugb/mapgis2shp/blob/main/DATA_ATTRIBUTION.md)
- [USGS Open-File Report 01-031](https://pubs.usgs.gov/of/2001/of01-031/)
- [separate pymapgis package](https://pypi.org/project/pymapgis/)

## 复现方式

任务在 Titan Linux x86_64 主机执行。SDK 代码从 OpenBot 共享目录同步到 `/tmp/mapgis67-sdk-20261130`。Titan 缺少 `python3-venv`，所以使用 pip `--target` 安装到隔离临时目录，没有写系统 Python 环境。

```sh
python3 -m pip install --target /tmp/mapgis67-sdk-20261130/site-packages 'mapgis2shp==2.7.3'
PYTHONPATH=/tmp/mapgis67-sdk-20261130/site-packages python3 /tmp/mapgis67-sdk-20261130/scripts/verify_pymapgis.py
PYTHONPATH=/tmp/mapgis67-sdk-20261130/site-packages python3 /tmp/mapgis67-sdk-20261130/scripts/scan_mapgis_sdk.py --self-test
```

`verify_pymapgis.py` 默认从已安装 distribution 读取测试样本。输入文件必须与脚本中记录的七个 SHA-256 完全一致。导出文件只写入 `TemporaryDirectory`，脚本退出后自动清理。

## 实测

- 运行时为 Python 3.11.2、Linux、x86_64，PyPI distribution `mapgis2shp` 2.7.3，import `pymapgis`。
- 只读预检匹配全部七个文件的上游 SHA-256。Reader 返回 8,512 个 feature，几何类型包含 point、line、polygon。
- 每个输入分别导出为 GeoPackage 与 GeoJSON，共 14 次临时导出。重新读回后逐项核对 feature 数、属性字段及值、CRS 和几何相等性，全部通过。Float 属性比较采用相对容差 `1e-8`、绝对容差 `1e-7`，以容纳 float32 写入 GeoJSON 后的十进制序列化差异。
- 导出前后重新计算源样本 SHA-256，未发现输入变化。JSON 证据保留每层字段、CRS、范围、feature 数及两种导出结果，见 [pymapgis-linux-run-2026-11-30.json](pymapgis-linux-run-2026-11-30.json)。
- 这七层中没有 `active_flag`、`active`、`is_deleted`、`deleted` 或 `delete_flag` 字段，因而本次无法验证软删除槽位处理。脚本将其明确记录为未覆盖，不推断已验证。

## SDK 扫描器与验收边界

`scripts/scan_mapgis_sdk.py` 可在 Windows Python 环境扫描用户提供的 `Include/`、`Lib/`、`Doc/`。索引保存原始声明文本、来源文件、行号、SDK 版本输入和文件 SHA-256，按 workspace、property、projection、topology 分类。DLL/静态库仅通过 `dumpbin` 读取导出或成员符号。导出符号只证明名字存在，不证明签名。未提供真实 SDK 时，不会生成正式 SDK 索引。

合成输入测试在 Titan 使用临时 `Include/Lib/Doc` 内容运行成功。测试同时确认索引保留合成来源、并将 ABI 标为未验证，证据见 [scan-sdk-self-test-2026-11-30.txt](scan-sdk-self-test-2026-11-30.txt)。该脚本尚未在 Windows 上执行，且未扫描真实 SDK。

根据项目契约及本任务范围，真实 SDK 调用约定、x86 ABI、结构体偏移、`mapgis_smoke.exe`、软删除真实样本和 Infra Windows 实机验收均未完成。不得据此报告签名、布局或实机读写能力已验证。
