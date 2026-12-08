from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from mapgis_mcp.analysis import profile_render
from mapgis_mcp.errors import MapGISError


def test_profile_render_png_and_svg(tmp_path: Path) -> None:
    points = [[3, 8], [0, 2], [2, 5], [1, 4], [3, 9]]
    png = tmp_path / "profile.png"
    result = profile_render(points, png, title="ASCII", vertical_exaggeration=2)
    assert result["point_count"] == 4
    assert result["distance_range"] == [0.0, 3.0]
    assert result["elevation_range"] == [2.0, 8.0]
    assert all(value > 0 for value in result["image_size"])
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    svg = tmp_path / "profile.svg"
    profile_render(points, svg, format="svg", title="ASCII")
    assert svg.read_text(encoding="utf-8").lstrip().startswith(("<?xml", "<svg"))


def test_profile_render_json_single_point_and_write_safety(tmp_path: Path) -> None:
    source = tmp_path / "profile.json"
    source.write_text(json.dumps({"profile": [{"distance": 2, "elevation": 7}]}), encoding="utf-8")
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    output = tmp_path / "profile.png"
    result = profile_render(source, output, title="ASCII")
    assert result["point_count"] == 1
    with pytest.raises(MapGISError):
        profile_render(source, output, title="ASCII")
    replaced = profile_render(source, output, title="ASCII", overwrite=True)
    assert replaced["backup_path"]
    assert Path(replaced["backup_path"]).is_file()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("kwargs", [{"format": "pdf"}, {"format": "svg", "output_path": "bad.png"}])
def test_profile_render_rejects_format(tmp_path: Path, kwargs: dict) -> None:
    output = kwargs.pop("output_path", str(tmp_path / "profile.png"))
    with pytest.raises(MapGISError) as caught:
        profile_render([[0, 1]], output, **kwargs)
    assert caught.value.code == "ERR_INVALID_ARGUMENT"


def test_profile_render_cjk_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from mapgis_mcp import chart_generator

    monkeypatch.setattr(chart_generator.font_manager.fontManager, "ttflist", [])
    with pytest.raises(MapGISError) as caught:
        profile_render([[0, 1], [1, 2]], tmp_path / "cjk.png", title="\u5256\u9762")
    assert caught.value.code == "ERR_NO_CJK_FONT"
    assert (profile_render([[0, 1], [1, 2]], tmp_path / "ascii.png", title="ASCII")["point_count"] == 2)
