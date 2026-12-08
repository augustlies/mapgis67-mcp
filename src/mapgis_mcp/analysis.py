"""Pure-Python spatial analysis and geometry operations for MapGIS 6.x layers.

Every operation reads and writes native ``.wt`` / ``.wl`` / ``.wp`` files through
``pymapgis`` only: no MapGIS runtime, COM/OCX registration, dongle service,
32-bit Python, or external process is involved.

Write operations always stage to a hidden sibling file and publish with
``os.replace``; inputs are never modified.
"""

from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Any, Iterable, Sequence

import geopandas as gpd
import pandas as pd
import shapely
from pymapgis import Reader
from shapely import wkt as shapely_wkt
from shapely.geometry import GeometryCollection, LineString, MultiPolygon, Polygon
from shapely.ops import polygonize_full, unary_union

from .errors import MapGISError
from .local_backend import (
    _NATIVE_SUFFIXES,
    _NATIVE_WRITE_TYPES,
    _atomic_export_gdf,
    _atomic_write_native,
    _crs_summary,
    _normalize_value,
    _open_layer,
    _resolve_crs_param,
    _safe_where_mask,
)
from .native_writer import _encode_field_value
from .topology import build_regions

# Error codes that are intentionally local to this module: ``errors.ERRORS``
# is frozen for this phase, so ``ERR_CRS_MISMATCH`` and ``ERR_EMPTY_RESULT``
# are carried as plain strings on ``MapGISError``.
ERR_CRS_MISMATCH = "ERR_CRS_MISMATCH"
ERR_EMPTY_RESULT = "ERR_EMPTY_RESULT"

_INPUT_SUFFIXES = {".wt", ".wl", ".wp"}
_STANDARD_SUFFIXES = {".geojson", ".json", ".gpkg", ".shp"}
_STANDARD_OUTPUT_SUFFIXES = {".geojson", ".gpkg", ".shp"}
_NATIVE_SUFFIX_TO_KIND = {".wt": "point", ".wl": "line", ".wp": "polygon"}
_GEOM_TYPE_TO_KIND = {
    "Point": "point",
    "MultiPoint": "point",
    "LineString": "line",
    "LinearRing": "line",
    "MultiLineString": "line",
    "Polygon": "polygon",
    "MultiPolygon": "polygon",
}

_OVERLAY_OPERATIONS = {"intersection", "union", "difference"}
_CAP_STYLES = {"round", "flat", "square"}
_JOIN_STYLES = {"round", "mitre", "bevel"}
_SPATIAL_PREDICATES = {
    "within",
    "contains",
    "contains_properly",
    "covers",
    "covered_by",
    "intersects",
    "touches",
    "crosses",
    "overlaps",
}
_SJOIN_HOW = {"inner", "left"}

_EMPTY_REGION_REASONS = {"ERR_NO_REGIONS", "ERR_EMPTY_INPUT", "ERR_NO_GEOMETRY"}
_POLYGON_FIELD_PREFIX = "poly_"


def _invalid(message: str, hint: str = "") -> MapGISError:
    return MapGISError("ERR_INVALID_ARGUMENT", message, hint)


def _crs_error(message: str) -> MapGISError:
    return MapGISError(
        ERR_CRS_MISMATCH,
        message,
        "Reproject both layers to one CRS first, or pass target_crs_params to reproject them together.",
        rpc_code=-32602,
    )


def _empty_result(message: str, hint: str = "") -> MapGISError:
    return MapGISError(
        ERR_EMPTY_RESULT,
        message,
        hint or "All output features were empty; no file was written.",
        rpc_code=-32603,
    )


def _same_path(left: Path, right: Path) -> bool:
    return os.path.normcase(str(left.resolve())) == os.path.normcase(str(right.resolve()))


def _require_input(path: Any, label: str) -> Path:
    if path is None:
        raise _invalid(f"{label} is required")
    candidate = Path(str(path))
    if candidate.suffix.lower() not in _INPUT_SUFFIXES:
        raise _invalid(
            f"{label} must be a .wt, .wl, or .wp layer: {candidate}",
            "Pass an existing native MapGIS 6.x point, line, or region file.",
        )
    if not candidate.is_file():
        raise _invalid(f"{label} does not exist or is not a file: {candidate}")
    return candidate.resolve()


def _require_output(output_path: Any, inputs: Sequence[Path], overwrite: bool, suffix: str) -> Path:
    if output_path is None:
        raise _invalid("output_path is required")
    output = Path(str(output_path))
    if output.suffix.lower() != suffix:
        raise _invalid(
            f"output_path must end with {suffix} for this operation: {output}",
            "Native geometry output uses the MapGIS suffix matching the result geometry type.",
        )
    if not output.parent.is_dir():
        raise _invalid(f"output_path parent directory does not exist: {output.parent}")
    resolved = output.resolve()
    for source in inputs:
        if _same_path(resolved, source):
            raise _invalid(
                f"output_path must not be the same file as an input layer: {resolved}",
                "Choose a new output file; inputs are read-only for analysis operations.",
            )
    if resolved.exists() and not overwrite:
        raise _invalid(
            f"output_path already exists and overwrite=False: {resolved}",
            "Pass overwrite=True to replace an existing output file.",
        )
    return resolved


def _resolve_kind(shape_type: str, gdf: gpd.GeoDataFrame) -> str:
    kind = str(shape_type or "").lower()
    if kind in {"point", "line", "polygon"}:
        return kind
    types = {str(name).lower() for name in gdf.geometry.geom_type.dropna().unique()}
    if types and types <= {"point", "multipoint"}:
        return "point"
    if types and types <= {"linestring", "multilinestring"}:
        return "line"
    if types and types <= {"polygon", "multipolygon"}:
        return "polygon"
    raise _invalid("Unable to determine the layer geometry type", "Use a homogeneous .wt, .wl, or .wp layer.")


def _write_native(gdf: gpd.GeoDataFrame, output: Path, kind: str) -> int:
    """Stage a layer next to ``output``, validate it, then publish atomically."""
    result = _atomic_write_native(
        gdf,
        output,
        geometry_type=kind.upper(),
        require_features=True,
    )
    return int(result["feature_count"])


def _polygon_parts(geometry: Any) -> list[Polygon]:
    if geometry is None:
        return []
    try:
        if geometry.is_empty:
            return []
    except Exception:
        return []
    if isinstance(geometry, Polygon):
        return [geometry]
    if isinstance(geometry, MultiPolygon):
        return [part for part in geometry.geoms if isinstance(part, Polygon)]
    if isinstance(geometry, GeometryCollection):
        parts: list[Polygon] = []
        for member in geometry.geoms:
            parts.extend(_polygon_parts(member))
        return parts
    return []


def _valid_polygon_parts(geometry: Any) -> list[Polygon]:
    parts: list[Polygon] = []
    for part in _polygon_parts(geometry):
        try:
            fixed = shapely.make_valid(part)
        except Exception:
            continue
        parts.extend(piece for piece in _polygon_parts(fixed) if piece.area > 0)
    return parts


def _align_pair(
    gdf_a: gpd.GeoDataFrame,
    gdf_b: gpd.GeoDataFrame,
    target_crs_params: Any,
    label_a: str,
    label_b: str,
) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame, Any, str | None]:
    """Return CRS-aligned frames plus the output CRS and an optional warning."""
    crs_a, crs_b = gdf_a.crs, gdf_b.crs
    if target_crs_params is not None:
        target = _resolve_crs_param(target_crs_params, "target_crs_params")
        if crs_a is None or crs_b is None:
            raise _invalid(
                "target_crs_params requires both layers to carry CRS metadata",
                f"{label_a} CRS={crs_a}, {label_b} CRS={crs_b}.",
            )
        try:
            reprojected_a = gdf_a.to_crs(target)
            reprojected_b = gdf_b.to_crs(target)
        except Exception as exc:
            raise _invalid(f"Reprojection to target CRS failed: {exc}") from None
        return reprojected_a, reprojected_b, reprojected_a.crs, None
    if crs_a is not None and crs_b is not None:
        if crs_a == crs_b:
            return gdf_a, gdf_b, crs_a, None
        raise _crs_error(f"CRS mismatch: {label_a}={crs_a} vs {label_b}={crs_b}")
    missing = [label for label, crs in ((label_a, crs_a), (label_b, crs_b)) if crs is None]
    verb = "have" if len(missing) > 1 else "has"
    warning = f"{' and '.join(missing)} {verb} no CRS metadata; computed without projection and output has no CRS"
    return (
        gdf_a.set_crs(None, allow_override=True),
        gdf_b.set_crs(None, allow_override=True),
        None,
        warning,
    )


def _apply_target_crs(
    gdf: gpd.GeoDataFrame,
    target_crs_params: Any,
    label: str,
) -> tuple[gpd.GeoDataFrame, Any, str | None]:
    if target_crs_params is None:
        warning = None if gdf.crs is not None else f"{label} has no CRS metadata; output has no CRS"
        return gdf, gdf.crs, warning
    if gdf.crs is None:
        raise _invalid(
            "target_crs_params requires the input layer to carry CRS metadata",
            f"{label} has no CRS; set it with mapgis.reproject_layer first.",
        )
    target = _resolve_crs_param(target_crs_params, "target_crs_params")
    try:
        reprojected = gdf.to_crs(target)
    except Exception as exc:
        raise _invalid(f"Reprojection to target CRS failed: {exc}") from None
    return reprojected, reprojected.crs, None


def _ent_id(row: Any, index: Any, position: int) -> int:
    value = row.get("ID") if hasattr(row, "get") else None
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return int(value)
    if isinstance(index, int) and not isinstance(index, bool) and index >= 0:
        return int(index)
    return int(position)


def _clean_frame(frame: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Replace pandas NaN/NA in object columns so the native writer never sees 'nan'."""
    cleaned = frame.copy()
    for column in cleaned.columns:
        if column == cleaned.geometry.name:
            continue
        if cleaned[column].dtype == object:
            cleaned[column] = cleaned[column].where(cleaned[column].notna(), None)
    return cleaned


def build_regions_checked(
    input_wl_path: str | Path,
    output_wp_path: str | Path,
    *,
    tolerance: float = 1e-6,
    auto_clip: bool = True,
    min_line_length: float = 0.0,
    attr_fields: Sequence[str] | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Thin adapter over :func:`topology.build_regions`.

    The polygonisation algorithm is the existing ``topology.build_regions``
    implementation; this wrapper only maps its status payload onto the
    analysis-layer error contract (zero regions -> ``ERR_EMPTY_RESULT``).
    """
    source = _require_input(input_wl_path, "input_wl_path")
    output = Path(str(output_wp_path))
    try:
        result = build_regions(
            source,
            output,
            tolerance=float(tolerance),
            auto_clip=bool(auto_clip),
            min_line_length=float(min_line_length),
            attr_fields=attr_fields,
            overwrite=bool(overwrite),
        )
    except ValueError as exc:
        raise _invalid(str(exc)) from None
    if result.get("status") != "success":
        reason = str(result.get("reason") or "")
        if reason in _EMPTY_REGION_REASONS:
            raise _empty_result(
                f"Region build produced no closed region ({reason})",
                "Close the input line network, or enable auto_clip/min_line_length filtering.",
            )
        raise _invalid(
            f"Region build failed: {reason}",
            "Check the input layer, output path, and attributes.",
        )
    return {
        "regions_created": int(result["region_count"]),
        "output_wp_path": str(result["output_wp_path"]),
        "header_ok": bool(result["header_ok"]),
        "residual_line_count": int(result["residual_line_count"]),
        "unclosed_residuals": list(result["unclosed_residuals"]),
    }


def buffer_layer(
    input_path: str | Path,
    output_path: str | Path,
    distance: float,
    *,
    cap_style: str = "round",
    join_style: str = "round",
    resolution: int = 16,
    dissolve: bool = False,
    target_crs_params: dict[str, Any] | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Buffer point, line, or polygon input into a new ``.wp`` region layer."""
    try:
        distance_value = float(distance)
    except (TypeError, ValueError):
        raise _invalid(f"distance must be a number: {distance!r}") from None
    if not math.isfinite(distance_value):
        raise _invalid("distance must be finite")
    cap = str(cap_style or "").lower()
    join = str(join_style or "").lower()
    if cap not in _CAP_STYLES:
        raise _invalid(f"cap_style must be one of {sorted(_CAP_STYLES)}: {cap_style!r}")
    if join not in _JOIN_STYLES:
        raise _invalid(f"join_style must be one of {sorted(_JOIN_STYLES)}: {join_style!r}")
    if isinstance(resolution, bool) or not isinstance(resolution, int):
        raise _invalid(f"resolution must be an integer: {resolution!r}")
    if resolution < 1:
        raise _invalid("resolution must be at least 1")

    source = _require_input(input_path, "input_path")
    output = _require_output(output_path, [source], bool(overwrite), ".wp")
    shape_type, _fields, _bbox, gdf = _open_layer(str(source))
    kind = _resolve_kind(shape_type, gdf)
    input_count = len(gdf)
    if input_count == 0:
        raise _empty_result("Input layer contains no features")
    if distance_value < 0 and kind in {"line", "polygon"}:
        raise _invalid(
            f"Negative buffer distance is not meaningful for a {kind} layer: {distance_value}",
            "Use a positive distance; shrink operations are not supported for line/region layers.",
        )
    if distance_value == 0:
        raise _empty_result("Buffer distance 0 produces zero-area geometry")

    gdf, out_crs, warning = _apply_target_crs(gdf, target_crs_params, "input_path")
    geometries = [geom for geom in gdf.geometry if geom is not None and not geom.is_empty]
    if not geometries:
        raise _empty_result("Input layer has no non-empty geometry")

    try:
        if dissolve:
            built: Iterable[Any] = [
                shapely.buffer(
                    unary_union(geometries),
                    distance_value,
                    quad_segs=resolution,
                    cap_style=cap,
                    join_style=join,
                )
            ]
        else:
            built = [
                shapely.buffer(
                    geometry,
                    distance_value,
                    quad_segs=resolution,
                    cap_style=cap,
                    join_style=join,
                )
                for geometry in geometries
            ]
    except Exception as exc:
        raise MapGISError("ERR_INTERNAL", f"Buffer computation failed: {exc}") from None

    polygons: list[Polygon] = []
    for geometry in built:
        polygons.extend(_valid_polygon_parts(geometry))
    if not polygons:
        raise _empty_result("Buffer produced no area", "Increase the distance or check the input geometry.")

    frame = gpd.GeoDataFrame(
        {"ID": list(range(1, len(polygons) + 1))},
        geometry=polygons,
        crs=out_crs,
    )
    written = _write_native(frame, output, "polygon")
    return {
        "output_path": str(output),
        "input_feature_count": input_count,
        "output_feature_count": written,
        "distance": distance_value,
        "cap_style": cap,
        "join_style": join,
        "resolution": resolution,
        "dissolve": bool(dissolve),
        "output_geometry_type": "polygon",
        "crs": _crs_summary(out_crs),
        "crs_warning": warning,
        "header_ok": True,
    }


def overlay_layers(
    input_path_a: str | Path,
    input_path_b: str | Path,
    output_path: str | Path,
    operation: str,
    *,
    target_crs_params: dict[str, Any] | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Polygon overlay: intersection, union, or difference (A minus B)."""
    op = str(operation or "").lower()
    if op not in _OVERLAY_OPERATIONS:
        raise _invalid(f"operation must be one of {sorted(_OVERLAY_OPERATIONS)}: {operation!r}")
    path_a = _require_input(input_path_a, "input_path_a")
    path_b = _require_input(input_path_b, "input_path_b")
    output = _require_output(output_path, [path_a, path_b], bool(overwrite), ".wp")

    shape_a, _fields_a, _bbox_a, gdf_a = _open_layer(str(path_a))
    shape_b, _fields_b, _bbox_b, gdf_b = _open_layer(str(path_b))
    if _resolve_kind(shape_a, gdf_a) != "polygon" or _resolve_kind(shape_b, gdf_b) != "polygon":
        raise _invalid(
            "overlay_layers requires two polygon (.wp) layers",
            "Convert line/point inputs into regions first, e.g. with mapgis.topology_build_regions.",
        )
    count_a, count_b = len(gdf_a), len(gdf_b)
    if count_a == 0 or count_b == 0:
        raise _empty_result("Overlay input layer contains no features")

    gdf_a, gdf_b, out_crs, warning = _align_pair(gdf_a, gdf_b, target_crs_params, "input_path_a", "input_path_b")
    keep_a = ["ID"] if "ID" in gdf_a.columns else []
    keep_b = ["ID"] if "ID" in gdf_b.columns else []
    try:
        result = gpd.overlay(
            gdf_a[keep_a + [gdf_a.geometry.name]],
            gdf_b[keep_b + [gdf_b.geometry.name]],
            how=op,
            keep_geom_type=False,
        )
    except Exception as exc:
        raise MapGISError("ERR_INTERNAL", f"Overlay '{op}' failed: {exc}") from None

    polygons: list[Polygon] = []
    for geometry in result.geometry:
        polygons.extend(_valid_polygon_parts(geometry))
    if not polygons:
        raise _empty_result(
            f"Overlay '{op}' produced no area",
            "The inputs may not overlap; reduce the area or check the layer geometry.",
        )

    frame = gpd.GeoDataFrame(
        {"ID": list(range(1, len(polygons) + 1))},
        geometry=polygons,
        crs=out_crs,
    )
    written = _write_native(frame, output, "polygon")
    return {
        "output_path": str(output),
        "overlay_operation": op,
        "input_feature_count_a": count_a,
        "input_feature_count_b": count_b,
        "output_feature_count": written,
        "output_geometry_type": "polygon",
        "crs": _crs_summary(out_crs),
        "crs_warning": warning,
        "header_ok": True,
    }


def clip_layer(
    target_path: str | Path,
    clip_path: str | Path,
    output_path: str | Path,
    *,
    target_crs_params: dict[str, Any] | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Clip a polygon target layer by the clip layer's geometry itself."""
    target = _require_input(target_path, "target_path")
    mask_path = _require_input(clip_path, "clip_path")
    output = _require_output(output_path, [target, mask_path], bool(overwrite), ".wp")

    shape_t, _fields_t, _bbox_t, gdf_t = _open_layer(str(target))
    shape_m, _fields_m, _bbox_m, gdf_m = _open_layer(str(mask_path))
    if _resolve_kind(shape_t, gdf_t) != "polygon":
        raise _invalid("clip_layer requires a polygon (.wp) target layer")
    if len(gdf_t) == 0 or len(gdf_m) == 0:
        raise _empty_result("Clip input layer contains no features")

    gdf_t, gdf_m, out_crs, warning = _align_pair(gdf_t, gdf_m, target_crs_params, "target_path", "clip_path")
    mask_geometries = [geom for geom in gdf_m.geometry if geom is not None and not geom.is_empty]
    if not mask_geometries:
        raise _empty_result("Clip layer has no non-empty geometry")
    try:
        mask = unary_union(mask_geometries)
    except Exception as exc:
        raise MapGISError("ERR_INTERNAL", f"Clip mask union failed: {exc}") from None

    input_count = len(gdf_t)
    records: list[dict[str, Any]] = []
    removed = 0
    for position, (index, row) in enumerate(gdf_t.iterrows()):
        geometry = row.geometry
        if geometry is None or geometry.is_empty:
            removed += 1
            continue
        try:
            pieces = _valid_polygon_parts(shapely.intersection(geometry, mask))
        except Exception as exc:
            raise MapGISError("ERR_INTERNAL", f"Clip intersection failed: {exc}") from None
        if not pieces:
            removed += 1
            continue
        for piece in pieces:
            records.append({"ID": len(records) + 1, "source_ent_id": _ent_id(row, index, position), "geometry": piece})
    if not records:
        raise _empty_result(
            "Clip produced no area",
            "The target layer and clip layer do not overlap.",
        )

    frame = gpd.GeoDataFrame(records, geometry="geometry", crs=out_crs)
    written = _write_native(frame, output, "polygon")
    return {
        "output_path": str(output),
        "input_feature_count": input_count,
        "clipped_feature_count": written,
        "removed_feature_count": removed,
        "output_geometry_type": "polygon",
        "crs": _crs_summary(out_crs),
        "crs_warning": warning,
        "header_ok": True,
    }


def layer_statistics(
    input_path: str | Path,
    *,
    fields: Sequence[str] | None = None,
    area: bool = True,
    length: bool = True,
    centroid: bool = True,
    tolerance: float | None = None,
) -> dict[str, Any]:
    """Read-only area/length/centroid statistics. Never writes a file."""
    source = _require_input(input_path, "input_path")
    tolerance_value: float | None = None
    if tolerance is not None:
        try:
            tolerance_value = float(tolerance)
        except (TypeError, ValueError):
            raise _invalid(f"tolerance must be a number: {tolerance!r}") from None
        if not math.isfinite(tolerance_value) or tolerance_value <= 0:
            raise _invalid("tolerance must be a finite positive number")

    shape_type, field_defs, _bbox, gdf = _open_layer(str(source))
    kind = _resolve_kind(shape_type, gdf)
    requested = [str(name) for name in (fields or ())]
    available = {str(column) for column in gdf.columns if column != gdf.geometry.name}
    unknown = [name for name in requested if name not in available]
    if unknown:
        raise _invalid(
            f"Unknown field(s) requested: {', '.join(unknown)}",
            f"Available fields: {', '.join(sorted(available)) or '(none)'}",
        )

    per_feature: list[dict[str, Any]] = []
    total_area = 0.0
    total_length = 0.0
    geometry_col = gdf.geometry.name
    for position, (index, row) in enumerate(gdf.iterrows()):
        geometry = row[geometry_col]
        if geometry is not None and tolerance_value is not None:
            try:
                geometry = shapely.set_precision(geometry, tolerance_value)
            except Exception as exc:
                raise _invalid(f"Failed to apply tolerance={tolerance_value}: {exc}") from None
        valid = geometry is not None and not geometry.is_empty

        feature_area: float | None = None
        feature_length: float | None = None
        if valid and kind == "polygon":
            if area:
                feature_area = float(geometry.area)
                total_area += feature_area
            if length:
                feature_length = float(geometry.length)
                total_length += feature_length
        elif valid and kind == "line":
            if area:
                feature_area = 0.0
            if length:
                feature_length = float(geometry.length)
                total_length += feature_length
        elif valid and kind == "point":
            if area:
                feature_area = 0.0
            if length:
                feature_length = 0.0

        record: dict[str, Any] = {
            "ent_id": _ent_id(row, index, position),
            "area": feature_area,
            "length": feature_length,
            "centroid_x": None,
            "centroid_y": None,
        }
        if centroid and valid:
            try:
                point = geometry.centroid
            except Exception:
                point = None
            if point is not None and not point.is_empty:
                record["centroid_x"] = float(point.x)
                record["centroid_y"] = float(point.y)
        if requested:
            record["attributes"] = {name: row[name] for name in requested}
        per_feature.append(record)

    return {
        "feature_count": len(gdf),
        "geometry_type": kind,
        "total_area": total_area if area else None,
        "total_length": total_length if length else None,
        "per_feature": per_feature,
        "fields": requested,
        "field_definitions": [
            {"name": name, "type": ftype, "byte_length": blen} for name, ftype, blen in field_defs
        ],
        "tolerance": tolerance_value,
        "crs": _crs_summary(gdf.crs),
        "crs_warning": None if gdf.crs is not None else "input layer has no CRS metadata; coordinates are unprojected",
    }


def _join_field_names(point_columns: Iterable[str], polygon_fields: Sequence[str]) -> dict[str, str]:
    used = {str(name) for name in point_columns}
    rename: dict[str, str] = {}
    for name in polygon_fields:
        candidate = name if name not in used else f"{_POLYGON_FIELD_PREFIX}{name}"
        suffix = 2
        while candidate in used:
            candidate = f"{_POLYGON_FIELD_PREFIX}{name}_{suffix}"
            suffix += 1
        used.add(candidate)
        rename[name] = candidate
    return rename


def spatial_join(
    points_path: str | Path,
    polygons_path: str | Path,
    output_path: str | Path,
    *,
    predicate: str = "within",
    how: str = "inner",
    fields: Sequence[str] | None = None,
    target_crs_params: dict[str, Any] | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Attach polygon attributes to points by spatial predicate, writing a ``.wt``."""
    pred = str(predicate or "").lower()
    if pred not in _SPATIAL_PREDICATES:
        raise _invalid(f"predicate must be one of {sorted(_SPATIAL_PREDICATES)}: {predicate!r}")
    how_value = str(how or "").lower()
    if how_value not in _SJOIN_HOW:
        raise _invalid(f"how must be one of {sorted(_SJOIN_HOW)}: {how!r}")

    points = _require_input(points_path, "points_path")
    polygons = _require_input(polygons_path, "polygons_path")
    output = _require_output(output_path, [points, polygons], bool(overwrite), ".wt")

    shape_p, _fields_p, _bbox_p, gdf_p = _open_layer(str(points))
    shape_a, _fields_a, _bbox_a, gdf_a = _open_layer(str(polygons))
    if _resolve_kind(shape_p, gdf_p) != "point":
        raise _invalid("spatial_join requires a point (.wt) input for points_path")
    if _resolve_kind(shape_a, gdf_a) != "polygon":
        raise _invalid("spatial_join requires a polygon (.wp) input for polygons_path")

    point_count = len(gdf_p)
    if point_count == 0:
        raise _empty_result("Point layer contains no features")
    if len(gdf_a) == 0:
        raise _empty_result("Polygon layer contains no features")

    gdf_p, gdf_a, out_crs, crs_warning = _align_pair(gdf_p, gdf_a, target_crs_params, "points_path", "polygons_path")

    geometry_name_p = gdf_p.geometry.name
    point_columns = [str(column) for column in gdf_p.columns if column != geometry_name_p]
    available_fields = [str(column) for column in gdf_a.columns if column != gdf_a.geometry.name]
    selected = [str(name) for name in (fields if fields is not None else available_fields if available_fields else [])]
    unknown = [name for name in selected if name not in available_fields]
    if unknown:
        raise _invalid(
            f"Unknown polygon field(s) requested: {', '.join(unknown)}",
            f"Available polygon fields: {', '.join(available_fields) or '(none)'}",
        )

    rename = _join_field_names(point_columns, selected)
    right = gdf_a[selected + [gdf_a.geometry.name]].rename(columns=rename)
    try:
        joined = gpd.sjoin(gdf_p, right, how=how_value, predicate=pred)
    except Exception as exc:
        raise MapGISError("ERR_INTERNAL", f"Spatial join failed: {exc}") from None

    matched_index = set(joined.index[joined["index_right"].notna()]) if "index_right" in joined.columns else set()
    matched_count = len(matched_index)
    unmatched_count = max(point_count - matched_count, 0)
    if "index_right" in joined.columns:
        joined = joined.drop(columns=["index_right"])

    if len(joined) == 0:
        raise _empty_result(
            "Spatial join produced no matched feature",
            "Use how='left' to keep unmatched points, or change the predicate.",
        )

    if "ID" in joined.columns:
        joined["ID"] = pd.to_numeric(joined["ID"], errors="coerce").astype("Int64")
    joined = _clean_frame(gpd.GeoDataFrame(joined, geometry=geometry_name_p, crs=out_crs))
    written = _write_native(joined, output, "point")
    return {
        "output_path": str(output),
        "predicate": pred,
        "how": how_value,
        "input_point_count": point_count,
        "input_polygon_count": len(gdf_a),
        "matched_count": matched_count,
        "unmatched_count": unmatched_count,
        "output_feature_count": written,
        "attached_fields": rename,
        "output_geometry_type": "point",
        "crs": _crs_summary(out_crs),
        "crs_warning": crs_warning,
        "header_ok": True,
    }


def _prepare_write_target(
    output_path: Any,
    sources: Sequence[Path],
    overwrite: bool,
    allowed_suffixes: set[str],
) -> Path:
    if output_path is None:
        raise _invalid("output_path is required")
    output = Path(str(output_path))
    suffix = output.suffix.lower()
    if suffix not in allowed_suffixes:
        raise _invalid(
            f"unsupported output_path suffix: {suffix or '(none)'}",
            f"Supported suffixes: {', '.join(sorted(allowed_suffixes))}.",
        )
    if not output.parent.is_dir():
        raise _invalid(f"output_path parent directory does not exist: {output.parent}")
    resolved = output.resolve()
    for source in sources:
        if _same_path(resolved, source):
            raise _invalid(
                f"output_path must not be the same file as an input layer: {resolved}",
                "Choose a new output file; source layers are never overwritten in place.",
            )
    if resolved.exists() and not overwrite:
        raise _invalid(
            f"output_path already exists and overwrite=False: {resolved}",
            "Pass overwrite=True to replace an existing output file.",
        )
    return resolved


def _require_any_input(path: Any, label: str) -> Path:
    if path is None:
        raise _invalid(f"{label} is required")
    candidate = Path(str(path))
    if candidate.suffix.lower() not in (_INPUT_SUFFIXES | _STANDARD_SUFFIXES):
        raise _invalid(
            f"{label} must be a .wt/.wl/.wp layer or a .geojson/.json/.gpkg/.shp file: {candidate}",
            "Pass an existing native MapGIS layer or an OGR-readable standard vector file.",
        )
    if not candidate.is_file():
        raise _invalid(f"{label} does not exist or is not a file: {candidate}")
    return candidate.resolve()


def _read_layer(source: Path) -> tuple[str, gpd.GeoDataFrame]:
    if source.suffix.lower() in _INPUT_SUFFIXES:
        shape_type, _fields, _bbox, gdf = _open_layer(str(source))
        return shape_type, gdf
    try:
        gdf = gpd.read_file(str(source))
    except Exception as exc:
        raise _invalid(
            f"failed to read standard vector file '{source.name}': {exc}",
            "Verify the file is readable GeoJSON, GeoPackage, or Shapefile data.",
        ) from None
    return "", gdf


def _geometry_kind(geometry: Any) -> str | None:
    if geometry is None:
        return None
    return _GEOM_TYPE_TO_KIND.get(str(getattr(geometry, "geom_type", "")))


def _line_parts(geometry: Any) -> list[LineString]:
    if geometry is None or getattr(geometry, "is_empty", True):
        return []
    kind = getattr(geometry, "geom_type", "")
    if kind in ("LineString", "LinearRing"):
        return [LineString(list(geometry.coords))]
    if kind in ("MultiLineString", "GeometryCollection"):
        return [part for sub in getattr(geometry, "geoms", ()) for part in _line_parts(sub)]
    return []


def _polygonize_lines(
    gdf: gpd.GeoDataFrame,
    *,
    tolerance: float = 1e-6,
    auto_clip: bool = True,
) -> gpd.GeoDataFrame:
    """Node the line parts and polygonise them into a region frame."""
    lines = [part for geometry in gdf.geometry for part in _line_parts(geometry)]
    if not lines:
        raise _empty_result("Input layer has no line geometry to polygonise")
    if auto_clip:
        try:
            noded = unary_union(lines)
        except Exception as exc:
            raise MapGISError("ERR_INTERNAL", f"Line noding failed: {exc}") from None
        input_lines = _line_parts(noded) or lines
    else:
        input_lines = lines
    try:
        polygons_gc, _cuts, _dangles, _invalids = polygonize_full(input_lines)
    except Exception as exc:
        raise MapGISError("ERR_INTERNAL", f"Polygonisation failed: {exc}") from None
    polygons = sorted(
        (
            polygon
            for polygon in getattr(polygons_gc, "geoms", ())
            if isinstance(polygon, Polygon) and not polygon.is_empty and polygon.area > tolerance
        ),
        key=lambda polygon: (-polygon.area, polygon.bounds),
    )
    if not polygons:
        raise _empty_result(
            "No closed region was found in the line layer",
            "Close the line network or check that the lines actually bound an area.",
        )
    return gpd.GeoDataFrame(
        {"ID": list(range(1, len(polygons) + 1))},
        geometry=polygons,
        crs=gdf.crs,
    )


def export_native_layer(
    gdf: gpd.GeoDataFrame,
    output_path: Any,
    *,
    input_path: Any = None,
    auto_clip: bool = True,
) -> dict[str, Any]:
    """Write a frame to ``.wt``/``.wl``/``.wp`` atomically.

    Lines targetting ``.wp`` are polygonised (the classic MapGIS WL -> WP
    conversion); every other kind must match the suffix, never silently
    converted.
    """
    output = Path(str(output_path))
    suffix = output.suffix.lower()
    if suffix not in _NATIVE_SUFFIXES:
        raise _invalid(
            f"unsupported native output suffix: {suffix or '(none)'}",
            "Use .wt (point), .wl (line), or .wp (region).",
        )
    if input_path is not None and _same_path(output, Path(str(input_path))):
        raise _invalid(
            f"output_path must not be the same file as input_path: {output}",
            "Choose a new output path so the source layer is preserved.",
        )
    if len(gdf) == 0:
        raise _empty_result("Input layer contains no features")

    source_kind = _resolve_kind("", gdf)
    target_kind = _NATIVE_SUFFIX_TO_KIND[suffix]
    converted_from: str | None = None
    frame = gdf
    if source_kind != target_kind:
        if target_kind == "polygon" and source_kind == "line":
            frame = _polygonize_lines(gdf, auto_clip=auto_clip)
            converted_from = "line"
        else:
            raise _invalid(
                f"cannot write a {source_kind} layer as {suffix} ({target_kind})",
                "Native export preserves geometry type; only lines may be polygonised into a .wp region layer.",
            )

    result = _atomic_write_native(
        frame,
        output,
        geometry_type=_NATIVE_WRITE_TYPES[suffix],
        require_features=True,
    )
    return {
        **result,
        "source_geometry_type": source_kind,
        "output_geometry_type": target_kind,
        "converted_from": converted_from,
    }


def import_layer(
    input_path: Any,
    output_path: Any,
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Convert a standard vector file into a native MapGIS layer."""
    source = _require_any_input(input_path, "input_path")
    if source.suffix.lower() in _INPUT_SUFFIXES:
        raise _invalid(
            f"input_path is already a native MapGIS layer: {source.name}",
            "import_layer converts .geojson/.json/.gpkg/.shp into .wt/.wl/.wp.",
        )
    output = Path(str(output_path))
    suffix = output.suffix.lower()
    if suffix not in _NATIVE_SUFFIXES:
        raise _invalid(
            f"output_path must be .wt/.wl/.wp for import_layer: {output}",
            "Native output suffixes map to point (.wt), line (.wl), and region (.wp) layers.",
        )
    target = _prepare_write_target(output, [source], overwrite, set(_NATIVE_SUFFIXES))

    gdf = _read_layer(source)[1]
    if len(gdf) == 0:
        raise _empty_result("Input layer contains no features")
    kind = _resolve_kind("", gdf)
    expected = _NATIVE_SUFFIX_TO_KIND[suffix]
    if kind != expected:
        raise _invalid(
            f"input geometry type {kind} does not match {suffix} ({expected})",
            "import_layer never changes geometry type; use .wt for points, .wl for lines, .wp for polygons.",
        )

    result = _atomic_write_native(
        gdf,
        target,
        geometry_type=_NATIVE_WRITE_TYPES[suffix],
        require_features=True,
    )
    return {
        **result,
        "source_path": str(source),
        "source_format": source.suffix.lower().lstrip("."),
        "geometry_type": kind,
    }


def _native_field_meta(path: Path) -> dict[str, dict[str, Any]]:
    if path.suffix.lower() not in _INPUT_SUFFIXES:
        return {}
    try:
        with Reader(str(path)) as reader:
            meta = dict(reader._field_meta)
    except Exception:
        return {}
    return {str(field["name"]): field for field in meta.get("fields", [])}


def _validate_write_value(field: str, value: Any, meta: dict[str, dict[str, Any]]) -> None:
    """Reject unencodable/oversize values before they reach the truncating encoder."""
    if value is None:
        return
    field_meta = meta.get(field)
    try:
        if field_meta is not None:
            _encode_field_value(value, field_meta)
        elif isinstance(value, str):
            value.encode("gb18030", errors="strict")
    except MapGISError:
        raise
    except (UnicodeEncodeError, ValueError, TypeError) as exc:
        raise _invalid(
            f"value for field '{field}' cannot be stored in GB18030: {exc}",
            "Shorten or replace the value; written values are never truncated.",
        ) from None


def field_statistics(
    input_path: Any,
    *,
    fields: Sequence[str] | None = None,
    where: str | None = None,
) -> dict[str, Any]:
    """Per-field count / null_count / distinct (+ min/max/mean for numerics)."""
    source = _require_any_input(input_path, "input_path")
    _shape_type, gdf = _read_layer(source)
    if len(gdf) == 0:
        raise _empty_result("Input layer contains no features")

    geometry_name = gdf.geometry.name
    available = [str(column) for column in gdf.columns if column != geometry_name]
    requested = [str(name) for name in (fields or available)]
    unknown = [name for name in requested if name not in available]
    if unknown:
        raise _invalid(
            f"Unknown field(s) requested: {', '.join(unknown)}",
            f"Available fields: {', '.join(available) or '(none)'}",
        )
    if not requested:
        raise _invalid("Layer has no attribute fields to summarise")

    filtered = gdf
    if where is not None:
        filtered = gdf[_safe_where_mask(gdf, str(where))]

    statistics: dict[str, Any] = {}
    for name in requested:
        series = filtered[name]
        missing = _null_mask(series)
        non_null = series[~missing]
        count = int(non_null.size)
        entry: dict[str, Any] = {
            "count": count,
            "null_count": int(missing.sum()),
            "distinct": int(non_null.nunique()),
        }
        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series) and count:
            entry["min"] = _normalize_value(non_null.min())
            entry["max"] = _normalize_value(non_null.max())
            entry["mean"] = float(non_null.mean())
        statistics[name] = entry
    return statistics


def _numeric_field(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _null_mask(series: pd.Series) -> pd.Series:
    """Native MapGIS has no text NULL: an empty string is the missing state."""
    mask = series.isna()
    if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
        mask = mask | series.eq("")
    return mask


def clean_attributes(
    input_path: Any,
    output_path: Any,
    rules: dict[str, Any],
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Apply fill / drop_null / clamp / replace rules and write a new layer."""
    source = _require_any_input(input_path, "input_path")
    if not isinstance(rules, dict) or not rules:
        raise _invalid("rules must be a non-empty mapping of field name to rule")
    output = Path(str(output_path))
    suffix = output.suffix.lower()
    if suffix not in _NATIVE_SUFFIXES and suffix not in _STANDARD_OUTPUT_SUFFIXES:
        raise _invalid(
            f"unsupported output_path suffix: {suffix or '(none)'}",
            "Use .wt/.wl/.wp or .geojson/.gpkg/.shp.",
        )
    target = _prepare_write_target(output, [source], overwrite, {suffix})

    shape_type, gdf = _read_layer(source)
    if len(gdf) == 0:
        raise _empty_result("Input layer contains no features")
    kind = _resolve_kind(shape_type, gdf)
    geometry_name = gdf.geometry.name
    native_output = suffix in _NATIVE_SUFFIXES
    if native_output and _NATIVE_SUFFIX_TO_KIND[suffix] != kind:
        raise _invalid(
            f"output suffix {suffix} does not match the {kind} layer",
            "Cleaning preserves geometry type; use .wt for points, .wl for lines, .wp for regions.",
        )
    meta = _native_field_meta(source) if native_output else {}

    frame = gdf.copy()
    changes: dict[str, Any] = {}
    for raw_field, rule in rules.items():
        field = str(raw_field)
        if field == geometry_name or field not in frame.columns:
            available = [str(column) for column in frame.columns if column != geometry_name]
            raise _invalid(
                f"Unknown attribute field '{field}'",
                f"Available fields: {', '.join(available) or '(none)'}",
            )
        try:
            field.encode("gb18030", errors="strict")
        except UnicodeEncodeError as exc:
            raise _invalid(f"Field name '{field}' is not GB18030-encodable: {exc}") from None
        if not isinstance(rule, dict):
            raise _invalid(f"rule for field '{field}' must be a mapping")
        op = str(rule.get("op") or "").lower()
        series = frame[field]

        if op == "fill":
            if "value" not in rule:
                raise _invalid(f"fill rule for '{field}' requires 'value'")
            value = rule["value"]
            if value is None:
                raise _invalid(f"fill rule for '{field}' requires a non-null 'value'")
            if native_output:
                _validate_write_value(field, value, meta)
            if _numeric_field(series) and not isinstance(value, (int, float)):
                raise _invalid(f"fill rule for numeric field '{field}' requires a numeric value")
            missing = _null_mask(series)
            filled = int(missing.sum())
            frame[field] = series.mask(missing, value)
            changes[field] = {"op": op, "filled": filled}
        elif op == "drop_null":
            before = len(frame)
            frame = frame[~_null_mask(frame[field])]
            changes[field] = {"op": op, "dropped": int(before - len(frame))}
        elif op == "clamp":
            if not _numeric_field(series):
                raise _invalid(f"clamp rule requires a numeric field: '{field}'")
            lower = rule.get("min")
            upper = rule.get("max")
            if lower is None and upper is None:
                raise _invalid(f"clamp rule for '{field}' requires 'min' and/or 'max'")
            if lower is not None and upper is not None and float(lower) > float(upper):
                raise _invalid(f"clamp rule for '{field}' has min > max")
            before = int(series.notna().sum())
            frame[field] = series.clip(lower=lower, upper=upper)
            changed = int((frame[field].fillna(series) != series.fillna(series)).sum())
            changes[field] = {"op": op, "clamped": changed, "non_null": before}
        elif op == "replace":
            if "from" not in rule or "to" not in rule:
                raise _invalid(f"replace rule for '{field}' requires 'from' and 'to'")
            source_value = rule["from"]
            target_value = rule["to"]
            if native_output:
                _validate_write_value(field, target_value, meta)
            mask = _null_mask(series) if source_value is None else (series == source_value)
            replaced = int(mask.sum())
            if replaced:
                if not pd.api.types.is_object_dtype(series) and not isinstance(target_value, (int, float)):
                    frame[field] = series.astype(object)
                frame[field] = frame[field].where(~mask, target_value)
            changes[field] = {"op": op, "replaced": replaced}
        else:
            raise _invalid(
                f"unsupported cleaning op '{op}' for field '{field}'",
                "Use one of: fill, drop_null, clamp, replace.",
            )

    if len(frame) == 0:
        raise _empty_result("Cleaning removed every feature; no file was written")

    if native_output:
        result = _atomic_write_native(
            frame,
            target,
            geometry_type=_NATIVE_WRITE_TYPES[suffix],
            require_features=True,
        )
        header_ok = bool(result["header_ok"])
        size = int(result["size"])
    else:
        _atomic_export_gdf(frame, target, suffix.lstrip("."))
        header_ok = False
        size = target.stat().st_size
    return {
        "input_path": str(source),
        "output_path": str(target),
        "output_format": suffix.lstrip("."),
        "feature_count": len(frame),
        "fields_cleaned": changes,
        "header_ok": header_ok,
        "size": size,
    }


def update_geometry(
    input_path: Any,
    output_path: Any,
    updates: Sequence[dict[str, Any] | str],
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Replace feature geometry by ``ent_id`` using WKT, preserving attributes."""
    source = _require_any_input(input_path, "input_path")
    if not updates:
        raise _invalid("updates must be a non-empty list of {ent_id, wkt} items")
    output = Path(str(output_path))
    suffix = output.suffix.lower()
    if suffix not in _NATIVE_SUFFIXES and suffix not in _STANDARD_OUTPUT_SUFFIXES:
        raise _invalid(
            f"unsupported output_path suffix: {suffix or '(none)'}",
            "Use .wt/.wl/.wp or .geojson/.gpkg/.shp.",
        )
    target = _prepare_write_target(output, [source], overwrite, {suffix})

    shape_type, gdf = _read_layer(source)
    if len(gdf) == 0:
        raise _empty_result("Input layer contains no features")
    kind = _resolve_kind(shape_type, gdf)
    native_output = suffix in _NATIVE_SUFFIXES
    if native_output and _NATIVE_SUFFIX_TO_KIND[suffix] != kind:
        raise _invalid(
            f"output suffix {suffix} does not match the {kind} layer",
            "update_geometry preserves geometry type; use .wt for points, .wl for lines, .wp for regions.",
        )

    id_to_position: dict[int, int] = {}
    for position, (index, row) in enumerate(gdf.iterrows()):
        id_to_position[position + 1] = position
        entity_id = _ent_id(row, index, position)
        id_to_position.setdefault(entity_id, position)

    geometries = list(gdf.geometry)
    updated: list[int] = []
    for item in updates:
        if not isinstance(item, dict) or "ent_id" not in item or "wkt" not in item:
            raise _invalid("each update must provide 'ent_id' and 'wkt'")
        try:
            entity_id = int(item["ent_id"])
        except (TypeError, ValueError):
            raise _invalid(f"ent_id must be an integer: {item['ent_id']!r}") from None
        position = id_to_position.get(entity_id)
        if position is None:
            raise _invalid(
                f"Unknown ent_id {entity_id}",
                "Query the layer to obtain valid ent_id values.",
            )
        try:
            geometry = shapely_wkt.loads(str(item["wkt"]))
        except Exception as exc:
            raise _invalid(f"Invalid WKT for ent_id {entity_id}: {exc}") from None
        if geometry is None or geometry.is_empty:
            raise _invalid(f"WKT for ent_id {entity_id} is empty")
        geometry_kind = _geometry_kind(geometry)
        if geometry_kind != kind:
            raise _invalid(
                f"ent_id {entity_id}: {getattr(geometry, 'geom_type', 'unknown')} does not match the {kind} layer",
                "update_geometry never converts geometry type.",
            )
        geometries[position] = geometry
        updated.append(entity_id)

    frame = gdf.copy()
    frame = frame.set_geometry(gpd.GeoSeries(geometries, index=gdf.index, crs=gdf.crs))
    if native_output:
        result = _atomic_write_native(
            frame,
            target,
            geometry_type=_NATIVE_WRITE_TYPES[suffix],
            require_features=True,
        )
        header_ok = bool(result["header_ok"])
        size = int(result["size"])
    else:
        _atomic_export_gdf(frame, target, suffix.lstrip("."))
        header_ok = False
        size = target.stat().st_size
    return {
        "input_path": str(source),
        "output_path": str(target),
        "output_format": suffix.lstrip("."),
        "updated": len(updated),
        "updated_ent_ids": updated,
        "feature_count": len(frame),
        "header_ok": header_ok,
        "size": size,
    }


def contour_assign_elevation(
    input_path: str | Path,
    output_path: str | Path,
    *,
    elevation_field: str = "auto",
    start_elevation: float | None = None,
    interval: float | None = None,
    reference_line: Sequence[Sequence[float]] | None = None,
    overwrite: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    from .contour_elevation_assigner import assign_elevations_by_reference_line
    from .elevation_field_detector import detect_elevation_field
    from .native_writer import backup_before_replace, update_native_attributes

    source = _require_input(input_path, "input_path")
    if source.suffix.lower() != ".wl":
        raise _invalid("input_path must be a .wl layer")
    shape_type, field_defs, _bbox, gdf = _open_layer(str(source))
    if _resolve_kind(shape_type, gdf) != "line":
        raise _invalid("input_path must contain line geometry")
    columns = [column for column in gdf.columns if column != gdf.geometry.name]
    if elevation_field != "auto":
        resolved_field = next(
            (column for column in columns if str(column).casefold() == elevation_field.casefold()), None
        )
        if resolved_field is None:
            raise _invalid("Unknown elevation_field", f"Available fields: {', '.join(map(str, columns))}")
    else:
        resolved_field = detect_elevation_field(gdf)
        if resolved_field is None:
            resolved_field = next(
                (column for candidate in ("高程", "ELEV", "ELEVATION", "H", "Z", "BSGC", "gc")
                 for column in columns
                 if str(column).casefold() == candidate.casefold()
                 and (len(gdf) == 0 or gdf[column].notna().mean() < 0.5)), None
            )
        if resolved_field is None:
            raise _invalid(
                "No elevation candidate field found",
                "目标图层没有高程候选字段，请显式指定 elevation_field 或先建字段",
            )
    if interval is not None:
        try:
            interval = float(interval)
        except (TypeError, ValueError, OverflowError):
            raise _invalid("interval must be a non-zero finite number") from None
        if not math.isfinite(interval) or interval == 0:
            raise _invalid("interval must be a non-zero finite number")
    if reference_line is not None:
        try:
            if isinstance(reference_line, (str, bytes)) or len(reference_line) < 2:
                raise ValueError
            points = []
            for point in reference_line:
                if isinstance(point, (str, bytes)) or len(point) != 2:
                    raise ValueError
                coordinates = [float(coordinate) for coordinate in point]
                if not all(math.isfinite(coordinate) for coordinate in coordinates):
                    raise ValueError
                points.append(coordinates)
            reference_line = points
        except (TypeError, ValueError, OverflowError):
            raise _invalid("reference_line must contain at least two finite XY points") from None
        if start_elevation is None or interval is None:
            raise _invalid("reference_line requires start_elevation and interval")
    if start_elevation is not None:
        try:
            start_elevation = float(start_elevation)
        except (TypeError, ValueError, OverflowError):
            raise _invalid("start_elevation must be a finite number") from None
        if not math.isfinite(start_elevation):
            raise _invalid("start_elevation must be a finite number")
    if (start_elevation is None) != (interval is None):
        raise _invalid("start_elevation and interval must be provided together")
    output = _require_output(output_path, inputs=(source,), overwrite=overwrite, suffix=".wl")
    before_rate = float(gdf[resolved_field].notna().mean()) if len(gdf) else 1.0
    lines = [geometry if geometry is not None else LineString() for geometry in gdf.geometry]
    ref = LineString(reference_line) if reference_line else None
    if start_elevation is None and interval is None:
        values = list(gdf[resolved_field])
    else:
        values = assign_elevations_by_reference_line(lines, start_elevation, interval, ref)
    if len(values) != len(gdf):
        raise MapGISError("ERR_INTERNAL", "elevation series length does not match layer")
    try:
        values = [float(value) for value in values]
        if not all(math.isfinite(value) for value in values):
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise MapGISError("ERR_INTERNAL", "elevation series contains missing or non-finite values") from None
    non_intersecting_count = sum(not line.intersects(ref) for line in lines) if ref is not None else 0
    updates = [
        {"ent_id": index + 1, "fields": {resolved_field: value}}
        for index, value in enumerate(values)
    ]
    update_native_attributes(source, output, updates, dry_run=True)
    after_rate = 1.0
    if not dry_run:
        if output.exists():
            backup_before_replace(output)
        update_native_attributes(source, output, updates, dry_run=False)
        _, _, _, written = _open_layer(str(output))
        after_rate = float(written[resolved_field].notna().mean()) if len(written) else 1.0
        if after_rate != 1.0:
            raise MapGISError("ERR_INTERNAL", "elevation coverage is not 100% after write")
        neighbours_match = len(written) == len(gdf)
        if "ID" in gdf.columns:
            neighbours_match = neighbours_match and "ID" in written.columns and list(gdf["ID"]) == list(written["ID"])
        if "长度" in gdf.columns:
            neighbours_match = neighbours_match and "长度" in written.columns and all(
                math.isclose(before, after, rel_tol=1e-9)
                for before, after in zip(gdf["长度"], written["长度"])
            )
        if not neighbours_match:
            raise MapGISError("ERR_INTERNAL", "attribute write corrupted neighbouring fields")
    backup = output.with_name(output.name + ".bak")
    return {
        "output_path": str(output), "elevation_field": resolved_field,
        "total": int(len(gdf)), "updated": int(len(updates)),
        "nonnull_before": before_rate, "nonnull_after": after_rate,
        "start_elevation": start_elevation, "interval": interval,
        "reference_line_used": bool(reference_line),
        "interpolated_count": int(non_intersecting_count), "dry_run": bool(dry_run),
        "series": [{"ent_id": index + 1, "elevation": value} for index, value in enumerate(values)],
        "backup_path": str(backup) if backup.exists() else None,
    }


def sample_profile(
    contour_path: str | Path,
    output_path: str | Path,
    *,
    profile_line: Sequence[Sequence[float]],
    elevation_field: str = "auto",
    method: str = "pchip",
    sample_count: int | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    from .elevation_field_detector import detect_elevation_field
    from .profile_sampler import sample_profile as sample_contours

    source = _require_input(contour_path, "contour_path")
    if source.suffix.lower() != ".wl":
        raise _invalid("contour_path must be a .wl layer")
    shape_type, field_defs, _bbox, gdf = _open_layer(str(source))
    if _resolve_kind(shape_type, gdf) != "line":
        raise _invalid("contour_path must contain line geometry")
    try:
        if isinstance(profile_line, (str, bytes)) or len(profile_line) < 2:
            raise ValueError
        coordinates = []
        for point in profile_line:
            if isinstance(point, (str, bytes)) or len(point) != 2:
                raise ValueError
            values = [float(value) for value in point]
            if not all(math.isfinite(value) for value in values):
                raise ValueError
            coordinates.append(values)
        profile_geom = LineString(coordinates)
        if not math.isfinite(profile_geom.length) or profile_geom.length <= 0:
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise _invalid("profile_line must contain at least two finite XY points and have positive length") from None
    if method not in ("pchip", "linear", "cubic"):
        raise _invalid("method must be one of: pchip, linear, cubic")
    if sample_count is not None and (
        not isinstance(sample_count, int) or isinstance(sample_count, bool) or sample_count < 2
    ):
        raise _invalid("sample_count must be an integer >= 2")
    columns = [column for column in gdf.columns if column != gdf.geometry.name]
    if elevation_field != "auto":
        resolved_field = next(
            (column for column in columns if str(column).casefold() == str(elevation_field).casefold()), None
        )
        if resolved_field is None:
            raise _invalid("Unknown elevation_field", f"Available fields: {', '.join(map(str, columns))}")
    else:
        resolved_field = detect_elevation_field(gdf)
        if resolved_field is None:
            raise _invalid("No usable elevation field found", "图层没有可用高程字段（需存在且非空率 ≥ 50%）")
    contours = []
    for geometry, elevation in zip(gdf.geometry, gdf[resolved_field]):
        if geometry is None or geometry.is_empty:
            continue
        try:
            elevation = float(elevation)
        except (TypeError, ValueError, OverflowError):
            continue
        if math.isfinite(elevation):
            contours.append((geometry, elevation))
    if len(contours) < 2:
        raise MapGISError(ERR_EMPTY_RESULT, "At least two contours with finite elevations are required")
    suffix = Path(str(output_path)).suffix.lower()
    if suffix not in {".json", ".csv"}:
        raise _invalid("output_path must end with .json or .csv")
    output = _require_output(output_path, inputs=(source,), overwrite=overwrite, suffix=suffix)
    points = sample_contours(
        contours, profile_geom, elev_field=resolved_field, method=method, sample_count=sample_count
    )
    if len(points) < 2:
        raise MapGISError(ERR_EMPTY_RESULT, "Profile requires at least two distinct contour intersections")
    try:
        if any(not isinstance(point, tuple) or len(point) != 2 for point in points):
            raise ValueError
        points = [(float(distance), float(elevation)) for distance, elevation in points]
        if not all(math.isfinite(value) for point in points for value in point):
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise MapGISError("ERR_INTERNAL", "profile samples must contain finite distance/elevation pairs") from None
    if any(left[0] >= right[0] for left, right in zip(points, points[1:])):
        raise MapGISError("ERR_INTERNAL", "profile distances are not strictly increasing")
    import json
    import tempfile

    from .native_writer import backup_before_replace
    from .profile_sampler import _intersection_points

    cross_count = sum(
        len(_intersection_points(geometry.intersection(profile_geom))) for geometry, _ in contours
    )
    profile = [{"distance": distance, "elevation": elevation} for distance, elevation in points]
    metadata = {
        "method": method, "elevation_field": resolved_field, "contour_count": int(len(contours)),
        "cross_count": int(cross_count), "sample_count": int(len(points)),
        "profile_length": float(profile_geom.length),
        "elevation_min": min(elevation for _, elevation in points),
        "elevation_max": max(elevation for _, elevation in points),
    }
    backup = output.with_name(output.name + ".bak")
    if output.exists() and overwrite:
        backup_before_replace(output)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=output.parent,
            prefix=f".{output.name}.", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            if suffix == ".json":
                stream.write(json.dumps({"profile": profile, "metadata": metadata}, ensure_ascii=False, indent=2))
            else:
                stream.write("distance,elevation\n")
                for distance, elevation in points:
                    stream.write(f"{distance:.6f},{elevation:.6f}\n")
        os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {
        "output_path": str(output), **metadata, "strictly_increasing": True,
        "backup_path": str(backup) if backup.exists() else None, "profile": profile,
    }


__all__ = [
    "ERR_CRS_MISMATCH",
    "ERR_EMPTY_RESULT",
    "build_regions_checked",
    "buffer_layer",
    "overlay_layers",
    "clip_layer",
    "layer_statistics",
    "spatial_join",
    "export_native_layer",
    "import_layer",
    "field_statistics",
    "clean_attributes",
    "update_geometry",
]


def attribute_join(
    layer_path: str | Path,
    table_path: str | Path,
    layer_key: str,
    table_key: str,
    output_path: str | Path,
    *,
    fields: Sequence[str] | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    from .attribute_table import read_table
    from .native_writer import backup_before_replace

    source = _require_input(layer_path, "layer_path")
    shape_type, _metadata, _bbox, gdf = _open_layer(str(source))

    def resolve(name: str, available: Sequence[str], label: str) -> str:
        for candidate in available:
            if str(candidate).casefold() == str(name).casefold():
                return candidate
        raise _invalid(f"{label} does not exist: {name}", f"Available fields: {', '.join(map(str, available))}")

    def normalize(value: Any) -> str | None:
        if value is None or pd.isna(value):
            return None
        text = str(value).strip()
        if not text or text.casefold() == "null":
            return None
        try:
            number = float(text)
            return str(int(number)) if math.isfinite(number) and number.is_integer() else repr(number)
        except (ValueError, OverflowError):
            return text

    layer_key_resolved = resolve(layer_key, list(gdf.columns), "layer_key")
    table_fields, rows = read_table(table_path)
    names = [field["name"] for field in table_fields]
    table_key_resolved = resolve(table_key, names, "table_key")
    key_index = names.index(table_key_resolved)
    selected = [name for name in names if name != table_key_resolved] if fields is None else [resolve(name, names, "field") for name in fields]
    if table_key_resolved in selected or len(set(selected)) != len(selected):
        raise _invalid("fields must be distinct and must not contain table_key")
    lookup = {}
    for row in rows:
        key = normalize(row[key_index])
        if key is None:
            continue
        if key in lookup:
            raise _invalid(f"table_key has duplicate values: {key}")
        lookup[key] = row
    occupied = {str(name).casefold() for name in gdf.columns}
    added_fields, renamed = [], {}
    for name in selected:
        new_name = name
        counter = 2
        while new_name.casefold() in occupied:
            new_name = f"{name}_{counter}"
            counter += 1
        occupied.add(new_name.casefold())
        added_fields.append(new_name)
        if new_name != name:
            renamed[name] = new_name
    matched_rows = [lookup.get(normalize(value)) for value in gdf[layer_key_resolved]]
    joined_gdf = gdf.copy()
    for name, new_name in zip(selected, added_fields):
        column_index = names.index(name)
        joined_gdf[new_name] = pd.Series(
            [row[column_index] if row is not None else None for row in matched_rows],
            index=gdf.index, dtype=object,
        )
    output = _require_output(output_path, inputs=(source,), overwrite=overwrite, suffix=source.suffix.lower())
    if _same_path(output, Path(table_path)):
        raise _invalid("output_path must not be the same file as table_path")
    kind = _resolve_kind(shape_type, joined_gdf)
    if output.exists():
        backup_before_replace(output)
    _write_native(joined_gdf, output, kind)
    matched = sum(row is not None for row in matched_rows)
    return {
        "output_path": str(output), "layer_path": str(source), "table_path": str(table_path),
        "layer_key": layer_key_resolved, "table_key": table_key_resolved,
        "total": int(len(gdf)), "matched": int(matched), "unmatched": int(len(gdf) - matched),
        "added_fields": added_fields, "renamed": renamed, "table_rows": int(len(rows)),
    }


def excel_convert(
    direction: str,
    source_path: str | Path,
    output_path: str | Path,
    *,
    sheet: int | str = 0,
    overwrite: bool = False,
) -> dict[str, Any]:
    from datetime import date, datetime
    from tempfile import NamedTemporaryFile

    from openpyxl import Workbook, load_workbook

    from .attribute_table import read_wat, write_wat
    from .native_writer import backup_before_replace

    source = Path(source_path).resolve()
    if not source.is_file():
        raise _invalid(f"source_path does not exist or is not a file: {source}")
    suffixes = (source.suffix.lower(), Path(output_path).suffix.lower())
    inferred = {(".xlsx", ".wat"): "import", (".wat", ".xlsx"): "export"}.get(suffixes)
    if direction == "auto":
        direction = inferred
    if direction not in {"import", "export"} or direction != inferred:
        raise _invalid("direction and source/output suffixes must match import (.xlsx to .wat) or export (.wat to .xlsx)")
    output = _require_output(output_path, inputs=(source,), overwrite=overwrite, suffix=".wat" if direction == "import" else ".xlsx")
    if direction == "import":
        workbook = load_workbook(source, read_only=True)
        try:
            if isinstance(sheet, int) and not isinstance(sheet, bool) and 0 <= sheet < len(workbook.worksheets):
                worksheet = workbook.worksheets[sheet]
            elif isinstance(sheet, str) and sheet in workbook.sheetnames:
                worksheet = workbook[sheet]
            else:
                raise _invalid(f"Unknown worksheet: {sheet}")
            iterator = worksheet.iter_rows(values_only=True)
            header = next(iterator, ())
            names = [str(value).strip() if value is not None else "" for value in header]
            if not names or any(not name for name in names) or len(set(names)) != len(names):
                raise _invalid("Excel header must contain distinct non-empty field names")
            values = list(iterator)
        finally:
            workbook.close()
        fields = []
        for index, name in enumerate(names):
            column = [row[index] for row in values if row[index] is not None]
            if any(isinstance(value, (date, datetime)) for value in column):
                kind = "date"
            elif column and all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in column):
                kind = "int32" if all(float(value).is_integer() for value in column) else "f64"
            else:
                kind = "str"
            length = max([30] + [len(str(value).encode("gb18030")) for value in column])
            fields.append({"name": name, "type": kind, "length": length, "decimals": 0})
        rows = [
            [None if value is None else value.strftime("%Y-%m-%d") if isinstance(value, (date, datetime)) else str(value) for value in row]
            for row in values
        ]
        backup = backup_before_replace(output) if output.exists() else None
        write_wat(output, fields, rows)
    else:
        fields, rows = read_wat(source)
        workbook = Workbook()
        worksheet = workbook.active
        for index, field in enumerate(fields, 1):
            cell = worksheet.cell(1, index, field["name"])
            cell.data_type = "s"
        for row_index, row in enumerate(rows, 2):
            for column_index, (field, value) in enumerate(zip(fields, row), 1):
                if value is None:
                    worksheet.cell(row_index, column_index).number_format = "@"
                    continue
                kind = field["type"]
                try:
                    converted = value if kind in {"str", "date"} else int(value) if kind in {"uint8", "uint16", "int32"} else float(value)
                except (ValueError, OverflowError):
                    raise _invalid(f"Invalid {kind} value for field {field['name']}: {value}") from None
                cell = worksheet.cell(row_index, column_index, converted)
                if kind in {"str", "date"}:
                    cell.data_type = "s"
        temp_path = None
        try:
            with NamedTemporaryFile(dir=output.parent, prefix=f".{output.name}.", suffix=".tmp", delete=False) as stream:
                temp_path = Path(stream.name)
            workbook.save(temp_path)
            backup = backup_before_replace(output) if output.exists() else None
            os.replace(temp_path, output)
        finally:
            workbook.close()
            if temp_path and temp_path.exists():
                temp_path.unlink()
    return {
        "direction": direction, "source_path": str(source), "output_path": str(output),
        "sheet": sheet, "fields": int(len(fields)), "rows": int(len(rows)),
        "backup_path": str(backup) if backup is not None and backup.exists() else None,
    }


def project_clip(
    mpj_path: str | Path,
    clip_geometry: str | Sequence[Sequence[float]],
    output_dir: str | Path,
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    from .mpj_parser import parse_mpj
    from .native_writer import backup_before_replace

    mpj = parse_mpj(mpj_path)
    layers = mpj["layers"]
    try:
        if isinstance(clip_geometry, str):
            text = clip_geometry.lstrip()
            if text.upper().startswith(("POLYGON", "MULTIPOLYGON")):
                clip = shapely_wkt.loads(text)
            else:
                import ast
                import json

                try:
                    coordinates = json.loads(text)
                except json.JSONDecodeError:
                    coordinates = ast.literal_eval(text)
                if len(coordinates) < 3 or any(len(point) != 2 for point in coordinates):
                    raise ValueError("clip_geometry requires at least three [x, y] points")
                clip = Polygon(coordinates)
        else:
            coordinates = list(clip_geometry)
            if len(coordinates) < 3 or any(len(point) != 2 for point in coordinates):
                raise ValueError("clip_geometry requires at least three [x, y] points")
            clip = Polygon(coordinates)
        if (not isinstance(clip, (Polygon, MultiPolygon)) or not clip.is_valid
                or not math.isfinite(clip.area) or clip.area <= 0):
            raise ValueError("clip_geometry must be a valid polygon with positive area")
    except Exception as exc:
        raise _invalid(f"Invalid clip_geometry: {exc}") from None

    output_directory = Path(output_dir)
    if not output_directory.is_absolute():
        raise _invalid("output_dir must be an absolute path")
    output_directory = output_directory.resolve()
    roots = os.environ.get("MAPGIS_MCP_WORKSPACES", "")
    if roots:
        first_root = Path(roots.split(os.pathsep)[0]).resolve()
        try:
            contained = os.path.normcase(os.path.commonpath([first_root, output_directory])) == os.path.normcase(str(first_root))
        except ValueError:
            contained = False
        if not contained:
            raise _invalid("output_dir must be inside the first MAPGIS_MCP_WORKSPACES root")
    if output_directory.exists() and not output_directory.is_dir():
        raise _invalid("output_dir must be a directory")
    output_directory.mkdir(parents=True, exist_ok=True)
    sources = [Path(layer["resolved_path"]).resolve() for layer in layers if layer.get("resolved_path")]
    sources.append(Path(mpj_path).resolve())
    result = {
        "mpj_path": str(Path(mpj_path).resolve()), "output_dir": str(output_directory),
        "clip_area": float(clip.area), "total": len(layers),
        "succeeded": 0, "failed": 0, "skipped": 0, "empty": 0, "layers": [],
    }

    def line_parts(geometry):
        if geometry is None or geometry.is_empty:
            return []
        if isinstance(geometry, LineString):
            return [geometry] if geometry.length > 0 else []
        if geometry.geom_type in {"MultiLineString", "GeometryCollection"}:
            return [part for member in geometry.geoms for part in line_parts(member)]
        return []

    for layer in layers:
        resolved = layer.get("resolved_path")
        entry = {
            "name": Path(resolved or layer.get("path") or "").name,
            "type": layer.get("type", "unknown"), "status": "skipped",
            "output_path": None, "feature_count": 0, "error": None,
        }
        try:
            if layer.get("status") != "open" or resolved is None:
                entry["error"] = "layer not found"
            elif layer.get("type") not in {"line", "point", "region"}:
                entry["error"] = "unsupported layer type"
            else:
                shape_type, _, _, source_gdf = _open_layer(str(resolved))
                kind = _resolve_kind(shape_type, source_gdf)
                positions = []
                geometries = []
                for position, geometry in enumerate(source_gdf.geometry):
                    if geometry is None or geometry.is_empty:
                        continue
                    if kind == "point":
                        pieces = [geometry] if clip.contains(geometry) or clip.intersects(geometry) else []
                    else:
                        intersection = geometry.intersection(clip)
                        if kind == "polygon":
                            polygons = [part for part in _polygon_parts(intersection) if part.area > 0]
                            pieces = ([polygons[0] if len(polygons) == 1 else MultiPolygon(polygons)]
                                      if polygons else [])
                        else:
                            pieces = line_parts(intersection)
                    for piece in pieces:
                        positions.append(position)
                        geometries.append(piece)
                if not geometries:
                    entry["status"] = "empty"
                else:
                    output = output_directory / Path(resolved).name
                    if any(_same_path(output, source) for source in sources):
                        raise _invalid("Output must not replace a source layer or project")
                    if output.exists() and not overwrite:
                        raise MapGISError("ERR_OUTPUT_EXISTS", f"ERR_OUTPUT_EXISTS: {output}")
                    result_gdf = source_gdf.iloc[positions].copy().reset_index(drop=True)
                    result_gdf.geometry = geometries
                    if output.exists():
                        backup_before_replace(output)
                    _atomic_write_native(result_gdf, output, geometry_type=kind.upper())
                    entry.update(status="succeeded", output_path=str(output), feature_count=len(result_gdf))
        except Exception as exc:
            entry.update(status="failed", error=str(exc)[:300])
        result[entry["status"]] += 1
        result["layers"].append(entry)
    return result


def profile_render(
    profile_data: Sequence[Sequence[float]] | Sequence[dict] | str | Path,
    output_path: str | Path,
    *,
    format: str = "png",
    title: str = "",
    vertical_exaggeration: float = 1.0,
    overwrite: bool = False,
) -> dict[str, Any]:
    import json
    import tempfile

    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.font_manager import FontProperties
    import matplotlib

    from .chart_generator import ChartError, _cjk_font
    from .native_writer import backup_before_replace

    if format not in {"png", "svg"}:
        raise _invalid("format must be png or svg")
    if Path(output_path).suffix.lower() != "." + format:
        raise _invalid("output_path suffix must match format")
    source = None
    try:
        data = profile_data
        if isinstance(data, (str, Path)):
            source = Path(data).resolve()
            data = json.loads(source.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data["profile"]
        points = []
        for point in data:
            if isinstance(point, dict):
                distance, elevation = point["distance"], point["elevation"]
            else:
                distance, elevation = point
            pair = float(distance), float(elevation)
            if not all(math.isfinite(value) for value in pair):
                raise ValueError("profile points must be finite")
            points.append(pair)
        if not points:
            raise ValueError("profile_data requires at least one point")
        points.sort(key=lambda point: point[0])
        unique_points = {}
        for distance, elevation in points:
            unique_points.setdefault(distance, elevation)
        points = list(unique_points.items())
        vertical_exaggeration = float(vertical_exaggeration)
        if not math.isfinite(vertical_exaggeration) or vertical_exaggeration <= 0:
            raise ValueError("vertical_exaggeration must be finite and positive")
    except (ValueError, TypeError, KeyError, OSError) as exc:
        raise _invalid(f"Invalid profile_data or vertical_exaggeration: {exc}") from None
    output = _require_output(output_path, inputs=(), overwrite=overwrite, suffix="." + format)
    if source is not None and _same_path(output, source):
        raise _invalid("output_path must not replace the input JSON")
    try:
        font = _cjk_font()
    except ChartError as exc:
        if exc.code != "ERR_NO_CJK_FONT":
            raise
        if not title.isascii():
            raise MapGISError(
                "ERR_NO_CJK_FONT", "No CJK font available for the profile title",
                "Install a Chinese font (e.g. Microsoft YaHei) or pass an ASCII title.",
            ) from None
        font = None
    font_options = ({"fontfamily": font} if font else {
        "fontproperties": FontProperties(fname=str(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"))
    })
    figure = Figure(figsize=(10, 5), dpi=150)
    FigureCanvasAgg(figure)
    axis = figure.subplots()
    distances, elevations = zip(*points)
    if len(points) == 1:
        axis.scatter(distances, elevations, color="#405D50")
        axis.annotate("\u5355\u70b9\u5256\u9762" if font else "Single-point profile", points[0],
                      xytext=(0, 24), textcoords="offset points", **font_options)
    else:
        axis.plot(distances, elevations, color="#405D50", linewidth=1.8)
    axis.set_aspect(vertical_exaggeration, adjustable="datalim")
    axis.set_xlabel("\u8ddd\u79bb (m)" if font else "Distance (m)", **font_options)
    axis.set_ylabel("\u9ad8\u7a0b (m)" if font else "Elevation (m)", **font_options)
    axis.set_title(title, **font_options)
    axis.grid(True, alpha=0.3)
    key_points = dict.fromkeys([points[0], points[-1], min(points, key=lambda point: point[1]),
                               max(points, key=lambda point: point[1])])
    for distance, elevation in key_points:
        axis.annotate(f"({distance:g}, {elevation:g})", (distance, elevation),
                      xytext=(5, 7), textcoords="offset points", fontsize=8, **font_options)
    figure.tight_layout()
    image_size = [int(figure.get_figwidth() * figure.dpi), int(figure.get_figheight() * figure.dpi)]
    temp_path = None
    backup = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, prefix=f".{output.name}.", suffix=".tmp", delete=False) as stream:
            temp_path = Path(stream.name)
        figure.savefig(temp_path, format=format)
        if output.exists():
            backup = backup_before_replace(output)
        os.replace(temp_path, output)
    finally:
        figure.clear()
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()
    return {
        "output_path": str(output), "format": format, "point_count": len(points),
        "distance_range": [float(min(distances)), float(max(distances))],
        "elevation_range": [float(min(elevations)), float(max(elevations))],
        "vertical_exaggeration": vertical_exaggeration, "title": title,
        "image_size": image_size,
        "backup_path": str(backup) if backup is not None else None,
    }
