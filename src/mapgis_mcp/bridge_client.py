from __future__ import annotations

import asyncio
import hashlib
import json
import os
import uuid
from pathlib import Path
from typing import Any

from .errors import MapGISError

MAX_FRAME_BYTES = 8 * 1024 * 1024
CONNECT_TIMEOUT_SECONDS = 3
REQUEST_TIMEOUT_SECONDS = 15


def artifact_manifest(paths: list[Path]) -> list[dict[str, str]]:
    items = []
    for path in paths:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        items.append({"path": str(path), "sha256": digest})
    return items


async def call_bridge(method: str, params: dict[str, Any], artifacts: list[Path] | None = None) -> dict[str, Any]:
    host = os.environ.get("MAPGIS_BRIDGE_HOST", "127.0.0.1")
    raw_port = os.environ.get("MAPGIS_BRIDGE_PORT", "18765")
    try:
        port = int(raw_port)
    except ValueError:
        raise MapGISError("ERR_BRIDGE_UNAVAILABLE", "MAPGIS_BRIDGE_PORT must be an integer between 1 and 65535") from None
    if not 1 <= port <= 65535:
        raise MapGISError("ERR_BRIDGE_UNAVAILABLE", "MAPGIS_BRIDGE_PORT must be an integer between 1 and 65535")
    token = os.environ.get("MAPGIS_BRIDGE_TOKEN", "")
    if not token:
        raise MapGISError("ERR_AUTHENTICATION_FAILED", "MAPGIS_BRIDGE_TOKEN is not set", "Inject a non-empty token into both MCP server and bridge at runtime.")
    request_id = str(uuid.uuid4())
    try:
        manifest = artifact_manifest(artifacts or [])
    except OSError:
        raise MapGISError("ERR_PATH_INVALID", "Input artifact could not be read for SHA-256 hashing") from None
    payload = {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": method,
        "params": params,
        "auth": {"token": token},
        "artifacts": manifest,
    }
    frame = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
    if len(frame) - 1 > MAX_FRAME_BYTES:
        raise MapGISError("ERR_FRAME_TOO_LARGE")
    writer = None
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port, limit=MAX_FRAME_BYTES + 1), timeout=CONNECT_TIMEOUT_SECONDS)
        writer.write(frame)
        await asyncio.wait_for(writer.drain(), timeout=CONNECT_TIMEOUT_SECONDS)
        response_line = await asyncio.wait_for(reader.readline(), timeout=REQUEST_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        raise MapGISError("ERR_BRIDGE_TIMEOUT") from None
    except ValueError:
        raise MapGISError("ERR_FRAME_TOO_LARGE") from None
    except OSError:
        raise MapGISError("ERR_BRIDGE_UNAVAILABLE") from None
    finally:
        if writer is not None:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass
    if not response_line or len(response_line) > MAX_FRAME_BYTES + 1 or not response_line.endswith(b"\n"):
        raise MapGISError("ERR_BRIDGE_PROTOCOL")
    try:
        response = json.loads(response_line)
    except (ValueError, RecursionError):
        raise MapGISError("ERR_BRIDGE_PROTOCOL") from None
    if not isinstance(response, dict):
        raise MapGISError("ERR_BRIDGE_PROTOCOL")
    if response.get("jsonrpc") != "2.0" or response.get("id") != request_id:
        raise MapGISError("ERR_BRIDGE_PROTOCOL")
    if "error" in response:
        error = response["error"]
        if not isinstance(error, dict):
            raise MapGISError("ERR_BRIDGE_PROTOCOL")
        data = error.get("data")
        if not isinstance(data, dict):
            data = {}
        code = data.get("code", "ERR_INTERNAL")
        from .errors import ERRORS
        if not isinstance(code, str) or code not in ERRORS:
            code = "ERR_INTERNAL"
        detail = data.get("message", error.get("message"))
        hint = data.get("hint")
        rpc_code, message, default_hint = ERRORS[code]
        raise MapGISError(code, detail if isinstance(detail, str) and detail else message, hint if isinstance(hint, str) and hint else default_hint, rpc_code)
    result = response.get("result")
    if not isinstance(result, dict):
        raise MapGISError("ERR_BRIDGE_PROTOCOL")
    return result
