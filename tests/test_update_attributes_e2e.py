from __future__ import annotations

import contextlib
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
SAMPLES_DIR = ROOT / "sdk" / "samples"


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
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mapgis_mcp.server", "--transport", "stdio"],
        env=_local_env(workspace),
        cwd=ROOT,
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


def _copy_sample(kind: str, tmp_path: Path) -> Path:
    sources = {
        "wl": SAMPLES_DIR / "00_图列.WL",
        "wt": SAMPLES_DIR / "01_图列.WT",
        "wp": _testdata_path() / "LDZOFBB002.WP",
    }
    source = sources[kind]
    target = tmp_path / source.name
    shutil.copy2(source, target)
    return target


@asynccontextmanager
async def _stdio(workspace):
    async with _session(workspace) as session:
        yield session


@pytest.fixture(scope="module", autouse=True)
def _original_samples_unchanged():
    paths = (SAMPLES_DIR / "00_图列.WL", SAMPLES_DIR / "01_图列.WT", _testdata_path() / "LDZOFBB002.WP")
    before = {path: _sha256(path) for path in paths}
    try:
        yield
    finally:
        after = {path: _sha256(path) for path in paths}
        assert after == before


def _assert_no_temps(tmp_path: Path) -> None:
    assert not list(tmp_path.rglob(".*.tmp"))


@pytest.mark.asyncio
async def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    source = _copy_sample("wl", tmp_path)
    original_hash, source_hash = _sha256(SAMPLES_DIR / source.name), _sha256(source)
    output = tmp_path / "dry.WL"
    async with _stdio(tmp_path) as session:
        result = await session.call_tool("mapgis_update_attributes", {"path": str(source), "updates": [{"ent_id": 1, "fields": {"ID": 999}}], "output_path": str(output), "dry_run": True})
    data = result.structured_content
    assert data["simulated"] is False and data["status"] == "succeeded" and data["data"]["dry_run"] is True and data["data"]["updated"] == 1
    assert _sha256(source) == source_hash and not output.exists()
    assert _sha256(SAMPLES_DIR / source.name) == original_hash
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_real_write_wl_readback_source_unchanged(tmp_path: Path) -> None:
    source = _copy_sample("wl", tmp_path)
    original_hash, source_hash = _sha256(SAMPLES_DIR / source.name), _sha256(source)
    output = tmp_path / "out.WL"
    async with _stdio(tmp_path) as session:
        result = await session.call_tool("mapgis_update_attributes", {"path": str(source), "updates": [{"ent_id": 1, "fields": {"ID": 999}}], "output_path": str(output), "dry_run": False})
        query = await session.call_tool("mapgis_query_features", {"path": str(output), "limit": 1})
    data = result.structured_content
    assert data["data"]["updated"] == 1 and data["data"]["dry_run"] is False
    assert _sha256(source) == source_hash and output.exists() and _sha256(output) != source_hash
    assert query.structured_content["data"]["features"][0]["attributes"]["ID"] == 999
    assert _sha256(SAMPLES_DIR / source.name) == original_hash
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_real_write_wt_readback(tmp_path: Path) -> None:
    source = _copy_sample("wt", tmp_path)
    original_hash, source_hash = _sha256(SAMPLES_DIR / source.name), _sha256(source)
    output = tmp_path / "out.WT"
    async with _stdio(tmp_path) as session:
        result = await session.call_tool("mapgis_update_attributes", {"path": str(source), "updates": [{"ent_id": 1, "fields": {"ID": 777}}], "output_path": str(output), "dry_run": False})
        query = await session.call_tool("mapgis_query_features", {"path": str(output), "limit": 1})
    assert result.structured_content["status"] == "succeeded" and result.structured_content["data"]["updated"] == 1
    assert _sha256(source) == source_hash and query.structured_content["data"]["features"][0]["attributes"]["ID"] == 777
    assert _sha256(SAMPLES_DIR / source.name) == original_hash
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_real_write_wp_chinese_readback(tmp_path: Path) -> None:
    source = _copy_sample("wp", tmp_path)
    original_hash, source_hash = _sha256(_testdata_path() / source.name), _sha256(source)
    output = tmp_path / "out.WP"
    async with _stdio(tmp_path) as session:
        result = await session.call_tool("mapgis_update_attributes", {"path": str(source), "updates": [{"ent_id": 1, "fields": {"ID": 555, "NAME": "测试区"}}], "output_path": str(output), "dry_run": False})
        query = await session.call_tool("mapgis_query_features", {"path": str(output), "limit": 1})
    attrs = query.structured_content["data"]["features"][0]["attributes"]
    assert result.structured_content["status"] == "succeeded" and result.structured_content["data"]["updated"] == 1
    assert attrs["ID"] == 555 and attrs["NAME"] == "测试区"
    assert _sha256(source) == source_hash and _sha256(_testdata_path() / source.name) == original_hash
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_multi_update_and_unknown_ent_id_skipped(tmp_path: Path) -> None:
    source = _copy_sample("wl", tmp_path)
    original_hash = _sha256(SAMPLES_DIR / source.name)
    output = tmp_path / "multi.WL"
    updates = [{"ent_id": i, "fields": {"ID": 100 + i}} for i in (1, 2, 3)] + [{"ent_id": 999999, "fields": {"ID": 1}}]
    async with _stdio(tmp_path) as session:
        result = await session.call_tool("mapgis_update_attributes", {"path": str(source), "updates": updates, "output_path": str(output), "dry_run": False})
        query = await session.call_tool("mapgis_query_features", {"path": str(output), "limit": 3})
    assert result.structured_content["data"]["updated"] == 3 and result.structured_content["data"]["skipped"] == 1
    assert [f["attributes"]["ID"] for f in query.structured_content["data"]["features"]] == [101, 102, 103]
    assert _sha256(SAMPLES_DIR / source.name) == original_hash
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_gb18030_exact_fit_is_accepted(tmp_path: Path) -> None:
    source = _copy_sample("wp", tmp_path)
    original_hash = _sha256(_testdata_path() / source.name)
    output = tmp_path / "exact.WP"
    async with _stdio(tmp_path) as session:
        info = await session.call_tool("mapgis_inspect_layer", {"path": str(source)})
        n = next(f["byte_length"] for f in info.structured_content["data"]["fields"] if f["name"] == "NAME")
        value = "测" * (n // 2) + ("A" if n % 2 else "")
        assert len(value.encode("gb18030")) == n
        result = await session.call_tool("mapgis_update_attributes", {"path": str(source), "updates": [{"ent_id": 1, "fields": {"NAME": value}}], "output_path": str(output), "dry_run": False})
        query = await session.call_tool("mapgis_query_features", {"path": str(output), "limit": 1})
    assert result.structured_content["status"] == "succeeded" and query.structured_content["data"]["features"][0]["attributes"]["NAME"] == value
    assert _sha256(_testdata_path() / source.name) == original_hash
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_gb18030_overflow_rejected_without_output(tmp_path: Path) -> None:
    source = _copy_sample("wp", tmp_path)
    original_hash, source_hash = _sha256(_testdata_path() / source.name), _sha256(source)
    output = tmp_path / "overflow.WP"
    async with _stdio(tmp_path) as session:
        info = await session.call_tool("mapgis_inspect_layer", {"path": str(source)})
        n = next(f["byte_length"] for f in info.structured_content["data"]["fields"] if f["name"] == "NAME")
        value = "测" * (n // 2 + 1)
        result = await session.call_tool("mapgis_update_attributes", {"path": str(source), "updates": [{"ent_id": 1, "fields": {"NAME": value}}], "output_path": str(output), "dry_run": False})
    data = result.structured_content
    assert data["simulated"] is False and data["status"] == "failed" and data["error"]["code"] == "ERR_INVALID_ARGUMENT" and "exceeds fixed byte length" in data["error"]["message"]
    assert not output.exists() and _sha256(source) == source_hash and _sha256(_testdata_path() / source.name) == original_hash
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_unknown_field_rejected_without_output(tmp_path: Path) -> None:
    source = _copy_sample("wl", tmp_path)
    original_hash, source_hash = _sha256(SAMPLES_DIR / source.name), _sha256(source)
    output = tmp_path / "unknown.WL"
    async with _stdio(tmp_path) as session:
        result = await session.call_tool("mapgis_update_attributes", {"path": str(source), "updates": [{"ent_id": 1, "fields": {"不存在的字段": "x"}}], "output_path": str(output), "dry_run": False})
    data = result.structured_content
    assert data["status"] == "failed" and data["error"]["code"] == "ERR_INVALID_ARGUMENT" and "Unknown attribute field" in data["error"]["message"]
    assert not output.exists() and _sha256(source) == source_hash and _sha256(SAMPLES_DIR / source.name) == original_hash
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_default_output_path_saves_as_and_preserves_source(tmp_path: Path) -> None:
    source = _copy_sample("wp", tmp_path)
    source_hash, original_hash = _sha256(source), _sha256(_testdata_path() / source.name)
    expected = source.with_name(source.stem + "_out" + source.suffix)
    async with _stdio(tmp_path) as session:
        result = await session.call_tool("mapgis_update_attributes", {"path": str(source), "updates": [{"ent_id": 1, "fields": {"ID": 888, "NAME": "默认另存"}}], "dry_run": False})
        query = await session.call_tool("mapgis_query_features", {"path": str(expected), "limit": 1})
    data = result.structured_content
    attrs = query.structured_content["data"]["features"][0]["attributes"]
    assert data["simulated"] is False and data["status"] == "succeeded" and data["data"]["updated"] == 1 and data["data"]["dry_run"] is False
    assert expected.is_file() and _sha256(source) == source_hash
    assert attrs["ID"] == 888 and attrs["NAME"] == "默认另存"
    assert _sha256(_testdata_path() / source.name) == original_hash
    _assert_no_temps(tmp_path)


def test_default_output_collision_uses_numbered_suffix(tmp_path: Path) -> None:
    from mapgis_mcp.local_backend import _dispatch_sync

    source = _copy_sample("wp", tmp_path)
    source_hash = _sha256(source)
    first = source.with_name(source.stem + "_out" + source.suffix)
    second = source.with_name(source.stem + "_out2" + source.suffix)
    _dispatch_sync("mapgis.update_attributes", {"path": str(source), "updates": [{"ent_id": 1, "fields": {"ID": 1}}], "dry_run": False})
    _dispatch_sync("mapgis.update_attributes", {"path": str(source), "updates": [{"ent_id": 1, "fields": {"ID": 2}}], "dry_run": False})
    assert first.is_file() and second.is_file()
    assert _sha256(source) == source_hash
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_inplace_overwrite_requires_flag_and_writes_backup(tmp_path: Path) -> None:
    from mapgis_mcp.local_backend import _dispatch_sync

    source = _copy_sample("wl", tmp_path)
    source_hash = _sha256(source)
    async with _stdio(tmp_path) as session:
        refused = await session.call_tool("mapgis_update_attributes", {"path": str(source), "output_path": str(source), "updates": [{"ent_id": 1, "fields": {"ID": 5}}], "dry_run": False})
    data = refused.structured_content
    assert data["status"] == "failed" and data["error"]["code"] == "ERR_INVALID_ARGUMENT"
    assert data["error"]["message"] == "Input and output paths must be different"
    assert _sha256(source) == source_hash
    assert not source.with_name(source.name + ".bak").exists()

    _dispatch_sync("mapgis.update_attributes", {"path": str(source), "output_path": str(source), "overwrite": True, "updates": [{"ent_id": 1, "fields": {"ID": 4242}}], "dry_run": False})
    backup = source.with_name(source.name + ".bak")
    assert backup.is_file() and _sha256(backup) == source_hash
    assert _sha256(source) != source_hash
    _assert_no_temps(tmp_path)


@pytest.mark.asyncio
async def test_default_output_failure_preserves_source_atomically(tmp_path: Path) -> None:
    source = _copy_sample("wp", tmp_path)
    source_hash, original_hash = _sha256(source), _sha256(_testdata_path() / source.name)
    expected = source.with_name(source.stem + "_out" + source.suffix)
    async with _stdio(tmp_path) as session:
        info = await session.call_tool("mapgis_inspect_layer", {"path": str(source)})
        n = next(f["byte_length"] for f in info.structured_content["data"]["fields"] if f["name"] == "NAME")
        value = "满" * (n // 2 + 1)
        result = await session.call_tool("mapgis_update_attributes", {"path": str(source), "updates": [{"ent_id": 1, "fields": {"NAME": value}}], "dry_run": False})
    data = result.structured_content
    assert data["simulated"] is False and data["status"] == "failed" and data["error"]["code"] == "ERR_INVALID_ARGUMENT"
    assert not expected.exists() and _sha256(source) == source_hash and _sha256(_testdata_path() / source.name) == original_hash
    _assert_no_temps(tmp_path)
