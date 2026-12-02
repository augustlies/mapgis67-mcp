from __future__ import annotations

import argparse
import ctypes
import json
import struct
import sys
from ctypes import wintypes
from typing import Any, Callable, TextIO

PROTOCOL_VERSION = 1
MAX_FRAME_BYTES = 1024 * 1024
ALLOWED_MODES = frozenset({"self_check", "noop"})
ALLOWED_METHODS = frozenset({"self_check", "noop"})


def _windows_session_context(pid: int | None = None) -> dict[str, Any]:
    if sys.platform != "win32":
        raise RuntimeError("x86 worker self-check is Windows-only")
    process_id = int(pid if pid is not None else __import__("os").getpid())
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    kernel32.ProcessIdToSessionId.restype = wintypes.BOOL
    sid = wintypes.DWORD(0)
    if not kernel32.ProcessIdToSessionId(process_id, ctypes.byref(sid)):
        raise ctypes.WinError(ctypes.get_last_error())
    active_console = int(kernel32.WTSGetActiveConsoleSessionId())

    wts = ctypes.WinDLL("Wtsapi32.dll", use_last_error=True)
    wts.WTSQuerySessionInformationW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.INT,
        ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(wintypes.DWORD),
    ]
    wts.WTSQuerySessionInformationW.restype = wintypes.BOOL
    wts.WTSFreeMemory.argtypes = [wintypes.LPVOID]
    wts.WTSFreeMemory.restype = None

    def query(info_class: int, string_value: bool) -> Any:
        value = wintypes.LPWSTR()
        size = wintypes.DWORD(0)
        if not wts.WTSQuerySessionInformationW(None, sid.value, info_class, ctypes.byref(value), ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not value:
                raise RuntimeError(f"WTS returned no value for info class {info_class}")
            if string_value:
                return ctypes.wstring_at(value)
            return int(ctypes.cast(value, ctypes.POINTER(wintypes.DWORD)).contents.value)
        finally:
            if value:
                wts.WTSFreeMemory(value)

    state_value = query(8, False)  # WTSConnectState; WTSActive == 0
    station = query(6, True)       # WTSWinStationName
    return {
        "pid": process_id,
        "session_id": int(sid.value),
        "active_console_session_id": active_console,
        "connect_state_value": state_value,
        "connect_state": "Active" if state_value == 0 else str(state_value),
        "winstation": station,
        "bits": struct.calcsize("P") * 8,
    }


def _initialize_sta() -> tuple[Callable[[], None], dict[str, Any]]:
    if sys.platform != "win32":
        raise RuntimeError("x86 worker STA self-check is Windows-only")
    import pythoncom

    pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
    initialized = True
    try:
        apartment_type = wintypes.INT(-1)
        qualifier = wintypes.INT(-1)
        ole32 = ctypes.WinDLL("ole32", use_last_error=True)
        ole32.CoGetApartmentType.argtypes = [ctypes.POINTER(wintypes.INT), ctypes.POINTER(wintypes.INT)]
        ole32.CoGetApartmentType.restype = ctypes.c_long
        hr = ole32.CoGetApartmentType(ctypes.byref(apartment_type), ctypes.byref(qualifier))
        if hr < 0:
            raise OSError(f"CoGetApartmentType failed: HRESULT 0x{hr & 0xFFFFFFFF:08x}")
        apartment_value = int(apartment_type.value)
        apartment_name = {0: "STA", 3: "MAINSTA"}.get(apartment_value, str(apartment_value))
        if apartment_value not in {0, 3}:
            raise RuntimeError(f"Worker apartment is not STA: {apartment_name}")
        return pythoncom.CoUninitialize, {
            "type": apartment_name,
            "type_value": apartment_value,
            "qualifier_value": int(qualifier.value),
        }
    except BaseException:
        if initialized:
            pythoncom.CoUninitialize()
        raise


def _write_json_line(sink: Any, value: dict[str, Any]) -> None:
    line = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
    if len(line) > MAX_FRAME_BYTES:
        raise ValueError("response frame exceeds limit")
    sink.write(line)
    sink.flush()


def run_worker(mode: str, *, stdin: Any = None, stdout: Any = None,
               context_provider: Callable[[], dict[str, Any]] = _windows_session_context,
               sta_initializer: Callable[[], tuple[Callable[[], None], dict[str, Any]]] = _initialize_sta) -> None:
    """Serve only self_check/noop over stdio; no native methods are implemented."""
    if mode not in ALLOWED_MODES:
        raise ValueError("worker mode must be self_check or noop")
    source = stdin if stdin is not None else sys.stdin.buffer
    sink = stdout if stdout is not None else sys.stdout.buffer
    uninitialize, apartment = sta_initializer()
    try:
        context = context_provider()
        ready = {
            "type": "ready",
            "protocol_version": PROTOCOL_VERSION,
            "mode": mode,
            "pid": int(context["pid"]),
            "bits": int(context["bits"]),
            "session_id": int(context["session_id"]),
            "active_console_session_id": int(context["active_console_session_id"]),
            "session_state": context["connect_state"],
            "winstation": context["winstation"],
            "apartment": apartment,
            "capabilities": sorted(ALLOWED_METHODS),
            "native_capabilities": [],
        }
        _write_json_line(sink, ready)
        for raw_line in source:
            request: Any = None
            if isinstance(raw_line, str):
                raw_line = raw_line.encode("utf-8")
            if not raw_line.endswith(b"\n") or len(raw_line) > MAX_FRAME_BYTES:
                _write_json_line(sink, {"id": None, "error": "invalid or oversized frame"})
                continue
            try:
                request = json.loads(raw_line[:-1].decode("utf-8"))
                if not isinstance(request, dict) or set(request) != {"id", "method", "params", "mode"}:
                    raise ValueError("request must contain exactly id, method, params, mode")
                request_id = request["id"]
                method = request["method"]
                params = request["params"]
                request_mode = request["mode"]
                if not isinstance(request_id, int) or isinstance(request_id, bool) or request_id < 0:
                    raise ValueError("id must be a non-negative integer")
                if not isinstance(method, str) or not isinstance(params, dict):
                    raise ValueError("method must be a string and params an object")
                if request_mode not in ALLOWED_MODES or request_mode != mode:
                    raise ValueError("mode mismatch or unsupported mode")
                if method not in ALLOWED_METHODS:
                    raise ValueError("native/unknown method denied by fail-closed worker")
                if method == "self_check":
                    result = {"status": "succeeded", "mode": mode, "native_calls": 0, "pid": ready["pid"],
                              "bits": ready["bits"], "session_id": ready["session_id"],
                              "apartment": ready["apartment"]}
                else:
                    result = {"status": "noop", "native_calls": 0, "accepted": True}
                _write_json_line(sink, {"id": request_id, "result": result})
            except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
                _write_json_line(sink, {"id": request.get("id") if isinstance(request, dict) else None,
                                        "error": str(exc) or "invalid request"})
    finally:
        uninitialize()


def main() -> int:
    parser = argparse.ArgumentParser(description="Fail-closed x86 MapGIS worker self-check/no-op protocol")
    parser.add_argument("--mode", required=True, choices=sorted(ALLOWED_MODES))
    args = parser.parse_args()
    run_worker(args.mode)
    return 0


def run(handler: Callable[[str, dict[str, Any]], Any], *,
        stdin: TextIO | None = None, stdout: TextIO | None = None,
        initialize: Callable[[], None] = lambda: None,
        uninitialize: Callable[[], None] = lambda: None) -> None:
    """Legacy generic JSONL test helper; not used by the fail-closed Worker CLI."""
    source = stdin if stdin is not None else sys.stdin
    sink = stdout if stdout is not None else sys.stdout
    binary_sink = stdout is None and hasattr(sink, "buffer")
    if stdin is None and hasattr(source, "buffer"):
        source = source.buffer
    if binary_sink:
        sink = sink.buffer
    initialize()
    try:
        for line in source:
            try:
                request = json.loads(line)
                if not isinstance(request, dict) or set(request) != {"id", "method", "params"}:
                    raise ValueError("request must contain id, method, params")
                if not isinstance(request["method"], str) or not isinstance(request["params"], dict):
                    raise ValueError("method must be a string and params an object")
                try:
                    result = handler(request["method"], request["params"])
                    response = {"id": request["id"], "result": result}
                except Exception as exc:
                    response = {"id": request["id"], "error": str(exc) or "request failed"}
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                response = {"id": None, "error": str(exc) or "malformed request"}
            encoded = json.dumps(response, ensure_ascii=False, separators=(",", ":")) + "\n"
            sink.write(encoded.encode("utf-8") if binary_sink else encoded)
            sink.flush()
    finally:
        uninitialize()


if __name__ == "__main__":
    raise SystemExit(main())
