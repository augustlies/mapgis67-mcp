"""Fail-closed gate ported from bin_topology_probe_h.py, without DLL loading."""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import subprocess


READINESS_EVIDENCE_ENV = "MAPGIS_DOGSERVER_READINESS_EVIDENCE"
LICENSE_MODE_ENV = "MAPGIS_LICENSE_MODE"
HARDWARE_DOG_MATCH_ENV = "MAPGIS_HARDWARE_DOG_MATCH"
EXTERNAL_ENV = "MAPGIS_DOGSERVER_EXTERNAL"
LICENSE_MODES = frozenset({"auto", "dogserver", "hardware_dog", "explicit"})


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


def license_mode() -> str:
    requested = os.environ.get(LICENSE_MODE_ENV, "auto")
    return requested if requested in LICENSE_MODES else "auto"


def hardware_dog_status(match: str | None = None, *, enumerate_devices=None) -> dict:
    configured_match = os.environ.get(HARDWARE_DOG_MATCH_ENV, "") if match is None else match
    fragments = [fragment.strip() for fragment in configured_match.split(",") if fragment.strip()]
    result = dict(status="unconfigured", configured=bool(fragments), match_fragments=fragments,
                  enumeration_succeeded=False, matches=[], error=None)
    if not fragments:
        return result
    try:
        if enumerate_devices is None:
            script = (
                "$ErrorActionPreference='Stop'; "
                "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false); "
                "Get-PnpDevice -PresentOnly | Select-Object Status,Class,FriendlyName,InstanceId "
                "| ConvertTo-Json -Compress"
            )
            completed = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True, timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if completed.returncode:
                raise OSError("device enumeration failed")
            devices = json.loads(completed.stdout.decode("utf-8-sig"))
        else:
            devices = enumerate_devices()
        if isinstance(devices, dict):
            if devices.get("status") == "probe_denied":
                raise OSError(devices.get("error") or "device enumeration denied")
            devices = [devices]
        if devices is None:
            devices = []
        if not isinstance(devices, list) or any(not isinstance(device, dict) for device in devices):
            raise ValueError("unexpected device-list payload")
        folded = [fragment.casefold() for fragment in fragments]
        matches = [device for device in devices if any(
            fragment in str(device.get(field) or "").casefold()
            for fragment in folded for field in ("FriendlyName", "InstanceId")
        )]
        result.update(status="matched" if matches else "no_match",
                      enumeration_succeeded=True, matches=matches)
    except Exception as error:
        result.update(status="probe_denied", error=str(error))
    return result


def license_preflight(mode=None, *, status=None, readiness_evidence=None,
                      evidence_path=None, hardware=None, external=None) -> dict:
    requested = os.environ.get(LICENSE_MODE_ENV, "auto") if mode is None else mode
    effective = requested if isinstance(requested, str) and requested in LICENSE_MODES else "auto"
    result = dict(allowed=False, code="ERR_LICENSE_UNCERTAIN", license_mode=effective,
                  license_source=None, observed={}, readiness_evidence=None)
    if requested != effective:
        result["mode_requested"] = requested
    if valid_evidence(readiness_evidence):
        result.update(allowed=True, code=None, license_source="readiness_evidence",
                      readiness_evidence=dict(
                          path=str(evidence_path) if evidence_path is not None else None,
                          **{name: readiness_evidence[name]
                             for name in ("source", "verified", "ready", "checked_at")},
                      ))
        return result
    if effective in {"auto", "dogserver"}:
        observed = process_status() if status is None else status
        legacy = dogserver_preflight(observed, None, evidence_path)
        result["observed"]["dogserver"] = legacy["observed"]
        if effective == "dogserver":
            result.update(allowed=legacy["allowed"], code=legacy["code"], license_source="dogserver")
            return result
        if legacy["allowed"]:
            result.update(allowed=True, code=None, license_source="dogserver")
            return result
    if effective in {"auto", "hardware_dog"}:
        hardware = hardware_dog_status() if hardware is None else hardware
        result["observed"]["hardware_dog"] = hardware
        if hardware.get("status") == "matched":
            result.update(allowed=True, code=None, license_source="hardware_dog")
            return result
        if effective == "hardware_dog":
            result["license_source"] = "hardware_dog"
            if hardware.get("status") == "no_match":
                result["code"] = "ERR_DOGSERVER_NOT_RUNNING"
            elif hardware.get("status") == "unconfigured":
                result["reason"] = f"Set {HARDWARE_DOG_MATCH_ENV} to device-name or instance-id fragments"
            return result
    trusted = os.environ.get(EXTERNAL_ENV) == "1" if external is None else bool(external)
    result["observed"]["explicit"] = dict(external=trusted)
    if trusted:
        result.update(allowed=True, code=None, license_source="explicit")
    elif effective == "explicit":
        result["license_source"] = "explicit"
    return result


def check_readiness() -> dict:
    path = os.environ.get(READINESS_EVIDENCE_ENV)
    try:
        evidence = json.loads(Path(path).read_text(encoding="utf-8")) if path else None
    except (OSError, ValueError, TypeError, RecursionError):
        evidence = None
    return license_preflight(readiness_evidence=evidence, evidence_path=path)
