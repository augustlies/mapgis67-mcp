from __future__ import annotations

import argparse
import ctypes
import json
import os
import struct
import binascii
import subprocess
import sys
import time
from pathlib import Path
from ctypes import wintypes
from typing import Any, Callable, TextIO

PROTOCOL_VERSION = 1
MAX_FRAME_BYTES = 1024 * 1024
ALLOWED_MODES = frozenset({"self_check", "noop"})
ALLOWED_METHODS = frozenset({"self_check", "noop"})
NATIVE_WORKER_MODE = "mapgis_v2"
NATIVE_METHODS = frozenset({"ping", "probe_native", "ensure_dogserver", "check_dialogs"})
_DIALOG_WORDS = ("MapGIS", "错误", "警告", "提示", "Error", "Warning", "Dog", "加密狗", "输入文件名")
_DOG_PROBE_DENIED = False
_DOG_PROBE_DENIED_MARKERS = ("拒绝访问", "access is denied", "access denied", "winerror 5", "errno 13")


def _is_own_process_window(pid: int, depth: int = 0) -> bool:
    """Return True when pid belongs to this process or one of its descendants."""
    if pid == os.getpid():
        return True
    if depth >= 5 or pid <= 0:
        return False
    try:
        output = subprocess.check_output(
            ["wmic", "process", "where", f"ProcessId={pid}", "get", "ParentProcessId", "/format:value"],
            text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        for line in output.splitlines():
            line = line.strip()
            if line.startswith("ParentProcessId=") and line.split("=", 1)[1].isdigit():
                return _is_own_process_window(int(line.split("=", 1)[1]), depth + 1)
    except (OSError, subprocess.SubprocessError):
        pass
    return False


def detect_modal_dialogs(target_pid: int | None = None, *, auto_dismiss: bool = False) -> list[dict[str, Any]]:
    if sys.platform != "win32":
        return []
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    found: list[dict[str, Any]] = []
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    def visit(hwnd: int, _param: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if target_pid is not None and pid.value != target_pid:
            return True
        cls, title = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(1024)
        user32.GetClassNameW(hwnd, cls, len(cls))
        user32.GetWindowTextW(hwnd, title, len(title))
        is_modal_class = cls.value == "#32770"
        title_hit = any(word.casefold() in title.value.casefold() for word in _DIALOG_WORDS)
        if is_modal_class or (title_hit and _is_own_process_window(pid.value)):
            dismissed = bool(auto_dismiss and user32.PostMessageW(hwnd, 0x0010, 0, 0))
            found.append({"hwnd": int(hwnd), "pid": int(pid.value), "class_name": cls.value,
                          "title": title.value, "dismissed": dismissed})
        return True
    user32.EnumWindows(callback_type(visit), 0)
    return found


def _mapgis_root(mapgis_root: Path | None = None) -> Path:
    for value in (os.environ.get("MAPGIS_HOME"), str(mapgis_root) if mapgis_root else None,
                  r"D:\GIS\mapgis67", r"D:\AI Playground\GIS\mapgis67"):
        if value and (Path(value) / "Program").is_dir():
            return Path(value)
    return Path(mapgis_root) if mapgis_root else Path(r"D:\GIS\mapgis67")


def _probe_denied(error: BaseException) -> bool:
    fragments = [str(error)]
    for attribute in ("output", "stdout", "stderr"):
        value = getattr(error, attribute, None)
        if isinstance(value, bytes):
            try:
                value = value.decode("mbcs", errors="replace")
            except (LookupError, UnicodeDecodeError):
                value = value.decode("latin-1", errors="replace")
        if value:
            fragments.append(str(value))
    text = "\n".join(fragments).casefold()
    return any(marker in text for marker in _DOG_PROBE_DENIED_MARKERS)


def _dog_processes(*, strict: bool = False) -> list[int]:
    """Return DogServer67 PIDs.

    Raises RuntimeError("ERR_DOGSERVER_PROBE_DENIED") when the process table
    cannot be read and strict=True; returns [] only when the query genuinely
    succeeded with no match, or when strict is False for backwards
    compatibility.
    """
    global _DOG_PROBE_DENIED
    if sys.platform != "win32":
        return []
    try:
        output = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq DogServer67.exe", "/FO", "CSV", "/NH"],
            encoding="oem", errors="replace", stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError, UnicodeError) as error:
        if _probe_denied(error):
            _DOG_PROBE_DENIED = True
            if strict:
                raise RuntimeError("ERR_DOGSERVER_PROBE_DENIED") from error
        return []
    try:
        import csv, io
        return [int(row[1]) for row in csv.reader(io.StringIO(output)) if len(row) > 1 and row[0].casefold() == "dogserver67.exe" and row[1].isdigit()]
    except (TypeError, ValueError):
        return []


def ensure_dogserver(mapgis_root: Path | None = None, *, launch: bool = True, timeout: float = 5.0) -> dict[str, Any]:
    root = _mapgis_root(mapgis_root)
    exe = root / "DogServer67.exe"
    if not exe.is_file():
        raise FileNotFoundError(str(exe))
    pids = _dog_processes()
    started = False
    if not pids and launch:
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen([str(exe)], cwd=str(exe.parent), creationflags=flags,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        started = True
        deadline = time.monotonic() + max(0, timeout)
        while not pids and time.monotonic() < deadline:
            time.sleep(min(.1, max(0, deadline - time.monotonic())))
            pids = _dog_processes()
    return {"running": bool(pids), "pid": pids[0] if pids else None, "started": started, "exe_path": str(exe)}


def _resolve_export_rva(dll_path: Path, ordinal: int) -> int:
    """纯 Python 解析 PE 导出表，返回指定 ordinal 的 RVA；解析失败抛 RuntimeError。"""
    data = Path(dll_path).read_bytes()

    def u16(offset: int) -> int:
        return struct.unpack_from("<H", data, offset)[0]

    def u32(offset: int) -> int:
        return struct.unpack_from("<I", data, offset)[0]

    try:
        pe = u32(0x3C)
        if data[pe:pe + 4] != b"PE\0\0":
            raise ValueError("invalid PE signature")
        optional = pe + 24
        magic = u16(optional)
        directory_offset = optional + (96 if magic == 0x10B else 112 if magic == 0x20B else 0)
        if not directory_offset:
            raise ValueError("unsupported optional header")
        export_rva = u32(directory_offset)
        if not export_rva:
            raise ValueError("missing export directory")
        sections_offset = optional + u16(pe + 20)
        section_count = u16(pe + 6)
        sections = [(u32(s + 12), max(u32(s + 8), u32(s + 16)), u32(s + 20))
                    for s in (sections_offset + i * 40 for i in range(section_count))]

        def offset_for(rva: int) -> int:
            for va, size, raw in sections:
                if va <= rva < va + size:
                    return raw + rva - va
            if rva < len(data):
                return rva
            raise ValueError(f"RVA outside file: {rva:#x}")

        export = offset_for(export_rva)
        base, function_count, name_count = u32(export + 16), u32(export + 20), u32(export + 24)
        functions, names, name_ordinals = (u32(export + 28), u32(export + 32), u32(export + 36))
        index = ordinal - base
        if index < 0 or index >= function_count:
            raise ValueError(f"ordinal {ordinal} out of range")
        found = False
        for i in range(name_count):
            name_index = u16(offset_for(name_ordinals + i * 2))
            if name_index == index:
                found = True
                break
        if not found:
            raise ValueError(f"ordinal {ordinal} has no named export")
        return u32(offset_for(functions + index * 4))
    except (IndexError, struct.error, ValueError) as exc:
        raise RuntimeError(f"could not resolve export ordinal {ordinal} in {dll_path}: {exc}") from exc


def _patch_rt_loadenv(basroot: Any, module_base: int) -> dict[str, Any]:
    """就地改写 basroot!rt_LoadEnv 入口为 `mov eax, 0x10014088; ret 4`（6+2 字节），并用 VirtualProtect 放开 PAGE_EXECUTE_READWRITE，写完恢复原保护。"""
    rva = _resolve_export_rva(Path(basroot._name), 312)
    entry = module_base + rva
    original = ctypes.string_at(entry, 8)
    patch = b"\xB8" + struct.pack("<I", module_base + 0x14088) + b"\xC2\x04\x00"
    kernel32 = ctypes.windll.kernel32
    protect = kernel32.VirtualProtect
    protect.argtypes = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32))
    protect.restype = wintypes.BOOL
    old = ctypes.c_uint32()
    if not protect(ctypes.c_void_p(entry), len(patch), 0x40, ctypes.byref(old)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        ctypes.memmove(entry, patch, len(patch))
    finally:
        restored = ctypes.c_uint32()
        if not protect(ctypes.c_void_p(entry), len(patch), old.value, ctypes.byref(restored)):
            raise ctypes.WinError(ctypes.get_last_error())
    return {"patched": True, "entry": entry, "original_bytes": binascii.hexlify(original).decode("ascii"), "rva": rva}


def _prepare_gis_env(program: Path) -> tuple[Any, dict[str, Any]]:
    program = Path(program)
    if not program.is_dir():
        raise FileNotFoundError(str(program))
    root = program.parent
    os.environ["PATH"] = str(program) + os.pathsep + os.environ.get("PATH", "")
    cookie = os.add_dll_directory(str(program)) if hasattr(os, "add_dll_directory") else None
    dog = ensure_dogserver(root, launch=False)
    dialogs = detect_modal_dialogs(auto_dismiss=True)
    if dialogs:
        raise RuntimeError("ERR_MODAL_DIALOG_BLOCKED: modal dialog detected before DLL loading")
    basroot = ctypes.WinDLL(str(program / "basroot.dll"))
    patch = _patch_rt_loadenv(basroot, int(basroot._handle))
    paths = [root / "Clib", program, Path.cwd(), Path(os.getenv("TEMP") or os.getenv("TMP") or "."), root / "Slib"]
    encoded_paths = []
    for path in paths:
        raw = str(path).encode("mbcs")
        if len(raw) >= 128:
            raise RuntimeError(f"MapGIS environment path exceeds 127 bytes: {path}")
        encoded_paths.append(raw.ljust(128, b"\x00"))
    basroot.rt_GetEnv.restype = ctypes.c_void_p
    payload = b"".join(encoded_paths)
    if len(payload) != 0x280:
        raise RuntimeError("invalid MapGIS environment payload size")
    ctypes.memmove(int(basroot._handle) + 0x14088, payload, 0x280)
    env_ptr = basroot.rt_GetEnv()
    if not env_ptr:
        raise RuntimeError("basroot.rt_GetEnv returned NULL")
    slib = ctypes.string_at(int(env_ptr) + 0x200, 128).split(b"\x00", 1)[0].decode("mbcs")
    if Path(slib).resolve() != (root / "Slib").resolve():
        raise RuntimeError(f"basroot Slib environment mismatch: {slib}")
    return basroot, {"program": program, "root": root, "cookie": cookie, "dogserver": dog,
                     "dialogs_detected": dialogs, "rt_loadenv_patch": patch, "slib_dir": slib}


def probe_mapgis_dlls(mapgis_root: Path | None = None, *, ensure_dog: bool = True) -> dict[str, Any]:
    if struct.calcsize("P") * 8 != 32:
        raise RuntimeError("probe_mapgis_dlls requires 32-bit x86 process")
    root = _mapgis_root(mapgis_root)
    program = root / "Program"
    dog = ensure_dogserver(root, launch=True) if ensure_dog else {"running": False, "pid": None, "started": False, "exe_path": str(root / "DogServer67.exe")}
    basroot, env = _prepare_gis_env(program)
    env["dogserver"] = dog
    dialogs = env["dialogs_detected"]
    def check_dialogs() -> None:
        current = detect_modal_dialogs(auto_dismiss=True)
        dialogs.extend(current)
        if current:
            raise RuntimeError("ERR_MODAL_DIALOG_BLOCKED: modal dialog detected during DLL loading")
    check_dialogs()
    specs = {"BaseExt.dll": [], "bas60.dll": ["?_LoadFile@C60_WorkArea@@QAEFXZ", "?_SaveFile@C60_WorkArea@@QAEFXZ"],
             "vbW60Area.dll": ["bLoadFile", "bSaveFile", "bOpenArea", "bCloseArea"]}
    loaded: dict[str, Any] = {}
    for name, symbols in specs.items():
        check_dialogs()
        dll = ctypes.WinDLL(str(program / name))
        check_dialogs()
        ok = [symbol for symbol in symbols if getattr(dll, symbol, None) is not None]
        loaded[name] = {"loaded": True, "handle": int(dll._handle), "exports_ok": ok}
    env_ptr_after = basroot.rt_GetEnv()
    slib_after = ctypes.string_at(int(env_ptr_after) + 0x200, 128).split(b"\x00", 1)[0].decode("mbcs")
    if Path(slib_after).resolve() != (root / "Slib").resolve():
        raise RuntimeError(f"basroot Slib reverted after native DLL load: {slib_after}")
    return {"bits": 32, "mapgis_program_dir": str(program), "dogserver": env["dogserver"], "dlls": loaded,
            "slib_dir": str(root / "Slib"), "slib_dir_after_dll_load": slib_after,
            "rt_loadenv_patch": env["rt_loadenv_patch"], "dialogs_detected": dialogs, "session": _windows_session_context()}


def native_open_workspace(program_dir: str | Path, workspace_std: str) -> dict[str, Any]:
    """Prepare MapGIS and report when the bOpenArea ABI is not verified."""
    if struct.calcsize("P") * 8 != 32:
        raise RuntimeError("native_open_workspace requires 32-bit x86 process")
    program = Path(program_dir)
    ensure_dogserver(program.parent, launch=True)
    basroot, env = _prepare_gis_env(program)
    # Resolve the known exports, but do not call bOpenArea until its ABI is verified.
    bas60 = ctypes.WinDLL(str(program / "bas60.dll"))
    getattr(bas60, "?_LoadFile@C60_WorkArea@@QAEFXZ")
    vb_area = ctypes.WinDLL(str(program / "vbW60Area.dll"))
    open_area = vb_area.bOpenArea  # Export pointer only; its parameter count is unverified.
    del open_area
    return {"opened": False, "reason": "signature_unverified", "prototype_verified": False,
            "handle": 0, "workspace": str(Path(workspace_std)), "mode": "vbW60Area"}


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


def run_native_worker(*, stdin: Any = None, stdout: Any = None,
                      context_provider: Callable[[], dict[str, Any]] = _windows_session_context,
                      sta_initializer: Callable[[], tuple[Callable[[], None], dict[str, Any]]] = _initialize_sta) -> None:
    source, sink = stdin if stdin is not None else sys.stdin.buffer, stdout if stdout is not None else sys.stdout.buffer
    uninitialize, apartment = sta_initializer()
    try:
        context = context_provider()
        ready = {"type": "ready", "protocol_version": PROTOCOL_VERSION, "mode": NATIVE_WORKER_MODE,
                 "pid": int(context["pid"]), "bits": struct.calcsize("P") * 8,
                 "session_id": int(context["session_id"]), "active_console_session_id": int(context["active_console_session_id"]),
                 "session_state": context["connect_state"], "winstation": context["winstation"],
                 "apartment": apartment, "capabilities": sorted(NATIVE_METHODS),
                 "native_capabilities": ["bas60.dll", "vbW60Area.dll"]}
        _write_json_line(sink, ready)
        for line in source:
            request: Any = None
            try:
                request = json.loads(line.decode("utf-8").strip())
                if not isinstance(request, dict) or set(request) != {"id", "method", "params", "mode"} or request["mode"] != NATIVE_WORKER_MODE or request["method"] not in NATIVE_METHODS:
                    raise ValueError("invalid native worker request")
                method, params = request["method"], request["params"]
                if not isinstance(params, dict): raise ValueError("params must be an object")
                if method == "ping": result = {"status": "ok", "bits": ready["bits"]}
                elif method == "check_dialogs": result = detect_modal_dialogs(auto_dismiss=bool(params.get("auto_dismiss", False)))
                elif method == "ensure_dogserver": result = ensure_dogserver(Path(params["mapgis_root"]) if params.get("mapgis_root") else None, launch=bool(params.get("launch", True)))
                else: result = probe_mapgis_dlls(Path(params["mapgis_root"]) if params.get("mapgis_root") else None, ensure_dog=bool(params.get("ensure_dog", True)))
                _write_json_line(sink, {"id": request["id"], "result": result})
            except Exception as exc:
                _write_json_line(sink, {"id": request.get("id") if isinstance(request, dict) else None, "error": str(exc)})
    finally:
        uninitialize()


def main() -> int:
    parser = argparse.ArgumentParser(description="MapGIS x86 worker")
    parser.add_argument("--mode", required=True, choices=sorted(ALLOWED_MODES | {NATIVE_WORKER_MODE}))
    args = parser.parse_args()
    if args.mode == NATIVE_WORKER_MODE:
        run_native_worker()
    else:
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
