from __future__ import annotations

import os
from pathlib import Path, PureWindowsPath
import struct

from .errors import MapGISError
from .path_policy import validate_workspace_path, workspace_roots


MPJ_MAGICS = (b"WMAP`D2:", b"GDMP'D29")
HEADER_SIZE = 1113
RECORD_SIZE = 400


def _c_string(record: bytes, start: int) -> tuple[str, int | None]:
    end = record.find(b"\x00", start)
    if end < 0:
        return "", None
    return record[start:end].decode("gb18030", errors="replace"), end + 1


def _inside(path: Path, directory: Path) -> bool:
    return path.resolve().is_relative_to(directory)


def _allowed_in_workspace(candidate: Path) -> bool:
    if not workspace_roots():
        return True
    try:
        validate_workspace_path(str(candidate))
        return True
    except MapGISError:
        return False


def _resolve_path(
    stored_path: str, directory: Path, resolve_relative: bool, fallback_to_filename: bool,
) -> tuple[Path | None, str | None]:
    normalized = stored_path.replace("/", "\\")
    if normalized.startswith(".\\"):
        normalized = normalized[2:]
    windows_path = PureWindowsPath(normalized)
    absolute = windows_path.is_absolute()
    try:
        if absolute:
            candidate = Path(str(windows_path))
            if candidate.is_file() and _allowed_in_workspace(candidate):
                return candidate.resolve(), "absolute"
        if resolve_relative and not absolute:
            candidate = directory.joinpath(*windows_path.parts)
            if _inside(candidate, directory):
                if candidate.is_file() and _allowed_in_workspace(candidate):
                    return candidate.resolve(), "relative"
                candidate = directory
                for part in windows_path.parts:
                    matches = sorted(
                        (entry for entry in candidate.iterdir() if entry.name.casefold() == part.casefold()),
                        key=lambda entry: str(entry),
                    )
                    if not matches:
                        break
                    candidate = matches[0]
                    if not _inside(candidate, directory):
                        break
                else:
                    if candidate.is_file() and _allowed_in_workspace(candidate):
                        return candidate.resolve(), "relative"
    except (OSError, ValueError):
        pass
    if fallback_to_filename and windows_path.name:
        matches = []
        try:
            for index, entry in enumerate(directory.rglob("*")):
                if index >= 20000:
                    break
                if entry.name.casefold() == windows_path.name.casefold() and entry.is_file():
                    if _inside(entry, directory) and _allowed_in_workspace(entry):
                        matches.append(entry)
        except (OSError, ValueError):
            pass
        if matches:
            return sorted(matches, key=lambda entry: str(entry))[0].resolve(), "filename"
    return None, None


def _description(record: bytes, stored_path: str) -> str:
    text = record[130:258].decode("gb18030", errors="replace")
    private = any(
        0xE000 <= ord(character) <= 0xF8FF
        or 0xF0000 <= ord(character) <= 0xFFFFD
        or 0x100000 <= ord(character) <= 0x10FFFD
        for character in text
    )
    if text.isprintable() and "\ufffd" not in text and not private and len(text.strip()) >= 2:
        return text.strip()
    return PureWindowsPath(stored_path).stem


def parse_mpj(
    mpj_path: str | Path, *, resolve_relative: bool = True, fallback_to_filename: bool = True,
) -> dict:
    """Read an MPJ without writing any files."""
    try:
        source = Path(mpj_path).resolve()
        with source.open("rb") as stream:
            data = stream.read()
    except (OSError, ValueError) as exc:
        raise MapGISError("ERR_INVALID_ARGUMENT", f"Cannot read MPJ: {exc}") from exc
    if len(data) < HEADER_SIZE:
        raise MapGISError("ERR_INVALID_ARGUMENT", "MPJ is shorter than its 1113-byte header")
    magic = data[:8]
    if magic not in MPJ_MAGICS:
        raise MapGISError("ERR_INVALID_ARGUMENT", f"Invalid MPJ magic: {magic!r}")
    count = struct.unpack_from("<H", data, 12)[0]
    if count > 4096 or HEADER_SIZE + RECORD_SIZE * count > len(data):
        raise MapGISError("ERR_INVALID_ARGUMENT", "MPJ layer count exceeds the record bounds")
    extent = struct.unpack_from("<4d", data, 14)
    title = data[686:746].decode("gb18030", errors="replace").replace("\x00", "").strip() or None
    layers = []
    by_type = dict.fromkeys(("line", "point", "region", "unknown"), 0)
    for record_index in range(count):
        offset = HEADER_SIZE + RECORD_SIZE * record_index
        record = data[offset:offset + RECORD_SIZE]
        type_code = struct.unpack_from("<H", record)[0]
        stored_path, next_start = _c_string(record, 2)
        fragment = _c_string(record, next_start)[0] if next_start is not None else ""
        layer_type = {0: "line", 1: "point", 2: "region"}.get(type_code & 0xFF)
        if layer_type is None:
            layer_type = {".wl": "line", ".wt": "point", ".wp": "region"}.get(
                PureWindowsPath(stored_path).suffix.casefold(), "unknown",
            )
        resolved, via = _resolve_path(
            stored_path, source.parent, resolve_relative, fallback_to_filename,
        ) if next_start is not None else (None, None)
        layers.append({
            "path": stored_path, "type": layer_type,
            "status": "open" if resolved is not None else "missing",
            "editable": resolved is not None and os.access(resolved, os.W_OK),
            "description": _description(record, stored_path),
            "resolved_path": str(resolved) if resolved is not None else None,
            "resolved_via": via, "absolute_path_fragment": fragment or None,
            "record_index": record_index,
        })
        by_type[layer_type] += 1
    opened = sum(layer["status"] == "open" for layer in layers)
    return {
        "engine": {
            "version": magic.decode("ascii"), "title": title,
            "extent": dict(zip(("xmin", "ymin", "xmax", "ymax"), extent)),
            "declared_layer_count": count, "mpj_path": str(source), "mpj_dir": str(source.parent),
        },
        "layers": layers,
        "summary": {"total": count, "open": opened, "missing": count - opened, "by_type": by_type},
    }
