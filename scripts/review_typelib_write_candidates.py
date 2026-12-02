#!/usr/bin/env python3
"""Review checked-in TypeLib write candidates using offline JSON only.

No decoder, COM runtime, DLL, installation path, or sample data is accessed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_DIR = (REPO_ROOT / "docs/research/r2-local-evidence").resolve()
DEFAULT_DECODED = EVIDENCE_DIR / "typelib-decoded-msft.json"
DEFAULT_CANDIDATES = EVIDENCE_DIR / "typelib-write-candidates.json"
DEFAULT_OUTPUT = EVIDENCE_DIR / "write-candidate-review.json"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def evidence_path(value: Path, label: str) -> Path:
    resolved = value.resolve()
    try:
        resolved.relative_to(EVIDENCE_DIR)
    except ValueError as exc:
        raise ValueError(f"{label} must be within docs/research/r2-local-evidence: {value}") from exc
    return resolved


def get_type_info(decoded: dict[str, Any], component_path: Any, type_name: Any) -> dict[str, Any] | None:
    matches = []
    for component in decoded.get("components", []):
        if component.get("source_path") != component_path:
            continue
        for info in component.get("types", []):
            if info.get("name") == type_name:
                matches.append(info)
    if len(matches) > 1:
        raise ValueError(f"ambiguous decoded TypeInfo join for {component_path} / {type_name}")
    return matches[0] if matches else None


def type_is_incomplete(param: Any) -> bool:
    if not isinstance(param, dict):
        return True
    descriptor = param.get("type")
    return not isinstance(descriptor, dict) or "unsupported" in descriptor or descriptor.get("vt") is None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decoded", type=Path, default=DEFAULT_DECODED)
    parser.add_argument("--candidates", type=Path, default=DEFAULT_CANDIDATES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    try:
        decoded_path = evidence_path(args.decoded, "decoded input")
        candidates_path = evidence_path(args.candidates, "candidate input")
        output_path = evidence_path(args.output, "output")
        decoded_raw, candidates_raw = decoded_path.read_bytes(), candidates_path.read_bytes()
        decoded = json.loads(decoded_raw.decode("utf-8"))
        candidate_data = json.loads(candidates_raw.decode("utf-8"))
        source_candidates = candidate_data.get("candidates")
        if not isinstance(source_candidates, list):
            raise ValueError("candidate JSON must contain a candidates array")
        if len(source_candidates) != 50:
            raise ValueError(f"expected 50 candidates, found {len(source_candidates)}")

        reviewed: list[dict[str, Any]] = []
        incomplete_parameter_types = 0
        status_counts = {key: 0 for key in ("decoded", "partial", "unsupported")}
        iface_iid_available = coclass_clsid_available = 0
        relation_known = relation_unknown = 0
        focused: list[dict[str, Any]] = []
        for candidate in source_candidates:
            method = candidate.get("method") or {}
            status = method.get("signature_status", "unknown")
            status_counts[status] = status_counts.get(status, 0) + 1
            kind_info = get_type_info(decoded, candidate.get("component_source_path"), candidate.get("type_name"))
            kind = kind_info.get("kind") if kind_info is not None else None
            kind = kind if kind is not None else "unknown"
            guid = candidate.get("type_guid")
            iid = guid if kind in {"interface", "dispatch"} else None
            clsid = guid if kind == "coclass" else None
            if iid is not None:
                iface_iid_available += 1
            if kind == "coclass" and clsid is not None:
                coclass_clsid_available += 1
            relation = {"status": "unknown", "reason": "not present in decoder output"}
            relation_unknown += 1
            params = method.get("parameters") if isinstance(method.get("parameters"), list) else []
            incomplete_parameter_types += sum(type_is_incomplete(p) for p in params)
            item = {
                "source_component_path": candidate.get("component_source_path"),
                "source_pe_sha256": candidate.get("component_source_sha256"),
                "typelib_resource_sha256": candidate.get("resource_sha256"),
                "resource_index": candidate.get("resource_index"),
                "type_name": candidate.get("type_name"),
                "type_kind": kind,
                "type_guid": guid,
                "iid": iid,
                "clsid": clsid,
                "method": {
                    "name": method.get("name"), "memid": method.get("memid"),
                    "invkind": method.get("invkind"), "callconv": method.get("callconv"),
                    "funckind": method.get("funckind"), "flags": method.get("flags"),
                    "vtable_offset": method.get("vtable_offset_raw"),
                },
                "return_type": method.get("return_type"),
                "parameters": params,
                "retval_parameters": method.get("retval_parameters", []),
                "signature_status": status,
                "unsupported_descriptors_and_reasons": {
                    "method_unsupported_reason": method.get("unsupported_reason"),
                    "return_type": (method.get("return_type") or {}).get("unsupported"),
                    "parameters": [
                        {"index": p.get("index"), "name": p.get("name"),
                         "type_unsupported": (p.get("type") or {}).get("unsupported"),
                         "parameter_unsupported_reason": p.get("unsupported_reason")}
                        for p in params if isinstance(p, dict) and
                        ((p.get("type") or {}).get("unsupported") or p.get("unsupported_reason"))
                    ],
                    "candidate_signature_review_reason": (candidate.get("signature_review") or {}).get("unsupported_reason"),
                },
                # Keep source records intact so unusual or future unsupported values are never discarded.
                "source_method_record": method,
                "source_candidate_record": candidate,
                "coclass_implementation_relation": relation,
                "callable_approved": False,
                "invocation_authorization_note": "Static decoded means metadata fields parsed only; it does not authorize invocation.",
            }
            reviewed.append(item)
            if (candidate.get("type_name") == "IWorkArea" and method.get("name") in {"Save", "SaveAs"}
                    and status == "decoded" and kind_info is not None):
                focused.append({
                    "source_component_path": candidate.get("component_source_path"),
                    "type_name": "IWorkArea", "method_name": method.get("name"),
                    "signature_status": status, "method": method,
                    "review_only_not_safe_or_usable": True,
                    "callable_approved": False,
                })

        counts = {"total_candidates": len(reviewed), "decoded": status_counts.get("decoded", 0),
                  "partial": status_counts.get("partial", 0), "unsupported": status_counts.get("unsupported", 0),
                  "interface_iid_available": iface_iid_available,
                  "coclass_clsid_candidates_available": coclass_clsid_available,
                  "implementation_relations_known": relation_known,
                  "implementation_relations_unknown": relation_unknown,
                  "incomplete_parameter_type_count": incomplete_parameter_types}
        if counts["decoded"] != 26:
            raise ValueError(f"expected 26 decoded candidates, found {counts['decoded']}")
        output = {
            "schema_version": 1,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "operation": "offline_static_json_candidate_review",
            "provenance": {
                "description": "No COM/DLL calls; no decoder invocation; only the two checked-in JSON inputs were read.",
                "no_com_dll_calls": True,
                "installation_root_accessed": False,
                "samples_accessed": False,
                "decoder_limitation": "Decoder output has no implemented-type links; coclass-to-interface implementation relationships cannot be established.",
            },
            "inputs": [
                {"relative_path": decoded_path.relative_to(REPO_ROOT).as_posix(), "sha256": sha256_bytes(decoded_raw)},
                {"relative_path": candidates_path.relative_to(REPO_ROOT).as_posix(), "sha256": sha256_bytes(candidates_raw)},
            ],
            "analyzer": {"relative_path": Path(__file__).resolve().relative_to(REPO_ROOT).as_posix(),
                         "sha256": sha256_file(Path(__file__).resolve())},
            "summary": counts,
            "focused_iworkarea_save_candidates": focused,
            "candidates": reviewed,
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"summary": counts, "output": output_path.relative_to(REPO_ROOT).as_posix(),
                          "output_sha256": sha256_file(output_path), "analyzer_sha256": sha256_file(Path(__file__).resolve())}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
