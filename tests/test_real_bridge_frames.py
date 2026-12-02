from __future__ import annotations

import asyncio
import json
import socket

import pytest

from mapgis_mcp.real_bridge import serve


async def _start_bridge() -> tuple[asyncio.Task[None], int]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    ready = asyncio.Event()
    task = asyncio.create_task(serve("127.0.0.1", port, "frame-test-token", ready))
    await asyncio.wait_for(ready.wait(), timeout=3)
    return task, port


@pytest.mark.asyncio
async def test_eof_without_lf_does_not_dispatch_valid_json_plus_trailing_byte() -> None:
    task, port = await _start_bridge()
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        request = {
            "jsonrpc": "2.0", "id": 1, "method": "mapgis.diagnose", "params": {},
            "auth": {"token": "frame-test-token"}, "artifacts": [],
        }
        frame = json.dumps(request, separators=(",", ":")).encode("utf-8")
        writer.write(frame + b"X")
        await writer.drain()
        writer.write_eof()
        assert await asyncio.wait_for(reader.readline(), timeout=3) == b""
        writer.close()
        await writer.wait_closed()
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


@pytest.mark.asyncio
async def test_eof_without_lf_does_not_dispatch_valid_json_residual_frame() -> None:
    task, port = await _start_bridge()
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        request = {
            "jsonrpc": "2.0", "id": 2, "method": "mapgis.diagnose", "params": {},
            "auth": {"token": "frame-test-token"}, "artifacts": [],
        }
        writer.write(json.dumps(request, separators=(",", ":")).encode("utf-8"))
        await writer.drain()
        writer.write_eof()
        assert await asyncio.wait_for(reader.readline(), timeout=3) == b""
        writer.close()
        await writer.wait_closed()
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
