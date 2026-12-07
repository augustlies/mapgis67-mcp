import os
from pathlib import Path
import runpy
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP = ROOT / "tests" / "native_no_launch"


@pytest.mark.parametrize("denied", [False, True])
def test_native_fixture_skips_without_observed_service(monkeypatch, request, denied):
    from mapgis_mcp import native_preflight, worker_runtime

    monkeypatch.setattr(native_preflight, "check_readiness", lambda: dict(allowed=True))

    def observe(*, strict=False):
        assert strict is True
        if denied:
            raise RuntimeError("ERR_DOGSERVER_PROBE_DENIED")
        return []

    monkeypatch.setattr(worker_runtime, "_dog_processes", observe)
    with pytest.raises(pytest.skip.Exception, match="External DogServer67"):
        request.getfixturevalue("native_without_service_launch")


@pytest.mark.parametrize("fixture_name", ["native_without_service_launch", "native_bridge_service"])
def test_native_fixture_skips_process_without_evidence(monkeypatch, request, fixture_name):
    from mapgis_mcp import native_preflight

    monkeypatch.setattr(native_preflight, "process_status", lambda: dict(
        status="enumerated", process_name="DogServer67", enumeration_succeeded=True,
        process_seen=True, pids=[123]))
    monkeypatch.delenv(native_preflight.READINESS_EVIDENCE_ENV, raising=False)
    with pytest.raises(pytest.skip.Exception, match="independent readiness evidence"):
        request.getfixturevalue(fixture_name)


@pytest.mark.parametrize("pids", [[], [123]])
def test_bootstrap_never_starts_service(monkeypatch, tmp_path, pids):
    from mapgis_mcp import worker_runtime

    (tmp_path / "DogServer67.exe").touch()
    monkeypatch.setattr(worker_runtime, "_dog_processes", lambda: pids)
    monkeypatch.setenv("MAPGIS_TEST_NO_SERVICE_LAUNCH", "1")
    with monkeypatch.context() as scoped:
        scoped.setattr(worker_runtime, "ensure_dogserver", worker_runtime.ensure_dogserver)
        scoped.setattr(subprocess, "Popen", subprocess.Popen)
        runpy.run_path(str(BOOTSTRAP / "sitecustomize.py"))
        if pids:
            result = worker_runtime.ensure_dogserver(tmp_path)
            assert result["pid"] == 123
            assert result["started"] is False
        else:
            with pytest.raises(RuntimeError, match="ERR_DOGSERVER_NOT_RUNNING"):
                worker_runtime.ensure_dogserver(tmp_path)
        with pytest.raises(RuntimeError, match="externally started"):
            subprocess.Popen([str(tmp_path / "DogServer67.exe")])


def test_child_and_grandchild_inherit_no_launch_bootstrap():
    env = dict(os.environ)
    env["MAPGIS_TEST_NO_SERVICE_LAUNCH"] = "1"
    env["PYTHONPATH"] = os.pathsep.join((str(BOOTSTRAP), str(ROOT / "src")))
    leaf = "from mapgis_mcp import worker_runtime; print(worker_runtime.ensure_dogserver.__module__)"
    child = (
        "import subprocess, sys; from mapgis_mcp import worker_runtime; "
        "print(worker_runtime.ensure_dogserver.__module__, flush=True); "
        f"subprocess.run([sys.executable, '-B', '-c', {leaf!r}], check=True)"
    )
    result = subprocess.run([sys.executable, "-B", "-c", child], env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["sitecustomize", "sitecustomize"]


@pytest.mark.parametrize("name", ["bin_struct_probe.py", "bin_topology_probe_r9.py", "r37_probe.py"])
def test_deprecated_probe_exits_before_loading_dll(monkeypatch, name):
    import ctypes

    def reject_dll(*args, **kwargs):
        pytest.fail("Deprecated probe attempted to load a DLL")

    monkeypatch.setattr(ctypes, "WinDLL", reject_dll, raising=False)
    with pytest.raises(SystemExit, match="DEPRECATED:.*dogserver_preflight"):
        runpy.run_path(str(ROOT / "temp" / name), run_name="__main__")
