from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import uuid
from pathlib import Path
from typing import Any

from .bridge_client import MAX_FRAME_BYTES
from .errors import ERRORS, MapGISError, error_payload

FRAME_TIMEOUT_SECONDS = 15


class MockBridge:
    def __init__(self, token: str):
        self.token = token
        self.jobs: dict[str, dict[str, Any]] = {}
        self.calls = 0

    async def handle(self, request: dict[str, Any]) -> dict[str, Any]:
        request_id = request.get("id")
        if request.get("jsonrpc") != "2.0" or not isinstance(request_id, (str, int)):
            return self._error(request_id, "ERR_INVALID_ARGUMENT")
        if not self.token or (request.get("auth") or {}).get("token") != self.token:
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
        except Exception as exc:
            return self._error(request_id, "ERR_INTERNAL", str(exc))

    @staticmethod
    def _verify_artifacts(artifacts: Any) -> None:
        if not isinstance(artifacts, list):
            raise ValueError("Artifact manifest must be an array")
        for artifact in artifacts:
            path = artifact["path"]
            expected = artifact["sha256"]
            with Path(path).open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != expected:
                raise ValueError(f"SHA-256 mismatch for {path}")

    def _dispatch(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if method == "mapgis.get_job_status":
            job = self.jobs[params["job_id"]]
            job["polls"] += 1
            if job["polls"] > 1:
                job["status"] = "succeeded"
                job["progress"] = 100
            return {"simulated": True, "operation": method, "data": dict(job)}
        if method not in {
            "mapgis.diagnose", "mapgis.inspect_layer", "mapgis.query_features", "mapgis.get_crs",
            "mapgis.update_attributes", "mapgis.append_features", "mapgis.delete_features",
            "mapgis.reproject_layer", "mapgis.topology_check", "mapgis.topology_build_regions",
            "mapgis.export_standard",
        }:
            raise MapGISError("ERR_INVALID_ARGUMENT", f"Unknown bridge method {method}", "Use one of the mapgis.* methods in protocol/rpc_schema.json.")
        if method == "mapgis.diagnose":
            data = {"mcp_version": "2026-07-28", "bridge_rtt_ms": None, "worker_pid": None, "worker_memory_bytes": None, "session_id": None, "worker_session_valid": None, "licence_service": "unverified", "dongle_available": None, "staging_free_bytes": None}
        elif method == "mapgis.inspect_layer":
            data = {"file_type": params.get("path", "").rsplit(".", 1)[-1].lower(), "logical_feature_count": 0, "physical_slot_count": 0, "soft_deleted_count": 0, "bbox": None, "fields": [], "crs": None, "backend": params.get("backend", "auto")}
        elif method == "mapgis.query_features":
            data = {"features": [], "total_matched": 0, "has_more": False, "offset": params.get("offset", 0), "limit": params.get("limit", 100)}
        elif method == "mapgis.get_crs":
            data = {"projection": "unverified", "epsg_hint": None, "parameters": {}}
        elif method == "mapgis.update_attributes":
            data = {"dry_run": params.get("dry_run", True), "updated": 0, "skipped": len(params.get("updates", [])), "change_summary": "Mock backend did not modify data."}
        elif method == "mapgis.append_features":
            data = {"appended": 0, "ent_ids": [], "created": False}
        elif method == "mapgis.delete_features":
            data = {"deleted": 0, "skipped": len(params.get("ent_ids", [])), "compacted": False}
        elif method == "mapgis.reproject_layer":
            data = {"before_bbox": None, "after_bbox": None, "control_points": [], "output_path": params.get("output_path")}
        elif method in {"mapgis.topology_check", "mapgis.topology_build_regions"} and params.get("async_mode", method.endswith("build_regions")):
            job_id = str(uuid.uuid4())
            self.jobs[job_id] = {"job_id": job_id, "status": "pending", "progress": 0, "elapsed_ms": 0, "output_path": params.get("output_wp_path", params.get("output_path")), "polls": 0}
            data = {"job_id": job_id, "status": "pending"}
            return {"simulated": True, "operation": method, "status": "pending", "data": data}
        elif method == "mapgis.topology_check":
            data = {"errors": [], "checked_rules": params.get("rules", [])}
        elif method == "mapgis.topology_build_regions":
            data = {"regions_created": 0, "unclosed_residuals": [], "output_wp_path": params.get("output_wp_path")}
        else:
            data = {"format": params.get("format"), "output_path": params.get("output_path"), "feature_count": 0}
        return {"simulated": True, "operation": method, "status": "succeeded", "data": data}

    @classmethod
    def _error(cls, request_id: Any, code: str, detail: str | None = None) -> dict[str, Any]:
        payload = error_payload(code, detail)
        rpc_code = payload.pop("rpc_code")
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": rpc_code, "message": payload["message"], "data": payload}}


async def serve(host: str, port: int, token: str) -> None:
    bridge = MockBridge(token)

    async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while line := await asyncio.wait_for(reader.readline(), timeout=FRAME_TIMEOUT_SECONDS):
                if len(line) > MAX_FRAME_BYTES + 1:
                    response = bridge._error(None, "ERR_FRAME_TOO_LARGE")
                else:
                    try:
                        request = json.loads(line.decode("utf-8"))
                        response = await bridge.handle(request)
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error", "data": error_payload("ERR_INVALID_ARGUMENT")}}
                data = json.dumps(response, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
                writer.write(data)
                await writer.drain()
        except (asyncio.LimitOverrunError, asyncio.TimeoutError, ConnectionError):
            pass
        finally:
            writer.close()
            await writer.wait_closed()

    server = await asyncio.start_server(handle_client, host, port, limit=MAX_FRAME_BYTES + 2)
    async with server:
        await server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Standalone simulated MapGIS JSON-RPC bridge")
    parser.add_argument("--host", default=os.environ.get("MAPGIS_BRIDGE_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("MAPGIS_BRIDGE_PORT", "18765")))
    args = parser.parse_args()
    token = os.environ.get("MAPGIS_BRIDGE_TOKEN", "")
    if not token:
        parser.error("set MAPGIS_BRIDGE_TOKEN in the runtime environment")
    asyncio.run(serve(args.host, args.port, token))


if __name__ == "__main__":
    main()
