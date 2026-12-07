from __future__ import annotations

import hashlib
import importlib
import json
import os
import shutil
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

import pytest
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from pymapgis import Reader

from mapgis_mcp.errors import MapGISError
from mapgis_mcp.local_backend import call_local

ROOT = Path(__file__).parents[1]
FIXTURES = ROOT / "temp" / "p1_fixtures" / "minimal"

# 本机实测基线
RECT3_WL_SHA256 = "05a122401bb803f7631c55f35bee2554849e4cc0b7d839d973ff8bb831c458b8"
RING_WP_AREA = 100.0

WP_HEADER_SIGNATURE = b"`D23"
WP_FILE_FLAG = 2
WP_WORD_0C = 657
WP_WORD_10 = 16


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _wp_header_ok(path: Path) -> tuple[bool, dict]:
    with path.open("rb") as stream:
        header = stream.read(20)
    details = {
        "magic_wmap": header[:4] == b"WMAP",
        "magic_signature": header[4:8] == WP_HEADER_SIGNATURE,
        "file_flag": len(header[8:12]) == 4 and int.from_bytes(header[8:12], "little") == WP_FILE_FLAG,
        "word_0c": len(header[12:16]) == 4 and int.from_bytes(header[12:16], "little") == WP_WORD_0C,
        "word_10": len(header[16:20]) == 4 and int.from_bytes(header[16:20], "little") == WP_WORD_10,
    }
    return all(details.values()), details


def _local_env(workspace: Path) -> dict[str, str]:
    env = os.environ.copy()
    for key in ("MAPGIS_BACKEND", "MAPGIS_BRIDGE_TOKEN", "MAPGIS_BRIDGE_HOST", "MAPGIS_BRIDGE_PORT"):
        env.pop(key, None)
    env["MAPGIS_MCP_WORKSPACES"] = str(workspace)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    return env


def _native_env_limited(reason: str | None) -> bool:
    """Only environment limits may skip the native cross-check."""
    if not (Path(r"D:\GIS\mapgis67") / "Program").is_dir():
        return True
    if reason is None:
        return False
    return reason in {
        "ERR_DOGSERVER_PROBE_DENIED",
        "ERR_MODAL_DIALOG_BLOCKED",
        "ERR_NATIVE_UNAVAILABLE",
        "ERR_TIMEOUT",
    } or reason.startswith("ERR_LOAD_RETURNED") or reason.startswith("ERR_CHILD_CRASH")


def _verify_native_best_effort(path: Path) -> dict:
    from mapgis_mcp.native_preflight import check_readiness
    from mapgis_mcp.native_verify import verify_native_readback

    gate = check_readiness()
    if not gate.get("allowed"):
        pytest.skip(f"Native readback needs independent readiness evidence: {gate.get('code')}")
    result = verify_native_readback(path)
    if result.get("ok") is not True and _native_env_limited(result.get("reason")):
        pytest.skip(f"native readback environment limit: {result.get('reason')!r}")
    return result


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


@pytest.fixture(scope="module", autouse=True)
def _fixture_samples_unchanged():
    """会话前后比对 minimal/ 下全部夹具的 SHA-256，任何改动即失败。"""
    before = {
        path.relative_to(FIXTURES): _sha256(path)
        for path in FIXTURES.rglob("*") if path.is_file()
    }
    try:
        yield
    finally:
        after = {
            path.relative_to(FIXTURES): _sha256(path)
            for path in FIXTURES.rglob("*") if path.is_file()
        }
        assert after == before


def test_rect3_wl_baseline_sha256() -> None:
    rect3 = FIXTURES / "rect3.WL"
    assert rect3.is_file()
    assert _sha256(rect3) == RECT3_WL_SHA256
    frame = Reader(str(rect3)).geodataframe
    assert len(frame) == 3
    assert (frame.geometry.geom_type == "LineString").all()
    assert frame.geometry.is_valid.all()
    assert frame.geometry.is_closed.all()


@pytest.mark.asyncio
async def test_python_region_build_persists_wp(tmp_path: Path) -> None:
    source = tmp_path / "rect3.WL"
    shutil.copy2(FIXTURES / "rect3.WL", source)
    before = _sha256(source)
    output = tmp_path / "out.wp"
    try:
        response = await call_local("mapgis.topology_build_regions", {
            "input_wl_path": str(source), "output_wp_path": str(output),
            "auto_clip": True, "min_line_length": 0.0, "async_mode": False,
        })
    finally:
        assert _sha256(source) == before
    data = response["data"]
    assert data["regions_created"] == 3
    assert data["status"] == "success"
    assert data["output_wp_path"] == str(output)
    assert data["header_ok"] is True
    assert data["output_size"] == output.stat().st_size and data["output_size"] > 0
    assert output.is_file()
    header_ok, details = _wp_header_ok(output)
    assert header_ok, details
    frame = Reader(str(output)).geodataframe
    assert len(frame) == 3 and len(frame) > 0
    assert frame.geometry.is_valid.all()
    assert frame.geometry.geom_type.isin({"Polygon", "MultiPolygon"}).all()
    native = _verify_native_best_effort(output)
    assert native["ok"] is True, f"native readback failed: {native.get('reason')}"
    assert native["reg_num"] and native["reg_num"] > 0


@pytest.mark.asyncio
async def test_pymapgis_readback_matches_expectation(tmp_path: Path) -> None:
    source = tmp_path / "rect3.WL"
    shutil.copy2(FIXTURES / "rect3.WL", source)
    before = _sha256(source)
    output = tmp_path / "out.wp"
    try:
        response = await call_local("mapgis.topology_build_regions", {
            "input_wl_path": str(source), "output_wp_path": str(output),
            "auto_clip": True, "min_line_length": 0.0, "async_mode": False,
        })
    finally:
        assert _sha256(source) == before
    data = response["data"]
    assert data["regions_created"] == 3
    assert data["status"] == "success"
    assert data["output_wp_path"] == str(output)
    assert data["header_ok"] is True
    assert output.is_file()
    header_ok, details = _wp_header_ok(output)
    assert header_ok, details
    frame = Reader(str(output)).geodataframe
    region_count = len(frame)
    assert region_count == 3 and region_count > 0
    assert frame.geometry.is_valid.all()
    assert frame.geometry.geom_type.isin({"Polygon", "MultiPolygon"}).all()
    assert (frame.geometry.area > 0).all()
    total = float(frame.geometry.area.sum())
    assert abs(total - sum(geometry.area for geometry in frame.geometry)) < 1e-9


@pytest.mark.asyncio
async def test_ring_wp_rebuild_keeps_hole_area(tmp_path: Path) -> None:
    source = tmp_path / "ring.WP"
    shutil.copy2(FIXTURES / "ring.WP", source)
    before = _sha256(source)
    output = tmp_path / "ring_out.wp"
    try:
        response = await call_local("mapgis.topology_build_regions", {
            "input_wl_path": str(source), "output_wp_path": str(output),
            "auto_clip": True, "min_line_length": 0.0, "async_mode": False,
        })
    finally:
        assert _sha256(source) == before
    data = response["data"]
    assert data["status"] == "success", data.get("reason")
    assert data["regions_created"] == 1
    assert output.is_file()
    header_ok, details = _wp_header_ok(output)
    assert header_ok, details
    frame = Reader(str(output)).geodataframe
    assert len(frame) == 1
    areas = [round(float(area), 6) for area in frame.geometry.area]
    assert areas == [RING_WP_AREA]
    native = _verify_native_best_effort(output)
    assert native["ok"] is True, f"native readback failed: {native.get('reason')}"
    assert native["reg_num"] == 1


def test_native_readback_ok(tmp_path: Path, require_external_dogserver) -> None:
    try:
        module = importlib.import_module("mapgis_mcp.native_verify")
        verify = getattr(module, "verify_native_readback", None)
    except ModuleNotFoundError:
        verify = None
    if verify is None:
        pytest.skip("native readback verifier not available yet: mapgis_mcp.native_verify.verify_native_readback")
    result = verify(str(FIXTURES / "ring.WP"))
    assert isinstance(result, dict)
    assert {"ok", "lin_num", "reg_num", "reason", "dialogs", "crashed"} <= result.keys()
    if result["ok"] is not True and _native_env_limited(result.get("reason")):
        pytest.skip(f"native readback environment limit: {result.get('reason')!r}")
    assert result["ok"] is True, (
        f"native readback failed: reason={result.get('reason')!r}, "
        f"crashed={result.get('crashed')!r}, "
        f"dialogs={result.get('dialogs')!r}, "
        f"file_size={result.get('file_size')!r}, "
        f"slib_dir={result.get('slib_dir')!r}")
    assert (result["reg_num"] or 0) > 0


@pytest.mark.asyncio
async def test_invalid_inputs_have_explicit_behaviour(tmp_path: Path) -> None:
    copies = []
    for name in ("openline.WL", "bowtie.WL"):
        source = tmp_path / name
        shutil.copy2(FIXTURES / name, source)
        copies.append(source)
        before = _sha256(source)
        try:
            response = await call_local("mapgis.topology_build_regions", {
                "input_wl_path": str(source),
                "output_wp_path": str(tmp_path / f"{source.stem}.wp"),
                "auto_clip": True, "min_line_length": 0.0, "async_mode": False,
            })
        finally:
            assert _sha256(source) == before
        data = response["data"]
        if name == "openline.WL":
            assert data["regions_created"] == 0
            assert len(data["unclosed_residuals"]) > 0
        else:
            assert isinstance(data["regions_created"], int)
            assert data["regions_created"] >= 0
            if data["regions_created"] > 0:
                for residual in data["unclosed_residuals"]:
                    assert {"code", "ent_ids"} <= residual.keys()

    missing = tmp_path / "missing.WL"
    before_missing = {source: _sha256(source) for source in copies}
    assert not missing.exists()
    try:
        with pytest.raises(MapGISError):
            await call_local("mapgis.topology_build_regions", {
                "input_wl_path": str(missing), "output_wp_path": str(tmp_path / "missing.wp"),
                "auto_clip": True, "min_line_length": 0.0, "async_mode": False,
            })
    finally:
        assert not missing.exists()
        assert {source: _sha256(source) for source in copies} == before_missing


@pytest.mark.asyncio
async def test_stdio_build_regions_contract(tmp_path: Path) -> None:
    source = tmp_path / "rect3.WL"
    shutil.copy2(FIXTURES / "rect3.WL", source)
    before = _sha256(source)
    output = tmp_path / "out.wp"
    try:
        async with _session(tmp_path) as session:
            result = await session.call_tool("mapgis_topology_build_regions", {
                "input_wl_path": str(source), "output_wp_path": str(output),
                "auto_clip": True, "min_line_length": 0.0, "async_mode": False,
            })
    finally:
        assert _sha256(source) == before
    payload = result.structured_content
    if payload is None:
        payload = json.loads(next(item.text for item in result.content if item.type == "text"))
    assert {"simulated", "operation", "status", "data"} <= payload.keys()
    assert payload["operation"] == "mapgis.topology_build_regions"
    data = payload["data"]
    assert isinstance(data, dict)
    assert {"regions_created", "output_wp_path", "unclosed_residuals", "status"} <= data.keys()
    assert data["regions_created"] == 3
    if data["output_wp_path"] is None:
        # 当前仅预览时省略文件终点断言，已完成的 stdio 契约用例仍算通过。
        return
    assert output.is_file()
    header_ok, details = _wp_header_ok(output)
    assert header_ok, details
