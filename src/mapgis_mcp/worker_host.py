from __future__ import annotations

import ctypes
import json
import subprocess
import threading
import time
from ctypes import wintypes
from typing import Any, Callable, Sequence

from .worker_runtime import ALLOWED_METHODS, ALLOWED_MODES, MAX_FRAME_BYTES, PROTOCOL_VERSION


class WorkerError(RuntimeError):
    pass


class WorkerTimeout(WorkerError):
    pass


def windows_session_context() -> dict[str, Any]:
    """Read the current process' Windows interactive-session facts."""
    if __import__("sys").platform != "win32":
        raise WorkerError("x86 Worker host is Windows-only")
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    kernel32.ProcessIdToSessionId.restype = wintypes.BOOL
    pid = __import__("os").getpid()
    sid = wintypes.DWORD(0)
    if not kernel32.ProcessIdToSessionId(pid, ctypes.byref(sid)):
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
                raise WorkerError(f"WTS returned no value for info class {info_class}")
            if string_value:
                return ctypes.wstring_at(value)
            return int(ctypes.cast(value, ctypes.POINTER(wintypes.DWORD)).contents.value)
        finally:
            if value:
                wts.WTSFreeMemory(value)

    state = query(8, False)  # WTSConnectState; WTSActive == 0
    station = query(6, True) # WTSWinStationName
    return {
        "pid": pid,
        "session_id": int(sid.value),
        "active_console_session_id": active_console,
        "session_state": "Active" if state == 0 else str(state),
        "winstation": station,
    }


class WorkerHost:
    """Fail-closed serialized JSONL host for x86 self_check/noop workers only."""

    def __init__(self, argv: Sequence[str], *, mode: str = "self_check",
                 timeout: float = 15.0, startup_timeout: float = 5.0,
                 dialog_detector: Callable[[], bool] | None = None,
                 poll_interval: float = 0.05,
                 parent_context: Callable[[], dict[str, Any]] = windows_session_context,
                 popen: Callable[..., Any] = subprocess.Popen) -> None:
        if not argv:
            raise ValueError("argv must not be empty")
        if mode not in ALLOWED_MODES:
            raise ValueError("only self_check and noop modes are permitted")
        if dialog_detector is None or not callable(dialog_detector):
            raise WorkerError("a modal-dialog watchdog hook must be injected")
        if timeout <= 0 or startup_timeout <= 0 or poll_interval <= 0:
            raise ValueError("timeouts and poll_interval must be positive")
        self.timeout = timeout
        self.startup_timeout = startup_timeout
        self.dialog_detector = dialog_detector
        self.poll_interval = poll_interval
        self.mode = mode
        self._lock = threading.Lock()
        self._next_id = 0
        self._closed = False
        self.parent = parent_context()
        self._validate_parent_context(self.parent)
        self._check_dialog()
        self._process = popen(list(argv), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=False, bufsize=0,
                              close_fds=True)
        try:
            self.ready = self._read_json_line(self.startup_timeout)
            self._validate_handshake(self.ready)
        except BaseException:
            self._stop()
            raise

    @staticmethod
    def _validate_parent_context(context: dict[str, Any]) -> None:
        sid = context.get("session_id")
        if not isinstance(sid, int) or sid <= 0:
            raise WorkerError("parent is not in an interactive session")
        if context.get("session_state") != "Active" or context.get("winstation") != "Console":
            raise WorkerError("parent is not in an active Console session")
        if context.get("active_console_session_id") != sid:
            raise WorkerError("parent session is not the active Console session")

    def _check_dialog(self) -> None:
        try:
            detected = self.dialog_detector()
        except Exception as exc:
            raise WorkerError("modal-dialog watchdog failed") from exc
        if detected:
            raise WorkerError("modal dialog detected by watchdog")

    def _stop(self) -> None:
        process = getattr(self, "_process", None)
        if process is None:
            return
        if process.poll() is not None:
            return
        try:
            process.terminate()
        except (OSError, ProcessLookupError):
            pass
        try:
            process.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            finally:
                process.wait()

    def _read_json_line(self, timeout: float) -> dict[str, Any]:
        process = self._process
        result: list[bytes] = []
        failures: list[BaseException] = []

        def read_line() -> None:
            try:
                result.append(process.stdout.readline(MAX_FRAME_BYTES + 1))
            except BaseException as exc:
                failures.append(exc)

        reader = threading.Thread(target=read_line, name="mapgis-worker-read", daemon=True)
        reader.start()
        deadline = time.monotonic() + timeout
        while reader.is_alive():
            if process.poll() is not None:
                self._stop()
                raise WorkerError("worker exited while awaiting protocol frame")
            self._check_dialog()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self._stop()
                raise WorkerTimeout("worker protocol frame timed out")
            reader.join(min(self.poll_interval, remaining))
        if failures:
            raise WorkerError("worker protocol read failed") from failures[0]
        line = result[0] if result else b""
        if not line or not line.endswith(b"\n"):
            raise WorkerError("worker closed stdout or sent unterminated frame")
        if len(line) > MAX_FRAME_BYTES:
            self._stop()
            raise WorkerError("worker frame exceeds maximum size")
        try:
            value = json.loads(line[:-1].decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WorkerError("worker sent malformed JSON") from exc
        if not isinstance(value, dict):
            raise WorkerError("worker frame must be a JSON object")
        return value

    def _write_frame(self, payload: bytes) -> None:
        if len(payload) > MAX_FRAME_BYTES:
            raise WorkerError("request exceeds maximum frame size")
        process = self._process
        failures: list[BaseException] = []
        finished = threading.Event()

        def write_frame() -> None:
            try:
                process.stdin.write(payload)
                process.stdin.flush()
            except BaseException as exc:
                failures.append(exc)
            finally:
                finished.set()

        writer = threading.Thread(target=write_frame, name="mapgis-worker-write", daemon=True)
        writer.start()
        deadline = time.monotonic() + self.timeout
        while not finished.is_set():
            if process.poll() is not None:
                raise WorkerError("worker exited while accepting request")
            self._check_dialog()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self._stop()
                raise WorkerTimeout("worker request write timed out")
            finished.wait(min(self.poll_interval, remaining))
        if failures:
            raise WorkerError("worker request write failed") from failures[0]

    def _validate_handshake(self, ready: dict[str, Any]) -> None:
        required = {"type", "protocol_version", "mode", "pid", "bits", "session_id",
                    "active_console_session_id", "session_state", "winstation", "apartment",
                    "capabilities", "native_capabilities"}
        if set(ready) != required or ready.get("type") != "ready":
            raise WorkerError("malformed worker handshake")
        if ready.get("protocol_version") != PROTOCOL_VERSION or ready.get("mode") != self.mode:
            raise WorkerError("worker protocol or mode mismatch")
        if ready.get("bits") != 32:
            raise WorkerError("worker is not 32-bit")
        if ready.get("session_id") != self.parent["session_id"] or ready.get("active_console_session_id") != self.parent["session_id"]:
            raise WorkerError("worker session does not match parent active Console session")
        if ready.get("session_state") != "Active" or ready.get("winstation") != "Console":
            raise WorkerError("worker is not in an active Console session")
        apartment = ready.get("apartment")
        if not isinstance(apartment, dict) or apartment.get("type") not in {"STA", "MAINSTA"} or apartment.get("type_value") not in {0, 3}:
            raise WorkerError("worker apartment is not STA")
        if ready.get("capabilities") != sorted(ALLOWED_METHODS) or ready.get("native_capabilities") != []:
            raise WorkerError("worker capability set is not fail-closed")

    def call(self, method: str, params: dict[str, Any] | None = None) -> Any:
        if method not in ALLOWED_METHODS:
            raise WorkerError("native/unknown method denied by fail-closed host")
        if self._closed:
            raise WorkerError("worker host is closed")
        with self._lock:
            process = self._process
            if process.poll() is not None:
                raise WorkerError("worker exited")
            self._next_id += 1
            request_id = self._next_id
            payload = json.dumps({"id": request_id, "method": method,
                                  "params": params if params is not None else {}, "mode": self.mode},
                                 ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
            try:
                self._write_frame(payload)
                response = self._read_json_line(self.timeout)
            except BaseException:
                self._stop()
                raise
            if response.get("id") != request_id:
                self._stop()
                raise WorkerError("mismatched worker response id")
            if set(response) == {"id", "error"}:
                raise WorkerError(str(response["error"]))
            if set(response) != {"id", "result"}:
                self._stop()
                raise WorkerError("malformed worker response")
            return response["result"]

    def close(self) -> None:
        if self._closed:
            return
        with self._lock:
            self._closed = True
            self._stop()
