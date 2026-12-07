"""沿剖面线采样等高线属性高程。

交点高程来自等高线属性值、同线等高、不做 Z 内插；输入顶点的 Z 坐标不会参与计算。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import numpy as np
from shapely.geometry import Point
from shapely.strtree import STRtree

if TYPE_CHECKING:
    from shapely.geometry import LineString


_DISTANCE_TOLERANCE = 1e-9


def _tree_index(value: Any) -> int:
    if isinstance(value, (int, np.integer)):
        return int(value)
    return int(value)


def _intersection_points(geometry: Any) -> list[Point]:
    if geometry.is_empty:
        return []
    kind = geometry.geom_type
    if kind == "Point":
        return [geometry]
    if kind in {"LineString", "LinearRing"}:
        coordinates = list(geometry.coords)
        return [Point(coordinates[0]), Point(coordinates[-1])] if coordinates else []
    if hasattr(geometry, "geoms"):
        points: list[Point] = []
        for part in geometry.geoms:
            points.extend(_intersection_points(part))
        return points
    return []


def _clean_anchors(anchors: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not anchors:
        return []
    ordered = sorted((float(distance), float(elevation)) for distance, elevation in anchors)
    cleaned: list[tuple[float, float]] = []
    group_distances = [ordered[0][0]]
    group_elevations = [ordered[0][1]]
    for distance, elevation in ordered[1:]:
        if distance - group_distances[-1] < _DISTANCE_TOLERANCE:
            group_distances.append(distance)
            group_elevations.append(elevation)
        else:
            cleaned.append((float(np.mean(group_distances)), float(np.mean(group_elevations))))
            group_distances = [distance]
            group_elevations = [elevation]
    cleaned.append((float(np.mean(group_distances)), float(np.mean(group_elevations))))
    return cleaned


def _pchip_derivatives(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    if len(x) == 2:
        slope = (y[1] - y[0]) / (x[1] - x[0])
        return np.array([slope, slope], dtype=float)
    h = np.diff(x)
    delta = np.diff(y) / h
    derivatives = np.zeros_like(y, dtype=float)
    for index in range(1, len(y) - 1):
        if delta[index - 1] * delta[index] > 0:
            derivatives[index] = 3.0 * (h[index - 1] + h[index]) / (
                (2.0 * h[index] + h[index - 1]) / delta[index - 1]
                + (h[index] + 2.0 * h[index - 1]) / delta[index]
            )
    first = ((2.0 * h[0] + h[1]) * delta[0] - h[0] * delta[1]) / (h[0] + h[1])
    if np.sign(first) != np.sign(delta[0]):
        first = 0.0
    elif np.sign(delta[0]) != np.sign(delta[1]) and abs(first) > 3.0 * abs(delta[0]):
        first = 3.0 * delta[0]
    derivatives[0] = first
    last = ((2.0 * h[-1] + h[-2]) * delta[-1] - h[-1] * delta[-2]) / (h[-1] + h[-2])
    if np.sign(last) != np.sign(delta[-1]):
        last = 0.0
    elif np.sign(delta[-1]) != np.sign(delta[-2]) and abs(last) > 3.0 * abs(delta[-1]):
        last = 3.0 * delta[-1]
    derivatives[-1] = last
    return derivatives


def _pchip_interpolate(x: np.ndarray, y: np.ndarray, samples: np.ndarray) -> np.ndarray:
    if np.all(y == y[0]):
        return np.full(samples.shape, y[0], dtype=float)
    derivatives = _pchip_derivatives(x, y)
    indices = np.clip(np.searchsorted(x, samples, side="right") - 1, 0, len(x) - 2)
    h = x[indices + 1] - x[indices]
    t = (samples - x[indices]) / h
    h00 = 2.0 * t**3 - 3.0 * t**2 + 1.0
    h10 = t**3 - 2.0 * t**2 + t
    h01 = -2.0 * t**3 + 3.0 * t**2
    h11 = t**3 - t**2
    return h00 * y[indices] + h10 * h * derivatives[indices] + h01 * y[indices + 1] + h11 * h * derivatives[indices + 1]


def _cubic_interpolate(x: np.ndarray, y: np.ndarray, samples: np.ndarray) -> np.ndarray:
    intervals = np.diff(x)
    rhs = 6.0 * ((y[2:] - y[1:-1]) / intervals[1:] - (y[1:-1] - y[:-2]) / intervals[:-1])
    matrix = np.zeros((len(x), len(x)), dtype=float)
    vector = np.zeros(len(x), dtype=float)
    matrix[0, 0] = matrix[-1, -1] = 1.0
    for index in range(1, len(x) - 1):
        matrix[index, index - 1] = intervals[index - 1]
        matrix[index, index] = 2.0 * (intervals[index - 1] + intervals[index])
        matrix[index, index + 1] = intervals[index]
        vector[index] = rhs[index - 1]
    second_derivatives = np.linalg.solve(matrix, vector)
    indices = np.clip(np.searchsorted(x, samples, side="right") - 1, 0, len(x) - 2)
    h = x[indices + 1] - x[indices]
    left_weight = (x[indices + 1] - samples) / h
    right_weight = (samples - x[indices]) / h
    return left_weight * y[indices] + right_weight * y[indices + 1] + (
        (left_weight**3 - left_weight) * second_derivatives[indices]
        + (right_weight**3 - right_weight) * second_derivatives[indices + 1]
    ) * h**2 / 6.0


def sample_profile(
    contours,
    profile_line: LineString,
    elev_field: str = "高程",
    method: str = "pchip",
    sample_count: int | None = None,
) -> list[tuple[float, float]]:
    """沿剖面累计里程采样由等高线属性值定义的高程。"""
    del elev_field
    if method not in {"pchip", "linear", "cubic"}:
        raise ValueError(f"unsupported interpolation method: {method!r}")
    if sample_count is not None and (
        not isinstance(sample_count, (int, np.integer))
        or isinstance(sample_count, bool)
        or sample_count < 2
    ):
        raise ValueError("sample_count must be an integer >= 2")
    if not contours or profile_line.is_empty or profile_line.length == 0:
        return []
    geometries: list[LineString] = []
    elevations: list[float] = []
    for contour, elevation in contours:
        if contour is not None and not contour.is_empty:
            geometries.append(contour)
            elevations.append(float(elevation))
    if not geometries:
        return []
    tree = STRtree(geometries)
    anchors: list[tuple[float, float]] = []
    for candidate in tree.query(profile_line):
        index = _tree_index(candidate)
        for point in _intersection_points(geometries[index].intersection(profile_line)):
            anchors.append((profile_line.project(point), elevations[index]))
    anchors = _clean_anchors(anchors)
    if not anchors:
        return []
    if len(anchors) == 1:
        return anchors
    profile_length = float(profile_line.length)
    if anchors[0][0] > 0.0:
        index = _tree_index(tree.nearest(Point(profile_line.coords[0])))
        anchors.append((0.0, elevations[index]))
    if anchors[-1][0] < profile_length:
        index = _tree_index(tree.nearest(Point(profile_line.coords[-1])))
        anchors.append((profile_length, elevations[index]))
    anchors = _clean_anchors(anchors)
    if len(anchors) == 1:
        return anchors
    x = np.asarray([distance for distance, _ in anchors], dtype=float)
    y = np.asarray([elevation for _, elevation in anchors], dtype=float)
    count = int(sample_count) if sample_count is not None else max(4 * len(anchors), 128)
    samples = np.linspace(0.0, profile_length, count)
    if method == "linear":
        values = np.interp(samples, x, y)
    elif method == "pchip":
        values = _pchip_interpolate(x, y, samples)
    else:
        values = _cubic_interpolate(x, y, samples)
    return [(float(distance), float(elevation)) for distance, elevation in zip(samples, values)]