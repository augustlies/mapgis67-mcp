from __future__ import annotations

import hashlib
import shutil
import struct
from pathlib import Path

import geopandas as gpd
import pytest

from mapgis_mcp.active_records import active_mask
from mapgis_mcp.analysis import layer_statistics
from mapgis_mcp.errors import MapGISError
from mapgis_mcp.local_backend import _dispatch_sync, _open_layer

SAMPLE_ROOT = Path(r"D:\Gis\mapgis67\sample\综合作业")
SAMPLES = (
    (SAMPLE_ROOT / "等高线.WL", 89),
    (SAMPLE_ROOT / "断层.WL", 8),
    (Path(r"C:\Users\ASUS\Documents\ECUT\地质技能大赛考题-2026\地质图\等高线40M.WL"), 234),
)
POLYGON_SAMPLE = SAMPLE_ROOT / "地质界限.WP"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _geometry_start(path: Path) -> int:
    data = path.read_bytes()
    table_start = struct.unpack_from("<I", data, 12)[0]
    sections = [struct.unpack_from("<2i", data, table_start + index * 10) for index in range(16)]
    return sections[0][0]


@pytest.mark.parametrize(("source", "expected"), SAMPLES)
def test_real_line_samples_match_header_active_count(source: Path, expected: int) -> None:
    if not source.is_file():
        pytest.skip(f"sample not installed: {source}")
    before = _sha256(source)
    mask, evidence = active_mask(source)
    assert mask is not None
    assert sum(mask) == expected
    assert evidence["record_count"] == len(mask) + 1
    assert evidence["geometry_active"] == evidence["attribute_active"] == evidence["header_active"] == expected
    assert len(_open_layer(str(source))[3]) == expected
    assert _sha256(source) == before


def test_polygon_rule_remains_inferred_and_reader_order_is_preserved() -> None:
    if not POLYGON_SAMPLE.is_file():
        pytest.skip(f"sample not installed: {POLYGON_SAMPLE}")
    mask, evidence = active_mask(POLYGON_SAMPLE)
    assert mask is None
    assert evidence["polygon_inferred"] is True
    assert len(_open_layer(str(POLYGON_SAMPLE))[3]) == 19


def test_inspect_statistics_and_export_use_active_rows(tmp_path: Path) -> None:
    source = SAMPLES[0][0]
    if not source.is_file():
        pytest.skip(f"sample not installed: {source}")
    layer = _dispatch_sync("mapgis.inspect_layer", {"path": str(source)})["data"]
    assert layer["logical_feature_count"] == 89
    assert layer["active_records"]["header_active"] == 89

    stats = layer_statistics(str(source))
    assert stats["feature_count"] == len(stats["per_feature"]) == 89

    output = tmp_path / "active.geojson"
    exported = _dispatch_sync("mapgis.export_standard", {
        "input_path": str(source), "output_path": str(output), "format": "geojson",
    })["data"]
    assert exported["feature_count"] == 89
    assert len(gpd.read_file(output)) == 89


@pytest.mark.parametrize("damage", ("invalid_flag", "disagreement", "header_count"))
def test_corrupt_line_flags_fail_closed_on_copy(tmp_path: Path, damage: str) -> None:
    source = SAMPLES[1][0]
    if not source.is_file():
        pytest.skip(f"sample not installed: {source}")
    damaged = tmp_path / source.name
    shutil.copy2(source, damaged)
    geometry_start = _geometry_start(damaged)
    data = bytearray(damaged.read_bytes())
    if damage == "invalid_flag":
        data[geometry_start + 57] = 2
    elif damage == "disagreement":
        data[geometry_start + 57] ^= 1
    else:
        struct.pack_into("<I", data, 260, struct.unpack_from("<I", data, 260)[0] + 1)
    damaged.write_bytes(data)

    with pytest.raises(MapGISError) as error:
        active_mask(damaged)
    assert error.value.code == "ERR_INCONSISTENT_ACTIVE_FLAGS"
    if damage == "invalid_flag":
        assert "record 1" in error.value.message and "2" in error.value.message
    if damage == "disagreement":
        assert "record 1" in error.value.message and "disagree" in error.value.message
    if damage == "header_count":
        assert "geometry active count 8" in error.value.message
        assert "attribute active count 8" in error.value.message
        assert "header active count 9" in error.value.message
