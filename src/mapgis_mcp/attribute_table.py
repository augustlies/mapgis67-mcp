"""WAT1 self-describing plain-text dialect (not the unverified official WAT).

UTF-8 with LF lines: WAT1, fields=<n>, n TAB-separated definitions
(name, str/uint8/uint16/int32/f32/f64/date, length, decimals), records=<m>,
then m TAB-separated records. Backslash, TAB and LF escape as \\\\, \\t,
and \\n. Empty strings stay empty; None/pandas NA serialize as literal null,
which reads back as None. Other values read as strings. Names are escaped
the same way as values. Invalid metadata or row widths are rejected.
Writes stage to a hidden sibling and publish with os.replace.
"""

import math
import os
import struct
import tempfile
import unicodedata
from datetime import date
from pathlib import Path

import pandas as pd

from .errors import MapGISError

WAT_MARKER = "WAT1"
_FIELD_TYPES = ("str", "uint8", "uint16", "int32", "f32", "f64", "date")


def _invalid(message: str, hint: str = "") -> MapGISError:
    return MapGISError("ERR_INVALID_ARGUMENT", message, hint)


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")


def _unescape(value: str) -> str:
    result = []
    index = 0
    while index < len(value):
        if value[index] == "\\" and index + 1 < len(value):
            index += 1
            result.append({"t": "\t", "n": "\n", "\\": "\\"}.get(value[index], "\\" + value[index]))
        else:
            result.append(value[index])
        index += 1
    return "".join(result)


def _is_null(value: object) -> bool:
    return value is None or bool(pd.isna(value))


def read_wat(path: str | Path) -> tuple[list[dict], list[list[str | None]]]:
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise _invalid(f"Unable to read WAT file: {exc}") from None
    if not lines or lines[0] != WAT_MARKER:
        raise MapGISError("ERR_UNSUPPORTED_FORMAT", "Not a WAT1 plain-text table", "Provide a WAT1 file or convert from Excel with mapgis_excel_convert.")
    try:
        if len(lines) < 2 or not lines[1].startswith("fields="):
            raise ValueError("missing fields declaration")
        field_count = int(lines[1][7:])
        if field_count < 0 or len(lines) < 2 + field_count + 1:
            raise ValueError("invalid fields count")
        fields = []
        for line in lines[2:2 + field_count]:
            parts = line.split("\t")
            if len(parts) != 4:
                raise ValueError("invalid field definition")
            name, kind, length, decimals = parts
            name = _unescape(name)
            if not name or kind not in _FIELD_TYPES:
                raise ValueError("empty field name or unsupported type")
            fields.append({"name": name, "type": kind, "length": int(length), "decimals": int(decimals)})
        record_line = lines[2 + field_count]
        if not record_line.startswith("records="):
            raise ValueError("missing records declaration")
        record_count = int(record_line[8:])
        if record_count < 0 or len(lines) != 3 + field_count + record_count:
            raise ValueError("record count mismatch")
        rows = []
        for line in lines[3 + field_count:]:
            values = line.split("\t")
            if len(values) != field_count:
                raise ValueError("row field count mismatch")
            rows.append([None if value == "null" else _unescape(value) for value in values])
        return fields, rows
    except (ValueError, IndexError):
        raise _invalid("Malformed WAT1 table") from None


def write_wat(path: str | Path, fields: list[dict], rows: list[list[str]]) -> None:
    normalized_fields = []
    for field in fields:
        name, kind = str(field.get("name") or ""), str(field.get("type", ""))
        if not name or kind not in _FIELD_TYPES:
            raise _invalid("Field names must be non-empty and field types must be supported")
        normalized_fields.append((name, kind, int(field.get("length", 0)), int(field.get("decimals", 0))))
    lines = [WAT_MARKER, f"fields={len(normalized_fields)}"]
    lines.extend("\t".join((_escape(name), kind, str(length), str(decimals))) for name, kind, length, decimals in normalized_fields)
    lines.append(f"records={len(rows)}")
    for row in rows:
        if len(row) != len(normalized_fields):
            raise _invalid("Row field count does not match table fields")
        lines.append("\t".join("null" if _is_null(value) else _escape(str(value)) for value in row))
    output = Path(path)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=output.parent, prefix=f".{output.name}.", suffix=".tmp", delete=False) as stream:
            temp_path = Path(stream.name)
            stream.write("\n".join(lines) + "\n")
        os.replace(temp_path, output)
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink()


def read_wb(path: str | Path) -> tuple[list[dict], list[list[str | None]]]:
    """Read a MapGIS .WB table using compact, descriptor-relative records.

    记录数取自 `u32@+324`。
    占位记录 = 首字节状态标记之后的数据字节全为 0x00；判定在解码前按原始字节做，字段值恰好全为零的真实记录不会被跳过。
    """
    def unsupported(message: str) -> MapGISError:
        return MapGISError(
            "ERR_UNSUPPORTED_FORMAT", f"MapGIS .WB: {message}",
            "Provide a valid .WB table or export it as plain-text .WAT (\u660e\u7801\u8868).",
        )

    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise unsupported(f"file read failed: {exc}") from None
    if len(data) < 1113:
        raise unsupported("file size validation failed: fewer than 1113 bytes")
    if data[:8] != b"WMAP`D28":
        raise unsupported("magic validation failed: expected WMAP`D28")
    index_start = struct.unpack_from("<i", data, 12)[0]
    if index_start < 16 or index_start + 160 > len(data):
        raise unsupported("index table bounds validation failed")
    attribute = None
    for slot in range(16):
        start, length, marker = struct.unpack_from("<IIH", data, index_start + slot * 10)
        if start == 0:
            continue
        if marker != 0xffff or start < 16 or start + length > len(data):
            raise unsupported(f"segment {slot} bounds or marker validation failed")
        if length >= 324 and 1 <= struct.unpack_from("<H", data, start + 322)[0] <= 200:
            attribute = data[start:start + length]
            break
    if attribute is None:
        raise unsupported("attribute segment / field_count validation failed: expected 1..200")
    field_count = struct.unpack_from("<H", attribute, 322)[0]
    if len(attribute) < 348:
        raise unsupported("attribute header truncated")
    record_count = struct.unpack_from("<I", attribute, 324)[0]
    record_len = struct.unpack_from("<I", attribute, 328)[0]
    if record_len == 0 or record_len > len(attribute):
        raise unsupported(f"record_len validation failed: {record_len}")
    record_start = 348 + field_count * 39
    if record_start > len(attribute):
        raise unsupported("field descriptor bounds validation failed")
    if record_start + record_count * record_len > len(attribute):
        raise unsupported(f"record area exceeds file bounds: count={record_count} len={record_len}")
    formats = {1: "<B", 2: "<h", 3: "<i", 4: "<f", 5: "<d", 6: "<hBB"}
    fields = []
    for field_index in range(field_count):
        raw_name, type_code, offset, length, decimals = struct.unpack_from(
            "<20sBi2xh4xh4x", attribute, 348 + field_index * 39,
        )
        try:
            name = raw_name.split(b"\0", 1)[0].decode("gb18030", errors="strict")
        except UnicodeError:
            raise unsupported(f"field {field_index} name GB18030 decoding failed") from None
        if type_code not in range(7):
            raise unsupported(f"field {name!r}: unsupported type_code {type_code}")
        width = 1 if type_code == 0 else struct.calcsize(formats[type_code])
        if offset < 0 or offset + width > record_len:
            raise unsupported(f"field {name!r}: offset {offset} exceeds record_len {record_len}")
        fields.append({"name": name, "type": _FIELD_TYPES[type_code], "length": length,
                       "decimals": decimals, "offset": offset, "type_code": type_code})
    rows = []
    nonfinite = {}
    for record_index in range(record_count):
        start = record_start + record_index * record_len
        record = attribute[start:start + record_len]
        if record[1:].strip(b"\x00") == b"":
            continue  # status marker byte + all-zero data area: placeholder record
        row = []
        for field in fields:
            name, offset, type_code = field["name"], field["offset"], field["type_code"]
            if type_code == 0:
                try:
                    value = record[offset:].split(b"\0", 1)[0].decode("gb18030", errors="strict")
                except UnicodeError:
                    raise unsupported(f"field {name!r}, row {record_index + 1}: GB18030 decoding failed") from None
                if "\ufffd" in value or any(unicodedata.category(char) == "Cc" and char != "\t" for char in value):
                    raise unsupported(f"field {name!r}: layout hypothesis failed (replacement/control character)")
            else:
                decoded = struct.unpack_from(formats[type_code], record, offset)
                if type_code == 6:
                    try:
                        value = date(*decoded).isoformat()
                    except ValueError:
                        raise unsupported(f"field {name!r}, row {record_index + 1}: invalid date") from None
                elif type_code in (4, 5) and not math.isfinite(decoded[0]):
                    value = None
                    nonfinite[name] = nonfinite.get(name, 0) + 1
                else:
                    value = str(decoded[0])
            row.append(value)
        rows.append(row)
    if nonfinite:
        raise unsupported(f"NaN/Inf validation failed for fields: {nonfinite}")
    for field_index, field in enumerate(fields):
        if rows and field["type_code"] == 0 and all(row[field_index] in (None, "") for row in rows):
            if any(value not in (None, "") for row in rows for column, value in enumerate(row) if column != field_index):
                raise unsupported(f"field {field['name']!r}: layout hypothesis failed (all string values empty)")
    return fields, rows


def read_table(path: str | Path) -> tuple[list[dict], list[list[str | None]]]:
    suffix = Path(path).suffix.lower()
    if suffix == ".wat":
        return read_wat(path)
    if suffix == ".wb":
        return read_wb(path)
    raise _invalid("Attribute tables must use .wat or .wb suffix")
