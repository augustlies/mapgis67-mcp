from __future__ import annotations

import hashlib

import numpy as np
import pytest
from PIL import Image, ImageDraw
from pymapgis import Reader

from mapgis_mcp.errors import MapGISError
from mapgis_mcp.raster_vectorize import raster_vectorize


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))


def layer(name="lines", **kwargs):
    return {"name": name, "output_type": "line", "rgb_max": [120, 120, 120],
            "min_length_px": 8, "min_area_px": 20, **kwargs}


def test_lines_and_map_transform_roundtrip(tmp_path):
    image = Image.new("RGB", (120, 100), "white")
    draw = ImageDraw.Draw(image)
    for x in (20, 55, 90):
        draw.line((x, 10, x, 88), fill="black", width=3)
    source = tmp_path / "lines.png"
    image.save(source)
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    result = raster_vectorize(source, [layer()], tmp_path / "out",
                              pixel_to_map={"origin": [1000, 2000], "scale": .5})
    stats = result["layers"][0]
    assert stats["features"] >= 3 and stats["total_length"] > 0
    assert result["pixel_to_map_applied"]
    with Reader(stats["output_path"]) as reader:
        bounds = reader.geodataframe.total_bounds
    assert bounds[0] >= 1000 and bounds[2] > 1000
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before


def test_regions_hue_wrap(tmp_path):
    image = Image.new("RGB", (100, 70), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((10, 15, 35, 40), fill=(255, 0, 0))
    draw.ellipse((60, 15, 85, 40), fill=(255, 0, 0))
    source = tmp_path / "circles.png"
    image.save(source)
    result = raster_vectorize(source, [{"name": "regions", "output_type": "region",
        "hue_min": 350, "hue_max": 10, "sat_min": .5, "min_area_px": 20}], tmp_path / "out")
    assert result["layers"][0]["features"] == 2
    assert result["layers"][0]["total_area"] > 0


def test_empty_masks_and_empty_features(tmp_path):
    for name, colour in (("white", "white"), ("black", "black")):
        source = tmp_path / f"{name}.png"
        Image.new("RGB", (30, 30), colour).save(source)
        rule = layer(name=name) if name == "white" else layer(name=name, val_min=.9)
        result = raster_vectorize(source, [rule], tmp_path / name)
        assert result["layers"][0]["mask_pixels"] == 0
        assert result["layers"][0]["features"] == 0


def test_validation(tmp_path):
    source = tmp_path / "valid.png"
    Image.new("RGB", (3, 3), "white").save(source)
    bad = [([], "layers"), ([layer(output_type="polygon")], "type"),
           ([layer(hue_min=5, hue_max=5)], "hue"), ([layer(sat_min=2)], "sat")]
    for rules, _ in bad:
        with pytest.raises(MapGISError) as exc:
            raster_vectorize(source, rules, tmp_path / "out")
        assert exc.value.code == "ERR_INVALID_ARGUMENT"
    with pytest.raises(MapGISError) as exc:
        raster_vectorize(tmp_path / "absent.png", [layer()], tmp_path / "out")
    assert exc.value.code == "ERR_PATH_INVALID"


def test_overwrite_backup_and_max_dimension(tmp_path):
    image_path = tmp_path / "large.png"
    Image.new("RGB", (800, 600), "white").save(image_path)
    output = tmp_path / "out"
    first = raster_vectorize(image_path, [layer()], output, max_dimension=200)
    assert first["scale_factor"] == pytest.approx(.25)
    assert first["image_size"] == [800, 600]
    with pytest.raises(MapGISError) as exc:
        raster_vectorize(image_path, [layer()], output)
    assert exc.value.code == "ERR_OUTPUT_EXISTS"
    raster_vectorize(image_path, [layer()], output, overwrite=True)
    assert (output / "lines.wl.bak").is_file()


def test_path_guards_and_presets(tmp_path, monkeypatch):
    from mapgis_mcp.raster_vectorize import LAYER_PRESETS, _validate_layers

    source = tmp_path / "preset.png"
    Image.new("RGB", (40, 30), (40, 90, 210)).save(source)
    preset = raster_vectorize(source, [{"preset": "water"}], tmp_path / "preset-out")
    explicit_rule = {"name": "water", **LAYER_PRESETS["water"]}
    explicit = raster_vectorize(source, [explicit_rule], tmp_path / "explicit-out")
    assert preset["layers"][0]["mask_pixels"] == explicit["layers"][0]["mask_pixels"]
    assert preset["layers"][0]["features"] == explicit["layers"][0]["features"]
    assert preset["layers"][0]["gap_used"] == 18.0
    assert _validate_layers([{"preset": "water", "sat_min": .9}])[0]["sat_min"] == .9
    assert _validate_layers([{"preset": "water", "gap": 3}])[0]["gap"] == 3
    with pytest.raises(MapGISError) as exc:
        raster_vectorize(source, [{"preset": "unknown"}], tmp_path / "bad")
    assert exc.value.code == "ERR_INVALID_ARGUMENT"
    with pytest.raises(MapGISError) as exc:
        raster_vectorize(source, [layer()], tmp_path.parent / "outside")
    assert exc.value.code == "ERR_PATH_OUT_OF_WORKSPACE"
    outside = tmp_path.parent / "outside.png"
    Image.new("RGB", (2, 2), "white").save(outside)
    with pytest.raises(MapGISError) as exc:
        raster_vectorize(outside, [layer()], tmp_path / "out")
    assert exc.value.code == "ERR_PATH_OUT_OF_WORKSPACE"


def test_tool_is_registered_and_output_annotation():
    import asyncio
    from mapgis_mcp.server import server
    tools = asyncio.run(server.list_tools())
    tool = next(tool for tool in tools if tool.name == "mapgis_raster_vectorize")
    assert tool.annotations.read_only_hint is False
