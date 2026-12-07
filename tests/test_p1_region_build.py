from __future__ import annotations

import os
import shutil
import struct
from pathlib import Path

import pytest

from mapgis_mcp.p1_region_build import (
    build_regions_native_vb,
    probe_workarea_on_copy,
    probe_workarea_capi,
    probe_gis_env_paths,
    probe_regfree_activation,
    probe_iworkarea_clsid,
    probe_workarea_coclass,
    probe_area_coclasses,
    probe_linarea_appendfile,
    probe_iworkarea_load,
    resolve_bas60_exports,
    resolve_basroot_exports,
    resolve_vbw60area_exports,
    resolve_vb_thunk_targets,
    resolve_w60area_ordinals,
    verify_rt_loadenv_patch_repeatable,
    probe_openarea_with_preinit,
    probe_build_regions_capi,
)

ROOT = Path(__file__).resolve().parents[1]
MAPGIS_ROOT = Path(r"D:\GIS\mapgis67")


@pytest.fixture(autouse=True)
def require_external_service_for_native_calls(request):
    native_tests = {
        "test_probe_openarea_with_preinit_structure",
        "test_probe_build_regions_capi_structure",
        "test_probe_workarea_on_sample_copy",
        "test_probe_workarea_capi_structure",
        "test_build_regions_native_vb_generates_wp",
        "test_probe_gis_env_paths_all_segments_resolve",
        "test_probe_iworkarea_clsid_returns_structure",
        "test_probe_workarea_coclass_structure",
        "test_probe_area_coclasses_structure",
        "test_probe_linarea_appendfile_structure",
        "test_probe_iworkarea_load_structure",
        "test_probe_regfree_activation_returns_structure",
        "test_verify_rt_loadenv_patch_repeatable",
    }
    if request.node.originalname in native_tests:
        request.getfixturevalue("native_without_service_launch")


@pytest.mark.parametrize("magic, flag_offset", [(0x10b, 70), (0x20b, 86)])
def test_nonx_reuses_size_matched_patched_target_without_writes(tmp_path, monkeypatch, magic, flag_offset):
    from mapgis_mcp import worker_host

    source = tmp_path / "python.exe"
    target = tmp_path / "python-mapgis-nonx.exe"
    image = bytearray(512)
    struct.pack_into("<I", image, 0x3c, 0x80)
    image[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<H", image, 0x80 + 24, magic)
    struct.pack_into("<H", image, 0x80 + 24 + flag_offset, 0x0100)
    source.write_bytes(image)
    struct.pack_into("<H", image, 0x80 + 24 + flag_offset, 0)
    target.write_bytes(image)
    os.utime(source, ns=(1000000000, 1000000000))
    os.utime(target, ns=(2000000000, 2000000000))
    before = target.stat()

    def reject_write(*args, **kwargs):
        pytest.fail("cached non-NX executable must not require writes or a lock")

    monkeypatch.setattr(worker_host.os, "open", reject_write)
    monkeypatch.setattr(worker_host.os, "utime", reject_write)
    prepared, env = worker_host.prepare_nonx_x86_python(source)
    assert prepared == target
    assert env == dict(os.environ)
    assert target.stat().st_mtime_ns == before.st_mtime_ns
    assert target.read_bytes() == image


def test_openarea_dogserver_lifecycle_preserves_existing_processes(monkeypatch):
    from mapgis_mcp import p1_region_build
    from types import SimpleNamespace

    snapshots = iter(([101], [101, 202], [101]))
    commands = []
    monkeypatch.setattr(p1_region_build.worker_runtime, "_dog_processes", lambda: next(snapshots))

    def taskkill(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(p1_region_build.subprocess, "run", taskkill)
    probe = p1_region_build._dogserver_lifecycle(lambda: {})
    result = probe()
    assert result == {"dogserver_before": [101], "dogserver_after": [101], "orphan_killed": [202]}
    assert commands == [["taskkill", "/PID", "202", "/F"]]


def test_probe_openarea_with_preinit_structure(tmp_path: Path):
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    source = tmp_path / "00_图列.WL"
    shutil.copy2(ROOT / "sdk" / "samples" / "00_图列.WL", source)
    result = probe_openarea_with_preinit(tmp_path, source)
    print("OPENAREA_WITH_PREINIT=" + __import__("json").dumps(result, ensure_ascii=False))
    assert {"globals_before", "globals_after_init", "attempts", "sha256_unchanged",
            "dogserver_before", "dogserver_after", "orphan_killed"} <= result.keys()
    assert result["sha256_unchanged"] is True
    assert result["dialogs_detected"] == []
    assert len(result["attempts"]) == 9
    assert [item["arg3"] for item in result["attempts"]] == list(range(9))
    assert result["orphan_killed"] == []


def test_probe_build_regions_capi_structure(tmp_path: Path):
    from mapgis_mcp import worker_runtime

    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    if not worker_runtime._dog_processes():
        pytest.skip("DogServer67 is not running")
    source = tmp_path / "00_\u56fe\u5217.WL"
    shutil.copy2(ROOT / "sdk" / "samples" / source.name, source)
    result = probe_build_regions_capi(tmp_path, source)
    print("BUILD_REGIONS_CAPI=" + __import__("json").dumps(result, ensure_ascii=False, indent=2))
    assert {"autolinklin", "topocheck", "automakeregion", "saveafile",
            "sha256_unchanged"} <= result.keys()
    assert result["sha256_unchanged"] is True
    assert result["dialogs_detected"] == []


def test_resolve_bas60_exports_contains_core_symbols():
    bas60 = MAPGIS_ROOT / "Program" / "bas60.dll"
    if not bas60.is_file():
        pytest.skip("MapGIS bas60.dll is unavailable")
    exports = resolve_bas60_exports(bas60)
    for symbol in (
        "?_LoadFile@C60_WorkArea@@QAEFXZ",
        "?_SaveFile@C60_WorkArea@@QAEFXZ",
        "??0C60_WorkArea@@QAE@XZ",
        "?_OpenArea@C60_WorkArea@@QAEFFFF@Z",
    ):
        assert symbol in exports
    assert exports["??0C60_WorkArea@@QAE@XZ"] == 0x3850


def test_probe_workarea_rejects_source_outside_workdir(tmp_path: Path):
    outside = tmp_path.parent / "outside.WL"
    with pytest.raises(ValueError):
        probe_workarea_on_copy(outside, tmp_path)


def test_probe_workarea_on_sample_copy(tmp_path: Path):
    if struct.calcsize("P") * 8 != 32:
        pytest.skip("requires 32-bit process")
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    source = tmp_path / "00_图列.WL"
    shutil.copy2(ROOT / "sdk" / "samples" / "00_图列.WL", source)
    result = probe_workarea_on_copy(source, tmp_path)
    assert result["sha256_unchanged"] is True
    assert result["slib_dir"] == r"D:\GIS\mapgis67\Slib"
    assert result["slib_dir_after_dll_load"] == r"D:\GIS\mapgis67\Slib"
    assert result["dialogs_detected"] == []
    assert result["workarea_this_unresolved"] is True


def test_probe_workarea_capi_structure(tmp_path: Path):
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    source = tmp_path / "00_图列.WL"
    shutil.copy2(ROOT / "sdk" / "samples" / "00_图列.WL", source)
    result = probe_workarea_capi(tmp_path, source)
    print("WORKAREA_CAPI=" + __import__("json").dumps(result, ensure_ascii=False))
    assert {"status", "ctor_ok", "openarea_attempts", "loadafile", "sha256_unchanged"} <= result.keys()
    assert result["sha256_unchanged"] is True
    assert result["dialogs_detected"] == []


def test_resolve_vbw60area_exports():
    dll = MAPGIS_ROOT / "Program" / "vbW60Area.dll"
    if not dll.is_file():
        pytest.skip("MapGIS vbW60Area.dll is unavailable")
    exports = resolve_vbw60area_exports(dll)
    expected = {
        "bOpenArea": 0x3270, "bCloseArea": 0x3530, "bLoadFile": 0x3560,
        "bSaveFile": 0x35E0, "bSaveFileAs": 0x3600,
    }
    assert {symbol: exports[symbol] for symbol in expected} == expected


def test_resolve_vb_thunk_targets():
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    result = resolve_vb_thunk_targets(
        MAPGIS_ROOT / "Program" / "vbW60Area.dll",
        MAPGIS_ROOT / "Program" / "bas60.dll",
        {"bOpenArea": 0x1000D190, "bLoadFile": 0x1000D1E4,
         "bSaveFileAs": 0x1000D1E8, "bRegAskLinToArea": 0x1000D908},
    )
    for symbol in ("bOpenArea", "bLoadFile", "bSaveFileAs"):
        entry = result[symbol]
        assert entry["dll"], f"{symbol} 未能归属到任何导入 DLL"
        assert entry["kind"] in {"name", "ordinal"}
        assert entry["value"] not in (None, "")
    assert result["bLoadFile"]["iat_slot"] == "0x1000D1E4"
    # 实测：bLoadFile -> bas60.dll（IAT 0x1000D1E4）。
    # w60area.dll 导入段只有 125 个槽，仅有 ordinal 4/7/12/13；没有 16/31/35/36。
    # w60area.dll 导出表也不存在 ordinal 35/36；bLoadFile 的 IAT 属 bas60.dll。


def test_resolve_vbw60area_exports_includes_observation_stubs():
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    exports = resolve_vbw60area_exports(MAPGIS_ROOT / "Program" / "vbW60Area.dll")
    expected = {"bIsOpenArea": 0x3B10, "bIsAreaEmpty": 0x3B20, "bGetAreaNumber": 0x3240,
                "bGetFirstAreaNo": 0x3250, "bGetNextAreaNo": 0x3260}
    assert {symbol: exports[symbol] for symbol in expected} == expected


def test_resolve_w60area_ordinals():
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    result = resolve_w60area_ordinals(MAPGIS_ROOT / "Program" / "vbW60Area.dll",
                                      MAPGIS_ROOT / "Program" / "w60area.dll")
    expected_symbols = ("bInitWorkArea", "bGetAreaNumber", "bOpenArea", "bCloseArea",
                        "bLoadFile", "bSaveFile", "bIsOpenArea", "bIsAreaEmpty")
    for symbol in expected_symbols:
        assert symbol in result
        assert "target_dll" in result[symbol]
    resolved = result
    print("RESOLVED_ORDINALS=" + __import__("json").dumps(resolved, ensure_ascii=False))
    assert isinstance(resolved, dict)
    assert any(not value["unresolved"] for value in resolved.values())


def test_resolve_basroot_exports():
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    exports = resolve_basroot_exports(MAPGIS_ROOT / "Program" / "basroot.dll")
    expected = {"rt_GetShowErrorFlag": 0xAE10, "rt_SetShowErrorFlag": 0xAE20,
                "rt_SetNetdogServerName": 0xCE40, "rt_SaveNetdogServerName": 0xCE70}
    assert {symbol: exports[symbol] for symbol in expected} == expected


def test_resolve_vbw60area_exports_includes_regask():
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    exports = resolve_vbw60area_exports(MAPGIS_ROOT / "Program" / "vbW60Area.dll")
    assert exports["bRegAskLinToArea"] != 0
    assert exports["bRegAskToArea"] != 0
    assert exports["bRegAskLinToArea"] != exports["bRegAskToArea"]


def test_build_regions_native_vb_generates_wp(tmp_path: Path):
    if struct.calcsize("P") * 8 != 32 and not (Path(__import__("os").environ.get("LOCALAPPDATA", "")) / "mapgis67-mcp" / "venv-x86" / "Scripts" / "python.exe").is_file():
        pytest.skip("32-bit non-NX environment is unavailable")
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    source = tmp_path / "00_图列.WL"
    target = tmp_path / "00_图列.wp"
    shutil.copy2(ROOT / "sdk" / "samples" / "00_图列.WL", source)
    try:
        result = build_regions_native_vb(source, target, workdir=tmp_path)
    except (FileNotFoundError, OSError) as exc:
        pytest.skip(f"32-bit native environment unavailable: {exc}")
    assert "open_load_matrix" in result
    assert "regask_attempts" in result
    assert "load_outcome" in result
    assert result["return_semantics_guess"] in {"zero_is_success", "zero_is_neutral", "unknown"}
    assert result["load_outcome"]["return_semantics_guess"] in {"zero_is_success", "zero_is_neutral", "unknown"}
    assert result["source_sha256_after"] == result["source_sha256_before"]
    assert result["staging_residue"] == []
    assert result["dialogs_detected"] == []
    assert result["status"] in ("success", "failed")
    if result["status"] == "failed":
        assert result["target_exists"] is False
        assert result["failed_step"]
        assert result["reason"] != "ERR_BLOADFILE_FAILED"
        assert result["reason"] in {"ERR_LOAD_NO_SIDE_EFFECT", "ERR_TOPO_ENTRY_NOT_RELEASED", "ERR_REGASK_NO_NONZERO_RETURN", "ERR_MODAL_DIALOG_BLOCKED"} or ":" in result["reason"]
    else:
        assert result["target_exists"] is True
    if result["target_exists"]:
        assert result["target_size"] > 0
        assert result["readback"]["ok"] is True


def test_probe_gis_env_paths_all_segments_resolve(tmp_path):
    """五段注入路径必须都 resolve 到真实存在的目录；CUR 段记录与 MCONFIG 的偏差。"""
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    import json
    import os
    result = probe_gis_env_paths(tmp_path)
    assert result["segments"]["clib"]["exists_resolved"] is True
    assert result["segments"]["sys"]["exists_resolved"] is True
    assert result["segments"]["slib"]["exists_resolved"] is True
    assert result["segments"]["cur"]["injected_str"] == str(Path.cwd())
    assert result["orphan_killed"] == []
    assert result["dogserver_post_pids"] == result["dogserver_pre_pids"]


def test_probe_iworkarea_clsid_returns_structure(tmp_path: Path):
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    result = probe_iworkarea_clsid(tmp_path)
    assert "supporting_clsids" in result
    assert "working_clsid" in result


def test_probe_workarea_coclass_structure(tmp_path: Path):
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    result = probe_workarea_coclass(tmp_path)
    if result.get("status") == "skipped" or not result.get("results"):
        pytest.skip(f"DogServer not running: {result.get('reason', 'no results')}")
    assert "results" in result
    assert len(result["results"]) == 2
    assert "dllgetclassobject_addr" in result


def test_probe_area_coclasses_structure(tmp_path: Path):
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    result = probe_area_coclasses(tmp_path)
    if result.get("status") == "skipped" or not result.get("results"):
        pytest.skip(f"DogServer not running: {result.get('reason', 'no results')}")
    assert "results" in result and len(result["results"]) == 7
    assert "creatable" in result
    assert "com_mode" in result and "hr_coinitializeex" in result
    assert {attempt["com_mode"] for attempt in result["attempts"]} == {"STA", "MTA"}


def test_detect_modal_dialogs_ignores_foreign_titled_windows():
    from mapgis_mcp import worker_runtime
    dialogs = worker_runtime.detect_modal_dialogs(auto_dismiss=False)
    assert not any(item["class_name"] != "#32770" and item["pid"] != os.getpid() for item in dialogs)


def test_own_process_window_recognizes_current_process():
    from mapgis_mcp import worker_runtime
    assert worker_runtime._is_own_process_window(os.getpid()) is True


def test_probe_linarea_appendfile_structure(tmp_path: Path):
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    source = tmp_path / "00_图列.WL"
    shutil.copy2(ROOT / "sdk" / "samples" / "00_图列.WL", source)
    result = probe_linarea_appendfile(tmp_path, source)
    print("LINAREA_APPENDFILE=" + __import__("json").dumps(result, ensure_ascii=False))
    assert {"status", "count_before", "appendfile", "sha256_unchanged"} <= result.keys()
    assert result["sha256_unchanged"] is True
    assert result["dialogs_detected"] == []


def test_probe_iworkarea_load_structure(tmp_path: Path):
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    source = tmp_path / "00_图列.WL"
    shutil.copy2(ROOT / "sdk" / "samples" / "00_图列.WL", source)
    result = probe_iworkarea_load(tmp_path, source)
    print("IWORKAREA_LOAD=" + __import__("json").dumps(result, ensure_ascii=False))
    assert {"status", "load", "sha256_unchanged"} <= result.keys()
    assert result["sha256_unchanged"] is True
    assert result["dialogs_detected"] == []


def test_probe_regfree_activation_returns_structure(tmp_path: Path):
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    from mapgis_mcp import worker_runtime
    if not worker_runtime._dog_processes():
        pytest.skip("DogServer67 is not running")
    result = probe_regfree_activation(tmp_path)
    assert isinstance(result, dict)
    assert {"module", "loaded", "activation_ok"} <= result.keys()


def test_verify_rt_loadenv_patch_repeatable():
    if struct.calcsize("P") * 8 != 32:
        pytest.skip("requires 32-bit process")
    if not MAPGIS_ROOT.is_dir():
        pytest.skip("D:\\GIS\\mapgis67 is unavailable")
    result = verify_rt_loadenv_patch_repeatable(3)
    assert result["all_patched"] is True
    assert result["all_slib_ok"] is True
    assert len(result["results"]) == 3


def test_prepare_nonx_python_matching_executable_is_read_only(tmp_path: Path, monkeypatch):
    import sys
    from mapgis_mcp.worker_host import prepare_nonx_x86_python

    source = tmp_path / "python.exe"
    shutil.copy2(sys.executable, source)
    target, first_env = prepare_nonx_x86_python(source)
    before = target.read_bytes()
    before_stat = target.stat()
    original_open = Path.open
    opened_modes = []

    def checked_open(path, mode="r", *args, **kwargs):
        opened_modes.append((str(path), mode))
        return original_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", checked_open)
    again, second_env = prepare_nonx_x86_python(source)
    assert all(
        "r" in mode and not any(flag in mode for flag in "+wax")
        for _, mode in opened_modes
    ), f"write mode detected: {opened_modes}"
    assert again == target
    assert second_env == first_env
    assert target.stat().st_size == before_stat.st_size
    assert target.stat().st_mtime_ns == before_stat.st_mtime_ns == source.stat().st_mtime_ns
    monkeypatch.setattr(Path, "open", original_open)
    assert target.read_bytes() == before
    assert not target.with_suffix(".exe.lock").exists()


@pytest.mark.parametrize("body_fails", [False, True])
def test_managed_dogserver_starts_and_reclaims_only_owned_pid(monkeypatch, tmp_path, body_fails):
    if os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") == "1":
        pytest.skip("external DogServer mode: lifecycle is managed outside the sandbox")
    from mapgis_mcp import p1_region_build as module
    from types import SimpleNamespace

    snapshots = iter(([], [], [202], [202], [303], [303]))
    commands, launches, sleeps = [], [], []
    monkeypatch.setattr(module.worker_runtime, "_dog_processes", lambda: next(snapshots))
    monkeypatch.setattr(module.worker_runtime, "_mapgis_root", lambda root: tmp_path)
    monkeypatch.setattr(module.time, "sleep", sleeps.append)

    def launch(command, **kwargs):
        launches.append((command, kwargs))
        return SimpleNamespace(pid=202, poll=lambda: 0)

    monkeypatch.setattr(module.subprocess, "Popen", launch)
    monkeypatch.setattr(module.subprocess, "run", lambda command, **kwargs: commands.append(command))
    try:
        with module._managed_dogserver(tmp_path) as dog:
            assert dog["before"] == []
            assert dog["started"] == [202]
            assert dog["after_start"] == [202]
            if body_fails:
                raise ValueError("probe failed")
    except ValueError:
        assert body_fails
    assert dog["orphan_killed"] == [202]
    assert dog["dogserver_after"] == [303]
    assert commands == [["taskkill", "/PID", "202", "/F"]]
    assert launches[0][0] == [str(tmp_path / "DogServer67.exe")]
    assert launches[0][1]["cwd"] == str(tmp_path)
    assert launches[0][1]["creationflags"] == (
        getattr(module.subprocess, "DETACHED_PROCESS", 0)
        | getattr(module.subprocess, "CREATE_NO_WINDOW", 0))
    for stream in ("stdin", "stdout", "stderr"):
        assert launches[0][1][stream] == module.subprocess.DEVNULL
    assert sleeps == [0.1, 2]


def test_managed_dogserver_preserves_existing_and_foreign_pids(monkeypatch):
    if os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") == "1":
        pytest.skip("external DogServer mode: lifecycle is managed outside the sandbox")
    from mapgis_mcp import p1_region_build as module

    snapshots = iter(([101], [101], [101, 303], [101, 303]))
    monkeypatch.setattr(module.worker_runtime, "_dog_processes", lambda: next(snapshots))

    def forbidden(*args, **kwargs):
        pytest.fail("existing and unrelated DogServer processes must be preserved")

    monkeypatch.setattr(module.subprocess, "Popen", forbidden)
    monkeypatch.setattr(module.subprocess, "run", forbidden)
    with module._managed_dogserver() as dog:
        assert dog["started"] == []
    assert dog["before"] == [101]
    assert dog["orphan_killed"] == []
    assert dog["dogserver_after"] == [101, 303]


def test_managed_dogserver_timeout_reclaims_owned_process(monkeypatch, tmp_path):
    if os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") == "1":
        pytest.skip("external DogServer mode: lifecycle is managed outside the sandbox")
    from mapgis_mcp import p1_region_build as module
    from types import SimpleNamespace

    commands = []
    clock = iter((0, 10))
    monkeypatch.setattr(module.worker_runtime, "_dog_processes", lambda: [])
    monkeypatch.setattr(module.worker_runtime, "_mapgis_root", lambda root: tmp_path)
    monkeypatch.setattr(module.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(module.subprocess, "Popen", lambda *args, **kwargs: SimpleNamespace(pid=202, poll=lambda: 0))
    monkeypatch.setattr(module.subprocess, "run", lambda command, **kwargs: commands.append(command))
    with pytest.raises(RuntimeError, match="^ERR_DOGSERVER_START_FAILED$"):
        with module._managed_dogserver():
            pytest.fail("probe must not run after startup failure")
    assert commands == [["taskkill", "/PID", "202", "/F"]]


@pytest.mark.parametrize("startup_fails", [False, True])
def test_managed_dogserver_failed_taskkill_cannot_claim_cleanup(monkeypatch, tmp_path, startup_fails):
    if os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") == "1":
        pytest.skip("external DogServer mode: lifecycle is managed outside the sandbox")
    from mapgis_mcp import p1_region_build as module
    from types import SimpleNamespace

    snapshots = iter(([], [], [], [])) if startup_fails else iter(([], [202], [202], [], []))
    clock = iter((0, 10))
    commands = []
    monkeypatch.setattr(module.worker_runtime, "_dog_processes", lambda: next(snapshots))
    monkeypatch.setattr(module.worker_runtime, "_mapgis_root", lambda root: tmp_path)
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(module.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(module.subprocess, "Popen", lambda *args, **kwargs: SimpleNamespace(pid=202, poll=lambda: None))

    def failed_kill(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=1, stderr=b"Access denied")

    monkeypatch.setattr(module.subprocess, "run", failed_kill)
    expected = "ERR_DOGSERVER_START_FAILED" if startup_fails else "ERR_DOGSERVER_CLEANUP_FAILED"
    with pytest.raises(RuntimeError, match="^" + expected + "$") as raised:
        with module._managed_dogserver():
            assert not startup_fails
    assert raised.value.dogserver["orphan_killed"] == []
    assert raised.value.dogserver["cleanup_failed"] is True
    assert raised.value.dogserver["cleanup_returncode"] == 1
    assert raised.value.dogserver["cleanup_error"] == "Access denied"
    assert commands == [["taskkill", "/PID", "202", "/F"]]


@pytest.mark.parametrize("operation", ["savefile_baseline", "build_regions_capi"])
def test_managed_probe_publishes_cleanup_after_child(monkeypatch, tmp_path, operation):
    from mapgis_mcp import p1_region_build as module
    from types import SimpleNamespace

    source = tmp_path / "input.WL"
    source.write_bytes(b"isolated copy")
    snapshots = iter(([], [202], [202], [], []))
    commands = []
    monkeypatch.setattr(module.worker_runtime, "_dog_processes", lambda: next(snapshots))
    monkeypatch.setattr(module.worker_runtime, "_mapgis_root", lambda root: tmp_path)
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(module.subprocess, "Popen", lambda *args, **kwargs: SimpleNamespace(pid=202, poll=lambda: 0))
    monkeypatch.setattr(module.subprocess, "run", lambda command, **kwargs: commands.append(command))

    def attempt(workdir, copied, action, options):
        assert commands == []
        assert action == operation
        return {"savefile": {"ret": 1, "changed": True}, "automakeregion": {"ret": 0}}

    monkeypatch.setattr(module, "_r24_attempt", attempt)
    result = getattr(module, "probe_" + operation)(tmp_path, source)
    for key in ("dogserver_before", "dogserver_after", "orphan_killed"):
        assert key in result
