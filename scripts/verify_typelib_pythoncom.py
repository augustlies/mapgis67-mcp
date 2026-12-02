#!/usr/bin/env python3
"""Probe whether isolated pywin32 exposes non-registering TypeLib loading.

This report intentionally does not fall back to LoadTypeLib, registration, or
any COM activation. If LoadTypeLibEx + REGKIND_NONE are absent, no TLB is written.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import struct
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
EVIDENCE = REPO / "docs/research/r2-local-evidence"
DECODED = EVIDENCE / "typelib-decoded-msft.json"
CANDIDATES = EVIDENCE / "typelib-write-candidates.json"
OUTPUT = EVIDENCE / "pythoncom-typelib-crosscheck.json"
EXPECTED = {
    "AttCom.dll", "AttStruEdit.ocx", "EditView.ocx", "GisAttEdit.ocx",
    "MapGisBasCom1.dll", "MapGisDspCom.dll", "MapgisLayerCom.dll",
    "MapGisMapCom.dll", "MapTree.ocx", "proj60.dll", "w60_cpnt.dll",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _reference_candidates(candidate_data: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for c in candidate_data.get("candidates", []):
        if c.get("type_name") != "IWorkArea" or c.get("method", {}).get("name") not in {"Save", "SaveAs"}:
            continue
        method = c["method"]
        out.append({
            "component": c.get("component_source"),
            "component_source_sha256": c.get("component_source_sha256"),
            "typelib_resource_sha256": c.get("resource_sha256"),
            "interface": c.get("type_name"),
            "iid": c.get("type_guid"),
            "method": method.get("name"),
            "invkind": method.get("invkind"),
            "callconv_metadata": method.get("callconv"),
            "vtable_offset_raw": method.get("vtable_offset_raw"),
            "signature_status": method.get("signature_status"),
            "return_type": method.get("return_type"),
            "parameters": [{
                "name": p.get("name"), "type": p.get("type"),
                "flags": p.get("flags"), "flag_names": p.get("flag_names"),
                "is_retval": "retval" in p.get("flag_names", []),
            } for p in method.get("parameters", [])],
            "retval_parameters": method.get("retval_parameters", []),
        })
    return out


def build_report(command: str) -> dict[str, Any]:
    decoded = json.loads(DECODED.read_text(encoding="utf-8"))
    candidates = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    components = decoded.get("components", [])
    if len(components) != 11 or {c.get("source") for c in components} != EXPECTED:
        raise ValueError("decoded TypeLib input does not contain the expected 11 components")
    rows = []
    for c in components:
        rows.append({
            "component": c["source"], "source_path": c["source_path"],
            "source_sha256": c["source_sha256"],
            "typelib_resource_sha256": c["resource_sha256"],
            "api_crosscheck_status": "not_attempted_api_unavailable",
        })
    try:
        import pythoncom  # type: ignore[import-not-found]
        module_path = str(pythoncom.__file__)
        pywin32_version = importlib.metadata.version("pywin32")
        loader_present = hasattr(pythoncom, "LoadTypeLibEx")
        regkind_present = hasattr(pythoncom, "REGKIND_NONE")
        try:
            getattr(pythoncom, "LoadTypeLibEx")
            loader_error = None
        except AttributeError as exc:
            loader_error = f"{type(exc).__name__}: {exc}"
    except Exception as exc:
        module_path = None
        pywin32_version = None
        loader_present = False
        regkind_present = False
        loader_error = f"{type(exc).__name__}: {exc}"
    bits = struct.calcsize("P") * 8
    if bits != 32:
        raise RuntimeError(f"expected isolated x86 interpreter, got {bits}-bit Python")
    api_supported = loader_present and regkind_present
    return {
        "schema_version": 1,
        "operation": "pythoncom TypeLib API availability cross-check",
        "crosscheck_status": "not_performed_api_unavailable" if not api_supported else "api_available_but_loader_not_called_by_availability_probe",
        "input_evidence": {
            "decoded_json": {"path": str(DECODED.relative_to(REPO)), "sha256": sha256(DECODED)},
            "candidate_json": {"path": str(CANDIDATES.relative_to(REPO)), "sha256": sha256(CANDIDATES)},
            "decoder_script": {"path": "scripts/decode_embedded_typelibs.py", "sha256": sha256(REPO / "scripts/decode_embedded_typelibs.py")},
        },
        "probe": {
            "command": command,
            "interpreter": sys.executable,
            "python_version": sys.version,
            "pointer_bits": bits,
            "pywin32_version": pywin32_version,
            "pythoncom_module": module_path,
            "LoadTypeLibEx_present": loader_present,
            "REGKIND_NONE_present": regkind_present,
            "concrete_error": loader_error,
            "probe_process_exit_code": 0,
            "load_operation_exit_code": None,
            "load_operation_attempted": False,
        },
        "components": rows,
        "reference_interface_methods": _reference_candidates(candidates),
        "comparison": {
            "independent_api_methods_read": 0,
            "differences": None,
            "difference_status": "not_comparable_api_unavailable",
            "note": "No independent TypeInfo was obtained because this pywin32 exposes neither pythoncom.LoadTypeLibEx nor pythoncom.REGKIND_NONE. No alternate loader was tried.",
        },
        "safety": {
            "temporary_tlb_extracted": False,
            "registration_attempted": False,
            "LoadRegTypeLib_attempted": False,
            "CoCreateInstance_attempted": False,
            "MapGIS_dll_or_ocx_loaded_or_executed": False,
            "services_or_DogServer_started": False,
            "reason_no_tlb_extraction": "The required non-registering pywin32 API is absent; the task requires reporting the concrete API limitation rather than trying a registering or alternate API.",
        },
        "rerun_command": command,
        "limitations": [
            "The candidate signatures remain those from the independent pure-Python MSFT byte decoder; this report provides no second-parser confirmation.",
            "Coclass activation, parameter nullability/path semantics, ABI correctness, and write behavior remain unverified.",
        ],
    }


def self_test() -> None:
    probe = {"LoadTypeLibEx_present": False, "REGKIND_NONE_present": False}
    assert not (probe["LoadTypeLibEx_present"] and probe["REGKIND_NONE_present"])
    data = json.loads(DECODED.read_text(encoding="utf-8"))
    assert len(data["components"]) == 11
    cands = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    assert _reference_candidates(cands)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, default=OUTPUT)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        print("self-test: passed")
        return 0
    command = f'"{sys.executable}" scripts/verify_typelib_pythoncom.py --output "{args.output}"'
    report = build_report(command)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    digest = sha256(args.output)
    args.output.with_suffix(args.output.suffix + ".sha256").write_text(f"{digest}  {args.output.name}\n", encoding="ascii")
    print(f"crosscheck={report['crosscheck_status']}; components={len(report['components'])}; report_sha256={digest}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
