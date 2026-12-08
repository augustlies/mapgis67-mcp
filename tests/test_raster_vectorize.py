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
    assert preset["layers"][0]["gap_used"] == 25.0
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


def test_component_shape_text_and_long_curve(tmp_path):
    image = Image.new("RGB", (220, 150), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((15, 15, 34, 28), fill="black")
    draw.line([(60, 120), (85, 75), (130, 65), (190, 100)], fill="black", width=3)
    source = tmp_path / "shape.png"
    image.save(source)
    kept = raster_vectorize(source, [layer(close=0, drop_text=False)], tmp_path / "all")["layers"][0]
    cleaned = raster_vectorize(source, [layer(close=0, drop_text=True)], tmp_path / "clean")["layers"][0]
    assert kept["features"] >= 2
    assert cleaned["dropped_text"] == 1 and cleaned["features"] >= 1
    with Reader(cleaned["output_path"]) as reader:
        assert reader.geodataframe.total_bounds[0] >= 60


def test_solid_regions_and_mixed_outputs(tmp_path):
    image = Image.new("RGB", (160, 90), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((10, 10, 49, 49), fill="black")
    source = tmp_path / "solid.png"
    image.save(source)
    stats = raster_vectorize(source, [layer(solid_regions=True)], tmp_path / "solid")["layers"][0]
    assert stats["output_path"].endswith(".wp")
    assert stats["region_features"] == 1 and stats["region_area"] > 0
    assert not (tmp_path / "solid" / "lines.wl").exists()
    with Reader(stats["output_path"]) as reader:
        assert reader.geodataframe.geometry.area.sum() > 0
    draw.line((80, 65, 145, 65), fill="black", width=3)
    image.save(source)
    mixed = raster_vectorize(source, [layer(solid_regions=True)], tmp_path / "mixed")["layers"][0]
    assert mixed["output_path"].endswith(".wl") and mixed["region_features"] == 1
    assert (tmp_path / "mixed" / "lines.wp").is_file()
    with Reader(mixed["output_path"]) as reader:
        assert reader.geodataframe.total_bounds[0] >= 80
    # Both kinds participate in overwrite checks, even when .wl is absent.
    with pytest.raises(MapGISError) as exc:
        raster_vectorize(source, [layer(solid_regions=True)], tmp_path / "solid")
    assert exc.value.code == "ERR_OUTPUT_EXISTS"


def test_isolated_annotation_and_adjacent_sparse_mark(tmp_path):
    image = Image.new("RGB", (200, 120), "white")
    draw = ImageDraw.Draw(image)
    draw.line((10, 70, 180, 70), fill="black", width=3)
    # Sparse 20x10 glyphs avoid the independent compact/fill rejection rule.
    for x, y in ((20, 15), (90, 57)):
        draw.line([(x, y + 9), (x, y), (x + 19, y)], fill="black", width=1)
    source = tmp_path / "annotation.png"
    image.save(source)
    stats = raster_vectorize(source, [layer(close=0, drop_text=True)], tmp_path / "out")["layers"][0]
    assert stats["dropped_text"] == 1
    with Reader(stats["output_path"]) as reader:
        bounds = reader.geodataframe.total_bounds
    assert bounds[1] >= 57 and bounds[1] < 68


def test_endpoint_direction_and_greedy_once():
    from mapgis_mcp.raster_vectorize import _link
    # Close, parallel, same-facing outward endpoints must not be joined sideways/backwards.
    a = np.array([[0, 0], [10, 0]], dtype=float)
    b = np.array([[12, 3], [22, 3]], dtype=float)
    separate, linked = _link([a, b], 4, 30)
    assert linked == 0 and len(separate) == 2
    straight = np.array([[13, 0], [23, 0]], dtype=float)
    joined, linked = _link([a, straight], 4, 30)
    assert linked == 1 and len(joined) == 1
    third = np.array([[13, 1], [23, 1]], dtype=float)
    _, linked = _link([a, straight, third], 4, 30)
    assert linked == 1


def test_boundary_preset_reports_text_rejection(tmp_path):
    image = Image.new("RGB", (100, 70), "white")
    ImageDraw.Draw(image).rectangle((10, 10, 29, 23), fill="black")
    source = tmp_path / "boundary.png"
    image.save(source)
    stats = raster_vectorize(source, [{"preset": "boundary"}], tmp_path / "out")["layers"][0]
    assert stats["drop_text"] is True and stats["dropped_text"] == 1
    assert stats["features"] == 0


@pytest.mark.parametrize("extra", [{"drop_text": 1}, {"solid_regions": "yes"},
                                    {"text_min_fill": 1.1}, {"isolated_px": -1}])
def test_shape_parameter_validation(tmp_path, extra):
    source = tmp_path / "valid.png"
    Image.new("RGB", (5, 5), "white").save(source)
    with pytest.raises(MapGISError) as exc:
        raster_vectorize(source, [layer(**extra)], tmp_path / "out")
    assert exc.value.code == "ERR_INVALID_ARGUMENT"


def test_tool_is_registered_and_output_annotation():
    import asyncio
    from mapgis_mcp.server import server
    tools = asyncio.run(server.list_tools())
    tool = next(tool for tool in tools if tool.name == "mapgis_raster_vectorize")
    assert tool.annotations.read_only_hint is False
