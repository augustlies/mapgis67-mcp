# MapGIS 6.7 MCP 施工通道定稿

## 1. 文档定位

本文件是 MapGIS 6.7 MCP 项目的**施工通道定稿**：当前统一使用 codex CLI 的 `mapgis` profile，经新网关 `https://api666.zzzcoding.org/v1`、默认模型 `gpt-6-astra` 施工。本文件只描述通道与纪律，不涉及业务实现。以下实测记录来自已确认的通道实验；旧 pi/astra 线路与第一阶段 codex 网关记录作为历史保留，不再用于当前派单。

## 2. 定稿命令模板

```powershell
$codex = 'C:\Program Files\WindowsApps\OpenAI.Codex_26.1123.13983.0_x64__2p2nqsd0c76g0\app\resources\codex.exe'
$py    = 'C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe'
$repo  = 'D:\AI Playground\mapgis67-mcp'
$slot = & $py "$repo\temp\codex_slot.py" acquire --owner test
try {
    [System.IO.File]::ReadAllText("$repo\temp\dispatch-xxx.md", [System.Text.Encoding]::UTF8) |
      & $codex exec -p mapgis --skip-git-repo-check -C $repo `
          -s workspace-write --color never `
          --add-dir 'C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv' `
          --add-dir 'C:\Users\ASUS\AppData\Local\Python\pythoncore-3.14-64' `
          --add-dir 'C:\Users\ASUS\AppData\Local\mapgis67-mcp\python-3.14.10-x86' `
          --add-dir 'D:\GIS\mapgis67' `
          --add-dir 'C:\Users\ASUS\AppData\Local\Temp' `
          -o "$repo\temp\codex-xxx.out" - 2>&1 |
      Tee-Object -FilePath "$repo\temp\codex-xxx.log"
} finally {
    & $py "$repo\temp\codex_slot.py" release --slot $slot --owner test
}
```

`--owner` 按线替换：`bin` / `topo` / `test`。

## 3. 并发槽位（上限 2）

网关只允许 **2 并发**，3 条线同时派单会被拒绝。所有派单必须先通过 `temp/codex_slot.py` 获取槽位，再运行 codex。

| 子命令 | 用法与语义 |
|---|---|
| `acquire` | `& $py "$repo\temp\codex_slot.py" acquire --owner test`：阻塞直到拿到槽位（1 或 2），成功时**打印槽位号**，由 `$slot` 接收 |
| `release` | `& $py "$repo\temp\codex_slot.py" release --slot $slot --owner test`：释放指定槽位；**拒绝释放别人的槽位** |
| `status` | `& $py "$repo\temp\codex_slot.py" status`：查询槽位占用状态 |

- `acquire` 超时返回 **exit 2（`EXIT=2`）**，表示另两条线占满；必须**等待，不得绕过锁直接跑**。只有成功拿到槽位后才能执行模板中的 codex 命令。
- `--owner` 必须与线对应：`bin`（MapGIS二进制）/ `topo`（MapGIS空间拓扑）/ `test`（MapGIS测试发行）。获取与释放必须使用同一 owner。
- 锁超过 **45 分钟**才算泄漏并自动回收，长任务不会被误抢。
- 获取槽位后必须使用模板中的 **`try/finally`，在 `finally` 中 `release`**，不靠超时兜底。
- 已实测同时抢 3 个：只有 2 个拿到 slot1 / slot2，第 3 个正确返回 `ERROR: timeout ... EXIT=2`。

状态查询命令：

```powershell
& $py "$repo\temp\codex_slot.py" status
```

## 4. 每个参数的理由

| 要素 | 为什么必须这样 |
|---|---|
| `[System.IO.File]::ReadAllText(..., [Text.Encoding]::UTF8)` | **替代 `Get-Content -Raw`**。旧写法下派单中文进入模型时变成 mojibake；新写法经编码对照实验确认模型可原样复述「图列.WT / 凌河.MPJ / ERR_LOAD_NO_SIDE_EFFECT」 |
| `-p mapgis` | 专用 profile，默认模型 **`gpt-6-astra`**，`base_url https://api666.zzzcoding.org/v1`，`wire_api=responses`，`web_search=live` |
| `--skip-git-repo-check` | 必须带，否则在非 git 根或受限状态下拒绝执行 |
| `-C 'D:\AI Playground\mapgis67-mcp'` | 工作根目录锁死到唯一仓库 |
| `-s workspace-write` | 允许项目内写文件；该模式已配 `network_access=true`。**不放宽到 `danger-full-access`**（与「不动全局设置」冲突） |
| `--add-dir` × 5 | 必须包含模板中的 5 个目录；缺第 3 个（`python-3.14.10-x86`）会导致全量 pytest 多出 8 个 `PermissionError` |
| `-o 'temp\codex-xxx.out'` | 最后一条消息落盘，便于取证 |
| `Tee-Object -FilePath 'temp\codex-xxx.log'` | 全量日志，**缺日志成果无效** |
| 派单 md 编码 | **必须 UTF-8 无 BOM** |

当前 profile 已确认配置：`model_catalog_url=https://api666.zzzcoding.org/v1/models`，`review_model=gpt-6-astra`，`sandbox_workspace_write.network_access=true`。同网关可用模型为 `gpt-6-astra`、`gpt-6.2-sol`、`gpt-5.3-codex-spark`、`codex-auto-review`；默认模型实测 `exit=0`，正常返回。

**历史记录（已替换，不再作为当前操作依据）：** 第一阶段 `mapgis` profile 使用 `base_url https://api.xingchiapi.com/v1`、模型 `gpt-6.1-sol`、`wire_api=responses`。当时 `--add-dir` × 4；不加时沙箱内 python 报 `did not find executable ... ?????`，加上后实测 `PYOK 3.14.2`、exit=0。后续确认必须补入 `python-3.14.10-x86`，当前以第 2 章的 5 个目录为准。

该时期的四目录命令模板仅作历史归档，当前不执行：

```powershell
$codex = 'C:\Program Files\WindowsApps\OpenAI.Codex_26.1123.13983.0_x64__2p2nqsd0c76g0\app\resources\codex.exe'
[System.IO.File]::ReadAllText('temp\dispatch-xxx.md', [System.Text.Encoding]::UTF8) |
  & $codex exec -p mapgis --skip-git-repo-check -C 'D:\AI Playground\mapgis67-mcp' `
      -s workspace-write --color never `
      --add-dir 'C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv' `
      --add-dir 'C:\Users\ASUS\AppData\Local\Python\pythoncore-3.14-64' `
      --add-dir 'D:\GIS\mapgis67' `
      --add-dir 'C:\Users\ASUS\AppData\Local\Temp' `
      -o 'temp\codex-xxx.out' - 2>&1 |
  Tee-Object -FilePath 'temp\codex-xxx.log'
```

## 5. 显式禁止项

- **禁止修改 `-p mapgis` profile 与 `C:\Users\ASUS\.codex\mapgis.config.toml`**。
- **禁止修改 `C:\Users\ASUS\.codex\config.toml`**（用户日常 Codex 配置，含插件/MCP/项目信任，覆盖会破坏其其他体验）。
- 派单内容走 **stdin**（`... | & $codex ... -`），不用 pi 的 `@file` 语法。

## 6. 已知噪音清单（仅登记，不处理）

**换到新网关后，旧网关的三条噪音（Notion/Figma/GitHub 的 MCP 认证失败、9 条 unrecognized config、`gpt-6.1-sol` 元数据缺失）是否仍存在尚未复测；本轮不擅自断言其一仍存在，只登记为「历史噪音，待复测」。**

| 历史噪音，待复测 | 旧网关时期的实际影响 |
|---|---|
| 启动时 3 条 MCP 认证失败（Notion / Figma / GitHub） | 无害，来自基础 config 中已启用但未登录的 MCP |
| 9 条 `unrecognized config` 警告（`disable_response_storage`、`experimental`、`features.parallel` 等） | 无害，基础 config 旧字段 |
| `warning: Model metadata for gpt-6.1-sol not found. Defaulting to fallback metadata` | 无害，该网关不提供模型元数据，实测不影响对话与工具调用 |

**以上三项不得尝试修复。**

## 7. 实测记录

前四行是第一阶段 codex 通道的历史实测，保留供追溯；当前网关及并发、沙箱结论见后四行。

| 项目 | 结果 |
|---|---|
| CLI 版本 | `codex-cli 0.173.0-alpha.4.1` |
| 连通性 | 读对话 → `exit=0`，输出 `OK`；`/v1/models` 返回 HTTP 200，可用模型 `gpt-6.1-sol` |
| 写权限 | 在 `temp/` 下创建探针文件写入内容 → `exit=0`，文件真实生成且内容正确 |
| 无副作用 | 测试文件已清理 |
| 新网关 | `api666.zzzcoding.org`，默认模型 `gpt-6-astra`，实测 `exit=0` |
| 并发上限 | 同时抢 3 个仅 2 个获得，第 3 个 `EXIT=2`，上限生效 |
| `--add-dir` 数量 | 5 个（含 `python-3.14.10-x86`）时全量 pytest 不再因锁文件缺权报错 |
| pytest basetemp | 默认 basetemp 被沙箱拦导致 `74 errors`；改 `--basetemp=temp/pytest-basetemp` 后正常 |

## 8. 纪律

- 派单 md + `temp/codex-*.log` 齐全，缺日志成果无效。
- 严禁改原始样本、严禁注册 COM/OCX、严禁改注册表与系统环境变量、严禁运行 `MapEnv.exe`。
- 真机探针严禁 `ensure_dogserver(launch=True)`；收尾必须核对无残留 `DogServer67`。
- 禁止自造静态门禁，以 pytest 与真机实跑为准。
- 状态词只允许 `success` / `failed` / `unsupported`。

## 9. 已知陷阱

### 9.1 `apply_patch` 在 `.bat` 包装调用下失效，直接调用 `codex.exe` 可用

本机实测（2026-12-05）：codex 的 `apply_patch` 两次报同一错误——
`Invalid patch: The last line of the patch must be '*** End Patch'`
原因是 `apply_patch.bat` 包装层把 PowerShell here-string 拆坏，补丁尾标记丢失。

同轮 fallback 也失败：`mcp: magpie/filesystem__write_file` 被拒，错误为
`MCP tool call requires approval, but approval policy is never`。

最终唯一可行写法是显式 UTF-8 写盘：

```powershell
[System.IO.File]::WriteAllText($p, $text, [System.Text.UTF8Encoding]::new($false))
```

**结论：经 codex 改代码或写文件时，不能采信它自报"已写入/已修改"。必须由派单方独立读盘验证：按路径读回，量 bytes、lines、BOM、sha256 与关键行原文。**

**订正（2026-12-05 晚些时候实测）：** 上述"失效"只发生在经 `apply_patch.bat` 包装调用时，**不是 `apply_patch` 功能本身不可用**。绕过 `.bat`、直接调用本体即可成功：

```python
import subprocess
result = subprocess.run([
    r'C:\Program Files\WindowsApps\OpenAI.Codex_26.1123.13983.0_x64__2p2nqsd0c76g0\app\resources\codex.exe',
    '--codex-run-as-apply-patch',
    patch_text,          # 结构化补丁文本，最后一行必须是 *** End Patch
], capture_output=True, text=True)
```
实测返回 `Success. Updated the following files: M <路径>`，补丁正常应用。

根因：`apply_patch.bat` 里是 `... %*` 转发，PowerShell here-string 的换行与结尾在 shell 层被改写，导致补丁尾标记 `*** End Patch` 丢失；`codex.exe` 本体并不拒绝该补丁。

**因此修正后的用法建议：**
1. 优先用 `[System.IO.File]::WriteAllText(..., UTF8Encoding::new($false))` 或 Python `Path.write_text(..., encoding='utf-8')` —— 最简单、无编码风险。
2. 需要结构化补丁时，**不要**直接敲 `apply_patch`（会走坏掉的 `.bat`），改用上面的 `subprocess` 直调写法。
3. 无论走哪条路径，第 9.3 节的落盘后独立复测**仍然强制**——工具报 Success 不等于内容正确。

### 9.2 自报数字不可信

同一轮实测：codex 回报"已写入 5907 字节、70 行"，派单方当场独立复测一致；
但该文件在 12 分钟后被另一份派单整体替换为 3849 字节、67 行，导致早期数字失效。

教训有两条：
1. 会话里报的 bytes / lines / 校验值一律不采信，必须用独立命令实测。
2. 单次测量只是**那一刻**的事实。回报必须带 **sha256 + 测量时间 + 文件 mtime**，使他人后续复测时能判断"是被改写了"还是"当初就报错了"。只报 bytes 而不报 sha256，无法区分这两种情况。

### 9.3 派单模板硬要求：施工方必须附落盘后独立复测

任何经 codex 施工的派单，回报中**必须**包含下列命令的原始输出，缺一项即视为未交付：

```powershell
$p = '<被改动的文件绝对路径>'
$b = [System.IO.File]::ReadAllBytes($p)
$t = [System.IO.File]::ReadAllText($p, [System.Text.Encoding]::UTF8)
Write-Output ("path={0}" -f $p)
Write-Output ("bytes={0}" -f $b.Length)
Write-Output ("lines={0}" -f ($t -split "`n").Count)
Write-Output ("BOM={0}" -f (($b[0] -eq 0xEF) -and ($b[1] -eq 0xBB) -and ($b[2] -eq 0xBF)))
Write-Output ("sha256={0}" -f (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash)
Write-Output ("mtime={0}" -f (Get-Item -LiteralPath $p).LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss'))
```

禁止只写"已写入""已完成""diff 见上文"。没有上面这段原始输出的交付，一律按未完成处理，派单方应重派而不是采信。

### 9.4 默认 basetemp 会被沙箱拦

**现象：** 全量 pytest 使用默认 basetemp 时，实测出现 `74 errors`，全部为 `PermissionError`。

**根因：** 默认 basetemp 落在 `%TEMP%\pytest-of-*`，会被沙箱拦截。

**解法：** pytest 必须加 `--basetemp=temp/pytest-basetemp`，将临时目录放到仓库 `temp/` 下；改用该参数后实测正常。该参数不能代替第 2 章的 5 个 `--add-dir`，两项都必须满足。

### 9.5 三层 shell 引号嵌套

**现象：** 直接跨 shell 传多条命令时反复失败，实测报错原文包括：

```text
Invalid patch: The last line of the patch must be '*** End Patch'
The command line is too long
bash 不是可识别的 cmdlet
```

**根因：** 在 PowerShell → bash → cmd 三层里直接传命令串，引号嵌套及命令转发反复失败。

**解法：** 多条命令必须先写纯 ASCII 的 `.sh` 文件，再 `bash <脚本>` 执行。脚本中需要中文字符串时使用 Python Unicode 转义，使 `.sh` 文件本身保持纯 ASCII。

## 10. 网关切换历史（归档，不删）

下表的早期与第一阶段记录均为历史，当前已不用于派单；当前生效的是新网关及第 2 章带并发槽位的命令模板。

| 时期 | 网关 base_url | 模型 | 状态 |
|---|---|---|---|
| 早期（pi/astra 时代） | — | `api-linuxdo/gpt-6.2-astra`（pi `--provider magpie`） | 已停用 |
| 第一阶段 codex | `https://api.xingchiapi.com/v1` | `gpt-6.1-sol` | 历史，已替换 |
| 当前 | `https://api666.zzzcoding.org/v1` | `gpt-6-astra`（默认） | 生效中 |

`gpt-6.1-sol` 时期的命令模板、`--add-dir` 四个版本、噪音清单，均作为历史保留在本文档上文对应章节的叙述中，不再作为当前操作依据。
