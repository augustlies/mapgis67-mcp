from __future__ import annotations

import hashlib

import geopandas as gpd
import pytest
from pymapgis import write
from shapely.geometry import LineString

from mapgis_mcp.edge_match import edge_match
from mapgis_mcp.errors import MapGISError


def _line(path, lines, keys=None):
    data = {"ID": list(range(1, len(lines) + 1))}
    if keys is not None:
        data["key"] = keys
    frame = gpd.GeoDataFrame(data, geometry=[LineString(coords) for coords in lines])
    write(frame, path, geometry_type="LINE", make_valid=True, preserve_utm=True)
    return path


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_edge_match_detect_apply_and_source_immutable(tmp_path, monkeypatch):
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    a = _line(tmp_path / "a.wl", [[(0, 0), (1, 0)]], ["x"])
    b = _line(tmp_path / "b.wl", [[(1.3, 0), (2, 0)]], ["x"])
    before = [_sha(a), _sha(b)]
    found = edge_match([a, b], .5, key_field="key")
    assert found["matched"] >= 1
    assert found["pairs"][0]["distance"] == pytest.approx(.3)
    assert found["max_residual"] <= .5
    assert [_sha(a), _sha(b)] == before
    applied = edge_match([a, b], .5, tmp_path / "aligned", mode="apply", key_field="key")
    assert applied["output_dir"] == str((tmp_path / "aligned").resolve())
    assert applied["max_residual"] < 1e-6
    assert (tmp_path / "aligned" / "a.wl").is_file()
    assert (tmp_path / "aligned" / "b.wl").is_file()
    assert [_sha(a), _sha(b)] == before


def test_edge_match_zero_mismatch_and_validation(tmp_path):
    a = _line(tmp_path / "a.wl", [[(0, 0), (1, 0)]], ["a"])
    b = _line(tmp_path / "b.wl", [[(50, 0), (51, 0)]], ["b"])
    result = edge_match([a, b], .5)
    assert result["matched"] == 0 and result["max_residual"] == 0
    assert edge_match([a, b], 100, key_field="key")["attribute_mismatch"] >= 1
    for args in (([a], .5), ([a, b], 0), ([a, b], .5, None, "bad")):
        with pytest.raises(MapGISError) as exc:
            if len(args) == 4:
                edge_match(args[0], args[1], mode=args[3])
            else:
                edge_match(args[0], args[1])
        assert exc.value.code == "ERR_INVALID_ARGUMENT"
    with pytest.raises(MapGISError) as exc:
        edge_match([a, b], .5, mode="apply")
    assert exc.value.code == "ERR_INVALID_ARGUMENT"


def test_edge_match_output_overwrite_backup(tmp_path, monkeypatch):
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    a = _line(tmp_path / "a.wl", [[(0, 0), (1, 0)]])
    b = _line(tmp_path / "b.wl", [[(1.3, 0), (2, 0)]])
    out = tmp_path / "out"
    out.mkdir()
    _line(out / "a.wl", [[(8, 0), (9, 0)]])
    with pytest.raises(MapGISError) as exc:
        edge_match([a, b], .5, out, mode="apply")
    assert exc.value.code == "ERR_OUTPUT_EXISTS"
    edge_match([a, b], .5, out, mode="apply", overwrite=True)
    assert (out / "a.wl.bak").is_file()
