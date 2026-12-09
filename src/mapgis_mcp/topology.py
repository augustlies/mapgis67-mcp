from __future__ import annotations

import math
import os
import struct
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import geopandas as gpd
import pandas as pd
import shapely
from pymapgis import Reader, write
from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely.ops import polygonize_full, unary_union
from shapely.strtree import STRtree

from .active_records import active_mask
from .errors import MapGISError

TOPOLOGY_RULES: tuple[str, ...] = ("dangles", "self_intersections", "micro_short_lines", "overlapping_arcs")
WP_MAGIC = b"WMAP"
WP_SIGNATURE = b"`D23"


@dataclass(frozen=True)
class TopologyIssue:
    code: str
    ent_ids: list[int]
    coordinate: list[float] | None = None
    detail: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "ent_ids": self.ent_ids, "coordinate": self.coordinate, **self.detail}


@dataclass(frozen=True)
class TopologyCheckResult:
    checked_rules: list[str]
    errors: list[TopologyIssue]
    error_count: int
    truncated: bool

    def as_dict(self) -> dict[str, Any]:
        return {"errors": [e.as_dict() for e in self.errors], "checked_rules": self.checked_rules, "error_count": self.error_count, "truncated": self.truncated}


@dataclass(frozen=True)
class RegionBuildPreviewResult:
    regions_created: int
    polygons: list[dict[str, Any]]
    unclosed_residuals: list[TopologyIssue]
    total_area: float
    truncated: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "regions_created": self.regions_created,
            "polygons": self.polygons,
            "unclosed_residuals": [e.as_dict() for e in self.unclosed_residuals],
            "total_area": self.total_area,
            "truncated": self.truncated,
        }


def _xy(point: Any) -> list[float]:
    return [float(point.x), float(point.y)]


def _parts(geom: Any) -> list[LineString]:
    if isinstance(geom, LineString):
        return [geom]
    if isinstance(geom, MultiLineString):
        return list(geom.geoms)
    return []


def _intersection_points(line: LineString) -> list[Point]:
    coords = list(line.coords)
    segments = [LineString([coords[i], coords[i + 1]]) for i in range(len(coords) - 1)]
    found: list[Point] = []
    for i, a in enumerate(segments):
        for j in range(i + 2, len(segments)):
            if i == 0 and j == len(segments) - 1 and coords[0] == coords[-1]:
                continue
            inter = a.intersection(segments[j])
            if isinstance(inter, Point):
                found.append(inter)
            elif hasattr(inter, "geoms"):
                found.extend(g for g in inter.geoms if isinstance(g, Point))
    return sorted(found, key=lambda p: (p.x, p.y))


def check_topology(source: gpd.GeoDataFrame | str | Path, rules: Sequence[str] | None = None, tolerance: float = 1e-6, micro_short_length: float = 0.0, max_errors: int = 1000) -> TopologyCheckResult:
    if max_errors <= 0:
        raise ValueError("max_errors must be positive")
    if rules is None:
        active = list(TOPOLOGY_RULES)
    else:
        unknown = set(rules) - set(TOPOLOGY_RULES)
        if unknown:
            raise ValueError(f"Unknown topology rules: {sorted(unknown)}")
        if not rules:
            raise ValueError("rules must not be empty")
        active = [r for r in TOPOLOGY_RULES if r in rules]
    if isinstance(source, (str, Path)):
        try:
            with Reader(str(source)) as reader:
                gdf = reader.geodataframe.copy()
            mask, _evidence = active_mask(source)
            if mask is not None and len(mask) == len(gdf) and not all(mask):
                gdf = gdf[mask].reset_index(drop=True)
        except MapGISError:
            raise
        except Exception as exc:
            raise ValueError(f"Failed to read {source}: {exc}") from exc
    else:
        gdf = source
    if isinstance(gdf, gpd.GeoDataFrame) and gdf.geometry.name not in gdf.columns:
        raise ValueError("GeoDataFrame has no active geometry column")
    features: list[tuple[int, LineString]] = []
    for pos, (idx, row) in enumerate(gdf.iterrows()):
        value = row.get("ID")
        ent_id = int(value) if isinstance(value, (int,)) and value >= 0 else (int(idx) if isinstance(idx, int) and idx >= 0 else pos)
        features.extend((ent_id, part) for part in _parts(row.geometry) if not part.is_empty)
    issues: list[TopologyIssue] = []
    if "dangles" in active:
        tree = STRtree([line for _, line in features]) if features else None
        for i, (eid, line) in enumerate(features):
            if len(line.coords) >= 4 and line.coords[0] == line.coords[-1]:
                continue
            for endpoint in (Point(line.coords[0]), Point(line.coords[-1])):
                query_geom = endpoint if tolerance <= 0 else endpoint.buffer(tolerance)
                candidates = tree.query(query_geom) if tree else []
                connected = False
                for candidate in candidates:
                    if isinstance(candidate, int) or getattr(candidate, "dtype", None) is not None:
                        j = int(candidate)
                        other = features[j][1]
                    else:
                        other = candidate
                        j = next((k for k, (_, geom) in enumerate(features) if geom is other), -1)
                    if j != i and other.distance(endpoint) <= tolerance:
                        connected = True
                        break
                if not connected:
                    issues.append(TopologyIssue("dangles", [eid], _xy(endpoint)))
    if "self_intersections" in active:
        for eid, line in features:
            points = _intersection_points(line)
            if points:
                issues.append(TopologyIssue("self_intersections", [eid], _xy(points[0])))
    if "micro_short_lines" in active and micro_short_length > 0:
        for eid, line in features:
            if line.length < micro_short_length:
                issues.append(TopologyIssue("micro_short_lines", [eid], _xy(Point(line.coords[0])), {"length": round(line.length, 6)}))
    if "overlapping_arcs" in active:
        geoms = [line for _, line in features]
        tree = STRtree(geoms) if geoms else None
        seen: set[tuple[int, int]] = set()
        if tree:
            for i, line in enumerate(geoms):
                for j0 in tree.query(line):
                    j = int(j0)
                    if i >= j or features[i][0] == features[j][0]:
                        continue
                    pair = (i, j)
                    if pair in seen:
                        continue
                    seen.add(pair)
                    inter = line.intersection(geoms[j])
                    if inter.geom_type in ("LineString", "MultiLineString") and (inter.length > 0 if tolerance <= 0 else inter.length >= tolerance):
                        first = inter if inter.geom_type == "LineString" else min(inter.geoms, key=lambda g: (g.coords[0][0], g.coords[0][1]))
                        ids = sorted((features[i][0], features[j][0]))
                        issues.append(TopologyIssue("overlapping_arcs", ids, [float(first.coords[0][0]), float(first.coords[0][1])], {"overlap_length": round(inter.length, 6)}))
    order = {name: i for i, name in enumerate(TOPOLOGY_RULES)}
    issues.sort(key=lambda e: (order[e.code], e.ent_ids, e.coordinate or []))
    count = len(issues)
    return TopologyCheckResult(active, issues[:max_errors], count, count > max_errors)


def build_regions_preview(
    source: gpd.GeoDataFrame | str | Path,
    *,
    auto_clip: bool = True,
    min_line_length: float = 0.0,
    tolerance: float = 1e-6,
    max_residuals: int = 1000,
) -> RegionBuildPreviewResult:
    if max_residuals <= 0:
        raise ValueError("max_residuals must be positive")
    if min_line_length < 0:
        raise ValueError("min_line_length must be non-negative")
    if isinstance(source, (str, Path)):
        try:
            with Reader(str(source)) as reader:
                gdf = reader.geodataframe.copy()
            mask, _evidence = active_mask(source)
            if mask is not None and len(mask) == len(gdf) and not all(mask):
                gdf = gdf[mask].reset_index(drop=True)
        except MapGISError:
            raise
        except Exception as exc:
            raise ValueError(f"Failed to read {source}: {exc}") from exc
    else:
        gdf = source
    if isinstance(gdf, gpd.GeoDataFrame) and (gdf._geometry_column_name is None or gdf._geometry_column_name not in gdf.columns):
        raise ValueError("GeoDataFrame has no active geometry column")
    filtered: list[tuple[int, LineString]] = []
    for pos, (idx, row) in enumerate(gdf.iterrows()):
        value = row.get("ID")
        ent_id = int(value) if isinstance(value, (int,)) and value >= 0 else (int(idx) if isinstance(idx, int) and idx >= 0 else pos)
        filtered.extend((ent_id, part) for part in _parts(row.geometry) if not part.is_empty and part.length >= min_line_length)
    if not filtered:
        return RegionBuildPreviewResult(0, [], [], 0.0, False)
    if auto_clip:
        noded = unary_union([line for _, line in filtered])
        input_lines = _parts(noded)
        if not input_lines and hasattr(noded, "geoms"):
            input_lines = [part for geom in noded.geoms for part in _parts(geom)]
    else:
        input_lines = [line for _, line in filtered]
    polygons_gc, cuts_gc, dangles_gc, invalids_gc = polygonize_full(input_lines)
    valid_polys = sorted((p for p in getattr(polygons_gc, "geoms", ()) if isinstance(p, Polygon) and p.area > 0), key=lambda p: (-p.area, p.bounds))
    previews = [{"area": round(float(poly.area), 6), "centroid": [float(poly.centroid.x), float(poly.centroid.y)], "bounds": [float(v) for v in poly.bounds]} for poly in valid_polys]
    tree = STRtree([line for _, line in filtered])
    residuals: list[TopologyIssue] = []
    for kind, collection in (("dangles", dangles_gc), ("cuts", cuts_gc), ("invalids", invalids_gc)):
        for geom in getattr(collection, "geoms", ()):
            for seg in _parts(geom):
                matched: set[int] = set()
                query = seg.buffer(max(tolerance, 1e-9))
                for candidate in tree.query(query):
                    j = int(candidate) if isinstance(candidate, int) or getattr(candidate, "dtype", None) is not None else next((k for k, (_, line) in enumerate(filtered) if line is candidate), -1)
                    if j >= 0 and (seg.intersects(filtered[j][1]) or seg.distance(filtered[j][1]) <= max(tolerance, 1e-9)):
                        matched.add(filtered[j][0])
                residuals.append(TopologyIssue(kind, sorted(matched), _xy(Point(seg.coords[0])), {"length": round(float(seg.length), 6)}))
    residuals.sort(key=lambda e: (e.code, e.ent_ids, e.coordinate or []))
    return RegionBuildPreviewResult(len(valid_polys), previews, residuals[:max_residuals], round(sum(p.area for p in valid_polys), 6), len(residuals) > max_residuals)


def _iter_line_parts(geometry: Any) -> list[LineString]:
    if geometry is None or getattr(geometry, "is_empty", True):
        return []
    kind = getattr(geometry, "geom_type", "")
    if kind in ("LineString", "LinearRing"):
        return [LineString(list(geometry.coords))]
    if kind in ("MultiLineString", "GeometryCollection"):
        return [part for sub in getattr(geometry, "geoms", ()) for part in _iter_line_parts(sub)]
    return []


def _repair_line_parts(line: LineString) -> list[LineString]:
    if line.is_empty:
        return []
    if line.is_simple:
        return [line]
    try:
        repaired = _iter_line_parts(shapely.make_valid(line))
    except Exception:
        repaired = []
    simple = [part for part in repaired if part.is_simple]
    if simple:
        return simple
    if repaired:
        return repaired
    try:
        return _iter_line_parts(line.buffer(0))
    except Exception:
        return []


def _wp_header_ok(path: Path) -> tuple[bool, str]:
    try:
        with Path(path).open("rb") as stream:
            header = stream.read(20)
    except OSError:
        return False, ""
    ok = (
        len(header) >= 20
        and header[:4] == WP_MAGIC
        and header[4:8] == WP_SIGNATURE
        and struct.unpack_from("<I", header, 8)[0] == 2
        and struct.unpack_from("<I", header, 12)[0] == 657
        and struct.unpack_from("<I", header, 16)[0] == 16
    )
    return ok, header[:16].hex()


def _attribute_value(value: Any) -> Any:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    item = getattr(value, "item", None)
    if callable(item):
        try:
            value = item()
        except (TypeError, ValueError):
            pass
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def _gb18030_encodable(text: str) -> bool:
    try:
        text.encode("gb18030", errors="strict")
        return True
    except UnicodeEncodeError:
        return False


def _values_match(expected: Any, actual: Any) -> bool:
    if expected is None or actual is None:
        return expected is None and actual is None
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return abs(float(expected) - float(actual)) <= 1e-6
    return str(expected) == str(actual)


def _region_result(reason: str | None = None, **extra: Any) -> dict[str, Any]:
    result: dict[str, Any] = {
        "status": "failed",
        "region_count": 0,
        "residual_line_count": 0,
        "output_wp_path": None,
        "output_size": 0,
        "header_ok": False,
        "attr_attached": False,
        "unclosed_residuals": [],
        "reason": reason,
    }
    result.update(extra)
    return result


def _residual_issues(source_parts: list[tuple[int, int, LineString]], collections: Sequence[Any], tolerance: float) -> list[dict[str, Any]]:
    tree = STRtree([geom for _, _, geom in source_parts]) if source_parts else None
    issues: list[dict[str, Any]] = []
    gap = max(tolerance, 1e-9)
    for kind, collection in collections:
        for geom in getattr(collection, "geoms", ()):
            for segment in _iter_line_parts(geom):
                matched: set[int] = set()
                for candidate in tree.query(segment.buffer(gap)) if tree else ():
                    index = int(candidate)
                    if segment.intersects(source_parts[index][2]) or segment.distance(source_parts[index][2]) <= gap:
                        matched.add(source_parts[index][0])
                issues.append({
                    "code": kind,
                    "ent_ids": sorted(matched),
                    "coordinate": [float(segment.coords[0][0]), float(segment.coords[0][1])],
                    "length": round(float(segment.length), 6),
                })
    return issues


def build_regions(
    input_wl_path: str | Path,
    output_wp_path: str | Path,
    *,
    tolerance: float = 1e-6,
    auto_clip: bool = True,
    min_line_length: float = 0.0,
    attr_fields: Sequence[str] | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """把 .wl 的闭合线聚合成区，写出真实 .wp。

    ``.wp`` 输入按每个面的外环与内环还原线集合同样可造区，用于既有区文件的
    落盘回环。返回状态为 ``success`` / ``failed`` / ``unsupported``。
    """
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be a finite non-negative number")
    if min_line_length < 0:
        raise ValueError("min_line_length must be non-negative")
    input_path = Path(input_wl_path)
    output_path = Path(output_wp_path)
    fields = tuple(str(name) for name in (attr_fields or ()))

    suffix = input_path.suffix.lower()
    if suffix not in {".wl", ".wp"}:
        return _region_result("ERR_UNSUPPORTED_INPUT", status="unsupported")
    try:
        with Reader(str(input_path)) as reader:
            source = reader.geodataframe.copy()
        mask, _evidence = active_mask(input_path)
        if mask is not None and len(mask) == len(source):
            source = source[mask].reset_index(drop=True)
        elif mask is not None:
            raise MapGISError(
                "ERR_INCONSISTENT_ACTIVE_FLAGS",
                f"{input_path.name}: active mask has {len(mask)} records but pymapgis read {len(source)} features",
            )
    except MapGISError:
        raise
    except Exception as exc:
        raise ValueError(f"Failed to read {input_path}: {exc}") from exc
    if len(source) == 0:
        return _region_result("ERR_EMPTY_INPUT")

    filtered: list[tuple[int, int, LineString]] = []
    for position, (index, row) in enumerate(source.iterrows()):
        value = row.get("ID")
        ent_id = int(value) if isinstance(value, (int,)) and value >= 0 else (int(index) if isinstance(index, int) and index >= 0 else position)
        geometry = row.geometry
        if suffix == ".wp":
            polygons = [geometry] if isinstance(geometry, Polygon) else list(getattr(geometry, "geoms", ()))
            rings = [LineString(list(polygon.exterior.coords)) for polygon in polygons if isinstance(polygon, Polygon)]
            rings.extend(LineString(list(ring.coords)) for polygon in polygons if isinstance(polygon, Polygon) for ring in polygon.interiors)
        else:
            rings = _iter_line_parts(geometry)
        filtered.extend((ent_id, position, part) for part in rings if not part.is_empty and part.length >= min_line_length)
    if not filtered:
        return _region_result("ERR_NO_GEOMETRY")

    repaired: list[tuple[int, int, LineString]] = []
    for ent_id, position, part in filtered:
        repaired.extend((ent_id, position, fixed) for fixed in _repair_line_parts(part))
    if not repaired:
        return _region_result("ERR_NO_GEOMETRY")

    if auto_clip:
        try:
            noded = unary_union([geom for _, _, geom in repaired])
        except Exception:
            noded = None
        input_lines = _iter_line_parts(noded) if noded is not None else []
        if not input_lines:
            input_lines = [geom for _, _, geom in repaired]
    else:
        input_lines = [geom for _, _, geom in repaired]

    polygons_gc, cuts_gc, dangles_gc, invalids_gc = polygonize_full(input_lines)
    polygons = sorted(
        (polygon for polygon in getattr(polygons_gc, "geoms", ()) if isinstance(polygon, Polygon) and not polygon.is_empty and polygon.area > 0),
        key=lambda polygon: (-polygon.area, polygon.bounds),
    )
    residuals = _residual_issues(repaired, (("dangles", dangles_gc), ("cuts", cuts_gc), ("invalids", invalids_gc)), tolerance)
    if not polygons:
        return _region_result("ERR_NO_REGIONS", unclosed_residuals=residuals, residual_line_count=len(repaired))

    boundary_tree = STRtree([polygon.boundary for polygon in polygons])
    gap = max(tolerance, 1e-9)
    residual_line_count = 0
    for _ent_id, _row, part in repaired:
        covered = False
        for candidate in boundary_tree.query(part):
            boundary = polygons[int(candidate)].boundary
            if boundary.covers(part) or boundary.buffer(gap).covers(part):
                covered = True
                break
        if not covered:
            residual_line_count += 1

    available = [str(column) for column in source.columns if column != source.geometry.name]
    unknown = [name for name in fields if name not in available]
    if unknown:
        return _region_result("ERR_UNKNOWN_FIELD", unclosed_residuals=residuals)

    source_geometries = [geom for _, _, geom in repaired]
    source_tree = STRtree(source_geometries)
    records: list[dict[str, Any]] = []
    for polygon in polygons:
        record: dict[str, Any] = {}
        probe = polygon.buffer(gap)
        row_position = None
        for candidate in source_tree.query(probe):
            index = int(candidate)
            if polygon.covers(source_geometries[index]) or probe.covers(source_geometries[index]):
                row_position = repaired[index][1]
                break
        if row_position is not None:
            row = source.iloc[row_position]
            for name in fields:
                record[name] = _attribute_value(row[name])
        record["geometry"] = polygon
        records.append(record)

    for record in records:
        for name in fields:
            value = record.get(name)
            if isinstance(value, str) and not _gb18030_encodable(value):
                return _region_result("ERR_GB18030", unclosed_residuals=residuals)
            if isinstance(value, str) and not _gb18030_encodable(name):
                return _region_result("ERR_GB18030", unclosed_residuals=residuals)

    if output_path.suffix.lower() != ".wp":
        return _region_result("ERR_OUTPUT_EXTENSION", unclosed_residuals=residuals)
    input_real = input_path.resolve()
    output_real = output_path.resolve()
    if output_real == input_real or (output_real.parent == input_real.parent and output_real.stem.casefold() == input_real.stem.casefold()):
        return _region_result("ERR_OUTPUT_OVERWRITES_INPUT", unclosed_residuals=residuals)
    if output_real.exists() and not overwrite:
        return _region_result("ERR_OUTPUT_EXISTS", unclosed_residuals=residuals)
    if not output_real.parent.is_dir():
        return _region_result("ERR_OUTPUT_DIR_MISSING", unclosed_residuals=residuals)

    frame = gpd.GeoDataFrame(records, geometry="geometry", crs=source.crs)
    staging = output_real.parent / f".{output_real.name}.{uuid.uuid4().hex}.tmp.wp"
    try:
        try:
            write(frame, staging, make_valid=True, snap_tolerance=tolerance, on_empty="error", geometry_type="POLYGON", preserve_utm=True)
        except Exception as exc:
            return _region_result(f"ERR_WRITE:{exc}", unclosed_residuals=residuals)
        header_ok, _header_hex = _wp_header_ok(staging)
        if not header_ok:
            return _region_result("ERR_HEADER_MISMATCH", unclosed_residuals=residuals)
        try:
            with Reader(str(staging)) as reader:
                readback = reader.geodataframe.copy()
        except Exception as exc:
            return _region_result(f"ERR_READBACK:{exc}", unclosed_residuals=residuals)
        if len(readback) != len(records) or len(readback) == 0:
            return _region_result("ERR_READBACK_COUNT", unclosed_residuals=residuals)
        if not bool(readback.geometry.is_valid.all()):
            return _region_result("ERR_READBACK_INVALID", unclosed_residuals=residuals)
        attr_attached = False
        if fields:
            missing = [name for name in fields if name not in readback.columns]
            if missing:
                return _region_result("ERR_ATTRIBUTE_MISSING", unclosed_residuals=residuals)
            attr_attached = any(bool(readback[name].notna().any()) for name in fields)
            for record, (_index, row) in zip(records, readback.iterrows()):
                for name in fields:
                    if not _values_match(record.get(name), _attribute_value(row[name])):
                        return _region_result("ERR_ATTRIBUTE_MISMATCH", unclosed_residuals=residuals)
        os.replace(staging, output_real)
    finally:
        try:
            staging.unlink()
        except OSError:
            pass

    final_header_ok, _final_hex = _wp_header_ok(output_real)
    return {
        "status": "success",
        "region_count": len(records),
        "residual_line_count": residual_line_count,
        "output_wp_path": str(output_real),
        "output_size": output_real.stat().st_size,
        "header_ok": final_header_ok,
        "attr_attached": attr_attached,
        "unclosed_residuals": residuals,
        "reason": None,
    }
