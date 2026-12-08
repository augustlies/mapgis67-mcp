from __future__ import annotations

import hashlib

import geopandas as gpd
import pytest
from PIL import Image
from pymapgis import write
from shapely.geometry import LineString

from mapgis_mcp.layout_export import layout_export
from mapgis_mcp.errors import MapGISError


def _layer(path):
    frame = gpd.GeoDataFrame({"ID": [1, 2, 3]}, geometry=[LineString([(i, 0), (i + 1, 1)]) for i in range(3)])
    write(frame, path, geometry_type="LINE", make_valid=True, preserve_utm=True)
    return path


def test_layout_png_svg_legend_and_backup(tmp_path):
    layer = _layer(tmp_path / "lines.wl")
    before = hashlib.sha256(layer.read_bytes()).hexdigest()
    legend = tmp_path / "legend.png"
    Image.new("RGBA", (10, 5), "red").save(legend)
    layout = {"page": {"size": "A4"}, "title": "Map", "elements": [
        {"type": "map_frame", "x_mm": 10, "y_mm": 35, "width_mm": 100, "height_mm": 80,
         "bbox": [-1, -1, 5, 3], "layers": [str(layer)]},
        {"type": "text", "text": "Text", "x_mm": 10, "y_mm": 125},
        {"type": "legend", "image_path": str(legend), "x_mm": 10, "y_mm": 140},
        {"type": "scale_bar", "x_mm": 10, "y_mm": 160, "label": "0 1 km"},
        {"type": "north_arrow", "x_mm": 50, "y_mm": 160},
    ]}
    output = tmp_path / "page.png"
    data = layout_export(layout, output, dpi=100)
    assert list(Image.open(output).size) == data["image_size"]
    assert abs(data["image_size"][0] - 210 / 25.4 * 100) <= 1
    assert abs(data["image_size"][1] - 297 / 25.4 * 100) <= 1
    assert data["feature_count"] == 3
    svg = tmp_path / "page.svg"
    layout_export(layout, svg, format="svg")
    assert svg.read_text(encoding="utf-8").lstrip().startswith(("<?xml", "<svg"))
    layout_export(layout, output, overwrite=True)
    assert (tmp_path / "page.png.bak").is_file()
    assert hashlib.sha256(layer.read_bytes()).hexdigest() == before


def test_layout_rejects_invalid_inputs(tmp_path):
    cases = [
        ({"page": {"size": "custom", "width_mm": 30, "height_mm": 30}}, "x.png", "png"),
        ({"elements": [{"type": "text", "text": "x", "x_mm": 300, "y_mm": 1}]}, "x.png", "png"),
        ({"elements": [{"type": "map_frame", "bbox": [2, 0, 1, 3]}]}, "x.png", "png"),
    ]
    for layout, name, fmt in cases:
        with pytest.raises(MapGISError) as exc:
            layout_export(layout, tmp_path / name, format=fmt)
        assert exc.value.code == "ERR_INVALID_ARGUMENT"
    for path, fmt, dpi in ((tmp_path / "bad.pdf", "pdf", 100), (tmp_path / "bad.svg", "png", 100), (tmp_path / "bad.png", "png", 0)):
        with pytest.raises(MapGISError) as exc:
            layout_export({}, path, format=fmt, dpi=dpi)
        assert exc.value.code == "ERR_INVALID_ARGUMENT"


def test_layout_empty_map_frame(tmp_path):
    _layer(tmp_path / "lines.wl")
    empty = gpd.GeoDataFrame({"ID": []}, geometry=[], crs=None)
    empty_path = tmp_path / "empty.wl"
    write(empty, empty_path, geometry_type="LINE", make_valid=True, preserve_utm=True)
    with pytest.raises(MapGISError):
        layout_export({"elements": [{"type": "map_frame", "layers": [str(empty_path)]}]}, tmp_path / "x.png")


def test_layout_cjk_font_gate_and_existing_output(tmp_path, monkeypatch):
    from mapgis_mcp import chart_generator

    output = tmp_path / "ascii.png"
    monkeypatch.setattr(chart_generator.font_manager.fontManager, "ttflist", [])
    layout_export({"title": "ASCII"}, output)
    with pytest.raises(MapGISError) as exc:
        layout_export({"title": "中文标题"}, tmp_path / "cjk.png")
    assert exc.value.code == "ERR_NO_CJK_FONT"
    with pytest.raises(MapGISError) as exc:
        layout_export({}, output)
    assert exc.value.code == "ERR_OUTPUT_EXISTS"
