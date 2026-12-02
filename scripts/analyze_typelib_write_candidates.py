#!/usr/bin/env python3
"""Read-only analysis of complete persistence-like MSFT TypeLib signatures."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
INPUT = REPO / "docs/research/r2-local-evidence/typelib-decoded-msft.json"
OUTPUT = REPO / "docs/research/r2-local-evidence/typelib-write-candidates.json"
METHOD_RE = re.compile(r"^(save[a-z0-9_]*|write[a-z0-9_]*|appendfile|dbcommittransaction|commit[a-z0-9_]*)$", re.I)
EXTENSION_RE = re.compile(r"(?i)(?:^|[^a-z0-9])\.w[tlp](?:$|[^a-z0-9])")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def signature_complete(method: dict[str, Any]) -> bool:
    if method.get("signature_status") != "decoded":
        return False
    if method.get("return_type", {}).get("unsupported"):
        return False
    return all(not p.get("type", {}).get("unsupported") for p in method.get("parameters", []))


def classify(component: str, interface: str, method: str) -> tuple[str, str]:
    c, i, m = component.casefold(), interface.casefold(), method.casefold()
    if i == "iworkarea" and m in {"save", "saveas"}:
        return "work_area_save", "IWorkArea exposes Save/SaveAs; TypeLib does not identify the target extension or data semantics."
    if i in {"itblarea", "ipntarea", "ilinarea", "iregarea", "inetarea"} and m == "appendfile":
        return "area_file_append", "Area interface exposes AppendFile with file/connection parameters; TypeLib does not prove .WT/.WL/.WP behavior."
    if i in {"irecord_head", "ifield_head"} and m == "save":
        return "record_or_field_buffer_serialization", "Save parameters describe a byte buffer, not a named native layer file."
    if m == "dbcommittransaction":
        return "database_transaction_commit", "Method name indicates database transaction commit, not native file save."
    if i in {"ilayer", "igroupLayer".casefold()}:
        return "layer_or_group_save", "Layer/container save name is generic and lacks native-file-format identification."
    if i in {"imap", "imaplegend"} or "map" in c:
        return "map_or_legend_file_save", "Map/legend persistence is not evidence of .WT/.WL/.WP layer persistence."
    if "extdatabase" in m:
        return "external_database_save", "Method is explicitly named for external database data, not native layer files."
    return "generic_persistence_name", "Persistence-like method name only; target format and semantics are unspecified."


def _param(p: dict[str, Any]) -> dict[str, Any]:
    t = p.get("type", {})
    return {
        "name": p.get("name"),
        "type_name": t.get("name"),
        "type_raw": t.get("raw"),
        "type_descriptor": t,
        "flags": p.get("flags"),
        "flag_names": p.get("flag_names", []),
        "is_retval": "retval" in p.get("flag_names", []),
    }


def _iter_strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _iter_strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _iter_strings(item)


def analyze(input_path: Path) -> dict[str, Any]:
    data = json.loads(input_path.read_text(encoding="utf-8"))
    if data.get("decoded_component_count") != 11 or len(data.get("components", [])) != 11:
        raise ValueError("input does not contain the expected 11 decoded TypeLib components")
    source_hash = sha256(input_path)
    script_hash = sha256(Path(__file__).resolve())
    candidates = []
    incomplete = []
    scanned_types = scanned_methods = 0
    for component in data["components"]:
        for interface in component.get("types", []):
            scanned_types += 1
            for method in interface.get("functions", []):
                scanned_methods += 1
                name = method.get("name") or ""
                if not METHOD_RE.fullmatch(name):
                    continue
                record = {
                    "source_component": component["source"],
                    "source_path": component["source_path"],
                    "source_sha256": component["source_sha256"],
                    "typelib_resource_sha256": component["resource_sha256"],
                    "interface": interface.get("name"),
                    "iid": interface.get("guid"),
                    "interface_kind": interface.get("kind"),
                    "method": name,
                    "memid": method.get("memid"),
                    "invkind": method.get("invkind"),
                    "callconv_metadata": method.get("callconv"),
                    "signature_status": method.get("signature_status", "decoded"),
                    "return_type": method.get("return_type"),
                    "parameters": [_param(p) for p in method.get("parameters", [])],
                    "retval_parameters": [_param(p) for p in method.get("parameters", []) if "retval" in p.get("flag_names", [])],
                }
                if signature_complete(method):
                    record["category"], record["relevance_note"] = classify(component["source"], interface.get("name") or "", name)
                    candidates.append(record)
                else:
                    record["unsupported_reason"] = method.get("unsupported_reason") or "signature_status is not decoded or a return/parameter descriptor is unsupported"
                    incomplete.append(record)
    extensions_found = sorted({s for s in _iter_strings(data) for s in EXTENSION_RE.findall(s)})
    status_counts: dict[str, int] = {}
    for component in data["components"]:
        for interface in component.get("types", []):
            for method in interface.get("functions", []):
                if METHOD_RE.fullmatch(method.get("name") or ""):
                    status = method.get("signature_status", "decoded")
                    status_counts[status] = status_counts.get(status, 0) + 1
    output_command = f'python scripts/analyze_typelib_write_candidates.py --input "{input_path}" --output "{OUTPUT}"'
    return {
        "schema_version": 1,
        "analysis": "persistence-like interface methods with complete TypeLib signatures only",
        "read_only": True,
        "input_evidence": {
            "path": str(input_path.relative_to(REPO)),
            "sha256": source_hash,
            "decoded_component_count": len(data["components"]),
            "source_component_sha256s": [{"component": c["source"], "file_sha256": c["source_sha256"], "typelib_resource_sha256": c["resource_sha256"]} for c in data["components"]],
        },
        "analysis_script": {"path": str(Path(__file__).resolve().relative_to(REPO)), "sha256": script_hash},
        "reproducible_command": output_command,
        "selection": {
            "method_name_regex": METHOD_RE.pattern,
            "complete_signature_rule": "signature_status == decoded and return/parameter descriptors have no unsupported field",
            "scanned_typeinfos": scanned_types,
            "scanned_declared_methods": scanned_methods,
            "persistence_name_hits_by_status": status_counts,
            "complete_candidate_count": len(candidates),
            "incomplete_name_hit_count": len(incomplete),
            "explicit_target_extension_literals_found": extensions_found,
            "format_specific_candidate_count": 0,
        },
        "conclusion": {
            "status": "insufficient_to_confirm_native_WT_WL_WP_writeback",
            "summary": "The TypeLibs expose complete persistence-like signatures, including IWorkArea Save/SaveAs and area AppendFile methods, but no TypeLib metadata explicitly binds these methods to .WT/.WL/.WP extensions or proves their implementation behavior. They are leads, not confirmed native writeback routes.",
            "not_proven": ["target format is .WT/.WL/.WP", "method performs native-file writeback", "callable ABI/calling convention correctness", "runtime behavior, ownership/lifetime, authorization, or safe write semantics"],
        },
        "complete_candidates": candidates,
        "incomplete_signature_name_hits": incomplete,
        "provenance_note": "No DLL/OCX was loaded, registered, instantiated, or executed; no COM API was called. This report parses only the decoded TypeLib JSON and its method/type metadata.",
    }


def self_test() -> None:
    assert signature_complete({"signature_status":"decoded","return_type":{},"parameters":[]})
    assert not signature_complete({"signature_status":"partial","return_type":{},"parameters":[]})
    assert not signature_complete({"signature_status":"decoded","return_type":{"unsupported":"x"},"parameters":[]})
    assert METHOD_RE.fullmatch("Save") and METHOD_RE.fullmatch("AppendFile") and METHOD_RE.fullmatch("dbCommitTransaction")
    assert not METHOD_RE.fullmatch("UpdateLayer")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=INPUT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("self-test: passed")
        return 0
    report = analyze(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    digest = sha256(args.output)
    args.output.with_suffix(args.output.suffix + ".sha256").write_text(f"{digest}  {args.output.name}\n", encoding="ascii")
    print(f"complete candidates: {report['selection']['complete_candidate_count']}; incomplete: {report['selection']['incomplete_name_hit_count']}; report SHA-256: {digest}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
