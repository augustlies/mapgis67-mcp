#!/usr/bin/env python3
"""Read-only current-process WTS/console-session readiness probe for Windows."""
from __future__ import annotations
import argparse
import ctypes
import json
import os
import sys
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STATE_NAMES = {0: "Active", 1: "Connected", 2: "ConnectQuery", 3: "Shadow", 4: "Disconnected", 5: "Idle", 6: "Listen", 7: "Reset", 8: "Down", 9: "Init"}
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TH32CS_SNAPPROCESS = 0x00000002

class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
    ]


def read_wts(session_id: int, info_class: int, kind: str):
    buffer = ctypes.c_void_p()
    size = wintypes.DWORD()
    ok = ctypes.windll.wtsapi32.WTSQuerySessionInformationW(None, session_id, info_class, ctypes.byref(buffer), ctypes.byref(size))
    if not ok:
        return {"ok": False, "winerror": ctypes.get_last_error()}
    try:
        if kind == "dword":
            return {"ok": True, "value": ctypes.cast(buffer, ctypes.POINTER(wintypes.DWORD)).contents.value}
        return {"ok": True, "value": ctypes.wstring_at(buffer)}
    finally:
        ctypes.windll.wtsapi32.WTSFreeMemory(buffer)


def explorer_in_session(session_id: int) -> dict:
    kernel = ctypes.windll.kernel32
    snap = kernel.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    invalid = ctypes.c_void_p(-1).value
    if snap == invalid:
        return {"query_ok": False, "winerror": ctypes.get_last_error(), "present": None}
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(entry)
    found = []
    try:
        ok = kernel.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.casefold() == "explorer.exe":
                pid = int(entry.th32ProcessID)
                actual_session = wintypes.DWORD()
                if kernel.ProcessIdToSessionId(pid, ctypes.byref(actual_session)):
                    if actual_session.value == session_id:
                        found.append(pid)
            ok = kernel.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snap)
    return {"query_ok": True, "present": bool(found), "pids": found}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=REPO / "docs/research/r2-local-evidence/interactive-session-readiness.json")
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else REPO / args.output
    if output.exists():
        parser.error(f"refusing to overwrite existing output: {output}")
    if os.name != "nt":
        parser.error("this probe is Windows-only")

    pid = os.getpid()
    sid = wintypes.DWORD()
    pid_ok = bool(ctypes.windll.kernel32.ProcessIdToSessionId(pid, ctypes.byref(sid)))
    session_id = int(sid.value) if pid_ok else None
    if session_id is not None:
        state = read_wts(session_id, 8, "dword")  # WTSConnectState
        station = read_wts(session_id, 6, "string")  # WTSWinStationName
        explorer = explorer_in_session(session_id)
    else:
        state, station, explorer = {"ok": False}, {"ok": False}, {"query_ok": False, "present": None}
    state_value = state.get("value")
    active_console = bool(pid_ok and session_id and session_id > 0 and state_value == 0 and station.get("value") == "Console" and explorer.get("present") is True)

    report = {
        "schema_version": 1,
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "method": "read-only Windows API calls in the current process; no external process launch, GUI, Worker, service, sample or registry access",
        "current_process": {"pid": pid, "session_query_ok": pid_ok, "session_id": session_id},
        "wts_connect_state": state,
        "wts_connect_state_name": STATE_NAMES.get(state_value, "unknown"),
        "wts_winstation_name": station,
        "explorer_in_same_session": explorer,
        "current_control_process_interactive_session_ready": active_console,
        "future_worker_session_inheritance": "unknown/not tested; no Worker was started",
        "worker_sta_watchdog_timeout": "unknown/not tested; no Worker exists/was started by this probe",
        "safety": {"processes_started_by_probe": False, "service_or_gui_started": False, "sample_accessed": False, "registry_accessed": False, "dll_or_com_called": False, "files_modified_except_output": False},
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {"output": str(output), "session_id": session_id, "wts_state": report["wts_connect_state_name"], "winstation": station.get("value"), "explorer_in_same_session": explorer.get("present"), "current_control_process_interactive_session_ready": active_console, "future_worker_session_inheritance": "unknown/not tested"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if active_console else 2

if __name__ == "__main__":
    raise SystemExit(main())
