#!/usr/bin/env python3
"""Inventory authorized MapGIS sample files using filesystem metadata only.

This script never opens sample files, computes hashes, follows symlinks/junctions,
or invokes MapGIS binaries. It records every regular file under the three sample
roots documented in AGENTS.md/docs/environment.md/HANDOFF.md.
"""
from __future__ import annotations

import argparse
import json
import os
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_ROOTS = [
    ("project_shared_samples", REPO_ROOT / "sdk" / "samples"),
    ("daily_install_samples", Path(r"D:\GIS\mapgis67\sample")),
    ("secondary_install_samples", Path(r"D:\AI Playground\GIS\mapgis67\sample")),
]
REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
NATIVE_EXTENSIONS = {".wt", ".wl", ".wp"}


def is_reparse(st: os.stat_result) -> bool:
    return bool(getattr(st, "st_file_attributes", 0) & REPARSE_POINT)


def utc_mtime(st: os.stat_result) -> str:
    return datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()


def inventory_root(label: str, root: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "label": label,
        "root": str(root),
        "status": "ok",
        "files": [],
        "skipped_links": 0,
        "errors": [],
    }
    try:
        root_stat = root.lstat()
    except FileNotFoundError:
        result["status"] = "missing"
        return result
    except OSError as exc:
        result["status"] = "error"
        result["errors"].append({"path": str(root), "error": str(exc)})
        return result
    if is_reparse(root_stat) or not stat.S_ISDIR(root_stat.st_mode):
        result["status"] = "not_plain_directory"
        return result

    stack = [root]
    while stack:
        directory = stack.pop()
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    try:
                        item_stat = entry.stat(follow_symlinks=False)
                    except OSError as exc:
                        result["errors"].append({"path": entry.path, "error": str(exc)})
                        continue
                    if entry.is_symlink() or is_reparse(item_stat):
                        result["skipped_links"] += 1
                        continue
                    if stat.S_ISDIR(item_stat.st_mode):
                        stack.append(Path(entry.path))
                    elif stat.S_ISREG(item_stat.st_mode):
                        path = Path(entry.path)
                        ext = path.suffix.lower()
                        result["files"].append({
                            "relative_path": path.relative_to(root).as_posix(),
                            "extension": path.suffix,
                            "size_bytes": item_stat.st_size,
                            "mtime_utc": utc_mtime(item_stat),
                            "is_mapgis_native_sample": ext in NATIVE_EXTENSIONS,
                        })
        except OSError as exc:
            result["errors"].append({"path": str(directory), "error": str(exc)})
    result["files"].sort(key=lambda item: item["relative_path"].casefold())
    if result["errors"]:
        result["status"] = "partial" if result["files"] else "error"
    result["file_count"] = len(result["files"])
    result["native_sample_count"] = sum(
        item["is_mapgis_native_sample"] for item in result["files"]
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "docs" / "research" / "authorized-sample-inventory.json",
        help="JSON output path (defaults to docs/research/authorized-sample-inventory.json)",
    )
    args = parser.parse_args()
    output = args.output if args.output.is_absolute() else REPO_ROOT / args.output
    report = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "method": "filesystem metadata only; no sample content reads or hashes",
        "symlink_and_reparse_policy": "skip; never traverse",
        "native_extensions_counted": [".WT", ".WL", ".WP"],
        "customer_sample": {
            "status": "pending",
            "reason": "customer sample path has not been provided",
        },
        "roots": [inventory_root(label, root) for label, root in SAMPLE_ROOTS],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(output),
        "roots": [{
            "label": root["label"],
            "status": root["status"],
            "file_count": root.get("file_count", 0),
            "native_sample_count": root.get("native_sample_count", 0),
            "skipped_links": root["skipped_links"],
            "errors": len(root["errors"]),
        } for root in report["roots"]],
    }, ensure_ascii=False, indent=2))
    return 0 if all(root["status"] in {"ok", "missing"} for root in report["roots"]) else 2


if __name__ == "__main__":
    raise SystemExit(main())
