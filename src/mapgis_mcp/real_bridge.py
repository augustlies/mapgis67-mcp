"""Independent MapGIS Worker bridge for the Windows interactive desktop.

This is the transport endpoint that the Linux MCP control plane talks to. It is
deliberately stdlib-only so it can run under the 64-bit Python already present
on the Windows host without extra dependencies.

Security contract (see protocol/rpc_schema.json and AGENTS.md):
  * The JSON-RPC token is injected through MAPGIS_BRIDGE_TOKEN at runtime.
  * Every artifact SHA-256 is recomputed before a request is dispatched.
  * No MapGIS SDK call is made here until the SDK line supplies verified
    signatures, layouts and an interactive Session 1+ Worker. Until then the
    bridge reports `simulated: true` and `licence_service: unverified`; it never
    pretends that real GIS reads or writes happened.

Run on Windows:
    set MAPGIS_BRIDGE_TOKEN=<runtime token>
    python -m mapgis_mcp.real_bridge --host 127.0.0.1 --port 18765
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import platform
import uuid
from pathlib import Path
from typing import Any

from .bridge_client import MAX_FRAME_BYTES
from .errors import ERRORS, MapGISError, error_payload

FRAME_TIMEOUT_SECONDS = 15
METHODS = {
    "mapgis.diagnose", "mapgis.inspect_layer", "mapgis.query_features",
    "mapgis.get_crs", "mapgis.update_attributes", "mapgis.append_features",
    "mapgis.delete_features", "mapgis.reproject_layer", "mapgis.topology_check",
    "mapgis.topology_build_regions", "mapgis.get_job_status",
    "mapgis.export_standard",
}


class RealBridge:
    """A stateful bridge instance. One process serves the interactive session."""

    def __init__(self, token: str):
        self.token = token
        self.jobs: dict[str, dict[str, Any]] = {}
        self.calls = 0

    async def handle(self, request: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(request, dict):
            return self._error(None, "ERR_INVALID_ARGUMENT")
        request_id = request.get("id")
        if request.get("jsonrpc") != "2.0" or not isinstance(request_id, (str, int)):
            return self._error(request_id, "ERR_INVALID_ARGUMENT")
        auth = request.get("auth")
        if auth is None:
            return self._error(request_id, "ERR_AUTHENTICATION_FAILED")
        if not isinstance(auth, dict):
            return self._error(request_id, "ERR_INVALID_ARGUMENT")
        if not self.token or auth.get("token") != self.token:
            return self._error(request_id, "ERR_AUTHENTICATION_FAILED")
        try:
            self._verify_artifacts(request.get("artifacts", []))
        except (KeyError, OSError, TypeError, ValueError) as exc:
            return self._error(request_id, "ERR_HASH_MISMATCH", str(exc))
        method = request.get("method")
        params = request.get("params") or {}
        if not isinstance(method, str) or not isinstance(params, dict):
            return self._error(request_id, "ERR_INVALID_ARGUMENT")
        self.calls += 1
        try:
            result = self._dispatch(method, params)
            return {"jsonrpc": "2.0", "id": request_id, "result": result}
        except MapGISError as exc:
            return self._error(request_id, exc.code, exc.message)
        except KeyError:
            return self._error(request_id, "ERR_JOB_NOT_FOUND")
        except Exception as exc:  # pragma: no cover - defensive for worker faults
            return self._error(request_id, "ERR_INTERNAL", str(exc))

    @staticmethod
    def _verify_artifacts(artifacts: Any) -> None:
        if not isinstance(artifacts, list):
            raise ValueError("Artifact manifest must be an array")
        for artifact in artifacts:
            path = Path(artifact["path"])
            expected = artifact["sha256"]
            if not path.is_file():
                raise ValueError(f"Artifact is not a regular file: {path}")
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != expected:
                raise ValueError(f"SHA-256 mismatch for {path}")

    def _dispatch(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        """Dispatch an operation.

        The SDK line has not yet supplied verified signatures, layouts or an
        interactive Worker, so every data path returns a simulated, explicitly
        unverified result. This is deliberate: no real SDK call is emitted from
        an unverified contract.
        """
        if method == "mapgis.get_job_status":
            job = self.jobs[params["job_id"]]
            job["polls"] += 1
            if job["polls"] > 1:
                job["status"] = "succeeded"
                job["progress"] = 100
            return {"simulated": True, "operation": method, "data": dict(job)}
        if method not in METHODS:
            raise MapGISError("ERR_INVALID_ARGUMENT", f"Unknown bridge method {method}",
                              "Use one of the mapgis.* methods in protocol/rpc_schema.json.")
        if method in {"mapgis.topology_check", "mapgis.topology_build_regions"} and params.get(
            "async_mode", method.endswith("build_regions")
        ):
            job_id = str(uuid.uuid4())
            self.jobs[job_id] = {
                "job_id": job_id, "status": "pending", "progress": 0, "elapsed_ms": 0,
                "output_path": params.get("output_wp_path", params.get("output_path")),
                "polls": 0,
            }
            return {"simulated": True, "operation": method, "status": "pending",
                    "data": {"job_id": job_id, "status": "pending"}}
        data = _simulated_data(method, params)
        return {"simulated": True, "operation": method, "status": "succeeded", "data": data}

    @classmethod
    def _error(cls, request_id: Any, code: str, detail: str | None = None) -> dict[str, Any]:
        payload = error_payload(code, detail)
        payload.pop("rpc_code")
        return {"jsonrpc": "2.0", "id": request_id,
                "error": {"code": ERRORS.get(code, ERRORS["ERR_INTERNAL"])[0],
                          "message": payload["message"], "data": payload}}


def _simulated_data(method: str, params: dict[str, Any]) -> dict[str, Any]:
    """Explicitly unverified stand-in responses for non-async operations."""
    if method == "mapgis.diagnose":
        return {
            "bridge_rtt_ms": None,
            "worker_pid": None,
            "worker_memory_bytes": None,
            "session_id": None,
            "worker_session_valid": None,
            "licence_service": "unverified",
            "dongle_available": None,
            "staging_free_bytes": None,
            "bridge_platform": platform.platform(),
            "bridge_calls": None,
        }
    if method == "mapgis.inspect_layer":
        return {
            "file_type": str(params.get("path", "")).rsplit(".", 1)[-1].lower(),
            "logical_feature_count": 0, "physical_slot_count": 0,
            "soft_deleted_count": 0, "bbox": None, "fields": [], "crs": None,
            "backend": params.get("backend", "auto"),
        }
    if method == "mapgis.query_features":
        return {"features": [], "total_matched": 0, "has_more": False,
                "offset": params.get("offset", 0), "limit": params.get("limit", 100)}
    if method == "mapgis.get_crs":
        return {"projection": "unverified", "epsg_hint": None, "parameters": {}}
    if method == "mapgis.update_attributes":
        return {"dry_run": params.get("dry_run", True), "updated": 0,
                "skipped": len(params.get("updates", [])),
                "change_summary": "Bridge has no verified SDK binding; no data was modified."}
    if method == "mapgis.append_features":
        return {"appended": 0, "ent_ids": [], "created": False}
    if method == "mapgis.delete_features":
        return {"deleted": 0, "skipped": len(params.get("ent_ids", [])), "compacted": False}
    if method == "mapgis.reproject_layer":
        return {"before_bbox": None, "after_bbox": None, "control_points": [],
                "output_path": params.get("output_path")}
    if method == "mapgis.topology_check":
        return {"errors": [], "checked_rules": params.get("rules", [])}
    if method == "mapgis.topology_build_regions":
        return {"regions_created": 0, "unclosed_residuals": [],
                "output_wp_path": params.get("output_wp_path")}
    if method == "mapgis.export_standard":
        return {"format": params.get("format"), "output_path": params.get("output_path"),
                "feature_count": 0}
    return {}


async def serve(host: str, port: int, token: str, ready: asyncio.Event | None = None) -> None:
    bridge = RealBridge(token)

    async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                try:
                    line = await asyncio.wait_for(reader.readline(), timeout=FRAME_TIMEOUT_SECONDS)
                except ValueError:
                    # StreamReader.readline raises ValueError when a line exceeds its limit.
                    response = bridge._error(None, "ERR_FRAME_TOO_LARGE")
                    data = json.dumps(response, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
                    writer.write(data)
                    await writer.drain()
                    break
                if not line or not line.endswith(b"\n"):
                    break
                frame = line[:-1]  # Exclude LF; CR is optional and excluded from JSON bytes.
                if frame.endswith(b"\r"):
                    frame = frame[:-1]
                if len(frame) > MAX_FRAME_BYTES:
                    response = bridge._error(None, "ERR_FRAME_TOO_LARGE")
                else:
                    try:
                        request = json.loads(frame.decode("utf-8"))
                        response = await bridge.handle(request)
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        payload = error_payload("ERR_INVALID_ARGUMENT")
                        payload.pop("rpc_code")
                        response = {"jsonrpc": "2.0", "id": None,
                                    "error": {"code": -32700, "message": "Parse error", "data": payload}}
                data = json.dumps(response, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
                writer.write(data)
                await writer.drain()
                if len(frame) > MAX_FRAME_BYTES:
                    break
        except (asyncio.LimitOverrunError, asyncio.TimeoutError, ConnectionError):
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

    # Permit the maximum JSON frame plus CRLF before readline's own limit trips.
    server = await asyncio.start_server(handle_client, host, port, limit=MAX_FRAME_BYTES + 3)
    if ready is not None:
        ready.set()
    async with server:
        await server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="MapGIS Worker bridge (stdlib, Windows-ready)")
    parser.add_argument("--host", default=os.environ.get("MAPGIS_BRIDGE_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("MAPGIS_BRIDGE_PORT", "18765")))
    args = parser.parse_args()
    token = os.environ.get("MAPGIS_BRIDGE_TOKEN", "")
    if not token:
        parser.error("set MAPGIS_BRIDGE_TOKEN in the runtime environment")
    asyncio.run(serve(args.host, args.port, token))


if __name__ == "__main__":
    main()
