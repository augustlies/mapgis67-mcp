from __future__ import annotations

import ctypes
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import worker_host, worker_runtime


_OBJECT_SIZE = 0x4000


def _atomic_json(path: Path, value: dict) -> None:
    staging = path.with_name("." + path.name + ".tmp")
    try:
        staging.write_text(json.dumps(value, ensure_ascii=True), encoding="utf-8")
        os.replace(staging, path)
    finally:
        staging.unlink(missing_ok=True)


def _x86_environment() -> tuple[Path, dict[str, str]]:
    home = Path(os.environ.get("LOCALAPPDATA", "")) / "mapgis67-mcp"
    python = home / "python-3.14.10-x86" / "python.exe"
    executable, environment = worker_host.prepare_nonx_x86_python(python)
    image = executable.read_bytes()
    pe_offset = struct.unpack_from("<I", image, 0x3C)[0]
    machine = struct.unpack_from("<H", image, pe_offset + 4)[0]
    magic = struct.unpack_from("<H", image, pe_offset + 24)[0]
    flags = struct.unpack_from("<H", image, pe_offset + 24 + 70)[0]
    if machine != 0x14C or magic != 0x10B or flags & 0x100:
        raise RuntimeError("ERR_X86_NONX_REQUIRED")
    paths = [str(Path(__file__).resolve().parents[1])]
    paths.extend(str(path) for path in (
        executable.parent / "Lib", executable.parent / "DLLs",
        executable.parent / "Lib" / "site-packages",
        *sorted(executable.parent.glob("python*.zip")),
    ) if path.exists())
    if environment.get("PYTHONPATH"):
        paths.append(environment["PYTHONPATH"])
    environment.update(
        PYTHONPATH=os.pathsep.join(paths), PYTHONUTF8="1",
        PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1",
        MAPGIS_DOGSERVER_EXTERNAL="1",
    )
    return executable, environment


def _run_child(argv: list[str], environment: dict[str, str], workdir: Path,
               timeout: float) -> int:
    proc = subprocess.Popen(
        argv, env=environment, cwd=workdir, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        return proc.wait(timeout=timeout)
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()


def verify_native_readback(path: Path, *, timeout: float = 90.0) -> dict:
    """Read a .wp/.wl/.wt through the isolated x86 native loader, without saving it."""
    started = time.monotonic()
    result = dict(ok=False, lin_num=None, reg_num=None, reason=None,
                  dialogs=[], crashed=False, file_size=0, slib_dir=None,
                  duration_seconds=0.0)
    try:
        path = Path(path).resolve()
        if not path.is_file():
            result["reason"] = "ERR_FILE_NOT_FOUND"
            return result
        result["file_size"] = path.stat().st_size
        if result["file_size"] == 0:
            result["reason"] = "ERR_EMPTY_FILE"
            return result
        if path.suffix.lower() not in {".wl", ".wp", ".wt"}:
            result["reason"] = "ERR_UNSUPPORTED_EXTENSION"
            return result
        if not math.isfinite(timeout) or timeout <= 0:
            result["reason"] = "ERR_INVALID_TIMEOUT"
            return result
        if os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") != "1":
            try:
                worker_runtime._dog_processes(strict=True)
            except RuntimeError as error:
                if "ERR_DOGSERVER_PROBE_DENIED" in str(error):
                    result["reason"] = "ERR_DOGSERVER_PROBE_DENIED"
                    return result
        if sys.platform != "win32":
            result["reason"] = "ERR_NATIVE_UNAVAILABLE"
            return result
        program = worker_runtime._mapgis_root() / "Program"
        executable, environment = _x86_environment()
        scratch_root = Path(__file__).resolve().parents[2] / "temp"
        scratch_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="native-verify-", dir=scratch_root) as scratch:
            workdir = Path(scratch)
            report = workdir / "result.json"
            environment.update(TEMP=scratch, TMP=scratch)
            argv = [str(executable), "-B", "-X", "utf8", "-m",
                    "mapgis_mcp.native_verify", str(path), str(report), str(program)]
            exit_code = None
            try:
                exit_code = _run_child(argv, environment, workdir, timeout)
            except subprocess.TimeoutExpired:
                result["reason"] = "ERR_TIMEOUT"
            if report.is_file():
                child = json.loads(report.read_text(encoding="utf-8"))
                for key in ("lin_num", "reg_num", "dialogs", "slib_dir"):
                    result[key] = child.get(key, result[key])
            else:
                child = {}
            if result["dialogs"]:
                result.update(ok=False, reason="ERR_MODAL_DIALOG_BLOCKED")
            elif result["reason"] == "ERR_TIMEOUT":
                pass
            elif exit_code != 0:
                result.update(crashed=True, reason=f"ERR_CHILD_CRASH:{exit_code}")
            elif not child or not isinstance(child.get("ok"), bool):
                result["reason"] = "ERR_CHILD_RESULT"
            else:
                result.update(ok=child["ok"], reason=child.get("reason"))
        return result
    except (OSError, ValueError, RuntimeError, struct.error) as error:
        result.update(ok=False, reason=f"ERR_NATIVE_VERIFY:{error}")
        return result
    finally:
        result["duration_seconds"] = round(time.monotonic() - started, 6)


def _native_read(path: Path, program: Path, result: dict, publish) -> None:
    if struct.calcsize("P") != 4:
        raise RuntimeError("ERR_X86_NONX_REQUIRED")
    external = os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") == "1"
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.GetProcessDEPPolicy.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32),
                                         ctypes.POINTER(ctypes.c_int)]
    flags, permanent = ctypes.c_uint32(), ctypes.c_int()
    if not kernel.GetProcessDEPPolicy(kernel.GetCurrentProcess(), ctypes.byref(flags),
                                      ctypes.byref(permanent)) or flags.value & 1:
        raise RuntimeError("ERR_DEP_ENABLED_OR_UNKNOWN")

    def external_dogserver(*args, **kwargs):
        return dict(external=True, running=None, pid=None, started=False, checked=False)

    def skipped_probe(*args, **kwargs):
        return []

    original_dogserver = worker_runtime.ensure_dogserver
    original_probe = worker_runtime._dog_processes
    original_detector = worker_runtime.detect_modal_dialogs

    def own_dialogs(*args, **kwargs):
        return original_detector(os.getpid(), auto_dismiss=False)

    if external:
        worker_runtime.ensure_dogserver = external_dogserver
        worker_runtime._dog_processes = skipped_probe
        worker_runtime.detect_modal_dialogs = own_dialogs
    try:
        basroot, environment = worker_runtime._prepare_gis_env(program)
    finally:
        worker_runtime.ensure_dogserver = original_dogserver
        worker_runtime._dog_processes = original_probe
        worker_runtime.detect_modal_dialogs = original_detector
    result["slib_dir"] = environment["slib_dir"]
    publish()
    libraries = [basroot, ctypes.WinDLL(str(program / "BaseExt.dll")),
                 ctypes.WinDLL(str(program / "bas60.dll")),
                 ctypes.WinDLL(str(program / "vbW60Area.dll"))]
    bas60, area = libraries[2:]
    base = int(bas60._handle)
    kernel.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel.GetProcAddress.restype = ctypes.c_void_p
    kernel.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t,
                                    ctypes.c_uint32, ctypes.c_uint32]
    kernel.VirtualAlloc.restype = ctypes.c_void_p
    kernel.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
    kernel.VirtualFree.restype = ctypes.c_int
    workspace = ctypes.create_string_buffer(_OBJECT_SIZE)

    def resolve(symbol: str, *, optional: bool = False) -> int | None:
        name = ctypes.c_char_p(symbol.encode("ascii"))
        address = kernel.GetProcAddress(base, ctypes.cast(name, ctypes.c_void_p))
        if not address and not optional:
            raise RuntimeError(f"ERR_NATIVE_EXPORT:{symbol}")
        return address

    def call(address: int, restype, argtypes: list, values: tuple):
        count = len(argtypes)
        code = bytearray(b"\x8B\x4C\x24\x04")
        for unused in range(count):
            code.extend(b"\xFF\x74\x24" + bytes((4 + 4 * count,)))
        code.extend(b"\xB8" + struct.pack("<I", address) + b"\xFF\xD0")
        code.extend(b"\xC2" + struct.pack("<H", 4 * (count + 1)))
        thunk = kernel.VirtualAlloc(None, len(code), 0x3000, 0x40)
        if not thunk:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            ctypes.memmove(thunk, bytes(code), len(code))
            function = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(thunk)
            return function(ctypes.addressof(workspace), *values)
        finally:
            kernel.VirtualFree(thunk, 0, 0x8000)

    ctor = resolve("??0C60_WorkArea@@QAE@XZ")
    open_area = resolve("?_OpenArea@C60_WorkArea@@QAEFFFF@Z")
    load_file = resolve("?_LoadAFile@C60_WorkArea@@QAEFPAD000@Z")
    if (ctor - base, open_area - base, load_file - base) != (0x3850, 0x6510, 0x38E0):
        raise RuntimeError("ERR_NATIVE_ABI_MISMATCH")
    call(ctor, ctypes.c_void_p, [], ())
    if ctypes.c_uint32.from_buffer(workspace).value != base + 0x7B424:
        raise RuntimeError("ERR_WORKAREA_VTABLE")
    init = kernel.GetProcAddress(area._handle, 128)
    if not init:
        raise RuntimeError("ERR_NATIVE_EXPORT:bInitWorkArea")
    if ctypes.WINFUNCTYPE(ctypes.c_short, ctypes.c_short)(init)(0) <= 0:
        raise RuntimeError("ERR_INIT_WORKAREA")
    area_type = {".wl": 0, ".wt": 1, ".wp": 2}[path.suffix.lower()]
    opened = call(open_area, ctypes.c_short, [ctypes.c_short] * 3, (1, area_type, 0))
    if opened <= 0 or ctypes.c_uint16.from_buffer(workspace, 0x0E).value != 1:
        raise RuntimeError("ERR_OPEN_AREA")
    loaded = call(load_file, ctypes.c_short, [ctypes.c_char_p] * 4,
                  (str(path).encode("gb18030", errors="strict"), b"", b"", b""))
    if loaded <= 0:
        result["reason"] = f"ERR_LOAD_RETURNED:{loaded}"
        return
    suffix = path.suffix.lower()
    kind = {".wl": "Lin", ".wp": "Reg", ".wt": "Pnt"}[suffix]
    getter = resolve(f"?_Get{kind}Num@C60_WorkArea@@QAEFPAJ0@Z", optional=suffix == ".wt")
    if getter:
        count, total = ctypes.c_long(), ctypes.c_long()
        returned = call(getter, ctypes.c_short, [ctypes.POINTER(ctypes.c_long)] * 2,
                        (ctypes.byref(count), ctypes.byref(total)))
        if suffix != ".wt":
            result["lin_num" if suffix == ".wl" else "reg_num"] = count.value
        if returned <= 0:
            result["reason"] = f"ERR_COUNT_RETURNED:{returned}"
            return
        if count.value <= 0:
            result["reason"] = f"ERR_NO_{kind.upper()}_RECORDS"
            return
    result.update(ok=True, reason=None)


def _child_main(path: Path, report: Path, program: Path) -> None:
    os.environ["MAPGIS_DOGSERVER_EXTERNAL"] = "1"
    result = dict(ok=False, lin_num=None, reg_num=None, reason=None, dialogs=[], slib_dir=None)
    lock = threading.Lock()
    stop = threading.Event()
    detector = worker_runtime.detect_modal_dialogs

    def publish():
        with lock:
            _atomic_json(report, result)

    def check_dialogs():
        dialogs = detector(os.getpid(), auto_dismiss=False)
        if dialogs:
            with lock:
                result.update(ok=False, reason="ERR_MODAL_DIALOG_BLOCKED", dialogs=dialogs)
                _atomic_json(report, result)
            os._exit(0)

    def watch():
        try:
            while not stop.wait(0.05):
                check_dialogs()
        except Exception as error:
            with lock:
                result.update(ok=False, reason=f"ERR_DIALOG_WATCHDOG:{error}")
                _atomic_json(report, result)
            os._exit(0)

    watchdog = threading.Thread(target=watch, daemon=True)
    watchdog.start()
    try:
        _native_read(path, program, result, publish)
    except Exception as error:
        result.update(ok=False, reason=f"ERR_NATIVE_VERIFY:{error}")
    finally:
        stop.set()
        watchdog.join()
    check_dialogs()
    publish()
    os._exit(0)


if __name__ == "__main__":
    _child_main(*(Path(argument) for argument in sys.argv[1:]))
