from __future__ import annotations

import hashlib
import shutil
import struct
from pathlib import Path

import pytest

from mapgis_mcp import mapdb_parser
from mapgis_mcp.errors import MapGISError
from mapgis_mcp.mapdb_parser import DBS_MAGIC, inspect_dbs
from mapgis_mcp.models import MapdbInspectData

SAMPLE_ROOT = Path("D:/Gis/mapgis67/sample")
KU10 = SAMPLE_ROOT / "Ku10.DBS"
DEMO = SAMPLE_ROOT / "地图库演示数据" / "地图库管理.dbs"
ECUT = Path("C:/Users/ASUS/Documents/ECUT/mapgis、/gisppt/2、接边处理/2、接边处理/KU10.DBS")
KU10_SHA = "1722c0a2981235ff1613fa7f6e1bf10190472afb5790892c4a259723720dc90d"
ECUT_SHA = "6851a181293e3d7518aff5a523092804c2596ee8d184b6c7d67c399fa06312c3"


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _assert_sections(result):
    sections = result["sections"]
    assert len(sections) == 4
    for left, right in zip(sections, sections[1:]):
        assert left["start"] + left["len"] == right["start"]
    assert sections[-1]["start"] + sections[-1]["len"] == result["size"]


def _assert_inferred(result):
    dumped = MapdbInspectData.model_validate(result).model_dump()
    assert dumped["inferred"]
    assert "分幅参数(比例尺/坐标系/图幅范围)未定位" in dumped["inferred"]
    assert dumped["header"]["header_const"]["inferred"] is True
    assert dumped["embedded_block"]["inferred"] is True
    assert all(item["inferred_extra"] for item in dumped["layer_classes"])
    assert all(item["metadata_inferred"] for item in dumped["file_rows"])
    assert all(item["inferred"] for item in dumped["sheet_spans"])

    def keys(value):
        if isinstance(value, dict):
            return set(value).union(*(keys(item) for item in value.values()))
        if isinstance(value, list):
            return set().union(*(keys(item) for item in value))
        return set()

    assert not keys(dumped) & {"scale", "crs", "extent", "bbox", "coordinate_system"}


@pytest.mark.skipif(not KU10.is_file(), reason="Ku10.DBS unavailable")
def test_real_ku10(tmp_path):
    path = Path(shutil.copy2(KU10, tmp_path / "Ku10.DBS"))
    result = inspect_dbs(path)
    assert result["size"] == 66623
    assert result["sha256"] == KU10_SHA
    assert [item["name"] for item in result["layer_classes"]] == ["DBSLAYCLASS_0", "DBSLAYCLASS_1"]
    assert len(result["file_rows"]) == 7
    _assert_sections(result)
    _assert_inferred(result)


@pytest.mark.skipif(not DEMO.is_file(), reason="Demo .DBS unavailable")
def test_real_demo_and_binary_span(tmp_path):
    path = Path(shutil.copy2(DEMO, tmp_path / "地图库管理.dbs"))
    result = inspect_dbs(path)
    assert result["size"] == 13833
    assert len(result["layer_classes"]) == 7
    assert "居民地面" in [item["name"] for item in result["layer_classes"]]
    assert len(result["file_rows"]) == 14
    assert len(result["sheet_spans"]) >= 1
    assert result["sheet_spans"][0]["anomaly"] == "binary"
    assert [item["offset"] for item in result["sheet_spans"]] == [11678, 11806, 11934]
    _assert_sections(result)
    _assert_inferred(result)


@pytest.mark.skipif(not ECUT.is_file(), reason="ECUT .DBS unavailable")
def test_real_ecut_blueprint_version(tmp_path):
    path = Path(shutil.copy2(ECUT, tmp_path / "KU10.DBS"))
    result = inspect_dbs(path)
    # Blueprint takes precedence: ECUT is 66847 B, NOT the 66623 B 2001 version.
    assert result["size"] == 66847
    assert result["sha256"] == ECUT_SHA
    assert result["sha256"] != KU10_SHA
    assert len(result["file_rows"]) == 7
    assert len(result["layer_classes"]) == 2
    _assert_sections(result)
    _assert_inferred(result)


@pytest.mark.parametrize("source", [KU10, DEMO, ECUT], ids=["ku10", "demo", "ecut"])
def test_samples_read_only(tmp_path, source):
    if not source.is_file():
        pytest.skip("Real .DBS unavailable")
    original_sha = _sha(source)
    original_mtime = source.stat().st_mtime_ns
    path = Path(shutil.copy2(source, tmp_path / source.name))
    before_sha, before_mtime = _sha(path), path.stat().st_mtime_ns
    result = inspect_dbs(path)
    assert result["sha256"] == before_sha == _sha(path) == original_sha == _sha(source)
    assert path.stat().st_mtime_ns == before_mtime
    assert source.stat().st_mtime_ns == original_mtime


@pytest.fixture
def synthetic(tmp_path):
    """Construct only the confirmed structure, not guessed record semantics."""
    layer_ptr = 2200
    embedded_ptr = layer_ptr + 2 + 239
    s0 = embedded_ptr + 8
    s1 = s0 + 4
    s2 = s1 + 128
    s3 = s2 + 54
    data = bytearray(s3 + 4)
    data[:8] = DBS_MAGIC
    struct.pack_into("<H", data, 12, 2060)
    struct.pack_into("<I", data, 2060, 2156)
    struct.pack_into("<I", data, 2068, layer_ptr)
    struct.pack_into("<II", data, 2076, embedded_ptr, 8)
    for index, (start, length) in enumerate([(s0, 4), (s1, 128), (s2, 54), (s3, 4)]):
        struct.pack_into("<II", data, 2100 + index * 8, start, length)
    struct.pack_into("<I", data, 2132, len(data))
    data[2156:2160] = b"D:\\\x00"
    struct.pack_into("<H", data, layer_ptr, 1)
    name = "居民地面".encode("gb18030")
    data[layer_ptr + 2:layer_ptr + 2 + len(name)] = name
    data[embedded_ptr:embedded_ptr + 8] = b"WMAP`D23"
    data[s1:s1 + 4] = b"Ku1\x00"
    filename = "居民地.WP".encode("gb18030")
    data[s2:s2 + len(filename)] = filename
    data[s2 + 34:s2 + 54] = bytes(range(20))
    path = tmp_path / "synthetic.dbs"
    path.write_bytes(data)
    return path


def test_confirmed_layout_and_opaque_metadata(synthetic):
    result = inspect_dbs(str(synthetic))
    assert result["magic_hex"] == DBS_MAGIC.hex()
    assert result["data_root"] == {"value": "D:\\", "offset": 2156}
    assert result["layer_classes"][0]["name"] == "居民地面"
    assert result["file_rows"][0]["filename"] == "居民地.WP"
    assert result["file_rows"][0]["metadata_hex"] == bytes(range(20)).hex()
    assert set(result["file_rows"][0]) == {"index", "filename", "metadata_hex", "metadata_inferred"}
    assert result["sheet_spans"][0]["head_ascii"].startswith("Ku1\\x00")
    assert result["sheet_spans"][0]["anomaly"] is None
    assert not result["warnings"]
    _assert_sections(result)
    _assert_inferred(result)


@pytest.mark.parametrize("damage", [
    "magic", "short", "layer_ptr_zero", "layer_ptr_oob", "zero_count", "layer_tail",
    "embedded_magic", "embedded_len", "section_gap", "last_section_len", "file_len",
    "layer_gb18030", "filename_gb18030", "layer_no_nul", "zero_spans",
])
def test_bad_inputs(synthetic, damage):
    data = bytearray(synthetic.read_bytes())
    layer_ptr = struct.unpack_from("<I", data, 2068)[0]
    embedded_ptr = struct.unpack_from("<I", data, 2076)[0]
    rows_ptr = struct.unpack_from("<I", data, 2116)[0]
    if damage == "magic":
        data[:8] = b"BADMAGIC"
    elif damage == "short":
        data = data[:2135]
    elif damage == "layer_ptr_zero":
        struct.pack_into("<I", data, 2068, 0)
    elif damage == "layer_ptr_oob":
        struct.pack_into("<I", data, 2068, 0xffffffff)
    elif damage == "zero_count":
        struct.pack_into("<H", data, layer_ptr, 0)
    elif damage == "layer_tail":
        struct.pack_into("<H", data, layer_ptr, 2)
    elif damage == "embedded_magic":
        data[embedded_ptr] = 0
    elif damage == "embedded_len":
        struct.pack_into("<I", data, 2080, 9)
    elif damage == "section_gap":
        struct.pack_into("<I", data, 2104, 3)
    elif damage == "last_section_len":
        struct.pack_into("<I", data, 2128, 3)
    elif damage == "file_len":
        struct.pack_into("<I", data, 2132, len(data) + 1)
    elif damage == "layer_gb18030":
        data[layer_ptr + 2:layer_ptr + 4] = b"\xff\x00"
    elif damage == "filename_gb18030":
        data[rows_ptr:rows_ptr + 2] = b"\xff\x00"
    elif damage == "layer_no_nul":
        data[layer_ptr + 2:embedded_ptr] = b"A" * 239
    elif damage == "zero_spans":
        struct.pack_into("<II", data, 2108, rows_ptr, 0)
        struct.pack_into("<I", data, 2104, 132)
    synthetic.write_bytes(data)
    with pytest.raises(MapGISError) as caught:
        inspect_dbs(synthetic)
    assert caught.value.code == "ERR_UNSUPPORTED_FORMAT"
    assert caught.value.message == "Not a MapGIS .DBS library"
    if damage in {"layer_ptr_zero", "layer_tail"}:
        assert "层类表尾部未落在 WMAP`D23" in caught.value.hint


@pytest.mark.parametrize("damage", ["oob", "decode", "no_nul"])
def test_path_warning_not_fatal(synthetic, damage):
    data = bytearray(synthetic.read_bytes())
    if damage == "oob":
        struct.pack_into("<I", data, 2060, len(data))
    elif damage == "decode":
        data[2156:2158] = b"\xff\x00"
    else:
        data[-1] = 65
        struct.pack_into("<I", data, 2060, len(data) - 1)
    synthetic.write_bytes(data)
    result = inspect_dbs(synthetic)
    assert result["data_root"] is None
    assert result["warnings"]


def test_row_remainder_warns(synthetic):
    data = bytearray(synthetic.read_bytes())
    s3 = struct.unpack_from("<I", data, 2124)[0]
    struct.pack_into("<I", data, 2120, 55)
    struct.pack_into("<II", data, 2124, s3 + 1, 3)
    synthetic.write_bytes(data)
    result = inspect_dbs(synthetic)
    assert len(result["file_rows"]) == 1
    assert any("S2" in warning for warning in result["warnings"])


def test_binary_span_skips_interpretation(synthetic):
    data = bytearray(synthetic.read_bytes())
    offset = struct.unpack_from("<I", data, 2108)[0]
    data[offset:offset + 4] = b"\x55\x8b\xec\xff"
    synthetic.write_bytes(data)
    span = inspect_dbs(synthetic)["sheet_spans"][0]
    assert span["anomaly"] == "binary"
    assert span["head_ascii"].startswith("U\\x8b\\xec\\xff")
    assert set(span) == {"index", "offset", "head_ascii", "inferred", "anomaly"}


@pytest.mark.parametrize("kind", ["missing", "directory", "permission"])
def test_read_failures(tmp_path, monkeypatch, kind):
    path = tmp_path / "missing.dbs"
    if kind == "directory":
        path = tmp_path
    elif kind == "permission":
        def denied(self):
            raise PermissionError("denied")
        monkeypatch.setattr(Path, "read_bytes", denied)
    with pytest.raises(MapGISError) as caught:
        inspect_dbs(path)
    assert caught.value.code == "ERR_INVALID_ARGUMENT"


def test_actual_disk_hash_is_rechecked(synthetic, monkeypatch):
    original = mapdb_parser._is_binary_span

    def mutate_copy(block):
        with synthetic.open("ab") as stream:
            stream.write(b"changed")
        return original(block)

    monkeypatch.setattr(mapdb_parser, "_is_binary_span", mutate_copy)
    with pytest.raises(MapGISError) as caught:
        inspect_dbs(synthetic)
    assert caught.value.code == "ERR_INTERNAL"


def test_read_bytes_called_once(synthetic, monkeypatch):
    original = Path.read_bytes
    calls = []

    def counted(self):
        calls.append(self)
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", counted)
    inspect_dbs(synthetic)
    assert calls == [synthetic]


async def test_tool_registered_read_only_and_local_dispatch(synthetic, monkeypatch):
    from mapgis_mcp.server import mapgis_mapdb_inspect, server

    tools = await server.list_tools()
    assert len(tools) >= 28
    tool = next(item for item in tools if item.name == "mapgis_mapdb_inspect")
    assert tool.annotations.read_only_hint is True
    monkeypatch.delenv("MAPGIS_BACKEND", raising=False)
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(synthetic.parent))
    before = _sha(synthetic)
    result = await mapgis_mapdb_inspect(str(synthetic))
    assert result.status == "succeeded"
    assert result.simulated is False
    assert result.backend == "mapdb"
    assert result.data.layer_classes[0].name == "居民地面"
    assert result.data.sha256 == before == _sha(synthetic)
