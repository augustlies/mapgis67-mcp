from __future__ import annotations

import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path

import pytest

from mapgis_mcp.worker_host import NativeWorkerClient, WorkerError, prepare_nonx_x86_python, win32_dialog_watchdog
from mapgis_mcp.worker_runtime import detect_modal_dialogs, native_open_workspace, probe_mapgis_dlls


def test_native_worker_watchdog_blocks_modal_dialog():
    import subprocess
    from unittest.mock import patch

    class FakeProcess:
        def __init__(self, *args, **kwargs): self.stdout = None
        def poll(self): return 0
        def terminate(self): pass
        def wait(self, timeout=None): pass

    with patch("mapgis_mcp.worker_host.subprocess.Popen", return_value=FakeProcess()):
        with pytest.raises(WorkerError, match="ERR_MODAL_DIALOG_BLOCKED"):
            NativeWorkerClient(["fake"], dialog_detector=lambda: True)


def test_dialog_watchdog_returns_boolean_and_runtime_list():
    assert isinstance(win32_dialog_watchdog(), bool)
    assert isinstance(detect_modal_dialogs(), list)


def test_probe_rejects_64_bit_process():
    if struct.calcsize("P") * 8 == 32:
        pytest.skip("only applies to 64-bit controller")
    with pytest.raises(RuntimeError, match="requires 32-bit x86 process"):
        probe_mapgis_dlls()


@pytest.mark.skipif(sys.platform != "win32", reason="requires Windows MapGIS installation")
def test_native_open_workspace_on_sample_copy(tmp_path, native_without_service_launch):
    if sys.platform != "win32":
        pytest.skip("requires Windows MapGIS installation")
    if struct.calcsize("P") * 8 != 32:
        pytest.skip("native_open_workspace requires x86 Python")
    sample_dir = Path(__file__).parents[1] / "sdk" / "samples"
    samples = sorted([*sample_dir.glob("*.wp"), *sample_dir.glob("*.wl")])
    if not samples:
        pytest.skip("no .wp or .wl sample available")
    original = samples[0]
    digest_before = hashlib.sha256(original.read_bytes()).hexdigest()
    workspace_copy = tmp_path / original.name
    shutil.copy2(original, workspace_copy)
    program = Path(r"D:\GIS\mapgis67\Program")
    result = native_open_workspace(program, str(workspace_copy))
    assert hashlib.sha256(original.read_bytes()).hexdigest() == digest_before
    assert detect_modal_dialogs() == []
    if result.get("opened") is False and result.get("reason") == "signature_unverified":
        pytest.skip("bOpenArea signature is not verified; native call was not made")
    assert result["opened"] is True
    assert result["handle"] > 0
    assert Path(result["workspace"]).resolve().parent == tmp_path.resolve()


@pytest.mark.skipif(sys.platform != "win32", reason="requires Windows MapGIS installation")
def test_real_x86_native_worker_probe(native_without_service_launch):
    python = Path(r"C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv-x86\Scripts\python.exe")
    if not python.is_file(): pytest.skip("x86 Python unavailable")
    src = Path(__file__).parents[1] / "src"
    nonx_python, env = prepare_nonx_x86_python(python)
    code = f"import sys;sys.path.insert(0,{str(src)!r});from mapgis_mcp.worker_runtime import main;sys.argv=['worker_runtime','--mode','mapgis_v2'];main()"
    client = NativeWorkerClient([str(nonx_python), "-B", "-c", code], env=env)
    try:
        assert client.ready["bits"] == 32
        assert client.ready["apartment"]["type"] in {"STA", "MAINSTA"}
        assert client.ready["session_id"] > 0
        result = client.call("probe_native", {"ensure_dog": True})
        print("PROBE_RESULT=" + json.dumps(result, ensure_ascii=False, default=str))
        assert result["bits"] == 32
        assert result["rt_loadenv_patch"]["patched"] is True
        assert result["slib_dir_after_dll_load"] == result["slib_dir"]
        assert "vbW60Area.dll" in result["dlls"]
        assert result["dlls"]["vbW60Area.dll"]["loaded"] is True
        assert result["dialogs_detected"] == []
    finally:
        client.close()
