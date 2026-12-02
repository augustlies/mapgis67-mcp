"""Pure-Python binary attribute writer for MapGIS 6.x/67 (.wt/.wl/.wp) files."""

from __future__ import annotations

import datetime as dt
import os
import struct
import uuid
from pathlib import Path
from typing import Any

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

from .errors import MapGISError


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


def update_native_attributes(
    input_path: Path,
    output_path: Path,
    updates: list[dict[str, Any]],
    *,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Update attribute values by ent_id (1-based record index or ID field) and save atomically."""
    with Reader(input_path) as reader:
        gdf = reader.geodataframe.copy()
        meta = dict(reader._field_meta)

    fields_by_name = {f["name"]: f for f in meta.get("fields", [])}
    record_length = int(meta.get("record_length", 0))
    if record_length <= 0 or not fields_by_name:
        raise MapGISError("ERR_INVALID_ARGUMENT", "Layer has no writable attribute table")

    # Map ent_id -> 0-based row index in gdf (prefer integer ID column if present, else 1-based index)
    id_to_row: dict[int, int] = {}
    has_id_col = "ID" in gdf.columns
    for row_idx in range(len(gdf)):
        id_to_row[row_idx + 1] = row_idx
        if has_id_col:
            val = gdf.iloc[row_idx]["ID"]
            try:
                if val is not None and int(val) >= 0:
                    id_to_row.setdefault(int(val), row_idx)
            except (TypeError, ValueError):
                pass

    resolved_patches: list[tuple[int, dict[str, bytes]]] = []
    skipped = 0
    for item in updates:
        ent_id = int(item["ent_id"])
        row_idx = id_to_row.get(ent_id)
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
        rec_start = records_base + row_idx * record_length
        for fname, encoded in field_bytes.items():
            offset = int(fields_by_name[fname]["offset"])
            pos = rec_start + offset
            if pos + len(encoded) > len(raw):
                raise MapGISError("ERR_INTERNAL", f"Attribute write out of bounds at offset {pos}")
            raw[pos : pos + len(encoded)] = encoded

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
