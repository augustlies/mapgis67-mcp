from __future__ import annotations

import asyncio
import hashlib
import math
import shutil
from pathlib import Path

import numpy as np
import pytest
from pymapgis import Reader
from shapely.geometry import LineString

from mapgis_mcp import analysis, contour_elevation_assigner
from mapgis_mcp.analysis import contour_assign_elevation
from mapgis_mcp.errors import MapGISError
from mapgis_mcp.native_writer import append_features, update_native_attributes
from mapgis_mcp.server import mapgis_contour_assign_elevation

COMPETITION_WL = Path(r"C:\Users\ASUS\Documents\ECUT\地质技能大赛考题-2026\地质图\等高线40M.WL")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_layer(path: Path):
    with Reader(path) as reader:
        return reader.geodataframe.copy()


@pytest.fixture
def make_layer(tmp_path):
    def create(*, heights=(10.0, 20.0, 30.0), extra=None, coordinates=None):
        path = tmp_path / "input.wl"
        coordinates = coordinates or [((index, -1), (index, 1)) for index in range(len(heights))]
        features = []
        for index, points in enumerate(coordinates):
            attributes = {"ID": np.int32(101 + index), "长度": 10.25 + index, "高程": np.float32(0)}
            if extra is not None:
                attributes["ELEV"] = np.float32(extra[index])
            features.append({"geometry_geojson": {"type": "LineString", "coordinates": points},
                             "attributes": attributes})
        append_features(path, path, features, create_if_missing=True)
        update_native_attributes(path, path, [
            {"ent_id": index + 1, "fields": {"高程": float(value) if value is not None else float("nan")}}
            for index, value in enumerate(heights)
        ], dry_run=False)
        return path
    return create


def test_auto_detects_elevation(make_layer, tmp_path):
    source = make_layer(heights=(10, None, 30))
    result = contour_assign_elevation(source, tmp_path / "out.wl", start_elevation=100, interval=20)
    assert result["elevation_field"] == "高程"
    assert result["nonnull_before"] == pytest.approx(2 / 3)
    assert result["nonnull_after"] == 1.0


def test_auto_falls_back_to_populated_elev(make_layer, tmp_path):
    source = make_layer(heights=(None, None, None), extra=(1, 2, 3))
    result = contour_assign_elevation(source, tmp_path / "out.wl", start_elevation=100, interval=20)
    assert result["elevation_field"] == "ELEV"
    assert list(read_layer(tmp_path / "out.wl")["ELEV"]) == [100, 120, 140]


def test_auto_fills_empty_elevation(make_layer, tmp_path):
    source = make_layer(heights=(None, None, None))
    result = contour_assign_elevation(source, tmp_path / "out.wl", start_elevation=100, interval=20)
    assert result["elevation_field"] == "高程"
    assert result["nonnull_before"] == 0.0
    assert result["nonnull_after"] == 1.0
    assert list(read_layer(tmp_path / "out.wl")["高程"]) == [100, 120, 140]


def test_reference_line_orders_contours(make_layer, tmp_path):
    source = make_layer(coordinates=[((2, -1), (2, 1)), ((0, -1), (0, 1)), ((1, -1), (1, 1))])
    result = contour_assign_elevation(source, tmp_path / "out.wl", start_elevation=100, interval=20,
                                      reference_line=[[-1, 0], [3, 0]])
    assert [item["elevation"] for item in result["series"]] == [140, 100, 120]
    assert list(read_layer(tmp_path / "out.wl")["高程"]) == [140, 100, 120]
    assert result["reference_line_used"] is True
    assert result["interpolated_count"] == 0


def test_no_reference_uses_feature_order(make_layer, tmp_path):
    source = make_layer()
    result = contour_assign_elevation(source, tmp_path / "out.wl", start_elevation=100, interval=20)
    assert result["series"] == [{"ent_id": 1, "elevation": 100.0},
                                {"ent_id": 2, "elevation": 120.0},
                                {"ent_id": 3, "elevation": 140.0}]
    assert result["reference_line_used"] is False


def test_non_intersecting_contour_is_interpolated(make_layer, tmp_path):
    source = make_layer(coordinates=[((0, -1), (0, 1)), ((1, 1), (1, 2)), ((2, -1), (2, 1))])
    result = contour_assign_elevation(source, tmp_path / "out.wl", start_elevation=100, interval=20,
                                      reference_line=[[-1, 0], [3, 0]])
    values = [item["elevation"] for item in result["series"]]
    assert all(math.isfinite(value) for value in values)
    assert values[1] == pytest.approx((values[0] + values[2]) / 2, abs=1e-6)
    assert result["interpolated_count"] == 1


def test_existing_output_requires_overwrite(make_layer, tmp_path):
    source = make_layer()
    output = tmp_path / "out.wl"
    output.write_bytes(b"existing output")
    with pytest.raises(MapGISError) as error:
        contour_assign_elevation(source, output, start_elevation=100, interval=20)
    assert error.value.code == "ERR_INVALID_ARGUMENT"
    assert output.read_bytes() == b"existing output"


def test_overwrite_backs_up_and_preserves_input(make_layer, tmp_path):
    source = make_layer()
    before_hash, before_mtime = digest(source), source.stat().st_mtime_ns
    output = tmp_path / "out.wl"
    output.write_bytes(b"previous output")
    result = contour_assign_elevation(source, output, start_elevation=100, interval=20, overwrite=True)
    assert Path(result["backup_path"]).read_bytes() == b"previous output"
    assert digest(source) == before_hash
    assert source.stat().st_mtime_ns == before_mtime
    assert not list(tmp_path.glob("*.tmp"))


def test_same_input_and_output_is_rejected(make_layer):
    source = make_layer()
    before_hash, before_mtime = digest(source), source.stat().st_mtime_ns
    with pytest.raises(MapGISError) as error:
        contour_assign_elevation(source, source, start_elevation=100, interval=20, overwrite=True)
    assert error.value.code == "ERR_INVALID_ARGUMENT"
    assert digest(source) == before_hash
    assert source.stat().st_mtime_ns == before_mtime


@pytest.mark.parametrize("interval", [0, float("nan"), float("inf"), -float("inf"), "invalid"])
def test_invalid_interval(make_layer, tmp_path, interval):
    with pytest.raises(MapGISError) as error:
        contour_assign_elevation(make_layer(), tmp_path / "out.wl", start_elevation=100, interval=interval)
    assert error.value.code == "ERR_INVALID_ARGUMENT"
    assert str(error.value) == "interval must be a non-zero finite number"
    assert not (tmp_path / "out.wl").exists()


def test_reference_requires_interval(make_layer, tmp_path):
    with pytest.raises(MapGISError) as error:
        contour_assign_elevation(make_layer(), tmp_path / "out.wl", start_elevation=100,
                                  reference_line=[[-1, 0], [3, 0]])
    assert error.value.code == "ERR_INVALID_ARGUMENT"


def test_dry_run_writes_nothing(make_layer, tmp_path):
    source = make_layer()
    before_hash = digest(source)
    output = tmp_path / "out.wl"
    result = contour_assign_elevation(source, output, start_elevation=100, interval=20, dry_run=True)
    assert result["dry_run"] is True
    assert result["updated"] == 3
    assert not output.exists()
    assert not output.with_name("out.wl.bak").exists()
    assert digest(source) == before_hash


def test_neighbouring_fields_are_unchanged(make_layer, tmp_path):
    source = make_layer()
    before = read_layer(source)
    output = tmp_path / "out.wl"
    contour_assign_elevation(source, output, start_elevation=100, interval=20)
    after = read_layer(output)
    assert list(before["ID"]) == list(after["ID"])
    assert all(math.isclose(left, right, rel_tol=1e-9) for left, right in zip(before["长度"], after["长度"]))


def test_no_parameters_preserves_existing_elevations(make_layer, tmp_path):
    source = make_layer()
    contour_assign_elevation(source, tmp_path / "out.wl")
    assert list(read_layer(tmp_path / "out.wl")["高程"]) == [10, 20, 30]


def test_explicit_field_matching_is_case_insensitive(make_layer, tmp_path):
    source = make_layer(extra=(1, 2, 3))
    result = contour_assign_elevation(source, tmp_path / "out.wl", elevation_field="elev",
                                      start_elevation=100, interval=-20)
    assert result["elevation_field"] == "ELEV"
    assert list(read_layer(tmp_path / "out.wl")["ELEV"]) == [100, 80, 60]


@pytest.mark.skipif(not COMPETITION_WL.is_file(), reason="Competition contour sample is unavailable")
def test_competition_sample_copy(tmp_path, monkeypatch):
    monkeypatch.delenv("MAPGIS_BACKEND", raising=False)
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    original_hash = digest(COMPETITION_WL)
    source = tmp_path / "contour_copy.wl"
    shutil.copy2(COMPETITION_WL, source)
    result = asyncio.run(mapgis_contour_assign_elevation(
        str(source), str(tmp_path / "assigned.wl"), start_elevation=100, interval=20,
        reference_line=[[7160, 60840], [7320, 60680]],
    ))
    assert result.status == "succeeded"
    assert result.simulated is False
    assert result.data.total == 234
    assert result.data.nonnull_after == 1.0
    assert digest(COMPETITION_WL) == original_hash
