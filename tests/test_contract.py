from __future__ import annotations

import asyncio
import json
import os
import socket
import sys
from pathlib import Path

import pytest

from mapgis_mcp.errors import ERRORS
from mapgis_mcp.bridge_client import call_bridge
from mapgis_mcp.bridge_client import MAX_FRAME_BYTES
from mapgis_mcp.errors import MapGISError
from mapgis_mcp.mock_bridge import MockBridge
from mapgis_mcp.path_policy import validate_workspace_path


def test_path_policy_accepts_input_and_new_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    source = tmp_path / "source.wt"
    source.write_bytes(b"mock")
    assert validate_workspace_path(str(source)) == source
    assert validate_workspace_path(str(tmp_path / "new.wp"), output=True) == tmp_path / "new.wp"


def test_path_policy_rejects_escape_and_missing_output_parent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(workspace))
    with pytest.raises(Exception) as escaped:
        validate_workspace_path(str(workspace / ".." / "secret"), output=True)
    assert getattr(escaped.value, "code", None) == "ERR_PATH_OUT_OF_WORKSPACE"
    with pytest.raises(Exception) as missing:
        validate_workspace_path(str(workspace / "missing" / "out.wp"), output=True)
    assert getattr(missing.value, "code", None) == "ERR_PATH_PARENT_MISSING"


def test_path_policy_rejects_symlink(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    target = tmp_path / "outside.wt"
    target.write_bytes(b"outside")
    link = workspace / "linked.wt"
    link.symlink_to(target)
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(workspace))
    with pytest.raises(Exception) as failure:
        validate_workspace_path(str(link))
    assert getattr(failure.value, "code", None) == "ERR_PATH_SYMLINK"


@pytest.mark.asyncio
async def test_mock_bridge_auth_hash_async_job_and_error_mapping(tmp_path: Path) -> None:
    bridge = MockBridge("test-only-token")
    bad_auth = await bridge.handle({"jsonrpc": "2.0", "id": 1, "method": "mapgis.diagnose", "params": {}, "auth": {"token": "wrong"}, "artifacts": []})
    assert bad_auth["error"]["data"]["code"] == "ERR_AUTHENTICATION_FAILED"
    path = tmp_path / "line.wl"
    path.write_bytes(b"mock source")
    bad_hash = await bridge.handle({"jsonrpc": "2.0", "id": 2, "method": "mapgis.inspect_layer", "params": {}, "auth": {"token": "test-only-token"}, "artifacts": [{"path": str(path), "sha256": "0" * 64}]})
    assert bad_hash["error"]["data"]["code"] == "ERR_HASH_MISMATCH"
    started = await bridge.handle({"jsonrpc": "2.0", "id": 3, "method": "mapgis.topology_check", "params": {"path": str(path), "async_mode": True}, "auth": {"token": "test-only-token"}, "artifacts": []})
    job_id = started["result"]["data"]["job_id"]
    status_request = {"jsonrpc": "2.0", "id": 4, "method": "mapgis.get_job_status", "params": {"job_id": job_id}, "auth": {"token": "test-only-token"}, "artifacts": []}
    first = await bridge.handle(status_request)
    status_request["id"] = 5
    second = await bridge.handle(status_request)
    assert first["result"]["data"]["status"] == "pending"
    assert second["result"]["data"]["status"] == "succeeded"
    assert ERRORS["ERR_HASH_MISMATCH"][0] == -32006


@pytest.mark.asyncio
async def test_mock_bridge_tcp_handles_partial_frames_and_multiple_requests(tmp_path: Path) -> None:
    root = Path(__file__).parents[1]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join((str(root / "src"), env.get("PYTHONPATH", "")))
    env["MAPGIS_BRIDGE_TOKEN"] = "tcp-test-token"
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "mapgis_mcp.mock_bridge", "--host", "127.0.0.1", "--port", str(port),
        cwd=root, env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    try:
        for _ in range(80):
            if process.returncode is not None:
                stderr = await process.stderr.read()
                raise AssertionError(f"Mock Bridge exited early: {stderr.decode(errors='replace')}")
            try:
                reader, writer = await asyncio.open_connection("127.0.0.1", port)
                break
            except OSError:
                await asyncio.sleep(0.05)
        else:
            raise AssertionError("Mock Bridge did not start")

        async def exchange(request: dict[str, object], split: bool = False) -> dict[str, object]:
            frame = json.dumps(request).encode() + b"\n"
            if split:
                writer.write(frame[:9])
                await writer.drain()
                await asyncio.sleep(0.02)
                writer.write(frame[9:])
            else:
                writer.write(frame)
            await writer.drain()
            return json.loads(await asyncio.wait_for(reader.readline(), timeout=2))

        request = {"jsonrpc": "2.0", "id": "partial", "method": "mapgis.diagnose", "params": {}, "auth": {"token": "tcp-test-token"}, "artifacts": []}
        assert (await exchange(request, split=True))["result"]["simulated"] is True
        request["id"] = "bad-auth"
        request["auth"] = {"token": "wrong"}
        assert (await exchange(request))["error"]["data"]["code"] == "ERR_AUTHENTICATION_FAILED"
        request.update(id="unknown-method", auth={"token": "tcp-test-token"}, method="mapgis.missing", artifacts=[])
        assert (await exchange(request))["error"]["data"]["code"] == "ERR_INVALID_ARGUMENT"
        source = tmp_path / "src.wl"
        source.write_bytes(b"source")
        request.update(id="bad-hash", auth={"token": "tcp-test-token"}, artifacts=[{"path": str(source), "sha256": "0" * 64}])
        assert (await exchange(request))["error"]["data"]["code"] == "ERR_HASH_MISMATCH"
        request.update(id="job", method="mapgis.topology_check", params={"async_mode": True}, artifacts=[])
        started = await exchange(request)
        job_id = started["result"]["data"]["job_id"]
        request.update(id="job-status", method="mapgis.get_job_status", params={"job_id": job_id})
        assert (await exchange(request))["result"]["data"]["status"] == "pending"
        request["id"] = "job-status-done"
        assert (await exchange(request))["result"]["data"]["status"] == "succeeded"
        writer.close()
        await writer.wait_closed()
    finally:
        process.terminate()
        try:
            await asyncio.wait_for(process.wait(), timeout=3)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()


@pytest.mark.asyncio
async def test_bridge_client_maps_response_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    import mapgis_mcp.bridge_client as bridge_client

    async def hold_connection(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.readline()
        await reader.read()
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(hold_connection, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    monkeypatch.setenv("MAPGIS_BRIDGE_HOST", "127.0.0.1")
    monkeypatch.setenv("MAPGIS_BRIDGE_PORT", str(port))
    monkeypatch.setenv("MAPGIS_BRIDGE_TOKEN", "timeout-test-token")
    monkeypatch.setattr(bridge_client, "REQUEST_TIMEOUT_SECONDS", 0.02)
    async with server:
        with pytest.raises(MapGISError) as failure:
            await call_bridge("mapgis.diagnose", {})
    assert failure.value.code == "ERR_BRIDGE_TIMEOUT"


@pytest.mark.asyncio
async def test_bridge_client_rejects_oversized_frame(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAPGIS_BRIDGE_TOKEN", "oversize-test-token")
    with pytest.raises(MapGISError) as failure:
        await call_bridge("mapgis.diagnose", {"payload": "x" * MAX_FRAME_BYTES})
    assert failure.value.code == "ERR_FRAME_TOO_LARGE"


def test_protocol_schema_is_valid_json_and_contains_frame_limit() -> None:
    schema = json.loads((Path(__file__).parents[1] / "protocol/rpc_schema.json").read_text())
    assert schema["x-mapgis-contract"]["max_frame_bytes"] == 8 * 1024 * 1024
    assert len(schema["x-mapgis-contract"]["methods"]) == 12
