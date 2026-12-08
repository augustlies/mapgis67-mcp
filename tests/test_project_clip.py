from __future__ import annotations

import hashlib
from pathlib import Path
import os

import geopandas as gpd
import pytest
from pymapgis import Reader, write
from shapely.geometry import LineString, Point, Polygon

from mapgis_mcp.analysis import project_clip
from mapgis_mcp.errors import MapGISError
from mapgis_mcp.mpj_parser import HEADER_SIZE, RECORD_SIZE


def _write_mpj(tmp_path: Path, layers: list[tuple[int, str, str]]) -> Path:
    import struct

    data = bytearray(HEADER_SIZE + RECORD_SIZE * len(layers))
    data[:8] = b"WMAP`D2:"
    struct.pack_into("<H", data, 12, len(layers))
    struct.pack_into("<4d", data, 14, 0, 0, 10, 10)
    for index, (type_code, short_path, long_path) in enumerate(layers):
        offset = HEADER_SIZE + RECORD_SIZE * index
        struct.pack_into("<H", data, offset, type_code)
        paths = short_path.encode("gb18030") + b"\x00" + long_path.encode("gb18030") + b"\x00"
        data[offset + 2:offset + 2 + len(paths)] = paths
    result = tmp_path / "project.MPJ"
    result.write_bytes(data)
    return result


def _write_layer(path: Path, geometries, geometry_type: str) -> None:
    write(gpd.GeoDataFrame({"ID": list(range(len(geometries)))}, geometry=geometries), path,
          geometry_type=geometry_type)


@pytest.fixture
def sample_project(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    line = tmp_path / "lines.WL"
    point = tmp_path / "points.WT"
    region = tmp_path / "regions.WP"
    _write_layer(line, [LineString([(-2, 1), (2, 1)]), LineString([(2, 2), (3, 3)])], "LINE")
    _write_layer(point, [Point(0, 0), Point(0.5, 0.5), Point(3, 3)], "POINT")
    _write_layer(region, [Polygon([(-2, -2), (2, -2), (2, 2), (-2, 2)])], "POLYGON")
    mpj = _write_mpj(tmp_path, [(0, r".\lines.WL", ""), (1, r".\points.WT", ""), (2, r".\regions.WP", "")])
    return mpj, [line, point, region]


def test_project_clip_all_geometry_types_and_source_read_only(sample_project, tmp_path: Path, monkeypatch) -> None:
    mpj, sources = sample_project
    monkeypatch.delenv("MAPGIS_MCP_WORKSPACES", raising=False)
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in [mpj, *sources]}
    clip = Polygon([(-1, -1), (1, -1), (1, 1), (-1, 1)])
    result = project_clip(mpj, list(clip.exterior.coords), tmp_path / "out")
    assert result["total"] == 3
    assert result["succeeded"] == 3
    assert all(layer["feature_count"] > 0 for layer in result["layers"])
    assert result["layers"][0]["feature_count"] < 2
    assert result["layers"][1]["feature_count"] < 3
    assert result["layers"][2]["feature_count"] == 1
    for layer in result["layers"]:
        with Reader(layer["output_path"]) as reader:
            assert all(clip.covers(geometry) for geometry in reader.geodataframe.geometry)
            if layer["type"] == "region":
                assert reader.geodataframe.geometry.iloc[0].area < 16
    assert all(hashlib.sha256(path.read_bytes()).hexdigest() == digest for path, digest in before.items())


def test_project_clip_failure_isolated_and_overwrite_backup(sample_project, tmp_path: Path, monkeypatch) -> None:
    mpj, sources = sample_project
    monkeypatch.delenv("MAPGIS_MCP_WORKSPACES", raising=False)
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    output_dir = tmp_path / "out"
    clip = [[-1, -1], [1, -1], [1, 1], [-1, 1]]
    first = project_clip(mpj, clip, output_dir)
    assert first["succeeded"] == 3
    invalid_output = tmp_path / "file"
    invalid_output.write_bytes(b"not a directory")
    with pytest.raises(MapGISError) as caught:
        project_clip(mpj, clip, invalid_output)
    assert caught.value.code == "ERR_PATH_INVALID"
    sources[0].write_bytes(b"broken")
    isolated = project_clip(mpj, clip, tmp_path / "isolated")
    assert isolated["failed"] == 1
    assert isolated["succeeded"] == 2
    repeated = project_clip(mpj, clip, output_dir)
    assert repeated["failed"] == 3
    existing = [layer for layer in repeated["layers"] if layer["name"] != "lines.WL"]
    assert all("ERR_OUTPUT_EXISTS" in layer["error"] for layer in existing)
    replaced = project_clip(mpj, clip, output_dir, overwrite=True)
    assert replaced["succeeded"] == 2
    assert (output_dir / "points.WT.bak").is_file()


@pytest.mark.parametrize("geometry", [[], [[0, 0], [1, 1]], "POINT (0 0)"])
def test_project_clip_rejects_invalid_geometry(sample_project, tmp_path: Path, geometry) -> None:
    with pytest.raises(MapGISError) as caught:
        project_clip(sample_project[0], geometry, tmp_path / "out")
    assert caught.value.code == "ERR_INVALID_ARGUMENT"
