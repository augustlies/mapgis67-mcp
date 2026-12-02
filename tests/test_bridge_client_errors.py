from __future__ import annotations

import asyncio
import json
from collections.abc import Callable

import pytest

from mapgis_mcp.bridge_client import call_bridge
from mapgis_mcp.errors import ERRORS, MapGISError

ResponseBuilder = Callable[[str], bytes]


def assert_contract_error(error: MapGISError, code: str) -> None:
    assert error.code == code
    assert error.code in ERRORS
    assert isinstance(error.message, str) and error.message
    assert isinstance(error.hint, str) and error.hint


async def exchange(monkeypatch: pytest.MonkeyPatch, response_builder: ResponseBuilder) -> dict[str, object]:
    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request = json.loads(await reader.readline())
            writer.write(response_builder(request["id"]))
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    monkeypatch.setenv("MAPGIS_BRIDGE_HOST", "127.0.0.1")
    monkeypatch.setenv("MAPGIS_BRIDGE_PORT", str(port))
    monkeypatch.setenv("MAPGIS_BRIDGE_TOKEN", "test-only-bridge-token")
    async with server:
        return await call_bridge("mapgis.diagnose", {})


def response(request_id: str, value: dict[str, object]) -> bytes:
    return json.dumps({"jsonrpc": "2.0", "id": request_id, **value}).encode() + b"\n"


@pytest.mark.asyncio
@pytest.mark.parametrize("raw", [b"", b"partial", b"json\n", b"\xff\n"])
async def test_invalid_frames_map_to_protocol_error(monkeypatch: pytest.MonkeyPatch, raw: bytes) -> None:
    async def handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await reader.readline()
            writer.write(raw)
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    server = await asyncio.start_server(handler, "127.0.0.1", 0)
    monkeypatch.setenv("MAPGIS_BRIDGE_HOST", "127.0.0.1")
    monkeypatch.setenv("MAPGIS_BRIDGE_PORT", str(server.sockets[0].getsockname()[1]))
    monkeypatch.setenv("MAPGIS_BRIDGE_TOKEN", "test-only-bridge-token")
    async with server:
        with pytest.raises(MapGISError) as failure:
            await call_bridge("mapgis.diagnose", {})
    assert_contract_error(failure.value, "ERR_BRIDGE_PROTOCOL")


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [[], "x", 1, None])
async def test_non_object_response_maps_to_protocol_error(monkeypatch: pytest.MonkeyPatch, value: object) -> None:
    with pytest.raises(MapGISError) as failure:
        await exchange(monkeypatch, lambda request_id: json.dumps(value).encode() + b"\n")
    assert_contract_error(failure.value, "ERR_BRIDGE_PROTOCOL")


@pytest.mark.asyncio
@pytest.mark.parametrize("frame", [
    lambda request_id: json.dumps({"jsonrpc": "1.0", "id": request_id, "result": {}}).encode() + b"\n",
    lambda request_id: json.dumps({"jsonrpc": "2.0", "id": "wrong", "result": {}}).encode() + b"\n",
    lambda request_id: b'{"jsonrpc":"2.0","result":{}}\n',
    lambda request_id: json.dumps({"jsonrpc": "2.0", "id": request_id}).encode() + b"\n",
])
async def test_invalid_jsonrpc_envelope(monkeypatch: pytest.MonkeyPatch, frame: ResponseBuilder) -> None:
    with pytest.raises(MapGISError) as failure:
        await exchange(monkeypatch, frame)
    assert_contract_error(failure.value, "ERR_BRIDGE_PROTOCOL")


@pytest.mark.asyncio
@pytest.mark.parametrize("error", ["boom", [], 1, None])
async def test_non_object_error_maps_to_protocol_error(monkeypatch: pytest.MonkeyPatch, error: object) -> None:
    with pytest.raises(MapGISError) as failure:
        await exchange(monkeypatch, lambda request_id: response(request_id, {"error": error}))
    assert_contract_error(failure.value, "ERR_BRIDGE_PROTOCOL")


@pytest.mark.asyncio
@pytest.mark.parametrize("data", ["x", [], 1, True])
async def test_non_object_error_data_falls_back_to_internal(monkeypatch: pytest.MonkeyPatch, data: object) -> None:
    with pytest.raises(MapGISError) as failure:
        await exchange(monkeypatch, lambda request_id: response(request_id, {"error": {"data": data}}))
    assert_contract_error(failure.value, "ERR_INTERNAL")


@pytest.mark.asyncio
@pytest.mark.parametrize("code", ["ERR_NOT_IN_CONTRACT", 123])
async def test_invalid_error_code_maps_to_internal(monkeypatch: pytest.MonkeyPatch, code: object) -> None:
    with pytest.raises(MapGISError) as failure:
        await exchange(monkeypatch, lambda request_id: response(request_id, {"error": {"data": {"code": code}}}))
    assert_contract_error(failure.value, "ERR_INTERNAL")


@pytest.mark.asyncio
async def test_error_message_and_hint_use_string_values_only(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(MapGISError) as failure:
        await exchange(monkeypatch, lambda request_id: response(request_id, {
            "error": {"message": 42, "data": {"code": "ERR_HASH_MISMATCH", "message": [], "hint": {}}}
        }))
    assert_contract_error(failure.value, "ERR_HASH_MISMATCH")
    assert failure.value.message == ERRORS["ERR_HASH_MISMATCH"][1]
    assert failure.value.hint == ERRORS["ERR_HASH_MISMATCH"][2]
    assert failure.value.rpc_code == ERRORS["ERR_HASH_MISMATCH"][0]


@pytest.mark.asyncio
async def test_known_error_details_propagate(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(MapGISError) as failure:
        await exchange(monkeypatch, lambda request_id: response(request_id, {
            "error": {"data": {"code": "ERR_HASH_MISMATCH", "message": "custom message"}}
        }))
    assert_contract_error(failure.value, "ERR_HASH_MISMATCH")
    assert failure.value.rpc_code == -32006
    assert failure.value.message == "custom message"


@pytest.mark.asyncio
async def test_non_object_result_maps_to_protocol_error(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(MapGISError) as failure:
        await exchange(monkeypatch, lambda request_id: response(request_id, {"result": [1]}))
    assert_contract_error(failure.value, "ERR_BRIDGE_PROTOCOL")


@pytest.mark.asyncio
async def test_oversized_integer_maps_to_protocol_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def oversized_integer_response(request_id: str) -> bytes:
        return (
            b'{"jsonrpc":"2.0","id":"' + request_id.encode()
            + b'","result":{"n":' + b"1" * 5000 + b"}}\n"
        )

    with pytest.raises(MapGISError) as failure:
        await exchange(monkeypatch, oversized_integer_response)
    assert_contract_error(failure.value, "ERR_BRIDGE_PROTOCOL")


@pytest.mark.asyncio
async def test_deeply_nested_json_maps_to_protocol_error(monkeypatch: pytest.MonkeyPatch) -> None:
    nested = b"[" * 10000 + b"]" * 10000
    with pytest.raises(MapGISError) as failure:
        await exchange(monkeypatch, lambda request_id: nested + b"\n")
    assert_contract_error(failure.value, "ERR_BRIDGE_PROTOCOL")
