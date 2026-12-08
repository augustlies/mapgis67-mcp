from __future__ import annotations

import hashlib
import shutil
import struct
from pathlib import Path

import pytest

from mapgis_mcp.attribute_table import read_table, read_wat, read_wb, write_wat
from mapgis_mcp.errors import MapGISError


SAMPLE_ROOT = Path("D:/GIS/mapgis67/sample")
RIVERS = SAMPLE_ROOT / "\u5b9e\u9a8c9" / "\u6cb3\u6d41\u5c5e\u6027.WB"
XYZ = SAMPLE_ROOT / "N_xyz60.wb"
LINES = SAMPLE_ROOT / "N_lin60.wb"


@pytest.mark.skipif(not RIVERS.is_file(), reason="River .WB sample unavailable")
def test_real_rivers():
    fields, rows = read_wb(RIVERS)
    assert len(fields) == 4
    assert [field["name"] for field in fields] == ["ID", "\u540d\u79f0", "\u7a7f\u8d8a\u7701\u4efd", "\u4ee3\u7801"]
    assert len(rows) == 4
    assert [row[0] for row in rows] == ["1", "2", "3", "4"]
    assert [row[1] for row in rows] == ["\u9ec4\u6cb3", "\u957f\u6c5f", "\u73e0\u6c5f", "\u6c49\u6c5f"]
    assert all(row[1] for row in rows)
    assert len([r for r in rows if r[0] == "0"]) == 0


@pytest.mark.skipif(not RIVERS.is_file(), reason="River .WB sample unavailable")
@pytest.mark.parametrize("record_index,sentinel,expected_count", [(1, 1, 4), (2, 0, 3)])
def test_raw_placeholder_detection(tmp_path, record_index, sentinel, expected_count):
    before = hashlib.sha256(RIVERS.read_bytes()).hexdigest()
    try:
        path = Path(shutil.copyfile(RIVERS, tmp_path / "placeholder.wb"))
        fields, _ = read_wb(path)
        data = bytearray(path.read_bytes())
        index_start = struct.unpack_from("<i", data, 12)[0]
        attr_start = struct.unpack_from("<I", data, index_start)[0]
        field_count = struct.unpack_from("<H", data, attr_start + 322)[0]
        record_len = struct.unpack_from("<I", data, attr_start + 328)[0]
        start = attr_start + 348 + field_count * 39 + record_index * record_len
        assert all(field["offset"] + max(field["length"], 8) <= record_len - 1 for field in fields)
        data[start:start + record_len] = b"\x01" + b"\x00" * (record_len - 1)
        data[start + record_len - 1] = sentinel
        path.write_bytes(data)
        _, rows = read_wb(path)
        assert len(rows) == expected_count
        if sentinel:
            assert ["0", "", "0.0", ""] in rows
    finally:
        assert hashlib.sha256(RIVERS.read_bytes()).hexdigest() == before


@pytest.mark.skipif(not XYZ.is_file(), reason="Point .WB sample unavailable")
def test_real_xyz():
    fields, rows = read_wb(XYZ)
    assert len(fields) == 6
    assert len(rows) == 6  # 7 records minus the all-empty placeholder
    names = [field["name"] for field in fields]
    id_column, point_column = names.index("ID"), names.index("\u672c\u70b9\u53f7")
    assert all(row[id_column] is not None for row in rows)
    point_names = [row[point_column] for row in rows if row[point_column]]
    assert point_names
    assert all(value.startswith("J") for value in point_names)


@pytest.mark.skipif(not LINES.is_file(), reason="Line .WB sample unavailable")
def test_real_lines():
    fields, rows = read_wb(LINES)
    assert len(fields) >= 3
    assert len(rows) == 9  # 10 records minus the all-empty placeholder


@pytest.mark.skipif(not RIVERS.is_file(), reason="River .WB sample unavailable")
@pytest.mark.parametrize("damage", ["magic", "field_count", "record_len", "truncate"])
def test_damaged_sample(tmp_path, damage):
    path = Path(shutil.copyfile(RIVERS, tmp_path / "damaged.wb"))
    data = bytearray(path.read_bytes())
    index_start = struct.unpack_from("<i", data, 12)[0]
    attr_start, attr_length = struct.unpack_from("<II", data, index_start)
    if damage == "magic":
        data[:8] = b"BADMAGIC"
    elif damage == "field_count":
        struct.pack_into("<H", data, attr_start + 322, 0)
    elif damage == "record_len":
        struct.pack_into("<I", data, attr_start + 328, 0)
    elif damage == "truncate":
        field_count = struct.unpack_from("<H", data, attr_start + 322)[0]
        record_len = struct.unpack_from("<I", data, attr_start + 328)[0]
        records_base = attr_start + 348 + field_count * 39
        data = data[:records_base + record_len * 2]
    path.write_bytes(data)
    with pytest.raises(MapGISError) as caught:
        read_wb(path)
    assert caught.value.code == "ERR_UNSUPPORTED_FORMAT"


@pytest.mark.skipif(not RIVERS.is_file(), reason="River .WB sample unavailable")
def test_wb_dispatch():
    assert read_table(RIVERS) == read_wb(RIVERS)


def test_wat_roundtrip(tmp_path):
    source, output = tmp_path / "one.wat", tmp_path / "two.wat"
    fields = [{"name": "\u540d\u79f0", "type": "str", "length": 30, "decimals": 0},
              {"name": "\u6570\u5b57", "type": "f64", "length": 30, "decimals": 0}]
    rows = [["\u4e2d\u6587\\\u8def\u5f84\t\u5236\u8868\n\u6362\u884c", "1.25"], ["", None], [None, "2.5"]]
    write_wat(source, fields, rows)
    assert read_table(source) == read_wat(source) == (fields, rows)
    write_wat(output, *read_table(source))
    assert source.read_bytes() == output.read_bytes()
    assert b"\r\n" not in source.read_bytes()


@pytest.mark.parametrize("path", [RIVERS, XYZ, LINES], ids=["rivers", "xyz", "lines"])
def test_sample_read_only(path):
    if not path.is_file():
        pytest.skip("Real .WB sample unavailable")
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    try:
        read_wb(path)
    finally:
        assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def make_wb(tmp_path, type_code=3, payload=None, offset=1):
    record_len = 16
    attr_start = 817
    segment_len = 348 + 39 + record_len + 3
    data = bytearray(attr_start + segment_len)
    data[:8] = b"WMAP`D28"
    struct.pack_into("<i", data, 12, 657)
    struct.pack_into("<IIH", data, 657, attr_start, segment_len, 0xffff)
    struct.pack_into("<H", data, attr_start + 322, 1)
    struct.pack_into("<I", data, attr_start + 324, 1)
    struct.pack_into("<I", data, attr_start + 328, record_len)
    struct.pack_into("<20sBi2xh4xh4x", data, attr_start + 348, b"VALUE", type_code, offset, 15, 0)
    if payload is not None and 0 <= offset < record_len:
        start = attr_start + 387 + offset
        data[start:start + len(payload)] = payload
    path = tmp_path / "synthetic.wb"
    path.write_bytes(data)
    return path


@pytest.mark.parametrize("type_code,payload,expected", [
    (0, b"hello\tworld", "hello\tworld"), (1, struct.pack("<B", 255), "255"),
    (2, struct.pack("<h", -123), "-123"), (3, struct.pack("<i", -123456), "-123456"),
    (4, struct.pack("<f", 1.25), "1.25"), (5, struct.pack("<d", 31), "31.0"),
    (6, struct.pack("<hBB", 2024, 2, 29), "2024-02-29"),
])
def test_field_types_and_trailing_bytes(tmp_path, type_code, payload, expected):
    fields, rows = read_wb(make_wb(tmp_path, type_code, payload))
    assert fields == [{"name": "VALUE", "type": ("str", "uint8", "uint16", "int32", "f32", "f64", "date")[type_code],
                       "length": 15, "decimals": 0, "offset": 1, "type_code": type_code}]
    assert rows == [[expected]]


@pytest.mark.parametrize("type_code,payload,offset,message", [
    (7, None, 1, "type_code 7"), (3, None, -1, "offset -1"),
    (5, None, 12, "offset 12"), (0, None, 16, "offset 16"),
    (0, b"\xff", 1, "GB18030"), (0, b"\x01", 1, "control character"),
    (0, "\ufffd".encode("gb18030"), 1, "replacement/control"),
    (4, struct.pack("<f", float("nan")), 1, "NaN/Inf"),
    (5, struct.pack("<d", float("inf")), 1, "NaN/Inf"),
    (6, struct.pack("<hBB", 2024, 2, 30), 1, "invalid date"),
])
def test_bad_fields(tmp_path, type_code, payload, offset, message):
    with pytest.raises(MapGISError) as caught:
        read_wb(make_wb(tmp_path, type_code, payload, offset))
    assert caught.value.code == "ERR_UNSUPPORTED_FORMAT"
    assert "VALUE" in caught.value.message
    assert message in caught.value.message


@pytest.mark.skipif(not RIVERS.is_file(), reason="River .WB sample unavailable")
def test_empty_string_column_gate(tmp_path):
    path = Path(shutil.copyfile(RIVERS, tmp_path / "empty_names.wb"))
    data = bytearray(path.read_bytes())
    index_start = struct.unpack_from("<i", data, 12)[0]
    attr_start = struct.unpack_from("<I", data, index_start)[0]
    field_count, record_count, record_len = struct.unpack_from("<HII", data, attr_start + 322)
    records_base = attr_start + 348 + field_count * 39
    for record_index in range(record_count):
        start = records_base + record_index * record_len
        data[start + 5:start + record_len] = b"\x00" * (record_len - 5)
    path.write_bytes(data)
    with pytest.raises(MapGISError, match="layout hypothesis failed.*all string values empty") as caught:
        read_wb(path)
    assert caught.value.code == "ERR_UNSUPPORTED_FORMAT"
