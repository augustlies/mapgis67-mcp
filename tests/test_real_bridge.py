from __future__ import annotations

import asyncio
import json
import os
import socket
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from mapgis_mcp.bridge_client import call_bridge
from mapgis_mcp.errors import MapGISError
from mapgis_mcp.real_bridge import RealBridge, serve

ROOT = Path(__file__).parents[1]


@pytest.mark.asyncio
async def test_real_bridge_dispatch_auth_hash_and_jobs(tmp_path: Path) -> None:
    bridge = RealBridge("runtime-token")
    source = tmp_path / "input.wt"
    source.write_bytes(b"real-bridge-test")

    bad = await bridge.handle({"jsonrpc": "2.0", "id": 1, "method": "mapgis.diagnose",
                               "params": {}, "auth": {"token": "wrong"}, "artifacts": []})
    assert bad["error"]["data"]["code"] == "ERR_AUTHENTICATION_FAILED"
    for missing_auth in (
        {"jsonrpc": "2.0", "id": 10, "method": "mapgis.diagnose", "params": {}, "artifacts": []},
        {"jsonrpc": "2.0", "id": 11, "method": "mapgis.diagnose", "params": {}, "auth": None},
    ):
        unauthenticated = await bridge.handle(missing_auth)
        assert unauthenticated["error"]["data"]["code"] == "ERR_AUTHENTICATION_FAILED"

    bad_hash = await bridge.handle({"jsonrpc": "2.0", "id": 2, "method": "mapgis.inspect_layer",
                                    "params": {}, "auth": {"token": "runtime-token"},
                                    "artifacts": [{"path": str(source), "sha256": "0" * 64}]})
    assert bad_hash["error"]["data"]["code"] == "ERR_HASH_MISMATCH"

    started = await bridge.handle({"jsonrpc": "2.0", "id": 3, "method": "mapgis.topology_build_regions",
                                   "params": {"input_wl_path": str(source), "output_wp_path": str(tmp_path / "out.wp")},
                                   "auth": {"token": "runtime-token"}, "artifacts": []})
    job_id = started["result"]["data"]["job_id"]
    request = {"jsonrpc": "2.0", "id": 4, "method": "mapgis.get_job_status",
               "params": {"job_id": job_id}, "auth": {"token": "runtime-token"}, "artifacts": []}
    first = await bridge.handle(request)
    second = await bridge.handle(dict(request, id=5))
    assert first["result"]["data"]["status"] == "pending"
    assert second["result"]["data"]["status"] == "succeeded"

    unknown = await bridge.handle({"jsonrpc": "2.0", "id": 6, "method": "mapgis.nope",
                                   "params": {}, "auth": {"token": "runtime-token"}, "artifacts": []})
    assert unknown["error"]["data"]["code"] == "ERR_INVALID_ARGUMENT"


@pytest.mark.asyncio
async def test_real_bridge_rejects_non_object_request_and_auth() -> None:
    bridge = RealBridge("runtime-token")
    for malformed in ([], None, "request"):
        response = await bridge.handle(malformed)
        assert response["id"] is None
        assert response["error"]["data"]["code"] == "ERR_INVALID_ARGUMENT"

    for malformed_auth in ([], "token", 7, False):
        request = {"jsonrpc": "2.0", "id": 7, "method": "mapgis.diagnose",
                   "params": {}, "auth": malformed_auth, "artifacts": []}
        response = await bridge.handle(request)
        assert response["id"] == 7
        assert response["error"]["data"]["code"] == "ERR_INVALID_ARGUMENT"


@pytest.mark.asyncio
async def test_tcp_malformed_json_root_does_not_break_connection() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    ready = asyncio.Event()
    server_task = asyncio.create_task(serve("127.0.0.1", port, "integration-token", ready))
    await asyncio.wait_for(ready.wait(), timeout=3)
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"[]\n")
        await writer.drain()
        malformed = json.loads(await asyncio.wait_for(reader.readline(), timeout=3))
        assert malformed["id"] is None
        assert malformed["error"]["data"]["code"] == "ERR_INVALID_ARGUMENT"

        valid = {"jsonrpc": "2.0", "id": 8, "method": "mapgis.diagnose",
                 "params": {}, "auth": {"token": "integration-token"}, "artifacts": []}
        writer.write(json.dumps(valid).encode("utf-8") + b"\n")
        await writer.drain()
        succeeded = json.loads(await asyncio.wait_for(reader.readline(), timeout=3))
        assert succeeded["id"] == 8
        assert succeeded["result"]["simulated"] is True
        writer.close()
        await writer.wait_closed()
    finally:
        server_task.cancel()
        try:
            await server_task
        except asyncio.CancelledError:
            pass


@pytest.mark.asyncio
async def test_server_preserves_bridge_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    """A bridge that identifies a real backend must not be relabelled simulated."""
    from mapgis_mcp import server as server_module

    async def fake_call(method: str, params: dict, artifacts: list) -> dict:
        return {"simulated": False, "status": "succeeded", "backend": "sdk",
                "session_id": 1, "worker_pid": 4242,
                "data": {"mcp_version": "2026-07-28", "licence_service": "ok"}}

    monkeypatch.setenv("MAPGIS_BACKEND", "bridge")
    monkeypatch.setattr(server_module, "call_bridge", fake_call)
    ctx = SimpleNamespace(protocol_version="2025-11-25")
    result = await server_module.mapgis_diagnose(ctx, check_dongle=False)
    assert result.simulated is False
    assert result.backend == "sdk"
    assert result.session_id == 1
    assert result.worker_pid == 4242
    # A bridge-supplied mcp_version is replaced by the session's negotiated version.
    assert result.data.mcp_version == "2025-11-25"


@pytest.mark.asyncio
async def test_bridge_client_calls_real_bridge_over_tcp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    ready = asyncio.Event()
    server_task = asyncio.create_task(serve("127.0.0.1", port, "integration-token", ready))
    await asyncio.wait_for(ready.wait(), timeout=3)
    monkeypatch.setenv("MAPGIS_BRIDGE_HOST", "127.0.0.1")
    monkeypatch.setenv("MAPGIS_BRIDGE_PORT", str(port))
    monkeypatch.setenv("MAPGIS_BRIDGE_TOKEN", "integration-token")
    try:
        result = await call_bridge("mapgis.diagnose", {"check_dongle": True})
        assert result["simulated"] is True
        assert result["status"] == "succeeded"
        assert result["data"]["licence_service"] == "unverified"
        assert "bridge_platform" in result["data"]

        monkeypatch.setenv("MAPGIS_BRIDGE_TOKEN", "bad-token")
        with pytest.raises(MapGISError) as failure:
            await call_bridge("mapgis.diagnose", {})
        assert failure.value.code == "ERR_AUTHENTICATION_FAILED"
    finally:
        server_task.cancel()
        try:
            await server_task
        except asyncio.CancelledError:
            pass
