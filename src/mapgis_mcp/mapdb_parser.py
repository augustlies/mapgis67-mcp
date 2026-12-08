"""Read-only .DBS inspection using only blueprint v1 confirmed offsets C1–C11."""
from __future__ import annotations

import hashlib
import struct
from pathlib import Path
from typing import Any

from .errors import MapGISError

DBS_MAGIC = bytes.fromhex("574d415061443247")
_EMBEDDED_MAGIC = b"WMAP`D23"


def _unsupported(detail: str) -> MapGISError:
    return MapGISError(
        "ERR_UNSUPPORTED_FORMAT", "Not a MapGIS .DBS library",
        f"{detail}; only blueprint v1 confirmed layouts are supported.",
    )


def _c_string(raw: bytes, label: str) -> str:
    end = raw.find(b"\x00")
    if end < 0:
        raise _unsupported(f"{label}: missing C-string terminator")
    try:
        return raw[:end].decode("gb18030", errors="strict")
    except UnicodeDecodeError as exc:
        raise _unsupported(f"{label}: invalid GB18030") from exc


def _is_binary_span(block: bytes) -> bool:
    # This is only an anomaly gate, never a record-type or x86-layout assertion.
    try:
        text = block.decode("gb18030", errors="strict")
    except UnicodeDecodeError:
        return True
    return any((ord(char) < 32 and char not in "\x00\t\r\n") or ord(char) == 127
               for char in text)


def inspect_dbs(path: str | Path) -> dict[str, Any]:
    """只读解析 .DBS；按蓝图 C1–C11 写死偏移，I1–I10 标 inferred。"""
    try:
        source = Path(path)
        data = source.read_bytes()  # One complete input snapshot for all parsing.
    except (OSError, ValueError, TypeError) as exc:
        raise MapGISError("ERR_INVALID_ARGUMENT", f"Cannot read .DBS: {path}", str(exc)) from exc
    before_sha = hashlib.sha256(data).hexdigest()
    size = len(data)
    if size < 2136 or data[:8] != DBS_MAGIC:
        raise _unsupported("Expected at least 2136 bytes and the confirmed 8-byte signature")

    header_const = struct.unpack_from("<H", data, 12)[0]
    path_ptr = struct.unpack_from("<I", data, 2060)[0]
    layer_ptr = struct.unpack_from("<I", data, 2068)[0]
    embedded_ptr = struct.unpack_from("<I", data, 2076)[0]
    embedded_len = struct.unpack_from("<I", data, 2080)[0]
    sections = [
        {"index": index, "start": start, "len": length}
        for index, (start, length) in enumerate(struct.iter_unpack("<II", data[2100:2132]))
    ]
    warnings: list[str] = []

    if layer_ptr + 2 > size:
        raise _unsupported("Layer class pointer outside file; 层类表尾部未落在 WMAP`D23")
    count = struct.unpack_from("<H", data, layer_ptr)[0]
    if count == 0:
        raise _unsupported("Layer class count is zero")
    if (layer_ptr + 2 + count * 239 != embedded_ptr
            or embedded_ptr + 8 > size
            or data[embedded_ptr:embedded_ptr + 8] != _EMBEDDED_MAGIC):
        raise _unsupported("层类表尾部未落在 WMAP`D23")
    layer_classes = []
    for index in range(count):
        offset = layer_ptr + 2 + index * 239
        layer_classes.append({
            "name": _c_string(data[offset:offset + 239], f"Layer class {index}"),
            "index": index, "offset": offset, "inferred_extra": True,
        })

    if embedded_len < 8 or embedded_ptr + embedded_len != sections[0]["start"]:
        raise _unsupported("Embedded block end does not equal section S0 start")
    for index, section in enumerate(sections):
        end = section["start"] + section["len"]
        if end > size:
            raise _unsupported(f"Section S{index} extends past EOF")
        if index < 3 and end != sections[index + 1]["start"]:
            raise _unsupported(f"Section S{index} end does not equal next start")
    if (sections[3]["start"] + sections[3]["len"] != size
            or struct.unpack_from("<I", data, 2132)[0] != size):
        raise _unsupported("Section table end / u32@2132 does not equal file length")

    rows_start = sections[2]["start"]
    row_count, remainder = divmod(sections[2]["len"], 54)
    if remainder:
        warnings.append(f"Section S2 has {remainder} trailing bytes outside 54-byte file rows")
    file_rows = []
    for index in range(row_count):
        offset = rows_start + index * 54
        file_rows.append({
            "index": index,
            "filename": _c_string(data[offset:offset + 34], f"File row {index}"),
            "metadata_hex": data[offset + 34:offset + 54].hex(),
            "metadata_inferred": True,
        })

    spans, remainder = divmod(sections[1]["len"], 128)
    if spans == 0:
        raise _unsupported("Section S1 has zero 128-byte spans")
    if remainder:
        warnings.append(f"Section S1 has {remainder} trailing bytes outside 128-byte spans")
    sheet_spans = []
    for index in range(spans):
        offset = sections[1]["start"] + index * 128
        block = data[offset:offset + 128]
        sheet_spans.append({
            "index": index, "offset": offset,
            "head_ascii": "".join(chr(byte) if 32 <= byte <= 126 else f"\\x{byte:02x}"
                                  for byte in block[:24]),
            "inferred": True,
            "anomaly": "binary" if _is_binary_span(block) else None,
        })  # A1: retain stride and raw preview, skip all semantic interpretation.

    data_root = None
    if path_ptr >= size:
        warnings.append(f"Data root pointer {path_ptr} is outside file")
    else:
        try:
            data_root = {"value": _c_string(data[path_ptr:], "Data root"), "offset": path_ptr}
        except MapGISError as exc:
            warnings.append(exc.hint)

    result = {
        "dbs_path": str(path), "size": size, "sha256": before_sha,
        "magic_hex": data[:8].hex(),
        "header": {"header_const": {"value": header_const, "inferred": True}},
        "data_root": data_root, "layer_classes": layer_classes,
        "embedded_block": {"ptr": embedded_ptr, "len": embedded_len,
                           "magic": _EMBEDDED_MAGIC.decode("ascii"), "inferred": True},
        "sections": sections, "file_rows": file_rows, "sheet_spans": sheet_spans,
        "inferred": [
            "header.header_const", "signature_byte_9_membership", "layer_record_extra",
            "file_row_metadata", "sheet_span_semantics", "section_S0_use",
            "section_S3_field_block", "分幅参数(比例尺/坐标系/图幅范围)未定位",
            "WMAP`D23 内部布局", "224B_version_difference_attribution",
        ],
        "warnings": warnings,
    }
    # Re-hash the actual file, not the immutable snapshot, without another read_bytes().
    try:
        with source.open("rb") as stream:
            after_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    except OSError as exc:
        raise MapGISError("ERR_INTERNAL", "Cannot verify .DBS read-only SHA256", str(exc)) from exc
    if before_sha != after_sha:
        raise MapGISError("ERR_INTERNAL", ".DBS SHA256 changed during read-only inspection")
    return result
