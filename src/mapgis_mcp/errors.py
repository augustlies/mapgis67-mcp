from __future__ import annotations

from dataclasses import dataclass


@dataclass
class MapGISError(Exception):
    code: str
    message: str = ""
    hint: str = ""
    rpc_code: int = -32000

    def __post_init__(self) -> None:
        default_rpc_code, default_message, default_hint = ERRORS.get(self.code, ERRORS["ERR_INTERNAL"])
        if self.rpc_code == -32000:
            self.rpc_code = default_rpc_code
        if not self.message:
            self.message = default_message
        if not self.hint:
            self.hint = default_hint
        Exception.__init__(self, self.message)

    def __str__(self) -> str:
        return self.message


ERRORS: dict[str, tuple[int, str, str]] = {
    "ERR_AUTHENTICATION_FAILED": (-32001, "Bridge token authentication failed", "Inject the same non-empty MAPGIS_BRIDGE_TOKEN into the MCP server and bridge."),
    "ERR_PATH_OUT_OF_WORKSPACE": (-32002, "Path is outside the configured workspaces", "Set MAPGIS_MCP_WORKSPACES to an existing directory containing the requested path."),
    "ERR_PATH_SYMLINK": (-32003, "Workspace paths may not contain symbolic links", "Use a regular path beneath a configured workspace root."),
    "ERR_PATH_PARENT_MISSING": (-32004, "Output parent directory does not exist", "Create the output parent directory beneath an allowed workspace before retrying."),
    "ERR_PATH_INVALID": (-32005, "Path is invalid or is not an allowed file", "Use an absolute file path beneath an existing configured workspace."),
    "ERR_HASH_MISMATCH": (-32006, "Artifact SHA-256 does not match", "Recompute SHA-256 from the exact input file and retry."),
    "ERR_INCONSISTENT_ACTIVE_FLAGS": (-32070, "Active-record flags disagree", "Inspect the .wl/.wt header @260 count and per-record flags; the file may be corrupted."),
    "ERR_BRIDGE_TIMEOUT": (-32007, "Bridge request timed out", "Check bridge health and retry the request."),
    "ERR_BRIDGE_UNAVAILABLE": (-32008, "Bridge is unavailable", "Start the bridge and verify MAPGIS_BRIDGE_HOST and MAPGIS_BRIDGE_PORT."),
    "ERR_FRAME_TOO_LARGE": (-32009, "Bridge frame exceeds the configured limit", "Reduce the request or artifact manifest to at most 8 MiB encoded JSON."),
    "ERR_BRIDGE_PROTOCOL": (-32010, "Bridge returned an invalid JSON-RPC response", "Check that the endpoint is the MapGIS JSON-RPC bridge."),
    "ERR_WORKER_SESSION_INVALID": (-32020, "Worker is not in an interactive user session", "Start the Worker under the logged-in Windows desktop session."),
    "ERR_SDK_DONGLE_NOT_FOUND": (-32021, "MapGIS licence dongle was not found", "Connect the authorized dongle and verify MapGIS Licence Service."),
    "ERR_MODAL_DIALOG_BLOCKED": (-32022, "A modal dialog is blocking the Worker", "Resolve the dialog in the interactive Windows session and retry."),
    "ERR_WORKER_CRASHED_DUMP_CAPTURED": (-32023, "Worker crashed and a dump was captured", "Inspect the recorded dump before retrying the operation."),
    "ERR_JOB_NOT_FOUND": (-32024, "Asynchronous job was not found", "Use the job_id returned by the operation that started the job."),
    "ERR_INVALID_ARGUMENT": (-32602, "Tool arguments are invalid", "Check the tool schema and correct the listed argument."),
    "ERR_INTERNAL": (-32603, "Bridge operation failed", "Inspect bridge diagnostics and retry after correcting the reported cause."),
}


def error_payload(code: str, detail: str | None = None) -> dict[str, object]:
    rpc_code, message, hint = ERRORS.get(code, ERRORS["ERR_INTERNAL"])
    return {"code": code, "message": detail or message, "hint": hint, "rpc_code": rpc_code}
