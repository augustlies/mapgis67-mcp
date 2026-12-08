from __future__ import annotations

import hashlib
import math
from datetime import datetime

import pandas as pd
import pytest
from openpyxl import Workbook, load_workbook

from mapgis_mcp.analysis import excel_convert
from mapgis_mcp.attribute_table import read_table, read_wat, write_wat
from mapgis_mcp.errors import MapGISError


def fields(*kinds):
    return [{"name": name, "type": kind, "length": 30, "decimals": 0} for name, kind in kinds]


def excel_rows(path):
    workbook = load_workbook(path)
    try:
        return list(workbook.active.values)
    finally:
        workbook.close()


def test_wat_byte_roundtrip(tmp_path):
    source, output = tmp_path / "one.wat", tmp_path / "two.wat"
    metadata = fields(("名称", "str"), ("数字", "f64"))
    write_wat(source, metadata, [["中文\\路径\t制表\n换行", "1.25"], ["", None], [pd.NA, "2.5"]])
    parsed_fields, rows = read_wat(source)
    assert rows == [["中文\\路径\t制表\n换行", "1.25"], ["", None], [None, "2.5"]]
    write_wat(output, parsed_fields, rows)
    assert source.read_bytes() == output.read_bytes()
    assert b"\r\n" not in source.read_bytes()


def test_export(tmp_path):
    source, output = tmp_path / "one.wat", tmp_path / "one.xlsx"
    write_wat(source, fields(("名称", "str"), ("数量", "int32"), ("小数", "f64")), [["黄河", "1", "1.25"], [None, "2", "2.5"]])
    result = excel_convert("export", source, output)
    assert (result["fields"], result["rows"]) == (3, 2)
    assert excel_rows(output) == [("名称", "数量", "小数"), ("黄河", 1, 1.25), (None, 2, 2.5)]


def test_export_trailing_null_row(tmp_path):
    source, output = tmp_path / "null.wat", tmp_path / "null.xlsx"
    write_wat(source, fields(("名称", "str")), [["黄河"], [None]])
    excel_convert("export", source, output)
    assert excel_rows(output) == [("名称",), ("黄河",), (None,)]


def test_import_roundtrip(tmp_path):
    source, table, output = tmp_path / "one.xlsx", tmp_path / "one.wat", tmp_path / "two.xlsx"
    workbook = Workbook()
    workbook.active.append(["名称", "数量", "小数", "日期", "空值"])
    workbook.active.append(["黄河", 1, 1.25, datetime(2026, 12, 8), None])
    workbook.active.append(["长江", 2, 2.5, None, "文字"])
    workbook.save(source)
    workbook.close()
    excel_convert("auto", source, table)
    metadata, rows = read_wat(table)
    assert [field["type"] for field in metadata] == ["str", "int32", "f64", "date", "str"]
    assert rows[0][3] == "2026-12-08"
    excel_convert("auto", table, output)
    expected = excel_rows(source)
    actual = excel_rows(output)
    for expected_row, actual_row in zip(expected, actual):
        for first, second in zip(expected_row, actual_row):
            if isinstance(first, datetime):
                assert second == first.strftime("%Y-%m-%d")
            elif isinstance(first, float):
                assert math.isclose(first, second)
            else:
                assert first == second


@pytest.mark.parametrize("direction,suffix", [("import", ".xlsx"), ("export", ".wat"), ("bad", ".xlsx"), ("auto", ".wat")])
def test_direction_mismatch(tmp_path, direction, suffix):
    source = tmp_path / "one.wat"
    write_wat(source, fields(("字段", "str")), [["值"]])
    with pytest.raises(MapGISError) as caught:
        excel_convert(direction, source, tmp_path / ("two" + suffix))
    assert caught.value.code == "ERR_INVALID_ARGUMENT"


def test_missing_marker_and_unknown_suffix(tmp_path):
    source = tmp_path / "bad.wat"
    source.write_text("not WAT1\n", encoding="utf-8")
    with pytest.raises(MapGISError) as caught:
        excel_convert("export", source, tmp_path / "bad.xlsx")
    assert caught.value.code == "ERR_UNSUPPORTED_FORMAT"
    with pytest.raises(MapGISError) as caught:
        read_table(tmp_path / "bad.csv")
    assert caught.value.code == "ERR_INVALID_ARGUMENT"


@pytest.mark.parametrize("header", [["重复", "重复"], ["名称", None]])
def test_invalid_header(tmp_path, header):
    source = tmp_path / "bad.xlsx"
    workbook = Workbook()
    workbook.active.append(header)
    workbook.active.append([1, 2])
    workbook.save(source)
    workbook.close()
    with pytest.raises(MapGISError) as caught:
        excel_convert("import", source, tmp_path / "bad.wat")
    assert caught.value.code == "ERR_INVALID_ARGUMENT"


@pytest.mark.parametrize("direction", ["import", "export"])
def test_backup_and_source_integrity(tmp_path, direction):
    table, workbook_path = tmp_path / "one.wat", tmp_path / "one.xlsx"
    write_wat(table, fields(("名称", "str")), [["黄河"]])
    excel_convert("export", table, workbook_path)
    source, output = (workbook_path, table) if direction == "import" else (table, workbook_path)
    digest, modified = hashlib.sha256(source.read_bytes()).hexdigest(), source.stat().st_mtime_ns
    old_output = output.read_bytes()
    with pytest.raises(MapGISError) as caught:
        excel_convert(direction, source, output)
    assert caught.value.code == "ERR_INVALID_ARGUMENT"
    result = excel_convert(direction, source, output, overwrite=True)
    assert result["backup_path"] is not None
    assert output.with_suffix(output.suffix + ".bak").read_bytes() == old_output
    assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
    assert source.stat().st_mtime_ns == modified


@pytest.mark.parametrize("sheet,expected", [(0, "第一"), (1, "第二"), ("two", "第二")])
def test_sheet(tmp_path, sheet, expected):
    source, output = tmp_path / "sheets.xlsx", tmp_path / "out.wat"
    workbook = Workbook()
    workbook.active.append(["名称"])
    workbook.active.append(["第一"])
    worksheet = workbook.create_sheet("two")
    worksheet.append(["名称"])
    worksheet.append(["第二"])
    workbook.save(source)
    workbook.close()
    excel_convert("import", source, output, sheet=sheet)
    assert read_wat(output)[1] == [[expected]]


@pytest.mark.parametrize("text", ["WAT1\nfields=1\n\tstr\t30\t0\nrecords=0\n", "WAT1\nfields=1\na\tbad\t30\t0\nrecords=0\n", "WAT1\nfields=1\na\tstr\t30\t0\nrecords=1\na\tb\n"])
def test_malformed_wat(tmp_path, text):
    source = tmp_path / "bad.wat"
    source.write_text(text, encoding="utf-8")
    with pytest.raises(MapGISError) as caught:
        read_wat(source)
    assert caught.value.code == "ERR_INVALID_ARGUMENT"


@pytest.mark.parametrize("direction", ["import", "export"])
def test_failed_publish_preserves_output(tmp_path, monkeypatch, direction):
    import os

    table, workbook_path = tmp_path / "one.wat", tmp_path / "one.xlsx"
    write_wat(table, fields(("名称", "str")), [["黄河"]])
    excel_convert("export", table, workbook_path)
    source, output = (workbook_path, table) if direction == "import" else (table, workbook_path)
    old_output = output.read_bytes()

    def fail(*args, **kwargs):
        raise OSError("synthetic publish failure")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError):
        excel_convert(direction, source, output, overwrite=True)
    assert output.read_bytes() == old_output
    assert not list(tmp_path.glob(".*.tmp*"))
