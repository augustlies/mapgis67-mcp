"""Pytest 全局配置：为每次运行分配唯一 basetemp，根治历史锁残留导致的假红。"""
from __future__ import annotations

import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOT = ROOT / "temp"
PREFIX = "pytest-basetemp-"
KEEP_RECENT = 2


def _purge_stale(current: Path | None) -> list[str]:
    """删除除最近 KEEP_RECENT 个之外的历史 basetemp；被占用的目录静默跳过。"""
    if not TEMP_ROOT.is_dir():
        return []
    candidates = sorted(
        (p for p in TEMP_ROOT.glob(f"{PREFIX}*") if p.is_dir() and p.resolve() != current),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    removed: list[str] = []
    for stale in candidates[KEEP_RECENT:]:
        try:
            shutil.rmtree(stale)
            removed.append(stale.name)
        except OSError:
            # 被历史 worker 占用时跳过，不阻断本次会话
            pass
    return removed


def pytest_configure(config) -> None:
    if getattr(config.option, "basetemp", None):
        return  # 尊重调用方显式 --basetemp
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    unique = (TEMP_ROOT / f"{PREFIX}{stamp}-{os.getpid()}").resolve()
    TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    config.option.basetemp = str(unique)
    _purge_stale(unique)
