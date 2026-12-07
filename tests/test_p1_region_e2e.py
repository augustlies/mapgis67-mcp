from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import get_args

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "temp" / "p1_fixtures"
MAPGIS_ROOT = Path(r"D:\GIS\mapgis67")

# build_regions_native / build_regions_native_vb 的实测 status 取值
SUCCESS_STATUSES = frozenset({"success", "succeeded"})
PENDING_STATUSES = frozenset({"unsupported"})
FAILURE_STATUSES = frozenset({"failed"})
KNOWN_STATUSES = SUCCESS_STATUSES | PENDING_STATUSES | FAILURE_STATUSES


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _require_native() -> None:
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    if not Path(r"D:\Gis\mapgis67\DogServer67.exe").is_file():
        pytest.skip("DogServer67.exe is not available")
    if not Path(r"C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv-x86\Scripts\python.exe").is_file():
        pytest.skip("x86 Python unavailable")


def _run_in_x86(script: str, *, timeout: int = 180) -> dict:
    """在 32 位 non-NX 子进程中执行 script，script 必须 print 一行 JSON，返回解析后的 dict。"""
    from mapgis_mcp.worker_host import prepare_nonx_x86_python

    x86_python = Path(r"C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv-x86\Scripts\python.exe")
    nonx_exe, env = prepare_nonx_x86_python(x86_python)
    env = dict(env)
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(ROOT / "src"), env.get("PYTHONPATH", "")) if part
    )
    completed = subprocess.run(
        [str(nonx_exe), "-c", script],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
    )
    if completed.returncode:
        pytest.fail(
            f"x86 child failed rc={completed.returncode}: "
            f"{(completed.stderr or completed.stdout or '')[-2000:]}"
        )
    try:
        return json.loads(completed.stdout.splitlines()[-1])
    except (IndexError, json.JSONDecodeError) as exc:
        pytest.fail(f"x86 child returned invalid JSON: {exc}; stdout tail: {completed.stdout[-2000:]}")


def _sample_hashes() -> dict[str, str]:
    samples = ROOT / "sdk" / "samples"
    return {
        path.relative_to(samples).as_posix(): _sha256(path)
        for path in sorted(samples.rglob("*"))
        if path.is_file()
    }


@pytest.fixture(scope="session", autouse=True)
def _guard_source_samples():
    before = _sample_hashes()
    yield
    assert _sample_hashes() == before, "sdk/samples source files changed during test session"


def test_p1_e2e_fixtures_manifest_matches_sha256():
    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    for sample in manifest["samples"]:
        name = sample["name"]
        fixture = FIXTURES / name
        assert fixture.is_file()
        assert _sha256(fixture) == sample["fixture_sha256"]
        if sample.get("source_path"):
            source = ROOT / "sdk" / "samples" / name
            assert _sha256(source) == sample["source_sha256"]


def test_p1_e2e_build_regions_on_clean_copy(tmp_path: Path, native_without_service_launch):
    _require_native()
    source = tmp_path / "06_ZK.WL"
    shutil.copy2(FIXTURES / "06_ZK.WL", source)
    before = _sha256(source)
    target = tmp_path / "out.wp"
    script = (
        "import json, sys; "
        f"sys.path.insert(0, {str(ROOT / 'src')!r}); "
        "from mapgis_mcp.p1_region_build import build_regions_native, probe_workarea_on_copy; "
        f"result = build_regions_native(source={json.dumps(str(source))}, target={json.dumps(str(target))}, workdir={json.dumps(str(tmp_path))}); "
        "print(json.dumps(result, ensure_ascii=False, default=str))"
    )
    result = _run_in_x86(script)

    required = {
        "status", "reason", "source_sha256_before", "source_sha256_after",
        "target_exists", "staging_residue", "dialogs_detected",
    }
    assert required <= result.keys()
    assert result["source_sha256_before"] == before
    assert result["source_sha256_after"] == before
    assert _sha256(source) == before
    assert result["staging_residue"] == []
    assert result["dialogs_detected"] == []
    assert list(tmp_path.glob("*.tmp")) == []
    assert list(tmp_path.glob(".*.tmp")) == []

    status = result["status"]
    assert status in KNOWN_STATUSES, f"unexpected status from build_regions_native: {status!r}"

    if status in SUCCESS_STATUSES:
        # 真机造区成功：必须产出可读回的真 .wp
        assert result["target_exists"] is True
        assert target.is_file()
        assert target.stat().st_size > 0
        from pymapgis import Reader

        geodataframe = Reader(str(target)).geodataframe
        assert len(geodataframe) > 0, "region layer read back is empty"
        assert geodataframe.geometry.is_valid.all(), "invalid geometry in built .wp"
    elif status in FAILURE_STATUSES:
        # 真机造区失败：必须不产出目标文件、不留 staging
        assert result["target_exists"] is False
        assert not target.exists()
    else:
        # PENDING_STATUSES：造区实现尚未接通，跳过但保留原因
        pytest.skip(f"native region build not yet available: {status} / {result.get('reason')}")


def test_p1_e2e_failure_leaves_source_untouched(tmp_path: Path, native_without_service_launch):
    _require_native()
    source = tmp_path / "04_TC.WL"
    shutil.copy2(FIXTURES / "04_TC.WL", source)
    before = _sha256(source)
    target = tmp_path / "missing_dir" / "out.wp"

    script = (
        "import json, sys\n"
        f"sys.path.insert(0, {json.dumps(str(ROOT / 'src'))})\n"
        "from mapgis_mcp.p1_region_build import build_regions_native, probe_workarea_on_copy\n"
        "try:\n"
        f"    result = build_regions_native(source={json.dumps(str(source))}, target={json.dumps(str(target))}, workdir={json.dumps(str(tmp_path))})\n"
        "except (RuntimeError, OSError) as exc:\n"
        "    result = {'raised': f'{type(exc).__name__}: {str(exc)[:200]}'}\n"
        "else:\n"
        "    result = {'result': result}\n"
        "print(json.dumps(result, ensure_ascii=False, default=str))"
    )
    outcome = _run_in_x86(script)
    if "result" in outcome:
        assert outcome["result"]["status"] in (PENDING_STATUSES | FAILURE_STATUSES)

    assert _sha256(source) == before
    assert not target.exists()
    assert list(tmp_path.glob("*.tmp")) == []
    assert list(tmp_path.glob(".*.tmp")) == []


def test_p1_e2e_probe_is_dialog_free(tmp_path: Path, native_without_service_launch):
    _require_native()
    source = tmp_path / "06_ZK.WL"
    shutil.copy2(FIXTURES / "06_ZK.WL", source)
    before = _sha256(source)
    script = (
        "import json, sys; "
        f"sys.path.insert(0, {str(ROOT / 'src')!r}); "
        "from mapgis_mcp.p1_region_build import build_regions_native, probe_workarea_on_copy; "
        f"result = probe_workarea_on_copy({json.dumps(str(source))}, {json.dumps(str(tmp_path))}); "
        "print(json.dumps(result, ensure_ascii=False, default=str))"
    )
    result = _run_in_x86(script)

    assert result["dialogs_detected"] == []
    assert result["slib_dir"] == r"D:\GIS\mapgis67\Slib"
    assert result["slib_dir_after_dll_load"] == r"D:\GIS\mapgis67\Slib"
    assert result["sha256_unchanged"] is True
    assert _sha256(source) == before
    assert result["rt_loadenv_patch"]["patched"] is True


def test_p1_e2e_blocked_error_code_contract():
    from mapgis_mcp.errors import ERRORS
    from mapgis_mcp.models import ErrorCode

    codes = set(get_args(ErrorCode))
    required = {
        "ERR_MODAL_DIALOG_BLOCKED",
        "ERR_SDK_DONGLE_NOT_FOUND",
        "ERR_INVALID_ARGUMENT",
    }
    assert required <= codes
    assert required <= ERRORS.keys()


def test_p1_e2e_v1_python_unaffected(tmp_path: Path):
    from pymapgis import Reader

    from mapgis_mcp.topology import build_regions_preview, check_topology

    source = tmp_path / "06_ZK.WL"
    shutil.copy2(FIXTURES / "06_ZK.WL", source)
    before = _sha256(source)

    assert len(Reader(str(source)).geodataframe) == 55
    topology_result = check_topology(source, rules=["dangles"])
    assert hasattr(topology_result, "error_count")
    assert isinstance(topology_result.error_count, int)

    manifest = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))
    expected = next(
        sample["v1_regions_preview"]
        for sample in manifest["samples"]
        if sample["name"] == "06_ZK.WL"
    )
    preview = build_regions_preview(source)
    assert preview.regions_created == expected["regions_created"]
    assert len(preview.unclosed_residuals) == expected["unclosed_residual_count"]
    assert _sha256(source) == before
