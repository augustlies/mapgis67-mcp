from __future__ import annotations

import hashlib

import geopandas as gpd
import pytest
from pymapgis import Reader, write
from shapely.geometry import LineString

from mapgis_mcp import analysis
from mapgis_mcp.attribute_table import write_wat
from mapgis_mcp.errors import MapGISError


def make_layer(path, keys=None, **columns):
    keys = ["甲", "乙", "丙"] if keys is None else keys
    frame = gpd.GeoDataFrame(
        {"NAME": keys, **columns},
        geometry=[LineString([(index * 2, 0), (index * 2 + 1, 1)]) for index in range(len(keys))],
        crs="EPSG:4326",
    )
    write(frame, str(path))
    return frame


def make_table(path, rows=None):
    fields = [{"name": name, "type": "str", "length": 30, "decimals": 0} for name in ("CODE", "PROV", "EXTRA", "OTHER")]
    write_wat(path, fields, rows if rows is not None else [["甲", "江西", "一", "a"], ["乙", "湖南", "二", "b"], ["丁", "湖北", "三", "c"]])


@pytest.fixture
def sources(tmp_path):
    layer, table = tmp_path / "layer.wl", tmp_path / "table.wat"
    make_layer(layer)
    make_table(table)
    return layer, table, tmp_path / "out.wl"


def test_join_preserves_rows_geometry_and_null(sources, monkeypatch):
    layer, table, output = sources
    captured = {}
    original = analysis._write_native

    def capture(frame, path, kind):
        captured["frame"] = frame.copy()
        return original(frame, path, kind)

    monkeypatch.setattr(analysis, "_write_native", capture)
    result = analysis.attribute_join(layer, table, "name", "code", output)
    assert (result["total"], result["matched"], result["unmatched"]) == (3, 2, 1)
    assert result["layer_key"] == "NAME" and result["table_key"] == "CODE"
    assert captured["frame"].iloc[2]["PROV"] is None
    with Reader(str(layer)) as source, Reader(str(output)) as target:
        assert len(target.geodataframe) == 3
        assert list(target.geodataframe.PROV[:2]) == ["江西", "湖南"]
        assert all(first.equals(second) for first, second in zip(source.geodataframe.geometry, target.geodataframe.geometry))


def test_selected_fields(sources):
    layer, table, output = sources
    result = analysis.attribute_join(layer, table, "NAME", "CODE", output, fields=["prov", "EXTRA"])
    assert result["added_fields"] == ["PROV", "EXTRA"]
    with Reader(str(layer)) as source, Reader(str(output)) as target:
        assert set(target.geodataframe.columns) - set(source.geodataframe.columns) == {"PROV", "EXTRA"}


def test_conflict(sources):
    layer, table, output = sources
    make_layer(layer, PROV=["原", "原", "原"], PROV_2=["旧", "旧", "旧"])
    result = analysis.attribute_join(layer, table, "NAME", "CODE", output)
    assert result["renamed"] == {"PROV": "PROV_3"}
    make_layer(layer, PROV=["原", "原", "原"])
    result = analysis.attribute_join(layer, table, "NAME", "CODE", output, overwrite=True)
    assert result["renamed"] == {"PROV": "PROV_2"}


@pytest.mark.parametrize("keys,expected", [([1, 2], 2), ([1, 2, 1], 3)])
def test_numeric_and_duplicate_layer_keys(sources, keys, expected):
    layer, table, output = sources
    make_layer(layer, keys)
    make_table(table, [["1", "江西", "", ""], ["2.0", "湖南", "", ""]])
    result = analysis.attribute_join(layer, table, "NAME", "CODE", output)
    assert result["matched"] == expected


def test_empty_keys_do_not_match(sources):
    layer, table, output = sources
    make_layer(layer, ["null", " ", "甲"])
    make_table(table, [[None, "空", "", ""], ["", "空", "", ""], ["甲", "江西", "", ""]])
    result = analysis.attribute_join(layer, table, "NAME", "CODE", output)
    assert (result["matched"], result["unmatched"]) == (1, 2)


@pytest.mark.parametrize("layer_key,table_key,fields", [("missing", "CODE", None), ("NAME", "missing", None), ("NAME", "CODE", ["missing"]), ("NAME", "CODE", ["CODE"])])
def test_invalid_fields(sources, layer_key, table_key, fields):
    layer, table, output = sources
    with pytest.raises(MapGISError) as caught:
        analysis.attribute_join(layer, table, layer_key, table_key, output, fields=fields)
    assert caught.value.code == "ERR_INVALID_ARGUMENT"
    assert not output.exists()


def test_duplicate_table_keys(sources):
    layer, table, output = sources
    make_table(table, [["1", "a", "", ""], ["1.0", "b", "", ""]])
    with pytest.raises(MapGISError, match="table_key has duplicate values") as caught:
        analysis.attribute_join(layer, table, "NAME", "CODE", output)
    assert caught.value.code == "ERR_INVALID_ARGUMENT"


def test_wb_unsupported(sources):
    layer, table, output = sources
    table = table.with_suffix(".wb")
    table.write_bytes(b"unverified synthetic table")
    with pytest.raises(MapGISError) as caught:
        analysis.attribute_join(layer, table, "NAME", "CODE", output)
    assert caught.value.code == "ERR_UNSUPPORTED_FORMAT"
    assert ".WB" in caught.value.message and ".WAT" in caught.value.hint
    assert "明码表" in caught.value.hint


def test_overwrite_and_source_integrity(sources):
    layer, table, output = sources
    before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in (layer, table)]
    output.write_bytes(b"previous output")
    with pytest.raises(MapGISError) as caught:
        analysis.attribute_join(layer, table, "NAME", "CODE", output)
    assert caught.value.code == "ERR_INVALID_ARGUMENT"
    analysis.attribute_join(layer, table, "NAME", "CODE", output, overwrite=True)
    assert output.with_suffix(".wl.bak").read_bytes() == b"previous output"
    assert before == [hashlib.sha256(path.read_bytes()).hexdigest() for path in (layer, table)]


def test_failed_native_publish_preserves_output(sources, monkeypatch):
    layer, table, output = sources
    output.write_bytes(b"previous output")

    def fail(*args, **kwargs):
        raise OSError("synthetic publish failure")

    monkeypatch.setattr(analysis.os, "replace", fail)
    with pytest.raises((OSError, MapGISError)):
        analysis.attribute_join(layer, table, "NAME", "CODE", output, overwrite=True)
    assert output.read_bytes() == b"previous output"
    assert not list(output.parent.glob(".*.tmp*"))
