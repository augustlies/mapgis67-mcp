#!/usr/bin/env python3
"""Read-only x86 pywin32 availability and static IWorkArea signature cross-check."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
EVIDENCE_DIR = (REPO / "docs/research/r2-local-evidence").resolve()
OUTPUT = EVIDENCE_DIR / "x86-pywin32-signature-crosscheck.json"
DEFAULT_INPUTS = {
    "candidates": EVIDENCE_DIR / "typelib-write-candidates.json",
    "review": EVIDENCE_DIR / "write-candidate-review.json",
    "runtime_setup": REPO / "docs/research/x86-python-runtime-setup-2026-12-02.json",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def evidence_path(value: str) -> Path:
    path = Path(value).expanduser().resolve()
    if not path.is_relative_to(EVIDENCE_DIR):
        raise argparse.ArgumentTypeError(f"path must be inside {EVIDENCE_DIR}")
    return path


def package_version() -> str | None:
    try:
        return importlib.metadata.version("pywin32")
    except importlib.metadata.PackageNotFoundError:
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=evidence_path, default=DEFAULT_INPUTS["candidates"])
    parser.add_argument("--review", type=evidence_path, default=DEFAULT_INPUTS["review"])
    parser.add_argument("--runtime-setup", type=evidence_path, default=None,
                        help="optional JSON input; must be under docs/research/r2-local-evidence")
    args = parser.parse_args()
    paths = {"typelib_write_candidates": args.candidates, "write_candidate_review": args.review}
    if args.runtime_setup is not None:
        paths["x86_runtime_setup"] = args.runtime_setup
    elif DEFAULT_INPUTS["runtime_setup"].is_file():
        paths["x86_runtime_setup"] = DEFAULT_INPUTS["runtime_setup"]

    inputs: dict[str, Any] = {}
    hashes: dict[str, str] = {}
    for name, path in paths.items():
        raw = path.read_bytes()
        inputs[name] = json.loads(raw.decode("utf-8-sig"))
        hashes[name] = hashlib.sha256(raw).hexdigest()

    candidates_doc = inputs["typelib_write_candidates"]
    candidates = [c for c in candidates_doc.get("candidates", [])
                  if c.get("type_name") == "IWorkArea"
                  and c.get("method", {}).get("name") in {"Save", "SaveAs"}]
    reviewed = inputs["write_candidate_review"].get("candidates", [])
    # Match supplemental decoded signatures solely by component path and method name.
    signatures = []
    for candidate in candidates:
        method = candidate.get("method") or {}
        detail = next((item for item in reviewed
                       if item.get("source_component_path") == candidate.get("component_source_path")
                       and item.get("method", {}).get("name") == method.get("name")
                       and item.get("type_name") == candidate.get("type_name")), {})
        source = detail.get("source_method_record") or {}
        method_metadata = source if source else method
        signatures.append({
            "component_path": candidate.get("component_source_path"),
            "component_pe_sha256": candidate.get("component_source_sha256"),
            "typelib_resource_sha256": candidate.get("resource_sha256"),
            "resource_index": candidate.get("resource_index"),
            "interface_name": candidate.get("type_name"),
            "interface_type_guid": candidate.get("type_guid"),
            "iid": detail.get("iid"),
            "clsid": detail.get("clsid"),
            "guid_note": "IID identifies the interface; it is not a CLSID.",
            "coclass_implementation_relation": {"status": "unknown", "reason": "not established by these static JSON inputs"},
            "method_metadata": method_metadata,
            "return_type": detail.get("return_type"),
            "parameters": detail.get("parameters"),
            "retval_parameters": detail.get("retval_parameters"),
            "signature_status": detail.get("signature_status", method.get("signature_status")),
            "unsupported_details": detail.get("unsupported_descriptors_and_reasons"),
            "callable_approved": False,
            "evidence_kind": "decoded TypeLib metadata only; not callable approval",
        })

    pywin32_version = package_version()
    module_availability = {}
    for module in ("pythoncom", "win32com"):
        try:
            module_availability[module] = importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):
            module_availability[module] = None

    report = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "execution_environment": {
            "sys_executable": sys.executable,
            "python_version": sys.version,
            "pointer_bits": struct.calcsize("P") * 8,
            "pywin32_version": pywin32_version,
            "module_spec_available_only": module_availability,
        },
        "input_hashes_sha256": hashes,
        "source_input_paths": {name: path.relative_to(REPO).as_posix() for name, path in paths.items()},
        "x86_runtime_setup_input": inputs.get("x86_runtime_setup"),
        "signature_scope": {
            "source": "typelib-write-candidates.json decoded TypeLib records, cross-checked against write-candidate-review.json",
            "interpretation": "Decoded TypeLib metadata only; neither usability nor safe invocation is established.",
            "iworkarea_save_candidate_count": len(signatures),
            "saveas_parameter_note": "Each recorded SaveAs has only its recorded BOOL out/retval parameter; no filename or semantics are inferred.",
            "worker_status": "absent / not evidenced by these inputs",
            "invocation_authorized": False,
            "authorization_note": "No authorization to invoke any component or method.",
        },
        "iworkarea_save_candidates": signatures,
        "safety": {
            "no_component_calls": True,
            "no_install_access": True,
            "no_samples_access": True,
            "no_com_or_dll_import_or_load": True,
            "config_modified": False,
        },
        "script_sha256": sha256(Path(__file__).resolve()),
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": OUTPUT.relative_to(REPO).as_posix(),
        "python_bits": report["execution_environment"]["pointer_bits"],
        "python_version": report["execution_environment"]["python_version"].split()[0],
        "pywin32": pywin32_version,
        "IWorkArea_Save_SaveAs_candidates": len(signatures),
        "worker": report["signature_scope"]["worker_status"],
        "invocation_authorized": False,
        "no_component_calls": True,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
