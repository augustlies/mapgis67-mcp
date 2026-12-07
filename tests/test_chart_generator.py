from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

from mapgis_mcp import chart_generator as chart


@pytest.fixture
def layers():
    return [{"code": "Qhl", "name": "联圩组", "thickness": 3.5, "lithology": "亚砂土",
             "thickness_is_lower_bound": True},
            {"code": "Qbŝ2", "name": "神山组二段", "thickness": 1518.3, "lithology": "片岩"}]


@pytest.fixture
def real_layers():
    source = Path(__file__).parents[1] / "temp/v13-stage4/thickness-22.json"
    data = json.loads(source.read_text(encoding="utf-8"))
    assert len(data) == 22
    assert sum(layer["thickness"] for layer in data) == pytest.approx(8401.3)
    assert sum(layer.get("thickness_is_lower_bound", False) for layer in data) == 7
    return data


def test_real_22_layers(tmp_path, real_layers):
    before = copy.deepcopy(real_layers)
    output = tmp_path / "real.png"
    result = chart.generate_layer_chart(real_layers, str(output))
    assert result["status"] == "success", result
    assert result["layer_count"] == 22
    assert output.stat().st_size > 1000
    assert real_layers == before
    assert result["image_size"][0] > 800
    assert result["image_size"][1] > 1200


def test_image_opens(tmp_path, layers):
    result = chart.generate_layer_chart(layers, str(tmp_path / "image.png"))
    assert result["status"] == "success", result
    with Image.open(result["output_path"]) as image:
        image.load()
        assert image.mode == "RGBA"
        assert list(image.size) == result["image_size"]
        assert image.format == "PNG"


def test_contact_counts(tmp_path, layers):
    data = [dict(layers[0], thickness=100, contact="unconformable")]
    data += [dict(layers[1], thickness=100, contact=contact) for contact in chart.CONTACT_LABELS]
    result = chart.generate_layer_chart(data, str(tmp_path / "contacts.png"))
    assert result["status"] == "success", result
    assert result["contact_counts"] == dict.fromkeys(chart.CONTACT_LABELS, 1)


def test_contact_line_artists():
    axes = chart.Figure().subplots()
    solid = chart._contact_line(axes, 0, 12, 0, "conformable")
    dashed = chart._contact_line(axes, 0, 12, 10, "disconformable")
    wave = chart._contact_line(axes, 0, 12, 20, "unconformable")
    assert solid.get_linestyle() == "-"
    assert dashed._unscaled_dash_pattern == (0, (4, 2))
    assert all(line.get_linewidth() == 1.2 for line in (solid, dashed, wave))
    assert np.ptp(wave.get_ydata()) == pytest.approx(2 * 1.2 * 25.4 / 72, rel=0.01)


def test_double_wave_breaks(tmp_path, layers):
    result = chart.generate_layer_chart(layers, str(tmp_path / "break.png"))
    assert result["status"] == "success", result
    assert result["breaks"] >= 1
    assert any("Double-wave" in warning for warning in result["warnings"])
    axes = chart.Figure().subplots()
    chart._break(axes, 0, 12, 20)
    assert len(axes.lines) == 2
    assert len(axes.collections) == 1
    assert np.mean(axes.lines[1].get_ydata() - axes.lines[0].get_ydata()) == pytest.approx(2 * 25.4 / 72)


def test_minimum_height_and_total():
    heights, thin = chart._heights([3.5, 1518.3], "proportional", 200, 0.8)
    assert thin[0] is True
    assert heights[0] == pytest.approx(0.8)
    assert sum(heights) == pytest.approx(200)
    larger, _ = chart._heights([3.5, 1518.3], "proportional", 200, 2.0)
    assert larger[0] == pytest.approx(2.0)


def test_modes_differ(tmp_path, real_layers):
    proportional = chart.generate_layer_chart(real_layers, str(tmp_path / "p.png"))
    compressed = chart.generate_layer_chart(real_layers, str(tmp_path / "c.png"), scale="compressed")
    assert proportional["status"] == compressed["status"] == "success"
    assert proportional["layer_heights_mm"] != compressed["layer_heights_mm"]
    assert (tmp_path / "p.png").read_bytes() != (tmp_path / "c.png").read_bytes()


def test_label_preserves_decimal_zero(tmp_path, real_layers):
    result = chart.generate_layer_chart(real_layers, str(tmp_path / "decimal.png"))
    assert result["status"] == "success", result
    index = next(index for index, layer in enumerate(real_layers) if layer["code"] == "Qb\u015d\u015d2")
    assert real_layers[index]["thickness"] == 436.0
    assert real_layers[index]["thickness_is_lower_bound"] is True
    assert result["thickness_labels"][index] == "> 436.0"


def test_label_int_vs_float(tmp_path, layers):
    data = [dict(layers[1], thickness=500), dict(layers[1], thickness=500.0)]
    result = chart.generate_layer_chart(data, str(tmp_path / "int-float.png"))
    assert result["status"] == "success", result
    assert result["thickness_labels"] == ["500", "500.0"]


@pytest.mark.parametrize("thicknesses", [(1, 100), (1, 20), (1, 500)])
def test_breaks_use_drawn_height(tmp_path, layers, thicknesses):
    data = [dict(layers[1], thickness=thickness) for thickness in thicknesses]
    results = {}
    for scale in ("proportional", "compressed"):
        result = chart.generate_layer_chart(data, str(tmp_path / f"{scale}.png"), scale=scale)
        assert result["status"] == "success", result
        heights = result["layer_heights_mm"]
        _, thin = chart._heights(list(thicknesses), scale, 200, 0.8)
        expected = sum(thin) + sum(
            max(previous, current) / min(previous, current) > 20
            for previous, current in zip(heights, heights[1:])
        )
        assert result["breaks"] == expected
        results[scale] = result
    assert results["compressed"]["breaks"] <= results["proportional"]["breaks"]


def test_color_coverage(real_layers):
    codes = {layer["code"] for layer in real_layers}
    codes |= {"T3zj1", "QbSS2", "QbSS1", "QbS2", "QbS1", "Q", "Qb", "K@1", "K@2",
              "K@2E@1", "J@1", "T@3", "S@1", "燕山期", "-1"}
    assert all(chart.re.fullmatch(r"#[0-9A-Fa-f]{6}", chart.COLORS[code]) for code in codes)


def test_duplicate_codes_and_lower_bound(tmp_path, layers):
    data = [dict(layer, code="T3zj2") for layer in layers]
    before = copy.deepcopy(data)
    result = chart.generate_layer_chart(data, str(tmp_path / "duplicate.png"))
    assert result["status"] == "success", result
    assert result["layer_count"] == 2
    assert result["thickness_labels"][0] == "> 3.5"
    assert data == before


@pytest.mark.parametrize("lithology,expected", [
    ("紫红色含砾粉砂岩", "-"), ("砂砾岩", "oO"), ("砂岩", ".."), ("泥岩", "|||"),
    ("灰岩", "+"), ("片岩", "xx"), ("千枚岩", "xx"), ("斑岩", "/\\"), ("亚砂土", "...."),
])
def test_hatch_mapping(lithology, expected):
    warnings = []
    assert chart._hatch(lithology, warnings) == expected
    assert warnings == []


def test_unknown_hatch_warns():
    warnings = []
    assert chart._hatch("未知岩性", warnings) == ""
    assert warnings


def test_cln_priority(tmp_path, layers):
    explicit = tmp_path / "z.cln"
    explicit.write_text('{"Qhl":"#123456"}', encoding="utf-8")
    (tmp_path / "a.cln").write_text('{"Qhl":"#ABCDEF"}', encoding="utf-8")
    warnings = []
    palette, source = chart._legend(tmp_path / "out.png", str(explicit), warnings)
    assert palette["Qhl"] == "#123456"
    assert source == "cln"
    result = chart.generate_layer_chart(layers, str(tmp_path / "out.png"), legend_source=str(explicit))
    assert result["status"] == "success", result
    assert result["legend_source"] == "cln"


def test_cln_autodetect_and_gb18030(tmp_path, layers):
    (tmp_path / "local.cln").write_bytes("Qhl,#123456\n燕山期,#888888".encode("gb18030"))
    result = chart.generate_layer_chart(layers, str(tmp_path / "auto.png"))
    assert result["status"] == "success", result
    assert result["legend_source"] == "cln"


def test_no_cln_fallback(tmp_path, layers):
    result = chart.generate_layer_chart(layers, str(tmp_path / "fallback.png"))
    assert result["status"] == "success", result
    assert result["legend_source"] == "hardcoded"


def test_bad_cln_fallback(tmp_path, layers):
    path = tmp_path / "bad.cln"
    path.write_bytes(b"\x00\x00invalid")
    result = chart.generate_layer_chart(layers, str(tmp_path / "out.png"), legend_source=str(path))
    assert result["status"] == "success", result
    assert result["legend_source"] == "hardcoded"
    assert any("CLN legend unavailable" in warning for warning in result["warnings"])


def test_wt_tier_is_warning_not_parsed(tmp_path, layers, monkeypatch):
    source = tmp_path / "地质图-代号.WT"
    source.write_bytes(b"must never be opened")
    original = Path.open

    def guarded_open(path, *args, **kwargs):
        if path.suffix.lower() in {".wt", ".wp", ".wl", ".mpj"}:
            pytest.fail(f"Attempted to open original geological file: {path}")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)
    result = chart.generate_layer_chart(layers, str(tmp_path / "out.png"))
    assert result["status"] == "success", result
    assert result["legend_source"] == "hardcoded"
    assert "WT legend tier not implemented in v1.3, falling back to hardcoded" in result["warnings"]


def test_no_cjk_font(tmp_path, layers, monkeypatch):
    monkeypatch.setattr(chart.font_manager.fontManager, "ttflist", [])
    result = chart.generate_layer_chart(layers, str(tmp_path / "font.png"))
    assert result["status"] == "failed"
    assert result["error"]["code"] == "ERR_NO_CJK_FONT"
    assert not (tmp_path / "font.png").exists()


@pytest.mark.parametrize("value", [0, -1, "3.5", None, float("nan"), float("inf"), True])
def test_invalid_thickness(tmp_path, layers, value):
    layers[0]["thickness"] = value
    result = chart.generate_layer_chart(layers, str(tmp_path / "bad.png"))
    assert result["status"] == "failed"
    assert result["error"]["code"] == "ERR_INVALID_THICKNESS"


@pytest.mark.parametrize("key", ["code", "name", "lithology"])
def test_missing_required_field(tmp_path, layers, key):
    del layers[0][key]
    result = chart.generate_layer_chart(layers, str(tmp_path / "bad.png"))
    assert result["status"] == "failed"
    assert result["error"]["code"] == "ERR_INVALID_LAYER"


@pytest.mark.parametrize("case,error", [
    ("empty", "ERR_EMPTY_LAYERS"), ("count", "ERR_TOO_MANY_LAYERS"),
    ("contact", "ERR_INVALID_CONTACT"), ("scale", "ERR_INVALID_SCALE"),
    ("suffix", "ERR_INVALID_OUTPUT"), ("columns", "ERR_UNKNOWN_COLUMN"),
    ("directory", "ERR_OUTPUT_DIR_MISSING"),
])
def test_invalid_arguments(tmp_path, layers, case, error):
    output = tmp_path / "bad.png"
    kwargs = {}
    if case == "empty":
        layers = []
    elif case == "count":
        layers = layers[:1] * 201
    elif case == "contact":
        layers[0]["contact"] = "invalid"
    elif case == "scale":
        kwargs["scale"] = "invalid"
    elif case == "suffix":
        output = output.with_suffix(".jpg")
    elif case == "columns":
        kwargs["columns"] = ["unknown"]
    elif case == "directory":
        output = tmp_path / "missing" / "bad.png"
    result = chart.generate_layer_chart(layers, str(output), **kwargs)
    assert result["status"] == "failed"
    assert result["error"]["code"] == error
    assert not output.exists()


def test_output_exists_and_backup(tmp_path, layers):
    output = tmp_path / "exists.png"
    output.write_bytes(b"original bytes")
    result = chart.generate_layer_chart(layers, str(output))
    assert result["status"] == "failed"
    assert result["error"]["code"] == "ERR_OUTPUT_EXISTS"
    assert output.read_bytes() == b"original bytes"
    result = chart.generate_layer_chart(layers, str(output), overwrite=True)
    assert result["status"] == "success", result
    assert Path(result["backup_path"]).read_bytes() == b"original bytes"
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("stage", ["render", "publish", "backup"])
def test_failure_preserves_original(tmp_path, layers, monkeypatch, stage):
    output = tmp_path / "atomic.png"
    output.write_bytes(b"original bytes")
    original_replace = chart.os.replace

    def fail(*args, **kwargs):
        raise OSError("injected failure")

    def replace(source, destination):
        if Path(destination) == output:
            fail()
        original_replace(source, destination)

    if stage == "render":
        monkeypatch.setattr(chart.Figure, "savefig", fail)
    elif stage == "publish":
        monkeypatch.setattr(chart.os, "replace", replace)
    else:
        monkeypatch.setattr(chart.shutil, "copyfile", fail)
    result = chart.generate_layer_chart(layers, str(output), overwrite=True)
    assert result["status"] == "failed"
    assert output.read_bytes() == b"original bytes"
    assert not list(tmp_path.glob("*.tmp"))


def test_optional_columns_and_input_unchanged(tmp_path, layers):
    before = copy.deepcopy(layers)
    basic = chart.generate_layer_chart(layers, str(tmp_path / "basic.png"))
    optional = chart.generate_layer_chart(layers, str(tmp_path / "optional.png"), columns=["era", "contact"])
    assert basic["status"] == optional["status"] == "success"
    assert basic["columns"] == ["code", "name", "thickness", "lithology"]
    assert optional["columns"] == ["era", "code", "name", "thickness", "lithology", "contact"]
    assert layers == before


async def test_mcp_tool_callable(tmp_path, layers, monkeypatch):
    from mapgis_mcp import path_policy, server

    monkeypatch.setattr(path_policy, "workspace_roots", lambda: (tmp_path,))
    tools = await server.server.list_tools()
    tool = next(tool for tool in tools if tool.name == "mapgis_generate_layer_chart")
    assert tool.annotations.read_only_hint is False
    result = await server.server.call_tool("mapgis_generate_layer_chart", {
        "layers": layers, "output_path": str(tmp_path / "tool.png"),
    })
    assert result.is_error is False
    payload = result.structured_content
    assert payload["status"] == "succeeded", result
    assert payload["operation"] == "mapgis.generate_layer_chart"
    assert payload["simulated"] is False
    assert payload["data"]["layer_count"] == len(layers)
    assert (tmp_path / "tool.png").exists()


async def test_tool_rejects_outside_workspace(tmp_path, layers, monkeypatch):
    from mapgis_mcp import path_policy, server

    monkeypatch.setattr(path_policy, "workspace_roots", lambda: (tmp_path,))
    result = await server.mapgis_generate_layer_chart(layers, str(tmp_path.parent / "outside.png"))
    assert result.status == "failed"
    assert result.error.code == "ERR_PATH_OUT_OF_WORKSPACE"


def test_missing_explicit_cln_falls_back_to_auto(tmp_path, layers):
    (tmp_path / "valid.cln").write_text('{"Qhl":"#123456"}', encoding="utf-8")
    result = chart.generate_layer_chart(layers, str(tmp_path / "fallback.png"),
                                        legend_source=str(tmp_path / "missing.cln"))
    assert result["status"] == "success", result
    assert result["legend_source"] == "cln"
    assert any("CLN legend unavailable" in warning for warning in result["warnings"])


async def test_tool_missing_legend_falls_back(tmp_path, layers, monkeypatch):
    from mapgis_mcp import path_policy, server

    monkeypatch.setattr(path_policy, "workspace_roots", lambda: (tmp_path,))
    result = await server.mapgis_generate_layer_chart(
        layers, str(tmp_path / "missing-legend.png"), legend_source=str(tmp_path / "missing.cln"))
    assert result.status == "succeeded", result
    assert result.data.legend_source == "hardcoded"
    assert any("CLN legend unavailable" in warning for warning in result.data.warnings)


def test_explicit_overrides(tmp_path, layers, monkeypatch):
    layers[0].update(color="#123456", hatch="+")
    original = chart.Rectangle
    captured = []

    def rectangle(*args, **kwargs):
        captured.append(kwargs)
        return original(*args, **kwargs)

    monkeypatch.setattr(chart, "Rectangle", rectangle)
    result = chart.generate_layer_chart(layers, str(tmp_path / "overrides.png"))
    assert result["status"] == "success", result
    assert captured[0]["facecolor"] == "#123456"
    assert captured[0]["hatch"] == "+"


def test_font_choice_and_rc_restoration(tmp_path, layers, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(chart.font_manager.fontManager, "ttflist", [
        SimpleNamespace(name="SimSun"), SimpleNamespace(name="SimHei")])
    assert chart._cjk_font() == "SimHei"
    monkeypatch.undo()
    before = chart.matplotlib.rcParams.copy()
    result = chart.generate_layer_chart(layers, str(tmp_path / "font-chain.png"))
    assert result["status"] == "success", result
    assert chart.matplotlib.rcParams["font.sans-serif"] == before["font.sans-serif"]
    assert chart.matplotlib.rcParams["axes.unicode_minus"] == before["axes.unicode_minus"]


def test_total_height_holds_after_multiple_minima():
    heights, thin = chart._heights([0.1, 3.5, 10000], "proportional", 200, 0.8)
    assert heights[:2] == [0.8, 0.8]
    assert thin == [True, True, False]
    assert sum(heights) == pytest.approx(200)


def test_invalid_dimension_preserves_existing(tmp_path, layers):
    output = tmp_path / "dimensions.png"
    output.write_bytes(b"original")
    result = chart.generate_layer_chart(layers, str(output), overwrite=True, total_height_cm=0.1)
    assert result["status"] == "failed"
    assert output.read_bytes() == b"original"
    assert not list(tmp_path.glob("*.tmp"))
