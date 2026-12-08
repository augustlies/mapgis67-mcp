# 模型调用规范（唯一入口）

**所有施工/核验派单一律走 `tools/dispatch.py`，不要自己拼命令、不要自己判断通道。**

## 用法

```powershell
Set-Location 'D:\AI Playground\mapgis67-mcp'
python tools/dispatch.py --dispatch temp\<派单>.md --task <任务名>
```

- 默认顺序：**pi（casa astra 6.2，`--thinking high`）→ codex（星驰 gpt-6.1-sol）**
- 用户点名通道时加 `--channel pi` 或 `--channel codex`，指定优先，脚本不会自作主张改
- 只看通道可用性（零模型消耗）：`python tools/dispatch.py --health`
- 只看会跑什么命令：`python tools/dispatch.py --dispatch ... --dry-run`

## 规则（用户拍板）

1. **用户说用哪个就用哪个。** 未指定时按默认顺序，先 pi/casa。
2. **平滑切换，不折腾。** 每个通道只跑一次；只有硬失败（不可用 / 退出码非 0）才换下一个，总尝试 ≤ 2。同一通道不重试。
3. **不重复探测。** 先做零成本健康检查（pi：查 magpie 代理端口 + `/v1/models` 里有没有 casa 模型；codex：查可执行文件 + 星驰 profile），不可用直接跳过，不浪费一轮调用。
4. **不许擅自换通道。** 用户指定的通道跑不通时，停下报 newgis，不要自己换另一家。
5. **必须回报。** 每次交付原样贴出脚本末尾的 `CHANNEL_USED=` 与 `ATTEMPTS=`。

## 已知坑（脚本已规避）

| 坑 | 处理 |
|---|---|
| pi 省略 `--thinking` 会掉到 low | 脚本写死 `--thinking high` |
| casa 按 User-Agent 拦截，PowerShell/urllib 默认 UA 被 403 | 健康检查显式带 `User-Agent: node` |
| codex 是 Windows 应用，PATH 里查不到 | 脚本按 `.codex\bin`、`.codex\.sandbox-bin`、`AppData\Local\OpenAI\Codex\bin\*`、`WindowsApps` 顺序探测取最新 |
| 星驰通道曾把源码里的中文吞成 `?` | 交付前检查中文字符数不为 0 |
| codex 沙箱下 numpy/pydantic DLL 加载失败 | 脚本用 `-s danger-full-access` |
