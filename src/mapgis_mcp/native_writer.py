"""Pure-Python binary attribute writer for MapGIS 6.x/67 (.wt/.wl/.wp) files."""

from __future__ import annotations

from collections import Counter
import datetime as dt
import os
import shutil
import struct
import uuid
from pathlib import Path
from typing import Any, Sequence

from pymapgis.reader import (
    _ATTR_HEADER_INDEX,
    _ATTR_TYPE_DATE,
    _ATTR_TYPE_STRING,
    _FIELD_DESCRIPTOR_STRUCT,
    _GEOMETRY_TYPE_MAP,
    _HEADER_COUNT_PHYSICAL,
    _STRUCT_FORMATS,
    _read_header_entries,
    Reader,
)

from .active_records import active_mask
from .errors import MapGISError


def resolve_ent_id_rows(
    gdf: Any,
    ent_ids: Sequence[int],
    *,
    slots: Sequence[int] | None = None,
    active_flags: Sequence[bool] | None = None,
) -> list[int | None]:
    """Resolve entity IDs against 1-based physical slots first, then unique ID values."""
    total = len(gdf)
    if active_flags is not None and len(active_flags) != total:
        raise MapGISError("ERR_INCONSISTENT_ACTIVE_FLAGS", "Active record flags do not match feature count")

    slot_to_row: dict[int, int] = {}
    inactive_slots: set[int] = set()
    id_rows: dict[int, list[int]] = {}
    has_id_col = "ID" in gdf.columns

    for row_idx in range(total):
        is_active = True if active_flags is None else bool(active_flags[row_idx])
        slot = int(slots[row_idx]) if slots is not None else (row_idx + 1)
        if not is_active:
            inactive_slots.add(slot)
            continue
        slot_to_row[slot] = row_idx
        if has_id_col:
            value = gdf.iloc[row_idx]["ID"]
            try:
                if value is not None and not isinstance(value, bool):
                    ident = int(value)
                    if ident >= 0:
                        id_rows.setdefault(ident, []).append(row_idx)
            except (TypeError, ValueError, OverflowError):
                pass

    resolved: list[int | None] = []
    for raw_ent_id in ent_ids:
        ent_id = int(raw_ent_id)
        if ent_id in slot_to_row:
            resolved.append(slot_to_row[ent_id])
        elif ent_id in inactive_slots:
            resolved.append(None)
        elif ent_id in id_rows:
            matches = id_rows[ent_id]
            if len(matches) > 1:
                raise MapGISError(
                    "ERR_INVALID_ARGUMENT",
                    f"Ambiguous feature ID {ent_id} matches {len(matches)} features",
                    "Query the layer with mapgis_query_features and pass its unique ent_id instead.",
                )
            resolved.append(matches[0])
        else:
            resolved.append(None)
    return resolved


def backup_before_replace(path: Path) -> Path:
    """Copy *path* to a sibling ``<name>.bak`` before it is replaced in place.

    An existing ``.bak`` is overwritten so the backup always reflects the last
    pre-write contents.  Raises ``OSError`` when the copy cannot be made.
    """
    path = Path(path)
    backup_path = path.with_name(path.name + ".bak")
    shutil.copy2(path, backup_path)
    return backup_path


def _same_file(left: Path, right: Path) -> bool:
    return os.path.normcase(str(Path(left).resolve())) == os.path.normcase(str(Path(right).resolve()))


def _backup_if_replacing(input_path: Path, output_path: Path) -> Path | None:
    """Back up ``output_path`` when the publish target is the source file."""
    output_path = Path(output_path)
    if not output_path.exists() or not _same_file(input_path, output_path):
        return None
    return backup_before_replace(output_path)


def _encode_field_value(value: Any, field_meta: dict[str, Any]) -> bytes:
    type_code = int(field_meta["type_code"])
    length = int(field_meta["length"])
    name = str(field_meta["name"])

    if type_code == _ATTR_TYPE_STRING:
        if value is None:
            raw = b""
        else:
            raw = str(value).encode("gb18030", errors="strict")
        if len(raw) > length:
            raise MapGISError(
                "ERR_INVALID_ARGUMENT",
                f"Field '{name}' value exceeds fixed byte length {length} (got {len(raw)} bytes in GB18030)",
                f"Shorten '{name}' to at most {length} bytes in GB18030.",
            )
        return raw.ljust(length, b"\x00")

    if type_code == _ATTR_TYPE_DATE:
        if value is None:
            return b"\x00" * max(length, 4)
        if isinstance(value, str):
            d = dt.date.fromisoformat(value)
        elif isinstance(value, dt.datetime):
            d = value.date()
        elif isinstance(value, dt.date):
            d = value
        else:
            raise MapGISError("ERR_INVALID_ARGUMENT", f"Field '{name}' expects ISO date string or date")
        return struct.pack("<hBB", d.year, d.month, d.day).ljust(max(length, 4), b"\x00")

    fmt = _STRUCT_FORMATS.get(type_code)
    if fmt is None:
        raise MapGISError("ERR_INVALID_ARGUMENT", f"Field '{name}' has unsupported binary type_code {type_code}")

    if value is None:
        return b"\x00" * struct.calcsize(f"<{fmt}")

    if fmt in ("b", "B", "h", "H", "i", "I", "q", "Q"):
        coerced = int(value)
    elif fmt in ("f", "d"):
        coerced = float(value)
    else:
        coerced = value
    return struct.pack(f"<{fmt}", coerced)


def _rebuild_and_publish(
    raw: bytes,
    output_path: Path,
    data_start: int,
    entries: list[tuple[int, int]],
    sections: dict[int, bytes],
) -> None:
    max_end = max((start + size for start, size in entries if size), default=data_start + 160)
    tail = raw[max_end:]
    out = bytearray(raw[:data_start])
    index_bytes = bytearray()
    body = bytearray()
    cursor = data_start + _HEADER_COUNT_PHYSICAL * 10
    ordered = sorted(sections, key=lambda i: (entries[i][0], i))
    starts: dict[int, int] = {}
    for index in ordered:
        starts[index] = cursor
        body.extend(sections[index])
        cursor += len(sections[index])
    for index, (_start, _size) in enumerate(entries):
        if index in sections:
            index_bytes.extend(
                struct.pack("<2i", starts[index], len(sections[index]))
                + raw[data_start + index * 10 + 8:data_start + index * 10 + 10]
            )
        else:
            index_bytes.extend(raw[data_start + index * 10:data_start + index * 10 + 10])
    out.extend(index_bytes)
    out.extend(body)
    out.extend(tail)
    tmp_file = output_path.parent / f".{output_path.name}.{uuid.uuid4().hex}.tmp"
    try:
        tmp_file.write_bytes(out)
        os.replace(tmp_file, output_path)
    finally:
        if tmp_file.exists():
            try:
                tmp_file.unlink()
            except OSError:
                pass


def append_features(
    input_path: Path,
    output_path: Path | None = None,
    features: list[dict[str, Any]] | None = None,
    *,
    create_if_missing: bool = False,
) -> dict[str, Any]:
    """Append features to a native point/line layer and atomically publish it."""
    input_path = Path(input_path)
    output_path = Path(output_path) if output_path is not None else input_path
    features = features or []
    if not input_path.exists() and not features:
        return {"appended": 0, "ent_ids": [], "created": False}
    if not input_path.exists():
        if not create_if_missing:
            raise MapGISError("ERR_INVALID_ARGUMENT", f"Layer not found: {input_path}")
        suffix = output_path.suffix.lower()
        from geopandas import GeoDataFrame
        from shapely.geometry import shape
        from pymapgis.writer import write

        shape_type = {".wt": "Point", ".wl": "LineString", ".wp": "Polygon"}.get(suffix)
        if shape_type is None:
            raise MapGISError("ERR_INVALID_ARGUMENT", f"Unsupported native layer suffix: {suffix}")
        geometries = [shape(item["geometry_geojson"]) for item in features]
        if shape_type == "Polygon" and any(g.geom_type not in ("Polygon", "MultiPolygon") for g in geometries):
            raise MapGISError("ERR_INVALID_ARGUMENT", "POLYGON layer requires Polygon or MultiPolygon geometry")
        gdf = GeoDataFrame(
            [{**(item.get("attributes") or {})} for item in features],
            geometry=geometries,
        )
        tmp_file = output_path.parent / f".{output_path.name}.{uuid.uuid4().hex}.tmp{suffix}"
        try:
            write(gdf, tmp_file, **({"preserve_utm": True} if shape_type == "Polygon" else {}))
            os.replace(tmp_file, output_path)
        finally:
            try:
                tmp_file.unlink()
            except OSError:
                pass
        return {"appended": len(features), "ent_ids": list(range(1, len(features) + 1)), "created": True}

    raw = input_path.read_bytes()
    magic = raw[:8]
    if magic not in _GEOMETRY_TYPE_MAP:
        raise MapGISError("ERR_INVALID_ARGUMENT", "Unrecognized MapGIS file magic")
    shape_type = _GEOMETRY_TYPE_MAP[magic]
    if shape_type == "POLYGON":
        if not features:
            return {"appended": 0, "ent_ids": [], "created": False}
        import geopandas as gpd
        import pandas as pd
        from shapely.geometry import shape
        from pymapgis.writer import write

        with Reader(input_path, read_graphic_params=True) as reader:
            gdf = reader.geodataframe.copy()
            field_meta = reader._field_meta
            fields_by_name = {item["name"]: item for item in field_meta.get("fields", [])}
        for item in features:
            try:
                geom = shape(item["geometry_geojson"])
            except Exception as exc:
                raise MapGISError("ERR_INVALID_ARGUMENT", "POLYGON layer requires Polygon or MultiPolygon geometry") from exc
            if geom.geom_type not in ("Polygon", "MultiPolygon"):
                raise MapGISError("ERR_INVALID_ARGUMENT", "POLYGON layer requires Polygon or MultiPolygon geometry")
            for name, value in (item.get("attributes") or {}).items():
                if name not in fields_by_name:
                    raise MapGISError("ERR_INVALID_ARGUMENT", f"Unknown attribute field '{name}'")
                _encode_field_value(value, fields_by_name[name])
        original_count = len(gdf)
        rows = [{name: (item.get("attributes") or {}).get(name) for name in gdf.columns if name != gdf.geometry.name}
                for item in features]
        new_gdf = gpd.GeoDataFrame(pd.DataFrame(rows), geometry=[shape(item["geometry_geojson"]) for item in features], crs=gdf.crs)
        combined = gpd.GeoDataFrame(pd.concat([gdf, new_gdf], ignore_index=True), geometry="geometry", crs=gdf.crs)
        for column in gdf.columns:
            if column != gdf.geometry.name:
                combined[column] = combined[column].astype(object)
        combined.attrs["mapgis_field_meta"] = field_meta
        _backup_if_replacing(input_path, output_path)
        tmp_file = output_path.parent / f".{output_path.name}.{uuid.uuid4().hex}.tmp.wp"
        try:
            write(combined, tmp_file, preserve_utm=True)
            os.replace(tmp_file, output_path)
        finally:
            try:
                tmp_file.unlink()
            except OSError:
                pass
        return {"appended": len(features), "ent_ids": list(range(original_count + 1, original_count + len(features) + 1)), "created": False}
    data_start = struct.unpack_from("<i", raw, 12)[0]
    if data_start < 0 or data_start + _HEADER_COUNT_PHYSICAL * 10 > len(raw):
        raise MapGISError("ERR_INVALID_ARGUMENT", "Invalid MapGIS section index")
    with input_path.open("rb") as fh:
        entries = _read_header_entries(fh, data_start, _HEADER_COUNT_PHYSICAL)
    entries = list(entries)
    attr_index = _ATTR_HEADER_INDEX[shape_type]
    attr_start, attr_size = entries[attr_index]
    if not attr_size:
        raise MapGISError("ERR_INVALID_ARGUMENT", "Layer has no writable attribute table")
    fields_by_name: dict[str, dict[str, Any]]
    with Reader(input_path) as reader:
        fields_by_name = {item["name"]: item for item in reader._field_meta.get("fields", [])}
        record_length = int(reader._field_meta.get("record_length", 0))
        count = len(reader.geodataframe)
        factor = float(reader.coordinate_scale_factor)
        scale = 1.0 / factor if factor else 1.0
    if record_length <= 0:
        raise MapGISError("ERR_INVALID_ARGUMENT", "Layer has no writable attribute table")
    geom_rec_size = 93 if shape_type == "POINT" else 57
    attr_header_flag = 1
    geom_flag_byte = 1
    existing_geom_count = entries[0][1] // geom_rec_size - 1
    if existing_geom_count > 0:
        first_geom_flag = raw[entries[0][0] + geom_rec_size]
        if first_geom_flag == 49:
            geom_flag_byte = 49
            attr_header_flag = 0

    encoded_rows: list[bytes] = []
    for item in features:
        record = bytearray(record_length)
        record[0] = attr_header_flag
        for name, value in (item.get("attributes") or {}).items():
            if name not in fields_by_name:
                raise MapGISError(
                    "ERR_INVALID_ARGUMENT", f"Unknown attribute field '{name}'",
                    f"Available fields: {', '.join(sorted(fields_by_name))}",
                )
            field = fields_by_name[name]
            encoded = _encode_field_value(value, field)
            offset = int(field["offset"])
            if offset + len(encoded) > record_length:
                raise MapGISError("ERR_INVALID_ARGUMENT", f"Attribute field '{name}' exceeds record length")
            record[offset:offset + len(encoded)] = encoded
        encoded_rows.append(bytes(record))

    point_count = (entries[0][1] // 93 - 1) if shape_type == "POINT" else 0
    if shape_type == "POINT" and (entries[0][1] % 93 or entries[0][1] < 93):
        raise MapGISError("ERR_INVALID_ARGUMENT", "Malformed point record section")
    if shape_type == "LINE" and (entries[0][1] % 57 or entries[0][1] < 57):
        raise MapGISError("ERR_INVALID_ARGUMENT", "Malformed line record section")

    additions: dict[int, bytes] = {}
    if shape_type == "POINT":
        from pymapgis.writer import (
            _DEFAULT_POINT_COLOR, _DEFAULT_POINT_PEN_WIDTH, _DEFAULT_POINT_SIZE,
            _DEFAULT_POINT_TYPE, POINT_TYPE_SYMBOL,
        )
        points = bytearray()
        boxes = bytearray()
        flags = bytearray()
        for item in features:
            geom = item["geometry_geojson"]
            coords = geom["coordinates"]
            x, y = float(coords[0]) * scale, float(coords[1]) * scale
            points_rec = bytearray(93)
            points_rec[0] = geom_flag_byte
            struct.pack_into("<2d", points_rec, 7, x, y)
            points_rec[31] = _DEFAULT_POINT_TYPE
            struct.pack_into("<h", points_rec, 33, 1)
            struct.pack_into("<2f", points_rec, 37, _DEFAULT_POINT_SIZE, _DEFAULT_POINT_SIZE)
            struct.pack_into("<f", points_rec, 45, 0.0)
            struct.pack_into("<f", points_rec, 49, _DEFAULT_POINT_PEN_WIDTH)
            struct.pack_into("<B", points_rec, 75, _DEFAULT_POINT_COLOR)
            struct.pack_into("<B", points_rec, 83, 0)
            points.extend(points_rec)
            hx = hy = _DEFAULT_POINT_SIZE * scale
            boxes.extend(struct.pack("<4d", x - hx, y - hy, x + hx, y + hy))
            flags.extend(struct.pack("<i", 65536))
        additions[0] = bytes(points)
        for index, payload in ((3, bytes(boxes)), (4, bytes(flags))):
            start, size = entries[index]
            expected = (32 + 32 * point_count) if index == 3 else (4 + 4 * point_count)
            if size == expected:
                additions[index] = payload
    else:
        from pymapgis.writer import (
            _DEFAULT_AUX_FLAG, _DEFAULT_AUX_LINETYPE, _DEFAULT_LINE_COLOR,
            _DEFAULT_LINE_COEF, _DEFAULT_LINE_WIDTH, _DEFAULT_LINETYPE,
        )
        line_records = bytearray()
        coords_append = bytearray()
        coord_start, coord_size = entries[1]
        coords_current = raw[coord_start:coord_start + coord_size]
        if len(coords_current) < 2:
            raise MapGISError("ERR_INVALID_ARGUMENT", "Malformed line coordinate section")
        for item in features:
            coords = item["geometry_geojson"]["coordinates"]
            offset = len(coords_current) + len(coords_append)
            for x, y, *_ in coords:
                coords_append.extend(struct.pack("<2d", float(x) * scale, float(y) * scale))
            rec = bytearray(57)
            rec[0:2] = bytes((geom_flag_byte, 2))
            struct.pack_into("<i", rec, 10, len(coords))
            struct.pack_into("<i", rec, 14, offset)
            struct.pack_into("<h", rec, 22, _DEFAULT_LINETYPE)
            struct.pack_into("<B", rec, 24, _DEFAULT_AUX_LINETYPE)
            struct.pack_into("<B", rec, 25, _DEFAULT_AUX_FLAG)
            struct.pack_into("<h", rec, 26, _DEFAULT_LINE_COLOR)
            struct.pack_into("<f", rec, 30, _DEFAULT_LINE_WIDTH)
            struct.pack_into("<2f", rec, 35, _DEFAULT_LINE_COEF, _DEFAULT_LINE_COEF)
            line_records.extend(rec)
        additions[0] = bytes(line_records)
        additions[1] = bytes(coords_append)

    additions[attr_index] = b"".join(encoded_rows)
    attr_section = bytearray(raw[attr_start:attr_start + attr_size])
    new_stored_count = struct.unpack_from("<i", attr_section, 324)[0] + len(features)
    struct.pack_into("<i", attr_section, 324, new_stored_count)
    # Attribute section records begin after descriptors and the reserved empty row.
    field_count = struct.unpack_from("<h", attr_section, 322)[0]
    records_base = 348 + field_count * _FIELD_DESCRIPTOR_STRUCT.size
    existing_end = records_base + record_length * (count + 1)
    if existing_end > len(attr_section):
        raise MapGISError("ERR_INVALID_ARGUMENT", "Malformed attribute record section")
    additions[attr_index] = (
        bytes(attr_section[:existing_end]) + b"".join(encoded_rows)
        + bytes(attr_section[existing_end:])
    )

    sections = {i: raw[s:s + v] for i, (s, v) in enumerate(entries) if v}
    for index, extra in additions.items():
        if index == attr_index:
            sections[index] = extra
        else:
            sections[index] = sections.get(index, b"") + extra
    header_updated = bytearray(raw)
    if len(header_updated) >= 268:
        old_active = struct.unpack_from("<I", header_updated, 260)[0]
        struct.pack_into("<I", header_updated, 260, old_active + len(features))
        struct.pack_into("<I", header_updated, 264, new_stored_count)
    _backup_if_replacing(input_path, output_path)
    _rebuild_and_publish(bytes(header_updated), output_path, data_start, entries, sections)
    return {"appended": len(features), "ent_ids": list(range(count + 1, count + len(features) + 1)), "created": False}


def delete_features(
    input_path: Path,
    output_path: Path | None = None,
    ent_ids: list[int] | None = None,
    *,
    compact: bool = True,
) -> dict[str, Any]:
    """Delete native point/line features by entity ID and atomically publish."""
    input_path = Path(input_path)
    output_path = Path(output_path) if output_path is not None else input_path
    ent_ids = ent_ids or []
    if not input_path.exists():
        raise MapGISError("ERR_INVALID_ARGUMENT", f"Layer not found: {input_path}")
    if not ent_ids or any(not isinstance(value, int) or isinstance(value, bool) or value <= 0 for value in ent_ids):
        raise MapGISError("ERR_INVALID_ARGUMENT", "ent_ids must be non-empty positive integers")
    raw = input_path.read_bytes()
    if raw[:8] not in _GEOMETRY_TYPE_MAP:
        raise MapGISError("ERR_INVALID_ARGUMENT", "Unrecognized MapGIS file magic")
    shape_type = _GEOMETRY_TYPE_MAP[raw[:8]]
    if shape_type == "POLYGON":
        with Reader(input_path) as reader:
            gdf = reader.geodataframe
            active_ids = list(reader._polygon_active_ids)
            field_meta = reader._field_meta
        resolved_rows = resolve_ent_id_rows(gdf, ent_ids, slots=active_ids)
        rows = {row_idx for row_idx in resolved_rows if row_idx is not None}
        skipped = sum(1 for row_idx in resolved_rows if row_idx is None)
        deleted = len(rows)
        if not deleted:
            return {"deleted": 0, "skipped": skipped, "compacted": False}
        if compact and deleted == len(gdf):
            raise MapGISError("ERR_INVALID_ARGUMENT", "Cannot compact-delete all polygons from a .wp layer")
        data_start = struct.unpack_from("<i", raw, 12)[0]
        with input_path.open("rb") as fh:
            entries = list(_read_header_entries(fh, data_start, _HEADER_COUNT_PHYSICAL))
        if not compact:
            changed = bytearray(raw)
            topo_start, topo_size = entries[3]
            target_pids = {active_ids[row] for row in rows}
            for i in range(1, topo_size // 24):
                pos = topo_start + i * 24 + 8
                left, right = struct.unpack_from("<2i", changed, pos)
                struct.pack_into("<i", changed, pos, 0 if left in target_pids else left)
                struct.pack_into("<i", changed, pos + 4, 0 if right in target_pids else right)
            attr_start, attr_size = entries[_ATTR_HEADER_INDEX["POLYGON"]]
            if attr_size >= 348:
                fc, stored_count, rlen = struct.unpack_from("<hih", changed, attr_start + 322)
                records_start = attr_start + 348 + fc * _FIELD_DESCRIPTOR_STRUCT.size
                if rlen > 0 and records_start + stored_count * rlen <= attr_start + attr_size and changed[records_start] in (0, 1):
                    for pid in target_pids:
                        if 1 <= pid < stored_count:
                            changed[records_start + pid * rlen] = 0
            _backup_if_replacing(input_path, output_path)
            tmp_file = output_path.parent / f".{output_path.name}.{uuid.uuid4().hex}.tmp"
            try:
                tmp_file.write_bytes(changed)
                os.replace(tmp_file, output_path)
            finally:
                try:
                    tmp_file.unlink()
                except OSError:
                    pass
            return {"deleted": deleted, "skipped": skipped, "compacted": False}
        import geopandas as gpd
        from pymapgis.writer import write
        with Reader(input_path, read_graphic_params=True) as reader:
            source = reader.geodataframe.copy()
            field_meta = reader._field_meta
        kept_gdf = gpd.GeoDataFrame(source.drop(index=sorted(rows)).reset_index(drop=True), geometry="geometry", crs=source.crs)
        kept_gdf.attrs["mapgis_field_meta"] = field_meta
        _backup_if_replacing(input_path, output_path)
        tmp_file = output_path.parent / f".{output_path.name}.{uuid.uuid4().hex}.tmp.wp"
        try:
            write(kept_gdf, tmp_file, preserve_utm=True)
            os.replace(tmp_file, output_path)
        finally:
            try:
                tmp_file.unlink()
            except OSError:
                pass
        return {"deleted": deleted, "skipped": skipped, "compacted": True}

    with Reader(input_path) as reader:
        gdf = reader.geodataframe
        meta = reader._field_meta
    mask, _evidence = active_mask(input_path)
    resolved_rows = resolve_ent_id_rows(gdf, ent_ids, active_flags=mask)
    rows = {row_idx for row_idx in resolved_rows if row_idx is not None}
    skipped = sum(1 for row_idx in resolved_rows if row_idx is None)
    deleted = len(rows)
    if not deleted:
        return {"deleted": 0, "skipped": skipped, "compacted": False}

    data_start = struct.unpack_from("<i", raw, 12)[0]
    with input_path.open("rb") as fh:
        entries = list(_read_header_entries(fh, data_start, _HEADER_COUNT_PHYSICAL))
    record_size = 93 if shape_type == "POINT" else 57
    attr_index = _ATTR_HEADER_INDEX[shape_type]
    attr_start, attr_size = entries[attr_index]
    if not compact:
        changed = bytearray(raw)
        for row_idx in rows:
            pos = entries[0][0] + (row_idx + 1) * record_size
            if pos >= entries[0][0] + entries[0][1]:
                raise MapGISError("ERR_INVALID_ARGUMENT", "Malformed geometry record section")
            changed[pos] = 0
        if attr_size >= 348:
            field_count, stored_count, record_length = struct.unpack_from("<hih", changed, attr_start + 322)
            records_start = attr_start + 348 + field_count * _FIELD_DESCRIPTOR_STRUCT.size
            if record_length > 0 and records_start + stored_count * record_length <= attr_start + attr_size:
                if changed[records_start] in (0, 1):
                    for row_idx in rows:
                        attr_pos = records_start + (row_idx + 1) * record_length
                        changed[attr_pos] = 0
        if len(changed) >= 264:
            current_active = struct.unpack_from("<I", changed, 260)[0]
            struct.pack_into("<I", changed, 260, max(0, current_active - deleted))
        _backup_if_replacing(input_path, output_path)
        tmp_file = output_path.parent / f".{output_path.name}.{uuid.uuid4().hex}.tmp"
        try:
            tmp_file.write_bytes(changed)
            os.replace(tmp_file, output_path)
        finally:
            if tmp_file.exists():
                try:
                    tmp_file.unlink()
                except OSError:
                    pass
        return {"deleted": deleted, "skipped": skipped, "compacted": False}

    record_length = int(meta.get("record_length", 0))
    attr = bytearray(raw[attr_start:attr_start + attr_size])
    field_count = struct.unpack_from("<h", attr, 322)[0]
    records_base = 348 + field_count * _FIELD_DESCRIPTOR_STRUCT.size
    stored_count = struct.unpack_from("<i", attr, 324)[0]
    expected_end = records_base + record_length * stored_count
    if record_length <= 0 or expected_end > len(attr):
        raise MapGISError("ERR_INVALID_ARGUMENT", "Malformed attribute record section")
    new_stored_count = stored_count - deleted
    struct.pack_into("<i", attr, 324, new_stored_count)
    kept_attr = [bytes(attr[records_base + (row + 1) * record_length:records_base + (row + 2) * record_length])
                 for row in range(stored_count - 1) if row not in rows]
    sections = {i: raw[start:start + size] for i, (start, size) in enumerate(entries) if size}
    if shape_type == "POINT":
        point_count = entries[0][1] // 93 - 1
        sections[0] = raw[entries[0][0]:entries[0][0] + 93] + b"".join(
            raw[entries[0][0] + (row + 1) * 93:entries[0][0] + (row + 2) * 93]
            for row in range(point_count) if row not in rows
        )
        for index, stride, prefix in ((3, 32, 32), (4, 4, 4)):
            start, size = entries[index]
            if size == prefix + stride * point_count:
                sections[index] = raw[start:start + prefix] + b"".join(
                    raw[start + prefix + row * stride:start + prefix + (row + 1) * stride]
                    for row in range(point_count) if row not in rows
                )
    else:
        line_count = entries[0][1] // 57 - 1
        lines = bytearray(raw[entries[0][0]:entries[0][0] + 57])
        coord_start, coord_size = entries[1]
        coords = raw[coord_start:coord_start + coord_size]
        new_coords = bytearray(coords[:2])
        for row in range(line_count):
            if row in rows:
                continue
            rec = bytearray(raw[entries[0][0] + (row + 1) * 57:entries[0][0] + (row + 2) * 57])
            vertex_count = struct.unpack_from("<i", rec, 10)[0]
            old_offset = struct.unpack_from("<i", rec, 14)[0]
            byte_count = vertex_count * 16
            if old_offset < 2 or old_offset + byte_count > len(coords):
                raise MapGISError("ERR_INVALID_ARGUMENT", "Malformed line coordinate section")
            struct.pack_into("<i", rec, 14, len(new_coords))
            new_coords.extend(coords[old_offset:old_offset + byte_count])
            lines.extend(rec)
        sections[0], sections[1] = bytes(lines), bytes(new_coords)
    sections[attr_index] = bytes(attr[:records_base + record_length]) + b"".join(kept_attr) + bytes(attr[expected_end:])
    header_updated = bytearray(raw)
    if len(header_updated) >= 268:
        current_active = struct.unpack_from("<I", header_updated, 260)[0]
        struct.pack_into("<I", header_updated, 260, max(0, current_active - deleted))
        struct.pack_into("<I", header_updated, 264, new_stored_count)
    _backup_if_replacing(input_path, output_path)
    _rebuild_and_publish(bytes(header_updated), output_path, data_start, entries, sections)
    return {"deleted": deleted, "skipped": skipped, "compacted": True}


def update_native_attributes(
    input_path: Path,
    output_path: Path,
    updates: list[dict[str, Any]],
    *,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Update attribute values by ent_id (1-based physical slot or unique ID field) and save atomically."""
    with Reader(input_path) as reader:
        gdf = reader.geodataframe.copy()
        meta = dict(reader._field_meta)
        shape_type = str(reader.shapeType or "").upper()
        polygon_slots = list(reader._polygon_active_ids) if shape_type == "POLYGON" else None

    fields_by_name = {f["name"]: f for f in meta.get("fields", [])}
    record_length = int(meta.get("record_length", 0))
    if record_length <= 0 or not fields_by_name:
        raise MapGISError("ERR_INVALID_ARGUMENT", "Layer has no writable attribute table")

    mask, _evidence = active_mask(input_path)
    requested_ids = [int(item["ent_id"]) for item in updates]
    resolved_rows = resolve_ent_id_rows(
        gdf,
        requested_ids,
        slots=polygon_slots,
        active_flags=mask,
    )

    resolved_patches: list[tuple[int, dict[str, bytes]]] = []
    skipped = 0
    for item, row_idx in zip(updates, resolved_rows):
        if row_idx is None:
            skipped += 1
            continue
        field_bytes: dict[str, bytes] = {}
        for fname, fval in (item.get("fields") or {}).items():
            if fname not in fields_by_name:
                raise MapGISError(
                    "ERR_INVALID_ARGUMENT",
                    f"Unknown attribute field '{fname}'",
                    f"Available fields: {', '.join(sorted(fields_by_name))}",
                )
            field_bytes[fname] = _encode_field_value(fval, fields_by_name[fname])
        if field_bytes:
            resolved_patches.append((row_idx, field_bytes))

    if dry_run:
        return {
            "dry_run": True,
            "updated": len(resolved_patches),
            "skipped": skipped,
            "change_summary": f"Dry-run: {len(resolved_patches)} record(s) validated, {skipped} skipped; no file written.",
        }

    raw = bytearray(input_path.read_bytes())
    magic = bytes(raw[:8])
    if magic not in _GEOMETRY_TYPE_MAP:
        raise MapGISError("ERR_INVALID_ARGUMENT", "Unrecognized MapGIS file magic")
    shape_type = _GEOMETRY_TYPE_MAP[magic]
    data_start = struct.unpack_from("<i", raw, 12)[0]

    with input_path.open("rb") as fh:
        header_entries = _read_header_entries(fh, data_start, _HEADER_COUNT_PHYSICAL)
    attr_start, _ = header_entries[_ATTR_HEADER_INDEX[shape_type]]
    field_count = struct.unpack_from("<h", raw, attr_start + 322)[0]
    records_base = attr_start + 348 + field_count * _FIELD_DESCRIPTOR_STRUCT.size + record_length

    for row_idx, field_bytes in resolved_patches:
        phys_idx = (polygon_slots[row_idx] - 1) if polygon_slots is not None else row_idx
        rec_start = records_base + phys_idx * record_length
        for fname, encoded in field_bytes.items():
            offset = int(fields_by_name[fname]["offset"])
            pos = rec_start + offset
            if pos + len(encoded) > len(raw):
                raise MapGISError("ERR_INTERNAL", f"Attribute write out of bounds at offset {pos}")
            raw[pos : pos + len(encoded)] = encoded

    _backup_if_replacing(input_path, output_path)
    tmp_file = output_path.parent / f".{output_path.name}.{uuid.uuid4().hex}.tmp"
    try:
        tmp_file.write_bytes(raw)
        os.replace(tmp_file, output_path)
    finally:
        if tmp_file.exists():
            try:
                tmp_file.unlink()
            except OSError:
                pass

    return {
        "dry_run": False,
        "updated": len(resolved_patches),
        "skipped": skipped,
        "change_summary": f"Updated {len(resolved_patches)} record(s) in {output_path.name} ({skipped} skipped).",
    }
