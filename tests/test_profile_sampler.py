import pytest
from shapely.geometry import LineString

from mapgis_mcp.profile_sampler import sample_profile


def horizontal(y, elevation):
    return LineString([(0, y), (10, y)]), float(elevation)


def vertical_profile():
    return LineString([(5, 0), (5, 10)])


def test_slanted_profile_hits_attribute_elevations_in_order():
    contours = [horizontal(0, 0), horizontal(5, 50), horizontal(10, 100)]
    result = sample_profile(contours, LineString([(0, -5), (10, 15)]), sample_count=41)
    distances = [distance for distance, _ in result]
    assert all(right > left for left, right in zip(distances, distances[1:]))
    for distance, elevation in zip((5 * 5**0.5 / 2, 5 * 5**0.5, 15 * 5**0.5 / 2), (0, 50, 100)):
        actual = min(result, key=lambda item: abs(item[0] - distance))
        assert actual[0] == pytest.approx(distance, abs=1e-6)
        assert actual[1] == pytest.approx(elevation, abs=1e-6)


def test_pchip_and_linear_are_distinct_but_exact_at_nodes():
    contours = [horizontal(0, 0), horizontal(5, 80), horizontal(10, 100)]
    profile = vertical_profile()
    pchip = sample_profile(contours, profile, method="pchip", sample_count=41)
    linear = sample_profile(contours, profile, method="linear", sample_count=41)
    assert pchip[20][1] == pytest.approx(80)
    assert linear[20][1] == pytest.approx(80)
    assert pchip[25][1] != pytest.approx(linear[25][1])


def test_pchip_plateau_has_no_overshoot():
    contours = [horizontal(5, 50), horizontal(7, 50)]
    result = sample_profile(contours, LineString([(5, 4), (5, 8)]), sample_count=101)
    assert max(abs(elevation - 50) for _, elevation in result) <= 1e-9


def test_pchip_valley_has_no_undershoot_or_nan():
    contours = [horizontal(0, 100), horizontal(5, 50), horizontal(10, 100)]
    result = sample_profile(contours, vertical_profile(), sample_count=201)
    assert min(elevation for _, elevation in result) >= 50 - 1e-9
    assert all(elevation == elevation for _, elevation in result)


def test_overlapping_intersections_are_averaged():
    contours = [(LineString([(0, 5), (10, 5)]), 30.0), (LineString([(4, 4), (6, 6)]), 70.0), horizontal(8, 90)]
    result = sample_profile(contours, vertical_profile(), sample_count=21)
    assert result[10][1] == pytest.approx(50)


def test_uncovered_ends_are_filled_from_nearest_contours():
    contours = [horizontal(2, 20), horizontal(4, 40), horizontal(6, 60)]
    profile = LineString([(5, -4), (5, 12)])
    result = sample_profile(contours, profile, sample_count=17)
    assert result[0] == pytest.approx((0.0, 20.0))
    assert result[-1] == pytest.approx((profile.length, 60.0))
    assert all(elevation == elevation for _, elevation in result)


def test_invalid_method_and_sample_count_are_rejected():
    with pytest.raises(ValueError, match="spline"):
        sample_profile([horizontal(1, 1)], vertical_profile(), method="spline")
    with pytest.raises(ValueError):
        sample_profile([horizontal(1, 1)], vertical_profile(), sample_count=1)
    assert len(sample_profile([horizontal(1, 1), horizontal(2, 2)], vertical_profile(), sample_count=7)) == 7


def test_empty_and_single_intersection_degenerate_cases():
    assert sample_profile([horizontal(1, 1)], LineString([(0, 0), (10, 0)])) == []
    result = sample_profile([horizontal(5, 50)], vertical_profile())
    assert len(result) == 1
    assert result[0][1] == pytest.approx(50)


def test_empty_inputs_return_empty():
    assert sample_profile([], vertical_profile()) == []
    assert sample_profile([horizontal(1, 1)], LineString()) == []


def test_cubic_runs_and_interpolates_nodes():
    contours = [horizontal(0, 0), horizontal(5, 80), horizontal(10, 100)]
    profile = vertical_profile()
    cubic = sample_profile(contours, profile, method="cubic", sample_count=41)
    pchip = sample_profile(contours, profile, method="pchip", sample_count=41)
    assert cubic[0][1] == pytest.approx(0)
    assert cubic[20][1] == pytest.approx(80)
    assert cubic[-1][1] == pytest.approx(100)
    assert any(left[1] != right[1] for left, right in zip(cubic, pchip))


def test_sampling_is_deterministic():
    contours = [horizontal(0, 0), horizontal(5, 50), horizontal(10, 100)]
    profile = LineString([(0, -5), (10, 15)])
    assert sample_profile(contours, profile, sample_count=23) == sample_profile(contours, profile, sample_count=23)