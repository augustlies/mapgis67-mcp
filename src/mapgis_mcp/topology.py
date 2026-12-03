from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import geopandas as gpd
from pymapgis import Reader
from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely.ops import polygonize_full, unary_union
from shapely.strtree import STRtree

TOPOLOGY_RULES: tuple[str, ...] = ("dangles", "self_intersections", "micro_short_lines", "overlapping_arcs")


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
