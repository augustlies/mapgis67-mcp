"""Detect a usable elevation field already present in an attribute table.

This detector only checks attributes; the caller must extract vertex-stream Z.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from geopandas import GeoDataFrame


def detect_elevation_field(gdf: GeoDataFrame) -> str | None:
    if len(gdf) == 0 or len(gdf.columns) == 0:
        return None

    for candidate in ("高程", "ELEV", "ELEVATION", "H", "Z", "BSGC", "gc"):
        for column_index, column_name in enumerate(gdf.columns):
            if not isinstance(column_name, str):
                continue
            if column_name.casefold() != candidate.casefold():
                continue
            values = gdf.iloc[:, column_index]
            numeric = pd.to_numeric(values, errors="coerce")
            if (values.notna() & numeric.notna()).sum() / len(gdf) >= 0.5:
                return column_name
            break
    return None
