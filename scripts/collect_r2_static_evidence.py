#!/usr/bin/env python3
"""Collect read-only R2 static evidence from the approved local MapGIS tree.

Pure Python PE parsing only. No DLL/OCX is loaded, registered, or executed; no
resource payloads are extracted or retained. Help search is raw-byte-only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_VERSION = "1.0.0"
APPROVED_ROOT = Path(r"D:\AI Playground\GIS\mapgis67")
MANIFEST_REL = Path("docs/research/pe-typelib-resources-2026-11-30.json")
OUTPUT_REL = Path("docs/research/r2-local-evidence")
CHUNK_SIZE = 1024 * 1024
MAX_RESOURCE_DEPTH = 4

# Ownership classification comes from the local inventory report; TYPELIB
# presence is independently cross-checked against the PE scan manifest.
MAPGIS_COMPONENTS = {
    "AttCom.dll", "AttStruEdit.ocx", "EditView.ocx", "GisAttEdit.ocx",
    "MapGisBasCom1.dll", "MapGisDspCom.dll", "MapgisLayerCom.dll",
    "MapGisMapCom.dll", "MapTree.ocx", "proj60.dll", "w60_cpnt.dll",
}
INVENTORY_REL = Path("docs/research/windows-local-inventory-2026-11-30.md")
EXPORT_TARGETS = ("Load", "Save", "SetPack", "WorkArea", "bLoad", "bSave", "bAppend", "bEditAtt")
HELP_TERMS = (
    "LoadFile", "SaveFile", "SetPackFlag", "WorkArea", "bLoadFile",
    "bSaveFile", "bAppend", "bEditAtt", "写入", "保存", "打开", "属性",
)
HELP_LIMITATION = "raw-string-only; compressed CHM/HLP content is not fully indexed"
TYPELIB_EXTRACTION_METHOD = (
    "Bytes are read directly from the PE TYPELIB resource RVA; only resource size, "
    "codepage, and SHA-256 are retained. No .tlb blob or decoded interface metadata is stored."
)
TYPELIB_PROBE_LIMITATION = (
    "probe_mapgis_com_typelibs.py only enumerates registered type libraries and calls "
    "LoadRegTypeLib; under the current no-COM-load boundary it cannot produce embedded, "
    "unregistered TypeLib metadata by path."
)


class EvidenceError(Exception):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            block = stream.read(CHUNK_SIZE)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def exact_binary_targets(program: Path, expected_names: list[str]) -> list[Path]:
    """Validate and return only the approved TYPELIB and export PE inputs."""
    if program.is_symlink() or not program.is_dir():
        raise EvidenceError("approved program directory is not a normal directory")
    names = [*expected_names, "bas60.dll", "vbW60Area.dll"]
    targets = [program / name for name in names]
    for path in targets:
        if path.is_symlink() or not path.is_file():
            raise EvidenceError(f"required binary input is missing, non-regular, or a symlink: {path}")
    if len({path.name.casefold() for path in targets}) != 13:
        raise EvidenceError("approved binary input set does not contain exactly 13 distinct files")
    return targets


def top_level_help_files(program: Path) -> list[Path]:
    """List only regular, non-symlink help files directly under program."""
    results = []
    try:
        entries = os.scandir(program)
        with entries:
            for entry in entries:
                try:
                    if (entry.name.casefold().endswith((".hlp", ".chm"))
                            and not entry.is_symlink() and entry.is_file(follow_symlinks=False)):
                        results.append(Path(entry.path))
                except OSError:
                    continue
    except OSError as exc:
        raise EvidenceError(f"cannot enumerate top-level program help files: {exc}") from exc
    return sorted(results, key=lambda p: p.name.casefold())


def checked_u16(data: bytes, offset: int) -> int:
    if offset < 0 or offset + 2 > len(data):
        raise EvidenceError("truncated PE structure")
    return struct.unpack_from("<H", data, offset)[0]


def checked_u32(data: bytes, offset: int) -> int:
    if offset < 0 or offset + 4 > len(data):
        raise EvidenceError("truncated PE structure")
    return struct.unpack_from("<I", data, offset)[0]


def parse_pe(data: bytes) -> dict[str, Any] | None:
    if len(data) < 64 or data[:2] != b"MZ":
        return None
    peoff = checked_u32(data, 0x3C)
    if peoff + 24 > len(data) or data[peoff:peoff + 4] != b"PE\0\0":
        return None
    coff = peoff + 4
    machine, nsects, _, _, _, opt_size, _ = struct.unpack_from("<HHIIIHH", data, coff)
    opt = coff + 20
    magic = checked_u16(data, opt)
    if magic not in (0x10B, 0x20B) or opt + opt_size > len(data):
        raise EvidenceError("invalid optional header")
    is_plus = magic == 0x20B
    count_off = opt + (108 if is_plus else 92)
    dirs_off = opt + (112 if is_plus else 96)
    nrva = checked_u32(data, count_off)
    dirs = []
    for index in range(min(nrva, 16)):
        if dirs_off + (index + 1) * 8 > opt + opt_size:
            break
        dirs.append(struct.unpack_from("<II", data, dirs_off + index * 8))
    sect_off = opt + opt_size
    if sect_off + nsects * 40 > len(data):
        raise EvidenceError("truncated section table")
    sections = []
    for index in range(nsects):
        pos = sect_off + index * 40
        vsize, vaddr, raw_size, raw_ptr = struct.unpack_from("<IIII", data, pos + 8)
        sections.append((vaddr, vsize, raw_ptr, raw_size))
    return {"machine": machine, "pe32_plus": is_plus, "dirs": dirs, "sections": sections}


def rva_to_offset(pe: dict[str, Any], rva: int, size: int, data_len: int) -> int | None:
    for va, virtual_size, raw_ptr, raw_size in pe["sections"]:
        span = max(virtual_size, raw_size)
        if va <= rva < va + span:
            offset = raw_ptr + rva - va
            if rva - va + size <= raw_size and offset >= 0 and offset + size <= data_len:
                return offset
            return None
    return None


def resource_name(data: bytes, base: int, field: int, span_end: int) -> str:
    offset = base + (field & 0x7FFFFFFF)
    length = checked_u16(data, offset)
    end = offset + 2 + length * 2
    if end > span_end:
        raise EvidenceError("resource name out of bounds")
    return data[offset + 2:end].decode("utf-16-le", "replace")


def parse_typelib_resources(data: bytes, pe: dict[str, Any]) -> list[dict[str, int]]:
    if len(pe["dirs"]) <= 2:
        return []
    resource_rva, resource_size = pe["dirs"][2]
    if not resource_rva or not resource_size:
        return []
    base = rva_to_offset(pe, resource_rva, min(resource_size, 16), len(data))
    if base is None:
        return []
    res_end = min(base + resource_size, len(data))
    res_span = res_end - base
    found: list[dict[str, int]] = []

    def directory(pos: int, depth: int) -> list[tuple[int, int]]:
        if depth > MAX_RESOURCE_DEPTH or pos < base or pos + 16 > res_end:
            raise EvidenceError("resource directory out of bounds or too deep")
        named, ids = struct.unpack_from("<HH", data, pos + 12)
        count = named + ids
        if count == 0 or count > 4096 or pos + 16 + count * 8 > res_end:
            raise EvidenceError("invalid resource directory entry count or bounds")
        return [struct.unpack_from("<II", data, pos + 16 + i * 8) for i in range(count)]

    def looks_like_dir(pos: int) -> bool:
        """Validate the target shape instead of trusting VB6's inverted high bit."""
        if pos < base or pos + 16 > res_end:
            return False
        named, ids = struct.unpack_from("<HH", data, pos + 12)
        count = named + ids
        if count == 0 or count > 64 or pos + 16 + count * 8 > res_end:
            return False
        for index in range(count):
            name_field, offset_field = struct.unpack_from("<II", data, pos + 16 + index * 8)
            relative = offset_field & 0x7FFFFFFF
            if relative == 0 or relative >= res_span:
                return False
            if name_field & 0x80000000:
                name_offset = base + (name_field & 0x7FFFFFFF)
                if name_offset + 2 > res_end:
                    return False
                length = checked_u16(data, name_offset)
                if length == 0 or length > 128 or name_offset + 2 + length * 2 > res_end:
                    return False
        return True

    def add_data_entry(child: int) -> None:
        if child < base or child + 16 > res_end:
            raise EvidenceError("resource data entry out of bounds")
        rva, size, codepage, reserved = struct.unpack_from("<IIII", data, child)
        fileoff = rva_to_offset(pe, rva, size, len(data)) if size else None
        if reserved != 0 or size <= 0 or size > resource_size or fileoff is None:
            raise EvidenceError("invalid TYPELIB resource data entry")
        found.append({"size": size, "codepage": codepage, "data_offset": fileoff})

    def descend(target: int, depth: int) -> None:
        for name_field, offset_field in directory(target, depth):
            child = base + (offset_field & 0x7FFFFFFF)
            # VB6 resource directories can invert the PE high-bit convention.
            if looks_like_dir(child):
                descend(child, depth + 1)
            else:
                add_data_entry(child)

    for name_field, offset_field in directory(base, 0):
        if name_field & 0x80000000:
            try:
                label = resource_name(data, base, name_field, res_end)
            except EvidenceError:
                continue
            is_typelib = label.casefold() == "typelib"
        else:
            is_typelib = (name_field & 0xFFFF) == 8
        if is_typelib:
            target = base + (offset_field & 0x7FFFFFFF)
            if looks_like_dir(target):
                descend(target, 1)
            else:
                add_data_entry(target)
    return found


def parse_exports(data: bytes, pe: dict[str, Any]) -> dict[str, Any]:
    if len(pe["dirs"]) <= 0:
        return {"available": False, "exports": [], "targeted_hits": []}
    export_rva, export_size = pe["dirs"][0]
    directory_off = rva_to_offset(pe, export_rva, 40, len(data)) if export_rva else None
    if directory_off is None:
        return {"available": False, "exports": [], "targeted_hits": [], "reason": "no valid export directory"}
    _, _, _, _, _, ordinal_base, nfunc, nname, funcs_rva, names_rva, ords_rva = struct.unpack_from("<IIHHIIIIIII", data, directory_off)
    if max(nfunc, nname) > 200000:
        raise EvidenceError("unreasonable export table size")
    funcs_off = rva_to_offset(pe, funcs_rva, nfunc * 4, len(data)) if nfunc else None
    names_off = rva_to_offset(pe, names_rva, nname * 4, len(data)) if nname else None
    ords_off = rva_to_offset(pe, ords_rva, nname * 2, len(data)) if nname else None
    if (nfunc and funcs_off is None) or (nname and (names_off is None or ords_off is None)):
        raise EvidenceError("invalid export arrays")
    by_index: dict[int, str] = {}
    for index in range(nname):
        name_rva = checked_u32(data, names_off + index * 4)
        ordinal_index = checked_u16(data, ords_off + index * 2)
        name_off = rva_to_offset(pe, name_rva, 1, len(data))
        if name_off is None or ordinal_index >= nfunc:
            continue
        end = data.find(b"\0", name_off, min(len(data), name_off + 4096))
        if end < 0:
            continue
        by_index[ordinal_index] = data[name_off:end].decode("ascii", "replace")
    exports = []
    for index in range(nfunc):
        function_rva = checked_u32(data, funcs_off + index * 4)
        exports.append({"ordinal": ordinal_base + index, "name": by_index.get(index), "rva": function_rva})
    hits = [entry for entry in exports if entry["name"] and any(term.casefold() in entry["name"].casefold() for term in EXPORT_TARGETS)]
    return {"available": True, "export_directory_size": export_size, "function_count": nfunc,
            "named_count": nname, "exports": exports, "targeted_hits": hits}


def search_raw_help(path: Path, terms: tuple[str, ...]) -> list[dict[str, str]]:
    needles: list[tuple[str, bytes, str]] = []
    for term in terms:
        needles.append((term, term.encode("ascii", "ignore").lower(), "ASCII"))
        needles.append((term, term.encode("utf-16-le").lower(), "UTF-16LE"))
    found: dict[tuple[str, str], None] = {}
    max_len = max((len(needle) for _, needle, _ in needles), default=1)
    overlap = b""
    with path.open("rb") as stream:
        while block := stream.read(CHUNK_SIZE):
            data = (overlap + block).lower()
            for term, needle, encoding in needles:
                if needle and needle in data:
                    found[(term, encoding)] = None
            overlap = data[-max_len + 1:] if max_len > 1 else b""
    return [{"term": term, "encoding": encoding} for term, encoding in sorted(found)]


def validate_paths(root_arg: str, output_arg: str | None, repo: Path) -> tuple[Path, Path]:
    supplied = Path(root_arg)
    if not supplied.is_absolute():
        raise EvidenceError("--root must be an explicit absolute path")
    if supplied.resolve(strict=True) != APPROVED_ROOT.resolve(strict=True):
        raise EvidenceError(f"--root resolves to an unapproved path (expected {APPROVED_ROOT})")
    root = APPROVED_ROOT.resolve(strict=True)
    if not root.is_dir() or root.is_symlink():
        raise EvidenceError("approved root is not a normal directory")
    allowed = (repo / OUTPUT_REL).resolve()
    output = Path(output_arg) if output_arg else allowed
    if not output.is_absolute():
        output = repo / output
    # Resolve for containment, while rejecting symlink components in the requested path.
    absolute = Path(os.path.abspath(output))
    try:
        relative = absolute.relative_to(allowed)
    except ValueError as exc:
        raise EvidenceError(f"--output must be within {allowed}") from exc
    cursor = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        cursor = cursor / part
        if cursor.exists() and cursor.is_symlink():
            raise EvidenceError("--output path may not contain symlinks")
    if allowed.exists() and allowed.is_symlink():
        raise EvidenceError("approved output directory may not be a symlink")
    return root, absolute


def load_expected_names(repo: Path) -> tuple[list[str], str, str]:
    manifest_path = repo / MANIFEST_REL
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    section = manifest.get("AI_PLAYGROUND")
    if not isinstance(section, dict) or section.get("root") != r"D:\AI Playground\GIS\mapgis67\program":
        raise EvidenceError("manifest AI_PLAYGROUND root does not match approved root")
    entries = section.get("entries")
    if not isinstance(entries, list):
        raise EvidenceError("manifest has no AI_PLAYGROUND entries")
    names = {entry.get("name", "").casefold() for entry in entries
             if isinstance(entry, dict) and entry.get("typelib_count", 0)}
    missing = sorted((name for name in MAPGIS_COMPONENTS if name.casefold() not in names), key=str.casefold)
    if missing:
        raise EvidenceError(f"PE manifest has no TYPELIB entry for expected components: {', '.join(missing)}")
    return (sorted(MAPGIS_COMPONENTS, key=str.casefold),
            str(INVENTORY_REL).replace("\\", "/"), str(MANIFEST_REL).replace("\\", "/"))


def collect(root: Path, repo: Path) -> dict[str, Any]:
    program = root / "program"
    expected_names, classification_source, manifest_path = load_expected_names(repo)
    target_pe_files = exact_binary_targets(program, expected_names)
    typelib_targets = {name.casefold() for name in expected_names}
    typelib_records = []
    actual_name_set: set[str] = set()
    observed_typelib_names: set[str] = set()
    for path in target_pe_files:
        if path.name.casefold() not in typelib_targets:
            continue
        try:
            raw = path.read_bytes()
            pe = parse_pe(raw)
            if pe is None:
                continue
            resources = parse_typelib_resources(raw, pe)
            if not resources:
                continue
            rel = path.relative_to(root).as_posix()
            observed_typelib_names.add(path.name)
            is_expected = path.name.casefold() in {name.casefold() for name in expected_names}
            if is_expected:
                actual_name_set.add(path.name)
            for ordinal, resource in enumerate(resources, 1):
                start = resource["data_offset"]
                payload_hash = hashlib.sha256(raw[start:start + resource["size"]]).hexdigest()
                typelib_records.append({
                    "source_relative_path": rel,
                    "input_size": len(raw),
                    "input_sha256": hashlib.sha256(raw).hexdigest(),
                    "resource_index": ordinal,
                    "resource_size": resource["size"],
                    "codepage": resource["codepage"],
                    "resource_sha256": payload_hash,
                })
        except (OSError, EvidenceError, struct.error) as exc:
            typelib_records.append({"source_relative_path": path.relative_to(root).as_posix(), "error": str(exc)})
    expected_fold = {name.casefold(): name for name in expected_names}
    actual_fold = {name.casefold(): name for name in actual_name_set}
    export_records = []
    for target in ("bas60.dll", "vbW60Area.dll"):
        path = next(p for p in target_pe_files if p.name.casefold() == target.casefold())
        record: dict[str, Any] = {"source_relative_path": path.relative_to(root).as_posix()}
        try:
            raw = path.read_bytes()
            record["image_size"] = len(raw)
            record["image_sha256"] = hashlib.sha256(raw).hexdigest()
            parsed = parse_pe(raw)
            record["exports"] = parse_exports(raw, parsed) if parsed else {"available": False, "reason": "not PE", "exports": [], "targeted_hits": []}
        except (OSError, EvidenceError, struct.error) as exc:
            record["error"] = str(exc)
        export_records.append(record)
    help_records = []
    for path in top_level_help_files(program):
        try:
            help_records.append({"source_relative_path": path.relative_to(root).as_posix(), "size": path.stat().st_size,
                                "sha256": sha256_file(path), "search_mode": HELP_LIMITATION,
                                "hits": search_raw_help(path, HELP_TERMS)})
        except OSError as exc:
            help_records.append({"source_relative_path": path.relative_to(root).as_posix(), "error": str(exc), "search_mode": HELP_LIMITATION})
    return {
        "schema_version": 1,
        "script_version": SCRIPT_VERSION,
        "invocation": {"sys.executable": sys.executable, "sys.argv": list(sys.argv)},
        "typelib_extraction_method": TYPELIB_EXTRACTION_METHOD,
        "generated_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "root": str(root),
        "read_only": True,
        "binary_blobs_stored": False,
        "typelib_resources": {
            "expected_names": expected_names,
            "expected_name_source": classification_source,
            "typelib_manifest_cross_check": manifest_path,
            "actual_expected_name_files": sorted(actual_name_set, key=str.casefold),
            "missing_expected_names": [expected_fold[k] for k in sorted(set(expected_fold) - set(actual_fold))],
            "unexpected_actual_names": [],
            "other_typelib_bearing_files_not_classified_as_MapGIS": sorted(
                (name for name in observed_typelib_names if name.casefold() not in expected_fold), key=str.casefold
            ),
            "records": typelib_records,
        },
        "exports": export_records,
        "help_search": {"terms": list(HELP_TERMS), "limitation": HELP_LIMITATION, "files": help_records},
        "counts": {"target_pe_files": len(target_pe_files), "typelib_resources": len(typelib_records),
                   "expected_components_found": len(actual_name_set), "expected_components": len(expected_names),
                   "help_files": len(help_records)},
    }


def write_outputs(out_dir: Path, report: dict[str, Any]) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "r2-static-evidence.json"
    log_path = out_dir / "r2-static-evidence.log"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    lines = [
        f"R2 static evidence collector {SCRIPT_VERSION}",
        f"Root: {report['root']}",
        f"Invocation: {json.dumps(report['invocation'], ensure_ascii=False)}",
        f"COM probe limitation: {TYPELIB_PROBE_LIMITATION}",
        f"Target PE files under program: {report['counts']['target_pe_files']}",
        f"TYPELIB resources recorded: {report['counts']['typelib_resources']}",
        f"Expected MapGIS components found: {report['counts']['expected_components_found']}/{report['counts']['expected_components']}",
        f"Missing expected names: {', '.join(report['typelib_resources']['missing_expected_names']) or '(none)'}",
        f"Help files searched: {report['counts']['help_files']} ({HELP_LIMITATION})",
        "Output: r2-static-evidence.json; extracted binary blobs: none",
    ]
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return json_path, log_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="explicit approved MapGIS installation root")
    parser.add_argument("--output", help="evidence output directory under docs/research/r2-local-evidence")
    args = parser.parse_args(argv)
    try:
        if struct.calcsize("P") * 8 != 64:
            raise EvidenceError("64-bit Python is required")
        repo = Path(__file__).resolve().parents[1]
        root, output = validate_paths(args.root, args.output, repo)
        report = collect(root, repo)
        json_path, log_path = write_outputs(output, report)
        problems = []
        typelib = report["typelib_resources"]
        if typelib["missing_expected_names"]:
            problems.append("one or more expected MapGIS components are missing")
        if any("error" in record for record in typelib["records"]):
            problems.append("one or more TYPELIB resource parse errors occurred")
        expected_exports = {"bas60.dll", "vbw60area.dll"}
        export_by_name = {
            (record.get("requested_name") or Path(record.get("source_relative_path") or "").name).casefold(): record
            for record in report["exports"]
        }
        for name in expected_exports:
            record = export_by_name.get(name)
            if record is None or "error" in record or not record.get("exports", {}).get("available", False):
                problems.append(f"export file/table unavailable: {name}")
        if any("error" in record for record in report["help_search"]["files"]):
            problems.append("one or more help files could not be read")
        if problems:
            raise EvidenceError("; ".join(problems))
    except (EvidenceError, OSError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(f"JSON: {json_path}")
    print(f"Log: {log_path}")
    print(f"TYPELIB resource records: {report['counts']['typelib_resources']}; components: {report['counts']['expected_components_found']}/{report['counts']['expected_components']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
