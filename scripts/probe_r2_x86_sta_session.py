#!/usr/bin/env python3
"""Safely probe x86 Python STA initialization and console-session inheritance.

This is an empty pywin32/Windows session probe only. It does not import or load
MapGIS modules, DLLs, OCXs, or COM components and does not access samples.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from ctypes import wintypes

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INVENTORY = ROOT / "docs/research/r2-local-evidence/x86-runtime-inventory.json"
DEFAULT_OUTPUT = ROOT / "docs/research/r2-local-evidence/x86-sta-session-probe.json"
TIMEOUT_SECONDS = 10.0

CHILD_SOURCE = r'''import ctypes, json, os, struct, sys
from ctypes import wintypes
result = {"pid": os.getpid(), "python_version": sys.version.split()[0], "bits": struct.calcsize("P") * 8}
sid = wintypes.DWORD(0)
if not ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid)):
    raise ctypes.WinError()
result["session_id"] = int(sid.value)
import pythoncom
initialized = False
try:
    pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
    initialized = True
    apartment_type = wintypes.INT(-1)
    apartment_qualifier = wintypes.INT(-1)
    ole32 = ctypes.windll.ole32
    ole32.CoGetApartmentType.argtypes = [ctypes.POINTER(wintypes.INT), ctypes.POINTER(wintypes.INT)]
    ole32.CoGetApartmentType.restype = ctypes.c_long
    hr = ole32.CoGetApartmentType(ctypes.byref(apartment_type), ctypes.byref(apartment_qualifier))
    if hr < 0:
        raise OSError(f"CoGetApartmentType failed: HRESULT 0x{hr & 0xffffffff:08x}")
    result["apartment_type"] = int(apartment_type.value)
    result["apartment_qualifier"] = int(apartment_qualifier.value)
    result["apartment_type_name"] = {0: "STA", 3: "MAINSTA"}.get(result["apartment_type"], str(result["apartment_type"]))
finally:
    if initialized:
        pythoncom.CoUninitialize()
print(json.dumps(result, separators=(",", ":")))
'''


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path.resolve())


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("top-level JSON must be an object")
    return value


def query_wts_session(session_id: int) -> dict[str, Any]:
    wts = ctypes.WinDLL("Wtsapi32.dll", use_last_error=True)
    wts.WTSQuerySessionInformationW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.INT,
        ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(wintypes.DWORD),
    ]
    wts.WTSQuerySessionInformationW.restype = wintypes.BOOL
    wts.WTSFreeMemory.argtypes = [wintypes.LPVOID]
    wts.WTSFreeMemory.restype = None

    def get(info_class: int, is_string: bool) -> Any:
        pointer = wintypes.LPWSTR()
        size = wintypes.DWORD(0)
        ok = wts.WTSQuerySessionInformationW(
            None, session_id, info_class, ctypes.byref(pointer), ctypes.byref(size)
        )
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not pointer:
                raise RuntimeError(f"WTS query returned null for info class {info_class}")
            if is_string:
                return ctypes.wstring_at(pointer)
            return ctypes.cast(pointer, ctypes.POINTER(wintypes.DWORD)).contents.value
        finally:
            if pointer:
                wts.WTSFreeMemory(pointer)

    return {
        "connect_state_value": get(8, False),  # WTSConnectState
        "winstation_name": get(6, True),       # WTSWinStationName
    }


def build_record(inventory_path: Path, output_path: Path) -> dict[str, Any]:
    blockers: list[str] = []
    refs: list[dict[str, str]] = []
    inventory: dict[str, Any] = {}
    if not inventory_path.is_file():
        blockers.append("X86_RUNTIME_INVENTORY_MISSING")
    else:
        inventory = read_json(inventory_path)
        refs.append({"path": relative(inventory_path), "sha256": sha256_file(inventory_path)})

    isolated = inventory.get("isolated_runtime") if isinstance(inventory.get("isolated_runtime"), dict) else {}
    venv = isolated.get("venv_python") if isinstance(isolated.get("venv_python"), dict) else {}
    interpreter_text = venv.get("path")
    child_python = Path(interpreter_text) if isinstance(interpreter_text, str) and interpreter_text else None
    if child_python is None or not child_python.is_file():
        blockers.append("X86_VENV_INTERPRETER_MISSING")

    parent_pid = __import__("os").getpid()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    kernel.ProcessIdToSessionId.restype = wintypes.BOOL
    parent_sid = wintypes.DWORD(0)
    if not kernel.ProcessIdToSessionId(parent_pid, ctypes.byref(parent_sid)):
        raise ctypes.WinError(ctypes.get_last_error())
    parent_session_id = int(parent_sid.value)
    console_session_id = int(kernel.WTSGetActiveConsoleSessionId())
    parent_wts = query_wts_session(parent_session_id) if parent_session_id > 0 else {}
    parent_interactive = (
        parent_session_id > 0
        and parent_session_id == console_session_id
        and parent_wts.get("connect_state_value") == 0  # WTSActive
        and parent_wts.get("winstation_name") == "Console"
    )
    if not parent_interactive:
        blockers.append("PARENT_NOT_ACTIVE_CONSOLE_SESSION")

    command = [str(child_python), "-B", "-c", CHILD_SOURCE] if child_python else []
    child_raw = ""
    child_stderr = ""
    child_exit: int | None = None
    child_record: dict[str, Any] = {}
    timed_out = False
    if parent_interactive and child_python is not None:
        try:
            completed = subprocess.run(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, timeout=TIMEOUT_SECONDS, check=False,
                text=True, encoding="utf-8", errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            child_exit = completed.returncode
            child_raw = completed.stdout
            child_stderr = completed.stderr
            if completed.returncode == 0:
                try:
                    child_record = json.loads(completed.stdout.strip().splitlines()[-1])
                except (IndexError, json.JSONDecodeError):
                    blockers.append("X86_CHILD_OUTPUT_INVALID")
            else:
                blockers.append("X86_CHILD_PROBE_FAILED")
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            child_exit = None
            child_raw = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            child_stderr = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
            blockers.append("X86_CHILD_PROBE_TIMEOUT")

    child_session_matches = bool(child_record) and child_record.get("session_id") == parent_session_id
    child_is_32_bit = child_record.get("bits") == 32
    child_sta = child_record.get("apartment_type_name") in {"STA", "MAINSTA"} and child_record.get("apartment_type") in {0, 3}
    if parent_interactive and child_record and not child_is_32_bit:
        blockers.append("X86_CHILD_BITNESS_MISMATCH")
    if parent_interactive and child_record and not child_session_matches:
        blockers.append("CHILD_SESSION_MISMATCH")
    if parent_interactive and child_record and not child_sta:
        blockers.append("CHILD_STA_NOT_CONFIRMED")

    return {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "probe": "empty-x86-python-sta-session-inheritance",
        "attempted_mapgis_call": False,
        "mapgis_worker_tested": False,
        "parent": {
            "pid": parent_pid,
            "session_id": parent_session_id,
            "active_console_session_id": console_session_id,
            "wts_connect_state": "Active" if parent_wts.get("connect_state_value") == 0 else parent_wts.get("connect_state_value"),
            "winstation_name": parent_wts.get("winstation_name"),
            "current_control_process_interactive_session_ready": parent_interactive,
        },
        "child": {
            "python_path": str(child_python) if child_python else None,
            "pid": child_record.get("pid"),
            "python_version": child_record.get("python_version"),
            "bits": child_record.get("bits"),
            "session_id": child_record.get("session_id"),
            "session_matches_parent": child_session_matches,
            "pythoncom_sta_initialized_and_uninitialized": child_sta,
            "apartment_type": child_record.get("apartment_type"),
            "apartment_type_name": child_record.get("apartment_type_name"),
            "apartment_qualifier": child_record.get("apartment_qualifier"),
            "exit_code": child_exit,
            "timed_out": timed_out,
            "stdout_raw": child_raw,
            "stderr_raw": child_stderr,
        },
        "stable_summary": {
            "parent_active_console_ready": parent_interactive,
            "child_is_32_bit": child_is_32_bit,
            "child_session_matches_parent": child_session_matches,
            "child_sta_confirmed": child_sta,
            "child_probe_succeeded": child_exit == 0 and not timed_out and not blockers,
            "future_mapgis_worker_session_inheritance": "not tested; empty Python child only",
        },
        "command": command,
        "timeout_seconds": TIMEOUT_SECONDS,
        "source_sha256": sha256_file(Path(__file__)),
        "inventory_ref": refs,
        "blockers": blockers,
        "safety": {
            "mapgis_module_imported": False,
            "mapgis_dll_ocx_loaded_or_called": False,
            "com_component_instantiated": False,
            "sample_accessed": False,
            "service_gui_or_worker_started": False,
            "only_empty_python_child_started": child_exit is not None or timed_out,
        },
        "limitations": [
            "This checks only x86 Python, pywin32 STA setup, and ordinary child-process session inheritance.",
            "It does not test MapGIS native calls, a MapGIS Worker, dialog detection, native write, readback, or GUI agreement.",
            "The child is an empty Python probe; real Worker session behavior and safety remain unverified.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    record = build_record(args.inventory, args.output)
    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    record["invocation"] = {"executable": sys.executable, "argv": sys.argv, "output_path": relative(output), "exit_code": 0}
    output.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"JSON: {output}")
    print(f"parent_session={record['parent']['session_id']} active_console={record['parent']['active_console_session_id']} state={record['parent']['wts_connect_state']} station={record['parent']['winstation_name']}")
    print(f"parent_ready={str(record['stable_summary']['parent_active_console_ready']).lower()} child_bits={record['child']['bits']} child_session={record['child']['session_id']} child_session_matches={str(record['stable_summary']['child_session_matches_parent']).lower()} sta={str(record['stable_summary']['child_sta_confirmed']).lower()}")
    print(f"probe_succeeded={str(record['stable_summary']['child_probe_succeeded']).lower()} blockers={len(record['blockers'])}")
    return 0 if not record["blockers"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
