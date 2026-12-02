#!/usr/bin/env python3
"""Read-only inventory of isolated x86 Python preparation and R2 prerequisites."""
from __future__ import annotations
import ctypes
import hashlib
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
BASE = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\ASUS\AppData\Local")) / "mapgis67-mcp"
PY_X86 = BASE / "python-3.14.10-x86" / "python.exe"
VENV_X86 = BASE / "venv-x86" / "Scripts" / "python.exe"
INSTALLER = BASE / "python-3.14.10-x86-installer.exe"
NUPKG = BASE / "pythonx86-3.14.10.nupkg"
ZIP = BASE / "pythonx86-3.14.10.zip"
CLONE_ROOT = BASE / "write-probe"
GUI = [Path(r"D:\AI Playground\GIS\mapgis67\program\MapSee6x.exe"), Path(r"D:\GIS\mapgis67\program\MapSee6x.exe")]
SERVICE_EVIDENCE = REPO / "docs/research/licence-service-check-2026-12-02.json"


def digest(p: Path) -> str | None:
    if not p.is_file(): return None
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""): h.update(block)
    return h.hexdigest()


def probe(p: Path) -> dict[str, Any]:
    if not p.is_file(): return {"path": str(p), "exists": False}
    code = "import sys,struct,platform; print(sys.executable); print(platform.python_version()); print(struct.calcsize('P')*8); print(getattr(sys,'_base_executable',''))"
    r = subprocess.run([str(p), "-c", code], capture_output=True, text=True, timeout=20, check=False)
    lines = r.stdout.strip().splitlines()
    return {"path": str(p), "exists": True, "returncode": r.returncode, "stdout": r.stdout.strip(), "stderr": r.stderr.strip(), "version": lines[1] if len(lines)>1 else None, "bits": int(lines[2]) if len(lines)>2 and lines[2].isdigit() else None, "base_executable": lines[3] if len(lines)>3 else None}


def pip_show(p: Path, package: str) -> dict[str, Any]:
    if not p.is_file(): return {"status": "python_missing"}
    r = subprocess.run([str(p), "-m", "pip", "show", package], capture_output=True, text=True, timeout=30, check=False)
    return {"returncode": r.returncode, "installed": r.returncode == 0 and r.stdout.startswith("Name:"), "stdout": r.stdout.strip(), "stderr": r.stderr.strip()}


def main() -> int:
    launcher = subprocess.run(["py.exe", "-0p"], capture_output=True, text=True, timeout=15, check=False)
    sid = ctypes.c_ulong(); sid_ok = bool(ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid))) if os.name == "nt" else False
    worker_files = sorted(str(p.relative_to(REPO)) for b in (REPO/"src", REPO/"scripts") if b.exists() for p in b.rglob("*") if p.is_file() and any(t in p.name.casefold() for t in ("worker", "harness")))
    try:
        from pymapgis import Reader
        sample = REPO / "sdk/samples/01_图列.WT"
        with Reader(sample) as rd: sample_info = {"path": str(sample), "exists": sample.is_file(), "read_status": "success", "feature_count": len(rd), "shape_type": str(rd.shapeType)}
    except Exception as exc:
        sample_info = {"read_status": "error", "error": f"{type(exc).__name__}: {exc}"}
    svc = subprocess.run(["sc.exe", "queryex", "zdLccSvc"], capture_output=True, text=True, timeout=15, check=False)
    gui_processes = subprocess.run(["powershell.exe", "-NoProfile", "-Command", "Get-Process -Name MapSee6x -ErrorAction SilentlyContinue | Select-Object ProcessName,Id,SessionId | ConvertTo-Json -Compress"], capture_output=True, text=True, timeout=20, check=False)
    svc_evidence = json.loads(SERVICE_EVIDENCE.read_text(encoding="utf-8-sig")) if SERVICE_EVIDENCE.is_file() else {}
    att = svc_evidence.get("StartAttempt", {})
    report = {
        "schema_version": 1,
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "read-only inventory; no install/download/service/GUI/Worker launch, no DLL/COM call, no sample clone/write",
        "launcher": {"command": ["py.exe", "-0p"], "returncode": launcher.returncode, "stdout": launcher.stdout.strip(), "stderr": launcher.stderr.strip()},
        "isolated_runtime": {
            "base_directory": str(BASE), "python": probe(PY_X86), "venv_python": probe(VENV_X86),
            "venv_pywin32": pip_show(VENV_X86, "pywin32"), "venv_mapgis2shp": pip_show(VENV_X86, "mapgis2shp"),
            "installer": {"path": str(INSTALLER), "exists": INSTALLER.is_file(), "size_bytes": INSTALLER.stat().st_size if INSTALLER.is_file() else None, "sha256": digest(INSTALLER), "signature_status": "Valid / Python Software Foundation (previous read-only PowerShell check)" if INSTALLER.is_file() else None},
            "nupkg": {"path": str(NUPKG), "exists": NUPKG.is_file(), "size_bytes": NUPKG.stat().st_size if NUPKG.is_file() else None, "sha256": digest(NUPKG)},
            "zip": {"path": str(ZIP), "exists": ZIP.is_file(), "size_bytes": ZIP.stat().st_size if ZIP.is_file() else None, "sha256": digest(ZIP)},
            "package_archive_hashes_equal": bool(NUPKG.is_file() and ZIP.is_file() and digest(NUPKG) == digest(ZIP)),
            "official_upstream_checksum_comparison": "not performed; local hash is recorded, installer Authenticode publisher was valid",
        },
        "worker": {"repo_filename_candidates": worker_files, "native_worker_ready": False},
        "session": {"query_ok": sid_ok, "session_id": sid.value if sid_ok else None, "interactive_gt_zero": bool(sid_ok and sid.value > 0)},
        "sample": sample_info,
        "clone": {"path": str(CLONE_ROOT), "exists": CLONE_ROOT.exists(), "created_by_check": False},
        "gui_candidates": [{"path": str(p), "exists": p.is_file(), "launched_by_check": False} for p in GUI],
        "gui_process_query": {"returncode": gui_processes.returncode, "stdout": gui_processes.stdout.strip(), "stderr": gui_processes.stderr.strip()},
        "licence_service": {"current_query_returncode": svc.returncode, "current_query_stdout": svc.stdout.strip(), "current_query_stderr": svc.stderr.strip(), "prior_authorized_start_succeeded": att.get("Succeeded"), "prior_start_error": att.get("Error", {}).get("Message"), "retry_performed": False},
        "changes_applied": {"downloaded_by_check": False, "installed_by_check": False, "path_or_registry_modified": False, "service_configuration_changed": False, "sample_modified": False, "clone_created": False, "worker_or_gui_started": False, "dll_or_com_called": False, "native_write_attempted": False},
    }
    out = REPO / "docs/research/r2-local-evidence/x86-runtime-inventory.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(out), "x86_python_installed": report["isolated_runtime"]["python"].get("bits") == 32, "x86_venv_bits": report["isolated_runtime"]["venv_python"].get("bits"), "pywin32_installed": report["isolated_runtime"]["venv_pywin32"].get("installed"), "mapgis2shp_in_x86_venv": report["isolated_runtime"]["venv_mapgis2shp"].get("installed"), "x86_worker_ready": False, "session_id": report["session"].get("session_id"), "sample_readback": sample_info.get("read_status"), "clone_exists": CLONE_ROOT.exists(), "gui_candidates": sum(x["exists"] for x in report["gui_candidates"]), "gui_running_processes": bool(gui_processes.stdout.strip()), "service_stopped": "STATE              : 1  STOPPED" in svc.stdout, "prior_service_attempt_succeeded": att.get("Succeeded"), "no_actions_taken": True}, ensure_ascii=False, indent=2))
    return 0 if report["isolated_runtime"]["python"].get("bits") == 32 and report["isolated_runtime"]["venv_python"].get("bits") == 32 else 1

if __name__ == "__main__": raise SystemExit(main())
