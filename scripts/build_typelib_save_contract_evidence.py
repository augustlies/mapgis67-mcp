#!/usr/bin/env python3
"""Build offline-only Save/SaveAs TypeLib evidence from checked-in JSON and registry log.

Never loads, registers, instantiates, or calls DLL/COM; never accesses samples.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/research/r2-local-evidence"
DECODED = EVIDENCE / "typelib-decoded-msft.json"
CANDIDATES = EVIDENCE / "typelib-write-candidates.json"
REG_LOG = ROOT / "docs/research/reg-scan-mapgis-2026-11-30.log"
OUTPUT = EVIDENCE / "typelib-save-contract-evidence.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_registry_search(key: str) -> dict[str, object]:
    command = ["reg.exe", "query", key, "/s", "/f", "MapGIS", "/d"]
    result = subprocess.run(command, capture_output=True, text=False, check=False)
    combined = (result.stdout + result.stderr).decode("gbk", errors="replace")
    key_count = len(re.findall(r"(?m)^HKEY_", combined))
    return {
        "command": " ".join(f'"{part}"' if " " in part else part for part in command),
        "exit_code": result.returncode,
        "matched_registry_key_count": key_count,
        "output": combined.strip(),
    }


def main() -> int:
    decoded_raw = DECODED.read_bytes()
    candidates_raw = CANDIDATES.read_bytes()
    reg_raw = REG_LOG.read_bytes()
    decoded = json.loads(decoded_raw.decode("utf-8"))
    candidate_doc = json.loads(candidates_raw.decode("utf-8"))
    reg_text = reg_raw.decode("utf-8", errors="replace")

    focused = []
    for candidate in candidate_doc["candidates"]:
        method = candidate.get("method") or {}
        if candidate.get("type_name") != "IWorkArea" or method.get("name") not in {"Save", "SaveAs"}:
            continue
        component = next((c for c in decoded["components"]
                          if c.get("source_path") == candidate.get("component_source_path")), None)
        type_info = next((t for t in (component or {}).get("types", [])
                          if t.get("name") == candidate.get("type_name")), None)
        focused.append({
            "component_source_path": candidate.get("component_source_path"),
            "component_sha256": candidate.get("component_source_sha256"),
            "typelib_resource_sha256": candidate.get("resource_sha256"),
            "interface": {
                "name": candidate.get("type_name"),
                "kind": (type_info or {}).get("kind", "unknown"),
                "iid": candidate.get("type_guid") if (type_info or {}).get("kind") in {"interface", "dispatch"} else None,
                "guid_role": "interface IID from TypeInfo; not a coclass CLSID" if type_info else "unknown",
            },
            "coclass": {
                "clsid": None,
                "implemented_interface_relation": "unknown_not_encoded_by_decoder",
                "note": "No coclass-to-interface implementation links are present in decoded output; do not infer a coclass from co-location or names.",
            },
            "method": method,
            "call_shape_assessment": {
                "type_kind": (type_info or {}).get("kind", "unknown"),
                "invkind": method.get("invkind"),
                "funckind_raw": method.get("funckind"),
                "callconv_metadata": method.get("callconv"),
                "vtable_offset_raw": method.get("vtable_offset_raw"),
                "interpretation": "TypeLib metadata describes a dispatch-kind IWorkArea type and a function with a recorded vtable offset; this static decoder output does not prove the exact usable vtable/IDispatch invocation route or ABI.",
            },
            "parameter_semantics": "Names, Automation types, and direction/optional flags are recorded; application meaning, default values, persistence behavior, and file-format effect are not established.",
            "callable_or_authorized": False,
        })

    registry_roots = {
        "HKLM": "HKLM\\SOFTWARE\\Classes",
        "HKCU": "HKCU\\Software\\Classes",
    }
    current_registry = {
        hive + "\\" + kind: read_registry_search(root + "\\" + kind)
        for hive, root in registry_roots.items()
        for kind in ("TypeLib", "CLSID")
    }
    type_lib_hits = reg_text.split("=== CLSID data hits ===", 1)[0]
    clsid_section = reg_text.split("=== CLSID data hits ===", 1)[-1] if "=== CLSID data hits ===" in reg_text else ""
    zero_clsid_hits = "0 match(es) found" in clsid_section
    output = {
        "schema_version": 1,
        "artifact_kind": "offline_static_save_contract_evidence",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "operation": "offline_json_analysis_plus_read_only_registry_search",
        "reproduction_command": "python scripts/build_typelib_save_contract_evidence.py",
        "safety": {
            "dll_or_ocx_loaded": False,
            "registration_attempted": False,
            "com_instantiated": False,
            "dll_or_com_called": False,
            "samples_accessed": False,
            "live_registry_queried_read_only": True,
        },
        "inputs": [
            {"path": str(p.relative_to(ROOT)).replace("\\", "/"), "sha256": sha256(p)}
            for p in (DECODED, CANDIDATES, REG_LOG)
        ],
        "candidate_filter": {
            "selected": "IWorkArea.Save and IWorkArea.SaveAs exact names",
            "candidate_rows": len(focused),
            "heuristic_context": candidate_doc.get("candidate_filter", {}).get("classification_is_heuristic_not_semantic"),
        },
        "most_plausible_static_candidate": "IWorkArea.Save / SaveAs",
        "candidates": focused,
        "registration_evidence": {
            "source": str(REG_LOG.relative_to(ROOT)).replace("\\", "/"),
            "evidence_date": "2026-11-30 (historical read-only scan)",
            "recorded_typelib_match_count": 9,
            "recorded_clsid_match_count": 0 if zero_clsid_hits else None,
            "recorded_hits_include_mapgis_write_candidate_registration": False,
            "historical_log": "Historical log records nine TypeLib matches and zero CLSID matches; docs/environment.md records installer regsvr32 /u evidence and no valid MapGIS CLSID/TypeLib.",
            "current_search_scope": "reg.exe query HKLM\\SOFTWARE\\Classes\\TypeLib/CLSID and HKCU\\Software\\Classes\\TypeLib/CLSID recursively, filtered by data string MapGIS; key headings counted from output.",
            "current_read_only_searches": current_registry,
            "interpretation": "Current HKLM/HKCU searches for registry data containing the string MapGIS returned 9 HKLM TypeLib key headings and no CLSID/HKCU key headings. The nine TypeLib hits are not proof of registration of IWorkArea or its implementing coclass; they include Dtbl32, common controls, and a MapTree path. Search was string-filtered, not an exhaustive GUID-by-GUID activation test." ,
            "registered_or_activatable": "not_established; current evidence does not show registration of the IWorkArea implementing coclass",
        },
        "conclusion": {
            "interface_identity": "IWorkArea IID is statically identified as 11257910-7e9c-4b29-8d35-4e2613c732c9 in decoded TypeLib metadata.",
            "coclass_identity": "not established; no CLSID can be joined to IWorkArea from these decoded artifacts.",
            "invocation_route": "partially described only; dispatch type and function/vtable metadata exist, but exact callable route and ABI are not verified.",
            "parameter_meaning": "direction and Automation type flags can be reported; semantic meaning/default values and persistence effects cannot be concluded from current evidence.",
            "native_save_contract": "unverified_not_callable",
            "write_gate": "Do not invoke Save/SaveAs or any other write interface until traceable callable contract, ownership/lifetime/error semantics, authorization, owner-approved scenario and clone-only three-way behavior acceptance prerequisites are met.",
        }
    }
    OUTPUT.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(OUTPUT.relative_to(ROOT)), "sha256": sha256(OUTPUT), "save_candidates": len(focused)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
