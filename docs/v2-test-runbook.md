# v2 测试跑法（basetemp 自动化）

全量测试直接用：`& $py -X utf8 -m pytest -q -p no:cacheprovider`（不需要再手工传 `--basetemp`，`tests/conftest.py` 会自动分配唯一目录 `temp/pytest-basetemp-<UTC时间戳>-<pid>`）。

- 如需指定目录，`--basetemp=<路径>` 仍然有效并被尊重（conftest 检测到显式参数会直接跳过）。
- 自动清理策略：每次运行保留最近 2 个 `temp/pytest-basetemp-*`，更旧的自动删除；被历史进程占用而无法删除的目录静默跳过，不中断测试。
- 为什么需要这样：历史测试 worker 占用旧 basetemp 会导致 pytest 启动阶段清理失败并抛 `PermissionError: [WinError 32]`，进而产生 fixture 假红；唯一 basetemp 从根上避开该冲突。
