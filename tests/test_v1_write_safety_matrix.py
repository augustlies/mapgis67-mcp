from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
from pymapgis.reader import Reader, _HEADER_COUNT_PHYSICAL, _read_header_entries

from mapgis_mcp import native_writer
from mapgis_mcp.models import AttributeUpdate, Feature
from mapgis_mcp.server import (
    mapgis_append_features,
    mapgis_delete_features,
    mapgis_update_attributes,
)

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "temp" / "p1_fixtures" / "minimal" / "rect3.WL"
SCENARIOS = ("A", "B", "C", "D")
OPERATIONS = ("update_attributes", "append_features", "delete_compact", "delete_noncompact")
NEW_ID = 900001


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot(directory: Path) -> dict[str, str]:
    return {
        str(path.relative_to(directory)): _sha256(path)
        for path in directory.rglob("*")
        if path.is_file()
    }


def _target(source: Path, scenario: str) -> tuple[Path, dict]:
    if scenario == "A":
        return source.with_name(f"{source.stem}_out{source.suffix}"), {}
    if scenario == "B":
        output = source.with_name(f"explicit{source.suffix}")
        return output, {"output_path": str(output)}
    return source, {"output_path": str(source), "overwrite": scenario == "C"}


def _feature() -> Feature:
    return Feature(
        geometry_geojson={"type": "LineString", "coordinates": [[100.0, 200.0], [110.0, 210.0]]},
        attributes={"ID": NEW_ID},
    )


@pytest.fixture(scope="module", autouse=True)
def _original_unchanged():
    before = _sha256(SAMPLE)
    yield
    assert _sha256(SAMPLE) == before


@pytest.fixture(autouse=True)
def _local_workspace(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("MAPGIS_BACKEND", "local")
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    monkeypatch.setenv("MAPGIS_DOGSERVER_EXTERNAL", "1")


@pytest.fixture
def source(tmp_path: Path) -> Path:
    copied = tmp_path / SAMPLE.name
    shutil.copy2(SAMPLE, copied)
    return copied


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("scenario", SCENARIOS)
async def test_write_safety_matrix(source: Path, operation: str, scenario: str, record_property):
    before = _sha256(source)
    raw_before = source.read_bytes()
    target, options = _target(source, scenario)
    if operation == "update_attributes":
        result = await mapgis_update_attributes(
            str(source), [AttributeUpdate(ent_id=1, fields={"ID": NEW_ID})], dry_run=False, **options
        )
    elif operation == "append_features":
        result = await mapgis_append_features(str(source), [_feature()], **options)
    else:
        result = await mapgis_delete_features(
            str(source), [1], compact=operation == "delete_compact", **options
        )
    backup = source.with_name(source.name + ".bak")
    after = _sha256(source)
    evidence = {
        "operation": operation,
        "scenario": scenario,
        "status": result.status,
        "error_code": result.error.code if result.error else None,
        "source_sha256_before": before,
        "source_sha256_after": after,
        "source_changed": after != before,
        "backup_exists": backup.exists(),
        "backup_sha256": _sha256(backup) if backup.exists() else None,
        "target": str(target),
        "files": _snapshot(source.parent),
    }
    record_property("write_safety", json.dumps(evidence, sort_keys=True))
    if scenario == "D":
        assert result.status == "failed"
        assert result.error.code == "ERR_INVALID_ARGUMENT"
        assert _snapshot(source.parent) == {source.name: before}
        return
    assert result.status == "succeeded", result.error
    assert result.simulated is False
    assert target.is_file()
    assert _sha256(target) != before
    assert (after != before) is (scenario == "C")
    expected_files = {source.name, target.name}
    if scenario == "C":
        assert backup.is_file()
        assert _sha256(backup) == before
        expected_files.add(backup.name)
    assert set(_snapshot(source.parent)) == expected_files
    with Reader(target) as reader:
        frame = reader.geodataframe.copy()
    if operation == "update_attributes":
        assert result.data.updated == 1 and result.data.dry_run is False
        assert frame["ID"].tolist() == [NEW_ID, 2, 3]
    elif operation == "append_features":
        assert result.data.appended == 1
        assert frame["ID"].tolist() == [1, 2, 3, NEW_ID]
        assert list(frame.geometry.iloc[-1].coords) == [(100.0, 200.0), (110.0, 210.0)]
    else:
        assert result.data.deleted == 1
        assert result.data.compacted is (operation == "delete_compact")
        if operation == "delete_compact":
            assert frame["ID"].tolist() == [2, 3]
        else:
            from pymapgis.reader import _ATTR_HEADER_INDEX, _FIELD_DESCRIPTOR_STRUCT
            from mapgis_mcp.local_backend import _open_layer

            raw_after = target.read_bytes()
            data_start = int.from_bytes(raw_before[12:16], "little", signed=True)
            with target.open("rb") as stream:
                entries = _read_header_entries(stream, data_start, _HEADER_COUNT_PHYSICAL)
            active_flag_offset = entries[0][0] + 57
            attr_start, _ = entries[_ATTR_HEADER_INDEX["LINE"]]
            fc = int.from_bytes(raw_before[attr_start + 322:attr_start + 324], "little", signed=True)
            rlen = int.from_bytes(raw_before[attr_start + 328:attr_start + 330], "little", signed=True)
            attr_flag_offset = attr_start + 348 + fc * _FIELD_DESCRIPTOR_STRUCT.size + rlen
            assert len(raw_after) == len(raw_before)
            assert int.from_bytes(raw_after[260:264], "little") == int.from_bytes(raw_before[260:264], "little") - 1
            assert raw_before[active_flag_offset] == 1 and raw_after[active_flag_offset] == 0
            assert raw_before[attr_flag_offset] == 1 and raw_after[attr_flag_offset] == 0
            _, _, _, active_gdf = _open_layer(str(target))
            assert active_gdf["ID"].tolist() == [2, 3]


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", SCENARIOS)
@pytest.mark.parametrize("explicit_dry_run", [False, True], ids=["default", "explicit"])
async def test_dry_run_never_writes(source: Path, scenario: str, explicit_dry_run: bool, monkeypatch, record_property):
    before = _snapshot(source.parent)
    target, options = _target(source, scenario)
    if explicit_dry_run:
        options["dry_run"] = True

    def reject_write(*args, **kwargs):
        pytest.fail("dry_run attempted a file write or backup")

    with monkeypatch.context() as guard:
        guard.setattr(Path, "write_bytes", reject_write)
        guard.setattr(native_writer, "_backup_if_replacing", reject_write)
        result = await mapgis_update_attributes(
            str(source), [AttributeUpdate(ent_id=1, fields={"ID": NEW_ID})], **options
        )
    after = _snapshot(source.parent)
    record_property("dry_run", json.dumps({
        "scenario": scenario, "explicit_dry_run": explicit_dry_run,
        "status": result.status, "files_before": before, "files_after": after,
    }, sort_keys=True))
    assert after == before
    if target != source:
        assert not target.exists()
    if scenario == "D":
        assert result.status == "failed"
        assert result.error.code == "ERR_INVALID_ARGUMENT"
    else:
        assert result.status == "succeeded", result.error
        assert result.simulated is False
        assert result.data.dry_run is True and result.data.updated == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("scenario", SCENARIOS)
@pytest.mark.parametrize("existing", [False, True], ids=["missing", "existing"])
async def test_create_if_missing_preserves_write_policy(tmp_path: Path, scenario: str, existing: bool):
    source = tmp_path / SAMPLE.name
    if existing:
        shutil.copy2(SAMPLE, source)
    before = _snapshot(tmp_path)
    target, options = _target(source, scenario)
    result = await mapgis_append_features(str(source), [_feature()], create_if_missing=True, **options)
    if scenario == "D":
        assert result.status == "failed"
        assert result.error.code == "ERR_INVALID_ARGUMENT"
        assert _snapshot(tmp_path) == before
        return
    assert result.status == "succeeded", result.error
    assert result.simulated is False
    assert result.data.created is (not existing)
    assert result.data.appended == 1
    with Reader(target) as reader:
        assert reader.geodataframe["ID"].tolist() == ([1, 2, 3, NEW_ID] if existing else [NEW_ID])
    expected_files = {target.name}
    if existing:
        expected_files.add(source.name)
        if scenario == "C":
            backup = source.with_name(source.name + ".bak")
            assert _sha256(backup) == before[source.name]
            assert _sha256(source) != before[source.name]
            expected_files.add(backup.name)
        else:
            assert _sha256(source) == before[source.name]
    elif target != source:
        assert not source.exists()
    assert set(_snapshot(tmp_path)) == expected_files
