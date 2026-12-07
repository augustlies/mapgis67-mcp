from __future__ import annotations

import hashlib
import os
import shutil
import sys
from pathlib import Path

import pytest

from mapgis_mcp.native_verify import verify_native_readback


def test_verify_native_readback_known_native_sample(tmp_path, native_bridge_service):
    if sys.platform != "win32" or not Path(r"D:\GIS\mapgis67").is_dir():
        pytest.skip("Windows MapGIS installation unavailable")
    if os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") != "1":
        pytest.skip("external DogServer has not been declared running; process queries disabled")
    original = Path(__file__).parents[1] / "sdk" / "samples" / "00_\u56fe\u5217.WL"
    digest = hashlib.sha256(original.read_bytes()).hexdigest()
    copied = tmp_path / original.name
    shutil.copy2(original, copied)
    result = verify_native_readback(copied)
    assert hashlib.sha256(original.read_bytes()).hexdigest() == digest
    assert hashlib.sha256(copied.read_bytes()).hexdigest() == digest
    if result["reason"] == "ERR_MODAL_DIALOG_BLOCKED":
        pytest.skip("external DogServer authorization unavailable: " + repr(result["dialogs"]))
    assert result["ok"] is True, result
    assert result["lin_num"] == 92
    assert result["dialogs"] == []
    assert result["crashed"] is False


def test_verify_native_readback_missing_file(tmp_path):
    result = verify_native_readback(tmp_path / "missing.wl")
    assert result["ok"] is False
    assert result["reason"] == "ERR_FILE_NOT_FOUND"


def test_verify_native_readback_empty_file(tmp_path):
    empty = tmp_path / "empty.WL"
    empty.touch()
    result = verify_native_readback(empty)
    assert result["ok"] is False
    assert result["reason"] == "ERR_EMPTY_FILE"
