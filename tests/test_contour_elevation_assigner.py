import pytest
from shapely.geometry import LineString

from mapgis_mcp.contour_elevation_assigner import assign_elevations_by_reference_line


def horizontal(height, end=10):
    return LineString([(0, height), (end, height)])


def test_parallel_lines_follow_reference_direction():
    lines = [horizontal(0), horizontal(1), horizontal(2)]
    reference = LineString([(5, -1), (5, 3)])
    reverse = LineString([(5, 3), (5, -1)])
    assert assign_elevations_by_reference_line(lines, 0, 10, reference) == [0, 10, 20]
    assert assign_elevations_by_reference_line(lines, 0, 10, reverse) == [20, 10, 0]


@pytest.mark.parametrize("interval", [10, -10, 0])
def test_exact_interval(interval):
    lines = [horizontal(0), horizontal(1), horizontal(2)]
    reference = LineString([(5, -1), (5, 3)])
    elevations = assign_elevations_by_reference_line(lines, 100, interval, reference)
    assert elevations == [100, 100 + interval, 100 + 2 * interval]
    assert [following - previous for previous, following in zip(elevations, elevations[1:])] == [interval, interval]


def test_without_reference_uses_input_order():
    lines = [horizontal(2), horizontal(0), horizontal(1)]
    assert assign_elevations_by_reference_line(lines, 0, 10) == [0, 10, 20]


def test_missing_middle_uses_arithmetic_midpoint():
    lines = [horizontal(0), horizontal(0.25, 4), horizontal(2)]
    reference = LineString([(5, -1), (5, 3)])
    assert assign_elevations_by_reference_line(lines, 0, 10, reference) == [0, 5, 10]


def test_reversed_input_preserves_mapping():
    lines = [horizontal(2), horizontal(1), horizontal(0)]
    reference = LineString([(5, -1), (5, 3)])
    assert assign_elevations_by_reference_line(lines, 0, 10, reference) == [20, 10, 0]


def test_empty_input():
    assert assign_elevations_by_reference_line([], 0, 10) == []


@pytest.mark.parametrize("reference", [LineString(), LineString([(1, 1), (1, 1)])])
def test_degenerate_reference(reference):
    lines = [horizontal(2), horizontal(0)]
    assert assign_elevations_by_reference_line(lines, 0, 10, reference) == [0, 10]


def test_all_lines_miss():
    lines = [horizontal(2, 4), horizontal(0, 4), LineString()]
    reference = LineString([(5, -1), (5, 3)])
    assert assign_elevations_by_reference_line(lines, 0, 10, reference) == [0, 10, 20]


@pytest.mark.parametrize("interval", [10, -10, 0])
def test_one_sided_misses_extend_interval(interval):
    lines = [horizontal(-1, 4), horizontal(0), horizontal(2), horizontal(3, 4)]
    reference = LineString([(5, -2), (5, 4)])
    expected = [100 - interval, 100, 100 + interval, 100 + 2 * interval]
    assert assign_elevations_by_reference_line(lines, 100, interval, reference) == expected


def test_multiple_crossings_use_smallest_projection():
    reference = LineString([(5, -1), (5, 4)])
    multiple = LineString([(0, 2), (10, 2), (10, 0), (0, 0)])
    assert assign_elevations_by_reference_line([horizontal(1), multiple], 0, 10, reference) == [10, 0]


def test_equal_crossings_use_original_index():
    reference = LineString([(5, -1), (5, 3)])
    lines = [horizontal(1), horizontal(1)]
    assert assign_elevations_by_reference_line(lines, 0, 10, reference) == [0, 10]


def test_equal_fallback_projection_uses_strict_neighbors():
    lines = [horizontal(2), horizontal(0), horizontal(1, 4), horizontal(1)]
    reference = LineString([(5, -1), (5, 3)])
    assert assign_elevations_by_reference_line(lines, 0, 10, reference) == [20, 0, 10, 10]
    assert assign_elevations_by_reference_line(lines, 100, -10, reference) == [80, 100, 90, 90]


def test_empty_geometry_with_hit():
    reference = LineString([(5, -1), (5, 3)])
    assert assign_elevations_by_reference_line([LineString(), horizontal(1)], 0, 10, reference) == [-10, 0]


def test_only_equal_fallback_projection():
    reference = LineString([(5, -1), (5, 3)])
    lines = [horizontal(1, 4), horizontal(1)]
    assert assign_elevations_by_reference_line(lines, 0, 10, reference) == [0, 0]


def test_overlapping_intersection_uses_first_endpoint():
    reference = LineString([(5, -1), (5, 3)])
    overlap = LineString([(5, 2), (5, 0)])
    assert assign_elevations_by_reference_line([horizontal(1), overlap], 0, 10, reference) == [10, 0]


def test_collection_intersection_uses_first_point():
    reference = LineString([(5, -1), (5, 3)])
    collection = LineString([(0, 0), (10, 0), (10, 2), (5, 2), (5, 1)])
    assert assign_elevations_by_reference_line([horizontal(0.5), collection], 0, 10, reference) == [10, 0]
