from __future__ import annotations

import ctypes
import json
import os
import shutil
import struct
import subprocess
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from .worker_runtime import ALLOWED_METHODS, ALLOWED_MODES, MAX_FRAME_BYTES, NATIVE_METHODS, NATIVE_WORKER_MODE, PROTOCOL_VERSION


def win32_dialog_watchdog(target_pid: int | None = None, *, auto_dismiss: bool = False) -> bool:
    from .worker_runtime import detect_modal_dialogs
    return bool(detect_modal_dialogs(target_pid, auto_dismiss=auto_dismiss))


def prepare_nonx_x86_python(python_exe: Path, cache_dir: Path | None = None) -> tuple[Path, dict[str, str]]:
    python_exe = Path(python_exe).resolve()
    site_packages = None
    if python_exe.parent.name.casefold() == "scripts":
        cfg = python_exe.parent.parent / "pyvenv.cfg"
        if cfg.is_file():
            home = next((line.split("=", 1)[1].strip() for line in cfg.read_text().splitlines()
                         if line.lower().startswith("home")), None)
            if home:
                python_exe = Path(home) / "python.exe"
            site_packages = cfg.parent / "Lib" / "site-packages"
    if not python_exe.is_file():
        raise FileNotFoundError(python_exe)
    env = dict(os.environ)
    paths = []
    if site_packages and site_packages.is_dir():
        paths.append(str(site_packages))
        paths.extend(str(site_packages / part) for part in ("win32", "win32\\lib", "pythonwin", "pywin32_system32")
                     if (site_packages / part).is_dir())
    if env.get("PYTHONPATH"): paths.append(env["PYTHONPATH"])
    if paths:
        env["PYTHONPATH"] = os.pathsep.join(paths)
    target = python_exe.parent / "python-mapgis-nonx.exe"

    def target_ready() -> bool:
        if not target.is_file() or target.stat().st_size != python_exe.stat().st_size:
            return False
        with target.open("rb") as stream:
            stream.seek(0x3c)
            pe_pointer = stream.read(4)
            if len(pe_pointer) != 4:
                return False
            pe_offset = struct.unpack("<I", pe_pointer)[0]
            stream.seek(pe_offset)
            if stream.read(4) != b"PE\0\0":
                return False
            stream.seek(pe_offset + 24)
            magic_bytes = stream.read(2)
            if len(magic_bytes) != 2:
                return False
            magic = struct.unpack("<H", magic_bytes)[0]
            if magic not in (0x10b, 0x20b):
                return False
            stream.seek(pe_offset + 24 + (70 if magic == 0x10b else 86))
            flag_bytes = stream.read(2)
            return len(flag_bytes) == 2 and (struct.unpack("<H", flag_bytes)[0] & 0x0100) == 0

    if target_ready():
        return target, env
    lock_path = python_exe.parent / "python-mapgis-nonx.exe.lock"
    lock_fd = None
    for lock_attempt in range(1, 11):
        try:
            lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            if lock_attempt == 10:
                raise TimeoutError(f"timed out waiting for non-NX Python lock: {lock_path}; "
                                   f"target={target}; exists={target.exists()}")
            time.sleep(0.1 * lock_attempt)
    try:
        last_error = None
        for attempt in range(1, 11):
            try:
                source_stat = python_exe.stat()
                if target_ready():
                    return target, env
                target_fd = os.open(target, os.O_CREAT | os.O_RDWR | getattr(os, "O_BINARY", 0))
                with os.fdopen(target_fd, "r+b") as stream:
                    locked = False
                    try:
                        if os.name == "nt":
                            import msvcrt
                            stream.seek(0)
                            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
                            locked = True
                        with python_exe.open("rb") as source:
                            stream.seek(0)
                            shutil.copyfileobj(source, stream)
                        stream.truncate()
                        stream.seek(0x3c); pe_offset = struct.unpack("<I", stream.read(4))[0]
                        stream.seek(pe_offset)
                        if stream.read(4) != b"PE\0\0": raise ValueError("invalid PE executable")
                        stream.seek(pe_offset + 24)
                        magic = struct.unpack("<H", stream.read(2))[0]
                        dll_offset = pe_offset + 24 + (70 if magic == 0x10b else 86 if magic == 0x20b else -1)
                        if dll_offset < pe_offset: raise ValueError("unknown PE optional header")
                        stream.seek(dll_offset); flags = struct.unpack("<H", stream.read(2))[0]
                        stream.seek(dll_offset); stream.write(struct.pack("<H", flags & ~0x0100))
                        stream.flush()
                        os.fsync(stream.fileno())
                    finally:
                        if locked:
                            stream.seek(0)
                            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                os.utime(target, ns=(source_stat.st_atime_ns, source_stat.st_mtime_ns))
                return target, env
            except OSError as exc:
                last_error = exc
                if attempt < 10:
                    time.sleep(0.1 * attempt)
        raise OSError(f"non-NX Python preparation failed: target={target}; "
                      f"exists={target.exists()}; {last_error}") from last_error
    finally:
        if lock_fd is not None:
            os.close(lock_fd)
            lock_path.unlink(missing_ok=True)


class NativeWorkerClient:
    """Small serialized stdio client for the isolated 32-bit native worker."""
    def __init__(self, argv: Sequence[str], *, timeout: float = 30.0,
                 dialog_detector: Callable[[], bool] = lambda: win32_dialog_watchdog(auto_dismiss=True),
                 env: Mapping[str, str] | None = None, cwd: str | Path | None = None) -> None:
        if not argv:
            raise ValueError("argv must not be empty")
        self.timeout, self.dialog_detector = timeout, dialog_detector
        self._lock, self._next_id, self._closed = threading.Lock(), 0, False
        self.process = subprocess.Popen(list(argv), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, bufsize=0, close_fds=True, env=dict(env) if env is not None else None,
                                        cwd=str(cwd) if cwd is not None else None)
        self.ready = self._read()
        if (self.ready.get("type") != "ready" or self.ready.get("mode") != NATIVE_WORKER_MODE or
                self.ready.get("bits") != 32 or self.ready.get("capabilities") != sorted(NATIVE_METHODS)):
            self.close()
            raise WorkerError("invalid native worker handshake")

    def _read(self) -> dict[str, Any]:
        if self.dialog_detector():
            raise WorkerError("ERR_MODAL_DIALOG_BLOCKED: modal dialog detected by watchdog")
        result: list[bytes] = []
        def read_line() -> None:
            stdout = self.process.stdout
            result.append(stdout.readline(MAX_FRAME_BYTES + 1) if stdout is not None else b"")
        thread = threading.Thread(target=read_line, daemon=True)
        thread.start(); deadline = time.monotonic() + self.timeout
        while thread.is_alive():
            if self.dialog_detector(): raise WorkerError("ERR_MODAL_DIALOG_BLOCKED: modal dialog detected by watchdog")
            if self.process.poll() is not None: raise WorkerError("native worker exited")
            if time.monotonic() >= deadline: raise WorkerTimeout("native worker timed out")
            thread.join(.05)
        if not result or not result[0].endswith(b"\n") or len(result[0]) > MAX_FRAME_BYTES:
            raise WorkerError("invalid native worker frame")
        value = json.loads(result[0].decode("utf-8"))
        if not isinstance(value, dict): raise WorkerError("invalid native worker JSON")
        return value

    def call(self, method: str, params: dict[str, Any] | None = None) -> Any:
        if method not in NATIVE_METHODS or self._closed: raise WorkerError("native method denied or client closed")
        with self._lock:
            self._next_id += 1; request_id = self._next_id
            payload = json.dumps({"id": request_id, "method": method, "params": params or {}, "mode": NATIVE_WORKER_MODE}, separators=(",", ":")).encode() + b"\n"
            self.process.stdin.write(payload); self.process.stdin.flush()
            response = self._read()
            if response.get("id") != request_id: raise WorkerError("mismatched native worker response")
            if "error" in response: raise WorkerError(str(response["error"]))
            return response.get("result")

    def close(self) -> None:
        if self._closed: return
        self._closed = True
        if self.process.poll() is None:
            self.process.terminate()
            try: self.process.wait(timeout=1)
            except subprocess.TimeoutExpired: self.process.kill(); self.process.wait()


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
            raise WorkerError("ERR_MODAL_DIALOG_BLOCKED: modal dialog detected by watchdog")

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
