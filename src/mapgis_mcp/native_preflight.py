"""Fail-closed gate ported from bin_topology_probe_h.py, without DLL loading."""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import subprocess


READINESS_EVIDENCE_ENV = "MAPGIS_DOGSERVER_READINESS_EVIDENCE"


def process_status() -> dict:
    script = (
        "$ErrorActionPreference='Stop'; try { "
        "$items=@(Get-Process | Where-Object { $_.ProcessName -eq 'DogServer67' } "
        "| Select-Object Id,ProcessName); "
        "ConvertTo-Json -InputObject $items -Compress } catch { exit 2 }"
    )
    try:
        completed = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if completed.returncode:
            raise OSError("process enumeration failed")
        items = json.loads(completed.stdout.decode("utf-8-sig"))
        if not isinstance(items, list):
            raise ValueError("unexpected process-list payload")
        pids = sorted(item["Id"] for item in items)
        if any(type(pid) is not int or pid <= 0 for pid in pids):
            raise ValueError("invalid process id")
        return dict(status="enumerated", process_name="DogServer67",
                    enumeration_succeeded=True, process_seen=bool(pids), pids=pids)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        return dict(status="probe_denied", enumeration_succeeded=False, error=str(error))


def valid_evidence(evidence) -> bool:
    if not (
        isinstance(evidence, dict)
        and evidence.get("verified") is True
        and evidence.get("ready") is True
        and isinstance(evidence.get("source"), str)
        and bool(evidence["source"].strip())
        and evidence["source"].strip().casefold() not in {"process_enumeration", "process_query"}
        and isinstance(evidence.get("checked_at"), str)
    ):
        return False
    try:
        datetime.fromisoformat(evidence["checked_at"].replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def dogserver_preflight(status, readiness_evidence=None, evidence_path=None) -> dict:
    status = status if isinstance(status, dict) else {}
    pids = status.get("pids")
    enumerated = (
        status.get("status") == "enumerated"
        and status.get("process_name") == "DogServer67"
        and status.get("enumeration_succeeded") is True
        and isinstance(pids, list)
        and all(type(pid) is int and pid > 0 for pid in pids)
        and type(status.get("process_seen")) is bool
        and status["process_seen"] == bool(pids)
    )
    code = "ERR_DOGSERVER_STATUS_UNKNOWN"
    if enumerated and not pids:
        code = "ERR_DOGSERVER_NOT_RUNNING"
    elif enumerated and valid_evidence(readiness_evidence):
        return dict(allowed=True, code=None, observed=status, readiness_evidence=dict(
            path=str(evidence_path) if evidence_path is not None else None,
            **{name: readiness_evidence[name] for name in ("source", "verified", "ready", "checked_at")},
        ))
    return dict(allowed=False, code=code, observed=status)


def check_readiness() -> dict:
    path = os.environ.get(READINESS_EVIDENCE_ENV)
    try:
        evidence = json.loads(Path(path).read_text(encoding="utf-8")) if path else None
    except (OSError, ValueError, TypeError, RecursionError):
        evidence = None
    return dogserver_preflight(process_status(), evidence, path)
