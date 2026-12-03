from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest
from pymapgis.reader import Reader
from shapely.geometry import LineString, Point, shape

from mapgis_mcp.errors import MapGISError
from mapgis_mcp.native_writer import append_features

ROOT = Path(__file__).resolve().parents[1]
WT = ROOT / "sdk" / "samples" / "01_图列.WT"
WL = ROOT / "sdk" / "samples" / "00_图列.WL"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def feature(geometry: dict, **attributes: object) -> dict:
    return {"geometry_geojson": geometry, "attributes": attributes, "style": None}


def test_append_points_preserves_originals_and_source(tmp_path: Path) -> None:
    original_hash = digest(WT)
    path = tmp_path / WT.name
    shutil.copy2(WT, path)
    with Reader(path) as reader:
        before = reader.geodataframe.copy()
        original_count = len(before)
        field = "ID"
    additions = [feature({"type": "Point", "coordinates": [123456.25, 654321.5]}, ID=900001),
                 feature({"type": "Point", "coordinates": [123457.75, 654322.25]}, ID=900002)]
    result = append_features(path, path, additions)
    with Reader(path) as reader:
        after = reader.geodataframe
        assert len(after) == original_count + 2
        assert result == {"appended": 2, "ent_ids": [original_count + 1, original_count + 2], "created": False}
        for i in range(original_count):
            assert after.geometry.iloc[i].equals(before.geometry.iloc[i])
            assert after.iloc[i][field] == before.iloc[i][field]
        for i, expected in enumerate((900001, 900002), start=original_count):
            assert after.geometry.iloc[i].distance(Point(additions[i - original_count]["geometry_geojson"]["coordinates"])) <= 1e-6
            assert after.iloc[i][field] == expected
    assert digest(WT) == original_hash
    assert not list(tmp_path.glob("*.tmp"))


def test_append_line_to_separate_output(tmp_path: Path) -> None:
    original_hash = digest(WL)
    source = tmp_path / WL.name
    output = tmp_path / "appended.WL"
    shutil.copy2(WL, source)
    with Reader(source) as reader:
        before = reader.geodataframe.copy()
        count = len(before)
    geo = {"type": "LineString", "coordinates": [[100.0, 200.0], [103.5, 204.25], [110.0, 209.0]]}
    result = append_features(source, output, [feature(geo, ID=990001, 长度=14.5)])
    with Reader(output) as reader:
        after = reader.geodataframe
        assert len(after) == count + 1
        for i in range(count):
            assert after.geometry.iloc[i].equals(before.geometry.iloc[i])
            assert after.iloc[i]["ID"] == before.iloc[i]["ID"]
        actual = after.geometry.iloc[-1]
        assert len(actual.coords) == 3
        for got, expected in zip(actual.coords, geo["coordinates"]):
            assert abs(got[0] - expected[0]) <= 1e-6
            assert abs(got[1] - expected[1]) <= 1e-6
        assert result["ent_ids"] == [count + 1]
    assert digest(source) == original_hash
    assert digest(WL) == original_hash
    assert not list(tmp_path.glob("*.tmp"))


def test_unknown_field_does_not_modify_file(tmp_path: Path) -> None:
    path = tmp_path / WT.name
    shutil.copy2(WT, path)
    before = digest(path)
    with pytest.raises(MapGISError) as exc:
        append_features(path, path, [feature({"type": "Point", "coordinates": [1, 2]}, UNKNOWN=1)])
    assert exc.value.code == "ERR_INVALID_ARGUMENT"
    assert digest(path) == before


def test_create_new_point_layer(tmp_path: Path) -> None:
    source = tmp_path / "missing.WT"
    output = tmp_path / "created.WT"
    features = [feature({"type": "Point", "coordinates": [1.25, 2.5]}, ID=1),
                feature({"type": "Point", "coordinates": [3.0, 4.0]}, ID=2)]
    result = append_features(source, output, features, create_if_missing=True)
    assert result == {"appended": 2, "ent_ids": [1, 2], "created": True}
    with Reader(output) as reader:
        assert len(reader.geodataframe) == 2
        assert reader.geodataframe.geometry.iloc[0].distance(Point(1.25, 2.5)) <= 1e-6
    assert not list(tmp_path.glob("*.tmp"))
