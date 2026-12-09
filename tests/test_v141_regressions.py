from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
import struct
from pathlib import Path

import geopandas as gpd
from PIL import Image
from pymapgis import Reader, write
import pytest
from shapely.geometry import LineString, Point, Polygon

from mapgis_mcp import __version__, server
from mapgis_mcp.analysis import update_geometry
from mapgis_mcp.errors import MapGISError
from mapgis_mcp.mpj_parser import HEADER_SIZE, RECORD_SIZE, parse_mpj
from mapgis_mcp.native_writer import append_features, delete_features, update_native_attributes

ROOT = Path(__file__).resolve().parents[1]
SAMPLES_DIR = ROOT / "sdk" / "samples"
ALL_SAMPLES = sorted(
    path for path in SAMPLES_DIR.iterdir()
    if path.is_file() and path.suffix.lower() in {".wl", ".wt", ".wp"}
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize("sample", ALL_SAMPLES, ids=[p.name for p in ALL_SAMPLES])
@pytest.mark.asyncio
async def test_all_sdk_samples_readable_via_mcp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sample: Path,
) -> None:
    before = _sha256(sample)
    copied = tmp_path / sample.name
    shutil.copy2(sample, copied)
    monkeypatch.setenv("MAPGIS_BACKEND", "local")
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))

    info = await server.mapgis_inspect_layer(str(copied), backend="auto")
    assert info.status == "succeeded", (sample.name, info.error)
    assert info.data.logical_feature_count > 0

    query = await server.mapgis_query_features(
        str(copied), where=None, bbox=None, limit=10, offset=0, include_geometry=False,
    )
    assert query.status == "succeeded", (sample.name, query.error)
    ent_ids = [feat.ent_id for feat in query.data.features]
    assert len(ent_ids) == len(set(ent_ids)), f"{sample.name} emitted duplicate ent_ids: {ent_ids}"
    assert all(eid >= 1 for eid in ent_ids)

    stats = await server.mapgis_stats(str(copied))
    assert stats.status == "succeeded", (sample.name, stats.error)
    assert stats.data.feature_count == info.data.logical_feature_count
    assert _sha256(sample) == before


@pytest.mark.asyncio
async def test_ent_id_consistency_duplicates_zero_and_permuted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MAPGIS_BACKEND", "local")
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))

    # 1. Duplicate ID=370 in 00_图列.WL and ID=0 in 03_PM.WT
    wl_copy = tmp_path / "00_图列.WL"
    wt_copy = tmp_path / "03_PM.WT"
    shutil.copy2(SAMPLES_DIR / "00_图列.WL", wl_copy)
    shutil.copy2(SAMPLES_DIR / "03_PM.WT", wt_copy)

    q_wl = await server.mapgis_query_features(str(wl_copy), where=None, bbox=None, limit=5, offset=0, include_geometry=False)
    assert [f.ent_id for f in q_wl.data.features] == [1, 2, 3, 4, 5]

    q_wt = await server.mapgis_query_features(str(wt_copy), where=None, bbox=None, limit=5, offset=0, include_geometry=False)
    assert [f.ent_id for f in q_wt.data.features] == [1, 2, 3, 4, 5]

    del_wt = await server.mapgis_delete_features(str(wt_copy), ent_ids=[2], compact=True)
    assert del_wt.status == "succeeded" and del_wt.data.deleted == 1

    # Ambiguous ID=370 must be rejected instead of silently mutating row 0
    with pytest.raises(MapGISError) as exc:
        delete_features(wl_copy, tmp_path / "ambig.WL", [370])
    assert exc.value.code == "ERR_INVALID_ARGUMENT"
    assert "Ambiguous" in exc.value.message

    with pytest.raises(MapGISError) as exc2:
        update_native_attributes(wl_copy, tmp_path / "ambig2.WL", [{"ent_id": 370, "fields": {"ID": 1}}], dry_run=False)
    assert exc2.value.code == "ERR_INVALID_ARGUMENT"

    # 2. Permuted IDs [2, 1]: query ent_id=2 must target row 1 (which has ID=1), not row 0!
    perm = tmp_path / "perm.wt"
    write(
        gpd.GeoDataFrame({"ID": [2, 1], "NAME": ["first", "second"]}, geometry=[Point(0, 0), Point(10, 10)]),
        perm,
    )
    q_perm = await server.mapgis_query_features(str(perm), where=None, bbox=None, limit=10, offset=0, include_geometry=False)
    second_ent_id = next(f.ent_id for f in q_perm.data.features if f.attributes["NAME"] == "second")
    assert second_ent_id == 2
    upd_perm = await server.mapgis_update_attributes(
        str(perm),
        updates=[server.AttributeUpdate(ent_id=second_ent_id, fields={"NAME": "updated_second"})],
        dry_run=False,
    )
    assert upd_perm.status == "succeeded"
    perm_out = tmp_path / "perm_out.wt"
    q_after = await server.mapgis_query_features(str(perm_out), where=None, bbox=None, limit=10, offset=0, include_geometry=False)
    names = {f.ent_id: f.attributes["NAME"] for f in q_after.data.features}
    assert names == {1: "first", 2: "updated_second"}

    # update_geometry with ambiguous ID must also reject instead of picking first match
    with pytest.raises(MapGISError) as exc3:
        update_geometry(wl_copy, tmp_path / "ambig_geom.WL", [{"ent_id": 370, "wkt": "LINESTRING (0 0, 1 1)"}])
    assert exc3.value.code == "ERR_INVALID_ARGUMENT"


@pytest.mark.asyncio
async def test_soft_delete_and_append_roundtrip_across_all_types(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MAPGIS_BACKEND", "local")
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))

    # .wl soft-delete -> inspect -> query -> update remaining slot -> skip deleted slot
    wl = tmp_path / "lines.wl"
    write(
        gpd.GeoDataFrame(
            {"ID": [10, 20, 30], "LABEL": ["a", "b", "c"]},
            geometry=[LineString([(0, 0), (1, 1)]), LineString([(2, 2), (3, 3)]), LineString([(4, 4), (5, 5)])],
        ),
        wl,
    )
    wl_soft = tmp_path / "lines_soft.wl"
    d_res = await server.mapgis_delete_features(str(wl), ent_ids=[2], compact=False, output_path=str(wl_soft))
    assert d_res.status == "succeeded" and d_res.data.deleted == 1 and d_res.data.compacted is False

    info = await server.mapgis_inspect_layer(str(wl_soft), backend="auto")
    assert info.status == "succeeded"
    assert info.data.logical_feature_count == 2
    assert info.data.physical_slot_count == 3
    assert info.data.soft_deleted_count == 1

    q = await server.mapgis_query_features(str(wl_soft), where=None, bbox=None, limit=10, offset=0, include_geometry=False)
    assert [(f.ent_id, f.attributes["LABEL"]) for f in q.data.features] == [(1, "a"), (3, "c")]

    # Updating slot 3 must update "c", and passing already-deleted slot 2 must skip
    wl_upd = tmp_path / "lines_soft_upd.wl"
    u_res = await server.mapgis_update_attributes(
        str(wl_soft),
        updates=[
            server.AttributeUpdate(ent_id=3, fields={"LABEL": "c_new"}),
            server.AttributeUpdate(ent_id=2, fields={"LABEL": "ghost"}),
        ],
        output_path=str(wl_upd),
        dry_run=False,
    )
    assert u_res.status == "succeeded"
    assert u_res.data.updated == 1 and u_res.data.skipped == 1
    q2 = await server.mapgis_query_features(str(wl_upd), where=None, bbox=None, limit=10, offset=0, include_geometry=False)
    assert [(f.ent_id, f.attributes["LABEL"]) for f in q2.data.features] == [(1, "a"), (3, "c_new")]

    # Append -> inspect/query must succeed (active flags and header @260 updated)
    wl_app = tmp_path / "lines_app.wl"
    app_res = append_features(
        wl,
        wl_app,
        [{"geometry_geojson": {"type": "LineString", "coordinates": [[6, 6], [7, 7]]}, "attributes": {"ID": 40, "LABEL": "d"}}],
    )
    assert app_res["appended"] == 1
    app_info = await server.mapgis_inspect_layer(str(wl_app), backend="auto")
    assert app_info.status == "succeeded" and app_info.data.logical_feature_count == 4

    # .wp soft-delete -> inspect shows physical_slot_count & soft_deleted_count, update targets right slot
    wp = tmp_path / "polys.wp"
    write(
        gpd.GeoDataFrame(
            {"ID": [10, 20, 30], "NAME": ["p1", "p2", "p3"]},
            geometry=[
                Polygon([(0, 0), (1, 0), (1, 1), (0, 1)]),
                Polygon([(2, 0), (3, 0), (3, 1), (2, 1)]),
                Polygon([(4, 0), (5, 0), (5, 1), (4, 1)]),
            ],
        ),
        wp,
        preserve_utm=True,
    )
    wp_soft = tmp_path / "polys_soft.wp"
    wp_del = await server.mapgis_delete_features(str(wp), ent_ids=[2], compact=False, output_path=str(wp_soft))
    assert wp_del.status == "succeeded"
    wp_info = await server.mapgis_inspect_layer(str(wp_soft), backend="auto")
    assert wp_info.data.logical_feature_count == 2
    assert wp_info.data.physical_slot_count == 3
    assert wp_info.data.soft_deleted_count == 1
    wp_q = await server.mapgis_query_features(str(wp_soft), where=None, bbox=None, limit=10, offset=0, include_geometry=False)
    assert [(f.ent_id, f.attributes["NAME"]) for f in wp_q.data.features] == [(1, "p1"), (3, "p3")]
    wp_upd = tmp_path / "polys_soft_upd.wp"
    wp_u = await server.mapgis_update_attributes(
        str(wp_soft),
        updates=[server.AttributeUpdate(ent_id=3, fields={"NAME": "p3_new"})],
        output_path=str(wp_upd),
        dry_run=False,
    )
    assert wp_u.status == "succeeded" and wp_u.data.updated == 1
    wp_q2 = await server.mapgis_query_features(str(wp_upd), where=None, bbox=None, limit=10, offset=0, include_geometry=False)
    assert [(f.ent_id, f.attributes["NAME"]) for f in wp_q2.data.features] == [(1, "p1"), (3, "p3_new")]


@pytest.mark.asyncio
async def test_workspace_sandbox_enforced_across_nested_and_dir_tools(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ws = tmp_path / "ws"
    outside = tmp_path / "outside"
    ws.mkdir()
    outside.mkdir()
    monkeypatch.setenv("MAPGIS_BACKEND", "local")
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(ws))

    out_img = outside / "secret.png"
    Image.new("RGB", (10, 10), "red").save(out_img)
    out_json = outside / "profile.json"
    out_json.write_text(json.dumps([[0.0, 10.0], [10.0, 20.0]]), encoding="utf-8")
    out_cln = outside / "colors.cln"
    out_cln.write_text('{"Qhl": "#123456"}', encoding="utf-8")
    out_layer = outside / "secret.wl"
    write(gpd.GeoDataFrame({"ID": [1]}, geometry=[LineString([(0, 0), (1, 1)])]), out_layer)

    r_rep = await server.mapgis_generate_report(
        sections=[{"type": "image", "path": str(out_img)}],
        output_path=str(ws / "r.docx"),
    )
    assert r_rep.status == "failed" and r_rep.error.code == "ERR_PATH_OUT_OF_WORKSPACE"

    r_lay = await server.mapgis_layout_export(
        layout={"elements": [{"type": "map_frame", "layers": [str(out_layer)], "bbox": [0, 0, 2, 2]}]},
        output_path=str(ws / "l.png"),
    )
    assert r_lay.status == "failed" and r_lay.error.code == "ERR_PATH_OUT_OF_WORKSPACE"

    r_lay_img = await server.mapgis_layout_export(
        layout={"elements": [{"type": "image", "path": str(out_img), "x_mm": 10, "y_mm": 10}]},
        output_path=str(ws / "l2.png"),
    )
    assert r_lay_img.status == "failed" and r_lay_img.error.code == "ERR_PATH_OUT_OF_WORKSPACE"

    r_prof = await server.mapgis_profile_render(
        profile_data=str(out_json),
        output_path=str(ws / "p.png"),
    )
    assert r_prof.status == "failed" and r_prof.error.code == "ERR_PATH_OUT_OF_WORKSPACE"

    r_chart = await server.mapgis_generate_layer_chart(
        layers=[{"code": "Qhl", "name": "第四系", "lithology": "砂土", "thickness": 5.0}],
        output_path=str(ws / "c.png"),
        legend_source=str(out_cln),
    )
    assert r_chart.status == "failed" and r_chart.error.code == "ERR_PATH_OUT_OF_WORKSPACE"

    # MPJ inside workspace pointing to absolute layer outside workspace must not read outside
    mpj_data = bytearray(HEADER_SIZE + RECORD_SIZE)
    mpj_data[:8] = b"WMAP`D2:"
    struct.pack_into("<H", mpj_data, 12, 1)
    struct.pack_into("<H", mpj_data, HEADER_SIZE, 0)
    encoded_path = str(out_layer).encode("gb18030") + b"\x00\x00"
    mpj_data[HEADER_SIZE + 2:HEADER_SIZE + 2 + len(encoded_path)] = encoded_path
    mpj_path = ws / "escape.MPJ"
    mpj_path.write_bytes(mpj_data)

    assert parse_mpj(mpj_path)["layers"][0]["status"] == "missing"
    r_clip = await server.mapgis_project_clip(
        mpj_path=str(mpj_path),
        clip_geometry="POLYGON ((0 0, 10 0, 10 10, 0 10, 0 0))",
        output_dir=str(ws / "clipped"),
    )
    assert r_clip.status == "succeeded"
    assert r_clip.data.succeeded == 0 and r_clip.data.skipped == 1


@pytest.mark.asyncio
async def test_local_async_topology_jobs_and_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MAPGIS_BACKEND", "local")
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    assert server.server.version == __version__ == "1.4.1"

    wl = tmp_path / "rect3.WL"
    shutil.copy2(ROOT / "temp" / "p1_fixtures" / "minimal" / "rect3.WL", wl)

    chk = await server.mapgis_topology_check(str(wl), rules=["dangles"], tolerance=0.0, async_mode=True)
    assert chk.status == "pending" and chk.data.job_id
    for _ in range(50):
        st = await server.mapgis_get_job_status(chk.data.job_id)
        if st.data.status in {"succeeded", "failed"}:
            break
        await asyncio.sleep(0.02)
    assert st.status == "succeeded" and st.data.status == "succeeded" and st.data.progress == 100

    out_wp = tmp_path / "async_out.wp"
    bld = await server.mapgis_topology_build_regions(
        str(wl), str(out_wp), auto_clip=True, min_line_length=0.0, async_mode=True,
    )
    assert bld.status == "pending" and bld.data.job_id
    for _ in range(50):
        st2 = await server.mapgis_get_job_status(bld.data.job_id)
        if st2.data.status in {"succeeded", "failed"}:
            break
        await asyncio.sleep(0.02)
    assert st2.status == "succeeded" and st2.data.status == "succeeded"
    assert st2.data.output_path == str(out_wp.resolve())
    assert out_wp.is_file()
    with Reader(str(out_wp)) as r:
        assert len(r.geodataframe) == 3
