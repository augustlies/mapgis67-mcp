"""Assign elevations using MapGIS native reference-line normal intersections.

The reference line is perpendicular to the contour direction and acts as a ray
through the entire contour group. Its crossing order determines elevation order.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from shapely.geometry import LineString, Point
    from shapely.geometry.base import BaseGeometry


def _intersection_points(geometry: BaseGeometry) -> Iterator[Point]:
    if geometry.is_empty:
        return
    if geometry.geom_type == "Point":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for component in geometry.geoms:
            yield from _intersection_points(component)
    else:
        yield from _intersection_points(geometry.boundary)


def assign_elevations_by_reference_line(
    lines: Sequence[LineString],
    start_elev: float,
    interval: float,
    ref_line: LineString | None = None,
) -> list[float]:
    elevations = [float(start_elev + index * interval) for index in range(len(lines))]
    if len(lines) == 0 or ref_line is None or ref_line.is_empty or ref_line.length == 0:
        return elevations

    hits = []
    misses = []
    for index, line in enumerate(lines):
        points = () if line.is_empty else _intersection_points(line.intersection(ref_line))
        positions = [ref_line.project(point) for point in points]
        if positions:
            hits.append((min(positions), index))
        else:
            misses.append(index)
    if not hits:
        return elevations

    hits.sort()
    positions = [position for position, index in hits]
    for rank, (position, index) in enumerate(hits):
        elevations[index] = float(start_elev + rank * interval)

    for index in misses:
        line = lines[index]
        position = 0.0 if line.is_empty else ref_line.project(line.representative_point())
        left = bisect_left(positions, position) - 1
        right = bisect_right(positions, position)
        if left >= 0 and right < len(hits):
            elevations[index] = (elevations[hits[left][1]] + elevations[hits[right][1]]) / 2
        elif left >= 0:
            elevations[index] = float(elevations[hits[left][1]] + interval)
        elif right < len(hits):
            elevations[index] = float(elevations[hits[right][1]] - interval)
        else:
            elevations[index] = elevations[hits[0][1]]
    return elevations
