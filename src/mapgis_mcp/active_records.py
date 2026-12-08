from __future__ import annotations

import struct
from pathlib import Path

from pymapgis.reader import _ATTR_HEADER_INDEX

from .errors import MapGISError

ERR_INCONSISTENT_ACTIVE_FLAGS = "ERR_INCONSISTENT_ACTIVE_FLAGS"
_MAGIC_KIND = {b"WMAP`D21": "line", b"WMAP`D22": "point", b"WMAP`D23": "region"}
_RECORD_LENGTH = {".wl": 57, ".wt": 93}
_KIND_SUFFIX = {"line": ".wl", "point": ".wt"}


def _invalid(path: Path, message: str) -> MapGISError:
    return MapGISError("ERR_INVALID_ARGUMENT", f"Invalid MapGIS active-record layout in '{path.name}': {message}")


def _inconsistent(path: Path, message: str) -> MapGISError:
    return MapGISError(ERR_INCONSISTENT_ACTIVE_FLAGS, f"{path.name}: {message}")


def active_mask(path: str | Path) -> tuple[list[bool] | None, dict]:
    """Return active feature flags aligned with pymapgis reader order."""
    source = Path(path)
    data = source.read_bytes()
    kind = _MAGIC_KIND.get(data[:8])
    if kind is None:
        kind = {".wl": "line", ".wt": "point", ".wp": "region"}.get(source.suffix.lower())
    if kind is None:
        raise _invalid(source, "unrecognized geometry type")
    if len(data) < 264:
        raise _invalid(source, "file is too short to contain the active-record header")
    header_active = struct.unpack_from("<I", data, 260)[0]
    if kind == "region":
        return None, {"kind": "region", "polygon_inferred": True, "header_active": header_active,
                      "warnings": ["polygon active-id rule not verified; using reader order"]}

    geometry_record_length = _RECORD_LENGTH[_KIND_SUFFIX[kind]]
    header_table_start = struct.unpack_from("<I", data, 12)[0]
    index_count, index_record_length = 16, 10
    if header_table_start + index_count * index_record_length > len(data):
        raise _invalid(source, "section index table is truncated")
    sections = [struct.unpack_from("<2i", data, header_table_start + i * index_record_length)
                for i in range(index_count)]
    if any(start < 0 or size < 0 for start, size in sections):
        raise _invalid(source, "section index contains a negative range")

    attr_start, attr_size = sections[_ATTR_HEADER_INDEX[kind.upper()]]
    if attr_start + attr_size > len(data) or attr_size < 328:
        raise _invalid(source, "attribute section is truncated")
    field_count, record_count, attribute_record_length = struct.unpack_from("<hih", data, attr_start + 322)
    if field_count < 0 or record_count < 1 or attribute_record_length <= 0:
        raise _invalid(source, "attribute record header has invalid counts or length")
    attribute_records_start = attr_start + 348 + field_count * 39
    attribute_records_end = attribute_records_start + record_count * attribute_record_length
    if attribute_records_end > attr_start + attr_size or attribute_records_end > len(data):
        raise _invalid(source, "attribute records exceed their section")

    geometry_sections = [(start, size) for start, size in sections
                         if size % record_count == 0 and size // record_count == geometry_record_length]
    if len(geometry_sections) != 1:
        raise _invalid(source, f"expected one {geometry_record_length}-byte geometry section, found {len(geometry_sections)}")
    geometry_start, geometry_size = geometry_sections[0]
    if geometry_start + geometry_size > len(data):
        raise _invalid(source, "geometry records exceed the file")

    geometry_flags = [data[geometry_start + i * geometry_record_length] for i in range(1, record_count)]
    attribute_flags = [data[attribute_records_start + i * attribute_record_length] for i in range(1, record_count)]
    for index, flags in enumerate(zip(geometry_flags, attribute_flags), start=1):
        for flag in flags:
            if flag not in (0, 1):
                raise _inconsistent(source, f"record {index} has invalid active flag {flag}")
    for index, (geometry_flag, attribute_flag) in enumerate(zip(geometry_flags, attribute_flags), start=1):
        if geometry_flag != attribute_flag:
            raise _inconsistent(source, f"record {index} geometry/attribute active flags disagree ({geometry_flag} != {attribute_flag})")

    geometry_active, attribute_active = sum(geometry_flags), sum(attribute_flags)
    if geometry_active != header_active:
        raise _inconsistent(source, f"geometry active count {geometry_active}, attribute active count {attribute_active}, header active count {header_active}")
    return [bool(flag) for flag in geometry_flags], {
        "kind": kind, "record_count": record_count, "geometry_active": geometry_active,
        "attribute_active": attribute_active, "header_active": header_active,
        "polygon_inferred": False, "warnings": [],
    }
