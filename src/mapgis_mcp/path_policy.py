from __future__ import annotations

import os
from pathlib import Path

from .errors import MapGISError


def workspace_roots() -> tuple[Path, ...]:
    raw = os.environ.get("MAPGIS_MCP_WORKSPACES", "")
    roots = []
    for item in raw.split(os.pathsep):
        if not item.strip():
            continue
        candidate = Path(item).expanduser()
        if not candidate.is_absolute() or not candidate.is_dir():
            continue
        if candidate.is_symlink():
            continue
        roots.append(candidate.resolve(strict=True))
    return tuple(roots)


def _contains(root: Path, candidate: Path) -> bool:
    try:
        candidate.relative_to(root)
        return True
    except ValueError:
        return False


def validate_workspace_directory(value: str) -> Path:
    """Validate an output directory that may not exist yet, under a workspace root."""
    roots = workspace_roots()
    if not roots:
        raise MapGISError("ERR_PATH_OUT_OF_WORKSPACE", "No existing workspace root is configured", "Set MAPGIS_MCP_WORKSPACES to one or more existing absolute directories.")
    try:
        requested = Path(value).expanduser()
        if not requested.is_absolute() or "\x00" in value:
            raise ValueError
        for root in roots:
            try:
                relative = requested.relative_to(root)
            except ValueError:
                continue
            current = root
            for part in relative.parts:
                current = current / part
                if current.is_symlink():
                    raise MapGISError("ERR_PATH_SYMLINK", "Symbolic links are not allowed in workspace paths", "Resolve the path to a regular directory beneath the configured workspace.")
            resolved = requested.resolve(strict=False)
            if not _contains(root, resolved):
                raise MapGISError("ERR_PATH_OUT_OF_WORKSPACE")
            if resolved.exists() and not resolved.is_dir():
                raise MapGISError("ERR_PATH_INVALID", "Output path exists but is not a directory", "Use a directory beneath the workspace root.")
            return resolved
    except MapGISError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise MapGISError("ERR_PATH_INVALID") from None
    raise MapGISError("ERR_PATH_OUT_OF_WORKSPACE")


def validate_workspace_member(value: str) -> Path:
    """Validate that a path sits under a workspace root without requiring it to exist."""
    roots = workspace_roots()
    if not roots:
        raise MapGISError("ERR_PATH_OUT_OF_WORKSPACE", "No existing workspace root is configured", "Set MAPGIS_MCP_WORKSPACES to one or more existing absolute directories.")
    try:
        requested = Path(value).expanduser()
        if not requested.is_absolute() or "\x00" in value:
            raise ValueError
        for root in roots:
            try:
                relative = requested.relative_to(root)
            except ValueError:
                continue
            current = root
            for part in relative.parts:
                current = current / part
                if current.is_symlink():
                    raise MapGISError("ERR_PATH_SYMLINK", "Symbolic links are not allowed in workspace paths", "Resolve the path to a regular path beneath the configured workspace.")
            resolved = requested.resolve(strict=False)
            if not _contains(root, resolved):
                raise MapGISError("ERR_PATH_OUT_OF_WORKSPACE")
            return resolved
    except MapGISError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise MapGISError("ERR_PATH_INVALID") from None
    raise MapGISError("ERR_PATH_OUT_OF_WORKSPACE")


def validate_workspace_path(value: str, *, output: bool = False) -> Path:
    roots = workspace_roots()
    if not roots:
        raise MapGISError("ERR_PATH_OUT_OF_WORKSPACE", "No existing workspace root is configured", "Set MAPGIS_MCP_WORKSPACES to one or more existing absolute directories.")
    try:
        requested = Path(value).expanduser()
        if not requested.is_absolute() or "\x00" in value:
            raise ValueError
        for root in roots:
            try:
                relative = requested.relative_to(root)
            except ValueError:
                continue
            current = root
            for part in relative.parts:
                current = current / part
                if current.is_symlink():
                    raise MapGISError("ERR_PATH_SYMLINK", "Symbolic links are not allowed in workspace paths", "Resolve the path to a regular file beneath the configured workspace.")
            resolved = requested.resolve(strict=False)
            if not _contains(root, resolved):
                raise MapGISError("ERR_PATH_OUT_OF_WORKSPACE")
            parent = resolved.parent if output else resolved
            if output and not parent.is_dir():
                raise MapGISError("ERR_PATH_PARENT_MISSING")
            if output and resolved.exists() and not resolved.is_file():
                raise MapGISError("ERR_PATH_INVALID", "Output path exists but is not a regular file", "Use a file path beneath the configured workspace.")
            if not output and not resolved.is_file():
                raise MapGISError("ERR_PATH_INVALID", "Input path does not name an existing regular file", "Choose an existing file under the workspace root.")
            return resolved
    except MapGISError:
        raise
    except (OSError, RuntimeError, ValueError):
        raise MapGISError("ERR_PATH_INVALID") from None
    raise MapGISError("ERR_PATH_OUT_OF_WORKSPACE")
