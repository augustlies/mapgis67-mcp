from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pandas as pd
import pytest
from pymapgis.reader import Reader, _read_header_entries, _HEADER_COUNT_PHYSICAL

from mapgis_mcp.errors import MapGISError
from mapgis_mcp.native_writer import delete_features

ROOT = Path(__file__).resolve().parents[1]
WT = ROOT / "sdk" / "samples" / "01_图列.WT"
WL = ROOT / "sdk" / "samples" / "00_图列.WL"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frame(path: Path) -> pd.DataFrame:
    with Reader(path) as reader:
        return reader.geodataframe.copy()


def assert_same_rows(actual: pd.DataFrame, expected: pd.DataFrame) -> None:
    assert list(actual.columns) == list(expected.columns)
    for col in expected.columns:
        if col == expected.geometry.name:
            for got, want in zip(actual[col], expected[col]):
                assert got.equals(want)
        else:
            assert actual[col].reset_index(drop=True).equals(expected[col].reset_index(drop=True))


def test_compact_points_preserves_survivors(tmp_path: Path) -> None:
    original_hash = digest(WT)
    path = tmp_path / WT.name
    shutil.copy2(WT, path)
    before = frame(path)
    assert len(before) >= 3 and "ID" in before.columns
    deleted_rows = {1, len(before) // 2}
    deleted_ids = [int(before.iloc[row]["ID"]) for row in deleted_rows]
    result = delete_features(path, path, deleted_ids)
    after = frame(path)
    expected = before.drop(index=list(deleted_rows)).reset_index(drop=True)
    assert result == {"deleted": 2, "skipped": 0, "compacted": True}
    assert len(after) == len(before) - 2
    assert not set(deleted_ids).intersection(set(after["ID"].astype(int)))
    assert_same_rows(after, expected)
    assert digest(WT) == original_hash
    assert not list(tmp_path.glob("*.tmp"))


def test_compact_lines_to_separate_output(tmp_path: Path) -> None:
    original_hash = digest(WL)
    source, output = tmp_path / WL.name, tmp_path / "deleted.WL"
    shutil.copy2(WL, source)
    before = frame(source)
    assert len(before) >= 3 and "ID" in before.columns
    row = len(before) // 2
    result = delete_features(source, output, [int(before.iloc[row]["ID"])])
    after = frame(output)
    expected = before.drop(index=row).reset_index(drop=True)
    assert result == {"deleted": 1, "skipped": 0, "compacted": True}
    assert len(after) == len(before) - 1
    assert_same_rows(after, expected)
    assert digest(source) == original_hash
    assert digest(WL) == original_hash
    assert not list(tmp_path.glob("*.tmp"))


def test_soft_delete_changes_active_flag_only(tmp_path: Path) -> None:
    path = tmp_path / WT.name
    shutil.copy2(WT, path)
    before = path.read_bytes()
    data_start = int.from_bytes(before[12:16], "little", signed=True)
    with path.open("rb") as stream:
        entries = _read_header_entries(stream, data_start, _HEADER_COUNT_PHYSICAL)
    row = 1
    result = delete_features(path, path, [int(frame(path).iloc[row]["ID"])], compact=False)
    after = path.read_bytes()
    assert result["compacted"] is False and result["deleted"] == 1
    assert len(after) == len(before)
    assert after[:data_start] == before[:data_start]
    assert after[data_start:data_start + _HEADER_COUNT_PHYSICAL * 10] == before[data_start:data_start + _HEADER_COUNT_PHYSICAL * 10]
    assert after[entries[0][0] + (row + 1) * 93] == 0
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.parametrize("ids", [[], [0], [-1]])
def test_invalid_ids_do_not_write(tmp_path: Path, ids: list[int]) -> None:
    path = tmp_path / WT.name
    shutil.copy2(WT, path)
    before = digest(path)
    with pytest.raises(MapGISError) as exc:
        delete_features(path, path, ids)
    assert exc.value.code == "ERR_INVALID_ARGUMENT"
    assert digest(path) == before


def test_all_missing_ids_do_not_write(tmp_path: Path) -> None:
    path = tmp_path / WT.name
    shutil.copy2(WT, path)
    before = digest(path)
    assert delete_features(path, path, [99999999]) == {"deleted": 0, "skipped": 1, "compacted": False}
    assert digest(path) == before


