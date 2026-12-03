from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest
from pymapgis.reader import Reader
from pymapgis.testing import testdata_path as pymapgis_testdata_path
from shapely.geometry import MultiPolygon, Polygon, mapping

from mapgis_mcp.errors import MapGISError
from mapgis_mcp.native_writer import append_features, delete_features


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_wp(tmp_path: Path) -> tuple[Path, str, Path]:
    sample = Path(pymapgis_testdata_path("LDZOFBB002.WP"))
    sample_hash = digest(sample)
    target = tmp_path / sample.name
    shutil.copy2(sample, target)
    return target, sample_hash, sample


def no_temp_files(tmp_path: Path) -> None:
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".") or p.suffix == ".tmp"]


def test_append_polygon_preserves_existing_features(tmp_path: Path) -> None:
    path, source_hash, sample = copy_wp(tmp_path)
    with Reader(path) as reader:
        before = reader.geodataframe.copy()
        count = len(before)
    geo = {"type": "Polygon", "coordinates": [[[700000, 4000000], [700010, 4000000], [700010, 4000010], [700000, 4000010], [700000, 4000000]]]}
    result = append_features(path, path, [{"geometry_geojson": geo, "attributes": {"ID": 999001}}])
    with Reader(path) as reader:
        after = reader.geodataframe
    assert result == {"appended": 1, "ent_ids": [count + 1], "created": False}
    assert len(after) == count + 1
    for i in range(count):
        assert abs(after.geometry.iloc[i].area - before.geometry.iloc[i].area) <= 1e-4
        assert after.geometry.iloc[i].bounds == pytest.approx(before.geometry.iloc[i].bounds, abs=1e-4)
        assert after.iloc[i]["ID"] == before.iloc[i]["ID"]
    assert after.geometry.iloc[-1].equals(Polygon(geo["coordinates"][0]))
    assert int(after.iloc[-1]["ID"]) == 999001
    assert digest(sample) == source_hash
    no_temp_files(tmp_path)


@pytest.mark.parametrize("geometry, attributes", [
    ({"type": "Point", "coordinates": [1, 2]}, {"ID": 9}),
    ({"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}, {"UNKNOWN": 1}),
])
def test_invalid_append_does_not_modify_file(tmp_path: Path, geometry: dict, attributes: dict) -> None:
    path, source_hash, sample = copy_wp(tmp_path)
    before = digest(path)
    with pytest.raises(MapGISError) as exc:
        append_features(path, path, [{"geometry_geojson": geometry, "attributes": attributes}])
    assert exc.value.code == "ERR_INVALID_ARGUMENT"
    assert digest(path) == before
    assert digest(sample) == source_hash
    no_temp_files(tmp_path)


@pytest.mark.parametrize("compact", [True, False])
def test_delete_polygon(tmp_path: Path, compact: bool) -> None:
    path, source_hash, sample = copy_wp(tmp_path)
    output = tmp_path / ("compact.WP" if compact else path.name)
    with Reader(path) as reader:
        before = reader.geodataframe.copy()
    row = 1
    ent_id = int(before.iloc[row]["ID"])
    result = delete_features(path, output, [ent_id], compact=compact)
    with Reader(output) as reader:
        after = reader.geodataframe
    assert result == {"deleted": 1, "skipped": 0, "compacted": compact}
    assert len(after) == len(before) - 1
    assert ent_id not in set(after["ID"].astype(int))
    for got in after.geometry:
        assert any(got.equals(original) for i, original in enumerate(before.geometry) if i != row)
    expected = before.drop(index=row).reset_index(drop=True)
    for column in ("ID", "FEATUREID", "NAME"):
        assert after[column].tolist() == expected[column].tolist()
    if compact:
        assert digest(path) != ""
        assert digest(path) == digest(sample) if path != sample else digest(path) == source_hash
    else:
        assert len(output.read_bytes()) == len(path.read_bytes())
    assert digest(sample) == source_hash
    no_temp_files(tmp_path)


def test_compact_delete_all_polygons_rejected(tmp_path: Path) -> None:
    path, source_hash, sample = copy_wp(tmp_path)
    with Reader(path) as reader:
        ids = [int(value) for value in reader.geodataframe["ID"]]
    before = digest(path)
    with pytest.raises(MapGISError) as exc:
        delete_features(path, path, ids, compact=True)
    assert exc.value.code == "ERR_INVALID_ARGUMENT"
    assert digest(path) == before
    assert digest(sample) == source_hash
    no_temp_files(tmp_path)


def test_append_complex_polygon_geometries_in_place(tmp_path: Path) -> None:
    path, source_hash, sample = copy_wp(tmp_path)
    with Reader(path) as reader:
        before = reader.geodataframe.copy()
    shell = [(700000, 4000000), (700020, 4000000), (700020, 4000020), (700000, 4000020), (700000, 4000000)]
    hole = [(700005, 4000005), (700010, 4000005), (700010, 4000010), (700005, 4000010), (700005, 4000005)]
    polygon = Polygon(shell, [hole])
    multi = MultiPolygon([
        Polygon([(700100, 4000000), (700110, 4000000), (700110, 4000010), (700100, 4000010), (700100, 4000000)]),
        Polygon([(700120, 4000020), (700130, 4000020), (700130, 4000030), (700120, 4000030), (700120, 4000020)]),
    ])
    result = append_features(path, features=[
        {"geometry_geojson": mapping(polygon), "attributes": {"ID": 999101}},
        {"geometry_geojson": mapping(multi), "attributes": {"ID": 999102}},
    ])
    with Reader(path) as reader:
        after = reader.geodataframe
    assert result == {"appended": 2, "ent_ids": [len(before) + 1, len(before) + 2], "created": False}
    assert len(after) == len(before) + 2
    appended_polygon = after.geometry.iloc[-2]
    assert len(appended_polygon.geoms[0].interiors if appended_polygon.geom_type == "MultiPolygon" else appended_polygon.interiors) == 1
    got_multi = after.geometry.iloc[-1]
    assert got_multi.area == pytest.approx(multi.area)
    assert got_multi.bounds == pytest.approx(multi.bounds)
    for column in before.columns:
        if column != "geometry":
            assert after[column].iloc[:len(before)].tolist() == before[column].tolist()
    assert digest(sample) == source_hash
    no_temp_files(tmp_path)


def test_featureid_gb18030_boundary_and_overflow(tmp_path: Path) -> None:
    path, source_hash, sample = copy_wp(tmp_path)
    geom = {"type": "Polygon", "coordinates": [[[700000, 4000000], [700001, 4000000], [700001, 4000001], [700000, 4000000]]]}
    exact = "中" * 40
    append_features(path, features=[{"geometry_geojson": geom, "attributes": {"FEATUREID": exact}}])
    with Reader(path) as reader:
        assert reader.geodataframe.iloc[-1]["FEATUREID"] == exact
    before = digest(path)
    with pytest.raises(MapGISError) as exc:
        append_features(path, features=[{"geometry_geojson": geom, "attributes": {"FEATUREID": "中" * 41}}])
    assert exc.value.code == "ERR_INVALID_ARGUMENT"
    assert digest(path) == before
    assert digest(sample) == source_hash
    no_temp_files(tmp_path)


@pytest.mark.parametrize("operation", ["append", "delete"])
def test_wp_replace_failure_is_atomic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str) -> None:
    path, source_hash, sample = copy_wp(tmp_path)
    before = digest(path)
    def fail_replace(_src: object, _dst: object) -> None:
        raise PermissionError("locked")
    monkeypatch.setattr("mapgis_mcp.native_writer.os.replace", fail_replace)
    with Reader(path) as reader:
        ident = int(reader.geodataframe.iloc[0]["ID"])
    with pytest.raises(PermissionError, match="locked"):
        if operation == "append":
            geom = {"type": "Polygon", "coordinates": [[[700000, 4000000], [700001, 4000000], [700001, 4000001], [700000, 4000000]]]}
            append_features(path, features=[{"geometry_geojson": geom, "attributes": {"ID": 999201}}])
        else:
            delete_features(path, ent_ids=[ident], compact=True)
    assert digest(path) == before
    assert digest(sample) == source_hash
    no_temp_files(tmp_path)


def test_wp_partial_writer_failure_is_atomic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import pymapgis.writer
    path, source_hash, sample = copy_wp(tmp_path)
    before = digest(path)
    def partial_write(_gdf: object, output: Path, **_kwargs: object) -> None:
        output.write_bytes(b"partial")
        raise RuntimeError("disk full")
    monkeypatch.setattr(pymapgis.writer, "write", partial_write)
    geom = {"type": "Polygon", "coordinates": [[[700000, 4000000], [700001, 4000000], [700001, 4000001], [700000, 4000000]]]}
    with pytest.raises(RuntimeError, match="disk full"):
        append_features(path, features=[{"geometry_geojson": geom, "attributes": {"ID": 999301}}])
    assert digest(path) == before
    assert digest(sample) == source_hash
    no_temp_files(tmp_path)


def test_wp_delete_mixed_and_unmatched_ids_are_unchanged(tmp_path: Path) -> None:
    path, source_hash, sample = copy_wp(tmp_path)
    with Reader(path) as reader:
        existing = int(reader.geodataframe.iloc[0]["ID"])
    partial = tmp_path / "partial.WP"
    result = delete_features(path, partial, [existing, 99999999], compact=True)
    assert result == {"deleted": 1, "skipped": 1, "compacted": True}
    unmatched = digest(path)
    result = delete_features(path, ent_ids=[99999999])
    assert result == {"deleted": 0, "skipped": 1, "compacted": False}
    assert digest(path) == unmatched
    assert digest(sample) == source_hash
    no_temp_files(tmp_path)
