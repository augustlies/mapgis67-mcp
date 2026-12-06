from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import geopandas as gpd
import pytest
from pymapgis import Reader, write
from pymapgis.reader import (
    _ATTR_HEADER_INDEX,
    _FIELD_DESCRIPTOR_STRUCT,
    _GEOMETRY_TYPE_MAP,
    _HEADER_COUNT_PHYSICAL,
    _read_header_entries,
)
from shapely.geometry import Point

from mapgis_mcp.errors import MapGISError
from mapgis_mcp.local_backend import _dispatch_sync

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "temp" / "p1_fixtures" / "minimal"

# Chinese text is written as escapes so the test source stays ASCII-safe.
NAME = "\u540d\u79f0"                 # ming cheng
MIXED = "ZK-01 \u94bb\u5b54"          # ZK-01 zuan kong
RARE = "\U00020BB7"                   # CJK ext-B, 4 bytes in GB18030
LONG = "\u4e2d" * 200                 # 400 bytes, exceeds the 80-byte field
FILL = "\u8865\u503c"                 # bu zhi


def _call(method: str, **params):
    return _dispatch_sync(method, params)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _read(path: Path) -> gpd.GeoDataFrame:
    with Reader(str(path)) as reader:
        return reader.geodataframe.copy()


def _out_path(path: Path, index: int = 1) -> Path:
    stem = f"{path.stem}_out" if index == 1 else f"{path.stem}_out{index}"
    return path.with_name(f"{stem}{path.suffix}")


def _assert_no_temps(directory: Path) -> None:
    assert sorted(p.name for p in directory.glob(".*.tmp*")) == []


@pytest.fixture()
def attrs_wt(tmp_path: Path) -> Path:
    target = tmp_path / "attrs.wt"
    frame = gpd.GeoDataFrame(
        {"ID": [1, 2, 3], NAME: ["\u7532", "", "\u4e19"]},
        geometry=[Point(0, 0), Point(1, 1), Point(2, 2)],
    )
    write(frame, target)
    return target


def _field_bytes(path: Path, field: str, row: int = 0) -> tuple[bytes, int]:
    """Return (raw field bytes, declared length) for one attribute cell."""
    with Reader(str(path)) as reader:
        meta = dict(reader._field_meta)
    spec = next(item for item in meta["fields"] if item["name"] == field)
    record_length = int(meta["record_length"])
    raw = path.read_bytes()
    shape_type = _GEOMETRY_TYPE_MAP[raw[:8]]
    data_start = int.from_bytes(raw[12:16], "little", signed=True)
    with path.open("rb") as fh:
        entries = _read_header_entries(fh, data_start, _HEADER_COUNT_PHYSICAL)
    attr_start, _size = entries[_ATTR_HEADER_INDEX[shape_type]]
    field_count = int.from_bytes(raw[attr_start + 322:attr_start + 324], "little", signed=True)
    records_base = attr_start + 348 + field_count * _FIELD_DESCRIPTOR_STRUCT.size + record_length
    offset = int(spec["offset"])
    length = int(spec["length"])
    start = records_base + row * record_length + offset
    return raw[start:start + length], length


def test_mixed_text_roundtrip_update_attributes(attrs_wt: Path) -> None:
    before = _sha256(attrs_wt)
    response = _call(
        "mapgis.update_attributes",
        path=str(attrs_wt),
        updates=[{"ent_id": 1, "fields": {NAME: MIXED}}],
        dry_run=False,
    )
    target = _out_path(attrs_wt)
    assert response["status"] == "succeeded" and response["data"]["updated"] == 1
    assert target.is_file() and _sha256(attrs_wt) == before
    assert _read(target)[NAME].iloc[0] == MIXED
    assert _read(target).geometry.is_valid.all()
    _assert_no_temps(attrs_wt.parent)


def test_mixed_text_roundtrip_append_features(attrs_wt: Path) -> None:
    before = _sha256(attrs_wt)
    response = _call(
        "mapgis.append_features",
        path=str(attrs_wt),
        features=[{"geometry_geojson": {"type": "Point", "coordinates": [5, 5]}, "attributes": {"ID": 4, NAME: MIXED}}],
    )
    target = _out_path(attrs_wt)
    assert response["status"] == "succeeded" and response["data"]["appended"] == 1
    assert _sha256(attrs_wt) == before
    back = _read(target)
    assert len(back) == 4 and back[NAME].iloc[-1] == MIXED
    assert back.geometry.is_valid.all()


def test_short_value_has_no_trailing_nul_pollution(attrs_wt: Path) -> None:
    response = _call(
        "mapgis.update_attributes",
        path=str(attrs_wt),
        updates=[{"ent_id": 1, "fields": {NAME: MIXED}}],
        dry_run=False,
    )
    target = _out_path(attrs_wt)
    assert response["status"] == "succeeded"
    raw, length = _field_bytes(target, NAME)
    encoded = MIXED.encode("gb18030")
    assert raw[: len(encoded)] == encoded
    assert raw[len(encoded):] == b"\x00" * (length - len(encoded))
    assert _read(target)[NAME].iloc[0] == MIXED


def test_rare_char_gb18030_encoded_in_file(attrs_wt: Path) -> None:
    response = _call(
        "mapgis.update_attributes",
        path=str(attrs_wt),
        updates=[{"ent_id": 1, "fields": {NAME: RARE}}],
        dry_run=False,
    )
    target = _out_path(attrs_wt)
    assert response["status"] == "succeeded" and response["data"]["updated"] == 1
    raw, _length = _field_bytes(target, NAME)
    encoded = RARE.encode("gb18030")
    assert len(encoded) == 4
    assert raw[:4] == encoded
    assert raw[4:].strip(b"\x00") == b""


def test_rare_char_reader_gbk_limitation(attrs_wt: Path) -> None:
    """Known limitation: pymapgis's reader decodes GBK only, so a 4-byte
    GB18030 character reads back as an empty string even though the bytes in
    the file are a correct GB18030 round-trip (see the raw-byte test above).
    """
    _call(
        "mapgis.update_attributes",
        path=str(attrs_wt),
        updates=[{"ent_id": 1, "fields": {NAME: RARE}}],
        dry_run=False,
    )
    target = _out_path(attrs_wt)
    assert _read(target)[NAME].iloc[0] == ""


def test_overlong_value_rejected_without_truncation(attrs_wt: Path) -> None:
    before = _sha256(attrs_wt)
    with pytest.raises(MapGISError) as excinfo:
        _call(
            "mapgis.update_attributes",
            path=str(attrs_wt),
            updates=[{"ent_id": 1, "fields": {NAME: LONG}}],
            dry_run=False,
        )
    assert excinfo.value.code == "ERR_INVALID_ARGUMENT"
    assert "exceeds fixed byte length" in excinfo.value.message
    target = _out_path(attrs_wt)
    assert not target.exists() and _sha256(attrs_wt) == before
    _assert_no_temps(attrs_wt.parent)


def test_clean_attributes_chinese_roundtrip(attrs_wt: Path, tmp_path: Path) -> None:
    before = _sha256(attrs_wt)
    output = tmp_path / "cleaned.wt"
    response = _call(
        "mapgis.clean_attributes",
        input_path=str(attrs_wt),
        output_path=str(output),
        rules={NAME: {"op": "fill", "value": FILL}},
    )
    assert response["status"] == "succeeded"
    assert response["data"]["fields_cleaned"][NAME]["filled"] == 1
    assert _sha256(attrs_wt) == before
    assert list(_read(output)[NAME]) == ["\u7532", FILL, "\u4e19"]
    _assert_no_temps(tmp_path)


def test_overlong_value_rejected_for_all_write_ops(attrs_wt: Path, tmp_path: Path) -> None:
    feature = {"geometry_geojson": {"type": "Point", "coordinates": [9, 9]}, "attributes": {"ID": 9, NAME: LONG}}
    with pytest.raises(MapGISError) as append_error:
        _call("mapgis.append_features", path=str(attrs_wt), features=[feature])
    assert append_error.value.code == "ERR_INVALID_ARGUMENT"
    with pytest.raises(MapGISError) as clean_error:
        _call(
            "mapgis.clean_attributes",
            input_path=str(attrs_wt),
            output_path=str(tmp_path / "clean.wt"),
            rules={NAME: {"op": "fill", "value": LONG}},
        )
    assert clean_error.value.code == "ERR_INVALID_ARGUMENT"
    assert not (tmp_path / "clean.wt").exists()
    _assert_no_temps(tmp_path)