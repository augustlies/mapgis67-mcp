from __future__ import annotations

import hashlib
import os
import shutil
import sys
from pathlib import Path

import geopandas as gpd
import pytest
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from pymapgis.testing import testdata_path as _testdata_path


ROOT = Path(__file__).parents[1]
SAMPLES_DIR = ROOT / "sdk" / "samples"
TOOL_NAMES = {
    "mapgis_diagnose", "mapgis_inspect_layer", "mapgis_query_features", "mapgis_get_crs",
    "mapgis_update_attributes", "mapgis_append_features", "mapgis_delete_features",
    "mapgis_reproject_layer", "mapgis_topology_check", "mapgis_topology_build_regions",
    "mapgis_get_job_status", "mapgis_export_standard", "mapgis_build_regions",
    "mapgis_buffer", "mapgis_overlay", "mapgis_clip", "mapgis_stats", "mapgis_spatial_join",
    "mapgis_parse_mpj",
    "mapgis_contour_assign_elevation",
    "mapgis_sample_profile",
    "mapgis_generate_layer_chart",
    "mapgis_attribute_join",
    "mapgis_excel_convert",
    "mapgis_project_clip",
    "mapgis_profile_render",
    "mapgis_generate_report",
    "mapgis_mapdb_inspect", "mapgis_edge_match", "mapgis_layout_export", "mapgis_raster_vectorize",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _local_env(workspaces: list[Path]) -> dict[str, str]:
    env = os.environ.copy()
    for key in ("MAPGIS_BACKEND", "MAPGIS_BRIDGE_TOKEN", "MAPGIS_BRIDGE_HOST", "MAPGIS_BRIDGE_PORT"):
        env.pop(key, None)
    env["MAPGIS_MCP_WORKSPACES"] = os.pathsep.join(str(p) for p in workspaces)
    env["PYTHONPATH"] = os.pathsep.join((str(ROOT / "src"), env.get("PYTHONPATH", "")))
    return env


@pytest.mark.asyncio
async def test_local_stdio_diagnose_inspect_query_crs_and_export(tmp_path: Path) -> None:
    wl_src = tmp_path / "00_图列.WL"
    wt_src = tmp_path / "01_图列.WT"
    wp_src = tmp_path / "LDZOFBB002.WP"
    shutil.copy2(SAMPLES_DIR / "00_图列.WL", wl_src)
    shutil.copy2(SAMPLES_DIR / "01_图列.WT", wt_src)
    shutil.copy2(_testdata_path() / "LDZOFBB002.WP", wp_src)

    before_hashes = {p.name: _sha256(p) for p in (wl_src, wt_src, wp_src)}

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mapgis_mcp.server", "--transport", "stdio"],
        env=_local_env([tmp_path]),
        cwd=ROOT,
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            initialized = await session.initialize()
            listed = await session.list_tools()
            assert {t.name for t in listed.tools} == TOOL_NAMES

            diag = await session.call_tool("mapgis_diagnose", {"check_dongle": False})
            assert diag.is_error is False
            assert diag.structured_content["simulated"] is False
            assert diag.structured_content["status"] == "succeeded"
            assert diag.structured_content["backend"] == "pymapgis"
            assert diag.structured_content["worker_pid"] > 0
            assert diag.structured_content["data"]["mcp_version"] == initialized.protocol_version

            wl_info = await session.call_tool("mapgis_inspect_layer", {"path": str(wl_src)})
            assert wl_info.structured_content["simulated"] is False
            assert wl_info.structured_content["data"]["file_type"] == "line"
            assert wl_info.structured_content["data"]["logical_feature_count"] == 92
            assert wl_info.structured_content["data"]["backend"] == "pymapgis"
            assert [f["name"] for f in wl_info.structured_content["data"]["fields"]] == ["ID", "长度"]

            wt_info = await session.call_tool("mapgis_inspect_layer", {"path": str(wt_src)})
            assert wt_info.structured_content["simulated"] is False
            assert wt_info.structured_content["data"]["file_type"] == "point"
            assert wt_info.structured_content["data"]["logical_feature_count"] == 113

            wp_info = await session.call_tool("mapgis_inspect_layer", {"path": str(wp_src)})
            assert wp_info.structured_content["simulated"] is False
            assert wp_info.structured_content["data"]["file_type"] == "polygon"
            assert wp_info.structured_content["data"]["logical_feature_count"] == 9
            assert wp_info.structured_content["data"]["crs"] is not None

            # Query with Chinese field filter, pagination, and geometry
            page1 = await session.call_tool(
                "mapgis_query_features",
                {"path": str(wl_src), "where": "长度 > 100", "limit": 5, "offset": 0, "include_geometry": True},
            )
            assert page1.structured_content["simulated"] is False
            assert page1.structured_content["status"] == "succeeded"
            qdata = page1.structured_content["data"]
            assert qdata["total_matched"] > 0
            assert all(f["attributes"]["长度"] > 100 for f in qdata["features"])
            assert all(f["geometry"]["type"] in {"LineString", "MultiLineString"} for f in qdata["features"])
            if qdata["total_matched"] > 5:
                assert qdata["has_more"] is True
                assert len(qdata["features"]) == 5

            # BBox query on point layer (tight box around first point, should be strict subset or >=1)
            wt_first = await session.call_tool(
                "mapgis_query_features",
                {"path": str(wt_src), "limit": 1, "offset": 0, "include_geometry": True},
            )
            px, py = wt_first.structured_content["data"]["features"][0]["geometry"]["coordinates"][:2]
            bbox_q = await session.call_tool(
                "mapgis_query_features",
                {"path": str(wt_src), "bbox": [px - 1.0, py - 1.0, px + 1.0, py + 1.0], "limit": 113},
            )
            assert bbox_q.structured_content["status"] == "succeeded"
            assert 1 <= bbox_q.structured_content["data"]["total_matched"] < 113

            # Reject unsafe where expression
            bad_where = await session.call_tool(
                "mapgis_query_features",
                {"path": str(wl_src), "where": "__import__('os').system('echo pwn')"},
            )
            assert bad_where.structured_content["simulated"] is False
            assert bad_where.structured_content["status"] == "failed"
            assert bad_where.structured_content["error"]["code"] == "ERR_INVALID_ARGUMENT"

            # CRS: null on demo WL, populated on USGS WP
            wl_crs = await session.call_tool("mapgis_get_crs", {"path": str(wl_src)})
            assert wl_crs.structured_content["simulated"] is False
            assert wl_crs.structured_content["data"]["projection"] is None
            wp_crs = await session.call_tool("mapgis_get_crs", {"path": str(wp_src)})
            assert wp_crs.structured_content["simulated"] is False
            assert wp_crs.structured_content["data"]["projection"] is not None

            # Export to GPKG, GeoJSON, and SHP and verify independent readback
            out_gpkg = tmp_path / "out_wp.gpkg"
            exp_gpkg = await session.call_tool(
                "mapgis_export_standard",
                {"input_path": str(wp_src), "output_path": str(out_gpkg), "format": "gpkg"},
            )
            assert exp_gpkg.structured_content["simulated"] is False
            assert exp_gpkg.structured_content["status"] == "succeeded"
            assert exp_gpkg.structured_content["data"]["feature_count"] == 9
            assert len(gpd.read_file(out_gpkg)) == 9

            out_geojson = tmp_path / "out_wl.geojson"
            exp_json = await session.call_tool(
                "mapgis_export_standard",
                {"input_path": str(wl_src), "output_path": str(out_geojson), "format": "geojson"},
            )
            assert exp_json.structured_content["status"] == "succeeded"
            assert len(gpd.read_file(out_geojson)) == 92

            out_shp = tmp_path / "out_wt.shp"
            exp_shp = await session.call_tool(
                "mapgis_export_standard",
                {"input_path": str(wt_src), "output_path": str(out_shp), "format": "shp"},
            )
            assert exp_shp.structured_content["status"] == "succeeded"
            assert len(gpd.read_file(out_shp)) == 113

            # Reproject standard output works
            out_4326 = tmp_path / "out_wp_4326.gpkg"
            reproj = await session.call_tool(
                "mapgis_reproject_layer",
                {"input_path": str(wp_src), "output_path": str(out_4326), "target_crs_params": {"epsg": 4326}},
            )
            assert reproj.structured_content["simulated"] is False
            assert reproj.structured_content["status"] == "succeeded"
            assert len(gpd.read_file(out_4326)) == 9

            # Reproject to native .wp now writes the native format atomically
            out_native_wp = tmp_path / "out.wp"
            reproj_native = await session.call_tool(
                "mapgis_reproject_layer",
                {"input_path": str(wp_src), "output_path": str(out_native_wp), "target_crs_params": {"epsg": 4326}},
            )
            assert reproj_native.structured_content["simulated"] is False
            assert reproj_native.structured_content["status"] == "succeeded"
            assert out_native_wp.is_file()
            native_header = out_native_wp.read_bytes()[:20]
            assert native_header[:4] == b"WMAP"
            assert native_header[4:8] == b"\x60D23"
            assert int.from_bytes(native_header[8:12], "little") == 2
            assert int.from_bytes(native_header[12:16], "little") == 657
            assert int.from_bytes(native_header[16:20], "little") == 16

            # Native attribute update (dry_run=True and dry_run=False -> new .WL)
            upd_dry = await session.call_tool(
                "mapgis_update_attributes",
                {"path": str(wl_src), "updates": [{"ent_id": 1, "fields": {"ID": 999}}], "dry_run": True},
            )
            assert upd_dry.structured_content["simulated"] is False
            assert upd_dry.structured_content["status"] == "succeeded"
            assert upd_dry.structured_content["data"]["dry_run"] is True
            assert upd_dry.structured_content["data"]["updated"] == 1

            wl_out = tmp_path / "00_图列_updated.WL"
            upd_real = await session.call_tool(
                "mapgis_update_attributes",
                {"path": str(wl_src), "output_path": str(wl_out), "updates": [{"ent_id": 1, "fields": {"ID": 999}}], "dry_run": False},
            )
            assert upd_real.structured_content["simulated"] is False
            assert upd_real.structured_content["status"] == "succeeded"
            assert upd_real.structured_content["data"]["dry_run"] is False
            assert upd_real.structured_content["data"]["updated"] == 1

            recheck = await session.call_tool(
                "mapgis_query_features",
                {"path": str(wl_out), "limit": 1, "offset": 0},
            )
            assert recheck.structured_content["data"]["features"][0]["attributes"]["ID"] == 999

            # Native attribute update on .WT (point) and .WP (polygon)
            wt_out = tmp_path / "01_图列_updated.WT"
            upd_wt = await session.call_tool(
                "mapgis_update_attributes",
                {"path": str(wt_src), "output_path": str(wt_out), "updates": [{"ent_id": 1, "fields": {"ID": 777}}], "dry_run": False},
            )
            assert upd_wt.structured_content["status"] == "succeeded"
            assert upd_wt.structured_content["data"]["updated"] == 1
            wt_recheck = await session.call_tool("mapgis_query_features", {"path": str(wt_out), "limit": 1, "offset": 0})
            assert wt_recheck.structured_content["data"]["features"][0]["attributes"]["ID"] == 777

            wp_out = tmp_path / "LDZOFBB002_updated.WP"
            upd_wp = await session.call_tool(
                "mapgis_update_attributes",
                {"path": str(wp_src), "output_path": str(wp_out), "updates": [{"ent_id": 1, "fields": {"ID": 555, "NAME": "测试区"}}], "dry_run": False},
            )
            assert upd_wp.structured_content["status"] == "succeeded"
            assert upd_wp.structured_content["data"]["updated"] == 1
            wp_recheck = await session.call_tool("mapgis_query_features", {"path": str(wp_out), "limit": 1, "offset": 0})
            assert wp_recheck.structured_content["data"]["features"][0]["attributes"]["ID"] == 555
            assert wp_recheck.structured_content["data"]["features"][0]["attributes"]["NAME"] == "测试区"

            topo = await session.call_tool(
                "mapgis_topology_check",
                {"path": str(wl_src), "rules": ["dangles"]},
            )
            assert topo.structured_content["simulated"] is False
            assert topo.structured_content["status"] == "succeeded"
            assert topo.structured_content["data"]["checked_rules"] == ["dangles"]
            assert isinstance(topo.structured_content["data"]["errors"], list)

            # Path outside workspace rejected with simulated=False
            outside = tmp_path.parent / f"{tmp_path.name}-outside.wl"
            outside.write_bytes(b"outside")
            escaped = await session.call_tool("mapgis_inspect_layer", {"path": str(outside.resolve())})
            assert escaped.structured_content["simulated"] is False
            assert escaped.structured_content["status"] == "failed"
            assert escaped.structured_content["error"]["code"] == "ERR_PATH_OUT_OF_WORKSPACE"

    after_hashes = {p.name: _sha256(p) for p in (wl_src, wt_src, wp_src)}
    assert after_hashes == before_hashes


@pytest.mark.asyncio
async def test_local_stdio_delete_features_route(tmp_path: Path) -> None:
    sample = SAMPLES_DIR / "01_图列.WT"
    sample_hash_before = _sha256(sample)
    wt_del = tmp_path / "01_图列_del.WT"
    shutil.copy2(sample, wt_del)

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mapgis_mcp.server", "--transport", "stdio"],
        env=_local_env([tmp_path]),
        cwd=ROOT,
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            before = await session.call_tool("mapgis_inspect_layer", {"path": str(wt_del)})
            before_count = before.structured_content["data"]["logical_feature_count"]
            assert before_count == 113

            deleted = await session.call_tool(
                "mapgis_delete_features",
                {"path": str(wt_del), "ent_ids": [1], "compact": True},
            )
            content = deleted.structured_content
            assert content["simulated"] is False
            assert content["status"] == "succeeded"
            assert content["backend"] == "pymapgis_native"
            assert content["data"]["deleted"] == 1
            assert content["data"]["skipped"] == 0
            assert content["data"]["compacted"] is True

            wt_out = wt_del.with_name(wt_del.stem + "_out" + wt_del.suffix)
            assert _sha256(wt_del) == _sha256(sample)
            assert wt_out.is_file()
            after = await session.call_tool("mapgis_inspect_layer", {"path": str(wt_out)})
            assert after.structured_content["data"]["logical_feature_count"] == before_count - 1

            status = await session.call_tool("mapgis_get_job_status", {"job_id": "nonexistent"})
            assert status.structured_content["simulated"] is False
            assert status.structured_content["status"] == "failed"
            assert status.structured_content["error"]["code"] == "ERR_INVALID_ARGUMENT"

    assert _sha256(sample) == sample_hash_before
