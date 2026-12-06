from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import geopandas as gpd
import pytest
from pymapgis import Reader, write
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon

from mapgis_mcp.errors import MapGISError
from mapgis_mcp.local_backend import _dispatch_sync

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "temp" / "p1_fixtures" / "minimal"

CJK = "\u4e2d\u6587"
CJK_A = "\u7532"
CJK_B = "\u4e19"


def _call(method: str, **params):
    return _dispatch_sync(method, params)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _read(path: Path) -> gpd.GeoDataFrame:
    with Reader(str(path)) as reader:
        return reader.geodataframe.copy()


def _assert_native_header(path: Path, signature: bytes, kind_code: int) -> None:
    header = path.read_bytes()[:20]
    assert header[:4] == b"WMAP"
    assert header[4:8] == signature, header.hex()
    assert int.from_bytes(header[8:12], "little") == kind_code, header.hex()
    assert int.from_bytes(header[12:16], "little") == 657, header.hex()
    assert int.from_bytes(header[16:20], "little") == 16, header.hex()


def _assert_no_temps(directory: Path) -> None:
    leftovers = sorted(path.name for path in directory.glob(".*.tmp*"))
    assert leftovers == [], leftovers


@pytest.fixture(scope="module", autouse=True)
def _fixtures_unchanged():
    names = ("rect3.WL", "ring.WP", "single_point.WT")
    before = {name: _sha256(FIXTURES / name) for name in names}
    yield
    after = {name: _sha256(FIXTURES / name) for name in names}
    assert before == after


@pytest.fixture()
def rect3_wl(tmp_path: Path) -> Path:
    target = tmp_path / "rect3.WL"
    shutil.copy2(FIXTURES / "rect3.WL", target)
    return target


@pytest.fixture()
def ring_wp(tmp_path: Path) -> Path:
    target = tmp_path / "ring.WP"
    shutil.copy2(FIXTURES / "ring.WP", target)
    return target


@pytest.fixture()
def attrs_wt(tmp_path: Path) -> Path:
    target = tmp_path / "attrs.wt"
    frame = gpd.GeoDataFrame(
        {"ID": [1, 2, 3], "name": [CJK_A, "", CJK_B], "score": [1.0, 10.0, 3.0]},
        geometry=[Point(0, 0), Point(1, 1), Point(2, 2)],
        crs=None,
    )
    write(frame, target)
    return target


def test_export_to_native_wp(rect3_wl: Path, tmp_path: Path) -> None:
    before = _sha256(rect3_wl)
    output = tmp_path / "rect3.wp"

    response = _call("mapgis.export_standard", input_path=str(rect3_wl), output_path=str(output))

    assert response["status"] == "succeeded"
    assert response["data"]["feature_count"] == 3
    assert response["data"]["converted_from"] == "line"
    _assert_native_header(output, b"\x60D23", 2)

    regions = _read(output)
    assert len(regions) == 3
    assert set(regions.geometry.geom_type) == {"Polygon"}
    assert regions.geometry.is_valid.all()

    assert _sha256(rect3_wl) == before
    _assert_no_temps(tmp_path)


def test_reproject_to_native(ring_wp: Path, tmp_path: Path) -> None:
    output = tmp_path / "ring_4326.wp"

    response = _call(
        "mapgis.reproject_layer",
        input_path=str(ring_wp),
        output_path=str(output),
        target_crs_params={"epsg": 4326},
        source_crs_override={"epsg": 3857},
    )

    assert response["status"] == "succeeded"
    before_bbox = response["data"]["before_bbox"]
    after_bbox = response["data"]["after_bbox"]
    assert before_bbox != after_bbox
    assert after_bbox[2] < 0.001  # metres -> degrees
    assert output.is_file()
    _assert_native_header(output, b"\x60D23", 2)
    assert len(_read(output)) == 1
    _assert_no_temps(tmp_path)


def test_import_standard_to_native(tmp_path: Path) -> None:
    source = tmp_path / "polys.geojson"
    frame = gpd.GeoDataFrame(
        {"ID": [1, 2]},
        geometry=[
            Polygon([(0.0, 0.0), (0.0, 2.0), (2.0, 2.0), (2.0, 0.0)]),
            Polygon([(3.0, 3.0), (3.0, 5.0), (5.0, 5.0), (5.0, 3.0)]),
        ],
        crs="EPSG:4326",
    )
    frame.to_file(source, driver="GeoJSON")
    output = tmp_path / "polys.wp"

    response = _call("mapgis.import_layer", input_path=str(source), output_path=str(output))

    assert response["status"] == "succeeded"
    assert response["data"]["source_format"] == "geojson"
    assert response["data"]["feature_count"] == 2
    _assert_native_header(output, b"\x60D23", 2)
    regions = _read(output)
    assert len(regions) == 2
    assert set(regions.geometry.geom_type) == {"Polygon"}
    _assert_no_temps(tmp_path)


def test_import_rejects_geometry_mismatch(tmp_path: Path) -> None:
    source = tmp_path / "polys.geojson"
    gpd.GeoDataFrame(
        {"ID": [1]},
        geometry=[Polygon([(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)])],
        crs="EPSG:4326",
    ).to_file(source, driver="GeoJSON")

    with pytest.raises(MapGISError) as excinfo:
        _call("mapgis.import_layer", input_path=str(source), output_path=str(tmp_path / "bad.wl"))
    assert excinfo.value.code == "ERR_INVALID_ARGUMENT"


def test_query_stats(attrs_wt: Path) -> None:
    stats = _call("mapgis.query_stats", input_path=str(attrs_wt), fields=["ID", "name"])

    assert stats["status"] == "succeeded"
    data = stats["data"]
    assert data["ID"] == {"count": 3, "null_count": 0, "distinct": 3, "min": 1, "max": 3, "mean": 2.0}
    assert data["name"]["count"] == 2
    assert data["name"]["null_count"] == 1
    assert data["name"]["distinct"] == 2
    assert "min" not in data["name"]

    filtered = _call("mapgis.query_stats", input_path=str(attrs_wt), fields=["ID"], where="ID > 1")
    assert filtered["data"]["ID"]["count"] == 2


def test_clean_attributes_gb18030(attrs_wt: Path, tmp_path: Path) -> None:
    output = tmp_path / "attrs_clean.wt"

    response = _call(
        "mapgis.clean_attributes",
        input_path=str(attrs_wt),
        output_path=str(output),
        rules={
            "name": {"op": "fill", "value": CJK},
            "score": {"op": "clamp", "min": 0, "max": 5},
        },
    )

    assert response["status"] == "succeeded"
    assert response["data"]["fields_cleaned"]["name"]["filled"] == 1
    _assert_native_header(output, b"\x60D22", 1)

    back = _read(output)
    assert list(back["name"]) == [CJK_A, CJK, CJK_B]
    assert list(back["score"]) == [1.0, 5.0, 3.0]

    with pytest.raises(MapGISError) as excinfo:
        _call(
            "mapgis.clean_attributes",
            input_path=str(attrs_wt),
            output_path=str(tmp_path / "too_long.wt"),
            rules={"name": {"op": "fill", "value": CJK * 200}},
        )
    assert excinfo.value.code == "ERR_INVALID_ARGUMENT"
    assert not (tmp_path / "too_long.wt").exists()
    _assert_no_temps(tmp_path)


def test_override_protection(attrs_wt: Path, tmp_path: Path) -> None:
    with pytest.raises(MapGISError) as clean_error:
        _call(
            "mapgis.clean_attributes",
            input_path=str(attrs_wt),
            output_path=str(attrs_wt),
            rules={"name": {"op": "fill", "value": CJK}},
        )
    assert clean_error.value.code == "ERR_INVALID_ARGUMENT"

    with pytest.raises(MapGISError) as geom_error:
        _call(
            "mapgis.update_geometry",
            input_path=str(attrs_wt),
            output_path=str(attrs_wt),
            updates=[{"ent_id": 1, "wkt": "POINT (9 9)"}],
        )
    assert geom_error.value.code == "ERR_INVALID_ARGUMENT"

    existing = tmp_path / "existing.wt"
    shutil.copy2(attrs_wt, existing)
    with pytest.raises(MapGISError) as exists_error:
        _call(
            "mapgis.clean_attributes",
            input_path=str(attrs_wt),
            output_path=str(existing),
            rules={"name": {"op": "fill", "value": CJK}},
        )
    assert exists_error.value.code == "ERR_INVALID_ARGUMENT"

    allowed = _call(
        "mapgis.clean_attributes",
        input_path=str(attrs_wt),
        output_path=str(existing),
        rules={"name": {"op": "fill", "value": CJK}},
        overwrite=True,
    )
    assert allowed["status"] == "succeeded"


def test_update_geometry(ring_wp: Path, tmp_path: Path) -> None:
    original_before = _sha256(ring_wp)
    source = _read(ring_wp)
    original = source.geometry.iloc[0]
    shifted = affinity.translate(original, xoff=100.0, yoff=50.0)
    output = tmp_path / "ring_moved.wp"

    response = _call(
        "mapgis.update_geometry",
        input_path=str(ring_wp),
        output_path=str(output),
        updates=[{"ent_id": 1, "wkt": shifted.wkt}],
    )

    assert response["status"] == "succeeded"
    assert response["data"]["updated"] == 1
    _assert_native_header(output, b"\x60D23", 2)

    moved = _read(output)
    assert len(moved) == 1
    assert [round(value, 6) for value in moved.total_bounds] == [100.0, 50.0, 110.0, 60.0]
    assert [round(value, 6) for value in original.bounds] == [0.0, 0.0, 10.0, 10.0]

    assert _sha256(ring_wp) == original_before
    _assert_no_temps(tmp_path)

# ---------------------------------------------------------------------------
# Write safety: save-as by default, backup before explicit in-place replace
# ---------------------------------------------------------------------------

CN_NAME = "\u540d\u79f0"


def _out_path(path: Path, index: int = 1) -> Path:
    stem = f"{path.stem}_out" if index == 1 else f"{path.stem}_out{index}"
    return path.with_name(f"{stem}{path.suffix}")


def _line_feature(ident: int) -> dict:
    return {
        "geometry_geojson": {"type": "LineString", "coordinates": [[0.0, 0.0], [4.0, 4.0]]},
        "attributes": {"ID": ident},
    }


WRITE_CALLS = {
    "update_attributes": lambda path, out, overwrite: _call(
        "mapgis.update_attributes",
        path=str(path),
        output_path=str(out),
        overwrite=overwrite,
        updates=[{"ent_id": 1, "fields": {"ID": 777}}],
        dry_run=False,
    ),
    "append_features": lambda path, out, overwrite: _call(
        "mapgis.append_features",
        path=str(path),
        output_path=str(out),
        overwrite=overwrite,
        features=[_line_feature(778)],
    ),
    "delete_features": lambda path, out, overwrite: _call(
        "mapgis.delete_features",
        path=str(path),
        output_path=str(out),
        overwrite=overwrite,
        ent_ids=[1],
        compact=True,
    ),
}


def test_update_attributes_default_writes_new_file(rect3_wl: Path) -> None:
    before = _sha256(rect3_wl)
    response = _call(
        "mapgis.update_attributes",
        path=str(rect3_wl),
        updates=[{"ent_id": 1, "fields": {"ID": 12345}}],
        dry_run=False,
    )
    target = _out_path(rect3_wl)
    assert response["status"] == "succeeded" and response["data"]["updated"] == 1
    assert target.is_file() and target.stat().st_size > 0
    assert _sha256(rect3_wl) == before
    assert int(_read(target)["ID"].iloc[0]) == 12345
    _assert_no_temps(rect3_wl.parent)


def test_default_output_sequence_on_collision(rect3_wl: Path) -> None:
    before = _sha256(rect3_wl)
    first, second = _out_path(rect3_wl, 1), _out_path(rect3_wl, 2)
    _call("mapgis.update_attributes", path=str(rect3_wl), updates=[{"ent_id": 1, "fields": {"ID": 1}}], dry_run=False)
    _call("mapgis.update_attributes", path=str(rect3_wl), updates=[{"ent_id": 1, "fields": {"ID": 2}}], dry_run=False)
    assert first.is_file() and second.is_file()
    assert first.read_bytes() != second.read_bytes()
    assert _sha256(rect3_wl) == before


def test_append_features_default_writes_new_file(rect3_wl: Path) -> None:
    before = _sha256(rect3_wl)
    response = _call("mapgis.append_features", path=str(rect3_wl), features=[_line_feature(4242)])
    target = _out_path(rect3_wl)
    assert response["status"] == "succeeded" and response["data"]["appended"] == 1
    assert _sha256(rect3_wl) == before
    assert len(_read(target)) == len(_read(rect3_wl)) + 1


def test_delete_features_default_writes_new_file(rect3_wl: Path) -> None:
    before = _sha256(rect3_wl)
    response = _call("mapgis.delete_features", path=str(rect3_wl), ent_ids=[1], compact=True)
    target = _out_path(rect3_wl)
    assert response["status"] == "succeeded" and response["data"]["deleted"] == 1
    assert _sha256(rect3_wl) == before
    assert len(_read(target)) == len(_read(rect3_wl)) - 1


@pytest.mark.parametrize("method", sorted(WRITE_CALLS))
def test_inplace_write_refused_without_overwrite(rect3_wl: Path, method: str) -> None:
    before = _sha256(rect3_wl)
    with pytest.raises(MapGISError) as excinfo:
        WRITE_CALLS[method](rect3_wl, rect3_wl, False)
    assert excinfo.value.code == "ERR_INVALID_ARGUMENT"
    assert "refusing to overwrite source layer in place" in excinfo.value.message
    assert _sha256(rect3_wl) == before
    assert not rect3_wl.with_name(rect3_wl.name + ".bak").exists()


@pytest.mark.parametrize("method", sorted(WRITE_CALLS))
def test_inplace_write_with_overwrite_creates_backup(rect3_wl: Path, method: str) -> None:
    before = _sha256(rect3_wl)
    response = WRITE_CALLS[method](rect3_wl, rect3_wl, True)
    backup = rect3_wl.with_name(rect3_wl.name + ".bak")
    assert response["status"] == "succeeded"
    assert backup.is_file()
    assert _sha256(backup) == before
    assert _sha256(rect3_wl) != before
    _assert_no_temps(rect3_wl.parent)


def test_existing_target_rejected_without_overwrite(rect3_wl: Path, tmp_path: Path) -> None:
    target = tmp_path / "taken.WL"
    shutil.copy2(rect3_wl, target)
    before = _sha256(target)
    with pytest.raises(MapGISError) as excinfo:
        _call("mapgis.update_attributes", path=str(rect3_wl), output_path=str(target), updates=[{"ent_id": 1, "fields": {"ID": 9}}], dry_run=False)
    assert excinfo.value.code == "ERR_INVALID_ARGUMENT"
    assert "already exists" in excinfo.value.message
    assert _sha256(target) == before


def test_dry_run_resolves_without_writing(rect3_wl: Path) -> None:
    before = _sha256(rect3_wl)
    response = _call("mapgis.update_attributes", path=str(rect3_wl), updates=[{"ent_id": 1, "fields": {"ID": 1}}])
    assert response["data"]["dry_run"] is True
    assert _sha256(rect3_wl) == before
    assert not _out_path(rect3_wl).exists()


# ---------------------------------------------------------------------------
# Native <-> standard bidirectional format matrix
# ---------------------------------------------------------------------------

WP_NAMES = ["\u7532\u533a", "\u4e59\u533a", "\u4e19\u533a"]
WL_NAMES = ["\u8def\u7ebf\u7532", "\u8def\u7ebf\u4e59", "\u8def\u7ebf\u4e19"]
WT_NAMES = ["ZK-01 \u94bb\u5b54", "ZK-02 \u94bb\u5b54", "ZK-03 \u94bb\u5b54"]


def _polygon_frame() -> gpd.GeoDataFrame:
    polygons = [
        Polygon([(0, 0), (0, 2), (2, 2), (2, 0)]),
        Polygon([(3, 3), (3, 5), (5, 5), (5, 3)]),
        Polygon([(6, 6), (6, 9), (9, 9), (9, 6)]),
    ]
    return gpd.GeoDataFrame({"ID": [1, 2, 3], CN_NAME: WP_NAMES}, geometry=polygons, crs="EPSG:4326")


def _line_frame() -> gpd.GeoDataFrame:
    lines = [LineString([(0, 0), (1, 1)]), LineString([(2, 2), (3, 4)]), LineString([(5, 5), (7, 6)])]
    return gpd.GeoDataFrame({"ID": [1, 2, 3], CN_NAME: WL_NAMES}, geometry=lines, crs="EPSG:4326")


def _point_frame() -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame({"ID": [1, 2, 3], CN_NAME: WT_NAMES}, geometry=[Point(0, 0), Point(1, 2), Point(3, 4)], crs="EPSG:4326")


def test_wp_to_geojson_readback(tmp_path: Path) -> None:
    source = tmp_path / "polys.wp"
    write(_polygon_frame(), source, preserve_utm=True)
    output = tmp_path / "polys.geojson"
    response = _call("mapgis.export_standard", input_path=str(source), output_path=str(output))
    assert response["status"] == "succeeded" and response["data"]["feature_count"] == 3
    back = gpd.read_file(output)
    assert len(back) == 3
    assert CN_NAME in back.columns and list(back[CN_NAME]) == WP_NAMES
    assert back.geometry.is_valid.all()
    _assert_no_temps(tmp_path)


def test_wp_to_gpkg_readback(tmp_path: Path) -> None:
    source = tmp_path / "polys.wp"
    write(_polygon_frame(), source, preserve_utm=True)
    output = tmp_path / "polys.gpkg"
    response = _call("mapgis.export_standard", input_path=str(source), output_path=str(output))
    assert response["status"] == "succeeded" and response["data"]["feature_count"] == 3
    back = gpd.read_file(output)
    assert len(back) == 3
    assert CN_NAME in back.columns and list(back[CN_NAME]) == WP_NAMES
    assert back.geometry.is_valid.all()
    _assert_no_temps(tmp_path)


def test_wl_to_shp_readback(tmp_path: Path) -> None:
    source = tmp_path / "lines.wl"
    write(_line_frame(), source)
    output = tmp_path / "lines.shp"
    response = _call("mapgis.export_standard", input_path=str(source), output_path=str(output))
    assert response["status"] == "succeeded" and response["data"]["feature_count"] == 3
    back = gpd.read_file(output, encoding="utf-8")
    assert len(back) == 3
    assert CN_NAME in back.columns and list(back[CN_NAME]) == WL_NAMES
    assert set(back.geometry.geom_type) == {"LineString"} and back.geometry.is_valid.all()
    _assert_no_temps(tmp_path)


def test_geojson_to_wp_readback(tmp_path: Path) -> None:
    source = tmp_path / "polys.geojson"
    _polygon_frame().to_file(source, driver="GeoJSON")
    output = tmp_path / "from_geojson.wp"
    response = _call("mapgis.import_layer", input_path=str(source), output_path=str(output))
    assert response["status"] == "succeeded" and response["data"]["feature_count"] == 3
    assert response["data"]["source_format"] == "geojson"
    _assert_native_header(output, b"\x60D23", 2)
    back = _read(output)
    assert len(back) == 3
    assert CN_NAME in back.columns and list(back[CN_NAME]) == WP_NAMES
    assert set(back.geometry.geom_type) == {"Polygon"} and back.geometry.is_valid.all()
    _assert_no_temps(tmp_path)


def test_gpkg_to_wl_readback(tmp_path: Path) -> None:
    source = tmp_path / "lines_src.gpkg"
    _line_frame().to_file(source, driver="GPKG", layer="lines_src")
    output = tmp_path / "from_gpkg.wl"
    response = _call("mapgis.import_layer", input_path=str(source), output_path=str(output))
    assert response["status"] == "succeeded" and response["data"]["feature_count"] == 3
    assert response["data"]["source_format"] == "gpkg"
    _assert_native_header(output, b"\x60D21", 0)
    back = _read(output)
    assert len(back) == 3
    assert CN_NAME in back.columns and list(back[CN_NAME]) == WL_NAMES
    assert set(back.geometry.geom_type) == {"LineString"} and back.geometry.is_valid.all()
    _assert_no_temps(tmp_path)


def test_shp_to_wt_readback(tmp_path: Path) -> None:
    source = tmp_path / "points_src.shp"
    _point_frame().to_file(source, driver="ESRI Shapefile", index=False, encoding="utf-8")
    output = tmp_path / "from_shp.wt"
    response = _call("mapgis.import_layer", input_path=str(source), output_path=str(output))
    assert response["status"] == "succeeded" and response["data"]["feature_count"] == 3
    assert response["data"]["source_format"] == "shp"
    _assert_native_header(output, b"\x60D22", 1)
    back = _read(output)
    assert len(back) == 3
    assert CN_NAME in back.columns and list(back[CN_NAME]) == WT_NAMES
    assert set(back.geometry.geom_type) == {"Point"} and back.geometry.is_valid.all()
    _assert_no_temps(tmp_path)
