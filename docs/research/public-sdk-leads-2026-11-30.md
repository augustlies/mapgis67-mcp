# MapGIS 6.7 公开资源线索核验（2026-11-30）

## 结论

本次核验的公开网页没有提供可确认授权的 MapGIS 6.7 `Include/Lib/Doc`，也没有提供可用于调用的 MapGIS 6.7 COM 类型库、注册组件或接口声明。第三方下载/安装说明不能替代授权来源。没有下载或运行安装包、虚拟狗或其他二进制。

桥接建议遵循共享契约：若授权本地 SDK 明确提供可用的 x86 C++ headers 与 libraries，优先把 C++ SDK 留在 Windows x86 进程内，通过最小纯 C shim 暴露给 Worker。不要跨 C ABI 暴露 C++ 对象、异常或 CRT 堆内存。只有本地授权 SDK 实物与注册信息证实 MapGIS 6.7 COM 类、接口、位数及 apartment 要求后，才评估 COM。当前公开线索不构成 COM 证据。这里是边界建议，尚未依据真实 MapGIS SDK 验证具体链接方式。

## 逐项核验

| 线索 | 网页能证明的内容 | 授权与 SDK/COM 证据 |
| --- | --- | --- |
| GitCode `open-source-toolkit/76bb8` | [仓库页](https://gitcode.com/open-source-toolkit/76bb8) 被站点 WAF 拦截，返回 418。搜索索引关联的[介绍页](https://blog.gitcode.com/2b8b415de5bb980e629e57a13f427c22.html)将内容描述为“自用安装包”。 | 仓库文件、来源链和许可无法直接核实。搜索索引介绍没有提供 `Include/Lib/Doc` 或 COM 声明，不能据此确认许可或接口。未取包。 |
| GeoVbox 安装文档 | [安装页](https://mapgis.geovbox.com/docs/install/) 指向百度网盘安装包，列出 `Setup67.EXE`，并要求运行 `DogServer67.exe` 虚拟狗。 | 这是安装步骤，不是 SDK 文档。页面没有说明安装包来源授权、再分发许可或接口信息。虚拟狗的授权状态不明，未下载或运行。 |
| 山东大学 Spark Store 镜像 | [所查镜像目录](https://mirrors.sdu.edu.cn/spark-store/store/tools/spark-store/)列出 Spark Store 自身的 Debian 软件包及元数据，目录内容不是 MapGIS SDK。针对该镜像检索 `MapGIS 6.7` 与 `MapGIS SDK` 未返回匹配项。 | 没找到 MapGIS 安装包、头文件、库、COM 注册信息或类型库；不能由 Spark Store 镜像的存在推断 MapGIS 授权。 |
| Gitee `qbjht/mapgis6.7` | [仓库页](https://gitee.com/qbjht/mapgis6.7)介绍一个使用 VC++ 6、基于 MapGIS 6.7 开发的第三方测井软件。页面列出源码、README 与 LICENSE；README 摘要写“无偿使用；责任自负；不能作为商业用途”。 | Gitee 将许可标为 unknown / unknown open source license。这个 README 摘要不能证明 MapGIS SDK 的来源、再分发权限或商业使用权。页面没有确认可用的 SDK 头文件/库或 COM 类型信息。未将第三方代码用作 ABI 证据。 |
| GitHub `BenChao1998/ConvertMapGIS` | [仓库页](https://github.com/BenChao1998/ConvertMapGIS)标记 GPL-3.0，说明它是 Python MapGIS 文件转 Shapefile 工具。其 [`pymapgis.py`](https://raw.githubusercontent.com/BenChao1998/ConvertMapGIS/main/pymapgis.py)代码直接用 Python `struct` 解析文件头与记录。 | 证明的是第三方文件格式解析实现，不是 MapGIS SDK。没有找到 COM 接口或 `Include/Lib/Doc`。GPL-3.0 标注只对应该仓库，不能推导 MapGIS SDK 获得许可。未运行或下载仓库。 |

另查到厂商的 [MapGIS Objects SDK 产品页](https://www.mapgis.com/index.php?a=shows&catid=315&id=347)，页面概述称该产品提供 C++、.NET、Java、Python 开发资源。该页没有将产品明确标为 MapGIS 6.7，也没有给出 COM 类、接口或类型库，因此不能把它当作 6.7 COM 证据。

## 可复现的只读检查

2026-11-30 使用 Context `web_search` 和 `web_scrape` 查看上述公开 URL，没有发起登录、下载或执行。复核时可直接打开表中每个 URL，并检查：

1. GitCode 仓库页是否仍返回 WAF 418，再对照其介绍页的“自用安装包”说明。
2. GeoVbox 页面列出的网盘、`Setup67.EXE` 与 `DogServer67.exe` 步骤。
3. 山东大学镜像中 `spark-store` 目录的文件清单，并检索 `site:mirrors.sdu.edu.cn/spark-store MapGIS SDK`。
4. Gitee 仓库描述、README 的许可文字与站点许可标签。
5. GitHub 仓库的许可证、README 项目结构及 `pymapgis.py` 中的文件解析代码。
6. 厂商 Objects SDK 页面中的产品版本标识与开发接口描述。

## 尚未验证

- 所有第三方下载内容的签名、哈希、所有权链、再分发权限与软件使用授权。
- MapGIS 6.7 授权安装中的真实头文件、导入库、DLL 导出、COM 注册项、CLSID、IID、类型库及位数。
- 任一 API 签名、x86 ABI、数据布局、内存所有权、线程模型或 STA 行为。
- GeoVbox 和 GitCode 资源与厂商之间的授权关系。

取得正式授权的本地 SDK 后，按契约扫描 `Include/Lib/Doc`，保存可追溯索引；如发现 COM 候选，再从授权文件与目标系统注册信息验证类型库和接口，最后通过 x86 编译探针与运行测试确认 ABI 和 apartment 行为。公开安装指南和第三方解析代码不用于补猜签名。

## 厂商官方渠道补查（2026-11-30）

厂商官网的 [MapGIS Objects SDK 页面](https://www.mapgis.com/index.php?a=shows&catid=9&id=190)明确列出“软件试用”“技术资源”“问答社区”“联系我们”，并说明当前 Objects SDK 提供 C++、.NET、Java、Python 开发资源。官网 [总部与联系信息页](https://www.mapgis.com/index.php?a=lists&catid=41)列有 `zondywlxs@mapgis.com`、客服热线 `400 880 9970 转 8007`；Objects SDK 页面还列有深圳联系电话 `0755-26551638` 和热线 `400 880 9970`。这些是官网公开的咨询入口，可用于询问历史版本的 SDK 授权、客户资格、下载交付和技术支持。

官网没有公开说明 MapGIS 6.7 SDK 是否仍可购买/下载、是否仅供现有许可客户获取、如何认证客户账号，也没有把当前 Objects SDK 与 6.7 SDK 标为同一产品或兼容接口。因此无法仅靠公开网页确定合法获取路径；须由已有许可的客户账户查看其可用资源，或通过官网客服向厂商确认并取得版本、授权范围、x86 文件组成及支持条件的书面答复。未登录客户门户、未提交表单、未联系厂商或购买产品。

复核依据：只读打开上面的两条 `mapgis.com` 页面；另以 `site:mapgis.com "售后服务申请" MapGIS 客户服务 官方` 搜索官网客户服务入口。官网提供的是可联系渠道，不代表已确认 MapGIS 6.7 SDK 可获得。
