from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from mapgis_mcp import analysis, profile_sampler
from mapgis_mcp.analysis import sample_profile
from mapgis_mcp.errors import MapGISError
from mapgis_mcp.native_writer import append_features, update_native_attributes
from mapgis_mcp.server import mapgis_sample_profile


COMPETITION_WL = Path(r"C:\Users\ASUS\Documents\ECUT\地质技能大赛考题-2026\地质图\等高线40M.WL")
PROFILE_LINE = [[0, 0], [2, 2]]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assert_increasing(result):
    distances = [point["distance"] for point in result["profile"]]
    assert len(distances) >= 2
    assert all(left < right for left, right in zip(distances, distances[1:]))
    assert result["strictly_increasing"] is True


@pytest.fixture
def make_layer(tmp_path):
    def create(heights=(100, 200, 300)):
        path = tmp_path / "input.wl"
        features = [
            {"geometry_geojson": {"type": "LineString", "coordinates": [[-1, index], [3, index]]},
             "attributes": {"ID": np.int32(index + 1), "长度": 4.0, "高程": np.float32(0),
                            "ELEV": np.float32(100 + index * 100)}}
            for index in range(len(heights))
        ]
        append_features(path, path, features, create_if_missing=True)
        update_native_attributes(path, path, [
            {"ent_id": index + 1, "fields": {"高程": float(height)}}
            for index, height in enumerate(heights)
        ], dry_run=False)
        return path
    return create


def test_auto_and_linear(make_layer, tmp_path):
    result = sample_profile(make_layer(), tmp_path / "out.json", profile_line=PROFILE_LINE,
                            method="linear", sample_count=5)
    assert result["elevation_field"] == "高程"
    assert result["sample_count"] == 5
    assert result["contour_count"] == result["cross_count"] == 3
    assert result["elevation_min"] == 100
    assert result["elevation_max"] == 300
    assert_increasing(result)


@pytest.mark.parametrize("options", [
    {"method": "spline"}, {"profile_line": [[0, 0]]},
    {"profile_line": [[0, 0], ["bad", 2]]},
    {"profile_line": [[0, 0], [float("inf"), 2]]},
    {"profile_line": [[0, 0], [0, 0]]},
    {"sample_count": 1}, {"sample_count": True}, {"sample_count": 5.0},
])
def test_invalid_arguments(make_layer, tmp_path, options):
    params = {"profile_line": PROFILE_LINE, **options}
    with pytest.raises(MapGISError) as error:
        sample_profile(make_layer(), tmp_path / "out.json", **params)
    assert error.value.code == "ERR_INVALID_ARGUMENT"
    if options.get("method") == "spline":
        assert all(method in str(error.value) for method in ("pchip", "linear", "cubic"))


def test_explicit_field_case_insensitive(make_layer, tmp_path):
    result = sample_profile(make_layer(), tmp_path / "out.json", profile_line=PROFILE_LINE,
                            elevation_field="eLeV")
    assert result["elevation_field"] == "ELEV"
    assert_increasing(result)


def test_unknown_field(make_layer, tmp_path):
    with pytest.raises(MapGISError) as error:
        sample_profile(make_layer(), tmp_path / "out.json", profile_line=PROFILE_LINE,
                       elevation_field="missing")
    assert error.value.code == "ERR_INVALID_ARGUMENT"
    assert "高程" in error.value.hint


def test_auto_requires_usable_field(make_layer, tmp_path, monkeypatch):
    from mapgis_mcp import elevation_field_detector

    monkeypatch.setattr(elevation_field_detector, "detect_elevation_field", lambda frame: None)
    with pytest.raises(MapGISError) as error:
        sample_profile(make_layer(), tmp_path / "out.json", profile_line=PROFILE_LINE)
    assert error.value.code == "ERR_INVALID_ARGUMENT"
    assert "非空率 ≥ 50%" in error.value.hint


def test_insufficient_finite_contours(make_layer, tmp_path):
    source = make_layer((100, float("nan"), float("inf")))
    with pytest.raises(MapGISError) as error:
        sample_profile(source, tmp_path / "out.json", profile_line=PROFILE_LINE, elevation_field="高程")
    assert error.value.code == "ERR_EMPTY_RESULT"


def test_no_intersections(make_layer, tmp_path):
    with pytest.raises(MapGISError) as error:
        sample_profile(make_layer(), tmp_path / "out.json", profile_line=[[10, 10], [20, 20]])
    assert error.value.code == "ERR_EMPTY_RESULT"


@pytest.mark.parametrize("method", ["pchip", "linear", "cubic"])
def test_methods_match_endpoints(make_layer, tmp_path, method):
    source = make_layer()
    result = sample_profile(source, tmp_path / "out.json", profile_line=PROFILE_LINE,
                            method=method, sample_count=9)
    linear = sample_profile(source, tmp_path / "linear.json", profile_line=PROFILE_LINE,
                            method="linear", sample_count=9)
    assert_increasing(result)
    assert result["profile"][0] == linear["profile"][0]
    assert result["profile"][-1] == linear["profile"][-1]


@pytest.mark.parametrize("heights", [(100, 100, 100), (100, 200, 200, 100), (200, 100, 100, 200)])
def test_pchip_plateau_no_overshoot(make_layer, tmp_path, heights):
    result = sample_profile(make_layer(heights), tmp_path / "out.json",
                            profile_line=[[0, 0], [2, len(heights) - 1]], sample_count=65)
    assert_increasing(result)
    if min(heights) == max(heights):
        assert all(point["elevation"] == heights[0] for point in result["profile"])
    else:
        assert all(min(heights) - 1e-12 <= point["elevation"] <= max(heights) + 1e-12
                   for point in result["profile"])


def test_backup_and_source_unchanged(make_layer, tmp_path):
    source = make_layer()
    before = (digest(source), source.stat().st_mtime_ns)
    output = tmp_path / "out.json"
    output.write_text("old output", encoding="utf-8")
    with pytest.raises(MapGISError) as error:
        sample_profile(source, output, profile_line=PROFILE_LINE)
    assert error.value.code == "ERR_INVALID_ARGUMENT"
    result = sample_profile(source, output, profile_line=PROFILE_LINE, overwrite=True)
    backup = Path(result["backup_path"])
    assert backup == output.with_name("out.json.bak")
    assert backup.read_text(encoding="utf-8") == "old output"
    with pytest.raises(MapGISError):
        sample_profile(source, source, profile_line=PROFILE_LINE, overwrite=True)
    assert (digest(source), source.stat().st_mtime_ns) == before
    assert not list(tmp_path.glob(".*.tmp"))


@pytest.mark.parametrize("points, message", [
    ([(0.0, 100.0), (0.0, 200.0)], "profile distances are not strictly increasing"),
    ([(1.0, 100.0), (0.0, 200.0)], "profile distances are not strictly increasing"),
    ([(0.0, 100.0), (1.0, float("nan"))], "finite"),
    ([(0.0, 100.0), (1.0,)], "pairs"),
])
def test_rejects_invalid_sampler_results(make_layer, tmp_path, monkeypatch, points, message):
    monkeypatch.setattr(profile_sampler, "sample_profile", lambda *args, **kwargs: points)
    output = tmp_path / "out.json"
    with pytest.raises(MapGISError) as error:
        sample_profile(make_layer(), output, profile_line=PROFILE_LINE)
    assert error.value.code == "ERR_INTERNAL"
    assert message in str(error.value)
    assert not output.exists()


def test_failed_publish_preserves_output(make_layer, tmp_path, monkeypatch):
    source = make_layer()
    before = (digest(source), source.stat().st_mtime_ns)
    output = tmp_path / "out.json"
    output.write_text("original", encoding="utf-8")

    def fail_replace(*args):
        raise OSError("publish failed")

    monkeypatch.setattr(analysis.os, "replace", fail_replace)
    with pytest.raises(OSError, match="publish failed"):
        sample_profile(source, output, profile_line=PROFILE_LINE, overwrite=True)
    assert output.read_text(encoding="utf-8") == "original"
    assert output.with_name("out.json.bak").read_text(encoding="utf-8") == "original"
    assert not list(tmp_path.glob(".*.tmp"))
    assert (digest(source), source.stat().st_mtime_ns) == before


def test_server_dispatch(make_layer, tmp_path, monkeypatch):
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    monkeypatch.delenv("MAPGIS_BACKEND", raising=False)
    result = asyncio.run(mapgis_sample_profile(
        str(make_layer()), str(tmp_path / "out.json"), profile_line=PROFILE_LINE, sample_count=5,
    ))
    assert result.status == "succeeded"
    assert result.simulated is False
    assert result.data.elevation_field == "高程"
    assert result.data.sample_count == 5
    assert result.data.strictly_increasing is True


@pytest.mark.skipif(not COMPETITION_WL.exists(), reason="Competition contour layer is unavailable")
def test_real_sample_copy(tmp_path):
    before = (digest(COMPETITION_WL), COMPETITION_WL.stat().st_mtime_ns)
    source = tmp_path / "contours.wl"
    shutil.copy2(COMPETITION_WL, source)
    copied_before = (digest(source), source.stat().st_mtime_ns)
    result = sample_profile(source, tmp_path / "profile.json",
                            profile_line=[[7160.0, 60680.0], [7320.0, 60840.0]])
    assert result["contour_count"] == 234
    assert result["sample_count"] >= 2
    assert result["strictly_increasing"] is True
    assert 0.0 <= result["elevation_min"] <= result["elevation_max"] <= 380.0
    assert_increasing(result)
    assert (digest(source), source.stat().st_mtime_ns) == copied_before
    assert (digest(COMPETITION_WL), COMPETITION_WL.stat().st_mtime_ns) == before


def test_output_formats(make_layer, tmp_path):
    source = make_layer()
    output = tmp_path / "out.json"
    result = sample_profile(source, output, profile_line=PROFILE_LINE)
    document = json.loads(output.read_text(encoding="utf-8"))
    assert document["profile"] == result["profile"]
    assert document["metadata"]["elevation_field"] == "高程"
    csv = tmp_path / "out.csv"
    sample_profile(source, csv, profile_line=PROFILE_LINE, sample_count=5)
    rows = csv.read_text(encoding="utf-8").splitlines()
    assert rows[0] == "distance,elevation"
    assert len(rows) == 6
    assert rows[1] == "0.000000,100.000000"
    with pytest.raises(MapGISError) as error:
        sample_profile(source, tmp_path / "out.txt", profile_line=PROFILE_LINE)
    assert error.value.code == "ERR_INVALID_ARGUMENT"
