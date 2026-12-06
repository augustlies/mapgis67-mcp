from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from mapgis_mcp import bridge_client, server
from mapgis_mcp.errors import MapGISError
from mapgis_mcp.worker_host import WorkerError, WorkerHost, windows_session_context

ROOT = Path(__file__).parents[1]
SAMPLE = ROOT / "sdk" / "samples" / "00_图列.WL"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module", autouse=True)
def preserve_original_sample_hash():
    before = _sha256(SAMPLE)
    yield before
    assert _sha256(SAMPLE) == before


@pytest.mark.asyncio
async def test_hybrid_routes_readonly_to_local_and_preserves_sample_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = _sha256(SAMPLE)
    wl_copy = tmp_path / "00_图列.WL"
    shutil.copy2(SAMPLE, wl_copy)
    monkeypatch.setenv("MAPGIS_BACKEND", "hybrid")
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))

    async def forbidden_bridge(*args, **kwargs):
        pytest.fail("hybrid readonly should not call bridge")

    monkeypatch.setattr(server, "call_bridge", forbidden_bridge)
    info = await server.mapgis_inspect_layer(str(wl_copy), backend="auto")
    # Direct Python calls must supply concrete values for MCP Field defaults.
    query = await server.mapgis_query_features(str(wl_copy), limit=2, bbox=None, offset=0)
    for result in (info, query):
        assert result.simulated is False
        assert result.status == "succeeded"
    assert info.data.logical_feature_count == 92
    assert query.data.total_matched == 92
    assert len(query.data.features) == 2
    assert _sha256(SAMPLE) == before
    assert _sha256(wl_copy) == before


@pytest.mark.asyncio
async def test_hybrid_routes_sdk_and_dongle_diagnose_to_bridge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    wl_copy = tmp_path / "00_图列.WL"
    shutil.copy2(SAMPLE, wl_copy)
    monkeypatch.setenv("MAPGIS_BACKEND", "hybrid")
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    calls = []

    async def fake_bridge(method, params, artifacts):
        calls.append((method, dict(params)))
        if method == "mapgis.diagnose":
            return {
                "simulated": False, "status": "succeeded", "backend": "sdk",
                "worker_pid": 1234, "session_id": 1,
                "data": {"licence_service": "ok", "dongle_available": True},
            }
        assert method == "mapgis.inspect_layer"
        return {
            "simulated": False, "status": "succeeded", "backend": "sdk",
            "data": {"file_type": "line", "logical_feature_count": 92, "backend": "sdk"},
        }

    monkeypatch.setattr(server, "call_bridge", fake_bridge)
    ctx = SimpleNamespace(protocol_version="2025-11-25")
    diagnose = await server.mapgis_diagnose(ctx, check_dongle=True)
    info = await server.mapgis_inspect_layer(str(wl_copy), backend="sdk")
    assert calls == [
        ("mapgis.diagnose", {"check_dongle": True}),
        ("mapgis.inspect_layer", {"path": str(wl_copy.resolve()), "backend": "sdk"}),
    ]
    for result in (diagnose, info):
        assert result.simulated is False
        assert result.status == "succeeded"
        assert result.backend == "sdk"
    assert diagnose.data.dongle_available is True
    assert diagnose.worker_pid == 1234
    assert diagnose.session_id == 1
    assert info.data.logical_feature_count == 92

    local_diagnose = await server.mapgis_diagnose(ctx, check_dongle=False)
    assert len(calls) == 2
    assert local_diagnose.status == "succeeded"
    assert local_diagnose.simulated is False
    assert local_diagnose.backend == "pymapgis"


@pytest.mark.asyncio
async def test_invalid_backend_mode_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAPGIS_BACKEND", "invalid_mode")
    result = await server.mapgis_diagnose(SimpleNamespace(protocol_version="2025-11-25"))
    assert result.status == "failed"
    assert result.error.code == "ERR_INVALID_ARGUMENT"


def test_p0_worker_host_blocks_modal_dialog_without_hanging(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []

    def fake_popen(*args, **kwargs):
        calls.append((args, kwargs))
        pytest.fail("modal dialog must be blocked before spawning a worker")

    # Also prevent any accidental use of the real process constructor.
    monkeypatch.setattr("mapgis_mcp.worker_host.subprocess.Popen", fake_popen)
    with pytest.raises(WorkerError, match="modal dialog detected by watchdog"):
        WorkerHost(
            ["fake-worker.exe"],
            parent_context=lambda: {
                "session_id": 1, "active_console_session_id": 1,
                "session_state": "Active", "winstation": "Console",
            },
            dialog_detector=lambda: True,
            popen=fake_popen,
        )
    assert calls == []


@pytest.mark.asyncio
async def test_p0_bridge_client_surfaces_modal_dialog_error_over_tcp() -> None:
    async def handle(reader, writer):
        try:
            request = json.loads(await asyncio.wait_for(reader.readline(), timeout=2))
            response = {
                "jsonrpc": "2.0", "id": request["id"],
                "error": {
                    "code": -32022, "message": "A modal dialog is blocking the Worker",
                    "data": {"code": "ERR_MODAL_DIALOG_BLOCKED"},
                },
            }
            writer.write(json.dumps(response).encode("utf-8") + b"\n")
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    host = await asyncio.start_server(handle, "127.0.0.1", 0)
    async with host:
        port = host.sockets[0].getsockname()[1]
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("MAPGIS_BRIDGE_HOST", "127.0.0.1")
            patch.setenv("MAPGIS_BRIDGE_PORT", str(port))
            patch.setenv("MAPGIS_BRIDGE_TOKEN", "p0-loopback-test-token")
            with pytest.raises(MapGISError) as exc:
                await asyncio.wait_for(
                    bridge_client.call_bridge("mapgis.diagnose", {"check_dongle": True}),
                    timeout=3,
                )
            assert exc.value.code == "ERR_MODAL_DIALOG_BLOCKED"


def test_p0_real_local_mapgis_dll_probe_when_present() -> None:
    candidates = (
        Path(r"D:\GIS\mapgis67\program\bas60.dll"),
        Path(r"D:\AI Playground\GIS\mapgis67\program\bas60.dll"),
        Path(r"D:\GIS\mapgis67\bas60.dll"),
        Path(r"D:\AI Playground\GIS\mapgis67\bas60.dll"),
    )
    dll = next((path for path in candidates if path.is_file()), None)
    if dll is None:
        assert sys.maxsize > 2**32
        return

    # Inspect the PE header only; never load the x86 DLL into this process.
    try:
        import pefile
    except ImportError:
        with dll.open("rb") as stream:
            assert stream.read(2) == b"MZ"
            stream.seek(0x3C)
            pe_offset = struct.unpack("<I", stream.read(4))[0]
            stream.seek(pe_offset)
            assert stream.read(4) == b"PE\x00\x00"
            machine = struct.unpack("<H", stream.read(2))[0]
    else:
        pe = pefile.PE(str(dll), fast_load=True)
        try:
            machine = pe.FILE_HEADER.Machine
        finally:
            pe.close()
    assert machine == 0x014C
    assert windows_session_context()["session_id"] > 0
