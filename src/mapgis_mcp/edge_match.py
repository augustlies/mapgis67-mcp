"""跨图幅端点接边；STRtree 候选检索，源图层始终只读。"""
from __future__ import annotations

import hashlib
import math
import os
from dataclasses import dataclass
from numbers import Integral
from pathlib import Path
from typing import Any, Sequence

from shapely import STRtree
from shapely.geometry import Point, mapping, shape

from .analysis import _atomic_write_native, _invalid, _open_layer, _require_input, _resolve_kind
from .errors import MapGISError
from .native_writer import backup_before_replace


@dataclass(frozen=True)
class _Vertex:
    layer: int
    row: int
    ent_id: int
    index: int
    address: tuple[int, ...]
    x: float
    y: float
    key: str | None
    closure: tuple[int, ...] | None = None


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _vertices(frame: Any, layer: int, key_field: str | None) -> list[_Vertex]:
    result = []
    for pos, (label, row) in enumerate(frame.iterrows()):
        geom = row[frame.geometry.name]
        if geom is None or geom.is_empty:
            continue
        raw_id = row.get("ID", label)
        ent_id = int(raw_id) if isinstance(raw_id, Integral) else pos
        key = str(row[key_field]) if key_field is not None else None
        counter = 0

        def add(coords: Any, prefix: tuple[int, ...], indices: Any, closed: bool = False):
            nonlocal counter
            for index in indices:
                x, y = coords[index][:2]
                if not math.isfinite(x) or not math.isfinite(y):
                    raise _invalid(f"Non-finite vertex in layer {layer}, entity {ent_id}")
                result.append(_Vertex(layer, pos, ent_id, counter + index, prefix + (index,),
                                      float(x), float(y), key,
                                      prefix + (len(coords) - 1,) if closed and index == 0 else None))
            counter += len(coords)

        data = mapping(geom)
        coords, kind = data["coordinates"], data["type"]
        if kind == "Point":
            result.append(_Vertex(layer, pos, ent_id, 0, (), float(coords[0]), float(coords[1]), key))
        elif kind == "MultiPoint":
            add(coords, (), range(len(coords)))
        elif kind == "LineString":
            add(coords, (), (0, len(coords) - 1))
        elif kind == "MultiLineString":
            for i, part in enumerate(coords):
                add(part, (i,), (0, len(part) - 1))
        elif kind == "Polygon":
            add(coords[0], (0,), range(len(coords[0]) - 1), True)
        elif kind == "MultiPolygon":
            for i, part in enumerate(coords):
                add(part[0], (i, 0), range(len(part[0]) - 1), True)
        else:
            raise _invalid(f"Unsupported geometry: {kind}")
    return result


def _move(frame: Any, vertices: list[_Vertex], positions: dict[int, tuple[float, float]]) -> Any:
    changed = frame.copy()
    geometries: dict[int, dict] = {}

    def mutable(value: Any) -> Any:
        return [mutable(item) for item in value] if isinstance(value, (list, tuple)) else value

    for index, xy in positions.items():
        vertex = vertices[index]
        if vertex.row not in geometries:
            geometries[vertex.row] = dict(mapping(frame.geometry.iloc[vertex.row]))
            geometries[vertex.row]["coordinates"] = mutable(geometries[vertex.row]["coordinates"])
        data = geometries[vertex.row]
        for address in (vertex.address, vertex.closure):
            if address is None:
                continue
            target = data["coordinates"]
            for part in address:
                target = target[part]
            target[:2] = xy
    for row, data in geometries.items():
        changed.iat[row, changed.columns.get_loc(changed.geometry.name)] = shape(data)
    return changed


def edge_match(
    layer_paths: Sequence[str | Path],
    tolerance: float,
    output_path: str | Path | None = None,
    *,
    key_field: str | None = None,
    mode: str = "detect",
    overwrite: bool = False,
) -> dict[str, Any]:
    if isinstance(layer_paths, (str, bytes)) or not isinstance(layer_paths, Sequence) or len(layer_paths) < 2:
        raise _invalid("layer_paths must contain at least two layers")
    try:
        if isinstance(tolerance, bool):
            raise ValueError
        tolerance = float(tolerance)
    except (TypeError, ValueError, OverflowError):
        raise _invalid("tolerance must be a finite positive number") from None
    if not math.isfinite(tolerance) or tolerance <= 0:
        raise _invalid("tolerance must be a finite positive number")
    if not isinstance(mode, str) or mode not in {"detect", "apply"}:
        raise _invalid("mode must be detect or apply")
    if mode == "apply" and (output_path is None or not str(output_path).strip()):
        raise _invalid("output_path directory is required for apply")
    if key_field is not None and (not isinstance(key_field, str) or not key_field):
        raise _invalid("key_field must be a non-empty field name")
    directory = None
    if mode == "apply":
        from .path_policy import validate_workspace_directory

        directory = validate_workspace_directory(str(output_path))
    sources = [_require_input(path, f"layer_paths[{i}]") for i, path in enumerate(layer_paths)]
    if len({os.path.normcase(str(path)) for path in sources}) != len(sources):
        raise _invalid("layer_paths must identify distinct source files")
    hashes = [_sha256(path) for path in sources]
    frames, kinds, vertices, groups = [], [], [], []
    for layer, path in enumerate(sources):
        shape_type, _, _, frame = _open_layer(str(path))
        kinds.append(_resolve_kind(shape_type, frame))
        if key_field is not None and key_field not in frame.columns:
            raise _invalid(f"key_field {key_field!r} is missing in {path.name}")
        frames.append(frame)
        extracted = _vertices(frame, layer, key_field)
        groups.append(list(range(len(vertices), len(vertices) + len(extracted))))
        vertices.extend(extracted)
    points = [Point(v.x, v.y) for v in vertices]
    # Each cross-layer candidate is examined once; no all-pairs vertex scan.
    best: dict[int, tuple[float, int]] = {}
    ties: dict[int, int] = {}
    mismatch = 0

    def offer(a: int, b: int, distance: float):
        old = best.get(a)
        if old is None or distance < old[0]:
            best[a], ties[a] = (distance, b), 0
        elif distance == old[0]:
            ties[a] += 1
            other = vertices[b]
            previous = vertices[old[1]]
            if (other.ent_id, other.layer, other.index) < (previous.ent_id, previous.layer, previous.index):
                best[a] = (distance, b)

    for layer_b, ids_b in enumerate(groups):
        if not ids_b:
            continue
        tree = STRtree([points[i] for i in ids_b])
        for layer_a in range(layer_b):
            for a in groups[layer_a]:
                # dwithin uses an exact radius (including the tolerance boundary).
                for local_b in tree.query(points[a], predicate="dwithin", distance=tolerance):
                    b = ids_b[int(local_b)]
                    distance = float(points[a].distance(points[b]))
                    if key_field is not None and vertices[a].key != vertices[b].key:
                        mismatch += 1
                        continue
                    offer(a, b, distance)
                    offer(b, a, distance)
    candidates = {(min(a, b), max(a, b)): distance for a, (distance, b) in best.items()}
    used: set[int] = set()
    matches = []
    # Disjoint pairs prevent a later midpoint from moving an already aligned vertex.
    for (a, b), distance in sorted(candidates.items(), key=lambda item: (
        item[1], vertices[item[0][0]].ent_id, vertices[item[0][1]].ent_id, item[0])):
        if a in used or b in used:
            continue
        matches.append((a, b, distance))
        used.update((a, b))
    residual = max((d for _, _, d in matches), default=0.0)
    output_dir = None
    if mode == "apply":
        if directory.exists() and not directory.is_dir():
            raise _invalid(f"output_path must be a directory: {directory}")
        outputs = [directory / path.name for path in sources]
        if len({os.path.normcase(str(path)) for path in outputs}) != len(outputs):
            raise _invalid("Input filenames collide in output directory")
        for target in outputs:
            if any(target == source or (target.exists() and os.path.samefile(target, source)) for source in sources):
                raise _invalid("Output must not replace any input layer")
            if target.exists() and not overwrite:
                raise MapGISError("ERR_OUTPUT_EXISTS", f"Output already exists: {target}")
            if target.exists() and not target.is_file():
                raise _invalid(f"Output is not a regular file: {target}")
        directory.mkdir(parents=True, exist_ok=True)
        positions = {}
        for a, b, _ in matches:
            midpoint = ((vertices[a].x + vertices[b].x) / 2, (vertices[a].y + vertices[b].y) / 2)
            positions[a] = positions[b] = midpoint
        for layer, (frame, target, kind) in enumerate(zip(frames, outputs, kinds)):
            moved = _move(frame, vertices, {i: xy for i, xy in positions.items() if vertices[i].layer == layer})
            if target.exists():
                backup_before_replace(target)
            _atomic_write_native(moved, target, geometry_type=kind.upper(), require_features=bool(len(moved)))
        # Read published coordinates back; report actual native-file residuals.
        actual = {}
        for layer, target in enumerate(outputs):
            _, _, _, frame = _open_layer(str(target))
            for v in _vertices(frame, layer, key_field):
                actual[(layer, v.row, v.index)] = Point(v.x, v.y)
        residual = max((actual[(vertices[a].layer, vertices[a].row, vertices[a].index)].distance(
            actual[(vertices[b].layer, vertices[b].row, vertices[b].index)]) for a, b, _ in matches), default=0.0)
        output_dir = str(directory)
    if hashes != [_sha256(path) for path in sources]:
        raise MapGISError("ERR_INTERNAL", "Source SHA256 changed during edge matching")
    pairs = []
    for a, b, distance in matches[:200]:
        va, vb = vertices[a], vertices[b]
        pairs.append(dict(layer_a=va.layer, ent_id_a=va.ent_id, vertex_a=va.index,
                          layer_b=vb.layer, ent_id_b=vb.ent_id, vertex_b=vb.index, distance=distance))
    return dict(mode=mode, tolerance=tolerance, layer_count=len(sources), vertex_count=len(vertices),
                matched=len(matches), unmatched=len(vertices) - len(used), attribute_mismatch=mismatch,
                tie_count=sum(ties.values()), max_residual=float(residual), key_field=key_field,
                layers=[str(path) for path in sources], pairs=pairs, output_dir=output_dir, warnings=[])
