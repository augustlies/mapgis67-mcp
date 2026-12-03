from __future__ import annotations

import shutil
from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import LineString, Polygon

from mapgis_mcp.topology import TOPOLOGY_RULES, TopologyCheckResult, build_regions_preview, check_topology


def frame(geoms, ids=None):
    return gpd.GeoDataFrame({"ID": ids or list(range(len(geoms)))}, geometry=geoms)


def test_clean_closed_ring():
    line = LineString([(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)])
    assert check_topology(frame([line])).error_count == 0


def test_t_dangle():
    data = frame([
        LineString([(0, 0), (4, 0), (4, 4), (0, 4), (0, 0)]),
        LineString([(2, 0), (2, 2)]),
    ], [10, 20])
    result = check_topology(data, rules=["dangles"])
    assert len(result.errors) == 1
    assert result.errors[0].ent_ids == [20]
    assert result.errors[0].coordinate == [2.0, 2.0]


def test_tolerance_snap():
    data = frame([
        LineString([(0, 0), (1, 0), (1, 1)]),
        LineString([(1, 1 + 1e-9), (0, 1), (0, 0)]),
    ])
    assert check_topology(data, tolerance=1e-6).error_count == 0
    assert check_topology(data, tolerance=0).error_count > 0


def test_bowtie_self_intersection():
    line = LineString([(0, 0), (2, 2), (0, 2), (2, 0)])
    result = check_topology(frame([line]), rules=["self_intersections"])
    assert len(result.errors) == 1
    assert result.errors[0].ent_ids == [0]
    assert result.errors[0].coordinate == pytest.approx([1.0, 1.0], abs=1e-9)


def test_micro_short():
    data = frame([LineString([(0, 0), (1, 0)])])
    assert check_topology(data, rules=["micro_short_lines"], micro_short_length=0).error_count == 0
    result = check_topology(data, rules=["micro_short_lines"], micro_short_length=5)
    assert len(result.errors) == 1
    assert result.errors[0].detail["length"] == pytest.approx(1.0)


def test_overlapping_arcs():
    line = LineString([(0, 0), (2, 0)])
    result = check_topology(frame([line, line], [8, 3]), rules=["overlapping_arcs"])
    assert len(result.errors) == 1
    assert result.errors[0].ent_ids == [3, 8]


def test_rule_filter_and_unknown():
    data = frame([LineString([(0, 0), (2, 2), (0, 2), (2, 0)])])
    result = check_topology(data, rules=["dangles"])
    assert result.checked_rules == ["dangles"]
    assert all(e.code != "self_intersections" for e in result.errors)
    with pytest.raises(ValueError):
        check_topology(data, rules=["other"])
    with pytest.raises(ValueError):
        check_topology(data, rules=[])


def test_truncation():
    data = frame([LineString([(0, 0), (1, 0)]), LineString([(3, 0), (4, 0)])])
    result = check_topology(data, rules=["dangles"], max_errors=1)
    assert len(result.errors) == 1
    assert result.truncated is True
    assert result.error_count >= 2


def test_non_line_geometry_ignored():
    data = gpd.GeoDataFrame({"ID": [0]}, geometry=[Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])])
    result = check_topology(data)
    assert result.error_count == 0
    assert result.checked_rules == list(TOPOLOGY_RULES)


def test_check_topology_zero_tolerance():
    data = frame([LineString([(0, 0), (1, 0)]), LineString([(1, 0), (2, 0)])])
    result = check_topology(data, rules=["dangles"], tolerance=0.0)
    assert all(issue.coordinate != [1.0, 0.0] for issue in result.errors)


def test_build_regions_preview_square_with_dangle():
    data = frame([LineString([(0, 0), (10, 0)]), LineString([(10, 0), (10, 10)]), LineString([(10, 10), (0, 10)]), LineString([(0, 10), (0, 0)]), LineString([(5, 0), (5, -2)])])
    result = build_regions_preview(data)
    assert result.regions_created == 1
    assert result.total_area == pytest.approx(100.0)
    assert len(result.unclosed_residuals) >= 1


def test_build_regions_preview_auto_clip_cross():
    data = frame([LineString([(0, 0), (10, 0)]), LineString([(10, 0), (10, 10)]), LineString([(10, 10), (0, 10)]), LineString([(0, 10), (0, 0)]), LineString([(5, 0), (5, 10)]), LineString([(0, 5), (10, 5)])])
    result = build_regions_preview(data, auto_clip=True)
    assert result.regions_created == 4
    assert result.total_area == pytest.approx(100.0)


def test_build_regions_preview_min_line_length_filters():
    data = frame([LineString([(0, 0), (1, 0)]), LineString([(2, 0), (2.1, 0)])])
    result = build_regions_preview(data, min_line_length=0.5)
    assert len(result.unclosed_residuals) == 1
    assert result.unclosed_residuals[0].ent_ids == [0]


def test_local_backend_topology_check_and_build_regions_on_sample_copy(tmp_path: Path):
    from mapgis_mcp.local_backend import call_local
    from mapgis_mcp.models import RegionBuildData, TopologyCheckData
    import asyncio

    source = Path(r"D:\GIS\mapgis67\sample\FRAM_1.WL")
    if not source.exists():
        pytest.skip("sample not installed")
    before = source.stat()
    copied = tmp_path / source.name
    shutil.copy2(source, copied)
    check = asyncio.run(call_local("mapgis.topology_check", {"path": str(copied)}))
    build = asyncio.run(call_local("mapgis.topology_build_regions", {"input_wl_path": str(copied)}))
    assert check["status"] == build["status"] == "succeeded"
    assert check["simulated"] is build["simulated"] is False
    TopologyCheckData.model_validate(check["data"])
    RegionBuildData.model_validate(build["data"])
    assert build["data"]["output_wp_path"] is None
    assert not list(tmp_path.glob("*.wp"))
    after = source.stat()
    assert (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns)


def test_real_sample_copy(tmp_path: Path):

    source = Path(r"D:\GIS\mapgis67\sample\FRAM_1.WL")
    if not source.exists():
        pytest.skip("sample not installed")
    before = source.stat()
    copied = tmp_path / source.name
    shutil.copy2(source, copied)
    result = check_topology(str(copied))
    assert isinstance(result, TopologyCheckResult)
    assert "dangles" in result.checked_rules
    after = source.stat()
    assert (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns)


def test_build_regions_preview_auto_clip_false_no_node():
    data = frame([
        LineString([(0, 0), (10, 0)]),
        LineString([(10, 0), (10, 10)]),
        LineString([(10, 10), (0, 10)]),
        LineString([(0, 10), (0, 0)]),
        LineString([(5, 0), (5, 10)]),
        LineString([(0, 5), (10, 5)]),
    ])
    assert build_regions_preview(data, auto_clip=False).regions_created == 1
    assert build_regions_preview(data, auto_clip=True).regions_created == 4


def test_build_regions_preview_empty_and_validation():
    empty = gpd.GeoDataFrame({"ID": []}, geometry=[])
    result = build_regions_preview(empty)
    assert result.regions_created == 0
    assert result.unclosed_residuals == []
    assert result.total_area == 0.0
    assert result.truncated is False
    assert set(result.as_dict()) == {"regions_created", "polygons", "unclosed_residuals", "total_area", "truncated"}

    data = frame([LineString([(0, 0), (1, 0)])])
    with pytest.raises(ValueError):
        build_regions_preview(data, min_line_length=-0.1)
    with pytest.raises(ValueError):
        build_regions_preview(data, max_residuals=0)
    without_geometry = gpd.GeoDataFrame({"ID": [1]})
    with pytest.raises(ValueError):
        build_regions_preview(without_geometry)


def test_build_regions_preview_residuals_truncation():
    data = frame([LineString([(0, 0), (1, 0)]), LineString([(3, 0), (4, 0)])])
    result = build_regions_preview(data, max_residuals=1)
    assert len(result.unclosed_residuals) == 1
    assert result.truncated is True
