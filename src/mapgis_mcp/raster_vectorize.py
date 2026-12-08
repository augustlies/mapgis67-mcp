"""扫描图按调用方颜色规则矢量化；纯 numpy 算法，源图只读。"""
from __future__ import annotations

import hashlib
import math
import os
import re
from numbers import Integral
from pathlib import Path
from typing import Any, Sequence

import geopandas as gpd
import numpy as np
from PIL import Image, UnidentifiedImageError
from shapely.geometry import LineString, Polygon

from .analysis import _atomic_write_native
from .errors import MapGISError
from .native_writer import backup_before_replace

# Clockwise Moore neighbourhood, starting west (image coordinates).
_NEIGHBOURS = ((-1, 0), (-1, -1), (0, -1), (1, -1),
               (1, 0), (1, 1), (0, 1), (-1, 1))

LAYER_PRESETS: dict[str, dict] = {
    "water": {"output_type": "line", "hue_min": 190.0, "hue_max": 250.0, "sat_min": 0.40,
              "val_min": 0.15, "simplify": 1.2, "min_length_px": 8, "close": 1, "gap": 25.0,
              "solid_regions": True, "solid_min_area": 300, "drop_text": False},
    "boundary": {"output_type": "line", "hue_min": 0.0, "hue_max": 360.0, "sat_min": 0.0,
                 "sat_max": 0.35, "val_min": 0.0, "val_max": 0.65,
                 "simplify": 1.2, "min_length_px": 8, "close": 1, "gap": 25.0,
                 "drop_text": True, "max_angle": 60.0},
    "contour": {"output_type": "line", "hue_min": 10.0, "hue_max": 50.0, "sat_min": 0.30,
                "val_min": 0.35, "val_max": 0.95,
                "exclude": [{"hue_min": 350.0, "hue_max": 10.0, "sat_min": 0.55, "val_min": 0.25}],
                "simplify": 1.2, "min_length_px": 12, "close": 1, "gap": 28.0,
                "drop_text": True, "max_angle": 60.0},
}


def _invalid(message: str) -> MapGISError:
    return MapGISError("ERR_INVALID_ARGUMENT", message)


def _number(value: Any, name: str, low: float, high: float = math.inf) -> float:
    if isinstance(value, (bool, str, bytes)):
        raise _invalid(f"{name} must be a finite number in [{low}, {high}]")
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        raise _invalid(f"Invalid {name}") from None
    if not math.isfinite(result) or not low <= result <= high:
        raise _invalid(f"{name} must be a finite number in [{low}, {high}]")
    return result


def _colour_rule(rule: Any) -> dict:
    if not isinstance(rule, dict):
        raise _invalid("Colour rule must be a dict")
    result = {}
    for axis, upper in (("hue", 360), ("sat", 1), ("val", 1)):
        lo = _number(rule.get(axis + "_min", 0), axis + "_min", 0, upper)
        hi = _number(rule.get(axis + "_max", upper), axis + "_max", 0, upper)
        if (axis == "hue" and lo == hi) or (axis != "hue" and lo > hi):
            raise _invalid(f"Invalid {axis} interval")
        result[axis + "_min"], result[axis + "_max"] = lo, hi
    rgb = rule.get("rgb_max")
    if rgb is not None:
        if not isinstance(rgb, (list, tuple)) or len(rgb) != 3:
            raise _invalid("rgb_max must contain three channel limits")
        rgb = [_number(v, "rgb_max", 0, 255) for v in rgb]
    result["rgb_max"] = rgb
    return result


def _validate_layers(layers: Any) -> list[dict]:
    if isinstance(layers, (str, bytes)) or not isinstance(layers, Sequence) or not layers:
        raise _invalid("layers must be a non-empty sequence")
    result, names = [], set()
    for layer in layers:
        if not isinstance(layer, dict):
            raise _invalid("Each layer must be a dict")
        preset = layer.get("preset")
        if preset is not None and (not isinstance(preset, str) or preset not in LAYER_PRESETS):
            raise _invalid(f"Unknown layer preset: {preset}")
        merged = {**(LAYER_PRESETS.get(preset, {})), **layer}
        rule = _colour_rule(merged)
        name = merged.get("name", preset)
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_\u4e00-\u9fff-]+", name):
            raise _invalid("Invalid layer name")
        if name.casefold() in names:
            raise _invalid("Layer names must be unique (case insensitive)")
        names.add(name.casefold())
        kind = merged.get("output_type")
        if kind not in ("line", "region"):
            raise _invalid("output_type must be line or region")
        close = merged.get("close", 1)
        if isinstance(close, bool) or not isinstance(close, Integral) or not 0 <= close <= 3:
            raise _invalid("close must be an integer from 0 to 3")
        exclude = merged.get("exclude", [])
        if not isinstance(exclude, (list, tuple)):
            raise _invalid("exclude must be a list of colour rules")
        rule.update(name=name, output_type=kind, close=int(close), preset=preset,
                    exclude=[_colour_rule(item) for item in exclude])
        for key, default in (("simplify", 1.5), ("min_length_px", 8), ("min_area_px", 20)):
            rule[key] = _number(merged.get(key, default), key, 0)
        for key, default in (("drop_text", False), ("keep_long_thin", True), ("solid_regions", False)):
            if not isinstance(merged.get(key, default), bool):
                raise _invalid(f"{key} must be boolean")
            rule[key] = merged.get(key, default)
        for key, default in (("text_max_wh", 40), ("text_skeleton_len", 60),
                             ("long_thin_aspect", 2.5), ("long_thin_skeleton", 120),
                             ("isolated_px", 6), ("solid_min_area", 300)):
            rule[key] = _number(merged.get(key, default), key, 0)
        for key, default in (("text_min_fill", .25), ("solid_fill_ratio", .45)):
            rule[key] = _number(merged.get(key, default), key, 0, 1)
        rule["gap"] = _number(merged.get("gap", 0), "gap", 0)
        rule["_gap_explicit"] = "gap" in layer
        rule["max_angle"] = _number(merged.get("max_angle", 60), "max_angle", 0, 180)
        result.append(rule)
    return result


def _transform_spec(spec: Any) -> np.ndarray | None:
    if spec is None:
        return None
    if not isinstance(spec, dict):
        raise _invalid("pixel_to_map must be a dict")
    if "matrix" in spec and "origin" not in spec and "scale" not in spec:
        values = spec["matrix"]
        if not isinstance(values, (list, tuple)) or len(values) != 6:
            raise _invalid("matrix must contain six numbers")
        return np.array([_number(v, "matrix", -math.inf) for v in values]).reshape(2, 3)
    if "matrix" not in spec and "origin" in spec and "scale" in spec:
        origin = spec["origin"]
        if not isinstance(origin, (list, tuple)) or len(origin) != 2:
            raise _invalid("origin must contain two numbers")
        x, y = [_number(v, "origin", -math.inf) for v in origin]
        s = _number(spec["scale"], "scale", -math.inf)
        if s == 0:
            raise _invalid("scale must be nonzero")
        return np.array([[s, 0, x], [0, -s, y]])
    raise _invalid("Supply origin/scale or matrix")


def _sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _hsv(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    channels = rgb.astype(np.float32) / 255
    r, g, b = np.moveaxis(channels, -1, 0)
    high, low = channels.max(axis=2), channels.min(axis=2)
    delta = high - low
    hue = np.zeros_like(high)
    safe = np.where(delta == 0, 1, delta)
    hue = np.where((high == r) & (delta > 0), ((g - b) / safe) % 6, hue)
    hue = np.where((high == g) & (delta > 0), (b - r) / safe + 2, hue)
    hue = np.where((high == b) & (delta > 0), (r - g) / safe + 4, hue)
    sat = delta / np.where(high == 0, 1, high)
    return hue * 60, sat, high


def _mask(rgb: np.ndarray, hsv: tuple, rule: dict) -> np.ndarray:
    h, s, v = hsv
    lo, hi = rule["hue_min"], rule["hue_max"]
    hue = ((h >= lo) & (h <= hi)) if lo < hi else ((h >= lo) | (h <= hi))
    mask = hue & (s >= rule["sat_min"]) & (s <= rule["sat_max"])
    mask &= (v >= rule["val_min"]) & (v <= rule["val_max"])
    if rule["rgb_max"] is not None:
        mask &= (rgb <= np.asarray(rule["rgb_max"])).all(axis=2)
    return mask


def _morph(mask: np.ndarray, erosion: bool) -> np.ndarray:
    padded = np.pad(mask, 1)
    windows = [padded[y:y + mask.shape[0], x:x + mask.shape[1]]
               for y in range(3) for x in range(3)]
    return (np.logical_and if erosion else np.logical_or).reduce(windows)


def _components(mask: np.ndarray) -> list[list[tuple[int, int]]]:
    remaining = np.pad(mask, 1)
    components = []
    for yy, xx in zip(*np.nonzero(mask)):
        x, y = int(xx) + 1, int(yy) + 1
        if not remaining[y, x]:
            continue
        remaining[y, x] = False
        stack, component = [(x, y)], []
        while stack:
            x, y = stack.pop()
            component.append((x - 1, y - 1))
            for dx, dy in _NEIGHBOURS:
                nx, ny = x + dx, y + dy
                if remaining[ny, nx]:
                    remaining[ny, nx] = False
                    stack.append((nx, ny))
        components.append(component)
    return components


def _thin(mask: np.ndarray) -> np.ndarray:
    """Zhang–Suen: simultaneous deletion in each of the two subiterations."""
    work = np.pad(mask, 1)
    while True:
        changed = False
        for phase in (0, 1):
            p = [work[:-2, 1:-1], work[:-2, 2:], work[1:-1, 2:], work[2:, 2:],
                 work[2:, 1:-1], work[2:, :-2], work[1:-1, :-2], work[:-2, :-2]]
            count = np.add.reduce(p, dtype=np.uint8)
            transitions = np.add.reduce([~p[i] & p[(i + 1) % 8] for i in range(8)], dtype=np.uint8)
            remove = work[1:-1, 1:-1] & (count >= 2) & (count <= 6) & (transitions == 1)
            if phase == 0:
                remove &= ~(p[0] & p[2] & p[4]) & ~(p[2] & p[4] & p[6])
            else:
                remove &= ~(p[0] & p[2] & p[6]) & ~(p[0] & p[4] & p[6])
            if remove.any():
                work[1:-1, 1:-1][remove] = False
                changed = True
        if not changed:
            return work[1:-1, 1:-1]


def _trace(mask: np.ndarray) -> list[np.ndarray]:
    pixels = {(int(x), int(y)) for y, x in zip(*np.nonzero(mask))}
    graph = {p: [(p[0] + dx, p[1] + dy) for dx, dy in _NEIGHBOURS
                 if (p[0] + dx, p[1] + dy) in pixels
                 and not (dx and dy and ((p[0] + dx, p[1]) in pixels
                                          or (p[0], p[1] + dy) in pixels))]
             for p in sorted(pixels)}
    visited, lines = set(), []

    def walk(start, second):
        path = [start, second]
        visited.add(frozenset((start, second)))
        previous, current = start, second
        while len(graph[current]) == 2 and current != start:
            following = next(p for p in graph[current] if p != previous)
            edge = frozenset((current, following))
            if edge in visited:
                break
            visited.add(edge)
            path.append(following)
            previous, current = current, following
        lines.append(np.asarray(path, dtype=float))

    for start, neighbours in graph.items():
        if len(neighbours) != 2:
            for second in neighbours:
                if frozenset((start, second)) not in visited:
                    walk(start, second)
    # Remaining edges belong to degree-two cycles.
    for start, neighbours in graph.items():
        for second in neighbours:
            if frozenset((start, second)) not in visited:
                walk(start, second)
    return lines


def _component_shape(component: list[tuple[int, int]]) -> dict:
    xy = np.asarray(component, dtype=int)
    origin = xy.min(axis=0)
    w, h = xy.max(axis=0) - origin + 1
    local = np.zeros((h, w), dtype=bool)
    shifted = xy - origin
    local[shifted[:, 1], shifted[:, 0]] = True
    skeleton = _thin(local)
    return dict(area=len(component), w=int(w), h=int(h), fill=len(component) / (w * h),
                aspect=max(w, h) / max(1, min(w, h)), skeleton_len=int(skeleton.sum()),
                xy=xy, origin=origin, local=local, skeleton=skeleton)


def _near_long(shape: dict, long_mask: np.ndarray, radius: float) -> bool:
    """Exact pixel-centre distance, restricted to the candidate's expanded bbox."""
    x, y = shape["origin"]
    r = int(math.ceil(min(radius, math.hypot(*long_mask.shape))))
    x0, y0 = max(0, x - r), max(0, y - r)
    crop = long_mask[y0:min(long_mask.shape[0], y + shape["h"] + r),
                     x0:min(long_mask.shape[1], x + shape["w"] + r)]
    yy, xx = np.nonzero(crop)
    nearby = np.column_stack((xx + x0, yy + y0))
    for start in range(0, len(nearby), 128):
        delta = shape["xy"][:, None, :] - nearby[None, start:start + 128, :]
        if np.any(np.sum(delta.astype(float) ** 2, axis=2) <= radius ** 2):
            return True
    return False


def _region_geometries(components, rule, coordinates, warnings):
    geometries, dropped = [], 0
    for component in components:
        boundary = _moore(component)
        if len(boundary) < 4:
            dropped += 1
            continue
        polygon = Polygon(boundary)
        if not polygon.is_valid:
            polygon = polygon.buffer(0)
            warnings.append("Self-intersecting boundary repaired with buffer(0)")
        parts = list(polygon.geoms) if polygon.geom_type == "MultiPolygon" else [polygon]
        for part in parts:
            points = _simplify(np.asarray(part.exterior.coords), rule["simplify"])
            if len(points) < 4:
                dropped += 1
                continue
            simplified = Polygon(points)
            if not simplified.is_valid:
                simplified = simplified.buffer(0)
            valid_parts = list(simplified.geoms) if simplified.geom_type == "MultiPolygon" else [simplified]
            for valid in valid_parts:
                if valid.is_empty or valid.area < rule["min_area_px"]:
                    dropped += 1
                else:
                    geometries.append(Polygon(coordinates(valid.exterior.coords),
                                              [coordinates(r.coords) for r in valid.interiors]))
    return geometries, dropped


def _dp(points: np.ndarray, tolerance: float) -> np.ndarray:
    if len(points) <= 2 or tolerance == 0:
        return points
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        lo, hi = stack.pop()
        if hi <= lo + 1:
            continue
        delta = points[hi] - points[lo]
        norm = float(delta @ delta)
        section = points[lo + 1:hi] - points[lo]
        if norm:
            projection = np.clip((section @ delta) / norm, 0, 1)
            distances = np.linalg.norm(section - projection[:, None] * delta, axis=1)
        else:
            distances = np.linalg.norm(section, axis=1)
        index = int(distances.argmax())
        if distances[index] > tolerance:
            mid = lo + index + 1
            keep.add(mid)
            stack.extend(((lo, mid), (mid, hi)))
    return points[sorted(keep)]


def _simplify(points: np.ndarray, tolerance: float) -> np.ndarray:
    if len(points) > 3 and np.array_equal(points[0], points[-1]):
        mid = int(np.linalg.norm(points[:-1] - points[0], axis=1).argmax())
        return np.concatenate((_dp(points[:mid + 1], tolerance)[:-1], _dp(points[mid:], tolerance)))
    return _dp(points, tolerance)


def _link(lines: list[np.ndarray], gap: float, max_angle: float = 60.0) -> tuple[list[np.ndarray], int]:
    if gap <= 0:
        return lines, 0
    endpoints, cells, candidates = {}, {}, []
    for i, line in enumerate(lines):
        if np.array_equal(line[0], line[-1]):
            continue
        for end in (0, 1):
            p = line[0 if end == 0 else -1]
            # Estimate the outward tangent over several skeleton steps, not one stair-step.
            index = min(6, len(line) - 1)
            tangent = p - line[index if end == 0 else -1 - index]
            length = np.linalg.norm(tangent)
            if not length:
                continue
            key = (i, end)
            endpoints[key] = (p, tangent / length)
            cell = tuple(np.floor(p / gap).astype(int))
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for other in cells.get((cell[0] + dx, cell[1] + dy), []):
                        if other[0] == i:
                            continue
                        q, direction = endpoints[other]
                        bridge = q - p
                        distance = float(np.linalg.norm(bridge))
                        if distance > gap:
                            continue
                        cosine = math.cos(math.radians(max_angle)) - 1e-12
                        if distance and (float(endpoints[key][1] @ (bridge / distance)) < cosine
                                         or float(direction @ (-bridge / distance)) < cosine):
                            continue
                        candidates.append((distance, other, key))
            cells.setdefault(cell, []).append(key)
    links = {}
    for _, a, b in sorted(candidates):
        if a not in links and b not in links:
            links[a], links[b] = b, a
    used, result = set(), []

    def assemble(i, end):
        parts = []
        while i not in used:
            used.add(i)
            parts.append(lines[i] if end == 0 else lines[i][::-1])
            next_end = links.get((i, 1 - end))
            if next_end is None:
                break
            i, end = next_end
        if next_end is not None and i in used and next_end == start:
            parts.append(parts[0][:1])
        result.append(np.concatenate(parts))

    # Open chains first, then closed chains and isolated closed lines.
    for i in range(len(lines)):
        for end in (0, 1):
            if i not in used and (i, end) not in links:
                start = (i, end)
                assemble(i, end)
    for i in range(len(lines)):
        if i not in used:
            start = (i, 0)
            assemble(i, 0)
    return result, len(links) // 2


def _moore(component: list[tuple[int, int]]) -> np.ndarray:
    """Trace the external pixel-centre boundary with Moore backtracking."""
    pixels = set(component)
    start = min(pixels, key=lambda p: (p[1], p[0]))
    current, back = start, (start[0] - 1, start[1])
    boundary, states = [], set()
    while (current, back) not in states:
        states.add((current, back))
        boundary.append(current)
        relative = (back[0] - current[0], back[1] - current[1])
        offset = _NEIGHBOURS.index(relative)
        found = None
        for step in range(1, 9):
            index = (offset + step) % 8
            dx, dy = _NEIGHBOURS[index]
            candidate = (current[0] + dx, current[1] + dy)
            if candidate in pixels:
                bx, by = _NEIGHBOURS[(index - 1) % 8]
                found = candidate, (current[0] + bx, current[1] + by)
                break
        if found is None:
            break
        current, back = found
    if boundary and boundary[-1] != boundary[0]:
        boundary.append(boundary[0])
    return np.asarray(boundary, dtype=float)


def raster_vectorize(
    image_path: str | Path,
    layers: Sequence[dict],
    output_dir: str | Path,
    *,
    pixel_to_map: dict | None = None,
    gap_tolerance: float = 0.0,
    overwrite: bool = False,
    max_dimension: int | None = None,
) -> dict[str, Any]:
    from .path_policy import validate_workspace_directory, validate_workspace_path

    image_path = validate_workspace_path(str(image_path))
    output_dir = validate_workspace_directory(str(output_dir))
    rules = _validate_layers(layers)
    gap = _number(gap_tolerance, "gap_tolerance", 0)
    matrix = _transform_spec(pixel_to_map)
    if max_dimension is not None and (isinstance(max_dimension, bool)
            or not isinstance(max_dimension, Integral) or max_dimension < 1):
        raise _invalid("max_dimension must be a positive integer")
    if not isinstance(overwrite, bool):
        raise _invalid("overwrite must be boolean")
    try:
        source = Path(image_path).resolve()
        directory = Path(output_dir).resolve()
    except (TypeError, ValueError, OSError):
        raise _invalid("Invalid image_path or output_dir") from None
    if not source.is_file():
        raise _invalid(f"Image does not exist: {source}")
    if directory.exists() and not directory.is_dir():
        raise _invalid("output_dir must be a directory")
    outputs = [directory / (r["name"] + (".wl" if r["output_type"] == "line" else ".wp")) for r in rules]
    all_outputs = outputs + [directory / (r["name"] + ".wp") for r in rules
                             if r["output_type"] == "line" and r["solid_regions"]]
    for target in all_outputs:
        if target == source or (target.exists() and os.path.samefile(target, source)):
            raise _invalid("Output must not replace the source image")
        if target.exists() and not overwrite:
            raise MapGISError("ERR_OUTPUT_EXISTS", f"Output already exists: {target}")
        if target.exists() and not target.is_file():
            raise _invalid(f"Output is not a regular file: {target}")
    before = _sha(source)
    try:
        with Image.open(source) as opened:
            image = opened.convert("RGB")
        original = image.size
        if max_dimension is not None and max(original) > max_dimension:
            image.thumbnail((int(max_dimension), int(max_dimension)))
        rgb = np.asarray(image)
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        raise _invalid(f"Cannot read image: {exc}") from None
    scale = max(image.size) / max(original)
    # Tracing thresholds use working pixels; coordinates refer to original pixels.
    restore = np.array([original[0] / image.width, original[1] / image.height])

    def coordinates(points):
        points = np.asarray(points, dtype=float) * restore
        if matrix is not None:
            points = points @ matrix[:, :2].T + matrix[:, 2]
        return points

    hsv = _hsv(rgb)
    directory.mkdir(parents=True, exist_ok=True)
    statistics = []
    for rule, target in zip(rules, outputs):
        gap_used = rule["gap"] if rule["_gap_explicit"] else (gap if gap > 0 else rule["gap"])
        mask = _mask(rgb, hsv, rule)
        for exclusion in rule["exclude"]:
            mask &= ~_mask(rgb, hsv, exclusion)
        mask_pixels = int(mask.sum())
        # Measure raw 8-connected components BEFORE opening or size rejection.
        shapes = [_component_shape(c) for c in _components(mask)]
        long_mask = np.zeros_like(mask)
        for shape in shapes:
            shape["long"] = (shape["aspect"] >= rule["long_thin_aspect"]
                             or shape["skeleton_len"] >= rule["long_thin_skeleton"])
            if shape["long"]:
                xy = shape["xy"]
                long_mask[xy[:, 1], xy[:, 0]] = True
        dropped, dropped_text, retained, regions = 0, 0, [], []
        geometries, linked, warnings = [], 0, []
        for shape in shapes:
            protected = rule["keep_long_thin"] and shape["long"]
            if not protected:
                compact = (max(shape["w"], shape["h"]) <= rule["text_max_wh"]
                           and shape["skeleton_len"] <= rule["text_skeleton_len"]
                           and shape["fill"] >= rule["text_min_fill"])
                isolated = (shape["skeleton_len"] < rule["text_skeleton_len"]
                            and max(shape["w"], shape["h"]) < rule["text_max_wh"]
                            and not _near_long(shape, long_mask, rule["isolated_px"]))
                if rule["drop_text"] and (compact or isolated):
                    dropped_text += 1
                    continue
                # Preserve the historical component pixel-count threshold for non-text shapes.
                measure = shape["area"]
                threshold = rule["min_length_px"] if rule["output_type"] == "line" else rule["min_area_px"]
                is_solid = (rule["solid_regions"] and shape["fill"] >= rule["solid_fill_ratio"]
                            and shape["area"] >= rule["solid_min_area"])
                if measure < threshold and not is_solid:
                    dropped += 1
                    continue
            component = [tuple(p) for p in shape["xy"]]
            if rule["output_type"] == "region" or (rule["solid_regions"]
                    and shape["fill"] >= rule["solid_fill_ratio"]
                    and shape["area"] >= rule["solid_min_area"]):
                regions.append(component)
            else:
                # Opening remains available for unprotected noise; long strokes are never eroded away.
                local = shape["local"]
                if not protected:
                    for _ in range(rule["close"]):
                        local = _morph(_morph(local, True), False)
                retained.append((shape, local, protected))
        if rule["output_type"] == "line":
            lines = []
            for shape, local, protected in retained:
                skeleton = shape["skeleton"] if protected or not rule["close"] else _thin(local)
                for points in _trace(skeleton):
                    points = points + shape["origin"]
                    # Reject short COMPONENTS, not short edges at junctions of retained strokes.
                    if len(points) >= 2 and np.any(points != points[0]):
                        lines.append(points)
            # Tangents are estimated in skeleton space, before simplification changes them.
            lines, linked = _link(lines, gap_used, rule["max_angle"])
            geometries = [LineString(coordinates(_simplify(line, rule["simplify"]))) for line in lines]
        region_geometries, region_dropped = _region_geometries(regions, rule, coordinates, warnings)
        dropped += region_dropped
        mixed = rule["output_type"] == "line" and rule["solid_regions"]
        if rule["output_type"] == "region":
            geometries = region_geometries
        publications = [(target, geometries, "LINE" if rule["output_type"] == "line" else "POLYGON")]
        if mixed:
            publications = [(target, geometries, "LINE"), (target.with_suffix(".wp"), region_geometries, "POLYGON")]
        for path, items, kind in publications:
            if mixed and not items:
                # Remove stale output of this kind on an explicit overwrite.
                if path.exists():
                    backup_before_replace(path)
                    path.unlink()
                continue
            frame = gpd.GeoDataFrame({"ID": list(range(1, len(items) + 1))}, geometry=items)
            if path.exists():
                backup_before_replace(path)
            _atomic_write_native(frame, path, geometry_type=kind, require_features=bool(items))
        primary = target.with_suffix(".wp") if mixed and not geometries and region_geometries else target
        statistics.append(dict(name=rule["name"], output_type=rule["output_type"], output_path=str(primary),
                               mask_pixels=mask_pixels, features=len(geometries) + (len(region_geometries) if mixed else 0),
                               total_length=float(sum(g.length for g in geometries)) if rule["output_type"] == "line" else None,
                               total_area=float(sum(g.area for g in geometries)) if rule["output_type"] == "region" else None,
                               region_features=len(region_geometries), region_area=float(sum(g.area for g in region_geometries)),
                               drop_text=rule["drop_text"], dropped_text=dropped_text,
                               dropped_small=dropped, linked_segments=linked, preset=rule["preset"],
                               gap_used=float(gap_used), warnings=warnings))
    if _sha(source) != before:
        raise MapGISError("ERR_INTERNAL", "Source image SHA256 changed during vectorization")
    return dict(image_path=str(source), image_size=list(original), scale_factor=float(scale),
                output_dir=str(directory), pixel_to_map_applied=matrix is not None,
                gap_tolerance=gap, layers=statistics, warnings=[])
