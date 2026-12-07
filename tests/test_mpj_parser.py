from __future__ import annotations

import hashlib
from pathlib import Path
import struct

import pytest

from mapgis_mcp.errors import MapGISError
from mapgis_mcp.models import ParseMpjData
from mapgis_mcp.mpj_parser import HEADER_SIZE, RECORD_SIZE, parse_mpj


def _write_mpj(tmp_path, layers, *, magic=b"WMAP`D2:", count=None,
               extent=(0, 0, 100, 100), title=""):
    data = bytearray(HEADER_SIZE + RECORD_SIZE * len(layers))
    data[:8] = magic
    struct.pack_into("<H", data, 12, len(layers) if count is None else count)
    struct.pack_into("<4d", data, 14, *extent)
    encoded_title = title.encode("gb18030")
    data[686:686 + len(encoded_title)] = encoded_title
    for index, (type_code, short_path, long_path) in enumerate(layers):
        offset = HEADER_SIZE + RECORD_SIZE * index
        struct.pack_into("<H", data, offset, type_code)
        paths = short_path.encode("gb18030") + b"\x00" + long_path.encode("gb18030") + b"\x00"
        assert len(paths) <= RECORD_SIZE - 2
        data[offset + 2:offset + 2 + len(paths)] = paths
    destination = tmp_path / "project.MPJ"
    destination.write_bytes(data)
    return destination


@pytest.mark.parametrize("title", [" 地质工程 ", ""])
@pytest.mark.parametrize("magic", [b"WMAP`D2:", b"GDMP'D29"])
def test_header(tmp_path, title, magic):
    source = _write_mpj(tmp_path, [(2, r".\地质图-面.WP", "")],
                        magic=magic, title=title, extent=(1.5, 2.5, 30.5, 40.5))
    before = hashlib.sha256(source.read_bytes()).digest()
    result = parse_mpj(source)
    assert result["engine"] == {
        "version": magic.decode("ascii"), "title": title.strip() or None,
        "extent": {"xmin": 1.5, "ymin": 2.5, "xmax": 30.5, "ymax": 40.5},
        "declared_layer_count": 1, "mpj_path": str(source.resolve()),
        "mpj_dir": str(tmp_path.resolve()),
    }
    assert hashlib.sha256(source.read_bytes()).digest() == before
    assert ParseMpjData.model_validate(result).summary == result["summary"]


def test_types_fragments_and_summary(tmp_path):
    source = _write_mpj(tmp_path, [
        (2, "face.WP", r"DESKTOP\old\face.WP"), (0, "line.WL", ""),
        (1, "point.WT", ""), (255, "fallback.WT", ""),
        (0x0301, "note", ""), (255, "routing", ""),
    ])
    result = parse_mpj(source)
    assert [layer["type"] for layer in result["layers"]] == [
        "region", "line", "point", "point", "point", "unknown",
    ]
    assert result["layers"][0]["absolute_path_fragment"] == r"DESKTOP\old\face.WP"
    assert result["layers"][0]["description"] == "face"
    assert result["layers"][1]["absolute_path_fragment"] is None
    assert [layer["record_index"] for layer in result["layers"]] == list(range(6))
    assert result["summary"] == {"total": 6, "open": 0, "missing": 6,
                                 "by_type": {"line": 1, "point": 3, "region": 1, "unknown": 1}}


def test_absolute(tmp_path):
    target = tmp_path / "absolute.WP"
    target.touch()
    source = _write_mpj(tmp_path, [(2, str(target), "")])
    layer = parse_mpj(source)["layers"][0]
    assert (layer["status"], layer["resolved_via"]) == ("open", "absolute")
    assert layer["resolved_path"] == str(target.resolve())


@pytest.mark.parametrize("filename", ["DATA.WL", "data.wl"])
def test_relative(tmp_path, filename):
    directory = tmp_path / "子目录"
    directory.mkdir()
    target = directory / filename
    target.touch()
    source = _write_mpj(tmp_path, [(0, r".\子目录\DATA.WL", "")])
    layer = parse_mpj(source, fallback_to_filename=False)["layers"][0]
    assert (layer["status"], layer["resolved_via"]) == ("open", "relative")
    assert Path(layer["resolved_path"]).samefile(target)
    assert layer["path"] == r".\子目录\DATA.WL"


def test_filename_fallback_and_switch(tmp_path):
    directory = tmp_path / "别的目录"
    directory.mkdir()
    target = directory / "target.wp"
    target.touch()
    source = _write_mpj(tmp_path, [(2, r"Z:\不存在的目录\深层\Target.WP", "")])
    layer = parse_mpj(source)["layers"][0]
    assert (layer["status"], layer["resolved_via"]) == ("open", "filename")
    assert layer["resolved_path"] == str(target.resolve())
    assert parse_mpj(source, fallback_to_filename=False)["layers"][0]["status"] == "missing"


def test_relative_switch(tmp_path):
    (tmp_path / "line.WL").touch()
    source = _write_mpj(tmp_path, [(0, r".\line.WL", "")])
    assert parse_mpj(source, fallback_to_filename=False)["layers"][0]["status"] == "open"
    assert parse_mpj(source, resolve_relative=False, fallback_to_filename=False)["layers"][0]["status"] == "missing"
    assert parse_mpj(source, resolve_relative=False)["layers"][0]["resolved_via"] == "filename"


def test_missing_and_fragment_not_used(tmp_path):
    target = tmp_path / "other.WL"
    target.touch()
    source = _write_mpj(tmp_path, [(0, r"Z:\nope\none.WL", str(target))])
    layer = parse_mpj(source)["layers"][0]
    assert layer["status"] == "missing"
    assert layer["resolved_path"] is None
    assert layer["resolved_via"] is None
    assert layer["editable"] is False


@pytest.mark.parametrize("case", ["magic", "short", "truncated", "count", "missing", "unreadable"])
def test_invalid_inputs(tmp_path, case, monkeypatch):
    source = _write_mpj(tmp_path, [])
    if case == "magic":
        source = _write_mpj(tmp_path, [], magic=b"BAD\xffDATA")
    elif case == "short":
        source.write_bytes(b"short")
    elif case in {"truncated", "count"}:
        source = _write_mpj(tmp_path, [], count=1 if case == "truncated" else 4097)
    elif case == "missing":
        source.unlink()
    else:
        def denied(*args, **kwargs):
            raise PermissionError("unreadable")
        monkeypatch.setattr(Path, "open", denied)
    with pytest.raises(MapGISError) as caught:
        parse_mpj(source)
    assert caught.value.code == "ERR_INVALID_ARGUMENT"
    if case == "magic":
        assert "\\xff" in caught.value.message


def test_unterminated_record(tmp_path):
    source = _write_mpj(tmp_path, [(0, "line.WL", "")])
    data = bytearray(source.read_bytes())
    data[HEADER_SIZE + 2:] = b"A" * (RECORD_SIZE - 2)
    source.write_bytes(data)
    layer = parse_mpj(source)["layers"][0]
    assert (layer["path"], layer["status"], layer["resolved_path"]) == ("", "missing", None)


def test_relative_escape(tmp_path):
    target = tmp_path / "outside.WL"
    target.touch()
    directory = tmp_path / "project"
    directory.mkdir()
    source = _write_mpj(directory, [(0, r"..\outside.WL", "")])
    assert parse_mpj(source)["layers"][0]["status"] == "missing"


@pytest.mark.parametrize("text,expected", [("Readable text", "Readable text"),
                                          ("\ue000", "line"), ("\ufffd", "line"), ("\x01", "line")])
def test_description_filter(tmp_path, text, expected):
    source = _write_mpj(tmp_path, [(0, "line.WL", "")])
    data = bytearray(source.read_bytes())
    encoded = text.encode("gb18030")
    data[HEADER_SIZE + 130:HEADER_SIZE + 258] = encoded + b" " * (128 - len(encoded))
    source.write_bytes(data)
    assert parse_mpj(source)["layers"][0]["description"] == expected


def test_editable_and_dispatch(tmp_path, monkeypatch):
    from mapgis_mcp.local_backend import _dispatch_sync

    (tmp_path / "line.WL").touch()
    source = _write_mpj(tmp_path, [(0, "line.WL", "")])
    monkeypatch.setattr("mapgis_mcp.mpj_parser.os.access", lambda *args: False)
    result = _dispatch_sync("mapgis.parse_mpj", {"mpj_path": str(source)})
    assert (result["status"], result["backend"], result["simulated"]) == ("succeeded", "mpj_parser", False)
    assert result["data"]["layers"][0]["editable"] is False


COMPETITION_MPJ = Path(r"C:\Users\ASUS\Documents\ECUT\地质技能大赛考题-2026\地质图\地质图.MPJ")


@pytest.mark.skipif(not COMPETITION_MPJ.is_file(), reason="competition sample not present")
def test_competition_sample_read_only():
    before = hashlib.sha256(COMPETITION_MPJ.read_bytes()).digest()
    result = parse_mpj(COMPETITION_MPJ)
    assert result["engine"]["declared_layer_count"] == 22
    assert len(result["layers"]) == 22
    assert result["engine"]["version"] == "WMAP`D2:"
    assert any(layer["path"].endswith("等高线40M.WL") and layer["type"] == "line" for layer in result["layers"])
    assert any(layer["path"].endswith("地质图-面.WP") and layer["type"] == "region" for layer in result["layers"])
    assert hashlib.sha256(COMPETITION_MPJ.read_bytes()).digest() == before
