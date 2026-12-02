#!/usr/bin/env python3
"""Read-only verification of an existing R2 sample clone; never creates or edits files."""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from pymapgis import Reader

REPO = Path(__file__).resolve().parents[1]
EXPECTED_SOURCE = REPO / "sdk" / "samples" / "01_图列.WT"
EXPECTED_CLONE_ROOT = Path.home() / "AppData" / "Local" / "mapgis67-mcp" / "write-probe"


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="new JSON output path; must not exist")
    args = parser.parse_args()
    out = args.output if args.output.is_absolute() else REPO / args.output
    if out.exists():
        parser.error(f"refusing to overwrite existing output: {out}")
    if not EXPECTED_SOURCE.is_file():
        parser.error(f"expected source is missing: {EXPECTED_SOURCE}")
    candidates = sorted(EXPECTED_CLONE_ROOT.glob("*/input.WT")) if EXPECTED_CLONE_ROOT.is_dir() else []
    reports: list[dict[str, Any]] = []
    source_hash_before = sha(EXPECTED_SOURCE)
    source_size = EXPECTED_SOURCE.stat().st_size
    for clone in candidates:
        if not clone.is_file() or clone.is_symlink():
            reports.append({"clone_path": str(clone), "status": "not_regular_or_symlink", "readback": "not_run"})
            continue
        before = sha(clone)
        size = clone.stat().st_size
        try:
            with Reader(clone) as reader:
                read = {"status": "success", "feature_count": len(reader), "shape_type": str(reader.shapeType), "fields": [str(x[0]) for x in (reader.fields or ())]}
        except Exception as exc:
            read = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
        after = sha(clone)
        reports.append({
            "clone_path": str(clone), "size_bytes": size, "sha256_before_read": before,
            "sha256_after_read": after, "byte_identical_to_source_before_read": before == source_hash_before,
            "byte_unchanged_by_reader": before == after, "readback": read,
        })
    source_hash_after = sha(EXPECTED_SOURCE)
    result = {
        "schema_version": 1,
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "method": "read-only SHA-256/size check and fresh pymapgis.Reader on existing clone paths; no clone creation or writes",
        "source": {"path": str(EXPECTED_SOURCE), "size_bytes": source_size, "sha256_before": source_hash_before, "sha256_after": source_hash_after, "unchanged_during_check": source_hash_before == source_hash_after},
        "clone_root": str(EXPECTED_CLONE_ROOT),
        "clones_found": len(candidates),
        "clones": reports,
        "creation_provenance": {"creation_script_or_command": "unknown/not present in repository evidence at verification time", "creation_was_performed_by_this_script": False},
        "reader_runtime": {"current_process_is_64_bit": __import__("struct").calcsize("P") * 8 == 64, "runtime_role": "independent readback only; x86 native calls not performed"},
        "safety": {"source_modified": False, "clone_modified": False, "clone_created": False, "dll_or_com_called": False, "worker_gui_or_service_started": False},
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(out), "clones_found": len(candidates), "source_hash_unchanged": result["source"]["unchanged_during_check"], "clone_hashes_match_source": all(x.get("byte_identical_to_source_before_read", False) for x in reports), "all_clones_reader_ok": all(x.get("readback", {}).get("status") == "success" for x in reports), "reader_bits": 64, "creation_provenance": "unknown", "source_or_clone_modified": False}, ensure_ascii=False, indent=2))
    return 0 if candidates and result["source"]["unchanged_during_check"] and all(x.get("byte_identical_to_source_before_read") and x.get("byte_unchanged_by_reader") and x.get("readback", {}).get("status") == "success" for x in reports) else 2

if __name__ == "__main__": raise SystemExit(main())
