"""Pytest 全局配置：为每次运行分配唯一 basetemp，根治历史锁残留导致的假红。"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOT = ROOT / "temp"


@pytest.fixture
def native_bridge_service(monkeypatch):
    from mapgis_mcp.native_preflight import check_readiness

    gate = check_readiness()
    if not gate.get("allowed"):
        pytest.skip(
            "External DogServer67 and independent "
            f"readiness evidence; gate code={gate.get('code')}"
        )
    monkeypatch.setenv("MAPGIS_DOGSERVER_EXTERNAL", "1")


@pytest.fixture(autouse=True)
def forbid_test_dogserver_launch(monkeypatch):
    original_popen = subprocess.Popen

    def guarded_popen(args, *positional, **kwargs):
        command = args if isinstance(args, (str, bytes)) else args[0]
        if "dogserver67" in str(command).casefold():
            pytest.fail("Tests must use an externally started DogServer67")
        return original_popen(args, *positional, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", guarded_popen)


def external_dogserver_pids():
    """Observe an externally started DogServer67 without ever launching one.

    Returns ``(pids, reason)``; ``pids`` is ``None`` when observation itself is
    unavailable, an empty list when the service is simply not running.
    """
    from mapgis_mcp import worker_runtime

    try:
        return list(worker_runtime._dog_processes(strict=True)), ""
    except Exception as exc:  # probe denied / unavailable: never fall back to launching
        return None, f"external DogServer67 observation unavailable: {exc}"


@pytest.fixture
def require_external_dogserver(native_bridge_service):
    """Skip instead of failing when no externally started DogServer67 is present."""
    pids, reason = external_dogserver_pids()
    if pids is None:
        pytest.skip(reason)
    if not pids:
        pytest.skip("External DogServer67 is not running; tests never start it")
    return pids


@pytest.fixture
def native_without_service_launch(monkeypatch):
    from mapgis_mcp import native_preflight, worker_runtime

    gate = native_preflight.check_readiness()
    if not gate.get("allowed"):
        pytest.skip(
            "External DogServer67 and independent "
            f"readiness evidence; gate code={gate.get('code')}"
        )

    try:
        pids = worker_runtime._dog_processes(strict=True)
    except RuntimeError as exc:
        pytest.skip(f"External DogServer67 process observation unavailable: {exc}")
    if not pids:
        pytest.skip("External DogServer67 is not running; tests never start it")
    bootstrap = str(ROOT / "tests" / "native_no_launch")
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(
        part for part in (bootstrap, str(ROOT / "src"), os.environ.get("PYTHONPATH", "")) if part
    ))
    monkeypatch.setenv("MAPGIS_TEST_NO_SERVICE_LAUNCH", "1")
    monkeypatch.setenv("MAPGIS_DOGSERVER_EXTERNAL", "1")
    original_ensure = worker_runtime.ensure_dogserver

    def external_only(root=None, *, launch=False, timeout=5.0):
        result = original_ensure(root, launch=False, timeout=timeout)
        if not result["running"]:
            raise RuntimeError("ERR_DOGSERVER_NOT_RUNNING")
        return result

    monkeypatch.setattr(worker_runtime, "ensure_dogserver", external_only)


def pytest_configure(config) -> None:
    if getattr(config.option, "basetemp", None):
        return  # 尊重调用方显式 --basetemp
    unique = (TEMP_ROOT / f"pt-{uuid4().hex[:12]}").resolve()
    TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    config.option.basetemp = str(unique)
