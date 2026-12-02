from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from mapgis_mcp.bridge_client import call_bridge
from mapgis_mcp.errors import MapGISError


@pytest.mark.asyncio
@pytest.mark.parametrize("artifact_kind", ["missing", "directory"])
async def test_call_bridge_maps_unreadable_artifacts_to_path_invalid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, artifact_kind: str
) -> None:
    monkeypatch.setenv("MAPGIS_BRIDGE_TOKEN", "test-token")
    artifact = tmp_path / "missing.wt" if artifact_kind == "missing" else tmp_path

    with pytest.raises(MapGISError) as failure:
        await call_bridge("mapgis.diagnose", {}, [artifact])

    assert failure.value.code == "ERR_PATH_INVALID"


@pytest.mark.asyncio
@pytest.mark.parametrize("port", ["abc", "", "0", "-1", "65536", "70000"])
async def test_call_bridge_rejects_invalid_port(
    monkeypatch: pytest.MonkeyPatch, port: str
) -> None:
    monkeypatch.setenv("MAPGIS_BRIDGE_TOKEN", "test-token")
    monkeypatch.setenv("MAPGIS_BRIDGE_PORT", port)

    with pytest.raises(MapGISError) as failure:
        await call_bridge("mapgis.diagnose", {})

    assert failure.value.code == "ERR_BRIDGE_UNAVAILABLE"
    assert failure.value.message == "MAPGIS_BRIDGE_PORT must be an integer between 1 and 65535"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        {"status": "bogus", "data": {}},
        {"status": "failed", "error": "boom", "data": {}},
        {"status": "failed", "error": {"code": "ERR_NOT_IN_CONTRACT", "message": "m", "hint": "h"}, "data": {}},
        {"status": "failed", "error": {"code": "ERR_HASH_MISMATCH"}, "data": {}},
        {"status": "succeeded", "error": {"code": "ERR_HASH_MISMATCH", "message": "m", "hint": "h"}, "data": {}},
        {"status": "failed", "data": {}},
        {"status": "succeeded", "data": "not-an-object"},
    ],
)
async def test_server_maps_malformed_bridge_results_to_protocol_error(
    monkeypatch: pytest.MonkeyPatch, response: dict
) -> None:
    from mapgis_mcp import server as server_module

    async def fake_call(method: str, params: dict, artifacts: list) -> dict:
        return response

    monkeypatch.setenv("MAPGIS_BACKEND", "bridge")
    monkeypatch.setattr(server_module, "call_bridge", fake_call)
    ctx = SimpleNamespace(protocol_version="2025-11-25")
    result = await server_module.mapgis_diagnose(ctx, check_dongle=False)

    assert result.status == "failed"
    assert result.simulated is True
    assert result.error.code == "ERR_BRIDGE_PROTOCOL"


@pytest.mark.asyncio
async def test_server_preserves_valid_bridge_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mapgis_mcp import server as server_module

    response = {
        "simulated": True,
        "status": "failed",
        "error": {"code": "ERR_HASH_MISMATCH", "message": "m", "hint": "h"},
        "data": {},
    }

    async def fake_call(method: str, params: dict, artifacts: list) -> dict:
        return response

    monkeypatch.setenv("MAPGIS_BACKEND", "bridge")
    monkeypatch.setattr(server_module, "call_bridge", fake_call)
    ctx = SimpleNamespace(protocol_version="2025-11-25")
    result = await server_module.mapgis_diagnose(ctx, check_dongle=False)

    assert result.status == "failed"
    assert result.error.code == "ERR_HASH_MISMATCH"
    assert result.error.message == "m"


@pytest.mark.asyncio
async def test_server_accepts_valid_successful_bridge_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mapgis_mcp import server as server_module

    response = {
        "simulated": True,
        "status": "succeeded",
        "data": {"licence_service": "unverified"},
    }

    async def fake_call(method: str, params: dict, artifacts: list) -> dict:
        return response

    monkeypatch.setenv("MAPGIS_BACKEND", "bridge")
    monkeypatch.setattr(server_module, "call_bridge", fake_call)
    ctx = SimpleNamespace(protocol_version="2025-11-25")
    result = await server_module.mapgis_diagnose(ctx, check_dongle=False)

    assert result.status == "succeeded"
    assert result.error is None
    assert result.data.licence_service == "unverified"
