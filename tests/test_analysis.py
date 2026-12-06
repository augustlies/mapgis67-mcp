from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import geopandas as gpd
import pytest
import shapely
from pymapgis import Reader, write

from mapgis_mcp.analysis import (
    ERR_CRS_MISMATCH,
    ERR_EMPTY_RESULT,
    build_regions_checked,
    buffer_layer,
    clip_layer,
    layer_statistics,
    overlay_layers,
    spatial_join,
)
from mapgis_mcp.errors import MapGISError
from mapgis_mcp.local_backend import _dispatch_sync

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "temp" / "p1_fixtures" / "minimal"
RECT3_SHA256 = "05A122401BB803F7631C55F35BEE2554849E4CC0B7D839D973FF8BB831C458B8"

USED_FIXTURES = (
    "ring.WP",
    "rect3.WL",
    "single_line.WL",
    "single_point.WT",
    "two_points.WT",
    "openline.WL",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _assert_relative(actual: float, expected: float, rel: float = 1e-9) -> None:
    assert abs(actual - expected) <= rel * max(1.0, abs(expected)), (actual, expected)


def _assert_header(path: Path, signature: bytes, kind_code: int) -> None:
    header = path.read_bytes()[:20]
    assert header[:4] == b"WMAP"
    assert header[4:8] == signature
    assert int.from_bytes(header[8:12], "little") == kind_code
    assert int.from_bytes(header[12:16], "little") == 657
    assert int.from_bytes(header[16:20], "little") == 16


def _assert_no_tmp(directory: Path) -> None:
    leftovers = sorted(str(path.name) for path in directory.glob("*.tmp*") if path.is_file())
    assert leftovers == [], leftovers


def _read(path: Path) -> gpd.GeoDataFrame:
    with Reader(str(path)) as reader:
        return reader.geodataframe.copy()


@pytest.fixture()
def fixtures(tmp_path: Path) -> dict[str, Path]:
    copied: dict[str, Path] = {}
    for name in USED_FIXTURES:
        target = tmp_path / name
        shutil.copy2(FIXTURES / name, target)
        copied[name] = target
    return copied


def test_buffer_positive_distance_creates_wp(tmp_path, fixtures):
    output = tmp_path / "buffer.wp"
    result = buffer_layer(fixtures["single_line.WL"], output, 5)

    assert output.is_file()
    assert result["output_feature_count"] > 0
    assert result["output_geometry_type"] == "polygon"
    assert result["input_feature_count"] == 1
    assert result["crs"] is None
    assert result["crs_warning"]
    _assert_header(output, b"`D23", 2)

    readback = _read(output)
    assert len(readback) > 0
    area = float(readback.area.sum())
    assert 1000.0 < area < 1100.0
    _assert_relative(area, 100.0 * 5.0 * 2.0 + 3.141592653589793 * 25.0, rel=1e-2)
    _assert_no_tmp(tmp_path)


def test_buffer_negative_distance_rejected(tmp_path, fixtures):
    with pytest.raises(MapGISError) as excinfo:
        buffer_layer(fixtures["single_line.WL"], tmp_path / "negative.wp", -1)
    assert excinfo.value.code == "ERR_INVALID_ARGUMENT"
    assert not (tmp_path / "negative.wp").exists()


def test_overlay_intersection_ring_with_itself(tmp_path, fixtures):
    output = tmp_path / "intersection.wp"
    result = overlay_layers(fixtures["ring.WP"], fixtures["ring.WP"], output, "intersection")

    assert result["overlay_operation"] == "intersection"
    assert result["input_feature_count_a"] == 1
    assert result["input_feature_count_b"] == 1
    assert result["output_feature_count"] == 1
    _assert_header(output, b"`D23", 2)
    _assert_relative(float(_read(output).area.sum()), 100.0)
    _assert_no_tmp(tmp_path)


def test_overlay_difference_self_is_empty(tmp_path, fixtures):
    output = tmp_path / "difference.wp"
    with pytest.raises(MapGISError) as excinfo:
        overlay_layers(fixtures["ring.WP"], fixtures["ring.WP"], output, "difference")
    assert excinfo.value.code == ERR_EMPTY_RESULT
    assert not output.exists()
    _assert_no_tmp(tmp_path)


def test_overlay_unknown_operation_rejected(tmp_path, fixtures):
    with pytest.raises(MapGISError) as excinfo:
        overlay_layers(fixtures["ring.WP"], fixtures["ring.WP"], tmp_path / "x.wp", "sym_difference")
    assert excinfo.value.code == "ERR_INVALID_ARGUMENT"


def test_clip_regions_by_ring(tmp_path, fixtures):
    regions = tmp_path / "rect3_regions.wp"
    build = build_regions_checked(fixtures["rect3.WL"], regions)
    assert build["regions_created"] == 3
    _assert_header(regions, b"`D23", 2)

    output = tmp_path / "clipped.wp"
    result = clip_layer(regions, fixtures["ring.WP"], output)
    assert result["input_feature_count"] == 3
    assert result["clipped_feature_count"] == 1
    assert result["removed_feature_count"] == 2
    _assert_header(output, b"`D23", 2)
    _assert_relative(float(_read(output).area.sum()), 100.0)
    _assert_no_tmp(tmp_path)


def test_layer_statistics_ring(tmp_path, fixtures):
    result = layer_statistics(fixtures["ring.WP"])
    assert result["feature_count"] == 1
    assert result["geometry_type"] == "polygon"
    _assert_relative(result["total_area"], 100.0)
    _assert_relative(result["total_length"], 40.0)
    assert result["crs"] is None
    assert result["crs_warning"]
    feature = result["per_feature"][0]
    assert feature["area"] == pytest.approx(100.0, rel=1e-9)
    assert feature["length"] == pytest.approx(40.0, rel=1e-9)
    assert feature["centroid_x"] == pytest.approx(5.0, abs=1e-6)
    assert feature["centroid_y"] == pytest.approx(5.0, abs=1e-6)
    extras = [path.name for path in tmp_path.iterdir() if path not in fixtures.values()]
    assert extras == []


def test_layer_statistics_point_and_line(tmp_path, fixtures):
    point_stats = layer_statistics(fixtures["single_point.WT"])
    assert point_stats["feature_count"] == 1
    assert point_stats["total_area"] == 0.0
    assert point_stats["total_length"] == 0.0
    assert point_stats["per_feature"][0]["centroid_x"] == pytest.approx(100.0, abs=1e-6)
    assert point_stats["per_feature"][0]["centroid_y"] == pytest.approx(200.0, abs=1e-6)

    line_stats = layer_statistics(fixtures["single_line.WL"], area=False)
    assert line_stats["total_area"] is None
    _assert_relative(line_stats["total_length"], 100.0)


def test_spatial_join_point_within_ring(tmp_path, fixtures):
    inside = gpd.GeoDataFrame(
        {"ID": [1], "name": ["P1"]},
        geometry=[shapely.Point(5.0, 5.0)],
        crs=None,
    )
    points = tmp_path / "inside.wt"
    write(inside, points, geometry_type="POINT")

    output = tmp_path / "joined.wt"
    result = spatial_join(points, fixtures["ring.WP"], output)
    assert result["predicate"] == "within"
    assert result["how"] == "inner"
    assert result["matched_count"] == 1
    assert result["unmatched_count"] == 0
    assert result["output_feature_count"] == 1
    assert result["attached_fields"]["ID"] == "poly_ID"
    _assert_header(output, b"`D22", 1)

    readback = _read(output)
    assert len(readback) == 1
    assert readback.geometry.iloc[0].x == pytest.approx(5.0, abs=1e-6)
    assert readback.geometry.iloc[0].y == pytest.approx(5.0, abs=1e-6)
    assert "poly_ID" in readback.columns
    _assert_no_tmp(tmp_path)


def test_spatial_join_left_keeps_unmatched_point(tmp_path, fixtures):
    output = tmp_path / "left.wt"
    result = spatial_join(fixtures["single_point.WT"], fixtures["ring.WP"], output, how="left")
    assert result["matched_count"] == 0
    assert result["unmatched_count"] == 1
    assert result["output_feature_count"] == 1
    assert len(_read(output)) == 1
    _assert_no_tmp(tmp_path)


def test_spatial_join_inner_without_match_is_empty(tmp_path, fixtures):
    with pytest.raises(MapGISError) as excinfo:
        spatial_join(fixtures["single_point.WT"], fixtures["ring.WP"], tmp_path / "none.wt")
    assert excinfo.value.code == ERR_EMPTY_RESULT
    assert not (tmp_path / "none.wt").exists()


def test_output_path_equals_input_rejected(tmp_path, fixtures):
    source = fixtures["ring.WP"]
    before = _sha256(source)
    with pytest.raises(MapGISError) as excinfo:
        overlay_layers(source, fixtures["rect3.WL"], source, "intersection")
    assert excinfo.value.code == "ERR_INVALID_ARGUMENT"
    assert _sha256(source) == before

    with pytest.raises(MapGISError) as excinfo:
        buffer_layer(source, source, 1)
    assert excinfo.value.code == "ERR_INVALID_ARGUMENT"
    assert _sha256(source) == before


def test_existing_output_requires_overwrite(tmp_path, fixtures):
    output = tmp_path / "existing.wp"
    buffer_layer(fixtures["single_line.WL"], output, 1)
    stamp = output.stat().st_mtime_ns
    with pytest.raises(MapGISError) as excinfo:
        buffer_layer(fixtures["single_line.WL"], output, 2)
    assert excinfo.value.code == "ERR_INVALID_ARGUMENT"
    assert output.stat().st_mtime_ns == stamp

    buffer_layer(fixtures["single_line.WL"], output, 2, overwrite=True)
    assert output.stat().st_mtime_ns != stamp


def test_openline_region_build_is_empty(tmp_path, fixtures):
    output = tmp_path / "openline.wp"
    with pytest.raises(MapGISError) as excinfo:
        build_regions_checked(fixtures["openline.WL"], output)
    assert excinfo.value.code == ERR_EMPTY_RESULT
    assert not output.exists()
    _assert_no_tmp(tmp_path)


def test_overlay_crs_mismatch_rejected(tmp_path):
    first = gpd.GeoDataFrame(
        {"ID": [1]},
        geometry=[shapely.box(500000, 3000000, 500100, 3000100)],
        crs="EPSG:32650",
    )
    second = gpd.GeoDataFrame(
        {"ID": [1]},
        geometry=[shapely.box(500050, 3000050, 500150, 3000150)],
        crs="EPSG:32651",
    )
    path_a = tmp_path / "zone50.wp"
    path_b = tmp_path / "zone51.wp"
    write(first, path_a, geometry_type="POLYGON", preserve_utm=True)
    write(second, path_b, geometry_type="POLYGON", preserve_utm=True)

    with pytest.raises(MapGISError) as excinfo:
        overlay_layers(path_a, path_b, tmp_path / "mismatch.wp", "intersection")
    assert excinfo.value.code == ERR_CRS_MISMATCH
    assert str(_read(path_a).crs) in excinfo.value.message
    assert str(_read(path_b).crs) in excinfo.value.message
    assert not (tmp_path / "mismatch.wp").exists()


def test_overlay_reprojects_with_target_crs(tmp_path):
    base = gpd.GeoDataFrame(
        {"ID": [1]},
        geometry=[shapely.box(500000, 3000000, 500100, 3000100)],
        crs="EPSG:32650",
    )
    geographic = gpd.GeoDataFrame(
        {"ID": [1]},
        geometry=[base.geometry.iloc[0]],
        crs="EPSG:32650",
    ).to_crs("EPSG:4326")
    path_a = tmp_path / "projected.wp"
    path_b = tmp_path / "geographic.wp"
    write(base, path_a, geometry_type="POLYGON", preserve_utm=True)
    write(geographic, path_b, geometry_type="POLYGON", preserve_utm=True)

    output = tmp_path / "reprojected.wp"
    result = overlay_layers(
        path_a,
        path_b,
        output,
        "intersection",
        target_crs_params={"epsg": 32650},
    )
    assert result["output_feature_count"] == 1
    assert result["crs"] is not None
    assert abs(float(_read(output).area.sum()) - 10000.0) < 1e-3
    _assert_no_tmp(tmp_path)


def test_buffer_dissolve_merges_overlapping_parts(tmp_path):
    overlapping = gpd.GeoDataFrame(
        {"ID": [1, 2]},
        geometry=[shapely.box(0, 0, 10, 10), shapely.box(5, 0, 15, 10)],
        crs=None,
    )
    source = tmp_path / "overlapping.wp"
    write(overlapping, source, geometry_type="POLYGON")

    plain = buffer_layer(source, tmp_path / "plain.wp", 1)
    merged = buffer_layer(source, tmp_path / "merged.wp", 1, dissolve=True)
    assert plain["output_feature_count"] == 2
    assert merged["output_feature_count"] == 1
    plain_area = float(_read(tmp_path / "plain.wp").area.sum())
    merged_area = float(_read(tmp_path / "merged.wp").area.sum())
    assert merged_area < plain_area
    _assert_no_tmp(tmp_path)


def test_wl_to_wp_regions_then_stats(tmp_path, fixtures):
    regions = tmp_path / "regions.wp"
    build = build_regions_checked(fixtures["rect3.WL"], regions)
    assert build["regions_created"] == 3
    stats = layer_statistics(regions)
    assert stats["feature_count"] == 3
    _assert_relative(stats["total_area"], 300.0)


def test_dispatch_branches_wire_through(tmp_path, fixtures):
    stats = _dispatch_sync("mapgis.stats", {"input_path": str(fixtures["ring.WP"])})
    assert stats["status"] == "succeeded"
    assert stats["backend"] == "pymapgis"
    _assert_relative(stats["data"]["total_area"], 100.0)

    buffer_out = tmp_path / "dispatch.wp"
    buffered = _dispatch_sync(
        "mapgis.buffer",
        {"input_path": str(fixtures["single_line.WL"]), "output_path": str(buffer_out), "distance": 2},
    )
    assert buffered["data"]["output_feature_count"] > 0

    joined = _dispatch_sync(
        "mapgis.spatial_join",
        {
            "points_path": str(fixtures["single_point.WT"]),
            "polygons_path": str(fixtures["ring.WP"]),
            "output_path": str(tmp_path / "dispatch.wt"),
            "how": "left",
        },
    )
    assert joined["data"]["matched_count"] == 0


def test_original_samples_unchanged(tmp_path, fixtures):
    before = _sha256(FIXTURES / "rect3.WL")
    assert before == RECT3_SHA256
    buffer_layer(fixtures["single_line.WL"], tmp_path / "sha.wp", 1)
    regions = build_regions_checked(fixtures["rect3.WL"], tmp_path / "sha_regions.wp")["output_wp_path"]
    clip_layer(regions, fixtures["ring.WP"], tmp_path / "sha_clip.wp")
    assert _sha256(FIXTURES / "rect3.WL") == before
    assert _sha256(FIXTURES / "ring.WP") == _sha256(fixtures["ring.WP"])
