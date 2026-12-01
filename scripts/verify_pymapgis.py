#!/usr/bin/env python3
"""Read-only preflight and temporary export check for public PyMapGIS fixtures.

The default input is the seven USGS-derived fixtures bundled with mapgis2shp.
All conversion outputs are created in an automatically removed temporary
directory. The source files are hashed before and after the run.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import tempfile
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
from pymapgis import Reader


EXPECTED = {
    "LDZOFBA002.WL": (5327, "120afd623c772cf84f6ff3d42278d2b2e9154ec59667b5ada968e35d35924768"),
    "LDZOFBA003.WL": (664, "bb28d82f862f3bd9508e30d9d29c96c507e26c7d7cc383cc9f1e7d484ec6cc5f"),
    "LDZOFBA016.WT": (23, "fb7106b7216f115d2c853e74306c7f73fe4cb8bbd53765ee4248475d79a6997b"),
    "LDZOFBB001.WP": (1932, "ce0a135d406fc455caf072a10d9506bf0eb5801c789ae7ba964cb8b6ce684161"),
    "LDZOFBB002.WP": (9, "b4350f354e77f7cebcc8d90c97022e7534e8f4fea6e77126df0ffb00e16f5433"),
    "LDZOFBB003.WP": (461, "b79d53bd4d5905e8b2408fa8ba3f0b59d264d537a2bf5dba65f4ef55c45aaf82"),
    "LDZOFBB004.WP": (96, "99223e14ea920dd1acc349494aa51f035c648cf0d232a952930b99846a8397d1"),
}

SOFT_DELETE_FIELDS = {"active_flag", "active", "is_deleted", "deleted", "delete_flag"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize(value: Any) -> Any:
    if value is None or value is pd.NA:
        return None
    if isinstance(value, (dt.date, dt.datetime, dt.time)):
        return value.isoformat()
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, dict):
        return {str(key): normalize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [normalize(item) for item in value]
    return value


def attributes_equal(left: list[dict[str, Any]], right: list[dict[str, Any]]) -> bool:
    if len(left) != len(right):
        return False
    for left_row, right_row in zip(left, right):
        if left_row.keys() != right_row.keys():
            return False
        for key, left_value in left_row.items():
            right_value = right_row[key]
            if isinstance(left_value, (int, float)) and not isinstance(left_value, bool):
                if not isinstance(right_value, (int, float)) or not math.isclose(
                    float(left_value), float(right_value), rel_tol=1e-8, abs_tol=1e-7
                ):
                    return False
            elif left_value != right_value:
                return False
    return True


def attributes(frame: gpd.GeoDataFrame) -> list[dict[str, Any]]:
    columns = [column for column in frame.columns if column != frame.geometry.name]
    return [
        {str(column): normalize(value) for column, value in row.items()}
        for row in frame[columns].to_dict(orient="records")
    ]


def input_directory(value: str | None) -> Path:
    if value:
        directory = Path(value).expanduser().resolve(strict=True)
    else:
        from pymapgis.testing import testdata_path

        directory = Path(testdata_path()).resolve(strict=True)
    if not directory.is_dir():
        raise ValueError(f"input is not a directory: {directory}")
    return directory


def preflight(directory: Path) -> tuple[list[Path], dict[str, str]]:
    paths: list[Path] = []
    hashes: dict[str, str] = {}
    for name, (_, expected_hash) in EXPECTED.items():
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"expected a regular, non-symlink input file: {path}")
        actual_hash = sha256_file(path)
        if actual_hash != expected_hash:
            raise ValueError(f"fixture SHA-256 mismatch for {name}: {actual_hash}")
        paths.append(path)
        hashes[name] = actual_hash
    extra = sorted(
        path.name for path in directory.iterdir()
        if path.is_file() and path.suffix.lower() in {".wt", ".wl", ".wp"}
        and path.name not in EXPECTED
    )
    if extra:
        raise ValueError("unexpected MapGIS inputs in fixture directory: " + ", ".join(extra))
    return paths, hashes


def export_and_check(path: Path, output_dir: Path) -> dict[str, Any]:
    expected_count, expected_hash = EXPECTED[path.name]
    with Reader(path, read_graphic_params=True) as reader:
        source = reader.geodataframe.copy()
        field_names = [str(field[0]) for field in reader.fields]
        geometry_family = reader.shapeType
        source_count = len(reader)
        if source_count != expected_count:
            raise ValueError(f"record count mismatch for {path.name}: {source_count}")
        if source.empty or source.geometry.isna().any():
            raise ValueError(f"empty or null geometry in {path.name}")
        if source.crs is None:
            raise ValueError(f"CRS metadata unavailable in {path.name}")
        source_attributes = attributes(source)
        source_geometries = list(source.geometry)
        bbox = [float(value) for value in reader.bbox]
        soft_delete = [name for name in field_names if name.casefold() in SOFT_DELETE_FIELDS]

    format_results: dict[str, Any] = {}
    for suffix, driver in (("gpkg", "GPKG"), ("geojson", "GeoJSON")):
        output = output_dir / f"{path.stem}.{suffix}"
        source.to_file(output, driver=driver, index=False)
        exported = gpd.read_file(output)
        if len(exported) != source_count:
            raise ValueError(f"{driver} feature count mismatch for {path.name}")
        if list(exported.geometry.isna()).count(True):
            raise ValueError(f"{driver} produced null geometry for {path.name}")
        if exported.crs is None or not exported.crs.equals(source.crs):
            raise ValueError(f"{driver} CRS mismatch for {path.name}: {exported.crs}")
        exported_fields = [str(column) for column in exported.columns if column != exported.geometry.name]
        if exported_fields != [column for column in source.columns if column != source.geometry.name]:
            raise ValueError(f"{driver} attribute schema changed for {path.name}")
        if not attributes_equal(source_attributes, attributes(exported)):
            raise ValueError(f"{driver} attribute values changed for {path.name}")
        if not all(left.equals(right) for left, right in zip(source_geometries, exported.geometry)):
            raise ValueError(f"{driver} geometry changed for {path.name}")
        format_results[driver] = {
            "output_bytes": output.stat().st_size,
            "reopened_features": len(exported),
            "attribute_values_equal": True,
            "geometries_equal": True,
            "crs": str(exported.crs),
        }

    return {
        "file": path.name,
        "sha256": expected_hash,
        "features": source_count,
        "geometry_family": geometry_family,
        "geometry_types": sorted({geometry.geom_type for geometry in source_geometries}),
        "bbox": bbox,
        "crs": str(source.crs),
        "attribute_fields": field_names,
        "soft_delete_fields_found": soft_delete,
        "soft_delete_status": "field present; values reported only" if soft_delete else "not exercised: no recognized soft-delete field in this fixture",
        "exports": format_results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", help="directory containing the seven bundled fixture files")
    args = parser.parse_args()

    directory = input_directory(args.input_dir)
    paths, before = preflight(directory)
    with tempfile.TemporaryDirectory(prefix="mapgis67-pymapgis-") as temporary:
        output_dir = Path(temporary)
        layers = [export_and_check(path, output_dir) for path in paths]
        after = {path.name: sha256_file(path) for path in paths}
        if before != after:
            raise RuntimeError("source input hash changed during export")
        result = {
            "backend": {
                "distribution": "mapgis2shp",
                "version": importlib.metadata.version("mapgis2shp"),
                "import_name": "pymapgis",
            },
            "runtime": {
                "python": platform.python_version(),
                "system": platform.system(),
                "machine": platform.machine(),
            },
            "input_directory": os.fspath(directory),
            "input_mutated": False,
            "exports_retained": False,
            "temporary_export_count": 2 * len(layers),
            "layers": layers,
        }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
