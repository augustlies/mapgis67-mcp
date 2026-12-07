import geopandas as gpd
import pandas as pd

from mapgis_mcp.elevation_field_detector import detect_elevation_field


def test_preferred_field():
    frame = gpd.GeoDataFrame({"高程": [1, 2], "ELEV": [3, 4]})
    assert detect_elevation_field(frame) == "高程"


def test_empty_preferred_field_falls_back():
    frame = gpd.GeoDataFrame({"高程": [None, None], "ELEV": [3, 4]})
    assert detect_elevation_field(frame) == "ELEV"


def test_all_candidates_empty():
    fields = ("高程", "ELEV", "ELEVATION", "H", "Z", "BSGC", "gc")
    assert detect_elevation_field(gpd.GeoDataFrame({name: [None] for name in fields})) is None


def test_no_candidate():
    assert detect_elevation_field(gpd.GeoDataFrame({"name": [1, 2]})) is None


def test_exactly_half_numeric():
    assert detect_elevation_field(gpd.GeoDataFrame({"H": ["1.5", None]})) == "H"


def test_forty_nine_percent_numeric():
    frame = gpd.GeoDataFrame({"高程": [1] * 49 + [None] * 51, "ELEV": [2] * 100})
    assert detect_elevation_field(frame) == "ELEV"


def test_case_insensitive_preserves_column_name():
    assert detect_elevation_field(gpd.GeoDataFrame({"elev": [1, 2]})) == "elev"


def test_non_numeric_text_is_invalid():
    frame = gpd.GeoDataFrame({"高程": ["abc", "abc"], "Z": [1, 2]})
    assert detect_elevation_field(frame) == "Z"


def test_empty_rows():
    assert detect_elevation_field(gpd.GeoDataFrame({"高程": []})) is None


def test_no_columns():
    assert detect_elevation_field(gpd.GeoDataFrame(index=[0, 1])) is None


def test_gc_fallback():
    assert detect_elevation_field(gpd.GeoDataFrame({"gc": [1, 2]})) == "gc"


def test_same_candidate_uses_first_column():
    assert detect_elevation_field(gpd.GeoDataFrame({"h": [1, 2], "H": [3, 4]})) == "h"


def test_invalid_first_matching_column_skips_candidate():
    frame = gpd.GeoDataFrame({"h": [None, None], "H": [1, 2], "Z": [3, 4]})
    assert detect_elevation_field(frame) == "Z"


def test_missing_and_blank_values_are_invalid():
    frame = gpd.GeoDataFrame({"H": [None, pd.NA, float("nan"), " ", "abc", "1.5"]})
    assert detect_elevation_field(frame) is None


def test_priority_is_independent_of_column_order():
    frame = gpd.GeoDataFrame({"gc": [1], "BSGC": [2], "Z": [3], "H": [4], "ELEVATION": [5]})
    assert detect_elevation_field(frame) == "ELEVATION"


def test_duplicate_labels_use_first_column():
    frame = gpd.GeoDataFrame([[1, None], [2, None]], columns=["H", "H"])
    assert detect_elevation_field(frame) == "H"
