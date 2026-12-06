from __future__ import annotations

import hashlib
import os
import shutil
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

import pytest
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from pymapgis.testing import testdata_path as _testdata_path

ROOT = Path(__file__).parents[1]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _local_env(workspace: Path) -> dict[str, str]:
    env = os.environ.copy()
    for key in ("MAPGIS_BACKEND", "MAPGIS_BRIDGE_TOKEN", "MAPGIS_BRIDGE_HOST", "MAPGIS_BRIDGE_PORT"):
        env.pop(key, None)
    env["MAPGIS_MCP_WORKSPACES"] = str(workspace)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    return env


@asynccontextmanager
async def _session(workspace: Path) -> AsyncIterator[ClientSession]:
    params = StdioServerParameters(command=sys.executable, args=["-m", "mapgis_mcp.server", "--transport", "stdio"], env=_local_env(workspace), cwd=ROOT)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


def _copy_wp(tmp_path: Path, name: str = "LDZOFBB002.WP") -> Path:
    source = _testdata_path(name)
    target = tmp_path / name
    shutil.copy2(source, target)
    return target


def _assert_no_temps(tmp_path: Path) -> None:
    assert not list(tmp_path.rglob(".*.tmp"))


@pytest.fixture(scope="module", autouse=True)
def _original_wp_unchanged():
    original = _testdata_path("LDZOFBB002.WP")
    before = _sha256(original)
    try:
        yield
    finally:
        assert _sha256(original) == before


@pytest.mark.asyncio
async def test_wp_stdio_append_to_new_output_and_readback(tmp_path: Path) -> None:
    src = _copy_wp(tmp_path)
    src_hash = _sha256(src)
    out = tmp_path / "appended.WP"
    async with _session(tmp_path) as session:
        before = (await session.call_tool("mapgis_inspect_layer", {"path": str(src)})).structured_content["data"]["logical_feature_count"]
        result = await session.call_tool("mapgis_append_features", {"path": str(src), "output_path": str(out), "features": [{"geometry_geojson": {"type": "Polygon", "coordinates": [[[700000, 4000000], [700010, 4000000], [700010, 4000010], [700000, 400010], [700000, 4000000]]]}, "attributes": {"ID": 999001, "NAME": "新增区"}}]})
        info = await session.call_tool("mapgis_inspect_layer", {"path": str(out)})
        query = await session.call_tool("mapgis_query_features", {"path": str(out), "where": "ID == 999001", "limit": 5})
    data = result.structured_content
    assert data["simulated"] is False and data["status"] == "succeeded" and data["data"]["appended"] == 1 and len(data["data"]["ent_ids"]) == 1
    assert _sha256(src) == src_hash and out.exists()
    assert info.structured_content["data"]["logical_feature_count"] == before + 1
    hits = query.structured_content["data"]["features"]
    assert len(hits) == 1 and hits[0]["attributes"]["NAME"] == "新增区"
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_wp_stdio_append_invalid_rejected_source_unchanged(tmp_path: Path) -> None:
    src = _copy_wp(tmp_path)
    src_hash = _sha256(src)
    out = tmp_path / "bad.WP"
    async with _session(tmp_path) as session:
        result = await session.call_tool("mapgis_append_features", {"path": str(src), "output_path": str(out), "features": [{"geometry_geojson": {"type": "Point", "coordinates": [1, 2]}, "attributes": {"ID": 1}}]})
    data = result.structured_content
    assert data["simulated"] is False and data["status"] == "failed" and data["error"]["code"] == "ERR_INVALID_ARGUMENT"
    assert not out.exists() and _sha256(src) == src_hash
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_wp_stdio_delete_default_saves_as_and_preserves_source(tmp_path: Path) -> None:
    src = _copy_wp(tmp_path)
    src_hash = _sha256(src)
    out = src.with_name(src.stem + "_out" + src.suffix)
    async with _session(tmp_path) as session:
        before = (await session.call_tool("mapgis_inspect_layer", {"path": str(src)})).structured_content["data"]["logical_feature_count"]
        rows = (await session.call_tool("mapgis_query_features", {"path": str(src), "limit": 2})).structured_content["data"]["features"]
        target_id = rows[1]["attributes"]["ID"]
        result = await session.call_tool("mapgis_delete_features", {"path": str(src), "ent_ids": [target_id], "compact": True})
        info = await session.call_tool("mapgis_inspect_layer", {"path": str(out)})
        query = await session.call_tool("mapgis_query_features", {"path": str(out), "where": f"ID == {target_id}"})
    data = result.structured_content
    assert data["simulated"] is False and data["status"] == "succeeded" and data["data"]["deleted"] == 1 and data["data"]["compacted"] is True
    assert _sha256(src) == src_hash and out.is_file()
    assert info.structured_content["data"]["logical_feature_count"] == before - 1
    assert query.structured_content["data"]["total_matched"] == 0
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_wp_local_backend_delete_inplace_with_overwrite_creates_backup(tmp_path: Path) -> None:
    from mapgis_mcp.local_backend import call_local
    from mapgis_mcp.errors import MapGISError

    src = _copy_wp(tmp_path)
    src_hash = _sha256(src)
    backup = src.with_name(src.name + ".bak")
    rows = await call_local("mapgis.query_features", {"path": str(src), "limit": 2})
    target_id = rows["data"]["features"][1]["attributes"]["ID"]
    with pytest.raises(MapGISError) as refused:
        await call_local("mapgis.delete_features", {"path": str(src), "output_path": str(src), "ent_ids": [target_id], "compact": True})
    assert refused.value.code == "ERR_INVALID_ARGUMENT"
    assert _sha256(src) == src_hash and not backup.exists()
    result = await call_local("mapgis.delete_features", {"path": str(src), "output_path": str(src), "overwrite": True, "ent_ids": [target_id], "compact": True})
    assert result["status"] == "succeeded" and result["data"]["deleted"] == 1
    assert backup.is_file() and _sha256(backup) == src_hash and _sha256(src) != src_hash
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_wp_local_backend_delete_to_new_output_preserves_source(tmp_path: Path) -> None:
    from mapgis_mcp.local_backend import call_local

    src = _copy_wp(tmp_path)
    src_hash = _sha256(src)
    out = tmp_path / "deleted.WP"
    rows = await call_local("mapgis.query_features", {"path": str(src), "limit": 2})
    target_id = rows["data"]["features"][1]["attributes"]["ID"]
    result = await call_local("mapgis.delete_features", {"path": str(src), "output_path": str(out), "ent_ids": [target_id], "compact": True})
    data = result
    assert data["status"] == "succeeded" and data["data"]["deleted"] == 1 and _sha256(src) == src_hash and out.exists()
    info = await call_local("mapgis.inspect_layer", {"path": str(out)})
    assert info["data"]["logical_feature_count"] == 8
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_wp_stdio_delete_invalid_rejected_source_unchanged(tmp_path: Path) -> None:
    src = _copy_wp(tmp_path)
    src_hash = _sha256(src)
    async with _session(tmp_path) as session:
        result = await session.call_tool("mapgis_delete_features", {"path": str(src), "ent_ids": [0], "compact": True})
    data = result.structured_content
    assert data["simulated"] is False and data["status"] == "failed" and data["error"]["code"] == "ERR_INVALID_ARGUMENT"
    assert _sha256(src) == src_hash
    _assert_no_temps(tmp_path)
