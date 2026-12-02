#!/usr/bin/env python3
"""Index declarations, documentation references, and library symbols in a MapGIS SDK.

The scanner records evidence locations and hashes. It does not infer parameter
types, calling conventions, structure layouts, or ABI correctness.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Iterable


TOPICS = {
    "workspace": re.compile(r"work.?space|工程|工作区", re.IGNORECASE),
    "property": re.compile(r"property|属性|字段|记录", re.IGNORECASE),
    "projection": re.compile(r"projection|project|crs|坐标系|投影", re.IGNORECASE),
    "topology": re.compile(r"topolog|node|arc|region|拓扑|结点|弧段|区", re.IGNORECASE),
}
TEXT_EXTENSIONS = {
    ".h", ".hh", ".hpp", ".hxx", ".inc", ".c", ".cc", ".cpp", ".cxx",
    ".txt", ".md", ".rst", ".html", ".htm", ".xml", ".def", ".idl",
}
DECLARATION = re.compile(
    r"(?:^|\s)[A-Za-z_][\w\s:*&]*\b[A-Za-z_]\w*\s*\([^;{}]*\)\s*;",
    re.DOTALL,
)
SYMBOL_LINE = re.compile(r"^\s*([A-Za-z_?$@][\w?$@.]*)\s*(?:@\d+)?\s*$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def topic_tags(text: str) -> list[str]:
    return [topic for topic, pattern in TOPICS.items() if pattern.search(text)]


def iter_files(root: Path) -> Iterable[Path]:
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            yield path


def read_text(path: Path) -> str | None:
    try:
        with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as source:
            return source.read()
    except OSError:
        return None


def _mask_non_code(source: str) -> str:
    """Blank comments and preprocessor directive lines while preserving line positions."""
    masked = list(source)
    i = 0
    line_start = True
    while i < len(source):
        if source.startswith("//", i):
            end = source.find("\n", i)
            end = len(source) if end < 0 else end
        elif source.startswith("/*", i):
            close = source.find("*/", i + 2)
            end = len(source) if close < 0 else close + 2
        elif line_start and source[i] in " \t":
            i += 1
            continue
        elif line_start and source[i] == "#":
            end = source.find("\n", i)
            end = len(source) if end < 0 else end
        else:
            line_start = source[i] in "\r\n"
            i += 1
            continue
        for index in range(i, end):
            if source[index] not in "\r\n":
                masked[index] = " "
        line_start = end > i and source[end - 1] in "\r\n"
        i = end
    return "".join(masked)


def extract_declarations(path: Path, relative_path: str, sdk_version: str) -> list[dict[str, Any]]:
    text = read_text(path)
    if text is None:
        return []
    records = []
    code = _mask_non_code(text)
    for match in DECLARATION.finditer(code):
        declaration = code[match.start():match.end()].strip()
        if "(" not in declaration or ")" not in declaration:
            continue
        declaration_start = match.start() + len(code[match.start():match.end()]) - len(code[match.start():match.end()].lstrip())
        line_number = text.count("\n", 0, declaration_start) + 1
        records.append({
            "kind": "header_declaration",
            "source": relative_path,
            "line": line_number,
            "sdk_version": sdk_version,
            "source_sha256": sha256_file(path),
            "declaration": declaration,
            "declaration_normalized": " ".join(declaration.split()),
            "topics": topic_tags(declaration),
            "verification_status": "not_verified",
        })
    return records


def parse_dumpbin(path: Path, tool: str) -> tuple[list[str], str | None]:
    args = [tool, "/exports", os.fspath(path)] if path.suffix.lower() == ".dll" else [
        tool, "/linkermember:1", os.fspath(path)
    ]
    try:
        result = subprocess.run(args, capture_output=True, text=True, check=False, timeout=90)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [], str(exc)
    if result.returncode != 0:
        return [], result.stderr.strip() or f"{tool} exited {result.returncode}"
    symbols = []
    for line in result.stdout.splitlines():
        pieces = line.split()
        if not pieces:
            continue
        candidate = pieces[-1]
        if SYMBOL_LINE.fullmatch(candidate) and candidate.lower() not in {"name", "ordinal", "hint"}:
            symbols.append(candidate)
    return sorted(set(symbols)), None


def scan_library(root: Path, sdk_version: str, dumpbin: str | None) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    records: list[dict[str, Any]] = []
    files: list[dict[str, str]] = []
    for path in iter_files(root):
        relative = path.relative_to(root).as_posix()
        suffix = path.suffix.lower()
        if suffix not in {".dll", ".lib", ".def"}:
            continue
        digest = sha256_file(path)
        files.append({"source": relative, "sha256": digest})
        if suffix == ".def":
            for line_number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                stripped = line.strip()
                if not stripped or stripped.startswith(";") or stripped.upper() in {"EXPORTS", "LIBRARY"}:
                    continue
                symbol_match = SYMBOL_LINE.fullmatch(stripped)
                if symbol_match:
                    symbol = symbol_match.group(1)
                    records.append({
                        "kind": "definition_file_symbol",
                        "symbol": symbol,
                        "source": relative,
                        "line": line_number,
                        "sdk_version": sdk_version,
                        "source_sha256": digest,
                        "topics": topic_tags(symbol),
                        "verification_status": "declared_in_def_file_only",
                    })
        elif dumpbin:
            symbols, error = parse_dumpbin(path, dumpbin)
            if error:
                records.append({
                    "kind": "binary_symbol_scan_error",
                    "source": relative,
                    "sdk_version": sdk_version,
                    "source_sha256": digest,
                    "detail": error,
                    "verification_status": "not_verified",
                })
            else:
                records.extend({
                    "kind": "library_symbol",
                    "symbol": symbol,
                    "source": relative,
                    "sdk_version": sdk_version,
                    "source_sha256": digest,
                    "topics": topic_tags(symbol),
                    "verification_status": "export_symbol_only_signature_unknown",
                } for symbol in symbols)
        else:
            records.append({
                "kind": "binary_symbol_scan_unavailable",
                "source": relative,
                "sdk_version": sdk_version,
                "source_sha256": digest,
                "detail": "dumpbin.exe not found; binary symbols were not inspected",
                "verification_status": "not_verified",
            })
    return records, files


def scan_docs(root: Path, sdk_version: str) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    records: list[dict[str, Any]] = []
    files: list[dict[str, str]] = []
    for path in iter_files(root):
        relative = path.relative_to(root).as_posix()
        digest = sha256_file(path)
        text = read_text(path) if path.suffix.lower() in TEXT_EXTENSIONS else None
        content_status = "text_extracted" if text is not None else "content_not_extracted"
        if path.suffix.lower() == ".pdf" and shutil.which("pdftotext"):
            try:
                result = subprocess.run(
                    [shutil.which("pdftotext") or "pdftotext", "-layout", os.fspath(path), "-"],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=90,
                )
                if result.returncode == 0:
                    text = result.stdout
                    content_status = "pdf_text_extracted_by_pdftotext"
                else:
                    content_status = "pdf_text_extraction_failed"
            except (OSError, subprocess.TimeoutExpired):
                content_status = "pdf_text_extraction_failed"
        files.append({"source": relative, "sha256": digest, "content_status": content_status})
        if text is None:
            continue
        for line_number, line in enumerate(text.splitlines(), 1):
            tags = topic_tags(line)
            if tags:
                records.append({
                    "kind": "documentation_reference",
                    "source": relative,
                    "line": line_number,
                    "sdk_version": sdk_version,
                    "source_sha256": digest,
                    "text": line.strip(),
                    "topics": tags,
                    "verification_status": "documentation_reference_only",
                })
    return records, files


def scan(include: Path, library: Path, docs: Path, sdk_version: str, dumpbin: str | None) -> dict[str, Any]:
    declarations = []
    header_files = []
    for path in iter_files(include):
        if path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        relative = path.relative_to(include).as_posix()
        header_files.append({"source": relative, "sha256": sha256_file(path)})
        declarations.extend(extract_declarations(path, relative, sdk_version))
    symbols, library_files = scan_library(library, sdk_version, dumpbin)
    references, doc_files = scan_docs(docs, sdk_version)
    records = declarations + symbols + references
    return {
        "schema_version": 1,
        "sdk_version": sdk_version or "unknown",
        "source_roots": {
            "include": os.fspath(include.resolve()),
            "lib": os.fspath(library.resolve()),
            "doc": os.fspath(docs.resolve()),
        },
        "coverage": {
            "topics": ["workspace", "property", "projection", "topology"],
            "header_files": header_files,
            "library_files": library_files,
            "documentation_files": doc_files,
            "declaration_count": len(declarations),
            "library_record_count": len(symbols),
            "documentation_reference_count": len(references),
        },
        "records": records,
        "abi_status": "not_verified; requires authorized SDK and x86 compiler probe",
        "layout_status": "not_verified; offsets and alignment are not inferred",
    }


def self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="mapgis-sdk-scan-test-") as temporary:
        base = Path(temporary)
        fixtures = base / "fixtures"
        fixtures.mkdir()
        fixture_bytes = (
            b"#define FIXTURE 1\r\n"
            b"// line comment\r\n"
            b"/* block\r\ncomment */\r\n"
            b"int\tFixtureCall(\r\n"
            b"    int value /* inline comment */,\r\n"
            b"    int other // trailing comment\r\n"
            b");\r\n"
        )
        fixture = fixtures / "crlf.h"
        fixture.write_bytes(b"\xef\xbb\xbf" + fixture_bytes)
        fixture_text = read_text(fixture)
        assert fixture_text is not None and "\r\n" in fixture_text
        assert fixture.read_bytes().count(b"\r\n") == 8
        assert fixture_text.startswith("#define")  # UTF-8 BOM was consumed
        masked = _mask_non_code(fixture_text)
        assert len(masked) == len(fixture_text)
        assert masked.count("\n") == fixture_text.count("\n")
        assert masked.splitlines()[0].strip() == ""
        assert masked.splitlines()[1].strip() == ""
        assert masked.splitlines()[2].strip() == ""
        assert masked.splitlines()[3].strip() == ""
        exact_fixture_literal_lines = [1, 2, 3, 4, 5, 6, 7, 8]
        assert [n for n, line in enumerate(fixture_text.splitlines(), 1) if line.strip()] == exact_fixture_literal_lines
        fixture_records = extract_declarations(fixture, "fixtures/crlf.h", "synthetic-test-only")
        assert len(fixture_records) == 1
        assert fixture_records[0]["line"] == 5
        assert fixture_records[0]["declaration"] == (
            "int\tFixtureCall(\r\n    int value                     ,\r\n    int other                    \r\n);"
        )
        include = base / "Include"
        library = base / "Lib"
        docs = base / "Doc"
        include.mkdir()
        library.mkdir()
        docs.mkdir()
        (include / "mapgis.h").write_text(
            "typedef int (*WorkspaceOpenFn)(const char *path);\n"
            "int ProjectSetProjection(int project_id, int projection);\n"
            "int PropertyRead(int layer, int record);\n"
            "int TopologyBuild(int layer);\n",
            encoding="utf-8",
        )
        (library / "mapgis.def").write_text(
            "LIBRARY mapgis\nEXPORTS\n  WorkspaceOpen\n  ProjectionSet\n",
            encoding="utf-8",
        )
        (docs / "api.md").write_text(
            "Workspace handles own property records.\n"
            "Projection parameters and topology nodes are described here.\n",
            encoding="utf-8",
        )
        result = scan(include, library, docs, "synthetic-test-only", None)
        categories = {topic for row in result["records"] for topic in row.get("topics", [])}
        for required in {"workspace", "property", "projection", "topology"}:
            assert required in categories, f"missing topic {required}"
        assert any(
            row.get("declaration_normalized", "").startswith("int ProjectSetProjection")
            for row in result["records"]
        )
        assert any(row.get("symbol") == "WorkspaceOpen" for row in result["records"])

        def has_valid_record_metadata(row: dict[str, Any]) -> bool:
            source = row.get("source")
            status = row.get("verification_status")
            return (
                isinstance(source, str)
                and bool(source.strip())
                and not PurePosixPath(source).is_absolute()
                and not PurePosixPath(source).root
                and ".." not in PurePosixPath(source).parts
                and not PureWindowsPath(source).is_absolute()
                and not PureWindowsPath(source).root
                and not PureWindowsPath(source).drive
                and ".." not in PureWindowsPath(source).parts
                and type(row.get("line")) is int
                and row["line"] >= 1
                and isinstance(row.get("source_sha256"), str)
                and re.fullmatch(r"[0-9a-f]{64}", row["source_sha256"]) is not None
                and isinstance(status, str)
                and bool(status.strip())
                and "verified" not in status.replace("not_verified", "")
            )

        assert all(has_valid_record_metadata(row) for row in result["records"]), (
            "synthetic records need safe source metadata and non-empty unverified status"
        )
        sample_record = result["records"][0]
        for field, invalid_value in (("source", ""), ("source", None), ("source", "   "),
                                     ("verification_status", None), ("verification_status", ""),
                                     ("verification_status", "   "), ("verification_status", 7)):
            malformed = dict(sample_record, **{field: invalid_value})
            assert not has_valid_record_metadata(malformed), f"accepted invalid {field}: {invalid_value!r}"
        for field in ("source", "verification_status"):
            malformed = dict(sample_record)
            del malformed[field]
            assert not has_valid_record_metadata(malformed), f"accepted missing {field}"

        assert all(
            row.get("verification_status") == "not_verified"
            for row in result["records"] if row.get("kind") == "header_declaration"
        ), "synthetic declarations must remain unverified"
        definition_symbols = [
            row for row in result["records"] if row.get("kind") == "definition_file_symbol"
        ]
        assert definition_symbols and all(
            row.get("verification_status") == "declared_in_def_file_only"
            for row in definition_symbols
        ), ".def evidence does not prove a signature or ABI"
        assert result["abi_status"].startswith("not_verified")
        assert result["layout_status"].startswith("not_verified")
        assert all("synthetic-test-only" == row.get("sdk_version") for row in result["records"])
    print("synthetic scanner test passed (temporary inputs only; no SDK scanned)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include", type=Path, help="SDK Include directory")
    parser.add_argument("--lib", type=Path, help="SDK Lib directory")
    parser.add_argument("--doc", type=Path, help="SDK Doc directory")
    parser.add_argument("--sdk-version", default="unknown")
    parser.add_argument("--output", type=Path, help="write JSON index to this path")
    parser.add_argument("--dumpbin", help="dumpbin.exe path, or use PATH lookup")
    parser.add_argument("--self-test", action="store_true", help="test with temporary synthetic inputs")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0
    if not all((args.include, args.lib, args.doc)):
        parser.error("--include, --lib, and --doc are required unless --self-test is used")
    roots = [args.include.resolve(strict=True), args.lib.resolve(strict=True), args.doc.resolve(strict=True)]
    if any(not root.is_dir() for root in roots):
        parser.error("--include, --lib, and --doc must be directories")
    dumpbin = args.dumpbin or shutil.which("dumpbin")
    result = scan(roots[0], roots[1], roots[2], args.sdk_version, dumpbin)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
