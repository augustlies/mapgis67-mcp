#!/usr/bin/env python3
"""Filter static decoded MSFT TypeLib JSON for write-related method candidates.

This performs offline JSON processing only. It does not load or invoke COM/DLLs,
run a decoder, or establish runtime semantics.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_DIR = (REPO_ROOT / "docs" / "research" / "r2-local-evidence").resolve()
DEFAULT_INPUT = EVIDENCE_DIR / "typelib-decoded-msft.json"
DEFAULT_OUTPUT = EVIDENCE_DIR / "typelib-write-candidates.json"
# Match a method-name prefix/token, not arbitrary substrings (e.g. Restore).
CANDIDATE_RE = re.compile(r"^(?:save|write|commit|pack)(?=$|[A-Z0-9_])", re.IGNORECASE)
PERSISTENCE_RE = re.compile(r"save|write|commit|persist|store", re.IGNORECASE)
SERIALIZATION_RE = re.compile(r"pack|serializ|marshal|encode", re.IGNORECASE)
LIMITATIONS = [
    "Evidence is limited to static MSFT TypeLib bytes represented by the supplied decoded JSON.",
    "No COM or DLL was loaded or called; no runtime operation was exercised.",
    "Partial and unsupported descriptors are preserved as decoded and are not inferred or repaired.",
    "TypeLib metadata does not establish runtime behavior, ABI safety, authorization, or write capability.",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def require_evidence_path(path: Path, label: str) -> Path:
    resolved = path.resolve()
    try:
        resolved.relative_to(EVIDENCE_DIR)
    except ValueError as exc:
        raise ValueError(f"{label} must be within {EVIDENCE_DIR}: {path}") from exc
    return resolved


def classify(method_name: str, type_name: str) -> tuple[str, list[str]]:
    terms: list[str] = []
    for label, pattern in (("persistence", PERSISTENCE_RE), ("serialization", SERIALIZATION_RE)):
        if pattern.search(method_name):
            terms.append(f"method:{label}")
    context = f"{type_name} {method_name}"
    if re.search(r"workarea|layer|record|field|area|database|file", context, re.IGNORECASE):
        terms.append("interface_or_type:persistence_context")
    if re.search(r"pack|serializ|marshal|stream|buffer", context, re.IGNORECASE):
        terms.append("interface_or_type:serialization_context")
    if PERSISTENCE_RE.search(method_name):
        return "persistence", terms
    if SERIALIZATION_RE.search(method_name) or re.search(r"pack|serializ|marshal", type_name, re.IGNORECASE):
        return "serialization", terms
    return "unknown_candidate", terms


def descriptor_summary(data: dict[str, Any]) -> dict[str, Any]:
    functions = [f for c in data.get("components", []) for t in c.get("types", []) for f in t.get("functions", [])]
    partial = sum(f.get("signature_status") == "partial" for f in functions)
    unsupported_signatures = sum(f.get("signature_status") == "unsupported" for f in functions)
    unsupported_nodes = 0
    unsupported_type_nodes = 0
    unsupported_reasons = 0

    def walk(value: Any) -> None:
        nonlocal unsupported_nodes, unsupported_type_nodes, unsupported_reasons
        if isinstance(value, dict):
            if "unsupported" in value:
                unsupported_nodes += 1
                if "vt" in value or "base_vt" in value:
                    unsupported_type_nodes += 1
            if "unsupported_reason" in value and value["unsupported_reason"]:
                unsupported_reasons += 1
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(data.get("components", []))
    return {
        "function_count": len(functions),
        "partial_signature_count": partial,
        "unsupported_signature_count": unsupported_signatures,
        "unsupported_descriptor_node_count": unsupported_nodes,
        "unsupported_type_descriptor_count": unsupported_type_nodes,
        "unsupported_reason_field_count": unsupported_reasons,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="decoded JSON (must remain in docs/research/r2-local-evidence)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="output JSON (must remain in docs/research/r2-local-evidence)")
    args = parser.parse_args(argv)
    try:
        source_path = require_evidence_path(args.input, "input")
        output_path = require_evidence_path(args.output, "output")
        raw = source_path.read_bytes()
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("components"), list):
            raise ValueError("decoded JSON must be an object containing a components array")

        candidates: list[dict[str, Any]] = []
        for component in data["components"]:
            for type_info in component.get("types", []):
                type_name = str(type_info.get("name", ""))
                for method in type_info.get("functions", []):
                    name = str(method.get("name", ""))
                    if not CANDIDATE_RE.search(name):
                        continue
                    classification, terms = classify(name, type_name)
                    signature_status = method.get("signature_status", "unknown")
                    candidates.append({
                        "component_source": component.get("source"),
                        "component_source_path": component.get("source_path"),
                        "component_source_sha256": component.get("source_sha256"),
                        "resource_index": component.get("resource_index"),
                        "resource_sha256": component.get("resource_sha256"),
                        "type_name": type_name,
                        "type_guid": type_info.get("guid"),
                        "method": method,
                        "candidate_reason_terms": terms,
                        "classification": classification,
                        "signature_review": {
                            "signature_status": signature_status,
                            "incomplete_or_unsupported": signature_status in {"partial", "unsupported"},
                            "unsupported_reason": method.get("unsupported_reason"),
                        },
                    })

        components = data["components"]
        output = {
            "schema_version": 1,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "operation": "offline_static_json_filter",
            "source_lineage": {
                "input_path": source_path.relative_to(REPO_ROOT).as_posix(),
                "input_sha256": hashlib.sha256(raw).hexdigest(),
                "filter_script_path": Path(__file__).resolve().relative_to(REPO_ROOT).as_posix(),
                "filter_script_sha256": sha256_file(Path(__file__).resolve()),
                "decoder": data.get("decoder"),
                "decoder_source": data.get("decoder_source"),
                "extraction_command_recorded_in_input": data.get("extraction_command"),
            },
            "decoder_summary": {
                "component_count_declared": data.get("component_count"),
                "decoded_component_count_declared": data.get("decoded_component_count"),
                "component_count_observed": len(components),
                "errors": data.get("errors", []),
                "counts": descriptor_summary(data),
                "unsupported_summary": {
                    "partial_signatures": descriptor_summary(data)["partial_signature_count"],
                    "unsupported_signatures": descriptor_summary(data)["unsupported_signature_count"],
                    "unsupported_descriptor_nodes": descriptor_summary(data)["unsupported_descriptor_node_count"],
                    "unsupported_type_descriptors": descriptor_summary(data)["unsupported_type_descriptor_count"],
                },
            },
            "component_source_hashes": [
                {"source": c.get("source"), "source_path": c.get("source_path"), "source_sha256": c.get("source_sha256"),
                 "resource_index": c.get("resource_index"), "resource_sha256": c.get("resource_sha256")}
                for c in components
            ],
            "candidate_count": len(candidates),
            "candidate_filter": {
                "matched_prefixes": ["save", "write", "commit", "pack"],
                "matching_rule": "case-insensitive method-name prefix followed by end, uppercase boundary, digit, or underscore; arbitrary interior substrings are excluded",
                "excluded_false_positive_example": "Restore does not match",
                "classification_is_heuristic_not_semantic": True,
            },
            "candidates": candidates,
            "limitations": LIMITATIONS,
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"candidate_count": len(candidates), "output_path": str(output_path), "output_sha256": sha256_file(output_path)}, ensure_ascii=False))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
