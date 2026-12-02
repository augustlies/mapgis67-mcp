from __future__ import annotations

import asyncio
import json
import socket

import pytest

from mapgis_mcp import real_bridge


TOKEN = "frame-limit-test-token"


async def _start_bridge() -> tuple[asyncio.Task[None], int]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    ready = asyncio.Event()
    task = asyncio.create_task(real_bridge.serve("127.0.0.1", port, TOKEN, ready))
    await asyncio.wait_for(ready.wait(), timeout=3)
    return task, port


async def _stop_bridge(task: asyncio.Task[None]) -> None:
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


def _base_request() -> bytes:
    request = {
        "jsonrpc": "2.0", "id": 1, "method": "mapgis.diagnose", "params": {},
        "auth": {"token": TOKEN}, "artifacts": [],
    }
    return json.dumps(request, separators=(",", ":")).encode("utf-8")


@pytest.mark.asyncio
@pytest.mark.parametrize("ending", [b"\n", b"\r\n"], ids=["lf", "crlf"])
async def test_exact_maximum_json_frame_is_accepted(monkeypatch: pytest.MonkeyPatch, ending: bytes) -> None:
    cap = 256
    monkeypatch.setattr(real_bridge, "MAX_FRAME_BYTES", cap)
    task, port = await _start_bridge()
    writer = None
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        frame = _base_request()
        assert len(frame) < cap
        frame += b" " * (cap - len(frame))
        writer.write(frame + ending)
        await writer.drain()
        response = json.loads(await asyncio.wait_for(reader.readline(), timeout=3))
        assert response["id"] == 1
        assert response["result"]["simulated"] is True
    finally:
        if writer is not None:
            writer.close()
            await writer.wait_closed()
        await _stop_bridge(task)


@pytest.mark.asyncio
@pytest.mark.parametrize("ending", [b"\n", b"\r\n"], ids=["lf", "crlf"])
async def test_maximum_plus_one_json_frame_is_rejected_and_connection_closed(
    monkeypatch: pytest.MonkeyPatch, ending: bytes,
) -> None:
    cap = 256
    monkeypatch.setattr(real_bridge, "MAX_FRAME_BYTES", cap)
    task, port = await _start_bridge()
    writer = None
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        frame = _base_request()
        assert len(frame) < cap
        frame += b" " * (cap + 1 - len(frame))
        writer.write(frame + ending)
        await writer.drain()
        response = json.loads(await asyncio.wait_for(reader.readline(), timeout=3))
        assert response["error"]["data"]["code"] == "ERR_FRAME_TOO_LARGE"
        assert await asyncio.wait_for(reader.readline(), timeout=3) == b""
    finally:
        if writer is not None:
            writer.close()
            await writer.wait_closed()
        await _stop_bridge(task)


@pytest.mark.asyncio
async def test_oversized_unterminated_frame_returns_too_large_and_closes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cap = 256
    monkeypatch.setattr(real_bridge, "MAX_FRAME_BYTES", cap)
    task, port = await _start_bridge()
    writer = None
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b" " * (cap + 32))
        await writer.drain()
        response = json.loads(await asyncio.wait_for(reader.readline(), timeout=3))
        assert response["error"]["data"]["code"] == "ERR_FRAME_TOO_LARGE"
        assert await asyncio.wait_for(reader.readline(), timeout=3) == b""
    finally:
        if writer is not None:
            writer.close()
            await writer.wait_closed()
        await _stop_bridge(task)


@pytest.mark.asyncio
async def test_in_limit_unterminated_frame_times_out_and_closes_without_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(real_bridge, "MAX_FRAME_BYTES", 256)
    monkeypatch.setattr(real_bridge, "FRAME_TIMEOUT_SECONDS", 0.05)
    task, port = await _start_bridge()
    writer = None
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(_base_request())
        await writer.drain()
        assert await asyncio.wait_for(reader.readline(), timeout=3) == b""
    finally:
        if writer is not None:
            writer.close()
            await writer.wait_closed()
        await _stop_bridge(task)
