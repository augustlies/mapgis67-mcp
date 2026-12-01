# 用户授权 MapGIS 6.7 存档静态盘点（2026-11-30）

## 范围与授权边界

按用户授权，仅对 Titan 上的私有归档做静态读取。归档 SHA-256 为 `b67cc867350a26ec586f5b9cc9269eac0b9578a41e71d75a289dbb7eb9c70c35`，压缩文件 349,362,406 字节；ZIP 完整性检查通过，796 个条目、解压合计 440,389,230 字节。检查未发现路径逃逸、符号链接或加密条目。

用户授权的是研究该归档，不等于厂商授权证明，也不证明其中的 MapGIS 运行时或 SDK 可被复制、再分发或用于项目。未运行、注册或安装任何 EXE、DLL、OCX、MSI 或 DogServer。未把归档文件、SDK 文件或完整扫描索引复制到共享仓库。解压和扫描产物仅放在 Titan 的临时目录，任务结束后清理。

## 内容分类

归档只有 `mapgis67/` 主目录，包含 `program/`、`sample/`、`CLIB/`、`Slib/`、`Slib5000/`、`SuvSlib/` 等目录，没有名为 `Include/`、`Lib/`、`Doc/` 或 `SDK/` 的开发套件根目录。

- 头文件及接口描述：未发现 `.h`、`.hh`、`.hpp`、`.hxx`、`.inc`、`.idl`、`.tlb`、`.olb` 文件。没有可供扫描器追溯的 SDK 声明头文件。
- `.lib`：共 18 个，位于 `CLIB/`、`Slib/`、`Slib5000/`、`SuvSlib/`，名称包括 `Colorlib.lib`、`Fillgrph.lib`、`Pcolor.lib`、`Pltclib.lib`、`Subgraph.lib`、`Linesty.lib`。Linux `file` 将其识别为通用 data，`objdump -f` 对全部 18 个均报告 `file format not recognized`，且逐项检查均无 COFF archive magic `!<arch>\n`。这批文件不是可链接的 MSVC COFF 静态/导入库；也没有对应头文件。
- COM 候选 DLL：`AttCom.dll`、`MapGisBasCom1.dll`、`MapGisDspCom.dll`、`MapGisMapCom.dll`、`MapgisLayerCom.dll` 均为 PE32 x86。静态导出表包含 `DllGetClassObject`、`DllRegisterServer`、`DllUnregisterServer`、`DllCanUnloadNow`；PE 资源树含 `TYPELIB` 资源。文件中的静态字符串还可见 ProgID/CLSID/TypeLib 标记。它们是可研究的自注册 COM 组件线索，不证明系统已注册、可成功激活或获得使用许可。
- OCX：共 8 个，全部为 PE32 x86，静态导出表均包含 COM 类工厂/注册入口，资源树均含 `TYPELIB`。5 个重点组件的 type library 已从 PE 资源只读提取到临时目录，并以 Debian 官方仓库提供的 `winedump` 静态解析。`GisAttEdit.ocx`、`EditView.ocx`、`MapTree.ocx`、`AttStruEdit.ocx` 的可读 TypeInfo 名称与部分 IID/方法见下表。`Dtbl32.ocx` 的 TLB 为 SLTG 格式，解析器读出格式头和有限类型信息，未能确认内部接口完整内容。没有注册或加载 OCX。

### 嵌入式 TypeLib 解析记录

| 归档组件与临时提取的 TypeLib | 静态解析出的类型名与 IID/方法线索 | 归档 OCX SHA-256 | 提取后 TypeLib SHA-256 |
| --- | --- | --- | --- |
| `program/GisAttEdit.ocx` → `GisAttEdit-1-2052.tlb` | `IWorkArea` IID `{11257910-7e9c-4b29-8d35-4e2613c732c9}`；`IRecordSet` IID `{eeb4df46-a9a9-4435-a799-658778c058e2}`；`IRecord` IID `{a8055b36-78f3-45c5-bd17-cf333d67a76a}`；`IField_Head` IID `{6f7478aa-46f1-48c8-9eff-8e46de9b6e41}`。另有 `_DGisAttEdit`、`IField_ExtHead`、`IField` 等 TypeInfo 名称；方法名含 `Load`、`Save`、`SaveAs`、`Append`、`Remove`、`GetAreaFClass`、`SetAreaFClass`。 | `1c3b0d59e90001b9cf3d025650b27df124d74fd6b89496a9349c4bdb9eefd738` | `64561c090361132acd92f6de54026e83f5a7b39ff5629fb586650793fcfae979` |
| `program/EditView.ocx` → `EditView-1-2052.tlb` | TypeInfo 名称包括 `IMap`、`IMapLegend`、`IMapSurround`、`ILegendItem`。 | `55e1d4cdb4d0f164527a602eb2ae93ab6e46011aa48d6f3f3adcb717ed6bd29a` | `46325cb3bfc0c8a8f6a5a819100af1df29a5da94cf681cfbbdc650331929cb43` |
| `program/MapTree.ocx` → `MapTree-1-0.tlb` | `_MapTreeCtrl`，方法名含 `ReloadTree`、`SetMap`、`GetMap`。 | `a35b402cfa69a92c45528e5c3fd3d6b76ebb0192dd3969f4d51b7adb258f2061` | `5dc27b28d57ba098af4d1cfe65863539f95b415e18cb7cc481c1167f1f14ee9d` |
| `program/AttStruEdit.ocx` → `AttStruEdit-1-2052.tlb` | `_DAttStruEdit`，方法名含 `AttachArea`、`AttachStru`、`RefreshStru`。 | `c42e9beaf8e124df77860d70133068b11f3fce618c392ce75d92b3fd6973159b` | `9ad42823ae772fb139cd3f9d1ce9c06a416bdca002cd40aeced778284194747f` |
| `program/Dtbl32.ocx` → `Dtbl32-1-1033.tlb` | 解析器识别 SLTG 格式，未可靠恢复接口与方法清单。 | `5aef9ed257de0a5ecbd5c1397f3c34e42627ea82ddd0ef571185e5fa43a35f35` | `588039991925f9fd87d9bf92dc5bde6f4b55563d44d8cba52a4891fc183529e0` |

### `GisAttEdit` TypeLib 签名例证

归档 TypeLib 声明 `SYS_WIN32`。以下 `IWorkArea::Load/Save` 签名根据已提供的 `winedump` 静态解析摘录补录，绑定上表所列 TLB SHA-256；本轮未重新运行解析器。

| 方法 | 参数 | TypeLib 类型 | 原始 `paramflags` | 标志拆解 |
| --- | --- | --- | --- | --- |
| `IWorkArea::Load`、`IWorkArea::Save` | `fName`、`szDSN`、`szLOG`、`szPSW` | `BSTR` | `0x31` | `FIN` + `FOPT` + `FHASDEFAULT`，即输入、可选且有默认值标记 |
| `IWorkArea::Load`、`IWorkArea::Save` | `rtl` | `BOOL*` | `0x0A` | `FOUT` + `FRETVAL`，即输出/retval |

两方法的 TypeLib 返回类型均为 `HRESULT`。原始 flags 明确为四个 BSTR 参数 `paramflags=0x31`（input、optional/default-present），以及 `BOOL* rtl` 参数 `paramflags=0x0a`（out/retval）。四个 BSTR 参数带有可选和默认值存在标记，但具体默认值未在本次转录中复核，不据此填写参数默认值或断言调用方必须/无需传参。

这是对归档内 TypeLib 元数据的转录，源 TypeLib 为上表中 SHA-256 `64561c090361132acd92f6de54026e83f5a7b39ff5629fb586650793fcfae979` 的 `GisAttEdit-1-2052.tlb`。声明不证明对应 OCX 已注册、可激活、能成功读写或可在指定 STA 中工作，也不单独确定调用约定、二进制 ABI、结构布局或错误处理行为。

TypeLib 中提取到的 IIDs 是接口标识符，不是 coclass CLSID。对这些 OCX 的具体 CLSID/LIBID、完整 IID—类型映射及版本兼容关系，本报告未作完整确认；静态字符串中的 CLSID/ProgID 标记也不等同于系统已注册。所有方法名仅作为 TypeLib 文本元数据记录，不据此推定调用约定或实现行为。
- 帮助资料：`program/` 含 7 个 CHM 和 17 个 HLP。对 7 个 CHM 先检查内部路径，再只读抽取到 Titan 临时目录。抽取内容中 `MsiProc.chm` 的 `Main.htm` 同时命中“API”和“二次开发”，是找到的图像处理开发 API 帮助线索；其余 CHM 主要为产品功能帮助。HLP 未用 Windows Help Viewer 打开，未完成内容级 API 检索。没有发现独立的 SDK 文档目录。
- 安装/运行时：归档含 40 个 EXE、122 个 DLL、8 个 OCX，包含 `DogServer67.exe` 与 `Endsetup.exe`，未发现名为 `Setup67.exe` 的文件。6 个 `.msi` 均位于样本目录且 `file` 未识别为 Windows Installer 包。它们的用途和完整安装入口没有通过执行来验证。

## 扫描器与复现

已把本线 `scripts/scan_mapgis_sdk.py` 临时同步到 Titan，使用空 Include、归档根作为候选 Lib、`program/` 作为候选 Doc，标记为 `archive-unverified`，输出仅留在 Titan 临时目录。结果是 0 个头文件、0 条声明、140 个候选 DLL/`.lib` 文件哈希记录、0 条扫描器分类的文档引用。Titan 没有 `dumpbin.exe`，140 个候选二进制的符号扫描均为不可用，故此输出不是正式 `sdk_headers_index.json`，也不能代表已验证签名。另用 `file`、`objdump -p`、`objdump -x`、`strings` 与 `winedump dump <extracted.tlb>` 对 PE 资源和 TypeLib 做静态检查，没有加载 MapGIS DLL/OCX。

关键复现命令如下。扫描器与解压结果当时位于 Titan 的 `/tmp/mapgis67-audit-20261130/`，未写进仓库；核验结束后已清理该临时目录。归档本身仍保留在 Titan 的下载路径，最终 SHA-256 复核未变。

```sh
ssh titan 'sha256sum /tmp/mapgis67-download-20261130.zip'
ssh titan 'unzip -tq /tmp/mapgis67-download-20261130.zip'
mkdir -p /tmp/mapgis67-audit-20261130/empty-include
scp scripts/scan_mapgis_sdk.py titan:/tmp/mapgis67-audit-20261130/scan_mapgis_sdk.py
ssh titan 'python3 /tmp/mapgis67-audit-20261130/scan_mapgis_sdk.py --include /tmp/mapgis67-audit-20261130/empty-include --lib /tmp/mapgis67-audit-20261130/mapgis67 --doc /tmp/mapgis67-audit-20261130/mapgis67/program --sdk-version archive-unverified --output /tmp/mapgis67-audit-20261130/package-index.json'
ssh titan 'objdump -p /tmp/mapgis67-audit-20261130/mapgis67/program/MapGisMapCom.dll'
ssh titan 'objdump -x /tmp/mapgis67-audit-20261130/mapgis67/program/EditView.ocx'
ssh titan 'objdump -f /tmp/mapgis67-libs-20261130/Slib/Colorlib.lib'
ssh titan '/tmp/mapgis67-winedump-20261130/usr/lib/wine/winedump dump /tmp/mapgis67-typelib-20261130/GisAttEdit-1-2052.tlb'
```

临时 PE、OCX、TypeLib、`.lib`、`pefile` 与 `winedump` 目录均在本轮报告完成后清理，未留存扫描器索引或二进制副本。归档本身仍留在 Titan 下载路径，最后一次 SHA-256 与收到时一致。

## 判断与下一步

这份归档更像已安装程序的运行时与教学/演示数据备份，并带有若干自注册 COM DLL/OCX 及嵌入式 type library。它含有可静态研究的 COM 元数据线索和一页图像处理二次开发帮助，但缺少头文件、可确认的 COFF SDK 库与完整 SDK 文档，不能作为完整 MapGIS 6.7 SDK 发行包，也不能据此确认授权。

当前 COM 路线有 PE32 自注册入口、嵌入式 `TYPELIB` 资源及可读类型元数据作为静态研究证据。C++ `.lib` 路线在此归档中没有可确认的链接库/头文件证据。若归档中的 SDK 使用权得到持证客户账户或厂商确认，下一步应在授权范围内补全剩余 TypeLib 的静态解析，再于授权 Windows 环境验证注册/激活、线程模型与 STA 行为。方法元数据未验证调用约定，且所有 x86 ABI、结构布局、生命周期、错误处理及 `.wt/.wl/.wp` 读写仍未测试。
