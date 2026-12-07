from __future__ import annotations

import contextlib
import ctypes
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from functools import wraps
from pathlib import Path
from uuid import uuid4

from . import worker_runtime


_DOG_PROCESS_READER = worker_runtime._dog_processes


def _dog_snapshot():
    if (os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") == "1"
            and worker_runtime._dog_processes is _DOG_PROCESS_READER):
        return []
    return worker_runtime._dog_processes()


def _dog_authorized():
    return os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") == "1" or bool(_dog_snapshot())

_BAS60_SYMBOLS = (
    "?_LoadFile@C60_WorkArea@@QAEFXZ",
    "?_SaveFile@C60_WorkArea@@QAEFXZ",
    "??0C60_WorkArea@@QAE@XZ",
    "??1C60_WorkArea@@UAE@XZ",
    "?AttachArea@C60_WorkArea@@QAEFF@Z",
    "?DetachArea@C60_WorkArea@@QAEFXZ",
    "?_OpenArea@C60_WorkArea@@QAEFFFF@Z",
    "?_GetLinNum@C60_WorkArea@@QAEFPAJ0@Z",
    "?_GetRegNum@C60_WorkArea@@QAEFPAJ0@Z",
    "?_IsOpenArea@C60_WorkArea@@QAEFXZ",
    "?_GetAreaFileName@C60_WorkArea@@QAEPADXZ",
)
_EXPECTED_SLIB = r"D:\GIS\mapgis67\Slib"


@contextlib.contextmanager
def _managed_dogserver(root: Path | None = None):
    """Ensure DogServer67 is running for the probe, and kill ONLY the one we started."""
    if os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") == "1":
        yield {
            "before": [], "started": [], "after_start": [],
            "dogserver_after": [], "orphan_killed": [],
            "external": True,
        }
        return
    before = _dog_snapshot()
    dog = {"before": before, "started": [], "after_start": [],
           "dogserver_after": [], "orphan_killed": []}
    process = None
    failure = None
    try:
        if not before:
            root = worker_runtime._mapgis_root(root)
            flags = (getattr(subprocess, "DETACHED_PROCESS", 0)
                     | getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                process = subprocess.Popen(
                    [str(root / "DogServer67.exe")], cwd=str(root),
                    creationflags=flags, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError as exc:
                raise RuntimeError("ERR_DOGSERVER_START_FAILED") from exc
            dog["started"] = [process.pid]
            deadline = time.monotonic() + 10
            while True:
                current = _dog_snapshot()
                if process.pid in current:
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError("ERR_DOGSERVER_START_FAILED")
                time.sleep(0.1)
        dog["after_start"] = _dog_snapshot()
        yield dog
    except BaseException as exc:
        failure = exc
        exc.dogserver = dog
        raise
    finally:
        for pid in dog["started"]:
            completed = subprocess.run(
                ["taskkill", "/PID", str(pid), "/F"], capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            dog["cleanup_returncode"] = getattr(completed, "returncode", None)
            stderr = getattr(completed, "stderr", b"")
            dog["cleanup_error"] = stderr.decode("gb18030", errors="replace") if isinstance(stderr, bytes) else stderr
        if dog["started"]:
            time.sleep(2)
        remaining = _dog_snapshot()
        exitcode = process.poll() if process is not None else None
        dog["orphan_killed"] = [pid for pid in dog["started"]
                                if pid not in remaining and exitcode is not None]
        dog["dogserver_after"] = _dog_snapshot()
        if process is not None and (exitcode is None or set(dog["started"]) & set(dog["dogserver_after"])):
            dog["cleanup_failed"] = True
            if failure is None:
                error = RuntimeError("ERR_DOGSERVER_CLEANUP_FAILED")
                error.dogserver = dog
                raise error


def _dogserver_lifecycle(probe):
    @wraps(probe)
    def wrapped(*args, **kwargs):
        before = _dog_snapshot()
        result = None
        killed = []
        try:
            result = probe(*args, **kwargs)
            return result
        finally:
            after = _dog_snapshot()
            for pid in sorted(set(after) - set(before)):
                completed = subprocess.run(
                    ["taskkill", "/PID", str(pid), "/F"], capture_output=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if completed.returncode == 0:
                    killed.append(pid)
            after = _dog_snapshot()
            if isinstance(result, dict):
                if (os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") == "1"
                        and worker_runtime._dog_processes is _DOG_PROCESS_READER):
                    result["dogserver_external"] = True
                    result["dogserver_residual_verified"] = False
                result["dogserver_before"] = before
                result["dogserver_after"] = after
                result["orphan_killed"] = sorted(set(result.get("orphan_killed", [])) | set(killed))
    return wrapped


def _parse_named_exports(path: Path, wanted: set[str]) -> dict[str, int]:
    """Parse requested named exports from a PE image without loading it."""
    data = Path(path).read_bytes()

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
        section_count = u16(pe + 6)
        sections_offset = optional + u16(pe + 20)
        sections = [(u32(s + 12), max(u32(s + 8), u32(s + 16)), u32(s + 20))
                    for s in (sections_offset + i * 40 for i in range(section_count))]

        def offset_for(rva: int) -> int:
            for va, size, raw in sections:
                if va <= rva < va + size:
                    return raw + rva - va
            if rva < len(data):
                return rva
            raise ValueError(f"RVA outside file: {rva:#x}")

        def c_string(rva: int) -> str:
            start = offset_for(rva)
            end = data.find(b"\0", start)
            if end < 0:
                raise ValueError("unterminated export name")
            return data[start:end].decode("ascii")

        export = offset_for(export_rva)
        function_count, name_count = u32(export + 20), u32(export + 24)
        functions, names, ordinals = u32(export + 28), u32(export + 32), u32(export + 36)
        result: dict[str, int] = {}
        for i in range(name_count):
            name = c_string(u32(offset_for(names + i * 4)))
            if name in wanted:
                index = u16(offset_for(ordinals + i * 2))
                if index < function_count:
                    result[name] = u32(offset_for(functions + index * 4))
        return result
    except (IndexError, struct.error, ValueError, UnicodeDecodeError) as exc:
        raise RuntimeError(f"could not parse exports in {path}: {exc}") from exc


def resolve_bas60_exports(bas60_path: Path) -> dict[str, int]:
    return _parse_named_exports(bas60_path, set(_BAS60_SYMBOLS))


def _pe_file_identity(path: Path) -> tuple[str, int]:
    data = Path(path).read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError(f"invalid PE image: {path}")
    return hashlib.sha256(data).hexdigest(), struct.unpack_from("<I", data, pe + 8)[0]


def _ordinal_exports_file(path: Path) -> dict[int, int]:
    data = Path(path).read_bytes()
    u16 = lambda offset: struct.unpack_from("<H", data, offset)[0]
    u32 = lambda offset: struct.unpack_from("<I", data, offset)[0]
    pe = u32(0x3C)
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError(f"invalid PE image: {path}")
    optional = pe + 24
    magic = u16(optional)
    directories = optional + (96 if magic == 0x10B else 112 if magic == 0x20B else 0)
    if not directories:
        raise ValueError(f"unsupported PE optional header: {path}")
    export_rva = u32(directories)
    count = u16(pe + 6)
    section_table = optional + u16(pe + 20)
    sections = [(u32(s + 12), max(u32(s + 8), u32(s + 16)), u32(s + 20))
                for s in (section_table + i * 40 for i in range(count))]
    def offset_for(rva: int) -> int:
        for va, size, raw in sections:
            if va <= rva < va + size:
                return raw + rva - va
        if rva < len(data):
            return rva
        raise ValueError(f"RVA outside PE: {rva:#x}")
    export = offset_for(export_rva)
    ordinal_base, function_count = u32(export + 16), u32(export + 20)
    functions = u32(export + 28)
    return {ordinal_base + index: u32(offset_for(functions + index * 4))
            for index in range(function_count)
            if u32(offset_for(functions + index * 4))}


def compare_bas60_installs(path_a: Path, path_b: Path) -> dict:
    exports_a, exports_b = _ordinal_exports_file(path_a), _ordinal_exports_file(path_b)
    diffs = [{"ordinal": ordinal, "rva_a": exports_a.get(ordinal), "rva_b": exports_b.get(ordinal)}
             for ordinal in sorted(exports_a.keys() | exports_b.keys())
             if exports_a.get(ordinal) != exports_b.get(ordinal)]
    sha_a, timestamp_a = _pe_file_identity(path_a)
    sha_b, timestamp_b = _pe_file_identity(path_b)
    keys = (7, 12, 16, 35, 36)
    return {"count_a": len(exports_a), "count_b": len(exports_b),
            "same_count": len(exports_a.keys() & exports_b.keys()) - sum(
                exports_a[o] != exports_b[o] for o in exports_a.keys() & exports_b.keys()),
            "diff_count": len(diffs), "diffs": diffs[:50],
            "key_ordinals": {str(o): {"a": exports_a.get(o), "b": exports_b.get(o),
                                      "same": exports_a.get(o) == exports_b.get(o)} for o in keys},
            "sha256_a": sha_a, "sha256_b": sha_b,
            "timestamp_a": timestamp_a, "timestamp_b": timestamp_b}


@_dogserver_lifecycle
def probe_loaded_bas60(workdir: Path) -> dict:
    """Identify the bas60.dll genuinely mapped in a disposable 32-bit host."""
    repo_src = Path(__file__).resolve().parents[1]
    path_a = Path(r"D:\\GIS\\mapgis67\\program\\bas60.dll")
    path_b = Path(r"D:\\AI Playground\\GIS\\mapgis67\\program\\bas60.dll")
    sha_a, timestamp_a = _pe_file_identity(path_a)
    sha_b, timestamp_b = _pe_file_identity(path_b)
    code = r'''import ctypes, hashlib, json, os, struct, threading, time
from pathlib import Path
from mapgis_mcp import worker_runtime as w
stop=threading.Event(); dialogs=[]
def dismiss_loop():
    while not stop.is_set():
        dialogs.extend(w.detect_modal_dialogs(auto_dismiss=True)); time.sleep(0.1)
thread=threading.Thread(target=dismiss_loop,daemon=True); thread.start()
root=w._mapgis_root(); program=root/"Program"
basroot, env=w._prepare_gis_env(program)
dialogs.extend(env.get("dialogs_detected", []))
load_errors={}; loaded={}
for name in ("BaseExt.dll", "bas60.dll", "vbW60Area.dll"):
    dialogs.extend(w.detect_modal_dialogs(auto_dismiss=True))
    try: loaded[name]=ctypes.WinDLL(str(program/name))
    except OSError as exc: load_errors[name]=str(exc)
    dialogs.extend(w.detect_modal_dialogs(auto_dismiss=True))
dll=loaded.get("bas60.dll") or ctypes.WinDLL(str(program/"bas60.dll")); handle=dll._handle
k=ctypes.WinDLL("kernel32", use_last_error=True)
k.GetModuleFileNameW.argtypes=[ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_uint32]
k.GetModuleFileNameW.restype=ctypes.c_uint32
buf=ctypes.create_unicode_buffer(512)
if not k.GetModuleFileNameW(handle,buf,512): raise ctypes.WinError(ctypes.get_last_error())
module_path=buf.value; base=int(handle)
e_lfanew=ctypes.c_uint32.from_address(base+0x3c).value
u16=lambda off: ctypes.c_uint16.from_address(base+off).value
u32=lambda off: ctypes.c_uint32.from_address(base+off).value
if u32(e_lfanew)!=0x4550: raise RuntimeError("invalid loaded PE signature")
magic=u16(e_lfanew+24); dd=e_lfanew+24+(96 if magic==0x10b else 112)
export_rva=u32(dd); exp=base+export_rva
ordinal_base=u32(exp+16); function_count=u32(exp+20); funcs=u32(exp+28)
requested=(4,7,8,12,13,16,17,31,35,36,770,838)
rvas={str(o):u32(base+funcs+(o-ordinal_base)*4) for o in requested}
timestamp=u32(e_lfanew+8); image_base=u32(e_lfanew+24+28)
raw=Path(module_path).read_bytes(); sha=hashlib.sha256(raw).hexdigest()
stop.set(); thread.join(timeout=1)
print(json.dumps({"env_mapgis_home":os.environ.get("MAPGIS_HOME"),"program_dir":str(program),"module_path":module_path,"module_sha256":sha,"pe_timestamp_loaded":timestamp,"image_base":image_base,"ordinal_rvas":rvas,"rva_source":"loaded_module_memory","dialogs_detected":dialogs,"crashed_any":False,"dll_load_errors":load_errors,"loaded_dlls":list(loaded)},ensure_ascii=False))
'''
    exe, env = _child_env(repo_src)
    completed = subprocess.run([str(exe), "-c", code], capture_output=True, text=True,
                               encoding="mbcs", errors="replace", timeout=60,
                               env=env, cwd=str(Path(workdir).resolve()))
    if completed.returncode:
        root = worker_runtime._mapgis_root()
        return {"env_mapgis_home": os.environ.get("MAPGIS_HOME"),
                "program_dir": str(root / "Program"), "module_path": None,
                "module_sha256": None, "which_install": "unknown",
                "pe_timestamp_loaded": None, "pe_timestamp_A": timestamp_a,
                "pe_timestamp_B": timestamp_b, "image_base": None,
                "ordinal_rvas": {}, "rva_source": "unavailable_load_failed",
                "dialogs_detected": [], "crashed_any": False,
                "load_error": f"child_exit_{completed.returncode}: {(completed.stderr or completed.stdout)[-3000:]}"}
    result = json.loads(completed.stdout.splitlines()[-1])
    result.update({"pe_timestamp_A": timestamp_a, "pe_timestamp_B": timestamp_b,
                   "which_install": "A" if result["module_sha256"] == sha_a else
                                   "B" if result["module_sha256"] == sha_b else "unknown"})
    return result


def resolve_w60area_ordinals(vbw60area_path: Path, w60area_path: Path) -> dict:
    """Resolve exported wrappers through their CALL-to-JMP-IAT thunks and OFT."""
    expected = ("bInitWorkArea", "bGetAreaNumber", "bOpenArea", "bLoadFile",
                "bCloseArea", "bSaveFile", "bIsOpenArea", "bIsAreaEmpty")
    unresolved = lambda reason, rva=None: {
        "vbw_rva": f"0x{rva:X}" if rva is not None else None,
        "target_dll": None, "target_ordinal": None, "unresolved": True,
        "reason": reason,
    }
    try:
        data = Path(vbw60area_path).read_bytes()
        u16 = lambda off: struct.unpack_from("<H", data, off)[0]
        u32 = lambda off: struct.unpack_from("<I", data, off)[0]
        pe = u32(0x3C); optional = pe + 24
        if data[pe:pe + 4] != b"PE\0\0" or u16(optional) != 0x10B:
            raise ValueError("vbW60Area must be a valid PE32 image")
        image_base = u32(optional + 28); dd = optional + 96
        nsec = u16(pe + 6); section_table = optional + u16(pe + 20)
        sections = [(u32(s + 12), max(u32(s + 8), u32(s + 16)), u32(s + 20))
                    for s in (section_table + i * 40 for i in range(nsec))]
        def off(rva):
            for va, size, raw in sections:
                if va <= rva < va + size: return raw + rva - va
            if rva < len(data): return rva
            raise ValueError(f"RVA outside PE: {rva:#x}")
        def cstr(rva):
            start = off(rva); end = data.find(b"\0", start)
            if end < 0: raise ValueError("unterminated PE string")
            return data[start:end].decode("ascii")
        imports = {}
        pos = off(u32(dd + 8))
        while True:
            oft, timestamp, forwarder, name_rva, ft = struct.unpack_from("<IIIII", data, pos)
            if not (oft or timestamp or forwarder or name_rva or ft): break
            dll = cstr(name_rva).casefold(); lookup = oft or ft; index = 0
            while True:
                thunk = u32(off(lookup + index * 4))
                if not thunk: break
                ordinal = (thunk & 0xFFFF) if thunk & 0x80000000 else None
                slot_rva = ft + index * 4
                imports[image_base + slot_rva] = (dll, ordinal, slot_rva)
                index += 1
            pos += 20
        exports = _parse_named_exports(Path(vbw60area_path), set(expected))
        result = {}
        for symbol in expected:
            rva = exports.get(symbol)
            entry = unresolved("thunk_not_found", rva)
            if rva is None:
                result[symbol] = entry
                continue
            start = off(rva)
            # Export wrappers CALL a tiny FF 25 [absolute IAT VA] stub.
            call_targets = []
            for i in range(min(128, len(data) - start - 5)):
                if data[start + i] == 0xE8:
                    target = rva + i + 5 + struct.unpack_from("<i", data, start + i + 1)[0]
                    try:
                        target_off = off(target)
                    except ValueError:
                        continue
                    if data[target_off:target_off + 2] == b"\xff\x25":
                        call_targets.append(u32(target_off + 2))
                        break
            slots = [slot for slot in call_targets if slot in imports]
            if len(slots) == 1:
                dll, ordinal, slot_rva = imports[slots[0]]
                entry = {"vbw_rva": f"0x{rva:X}", "iat_slot": f"0x{slots[0]:08X}",
                         "target_dll": dll, "target_ordinal": ordinal,
                         "unresolved": False, "reason": None}
            elif call_targets and not slots:
                entry = unresolved("iat_slot_not_in_any_import_section", rva)
            elif not call_targets:
                entry = unresolved("call_target_not_jmp_iat", rva)
            else:
                entry = unresolved("ambiguous_iat_thunks", rva)
            result[symbol] = entry
        Path(w60area_path).read_bytes()
        return result
    except Exception as exc:
        return {symbol: unresolved(f"{type(exc).__name__}: {exc}") for symbol in expected}


def resolve_vb_thunk_targets(vbw60area_path: Path, bas60_path: Path, iat_addresses: dict[str, int]) -> dict:
    """Resolve vbW60Area IAT slots, preserving the descriptor DLL ownership."""
    def parse(path: Path):
        data = Path(path).read_bytes()
        u16 = lambda off: struct.unpack_from("<H", data, off)[0]
        u32 = lambda off: struct.unpack_from("<I", data, off)[0]
        pe = u32(0x3C)
        if data[pe:pe + 4] != b"PE\0\0":
            raise ValueError(f"invalid PE image: {path}")
        optional = pe + 24
        magic = u16(optional)
        if magic not in (0x10B, 0x20B):
            raise ValueError(f"unsupported PE optional header: {path}")
        image_base = struct.unpack_from("<Q" if magic == 0x20B else "<I", data,
                                        optional + (24 if magic == 0x20B else 28))[0]
        dd = optional + (112 if magic == 0x20B else 96)
        section_count = u16(pe + 6)
        section_table = optional + u16(pe + 20)
        sections = [(u32(s + 12), max(u32(s + 8), u32(s + 16)), u32(s + 20))
                    for s in (section_table + i * 40 for i in range(section_count))]
        def offset(rva):
            for va, size, raw in sections:
                if va <= rva < va + size:
                    return raw + rva - va
            if rva < len(data): return rva
            raise ValueError(f"RVA outside PE image: {rva:#x}")
        def cstr(rva):
            start = offset(rva); end = data.find(b"\0", start)
            if end < 0: raise ValueError("unterminated PE string")
            return data[start:end].decode("ascii")
        return data, u16, u32, image_base, dd, offset, cstr

    vdata, vu16, vu32, vbase, vdd, voff, vcstr = parse(vbw60area_path)
    import_rva = vu32(vdd + 8)
    imports, pos = [], voff(import_rva)
    while True:
        oft, timestamp, forwarder, name_rva, ft = struct.unpack_from("<IIIII", vdata, pos)
        if not (oft or timestamp or forwarder or name_rva or ft): break
        dll = vcstr(name_rva)
        thunk_rva = oft or ft
        index = 0
        while True:
            thunk = vu32(voff(thunk_rva + index * 4))
            if not thunk: break
            if thunk & 0x80000000:
                kind, value = "ordinal", thunk & 0xFFFF
            else:
                kind, value = "name", vcstr(thunk + 2)
            imports.append((vbase + ft + index * 4, dll, index, kind, value))
            index += 1
        pos += 20
    slots = {slot: (dll, index, kind, value) for slot, dll, index, kind, value in imports}
    bdata, bu16, bu32, _, bdd, boff, bcstr = parse(bas60_path)
    export_rva = bu32(bdd)
    if not export_rva: raise ValueError(f"missing export table: {bas60_path}")
    exp = boff(export_rva)
    ordinal_base, function_count, name_count = bu32(exp + 16), bu32(exp + 20), bu32(exp + 24)
    funcs_rva, names_rva, ords_rva = bu32(exp + 28), bu32(exp + 32), bu32(exp + 36)
    exports_by_name, exports_by_ordinal = {}, {}
    for i in range(function_count):
        exports_by_ordinal[ordinal_base + i] = bu32(boff(funcs_rva + i * 4))
    for i in range(name_count):
        name = bcstr(bu32(boff(names_rva + i * 4)))
        ordinal = ordinal_base + bu16(boff(ords_rva + i * 2))
        exports_by_name[name] = exports_by_ordinal[ordinal]
    result = {}
    for symbol, address in iat_addresses.items():
        item = {"iat": f"0x{int(address):08X}"}
        found = slots.get(int(address))
        if found is None:
            item.update(dll=None, target_dll=None, index=None, kind="unresolved", value=None,
                        unresolved=True)
            result[symbol] = item
            continue
        dll, index, kind, value = found
        item.update(dll=dll, target_dll=dll.lower(), index=index, kind=kind, value=value,
                    iat_slot=f"0x{int(address):08X}", unresolved=False)
        if kind == "ordinal":
            item["target_ordinal"] = value
        if dll.casefold() == "bas60.dll":
            if kind == "name":
                rva = exports_by_name.get(value)
            else:
                rva = exports_by_ordinal.get(value)
            if rva is None:
                item.update(unresolved=True, bas60_rva=None)
            else:
                item["bas60_rva"] = f"0x{rva:X}"
        result[symbol] = item
    return result


_VBW60AREA_SYMBOLS = {
    "bOpenArea", "bCloseArea", "bLoadFile", "bSaveFile", "bSaveFileAs",
    "bRegAskLinToArea", "bRegAskToArea", "bIsOpenArea", "bIsAreaEmpty",
    "bGetAreaNumber", "bGetFirstAreaNo", "bGetNextAreaNo",
}

_BASROOT_SYMBOLS = {
    "rt_SetShowErrorFlag", "rt_GetShowErrorFlag", "rt_SetNetdogServerName",
    "rt_SaveNetdogServerName",
}


def resolve_basroot_exports(dll_path: Path) -> dict[str, int]:
    """Resolve the requested named basroot exports without loading the DLL."""
    exports = _parse_named_exports(Path(dll_path), _BASROOT_SYMBOLS)
    return exports


def resolve_vbw60area_exports(dll_path: Path) -> dict[str, int]:
    """Resolve workspace, observation, and exploratory regask exports."""
    return _parse_named_exports(Path(dll_path), _VBW60AREA_SYMBOLS)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@_dogserver_lifecycle
def probe_workarea_on_copy(source: Path, workdir: Path) -> dict:
    source, workdir = Path(source), Path(workdir)
    source_resolved, workdir_resolved = source.resolve(), workdir.resolve()
    try:
        source_resolved.relative_to(workdir_resolved)
    except ValueError as exc:
        raise ValueError("source must be located beneath workdir") from exc

    original_hash = _sha256(source_resolved)
    copy_dir = Path(tempfile.mkdtemp(prefix="p1-workarea-", dir=workdir_resolved))
    copy_path = copy_dir / source_resolved.name
    shutil.copy2(source_resolved, copy_path)
    copy_hash = _sha256(copy_path)
    if copy_hash != original_hash:
        raise RuntimeError("source copy SHA-256 mismatch")

    try:
        repo_src = Path(__file__).resolve().parents[1]
        python_exe = Path(sys.executable)
        if (python_exe.parent.name.lower() == "scripts"
                and any(part.lower() == "venv-x86" for part in python_exe.parts)):
            x86_python = python_exe
        else:
            candidate = (Path(os.environ.get("LOCALAPPDATA", "")) / "mapgis67-mcp"
                         / "venv-x86" / "Scripts" / "python.exe")
            x86_python = candidate if candidate.exists() else python_exe
        try:
            from . import worker_host
            child_exe, env = worker_host.prepare_nonx_x86_python(x86_python)
        except Exception:
            child_exe, env = python_exe, os.environ.copy()
        env = dict(env)
        existing_pythonpath = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(repo_src) + (os.pathsep + existing_pythonpath if existing_pythonpath else "")

        code = (
            "import sys, json, struct; "
            f"sys.path.insert(0, {str(repo_src)!r}); "
            "from mapgis_mcp.worker_runtime import probe_mapgis_dlls; "
            "r = probe_mapgis_dlls(ensure_dog=True); "
            "print(json.dumps({'bits': struct.calcsize('P') * 8, "
            "'rt_loadenv_patch': r['rt_loadenv_patch'], 'slib_dir': r['slib_dir'], "
            "'slib_dir_after_dll_load': r['slib_dir_after_dll_load'], "
            "'dialogs_detected': r['dialogs_detected'], 'mapgis_program_dir': r['mapgis_program_dir'], "
            "'dogserver': r.get('dogserver')}, ensure_ascii=False))"
        )
        completed = subprocess.run([str(child_exe), "-c", code], capture_output=True,
                                   text=True, timeout=120, env=env)
        if completed.returncode:
            detail = completed.stderr or completed.stdout or ""
            raise RuntimeError(f"MapGIS DLL probe child failed (rc={completed.returncode}): {detail}")
        lines = completed.stdout.splitlines()
        if not lines:
            raise RuntimeError("MapGIS DLL probe child returned no JSON")
        native = json.loads(lines[-1])
        root = Path(native["mapgis_program_dir"]).parent
        bas60_path = root / "Program" / "bas60.dll"
        exports = resolve_bas60_exports(bas60_path)
        return {
            "bits": native["bits"],
            "source": str(source),
            "copy": str(copy_path),
            "source_sha256": original_hash,
            "copy_sha256": copy_hash,
            "sha256_unchanged": True,
            "dogserver_pid": (native.get("dogserver") or {}).get("pid"),
            "slib_dir": native["slib_dir"],
            "slib_dir_after_dll_load": native["slib_dir_after_dll_load"],
            "rt_loadenv_patch": native["rt_loadenv_patch"],
            "bas60_exports": exports,
            "workarea_this_unresolved": True,
            "workarea_this_unresolved_reason": "Object layout is unknown and the constructor requires a this buffer of unknown sizeof; no C60_WorkArea object or member function is invoked.",
            "dialogs_detected": native["dialogs_detected"],
        }
    finally:
        source_after = _sha256(source_resolved)
        copy_after = _sha256(copy_path)
        if source_after != original_hash or copy_after != original_hash:
            raise RuntimeError("source/copy SHA-256 changed during read-only probe")
        shutil.rmtree(copy_dir, ignore_errors=True)


_OBJECT_SIZE = 0x4000


_WORKAREA_CAPI_SYMBOLS = {
    "ctor": "??0C60_WorkArea@@QAE@XZ",
    "dtor": "??1C60_WorkArea@@UAE@XZ",
    "openarea": "?_OpenArea@C60_WorkArea@@QAEFFFF@Z",
    "loadafile": "?_LoadAFile@C60_WorkArea@@QAEFPAD000@Z",
    "saveafile": "?_SaveAFile@C60_WorkArea@@QAEFPAD000@Z",
    "getlinum": "?_GetLinNum@C60_WorkArea@@QAEFPAJ0@Z",
    "getregnum": "?_GetRegNum@C60_WorkArea@@QAEFPAJ0@Z",
    "isopenarea": "?_IsOpenArea@C60_WorkArea@@QAEFXZ",
}


def _workarea_capi_child(report_path: str, source_path: str, copy_path: str, workdir: str) -> None:
    """Invoke the directly exported C60_WorkArea ABI only in a disposable x86 process."""
    result = {"status": "failed", "source_sha256": _sha256(Path(source_path)),
              "copy_sha256": _sha256(Path(copy_path)), "sha256_unchanged": False,
              "bas60_base": None, "procs": {}, "ctor_ok": False,
              "vtable_ptr": 0, "vtable_expected": 0, "this_plus_4": 0,
              "this_plus_6": 0, "this_plus_e": 0, "openarea_attempts": [],
              "loadafile": {"ret": None, "path": str(copy_path)},
              "saveafile": None, "lin_num": None, "lin_total": None,
              "is_open": None, "dialogs_detected": [], "crashed": False,
              "error": None, "slib_dir": ""}
    allocations = []
    constructed = False
    try:
        if struct.calcsize("P") != 4:
            raise RuntimeError("requires 32-bit process")
        program = worker_runtime._mapgis_root() / "Program"
        basroot, env = worker_runtime._prepare_gis_env(program)
        result["slib_dir"] = env["slib_dir"]
        if result["slib_dir"] != _EXPECTED_SLIB:
            raise RuntimeError(f"unexpected Slib: {result['slib_dir']}")
        baseext = ctypes.WinDLL(str(program / "BaseExt.dll"))
        bas60 = ctypes.WinDLL(str(program / "bas60.dll"))
        base = int(bas60._handle)
        result["bas60_base"] = f"0x{base:08X}"
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        kernel.GetProcAddress.restype = ctypes.c_void_p
        for key, symbol in _WORKAREA_CAPI_SYMBOLS.items():
            addr = int(kernel.GetProcAddress(ctypes.c_void_p(base), symbol.encode("ascii")) or 0)
            if not addr:
                raise OSError(f"GetProcAddress failed for {symbol}")
            result["procs"][key] = {"addr": addr, "offset": addr - base}
        buf = ctypes.create_string_buffer(_OBJECT_SIZE)
        this_ptr = ctypes.cast(buf, ctypes.c_void_p)

        def call_thiscall(addr: int, restype, argtypes: list, args: tuple):
            # Build only the ABI bridge: ECX=this, stack arguments copied in reverse;
            # target __thiscall callee removes its own argument bytes.
            n = len(argtypes)
            code = bytearray(b"\x8B\x4C\x24\x04")
            for _ in range(n):
                code.extend(b"\xFF\x74\x24" + bytes((4 + 4 * n,)))
            code.extend(b"\xB8" + struct.pack("<I", addr) + b"\xFF\xD0")
            code.extend(b"\xC2\x04\x00")
            kernel.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
            kernel.VirtualAlloc.restype = ctypes.c_void_p
            kernel.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
            kernel.VirtualFree.restype = ctypes.c_int
            ptr = kernel.VirtualAlloc(None, 0x1000, 0x3000, 0x40)
            if not ptr:
                raise ctypes.WinError(ctypes.get_last_error())
            allocations.append(ptr)
            try:
                ctypes.memmove(ptr, bytes(code), len(code))
                thunk_type = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
                return thunk_type(ptr)(this_ptr, *args)
            finally:
                if not kernel.VirtualFree(ptr, 0, 0x8000):
                    raise ctypes.WinError(ctypes.get_last_error())
                allocations.remove(ptr)

        def read16(offset: int) -> int:
            return ctypes.c_uint16.from_address(ctypes.addressof(buf) + offset).value

        call_thiscall(result["procs"]["ctor"]["addr"], ctypes.c_void_p, [], ())
        constructed = True
        result["vtable_ptr"] = ctypes.c_uint32.from_address(ctypes.addressof(buf)).value
        result["vtable_expected"] = base + 0x7B424
        result["this_plus_4"] = read16(4)
        result["this_plus_6"] = read16(6)
        result["this_plus_e"] = read16(0x0E)
        result["ctor_ok"] = (result["vtable_ptr"] == result["vtable_expected"]
                              and result["this_plus_4"] == 0x4460
                              and result["this_plus_6"] == 0x4460
                              and result["this_plus_e"] == 0)
        if not result["ctor_ok"]:
            raise RuntimeError("C60_WorkArea constructor layout validation failed")

        for params in ((0, 0, 0), (1, 0, 0), (0, 1, 0)):
            try:
                ret = int(call_thiscall(result["procs"]["openarea"]["addr"], ctypes.c_short,
                                        [ctypes.c_short] * 3, params))
            except Exception as exc:
                result["openarea_attempts"].append(
                    {"args": list(params), "ret": None, "ai_after": read16(0x0E),
                     "raised": f"{type(exc).__name__}: {exc}"})
                result["crashed"] = True
                result["error"] = f"OpenArea: {type(exc).__name__}: {exc}"
                break
            result["openarea_attempts"].append(
                {"args": list(params), "ret": ret, "ai_after": read16(0x0E)})
            if ret != 0 and read16(0x0E) != 0:
                break
        if result["crashed"]:
            return
        path_buffer = ctypes.create_string_buffer(str(Path(copy_path).resolve()).encode("mbcs"))
        empty_buffers = [ctypes.create_string_buffer(b"") for _ in range(3)]
        load_ret = int(call_thiscall(result["procs"]["loadafile"]["addr"], ctypes.c_short,
                                     [ctypes.c_char_p] * 4,
                                     (ctypes.cast(path_buffer, ctypes.c_char_p),
                                      *(ctypes.cast(item, ctypes.c_char_p) for item in empty_buffers))))
        result["loadafile"] = {"ret": load_ret, "path": str(Path(copy_path).resolve())}
        num, total = ctypes.c_long(0), ctypes.c_long(0)
        call_thiscall(result["procs"]["getlinum"]["addr"], ctypes.c_short,
                      [ctypes.POINTER(ctypes.c_long)] * 2, (ctypes.byref(num), ctypes.byref(total)))
        result["lin_num"], result["lin_total"] = num.value, total.value
        result["is_open"] = int(call_thiscall(result["procs"]["isopenarea"]["addr"], ctypes.c_short, [], ()))
        if load_ret != 0:
            stage = Path(workdir) / f".staging_{uuid4().hex}.wp"
            save_buffer = ctypes.create_string_buffer(str(stage).encode("mbcs"))
            save_empty = [ctypes.create_string_buffer(b"") for _ in range(3)]
            save_ret = int(call_thiscall(result["procs"]["saveafile"]["addr"], ctypes.c_short,
                                          [ctypes.c_char_p] * 4,
                                          (ctypes.cast(save_buffer, ctypes.c_char_p),
                                           *(ctypes.cast(item, ctypes.c_char_p) for item in save_empty))))
            result["saveafile"] = {"ret": save_ret, "path": str(stage),
                                   "generated": stage.is_file() and stage.stat().st_size > 0,
                                   "size": stage.stat().st_size if stage.is_file() else 0}
        result["status"] = "loaded" if load_ret != 0 and num.value > 0 else "failed"
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["crashed"] = isinstance(exc, OSError)
    finally:
        for ptr in list(allocations):
            try:
                kernel.VirtualFree(ptr, 0, 0x8000)
            except Exception:
                pass
        if constructed:
            try:
                call_thiscall(result["procs"]["dtor"]["addr"], ctypes.c_void_p, [], ())
            except Exception as exc:
                result["error"] = result["error"] or f"destructor: {type(exc).__name__}: {exc}"
        result["dialogs_detected"] = worker_runtime.detect_modal_dialogs(auto_dismiss=True)
        result["source_sha256"] = _sha256(Path(source_path))
        result["copy_sha256"] = _sha256(Path(copy_path))
        result["sha256_unchanged"] = (result["source_sha256"] == result["copy_sha256"])
        Path(report_path).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")


@_dogserver_lifecycle
def probe_workarea_capi(workdir: Path, source: Path) -> dict:
    workdir, source = Path(workdir).resolve(), Path(source).resolve()
    source.relative_to(workdir)
    source_hash = _sha256(source)
    copy_dir = Path(tempfile.mkdtemp(prefix="p1-capi-", dir=workdir))
    copy_path = copy_dir / source.name
    report = copy_dir / "result.json"
    shutil.copy2(source, copy_path)
    try:
        exe, env = _child_env(Path(__file__).resolve().parents[1])
        code = ("from mapgis_mcp.p1_region_build import _workarea_capi_child; "
                f"_workarea_capi_child({str(report)!r}, {str(source)!r}, "
                f"{str(copy_path)!r}, {str(workdir)!r})")
        done = subprocess.run([str(exe), "-X", "utf8", "-c", code], cwd=str(workdir),
                              env=env, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=120)
        if report.is_file():
            result = json.loads(report.read_text(encoding="utf-8"))
        else:
            result = {"status": "failed", "source_sha256": source_hash,
                      "copy_sha256": _sha256(copy_path), "sha256_unchanged": False,
                      "procs": {}, "ctor_ok": False, "openarea_attempts": [],
                      "loadafile": {"ret": None, "path": str(copy_path)},
                      "dialogs_detected": [], "crashed": True,
                      "error": f"child_exit_{done.returncode}: {(done.stderr or done.stdout)[-2000:]}"}
        result["sha256_unchanged"] = (result.get("source_sha256") == source_hash
                                      == _sha256(source) == _sha256(copy_path))
        return result
    finally:
        shutil.rmtree(copy_dir, ignore_errors=True)


@_dogserver_lifecycle
def probe_area_qi_iworkarea(workdir: Path) -> dict:
    """Supplement the existing Area coclass probe with the IWorkArea IID observation."""
    result = probe_area_coclasses(workdir)
    candidates = result.get("creatable", [])
    qi = [{"coclass": item.get("coclass"), "hr_qi_iworkarea": item.get("hr_qi_iworkarea")}
          for item in result.get("results", []) if item.get("ptr_ok")]
    return {"iid_iworkarea": "11257910-7e9c-4b29-8d35-4e2613c732c9",
            "creatable": candidates, "qi_results": qi,
            "attempted": bool(qi),
            "reason": None if qi else "no Area coclass could be created"}


def build_regions_native(source: Path, target: Path, *, workdir: Path) -> dict:
    from .region_engine import build_regions

    source, target = Path(source), Path(target)
    before = _sha256(source)
    result = build_regions(source, target, engine="native", workdir=workdir)
    after = _sha256(source)
    if before != after:
        raise RuntimeError("source SHA-256 changed during native build")
    staging = sorted(str(path) for path in target.parent.iterdir()
                     if path.name.lower().endswith((".tmp", ".tmp.wp", ".stage")))
    return dict(result, reason=result.get("error_code") or result.get("reason"),
                source=str(source), target=str(target), source_sha256_before=before,
                source_sha256_after=after, target_exists=target.exists(),
                staging_residue=staging, dialogs_detected=result.get("dialogs_detected", []))


def probe_native_abi(source: Path, target: Path, *, workdir: Path) -> dict:
    source, target = Path(source), Path(target)
    probe = probe_workarea_on_copy(source, workdir)
    required = (
        "?_LoadFile@C60_WorkArea@@QAEFXZ",
        "?_SaveFile@C60_WorkArea@@QAEFXZ",
        "??0C60_WorkArea@@QAE@XZ",
        "?_OpenArea@C60_WorkArea@@QAEFFFF@Z",
        "?_GetRegNum@C60_WorkArea@@QAEFPAJ0@Z",
    )
    missing = [name for name in required if name not in probe["bas60_exports"]]
    before = _sha256(source)
    reason = "missing_exports:" + ",".join(missing) if missing else "workarea_this_unresolved"
    after = _sha256(source)
    staging = sorted(str(path) for pattern in ("*.tmp", "*.stage", ".*.tmp", ".*.stage")
                     for path in target.parent.glob(pattern))
    if before != after:
        raise RuntimeError("source SHA-256 changed during native build probe")
    return {
        "status": "unsupported",
        "reason": reason,
        "source": str(source),
        "target": str(target),
        "source_sha256_before": before,
        "source_sha256_after": after,
        "target_exists": target.exists(),
        "staging_residue": staging,
        "dialogs_detected": probe["dialogs_detected"],
        "probe": probe,
    }


@_dogserver_lifecycle
def verify_rt_loadenv_patch_repeatable(rounds: int = 3) -> dict:
    if rounds < 1:
        raise ValueError("rounds must be positive")
    src = Path(__file__).resolve().parents[1]
    python_exe = Path(sys.executable)
    if (python_exe.parent.name.lower() == "scripts"
            and any(part.lower() == "venv-x86" for part in python_exe.parts)):
        x86_python = python_exe
    else:
        candidate = (Path(os.environ.get("LOCALAPPDATA", "")) / "mapgis67-mcp"
                     / "venv-x86" / "Scripts" / "python.exe")
        x86_python = candidate if candidate.exists() else python_exe
    try:
        from . import worker_host
        nonx_exe, env = worker_host.prepare_nonx_x86_python(x86_python)
    except Exception:
        nonx_exe, env = python_exe, os.environ.copy()
    env = dict(env)
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(src) + (os.pathsep + existing_pythonpath if existing_pythonpath else "")
    code = (
        "import sys, json, os; "
        f"sys.path.insert(0, {str(src)!r}); "
        "from mapgis_mcp.worker_runtime import probe_mapgis_dlls; "
        "r = probe_mapgis_dlls(); "
        "print(json.dumps({'patched': r['rt_loadenv_patch']['patched'], "
        "'rva': r['rt_loadenv_patch']['rva'], 'slib': r['slib_dir'], "
        "'slib_after': r['slib_dir_after_dll_load'], 'dialogs': r['dialogs_detected'], "
        "'pid': os.getpid()}, ensure_ascii=False))"
    )
    results = []
    for _ in range(rounds):
        completed = subprocess.run([str(nonx_exe), "-c", code], capture_output=True,
                                   text=True, timeout=120, env=env)
        if completed.returncode:
            detail = (completed.stderr or completed.stdout or "").strip()
            raise RuntimeError(f"rt_LoadEnv verification child failed (rc={completed.returncode}): {detail}")
        lines = completed.stdout.splitlines()
        if not lines:
            raise RuntimeError("rt_LoadEnv verification child returned no JSON")
        results.append(json.loads(lines[-1]))
    return {
        "rounds": rounds,
        "results": results,
        "all_patched": all(item.get("patched") is True and item.get("rva") == 44608 for item in results),
        "all_slib_ok": all(item.get("slib") == _EXPECTED_SLIB and item.get("slib_after") == _EXPECTED_SLIB for item in results),
        "pids": [int(item["pid"]) for item in results],
    }


def _disk_case_matches(path: Path) -> bool:
    """Compare each existing path component against its on-disk spelling."""
    path = Path(path).resolve()
    current = Path(path.anchor)
    for part in path.parts[1:]:
        try:
            names = os.listdir(current)
        except OSError:
            return False
        actual = next((name for name in names if name.casefold() == part.casefold()), None)
        if actual != part:
            return False
        current = current / actual
    return True


def _read_mconfig_segments(program: Path) -> dict[str, str]:
    raw = (Path(program) / "MCONFIG.GIS").read_bytes()
    payload = raw[8:8 + 5 * 128]
    if len(payload) != 5 * 128:
        raise ValueError("MCONFIG.GIS must contain five 128-byte paths after its 8-byte header")
    names = ("clib", "sys", "cur", "temp", "slib")
    return {name: payload[index * 128:(index + 1) * 128].split(b"\0", 1)[0].decode("gb18030")
            for index, name in enumerate(names)}


@_dogserver_lifecycle
def probe_gis_env_paths(workdir: Path) -> dict:
    """Read-only diagnostic of injected, resolved, runtime, and MCONFIG paths."""
    root = worker_runtime._mapgis_root()
    program = root / "Program"
    injected = {
        "clib": root / "Clib",
        "sys": program,
        "cur": Path.cwd(),
        "temp": Path(os.getenv("TEMP") or os.getenv("TMP") or "."),
        "slib": root / "Slib",
    }
    mconfig = _read_mconfig_segments(program)
    segments = {}
    for name, path in injected.items():
        resolved = str(path.resolve())
        segments[name] = {
            "injected_str": str(path), "resolved_str": resolved,
            "exists_is_dir": path.is_dir(), "exists_resolved": Path(resolved).is_dir(),
            "case_matches_disk": _disk_case_matches(path), "runtime_str": None,
            "mconfig_str": mconfig[name],
        }

    # Snapshot first; this diagnostic must never start DogServer.
    dog_pre = _dog_snapshot()
    dog_post = list(dog_pre)
    orphan_killed: list[int] = []
    runtime_ok = False
    runtime_skip_reason = None
    dialogs_detected: list = []
    crashed_any = False
    if not dog_pre and os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") != "1":
        runtime_skip_reason = "ERR_SDK_DONGLE_NOT_RUNNING"
    else:
        code = r'''import ctypes,json,sys
from pathlib import Path
from mapgis_mcp import worker_runtime as w
program=Path(sys.argv[1])
basroot,meta=w._prepare_gis_env(program)
ptr=int(basroot.rt_GetEnv())
names=("clib","sys","cur","temp","slib")
values={name:ctypes.string_at(ptr+i*128,128).split(bytes([0]),1)[0].decode("mbcs") for i,name in enumerate(names)}
print(json.dumps({"values":values,"dialogs_detected":w.detect_modal_dialogs(auto_dismiss=True)}))'''
        try:
            exe, env = _child_env(Path(__file__).resolve().parents[1])
            completed = subprocess.run([str(exe), "-X", "utf8", "-c", code, str(program)],
                                       capture_output=True, text=True, encoding="mbcs",
                                       errors="replace", timeout=60, env=env,
                                       cwd=str(Path.cwd()))
            if completed.returncode:
                crashed_any = True
                runtime_skip_reason = f"child_exit_{completed.returncode}: {(completed.stderr or completed.stdout)[-1500:]}"
            else:
                result = json.loads(completed.stdout.splitlines()[-1])
                runtime_ok = True
                dialogs_detected = result.get("dialogs_detected", [])
                for name, value in result["values"].items():
                    segments[name]["runtime_str"] = value
        except Exception as exc:
            crashed_any = True
            runtime_skip_reason = f"{type(exc).__name__}: {exc}"
        finally:
            dog_post = _dog_snapshot()
            new_pids = sorted(set(dog_post) - set(dog_pre))
            for pid in new_pids:
                subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True,
                               text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                orphan_killed.append(pid)
            if new_pids:
                dog_post = _dog_snapshot()

    cur_candidate = root / "sample" / "综合作业"
    return {
        "root": str(root), "program": str(program),
        "dogserver_pre_pids": dog_pre, "dogserver_post_pids": dog_post,
        "orphan_killed": orphan_killed, "segments": segments,
        "cur_deviation": {
            "mconfig_cur": mconfig["cur"], "injected_cur": str(injected["cur"]),
            "same": Path(mconfig["cur"]).resolve() == injected["cur"].resolve(),
            "expected_cur_candidate": str(cur_candidate) if cur_candidate.is_dir() else None,
            "expected_cur_exists": cur_candidate.is_dir(),
        },
        "runtime_ok": runtime_ok, "runtime_skip_reason": runtime_skip_reason,
        "dialogs_detected": dialogs_detected, "crashed_any": crashed_any,
    }


def _nonx_python() -> tuple[Path, dict[str, str]]:
    candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "mapgis67-mcp" / "venv-x86" / "Scripts" / "python.exe"
    if Path(sys.executable).parent.name.lower() == "scripts" and any(p.lower() == "venv-x86" for p in Path(sys.executable).parts):
        candidate = Path(sys.executable)
    from . import worker_host
    return worker_host.prepare_nonx_x86_python(candidate)


def _dismiss_all_owned_dialogs() -> list[dict]:
    """Dismiss every #32770 belonging to this process tree; return what was found."""
    return worker_runtime.detect_modal_dialogs(auto_dismiss=True)


def _child_env(repo_src: Path) -> tuple[Path, dict[str, str]]:
    exe, env = _nonx_python()
    env = dict(env)
    env["PYTHONPATH"] = str(repo_src) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return exe, env


@_dogserver_lifecycle
def probe_vbw60area_signature(workdir: Path) -> dict:
    workdir = Path(workdir).resolve()
    repo_src = Path(__file__).resolve().parents[1]
    root = Path(os.environ.get("MAPGIS_HOME", r"D:\\GIS\\mapgis67"))
    dll = root / "Program" / "vbW60Area.dll"
    exports = resolve_vbw60area_exports(dll)
    expected = {"bOpenArea": 0x3270, "bCloseArea": 0x3530, "bLoadFile": 0x3560, "bSaveFile": 0x35E0, "bSaveFileAs": 0x3600}
    if any(exports.get(name) != rva for name, rva in expected.items()):
        raise RuntimeError(f"vbW60Area export RVA mismatch: {exports!r}")
    attempts, dialogs_all, crashed_all = [], [], False
    probes = (("bOpenArea", ["None", "None"], "None, None", "[ctypes.c_void_p, ctypes.c_void_p]"),
              ("bLoadFile", ["None"], "None", "[ctypes.c_void_p]"),
              ("bCloseArea", ["0"], "0", "[ctypes.c_int]"))
    for symbol, display_args, expression, argtypes in probes:
        code = f'''import sys,json,ctypes
from pathlib import Path
from mapgis_mcp.worker_runtime import _prepare_gis_env,detect_modal_dialogs
root=Path({str(root)!r}); program=root/"Program"
_prepare_gis_env(program)
ctypes.WinDLL(str(program/"BaseExt.dll")); ctypes.WinDLL(str(program/"bas60.dll")); dll=ctypes.WinDLL(str(program/"vbW60Area.dll"))
f=getattr(dll,{symbol!r}); f.argtypes={argtypes}; f.restype=ctypes.c_int
before=detect_modal_dialogs(auto_dismiss=True)
ret=f({expression})
after=detect_modal_dialogs(auto_dismiss=True)
print(json.dumps({{"ret":int(ret),"dialogs":before+after}}))
'''
        item = {"symbol": symbol, "args": display_args, "ret": None, "raised": None, "dialogs": []}
        try:
            exe, env = _child_env(repo_src)
            done = subprocess.run([str(exe), "-c", code], capture_output=True, text=True, encoding="mbcs", errors="replace", timeout=30, env=env, cwd=str(workdir))
            if done.returncode:
                item["raised"] = f"child_exit_{done.returncode}: {(done.stderr or done.stdout).strip()[-1500:]}"
                crashed_all = True
            elif done.stdout.strip():
                value = json.loads(done.stdout.splitlines()[-1]); item["ret"] = value["ret"]; item["dialogs"] = value["dialogs"]
            else:
                item["raised"] = "child_returned_no_result"
                crashed_all = True
        except (ctypes.ArgumentError, subprocess.TimeoutExpired, Exception) as exc:
            item["raised"] = f"{type(exc).__name__}: {exc}"
            crashed_all = crashed_all or isinstance(exc, subprocess.TimeoutExpired)
        attempts.append(item)
        dialogs_all.extend(item["dialogs"])
        if item["dialogs"]:
            break
    attempts.extend({"symbol": symbol, "args": [], "ret": None, "raised": None, "dialogs": [], "rva": exports[symbol], "parameter_count": 2}
                    for symbol in ("bSaveFile", "bSaveFileAs"))
    return {"vbw60area_rva": exports, "attempts": attempts, "dialogs_detected": dialogs_all, "crashed": crashed_all}


def _vb_probe_child(payload: dict, report_path: str) -> None:
    """One disposable x86 workspace; checkpoint before every unverified call."""
    result = {"steps": [], "dialogs": [], "crashed": False, "reason": None,
              "failed_step": "initialization", "slib": "", "slib_after": "",
              "patch": {}, "load_verified": False}
    report = Path(report_path)
    checkpoint = report.with_suffix(".writing")
    handle, dll = 0, None

    def flush() -> None:
        checkpoint.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        os.replace(checkpoint, report)

    def check_dialogs() -> None:
        current = worker_runtime.detect_modal_dialogs(auto_dismiss=True)
        result["dialogs"].extend(d for d in current if d not in result["dialogs"])
        flush()
        if current:
            raise RuntimeError("ERR_MODAL_DIALOG_BLOCKED")

    def call(step: str, symbol: str, args: list) -> int | None:
        check_dialogs()
        result["failed_step"] = step
        item = {"step": step, "symbol": symbol, "args": [str(a) for a in args],
                "ret": None, "raised": None, "dialogs": []}
        result["steps"].append(item)
        flush()
        try:
            f = getattr(dll, symbol)
            f.argtypes = [ctypes.c_void_p] * len(args)
            f.restype = ctypes.c_int
            item["ret"] = int(f(*args))
        except Exception as exc:
            item["raised"] = f"{type(exc).__name__}: {exc}"
            result["crashed"] = isinstance(exc, OSError)
            raise
        finally:
            item["dialogs"] = worker_runtime.detect_modal_dialogs(auto_dismiss=True)
            result["dialogs"].extend(d for d in item["dialogs"] if d not in result["dialogs"])
            flush()
        if result["dialogs"]:
            raise RuntimeError("ERR_MODAL_DIALOG_BLOCKED")
        return item["ret"]

    try:
        if struct.calcsize("P") != 4:
            raise RuntimeError("requires 32-bit process")
        check_dialogs()
        program = Path(os.environ.get("MAPGIS_HOME", r"D:\GIS\mapgis67")) / "Program"
        basroot, env = worker_runtime._prepare_gis_env(program)
        result.update(slib=env["slib_dir"], patch=env["rt_loadenv_patch"])
        for name in ("BaseExt.dll", "bas60.dll", "vbW60Area.dll"):
            check_dialogs()
            dll = ctypes.WinDLL(str(program / name))
            check_dialogs()
        result["slib_after"] = ctypes.string_at(int(basroot.rt_GetEnv()) + 0x200, 128).split(b"\0", 1)[0].decode("gb18030")
        call("init_workarea", "bInitWorkArea", [0])
        inbuf = ctypes.create_string_buffer(payload["source"].encode("gb18030"))
        path_ptr = ctypes.cast(inbuf, ctypes.c_void_p).value
        handle = call("open", "bOpenArea", [path_ptr, payload["mode"]]) or 0
        if not handle:
            raise RuntimeError("ERR_BOPENAREA_FAILED")
        loaded = call("load", "bLoadFile", [handle if payload["load_form"] == "handle" else path_ptr])
        result["load_verified"] = bool(loaded)
        flush()
        # Standalone signature trials record zero-load prerequisites explicitly;
        # only a real build requires a nonzero load result.
        if payload["action"] == "build" and not loaded:
            raise RuntimeError("ERR_BLOADFILE_FAILED")
        if payload.get("regask"):
            spec = payload["regask"]
            args = [handle if a == "open_ret" else a for a in spec["args"]]
            call("regask", spec["symbol"], args)
        if payload.get("stage"):
            outbuf = ctypes.create_string_buffer(payload["stage"].encode("gb18030"))
            call("save_as", "bSaveFileAs", [handle, ctypes.cast(outbuf, ctypes.c_void_p).value])
        result["failed_step"] = None
    except Exception as exc:
        result["reason"] = f"{type(exc).__name__}: {exc}"
    finally:
        failed_step = result["failed_step"]
        if handle and dll is not None and not result["dialogs"] and not result["crashed"]:
            try:
                call("close", "bCloseArea", [handle])
            except Exception as exc:
                result["reason"] = result["reason"] or f"{type(exc).__name__}: {exc}"
                failed_step = failed_step or "close"
        if dll is not None and not result["dialogs"] and not result["crashed"]:
            try:
                call("free_workarea", "bFreeWorkArea", [handle])
            except Exception as exc:
                result["reason"] = result["reason"] or f"{type(exc).__name__}: {exc}"
                failed_step = failed_step or "free_workarea"
        result["failed_step"] = failed_step
        result["dialogs"].extend(d for d in _dismiss_all_owned_dialogs()
                                  if d not in result["dialogs"])
        flush()


def _run_vb_probe(workdir: Path, payload: dict) -> dict:
    """Keep partial observations even if a native call crashes or blocks in a dialog."""
    report = workdir / f".{uuid4().hex}.json"
    checkpoint = report.with_suffix(".writing")
    child = {"link_list": "_link_list_probe_child", "table_slots": "_table_probe_child",
             "type_code": "_table_probe_child"}.get(payload.get("action"), "_vb_probe_child")
    code = (f"from mapgis_mcp.p1_region_build import {child}; "
            f"{child}({payload!r}, {str(report)!r})")
    result, observed, proc, timed_out = {}, [], None, False
    try:
        exe, env = _child_env(Path(__file__).resolve().parents[1])
        with tempfile.TemporaryFile() as output:
            proc = subprocess.Popen([str(exe), "-X", "utf8", "-c", code], env=env,
                                    cwd=str(workdir), stdout=output, stderr=output)
            deadline = time.monotonic() + 30
            while proc.poll() is None:
                observed = worker_runtime.detect_modal_dialogs(proc.pid, auto_dismiss=True)
                if observed or time.monotonic() >= deadline:
                    timed_out = not observed
                    proc.kill()
                    break
                time.sleep(0.05)
            proc.wait()
            if report.is_file():
                result = json.loads(report.read_text(encoding="utf-8"))
            result.setdefault("dialogs", [])
            result["dialogs"].extend(d for d in observed if d not in result["dialogs"])
            result["exit_code"] = proc.returncode
            if any(not d.get("dismissed") for d in result["dialogs"]):
                result["dialog_leak"] = True
                print("WARNING: modal dialog leak observed in child probe", file=sys.stderr)
            if proc.returncode and not result["dialogs"]:
                output.seek(0)
                detail = output.read().decode("utf-8", errors="replace")[-1500:]
                result["reason"] = ("child_timeout_30s" if timed_out
                                    else f"child_exit_{proc.returncode}: {detail}")
                result["crashed"] = True
                failed = _vb_step(result, result.get("failed_step"))
                if failed and failed["ret"] is None and not failed["raised"]:
                    failed["raised"] = result["reason"]
    except Exception as exc:
        result["reason"] = f"{type(exc).__name__}: {exc}"
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait()
        report.unlink(missing_ok=True)
        checkpoint.unlink(missing_ok=True)
        try:
            remaining = _dismiss_all_owned_dialogs()
            result.setdefault("dialogs", []).extend(
                d for d in remaining if d not in result.get("dialogs", []))
            result["dialogs_detected"] = result.get("dialogs", [])
            if any(not d.get("dismissed") for d in result["dialogs"]):
                result["dialog_leak"] = True
                print("WARNING: modal dialog leak remained after parent cleanup", file=sys.stderr)
        except Exception as exc:
            result["dialog_cleanup_error"] = f"{type(exc).__name__}: {exc}"
    return result


def _vb_step(result: dict, step: str) -> dict:
    return next((s for s in result.get("steps", []) if s["step"] == step), {})


def _copy_probe_source(workdir: Path, source: Path) -> tuple[Path, Path]:
    workdir, source = Path(workdir).resolve(), Path(source).resolve()
    try:
        source.relative_to(workdir)
    except ValueError as exc:
        raise ValueError("source must be located beneath workdir") from exc
    directory = Path(tempfile.mkdtemp(prefix="p1-vb-", dir=workdir))
    copied = directory / source.name
    try:
        shutil.copy2(source, copied)
    except Exception:
        shutil.rmtree(directory)
        raise
    return directory, copied


def _link_list_probe_child(payload: dict, report_path: str) -> None:
    """Read bas60 globals only inside a disposable non-NX 32-bit process."""
    result = {key: None for key in (
        "bas60_base", "link_head_addr", "cache_id_addr", "cache_node_addr",
        "before_open", "after_open", "after_load", "after_free",
        "open_ret", "load_ret", "is_open_ret", "is_empty_ret",
    )}
    result.update(criterion_A_link_built=False, node_ids=[], nodes=[],
                  open_ret_matches_a_node=False, dialogs_detected=[], crashed_any=False,
                  dialogs=[], crashed=False, steps=[], failed_step="initialization")
    report = Path(report_path)
    checkpoint = report.with_suffix(".writing")
    dll, base = None, None

    def flush() -> None:
        checkpoint.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        os.replace(checkpoint, report)

    def snapshot(label: str) -> None:
        result[label] = {
            "link_head": ctypes.c_uint32.from_address(base + 0x8D898).value,
            "cache_id": ctypes.c_uint16.from_address(base + 0x8C2C8).value,
            "cache_node": ctypes.c_uint32.from_address(base + 0x8D8A0).value,
        }
        flush()

    def invoke(symbol: str, *args) -> int:
        result["failed_step"] = symbol
        flush()
        return int(getattr(dll, symbol)(*args))

    try:
        flush()
        if struct.calcsize("P") != 4:
            raise RuntimeError("requires 32-bit process")
        program = Path(os.environ.get("MAPGIS_HOME", r"D:\GIS\mapgis67")) / "Program"
        basroot, env = worker_runtime._prepare_gis_env(program)
        result.update(slib_dir=env["slib_dir"], rt_loadenv_patch=env["rt_loadenv_patch"])
        ext = ctypes.WinDLL(str(program / "BaseExt.dll"))
        bas60 = ctypes.WinDLL(str(program / "bas60.dll"))
        base = int(bas60._handle)
        dll = ctypes.WinDLL(str(program / "vbW60Area.dll"))
        for key, offset in (("bas60_base", 0), ("link_head_addr", 0x8D898),
                            ("cache_id_addr", 0x8C2C8), ("cache_node_addr", 0x8D8A0)):
            result[key] = f"0x{base + offset:08X}"
        slib = ctypes.string_at(int(basroot.rt_GetEnv()) + 0x200, 128).split(b"\0", 1)[0].decode("gb18030")
        result["slib_dir_after_dll_load"] = slib
        if Path(slib).resolve() != (program.parent / "Slib").resolve():
            raise RuntimeError("basroot Slib changed after DLL loading")
        for name in ("bInitWorkArea", "bLoadFile", "bIsOpenArea", "bIsAreaEmpty", "bFreeWorkArea"):
            f = getattr(dll, name)
            f.argtypes = [ctypes.c_int32]
            f.restype = ctypes.c_int32
        dll.bOpenArea.argtypes = [ctypes.c_void_p, ctypes.c_short]
        dll.bOpenArea.restype = ctypes.c_int32
        result["init_ret"] = invoke("bInitWorkArea", 0)
        snapshot("before_open")
        buffer = ctypes.create_string_buffer(payload["source"].encode("gb18030"))
        result["open_ret"] = invoke("bOpenArea", ctypes.cast(buffer, ctypes.c_void_p), payload["mode"])
        snapshot("after_open")
        head = result["after_open"]["link_head"]
        result["criterion_A_link_built"] = head != 0
        seen = set()
        while head and head not in seen and len(result["node_ids"]) < 5:
            seen.add(head)
            node = {"address": head, "id": ctypes.c_uint16.from_address(head).value,
                    "prev": ctypes.c_uint32.from_address(head + 4).value,
                    "next": ctypes.c_uint32.from_address(head + 8).value}
            result["nodes"].append(node)
            result["node_ids"].append(node["id"])
            head = node["next"]
        result["open_ret_matches_a_node"] = (result["open_ret"] & 0xFFFF) in result["node_ids"]
        result["load_ret"] = invoke("bLoadFile", result["open_ret"])
        snapshot("after_load")
        result["is_open_ret"] = invoke("bIsOpenArea", result["open_ret"])
        result["is_empty_ret"] = invoke("bIsAreaEmpty", result["open_ret"])
        result["failed_step"] = None
    except Exception as exc:
        result.update(error=f"{type(exc).__name__}: {exc}", crashed=True, crashed_any=True)
    finally:
        failed = result["failed_step"]
        if dll is not None and result["open_ret"] is not None:
            try:
                result["free_ret"] = invoke("bFreeWorkArea", result["open_ret"])
            except Exception as exc:
                result.update(free_error=f"{type(exc).__name__}: {exc}", crashed=True, crashed_any=True)
            finally:
                snapshot("after_free")
        result["failed_step"] = failed
        result["dialogs"] = _dismiss_all_owned_dialogs()
        result["dialogs_detected"] = result["dialogs"]
        flush()


@_dogserver_lifecycle
def probe_link_list_state(workdir: Path, source: Path) -> dict:
    """Measure three path shapes × modes 0/1/2, each on a fresh source copy."""
    workdir, source = Path(workdir).resolve(), Path(source).resolve()
    source.relative_to(workdir)
    before = _sha256(source)
    result, comparisons = {}, []
    dialogs, crashed = [], False
    for shape in ("full_path", "without_extension", "directory"):
        for mode in (0, 1, 2):
            directory, copied = _copy_probe_source(workdir, source)
            path = {"full_path": str(copied), "without_extension": str(copied.with_suffix("")),
                    "directory": str(directory) + os.sep}[shape]
            try:
                native = _run_vb_probe(directory, {
                    "action": "link_list", "source": path, "mode": mode,
                })
                native["crashed_any"] = bool(native.get("crashed_any") or native.get("crashed"))
                native["dialogs_detected"] = native.get("dialogs", [])
                if shape == "full_path" and mode == 0:
                    result = dict(native)
                comparisons.append({
                    "path_shape": shape, "path": path, "mode": mode,
                    "open_ret": native.get("open_ret"),
                    "link_head": (native.get("after_open") or {}).get("link_head"),
                })
                dialogs.extend(d for d in native["dialogs_detected"] if d not in dialogs)
                crashed |= native["crashed_any"]
            finally:
                shutil.rmtree(directory)
                if _sha256(source) != before:
                    raise RuntimeError("source SHA-256 changed during link-list probe")
    result.update(path_mode_comparisons=comparisons, dialogs_detected=dialogs, crashed_any=crashed)
    return result


@_dogserver_lifecycle
def probe_open_load_matrix(workdir: Path, source: Path) -> dict:
    """Try each open/load form in its own non-NX x86 process and source copy."""
    workdir, source = Path(workdir).resolve(), Path(source).resolve()
    before = _sha256(source)
    result = {"source": str(source), "combinations": [], "working_combination": None,
              "aborted_by_dialog": False, "dialogs_detected": []}
    for mode in (0, 1, 2, 3):
        for load_form, save_probe in (("handle", True), ("path", False)):
            directory, copied = _copy_probe_source(workdir, source)
            stage = directory / f".{uuid4().hex}.wp.tmp"
            try:
                native = _run_vb_probe(directory, {
                    "action": "matrix", "source": str(copied), "mode": mode,
                    "load_form": load_form, "stage": str(stage) if save_probe else None,
                })
                opened, loaded = _vb_step(native, "open"), _vb_step(native, "load")
                item = {"mode": mode, "open_ret": opened.get("ret"),
                        "open_raised": opened.get("raised"), "load_form": load_form,
                        "load_ret": loaded.get("ret"), "load_raised": loaded.get("raised"),
                        "crashed": native.get("crashed", False), "dialogs": native.get("dialogs", []),
                        "save_probe": save_probe, "save_as": _vb_step(native, "save_as"),
                        "save_target_exists": stage.is_file(),
                        "save_target_size": stage.stat().st_size if stage.is_file() else 0,
                        "vb_steps": native.get("steps", []), "reason": native.get("reason"),
                        "slib_dir": native.get("slib", ""),
                        "slib_dir_after_dll_load": native.get("slib_after", ""),
                        "rt_loadenv_patch": native.get("patch", {})}
                result["combinations"].append(item)
                if loaded.get("ret") and result["working_combination"] is None:
                    result["working_combination"] = {"mode": mode, "load_form": load_form}
                if item["dialogs"]:
                    result["dialogs_detected"].extend(item["dialogs"])
                    result["aborted_by_dialog"] = True
                    return result
            finally:
                stage.unlink(missing_ok=True)
                shutil.rmtree(directory)
                if _sha256(source) != before:
                    raise RuntimeError("source SHA-256 changed during matrix probe")
    return result


@_dogserver_lifecycle
def probe_regask_signatures(workdir: Path, source: Path, open_mode: int, load_form: str) -> dict:
    """Try seven fixed signatures; every child opens and attempts loading first.

    A zero load return is retained as an unverified prerequisite, never promoted
    to a working combination or a successful native build.
    """
    if open_mode not in (0, 1, 2, 3) or load_form not in ("handle", "path"):
        raise ValueError("invalid open/load combination")
    workdir, source = Path(workdir).resolve(), Path(source).resolve()
    before = _sha256(source)
    result = {"attempts": [], "dialogs_detected": [], "crashed_any": False, "nonzero_returns": []}
    candidates = (
        ("bRegAskLinToArea", ("open_ret", 0, 0, 0)),
        ("bRegAskLinToArea", ("open_ret", None, None, 0)),
        ("bRegAskLinToArea", (0, 0, 0, 0)),
        ("bRegAskLinToArea", ("open_ret", 0, 0, None)),
        ("bRegAskToArea", ("open_ret", 0, 0, 0, 0)),
        ("bRegAskToArea", ("open_ret", None, None, None, 0)),
        ("bRegAskToArea", (0, 0, 0, 0, 0)),
    )
    for symbol, args in candidates:
        directory, copied = _copy_probe_source(workdir, source)
        try:
            native = _run_vb_probe(directory, {
                "action": "regask", "source": str(copied), "mode": open_mode,
                "load_form": load_form, "regask": {"symbol": symbol, "args": list(args)},
            })
            called = _vb_step(native, "regask")
            item = {"symbol": symbol, "args": called.get("args", [str(a) for a in args]),
                    "args_template": list(args), "ret": called.get("ret"),
                    "raised": called.get("raised") or native.get("reason"),
                    "dialogs": native.get("dialogs", []), "crashed": native.get("crashed", False),
                    "invoked": bool(called), "vb_steps": native.get("steps", []),
                    "open_ret": _vb_step(native, "open").get("ret"),
                    "load_ret": _vb_step(native, "load").get("ret"),
                    "load_verified": native.get("load_verified", False)}
            result["attempts"].append(item)
            result["crashed_any"] |= item["crashed"]
            if item["ret"]:
                result["nonzero_returns"].append({k: item[k] for k in ("symbol", "args", "ret")})
            if item["dialogs"]:
                result["dialogs_detected"].extend(item["dialogs"])
                break
        finally:
            shutil.rmtree(directory)
            if _sha256(source) != before:
                raise RuntimeError("source SHA-256 changed during regask probe")
    return result


@_dogserver_lifecycle
def probe_load_outcome(workdir: Path, source: Path) -> dict:
    """Observe load effects and invalid-input controls in an isolated non-NX x86 child."""
    workdir, source = Path(workdir).resolve(), Path(source).resolve()
    source.relative_to(workdir)
    program = Path(os.environ.get("MAPGIS_HOME", r"D:\\GIS\\mapgis67")) / "Program"
    bad_path = workdir / f"missing-{uuid4().hex}.wl"
    fake_path = workdir / f"fake-{uuid4().hex}.wl"
    fake_path.write_bytes(b"NOT A MAPGIS FILE")
    payload = {"source": str(source), "bad": str(bad_path), "fake": str(fake_path), "program": str(program)}
    code = r'''import ctypes,json,struct
from pathlib import Path
from mapgis_mcp import worker_runtime as w
p=PAYLOAD
r={"source":p["source"],"show_error_flag_initial":None,"show_error_flag_after":None,"set_show_error_ret":None,"set_show_error_raised":None,"set_show_error_crashed":False,"open_ret":None,"load_ret":None,"side_effects_before_load":{"is_open":None,"is_empty":None,"area_number":None},"side_effects_after_load":{"is_open":None,"is_empty":None,"area_number":None},"first_area_no":None,"next_area_no":None,"control_group":{"bad_path_open_ret":None,"bad_path_side_effects":{"is_open":None,"is_empty":None,"area_number":None},"closed_handle_load_ret":None,"fake_file_open_ret":None,"fake_file_load_ret":None,"fake_file_side_effects":{"is_open":None,"is_empty":None,"area_number":None}},"dialogs_detected":[],"crashed_any":False}
def wrap(f,*a):
 try:return int(f(*a))
 except BaseException as e:return None
def side(h):return {"is_open":wrap(d.bIsOpenArea,h),"is_empty":wrap(d.bIsAreaEmpty,h),"area_number":wrap(d.bGetAreaNumber,h)}
try:
 if struct.calcsize("P")!=4: raise RuntimeError("requires 32-bit")
 base,env=w._prepare_gis_env(Path(p["program"])); ctypes.WinDLL(str(Path(p["program"])/"BaseExt.dll")); ctypes.WinDLL(str(Path(p["program"])/"bas60.dll")); d=ctypes.WinDLL(str(Path(p["program"])/"vbW60Area.dll"))
 for n in ("bOpenArea","bCloseArea","bLoadFile","bIsOpenArea","bIsAreaEmpty","bGetAreaNumber","bGetFirstAreaNo","bGetNextAreaNo"):
  f=getattr(d,n); f.argtypes=[ctypes.c_void_p]* (2 if n=="bOpenArea" else 1); f.restype=ctypes.c_int
 g=base.rt_GetShowErrorFlag; g.argtypes=[]; g.restype=ctypes.c_int
 s=base.rt_SetShowErrorFlag; s.argtypes=[ctypes.c_int]; s.restype=ctypes.c_int
 r["show_error_flag_initial"]=wrap(g)
 try:r["set_show_error_ret"]=int(s(0))
 except BaseException as e:r["set_show_error_raised"]=type(e).__name__+": "+str(e); r["set_show_error_crashed"]=True
 r["show_error_flag_after"]=wrap(g)
 def buf(path):
  b=ctypes.create_string_buffer(path.encode("gb18030")); return b,ctypes.cast(b,ctypes.c_void_p)
 b,ptr=buf(p["source"]); h=wrap(d.bOpenArea,ptr,0); r["open_ret"]=h
 if h is not None:
  r["side_effects_before_load"]=side(h); r["load_ret"]=wrap(d.bLoadFile,h); r["side_effects_after_load"]=side(h); r["first_area_no"]=wrap(d.bGetFirstAreaNo,h); r["next_area_no"]=wrap(d.bGetNextAreaNo,h)
 bb,bp=buf(p["bad"]); bh=wrap(d.bOpenArea,bp,0); r["control_group"]["bad_path_open_ret"]=bh
 if bh is not None:r["control_group"]["bad_path_side_effects"]=side(bh)
 ch=wrap(d.bOpenArea,ptr,0)
 if ch is not None:
  wrap(d.bCloseArea,ch); r["control_group"]["closed_handle_load_ret"]=wrap(d.bLoadFile,ch)
 fb,fp=buf(p["fake"]); fh=wrap(d.bOpenArea,fp,0); r["control_group"]["fake_file_open_ret"]=fh
 if fh is not None:
  r["control_group"]["fake_file_side_effects"]=side(fh); r["control_group"]["fake_file_load_ret"]=wrap(d.bLoadFile,fh); r["control_group"]["fake_file_side_effects"]=side(fh)
 r["dialogs_detected"]=w.detect_modal_dialogs(auto_dismiss=True)
except BaseException as e:r["crashed_any"]=True;r["error"]=type(e).__name__+": "+str(e)
print(json.dumps(r,ensure_ascii=False))'''.replace("PAYLOAD", repr(payload))
    exe, env = _child_env(Path(__file__).resolve().parents[1])
    try:
        done = subprocess.run([str(exe), "-X", "utf8", "-c", code], cwd=str(workdir), env=env,
                              capture_output=True, text=True, timeout=45)
        result = json.loads(done.stdout.splitlines()[-1]) if done.stdout.strip() else {"source":str(source),"crashed_any":True,"error":done.stderr[-1000:]}
        if done.returncode: result["crashed_any"] = True
    except Exception as exc:
        result = {"source":str(source),"crashed_any":True,"error":f"{type(exc).__name__}: {exc}"}
    finally:
        fake_path.unlink(missing_ok=True)
    bef, aft = result.get("side_effects_before_load",{}), result.get("side_effects_after_load",{})
    result["load_considered_success"] = bool(aft.get("is_open") or (bef.get("area_number") is not None and aft.get("area_number") is not None and aft["area_number"] > bef["area_number"]) or (bef.get("is_empty") not in (None,0) and aft.get("is_empty") == 0))
    controls=result.get("control_group",{}); bad=[controls.get("bad_path_open_ret"),controls.get("closed_handle_load_ret"),controls.get("fake_file_open_ret"),controls.get("fake_file_load_ret")]
    result["return_semantics_guess"] = "zero_is_neutral" if bad and all(v == 0 for v in bad) else ("zero_is_success" if any(v not in (None,0) for v in bad) and result.get("load_ret")==0 else "unknown")
    return result


@_dogserver_lifecycle
def probe_init_workarea_effect(workdir: Path, source: Path) -> dict:
    """Compare bOpenArea/bLoadFile effects in isolated x86 processes, with and without init."""
    workdir, source = Path(workdir).resolve(), Path(source).resolve()
    source.relative_to(workdir)
    repo_src = Path(__file__).resolve().parents[1]
    program = Path(os.environ.get("MAPGIS_HOME", r"D:\\GIS\\mapgis67")) / "Program"

    def observe(with_init: bool) -> dict:
        payload = {"source": str(source), "program": str(program), "with_init": with_init}
        code = r'''import ctypes,json,struct
from pathlib import Path
from mapgis_mcp import worker_runtime as w
p=PAYLOAD
r={"init_ret":None,"init_raised":None,"init_crashed":False,"open_ret":None,"load_ret":None,
"side_effects_after_open":{"is_open":None,"is_empty":None,"area_number":None},
"side_effects_after_load":{"is_open":None,"is_empty":None,"area_number":None},
"free_ret":None,"free_crashed":False,"dialogs":[],"crashed":False}
def invoke(f,*a):
 try:return int(f(*a))
 except BaseException:return None
def side(d,h):return {"is_open":invoke(d.bIsOpenArea,h),"is_empty":invoke(d.bIsAreaEmpty,h),"area_number":invoke(d.bGetAreaNumber,h)}
try:
 if struct.calcsize("P")!=4: raise RuntimeError("requires 32-bit process")
 base,env=w._prepare_gis_env(Path(p["program"]))
 for n in ("BaseExt.dll","bas60.dll"): ctypes.WinDLL(str(Path(p["program"])/n))
 d=ctypes.WinDLL(str(Path(p["program"])/"vbW60Area.dll"))
 if p["with_init"]:
  f=d.bInitWorkArea; f.argtypes=[ctypes.c_int]; f.restype=ctypes.c_int
  try:r["init_ret"]=int(f(0))
  except BaseException as e:r["init_raised"]=type(e).__name__+": "+str(e);r["init_crashed"]=True
 for n in ("bOpenArea","bLoadFile","bIsOpenArea","bIsAreaEmpty","bGetAreaNumber","bFreeWorkArea"):
  f=getattr(d,n);f.argtypes=[ctypes.c_void_p]* (2 if n=="bOpenArea" else 1);f.restype=ctypes.c_int
 b=ctypes.create_string_buffer(p["source"].encode("gb18030")); ptr=ctypes.cast(b,ctypes.c_void_p)
 h=invoke(d.bOpenArea,ptr,0);r["open_ret"]=h
 if h is not None:
  r["side_effects_after_open"]=side(d,h);r["load_ret"]=invoke(d.bLoadFile,h)
  r["side_effects_after_load"]=side(d,h)
  if p["with_init"]:
   try:r["free_ret"]=invoke(d.bFreeWorkArea,h)
   except BaseException:r["free_crashed"]=True
 r["dialogs"]=w.detect_modal_dialogs(auto_dismiss=True)
except BaseException as e:r["crashed"]=True;r["error"]=type(e).__name__+": "+str(e)
print(json.dumps(r,ensure_ascii=False))'''.replace("PAYLOAD", repr(payload))
        exe, env = _child_env(repo_src)
        try:
            done = subprocess.run([str(exe), "-X", "utf8", "-c", code], cwd=str(workdir), env=env,
                                  capture_output=True, text=True, timeout=45)
            result = json.loads(done.stdout.splitlines()[-1]) if done.stdout.strip() else {}
            if done.returncode:
                result["crashed"] = True
                result.setdefault("error", (done.stderr or done.stdout)[-1200:])
            return result
        except Exception as exc:
            return {"crashed": True, "error": f"{type(exc).__name__}: {exc}"}

    yes, no = observe(True), observe(False)
    def shape(raw):
        before, after = raw.get("side_effects_after_open", {}), raw.get("side_effects_after_load", {})
        changed = before != after and any(before.get(k) != after.get(k) for k in before)
        opened = raw.get("open_ret")
        return {"open_ret": opened, "side_effects_after_open": before, "load_ret": raw.get("load_ret"),
                "side_effects_after_load": after,
                "criterion_1_is_open_changed": bool(before.get("is_open") == 0 and after.get("is_open") not in (None, 0)),
                "criterion_2_load_advanced": bool(raw.get("load_ret") not in (None, 0) or changed),
                **({"free_ret": raw.get("free_ret")} if "free_ret" in raw else {})}
    with_result, without_result = shape(yes), shape(no)
    dialogs = list(dict.fromkeys(yes.get("dialogs", []) + no.get("dialogs", [])))
    return {"init_ret": yes.get("init_ret"), "init_arg": "0", "init_raised": yes.get("init_raised"),
            "init_crashed": bool(yes.get("init_crashed")), "with_init": with_result,
            "without_init": without_result,
            "init_makes_difference": any(
                with_result.get(key) != without_result.get(key)
                for key in ("load_ret", "criterion_1_is_open_changed", "criterion_2_load_advanced")
            ) or any(
                with_result[side].get(key) != without_result[side].get(key)
                for side in ("side_effects_after_open", "side_effects_after_load")
                for key in ("is_open", "is_empty")
            ),
            "dialogs_detected": dialogs, "crashed_any": bool(yes.get("crashed") or no.get("crashed"))}


@_dogserver_lifecycle
def probe_noninteractive_load(workdir: Path, source: Path) -> dict:
    """Probe stdcall load/open entrypoints in disposable non-NX x86 children."""
    workdir, source = Path(workdir).resolve(), Path(source).resolve()
    source.relative_to(workdir)
    repo_src = Path(__file__).resolve().parents[1]
    attempts, dialogs_all, crashed_any = [], [], False
    path = "@PATH@"
    specs = [
        ("bLoadFile", [[path]]),
        ("bLoadAFile", [[1, 0, path, 0, 0], [2, 0, path, 0, 0],
                        [0, 0, path, 0, 0], [0, 0, path, 1, 0]]),
        ("bOpenFileArea", [[0, 0, path, 0, 0, 0], [0, 1, path, 0, 0, 0],
                            [0, 0, path, 0, 0, 2], [0, 1, path, 0, 0, 2]]),
        ("bOpenAreaObj", [[0, 0, path, 0], [1, 0, path, 0],
                           [0, 0, path, 1], [1, 0, path, 1]]),
    ]
    for entry, variants in specs:
        count = len(variants[0])
        for variant_index, variant in enumerate(variants):
            path_slot = variant.index(path)
            directory, copied = _copy_probe_source(workdir, source)
            desc = f"path at argument {path_slot + 1}; values={variant!r} (path marker replaced by buffer pointer)"
            code = f'''import ctypes,json,struct
from pathlib import Path
from mapgis_mcp import worker_runtime as w
r={{"entry":{entry!r},"args_desc":{desc!r},"ret":None,"dialogs":[],"crashed":False}}
dll=None; base=None
try:
 if struct.calcsize("P")!=4: raise RuntimeError("requires 32-bit process")
 program=Path(__import__("os").environ.get("MAPGIS_HOME",r"D:\\GIS\\mapgis67"))/"Program"
 w._prepare_gis_env(program)
 ctypes.WinDLL(str(program/"BaseExt.dll")); bas=ctypes.WinDLL(str(program/"bas60.dll"))
 dll=ctypes.WinDLL(str(program/"vbW60Area.dll")); init=dll.bInitWorkArea
 init.argtypes=[ctypes.c_int32]; init.restype=ctypes.c_int32; init(0)
 base=int(bas._handle)
 buf=ctypes.create_string_buffer({str(copied)!r}.encode("gb18030")); ptr=ctypes.cast(buf,ctypes.c_void_p).value
 args={variant!r}; args=[ptr if x=="@PATH@" else int(x) for x in args]
 r["args"]=[int(x) for x in args]
 f=getattr(dll,{entry!r}); f.argtypes=[ctypes.c_void_p]*{count}; f.restype=ctypes.c_int32
 r["ret"]=int(f(*args))
 r["link_head"]=ctypes.c_uint32.from_address(base+0x8D898).value
 r["cache_id"]=ctypes.c_uint16.from_address(base+0x8C2C8).value
 r["cache_node"]=ctypes.c_uint32.from_address(base+0x8D8A0).value
 table=ctypes.c_uint32.from_address(base+0x8D8A4).value
 r["slot_words"]=[ctypes.c_int16.from_address(table+i*0xDA).value for i in range(4)] if table else []
except BaseException as e:
 r.update(error=type(e).__name__+": "+str(e),crashed=True)
finally:
 try:
  from mapgis_mcp.p1_region_build import _dismiss_all_owned_dialogs
  r["dialogs"]=_dismiss_all_owned_dialogs()
 except BaseException as e: r["dialog_cleanup_error"]=str(e)
 try:
  again=_dismiss_all_owned_dialogs()
  r["dialogs"].extend(d for d in again if d not in r["dialogs"])
 except BaseException: pass
 if base:
  try:
   r["link_head"]=ctypes.c_uint32.from_address(base+0x8D898).value
   r["cache_id"]=ctypes.c_uint16.from_address(base+0x8C2C8).value
   r["cache_node"]=ctypes.c_uint32.from_address(base+0x8D8A0).value
   table=ctypes.c_uint32.from_address(base+0x8D8A4).value
   r["slot_words"]=[ctypes.c_int16.from_address(table+i*0xDA).value for i in range(4)] if table else []
  except BaseException as e: r["observation_error"]=type(e).__name__+": "+str(e)
 r["link_head"]=r.get("link_head",0); r["cache_id"]=r.get("cache_id",0); r["cache_node"]=r.get("cache_node",0); r["slot_words"]=r.get("slot_words",[])
 r["interactive_only"]=bool(r["link_head"] and r["dialogs"])
 r["noninteractive_success"]=bool(r["link_head"] and not r["dialogs"])
print(json.dumps(r))'''
            item = {"entry": entry, "args_desc": desc, "args": [], "ret": None,
                    "link_head": 0, "cache_id": 0, "cache_node": 0, "slot_words": [],
                    "dialogs": [], "interactive_only": False,
                    "noninteractive_success": False, "crashed": False}
            try:
                exe, env = _child_env(repo_src)
                done = subprocess.run([str(exe), "-X", "utf8", "-c", code], cwd=str(directory),
                                      env=env, capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", timeout=30)
                if done.stdout.strip():
                    value = json.loads(done.stdout.splitlines()[-1]); item.update(value)
                    item["args_desc"] = desc
                else:
                    item.update(crashed=True, error=(done.stderr or "no child output")[-1500:])
                if done.returncode:
                    item["crashed"] = True
            except Exception as exc:
                item.update(crashed=True, error=f"{type(exc).__name__}: {exc}")
            finally:
                parent_dialogs = _dismiss_all_owned_dialogs()
                item["dialogs"].extend(d for d in parent_dialogs if d not in item["dialogs"])
                shutil.rmtree(directory, ignore_errors=True)
            item["noninteractive_success"] = bool(item["link_head"] and not item["dialogs"])
            item["interactive_only"] = bool(item["link_head"] and item["dialogs"])
            item["dialog_leak"] = any(not d.get("dismissed") for d in item["dialogs"])
            if item["dialog_leak"]:
                print(f"WARNING: modal dialog leak after {entry}", file=sys.stderr)
            crashed_any |= item["crashed"]
            dialogs_all.extend(d for d in item["dialogs"] if d not in dialogs_all)
            attempts.append(item)
    working = next((a for a in attempts if a["noninteractive_success"]), None)
    return {"attempts": attempts,
            "noninteractive_working_entry": ({"entry": working["entry"],
                                               "args_desc": working["args_desc"]} if working else None),
            "dialog_leak": any(a["dialog_leak"] for a in attempts),
            "dialogs_detected": dialogs_all, "crashed_any": crashed_any}


@_dogserver_lifecycle
def probe_regfree_activation(workdir: Path, module_names: list[str] | None = None) -> dict:
    """Probe COM class-factory activation in isolated, non-NX x86 children."""
    workdir = Path(workdir).resolve()
    root = worker_runtime._mapgis_root()
    program = root / "Program"
    modules = module_names or ["MapGisBasCom1.dll", "MapGisMapCom.dll", "AttCom.dll"]
    repo_src = Path(__file__).resolve().parents[1]
    candidates_path = repo_src.parent / "temp" / "clsid_candidates.json"
    try:
        candidate_data = json.loads(candidates_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        candidate_data = {}
    candidates_by_module = candidate_data.get("modules", {}) if isinstance(candidate_data, dict) else {}
    def dog_pids() -> list[int]:
        if os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") == "1":
            return []
        try:
            return _dog_snapshot()
        except (UnicodeDecodeError, OSError, subprocess.CalledProcessError):
            # tasklist's localized header may not decode under a UTF-8 parent process.
            probe = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command",
                 "(Get-Process -Name DogServer67 -ErrorAction SilentlyContinue).Id"],
                capture_output=True, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return [int(line) for line in probe.stdout.decode("ascii", errors="ignore").splitlines()
                    if line.strip().isdigit()]

    dogs_before = dog_pids()
    if not dogs_before and os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") != "1":
        skipped = [{"module": name, "status": "skipped", "reason": "ERR_SDK_DONGLE_NOT_RUNNING",
                    "loaded": False, "activation_ok": False, "attempts": [], "dialogs_detected": [],
                    "crashed": False, "error": None} for name in modules]
        return {"module": modules[0] if modules else "", "loaded": False, "activation_ok": False,
                "status": "skipped", "reason": "ERR_SDK_DONGLE_NOT_RUNNING", "modules": skipped,
                "orphan_killed": []}

    results = []
    for module_name in modules:
        candidates = candidates_by_module.get(module_name, [])
        code = r'''import ctypes,json,sys,struct
from pathlib import Path
from mapgis_mcp import worker_runtime as w
program=Path(sys.argv[1]); name=sys.argv[2]; candidates=json.loads(sys.argv[3]); result={"module":name,"loaded":False,"module_base":None,"dllgetclassobject_addr":None,"clsid_source":"repo_json" if candidates else "none","attempts":[],"best_clsid":None,"activation_ok":False,"dialogs_detected":[],"crashed":False,"error":None}
dll=None; interfaces=[]
class GUID(ctypes.Structure):
 _fields_=[("Data1",ctypes.c_uint32),("Data2",ctypes.c_uint16),("Data3",ctypes.c_uint16),("Data4",ctypes.c_ubyte*8)]
def guid(text):
 import uuid
 u=uuid.UUID(text.strip("{}")); return GUID(u.time_low,u.time_mid,u.time_hi_version,(ctypes.c_ubyte*8).from_buffer_copy(u.bytes[8:]))
def release(ptr):
 if ptr:
  vt=ctypes.cast(ptr,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
  f=ctypes.WINFUNCTYPE(ctypes.c_ulong,ctypes.c_void_p)(vt[2]); f(ptr)
try:
 if struct.calcsize("P")!=4: raise RuntimeError("requires 32-bit process")
 _,meta=w._prepare_gis_env(program)
 if meta.get("slib_dir")!=r"D:\GIS\mapgis67\Slib": raise RuntimeError("SLIB mismatch: "+str(meta.get("slib_dir")))
 result["slib_dir"]=meta.get("slib_dir"); result["rt_loadenv_patch"]=meta.get("rt_loadenv_patch")
 dll=ctypes.WinDLL(str(program/name)); result["loaded"]=True; result["module_base"]=int(dll._handle)
 result["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
 get=dll.DllGetClassObject; get.restype=ctypes.c_long; get.argtypes=[ctypes.POINTER(GUID),ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p)]
 result["dllgetclassobject_addr"]=ctypes.cast(get,ctypes.c_void_p).value
 iid_factory=guid("00000001-0000-0000-C000-000000000046"); iid_unknown=guid("00000000-0000-0000-C000-000000000046")
 for text in candidates:
  item={"clsid":text,"hr_getclassobject":None,"factory_ok":False,"hr_createinstance":None,"instance_ok":False,"vtable_addr":None,"first_method_addr":None,"first_method_offset":None,"raised":None}; result["attempts"].append(item); factory=ctypes.c_void_p(); instance=ctypes.c_void_p()
  try:
   cls=guid(text); hr=int(get(ctypes.byref(cls),ctypes.byref(iid_factory),ctypes.byref(factory))); item["hr_getclassobject"]=hr; item["factory_ok"]=hr==0 and bool(factory.value)
   if item["factory_ok"]:
    interfaces.append(factory.value); fv=ctypes.cast(factory,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; create=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p))(fv[3]); hr2=int(create(factory,None,ctypes.byref(iid_unknown),ctypes.byref(instance))); item["hr_createinstance"]=hr2; item["instance_ok"]=hr2==0 and bool(instance.value)
    if item["instance_ok"]:
     interfaces.append(instance.value); result["best_clsid"]=text; result["activation_ok"]=True
     iv=ctypes.cast(instance,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; queried=ctypes.c_void_p()
     query=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p))(iv[0])
     hrq=int(query(instance,ctypes.byref(iid_unknown),ctypes.byref(queried)))
     if hrq==0 and queried.value:
      interfaces.append(queried.value); vt=ctypes.cast(queried,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; item["vtable_addr"]=ctypes.addressof(vt.contents); item["first_method_addr"]=int(vt[0]); item["first_method_offset"]=int(vt[0])-result["module_base"]
   result["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
  except Exception as exc: item["raised"]=f"{type(exc).__name__}: {exc}"
finally:
 for ptr in reversed(interfaces):
  try: release(ptr)
  except Exception: pass
 if dll is not None:
  try: ctypes.windll.kernel32.FreeLibrary(ctypes.c_void_p(dll._handle))
  except Exception: pass
 result["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
print(json.dumps(result,ensure_ascii=False))
'''
        item = {"module": module_name, "loaded": False, "activation_ok": False,
                "attempts": [], "dialogs_detected": [], "crashed": False, "error": None}
        try:
            exe, env = _child_env(repo_src)
            done = subprocess.run([str(exe), "-X", "utf8", "-c", code, str(program), module_name,
                                   json.dumps(candidates)], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=60, env=env,
                                  cwd=str(workdir))
            if done.returncode:
                item["crashed"] = True
                item["error"] = f"child_exit_{done.returncode}: {(done.stderr or done.stdout)[-2000:]}"
            elif done.stdout.strip():
                item.update(json.loads(done.stdout.splitlines()[-1]))
            else:
                item["error"] = "child_returned_no_json"
        except Exception as exc:
            item["error"] = f"{type(exc).__name__}: {exc}"
        item.setdefault("status", "no_clsid_source" if item.get("loaded") and not candidates else None)
        results.append(item)
    dogs_after = dog_pids()
    new_pids = sorted(set(dogs_after) - set(dogs_before))
    for pid in new_pids:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    first = results[0] if results else {}
    return {"module": first.get("module", ""), "loaded": first.get("loaded", False),
            "activation_ok": first.get("activation_ok", False), "modules": results,
            "orphan_killed": new_pids}


def _run_iworkarea_child(workdir: Path, code: str, *args: str) -> dict:
    repo_src = Path(__file__).resolve().parents[1]
    exe, env = _child_env(repo_src)
    done = subprocess.run([str(exe), "-X", "utf8", "-c", code, *args], cwd=str(workdir),
                          env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120)
    if done.returncode:
        raise RuntimeError(f"child_exit_{done.returncode}: {(done.stderr or done.stdout)[-2000:]}")
    if not done.stdout.strip():
        raise RuntimeError("child_returned_no_json")
    return json.loads(done.stdout.splitlines()[-1])


@_dogserver_lifecycle
def probe_iworkarea_clsid(workdir: Path) -> dict:
    """Find MapGisBasCom1 classes implementing IWorkArea in a disposable x86 host."""
    workdir = Path(workdir).resolve()
    candidates_path = Path(__file__).resolve().parents[1].parent / "temp" / "clsid_candidates.json"
    modules = json.loads(candidates_path.read_text(encoding="utf-8")).get("modules", {})
    candidates = modules.get("MapGisBasCom1.dll", [])
    root = worker_runtime._mapgis_root()
    program = root / "Program"
    code = r'''import ctypes,json,struct,sys
from pathlib import Path
from mapgis_mcp import worker_runtime as w
out={"module":"MapGisBasCom1.dll","iworkarea_iid":"11257910-7e9c-4b29-8d35-4e2613c732c9","attempts":[],"supporting_clsids":[],"working_clsid":None,"dialogs_detected":[],"crashed":False,"error":None}
class GUID(ctypes.Structure):
 _fields_=[("Data1",ctypes.c_uint32),("Data2",ctypes.c_uint16),("Data3",ctypes.c_uint16),("Data4",ctypes.c_ubyte*8)]
def guid(s):
 import uuid
 u=uuid.UUID(s.strip("{}")); return GUID(u.time_low,u.time_mid,u.time_hi_version,(ctypes.c_ubyte*8).from_buffer_copy(u.bytes[8:]))
def release(p):
 if p and p.value:
  v=ctypes.cast(p,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
  ctypes.WINFUNCTYPE(ctypes.c_ulong,ctypes.c_void_p)(v[2])(p)
refs=[]; dll=None
try:
 if struct.calcsize("P")!=4: raise RuntimeError("requires 32-bit process")
 _,meta=w._prepare_gis_env(Path(sys.argv[1])); out["slib_dir"]=meta.get("slib_dir")
 dll=ctypes.WinDLL(str(Path(sys.argv[1])/"MapGisBasCom1.dll"))
 get=dll.DllGetClassObject; get.restype=ctypes.c_long; get.argtypes=[ctypes.POINTER(GUID),ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p)]
 factory_iid=guid("00000001-0000-0000-C000-000000000046"); unknown=guid("00000000-0000-0000-C000-000000000046"); target=guid(out["iworkarea_iid"])
 for clsid in json.loads(sys.argv[2]):
  item={"clsid":clsid,"hr_getclassobject":None,"hr_createinstance":None,"hr_qi_iworkarea":None,"supports":False}; out["attempts"].append(item)
  f=ctypes.c_void_p(); u=ctypes.c_void_p(); wa=ctypes.c_void_p()
  try:
   c=guid(clsid); item["hr_getclassobject"]=int(get(ctypes.byref(c),ctypes.byref(factory_iid),ctypes.byref(f)))
   if item["hr_getclassobject"]==0 and f.value:
    refs.append(f); fv=ctypes.cast(f,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    create=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p))(fv[3])
    item["hr_createinstance"]=int(create(f,None,ctypes.byref(unknown),ctypes.byref(u)))
    if item["hr_createinstance"]==0 and u.value:
     refs.append(u); uv=ctypes.cast(u,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
     qi=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p))(uv[0])
     item["hr_qi_iworkarea"]=int(qi(u,ctypes.byref(target),ctypes.byref(wa)))
     item["supports"]=item["hr_qi_iworkarea"]==0 and bool(wa.value)
     if wa.value: refs.append(wa)
   out["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
  except Exception as e: item["raised"]=f"{type(e).__name__}: {e}"
  if item["supports"]: out["supporting_clsids"].append(clsid)
 out["working_clsid"]=next(iter(out["supporting_clsids"]),None)
except Exception as e: out["error"]=f"{type(e).__name__}: {e}"; out["crashed"]=True
finally:
 for p in reversed(refs):
  try: release(p)
  except Exception: pass
 if dll:
  try: ctypes.windll.kernel32.FreeLibrary(ctypes.c_void_p(dll._handle))
  except Exception: pass
 out["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
print(json.dumps(out,ensure_ascii=False))'''
    dog_before = _dog_snapshot()
    if not dog_before and os.environ.get("MAPGIS_DOGSERVER_EXTERNAL") != "1":
        return {"module":"MapGisBasCom1.dll","iworkarea_iid":"11257910-7e9c-4b29-8d35-4e2613c732c9","attempts":[],"supporting_clsids":[],"working_clsid":None,"dialogs_detected":[],"crashed":False,"error":None,"status":"skipped","reason":"ERR_SDK_DONGLE_NOT_RUNNING"}
    try:
        result = _run_iworkarea_child(workdir, code, str(program), json.dumps(candidates))
    except Exception as exc:
        result = {"module":"MapGisBasCom1.dll","iworkarea_iid":"11257910-7e9c-4b29-8d35-4e2613c732c9","attempts":[],"supporting_clsids":[],"working_clsid":None,"dialogs_detected":[],"crashed":True,"error":f"{type(exc).__name__}: {exc}"}
    dog_after = _dog_snapshot()
    new_pids = sorted(set(dog_after)-set(dog_before))
    for pid in new_pids:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    result["orphan_killed"] = new_pids
    return result


@_dogserver_lifecycle
def probe_workarea_coclass(workdir: Path) -> dict:
    """Diagnose direct in-proc activation of the two known WorkArea coclasses."""
    workdir = Path(workdir).resolve()
    root = worker_runtime._mapgis_root()
    program = root / "Program"
    base = {"module": "MapGisBasCom1.dll", "hmod": 0, "dllgetclassobject_addr": 0,
            "slib_dir": "", "results": [], "dialogs_detected": [],
            "crashed": False, "error": None}
    if not _dog_authorized():
        base.update(status="skipped", reason="ERR_SDK_DONGLE_NOT_RUNNING")
        return base
    code = r'''import ctypes,json,struct,sys
from pathlib import Path
from mapgis_mcp import worker_runtime as w
out={"module":"MapGisBasCom1.dll","hmod":0,"dllgetclassobject_addr":0,"slib_dir":"","results":[],"dialogs_detected":[],"crashed":False,"error":None}
class GUID(ctypes.Structure):
 _fields_=[("Data1",ctypes.c_uint32),("Data2",ctypes.c_uint16),("Data3",ctypes.c_uint16),("Data4",ctypes.c_ubyte*8)]
def guid(s):
 import uuid
 u=uuid.UUID(s); return GUID(u.time_low,u.time_mid,u.time_hi_version,(ctypes.c_ubyte*8).from_buffer_copy(u.bytes[8:]))
def release(p):
 if p and p.value:
  v=ctypes.cast(p,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
  ctypes.WINFUNCTYPE(ctypes.c_ulong,ctypes.c_void_p)(v[2])(p)
refs=[]; hmod=0
try:
 if struct.calcsize("P")!=4: raise RuntimeError("requires 32-bit process")
 program=Path(sys.argv[1]); _,meta=w._prepare_gis_env(program); out["slib_dir"]=str(meta.get("slib_dir") or "")
 k=ctypes.WinDLL("kernel32",use_last_error=True)
 k.LoadLibraryW.argtypes=[ctypes.c_wchar_p]; k.LoadLibraryW.restype=ctypes.c_void_p
 k.GetProcAddress.argtypes=[ctypes.c_void_p,ctypes.c_char_p]; k.GetProcAddress.restype=ctypes.c_void_p
 k.FreeLibrary.argtypes=[ctypes.c_void_p]; k.FreeLibrary.restype=ctypes.c_int
 hmod=k.LoadLibraryW(str(program/"MapGisBasCom1.dll")); out["hmod"]=int(hmod or 0)
 if not hmod: raise OSError(ctypes.get_last_error(),"LoadLibrary failed")
 addr=k.GetProcAddress(hmod,b"DllGetClassObject"); out["dllgetclassobject_addr"]=int(addr or 0)
 if not addr: raise OSError(ctypes.get_last_error(),"GetProcAddress DllGetClassObject failed")
 get=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.POINTER(GUID),ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p))(addr)
 fi=guid("00000001-0000-0000-C000-000000000046"); ui=guid("00000000-0000-0000-C000-000000000046")
 di=guid("00020400-0000-0000-C000-000000000046"); wi=guid("11257910-7e9c-4b29-8d35-4e2613c732c9")
 for clsid,name in [("3ecb6564-8dc5-4480-93f2-0ffdff1132a9","WorkArea"),("f9a4a1f0-0bb2-4678-a229-3e14176648d7","VectWorkArea")]:
  item={"clsid":clsid,"name":name,"hr_getclassobject":None,"factory":None,"hr_createinstance_iunknown":None,"unk":None,"hr_qi_iworkarea":None,"wa":None,"hr_qi_idispatch":None,"disp":None,"hr_qi_unknown_self":None,"hr_ci_iworkarea_direct":None,"wa2":None,"hr_ci_idispatch_direct":None,"disp2":None,"hresult_hex":{},"raised":None}; out["results"].append(item)
  f=ctypes.c_void_p(); u=ctypes.c_void_p(); wa=ctypes.c_void_p(); disp=ctypes.c_void_p(); wa2=ctypes.c_void_p(); disp2=ctypes.c_void_p(); selfp=ctypes.c_void_p()
  try:
   c=guid(clsid); item["hr_getclassobject"]=int(get(ctypes.byref(c),ctypes.byref(fi),ctypes.byref(f))); item["factory"]=int(f.value) if f.value else None
   if item["hr_getclassobject"]==0 and f.value:
    refs.append(f); fv=ctypes.cast(f,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    create=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p))(fv[3])
    item["hr_createinstance_iunknown"]=int(create(f,None,ctypes.byref(ui),ctypes.byref(u))); item["unk"]=int(u.value) if u.value else None
    if item["hr_createinstance_iunknown"]==0 and u.value:
     refs.append(u); uv=ctypes.cast(u,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
     qi=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p))(uv[0])
     item["hr_qi_iworkarea"]=int(qi(u,ctypes.byref(wi),ctypes.byref(wa))); item["wa"]=int(wa.value) if wa.value else None
     item["hr_qi_idispatch"]=int(qi(u,ctypes.byref(di),ctypes.byref(disp))); item["disp"]=int(disp.value) if disp.value else None
     item["hr_qi_unknown_self"]=int(qi(u,ctypes.byref(ui),ctypes.byref(selfp)))
     if selfp.value: refs.append(selfp)
     item["hr_ci_iworkarea_direct"]=int(create(f,None,ctypes.byref(wi),ctypes.byref(wa2))); item["wa2"]=int(wa2.value) if wa2.value else None
     item["hr_ci_idispatch_direct"]=int(create(f,None,ctypes.byref(di),ctypes.byref(disp2))); item["disp2"]=int(disp2.value) if disp2.value else None
     for p in (wa,disp,wa2,disp2):
      if p.value: refs.append(p)
   out["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
  except Exception as e: item["raised"]=f"{type(e).__name__}: {e}"
  for key in ("hr_getclassobject","hr_createinstance_iunknown","hr_qi_iworkarea","hr_qi_idispatch","hr_qi_unknown_self","hr_ci_iworkarea_direct","hr_ci_idispatch_direct"):
   value=item[key]
   item["hresult_hex"][key]=f"0x{value & 0xffffffff:08X}" if value is not None else None
except Exception as e: out["error"]=f"{type(e).__name__}: {e}"; out["crashed"]=True
finally:
 for p in reversed(refs):
  try: release(p)
  except Exception: pass
 if hmod:
  try: ctypes.WinDLL("kernel32").FreeLibrary(ctypes.c_void_p(hmod))
  except Exception: pass
 out["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
print(json.dumps(out,ensure_ascii=False))'''
    before = _dog_snapshot()
    try:
        result = _run_iworkarea_child(workdir, code, str(program))
    except Exception as exc:
        result = dict(base, crashed=True, error=f"{type(exc).__name__}: {exc}")
    after = _dog_snapshot()
    result["orphan_killed"] = sorted(set(after) - set(before))
    results = result.get("results", [])
    if len(results) == 2 and all(isinstance(item.get("hr_getclassobject"), int)
                               and item["hr_getclassobject"] != 0 for item in results):
        result["verdict"] = "no_activation_path"
        result["evidence"] = [
            {"clsid": item["clsid"], "hr_getclassobject": item["hr_getclassobject"],
             "hr_getclassobject_hex": item.get("hresult_hex", {}).get("hr_getclassobject"),
             "meaning": "CLASS_E_CLASSNOTAVAILABLE" if item.get("hresult_hex", {}).get("hr_getclassobject") == "0x80040111" else "nonzero HRESULT"}
            for item in results
        ]
        result["evidence"].append({"static_disassembly": "dumpbin/llvm-objdump unavailable in this environment; DllGetClassObject branch/table behavior not statically verified"})
    return result


@_dogserver_lifecycle
def probe_iworkarea_vtable(workdir: Path) -> dict:
    """Read-only vtable snapshot for a successfully obtained IWorkArea pointer."""
    workdir = Path(workdir).resolve()
    activation = probe_workarea_coclass(workdir)
    got = next((r for r in activation.get("results", [])
                if r.get("hr_qi_iworkarea") == 0 or r.get("hr_ci_iworkarea_direct") == 0), None)
    out = {"got_iworkarea": bool(got), "via": None, "vtable_addr": 0, "module_base": 0,
           "slots": [], "slot_count_probed": 16, "layout_hypotheses": {},
           "dispatch_invoke_slot_7": "undetermined", "dialogs_detected": [], "crashed": False, "error": None}
    if not got:
        out["error"] = activation.get("error") or "IWorkArea unavailable"
        out["dialogs_detected"] = activation.get("dialogs_detected", [])
        return out
    out["via"] = "QueryInterface" if got.get("hr_qi_iworkarea") == 0 else "CreateInstance_direct"
    # A second isolated child reacquires the pointer and emits only read-only addresses.
    code = r'''import ctypes,json,struct,sys
from pathlib import Path
from mapgis_mcp import worker_runtime as w
out={"vtable_addr":0,"module_base":0,"slots":[],"layout_hypotheses":{},"dialogs_detected":[],"crashed":False,"error":None}
class G(ctypes.Structure): _fields_=[("a",ctypes.c_uint32),("b",ctypes.c_uint16),("c",ctypes.c_uint16),("d",ctypes.c_ubyte*8)]
def g(s):
 import uuid
 u=uuid.UUID(s); return G(u.time_low,u.time_mid,u.time_hi_version,(ctypes.c_ubyte*8).from_buffer_copy(u.bytes[8:]))
def rel(p):
 if p.value: ctypes.WINFUNCTYPE(ctypes.c_ulong,ctypes.c_void_p)(ctypes.cast(p,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0][2])(p)
refs=[]; lib=0
try:
 if struct.calcsize("P")!=4: raise RuntimeError("requires 32-bit process")
 prog=Path(sys.argv[1]); w._prepare_gis_env(prog); k=ctypes.WinDLL("kernel32"); k.LoadLibraryW.argtypes=[ctypes.c_wchar_p]; k.LoadLibraryW.restype=ctypes.c_void_p; lib=k.LoadLibraryW(str(prog/"MapGisBasCom1.dll"))
 fn=k.GetProcAddress(ctypes.c_void_p(lib),b"DllGetClassObject"); get=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.POINTER(G),ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(fn)
 iidcf=g("00000001-0000-0000-C000-000000000046"); iu=g("00000000-0000-0000-C000-000000000046"); iw=g("11257910-7e9c-4b29-8d35-4e2613c732c9")
 for cls in ("3ecb6564-8dc5-4480-93f2-0ffdff1132a9","f9a4a1f0-0bb2-4678-a229-3e14176648d7"):
  f=ctypes.c_void_p(); c=g(cls)
  if get(ctypes.byref(c),ctypes.byref(iidcf),ctypes.byref(f))!=0: continue
  refs.append(f); fv=ctypes.cast(f,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; ci=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(fv[3]); u=ctypes.c_void_p()
  if ci(f,None,ctypes.byref(iu),ctypes.byref(u))!=0: continue
  refs.append(u); uv=ctypes.cast(u,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; qi=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(uv[0]); wa=ctypes.c_void_p()
  if qi(u,ctypes.byref(iw),ctypes.byref(wa))==0 and wa.value: refs.append(wa); break
 if not refs or not wa.value: raise RuntimeError("IWorkArea unavailable")
 vt=ctypes.cast(wa,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; out["vtable_addr"]=ctypes.addressof(vt.contents)
 out["module_base"]=int(lib or 0)
 for i in range(16):
  a=int(vt[i] or 0); out["slots"].append({"index":i,"addr":a,"offset":a-out["module_base"]})
 for label,idx in (("A_load_slot_26",26),("B_load_slot_25",25)):
  a=int(vt[idx] or 0); out["layout_hypotheses"][label]={"addr":a,"offset":a-out["module_base"]}
out["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
except Exception as e: out["error"]=f"{type(e).__name__}: {e}"; out["crashed"]=True
finally:
 for p in reversed(refs):
  try: rel(p)
  except Exception: pass
 if lib: ctypes.WinDLL("kernel32").FreeLibrary(ctypes.c_void_p(lib))
print(json.dumps(out,ensure_ascii=False))'''
    try:
        native = _run_iworkarea_child(workdir, code, str(worker_runtime._mapgis_root() / "Program"))
        out.update(native)
    except Exception as exc:
        out.update(crashed=True, error=f"{type(exc).__name__}: {exc}")
    return out


@_dogserver_lifecycle
def probe_iworkarea_load(workdir: Path, source: Path) -> dict:
    workdir, source = Path(workdir).resolve(), Path(source).resolve()
    source.relative_to(workdir)
    original_hash = _sha256(source)
    copy_dir = Path(tempfile.mkdtemp(prefix="p1-iworkarea-", dir=workdir))
    copy_path = copy_dir / source.name
    shutil.copy2(source, copy_path)
    result = {"status":"failed","clsid":None,"copy_path":str(copy_path),"source_sha256":original_hash,
              "copy_sha256":_sha256(copy_path),"sha256_unchanged":False,"load":None,"name":None,
              "empty":None,"last_err_code":None,"clear_hr":None,"ilinarea_status":"ilinarea_not_attempted",
              "dialogs_detected":[],"crashed":False,"error":None,"slib_dir":""}
    try:
        activation = probe_iworkarea_clsid(workdir)
        result["slib_dir"] = activation.get("slib_dir", "")
        clsid = activation.get("working_clsid")
        if not clsid:
            result["status"] = "skipped" if activation.get("status")=="skipped" else "no_iworkarea_clsid"
            result["error"] = activation.get("reason") or activation.get("error")
            return result
        result["clsid"] = clsid
        repo_src = Path(__file__).resolve().parents[1]
        code = r'''import ctypes,json,struct,sys
from pathlib import Path
from mapgis_mcp import worker_runtime as w
out={"status":"failed","load":{"hr":None,"rtl":0,"bstr_strategy":"c_wchar_p"},"name":None,"empty":None,"last_err_code":None,"clear_hr":None,"ilinarea_status":"ilinarea_not_attempted","dialogs_detected":[],"crashed":False,"error":None}
class GUID(ctypes.Structure):
 _fields_=[("Data1",ctypes.c_uint32),("Data2",ctypes.c_uint16),("Data3",ctypes.c_uint16),("Data4",ctypes.c_ubyte*8)]
def guid(s):
 import uuid
 u=uuid.UUID(s.strip("{}")); return GUID(u.time_low,u.time_mid,u.time_hi_version,(ctypes.c_ubyte*8).from_buffer_copy(u.bytes[8:]))
def release(p):
 if p and p.value:
  v=ctypes.cast(p,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; ctypes.WINFUNCTYPE(ctypes.c_ulong,ctypes.c_void_p)(v[2])(p)
refs=[]; dll=None; wa=ctypes.c_void_p()
try:
 if struct.calcsize("P")!=4: raise RuntimeError("requires 32-bit process")
 _,meta=w._prepare_gis_env(Path(sys.argv[1])); out["slib_dir"]=meta.get("slib_dir")
 dll=ctypes.WinDLL(str(Path(sys.argv[1])/"MapGisBasCom1.dll"))
 get=dll.DllGetClassObject; get.restype=ctypes.c_long; get.argtypes=[ctypes.POINTER(GUID),ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p)]
 c=guid(sys.argv[3]); fi=guid("00000001-0000-0000-C000-000000000046"); ui=guid("00000000-0000-0000-C000-000000000046"); iid=guid("11257910-7e9c-4b29-8d35-4e2613c732c9")
 f=ctypes.c_void_p(); hr=int(get(ctypes.byref(c),ctypes.byref(fi),ctypes.byref(f)))
 if hr: raise RuntimeError(f"DllGetClassObject HRESULT {hr}")
 refs.append(f); fv=ctypes.cast(f,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
 create=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p))(fv[3]); u=ctypes.c_void_p(); hr=int(create(f,None,ctypes.byref(ui),ctypes.byref(u)))
 if hr: raise RuntimeError(f"CreateInstance HRESULT {hr}")
 refs.append(u); uv=ctypes.cast(u,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
 qi=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p))(uv[0]); hr=int(qi(u,ctypes.byref(iid),ctypes.byref(wa)))
 if hr: raise RuntimeError(f"QI HRESULT {hr}")
 refs.append(wa); ptr=wa.value; vt=ctypes.cast(wa,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
 LoadP=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_short))
 rtl=ctypes.c_short(0); load=LoadP(vt[26]); h=int(load(wa,str(Path(sys.argv[2])),None,None,None,ctypes.byref(rtl)))
 out["load"].update(hr=h,rtl=int(rtl.value))
 if h==0 and rtl.value==0:
  # One explicit length-prefixed BSTR retry, retaining both observations.
  ole=ctypes.WinDLL("oleaut32"); ole.SysAllocString.argtypes=[ctypes.c_wchar_p]; ole.SysAllocString.restype=ctypes.c_void_p
  b=ole.SysAllocString(str(Path(sys.argv[2]))); rtl2=ctypes.c_short(0)
  try: h2=int(load(wa,ctypes.cast(b,ctypes.c_wchar_p),None,None,None,ctypes.byref(rtl2)))
  finally: ole.SysFreeString.argtypes=[ctypes.c_void_p]; ole.SysFreeString(b)
  out["load"]["retry"]={"hr":h2,"rtl":int(rtl2.value),"bstr_strategy":"sysallocstring"}
  if h2==0 and rtl2.value: out["load"].update(hr=h2,rtl=int(rtl2.value),bstr_strategy="sysallocstring")
 out["status"]="loaded" if out["load"]["hr"]==0 and out["load"]["rtl"]!=0 else "failed"
 if out["status"]=="loaded":
  BSTR=ctypes.c_void_p; NP=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(BSTR))(vt[8]); name=BSTR()
  if int(NP(wa,ctypes.byref(name)))==0 and name.value: out["name"]=ctypes.wstring_at(name.value)
  EP=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(ctypes.c_short))(vt[18]); empty=ctypes.c_short(); eh=int(EP(wa,ctypes.byref(empty)))
  if eh==0: out["empty"]=int(empty.value)
  out["last_err_code"]="skipped_unknown_type"
  CP=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(ctypes.c_short))(vt[29]); cr=ctypes.c_short(); out["clear_hr"]=int(CP(wa,ctypes.byref(cr)))
except Exception as e: out["error"]=f"{type(e).__name__}: {e}"; out["crashed"]=True
finally:
 if wa.value and out["clear_hr"] is None:
  try: CP=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(ctypes.c_short))(ctypes.cast(wa,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0][29]); z=ctypes.c_short(); out["clear_hr"]=int(CP(wa,ctypes.byref(z)))
  except Exception: pass
 for p in reversed(refs):
  try: release(p)
  except Exception: pass
 if dll:
  try: ctypes.windll.kernel32.FreeLibrary(ctypes.c_void_p(dll._handle))
  except Exception: pass
 out["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
print(json.dumps(out,ensure_ascii=False))'''
        root = worker_runtime._mapgis_root(); program = root / "Program"
        try:
            native = _run_iworkarea_child(workdir, code, str(program), str(copy_path), clsid)
            result.update(native)
        except Exception as exc:
            result.update(crashed=True,error=f"{type(exc).__name__}: {exc}")
    finally:
        result["source_sha256"] = _sha256(source)
        result["copy_sha256"] = _sha256(copy_path)
        result["sha256_unchanged"] = result["source_sha256"] == original_hash and result["copy_sha256"] == original_hash
        shutil.rmtree(copy_dir, ignore_errors=True)
    return result


def _probe_area_coclasses_once(workdir: Path, com_mode: str) -> dict:
    """Probe registration-free activation of the known area coclasses in x86."""
    root = worker_runtime._mapgis_root()
    program = root / "Program"
    names = [
        ("PntArea", "815b7c63-500e-4d86-bffd-35677b9cec53", "2ae04736-0bd6-43bc-b0eb-f3665c45f970", "MapGisBasCom1.dll"),
        ("LinArea", "c18776c2-9af5-4a6f-88c9-7f96f2e6ddf8", "1f6c4870-83a1-4097-861d-348dafdb8be6", "MapGisBasCom1.dll"),
        ("RegArea", "6f5430c6-5a6d-4d4c-88c4-caffaff66af1", "c4998416-dab4-4a86-8fe0-324bc01ca018", "MapGisBasCom1.dll"),
        ("NetArea", "6e94d263-d368-4b54-b25d-d9284dcff1b4", "", "MapGisBasCom1.dll"),
        ("TblArea", "c398c95f-b378-455c-89f1-8404ca007df6", "", "MapGisBasCom1.dll"),
        ("MapGis", "8cfa9957-4a0f-4986-8b8f-0e46cff871fe", "", "MapGisMapCom.dll"),
        ("Analysis", "9f9d6574-efb8-4470-9e6e-e33ebdbf3e50", "ff7ebc59-b3b8-4ca6-9949-db5b934262eb", "MapGisBasCom1.dll"),
    ]
    base = {"module": "MapGisBasCom1.dll", "results": [], "creatable": [], "dialogs_detected": [], "crashed": False, "error": None, "com_mode": com_mode, "hr_coinitializeex": None, "hr_coinitializeex_hex": None}
    if not _dog_authorized():
        return dict(base, status="skipped", reason="ERR_SDK_DONGLE_NOT_RUNNING")
    code = r'''import ctypes,json,struct,sys
from pathlib import Path
from mapgis_mcp import worker_runtime as w
items=json.loads(sys.argv[2]); out={"module":"MapGisBasCom1.dll","results":[],"creatable":[],"dialogs_detected":[],"crashed":False,"error":None,"com_mode":sys.argv[3],"hr_coinitializeex":None,"hr_coinitializeex_hex":None}
class G(ctypes.Structure): _fields_=[("a",ctypes.c_uint32),("b",ctypes.c_uint16),("c",ctypes.c_uint16),("d",ctypes.c_ubyte*8)]
def g(s):
 import uuid
 u=uuid.UUID(s); return G(u.time_low,u.time_mid,u.time_hi_version,(ctypes.c_ubyte*8).from_buffer_copy(u.bytes[8:]))
def rel(p):
 if p.value: ctypes.WINFUNCTYPE(ctypes.c_ulong,ctypes.c_void_p)(ctypes.cast(p,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0][2])(p)
refs=[]; libs={}
try:
 ole32=ctypes.WinDLL("ole32",use_last_error=True); ole32.CoInitializeEx.argtypes=[ctypes.c_void_p,ctypes.c_uint]; ole32.CoInitializeEx.restype=ctypes.c_long
 mode=sys.argv[3]
 if mode=="STA": hr_init=int(ole32.CoInitializeEx(None,0x2))
 elif mode=="MTA": hr_init=int(ole32.CoInitializeEx(None,0x0))
 else: hr_init=None
 out["hr_coinitializeex"]=hr_init; out["hr_coinitializeex_hex"]=None if hr_init is None else f"0x{hr_init&0xffffffff:08X}"
 if struct.calcsize("P")!=4: raise RuntimeError("requires 32-bit process")
 prog=Path(sys.argv[1]); _,meta=w._prepare_gis_env(prog); out["slib_dir"]=str(meta.get("slib_dir") or "")
 k=ctypes.WinDLL("kernel32"); k.LoadLibraryW.argtypes=[ctypes.c_wchar_p]; k.LoadLibraryW.restype=ctypes.c_void_p; k.GetProcAddress.argtypes=[ctypes.c_void_p,ctypes.c_char_p]; k.GetProcAddress.restype=ctypes.c_void_p
 fi=g("00000001-0000-0000-C000-000000000046"); ui=g("00000000-0000-0000-C000-000000000046")
 for name,cls,iid,dllname in items:
  item={"coclass":name,"clsid":cls,"iface_iid":iid,"module":dllname,"hr_getclassobject":None,"hr_getclassobject_hex":None,"hr_createinstance":None,"hr_createinstance_hex":None,"hr_queryinterface":None,"hr_queryinterface_hex":None,"ptr_ok":False,"raised":None}; out["results"].append(item)
  h=libs.get(dllname)
  if h is None: h=k.LoadLibraryW(str(prog/dllname)); libs[dllname]=h
  if not h: item["raised"]="LoadLibrary failed"; continue
  addr=k.GetProcAddress(h,b"DllGetClassObject")
  if not addr: item["raised"]="DllGetClassObject missing"; continue
  get=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.POINTER(G),ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(addr)
  c=g(cls); f=ctypes.c_void_p(); u=ctypes.c_void_p(); p=ctypes.c_void_p()
  try:
   hr=int(get(ctypes.byref(c),ctypes.byref(fi),ctypes.byref(f))); item["hr_getclassobject"]=hr; item["hr_getclassobject_hex"]=f"0x{hr&0xffffffff:08X}"
   if hr==0 and f.value:
    refs.append(f); vt=ctypes.cast(f,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; ci=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(vt[3]); hr=int(ci(f,None,ctypes.byref(ui),ctypes.byref(u))); item["hr_createinstance"]=hr; item["hr_createinstance_hex"]=f"0x{hr&0xffffffff:08X}"
    if hr==0 and u.value:
     refs.append(u)
     wi=g("11257910-7e9c-4b29-8d35-4e2613c732c9"); wp=ctypes.c_void_p(); uv0=ctypes.cast(u,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; qiw=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(uv0[0]); item["hr_qi_iworkarea"]=int(qiw(u,ctypes.byref(wi),ctypes.byref(wp)))
     if wp.value: refs.append(wp)
     if iid:
      uv=ctypes.cast(u,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; qi=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(uv[0]); target=g(iid); hr=int(qi(u,ctypes.byref(target),ctypes.byref(p))); item["hr_queryinterface"]=hr; item["hr_queryinterface_hex"]=f"0x{hr&0xffffffff:08X}"; item["ptr_ok"]=hr==0 and bool(p.value)
      if p.value: refs.append(p)
     else: item["ptr_ok"]=True
   if item["ptr_ok"]: out["creatable"].append(name)
  except Exception as e: item["raised"]=f"{type(e).__name__}: {e}"
  out["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
except Exception as e: out["crashed"]=True; out["error"]=f"{type(e).__name__}: {e}"
finally:
 for p in reversed(refs):
  try: rel(p)
  except Exception: pass
 for h in libs.values():
  if h:
   try: ctypes.WinDLL("kernel32").FreeLibrary(ctypes.c_void_p(h))
   except Exception: pass
 out["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
print(json.dumps(out,ensure_ascii=False))'''
    before = _dog_snapshot()
    try:
        result = _run_iworkarea_child(Path(workdir).resolve(), code, str(program), json.dumps(names), com_mode)
    except Exception as exc:
        result = dict(base, crashed=True, error=f"{type(exc).__name__}: {exc}")
    after = _dog_snapshot()
    result["orphan_killed"] = sorted(set(after) - set(before))
    return result


def inspect_basfile_exports(program: Path) -> dict:
    """Parse basfile.dll exports statically and annotate matching functions with dumpbin ret N evidence."""
    import re
    program = Path(program)
    dll = program / "basfile.dll"
    data = dll.read_bytes()
    u16 = lambda off: struct.unpack_from("<H", data, off)[0]
    u32 = lambda off: struct.unpack_from("<I", data, off)[0]
    pe = u32(0x3C)
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError(f"invalid PE image: {dll}")
    optional = pe + 24
    magic = u16(optional)
    dd = optional + (96 if magic == 0x10B else 112 if magic == 0x20B else 0)
    if not dd:
        raise ValueError("unsupported PE optional header")
    nsec = u16(pe + 6); section_table = optional + u16(pe + 20)
    sections = [(u32(s + 12), max(u32(s + 8), u32(s + 16)), u32(s + 20))
                for s in (section_table + i * 40 for i in range(nsec))]
    def off(rva):
        for va, size, raw in sections:
            if va <= rva < va + size: return raw + rva - va
        if rva < len(data): return rva
        raise ValueError(f"RVA outside PE: {rva:#x}")
    def cstr(rva):
        start=off(rva); end=data.find(b"\0",start)
        if end<0: raise ValueError("unterminated export name")
        return data[start:end].decode("ascii")
    image_base = struct.unpack_from("<Q" if magic == 0x20B else "<I", data,
                                    optional + (24 if magic == 0x20B else 28))[0]
    export_rva=u32(dd); exp=off(export_rva)
    base,count,names_count=u32(exp+16),u32(exp+20),u32(exp+24)
    funcs,names,ords=u32(exp+28),u32(exp+32),u32(exp+36)
    named={}
    for i in range(names_count):
        name=cstr(u32(off(names+i*4))); index=u16(off(ords+i*2))
        if index<count: named.setdefault(index,[]).append(name)
    exports=[]
    for i in range(count):
        rva=u32(off(funcs+i*4))
        if not rva: continue
        exports.append({"name":named.get(i,[None])[0],"names":named.get(i,[]),"ordinal":base+i,"rva":rva,
                        "rva_hex":f"0x{rva:X}","ret_n":None})
    key_re=re.compile(r"Load|Open|Save|File|Append|Create",re.I)
    key=[item for item in exports if any(key_re.search(name) for name in item["names"])]
    dumpbin=shutil.which("dumpbin")
    if not dumpbin:
        roots = [Path(os.environ.get("ProgramFiles(x86)", r"C:\\Program Files (x86)")) / "Microsoft Visual Studio"]
        candidates = [path for root in roots for path in root.glob("*/BuildTools/VC/Tools/MSVC/*/bin/Hostx64/x64/dumpbin.exe")]
        candidates += [path for root in roots for path in root.glob("*/Community/VC/Tools/MSVC/*/bin/Hostx64/x64/dumpbin.exe")]
        dumpbin = str(candidates[0]) if candidates else None
    for item in key:
        if dumpbin:
            start=image_base+item["rva"]; end=start+0x100
            proc=subprocess.run([dumpbin,"/disasm:nobytes",f"/range:0x{start:X},0x{end:X}",str(dll).replace("\\", "/")],
                               capture_output=True,text=True,encoding="mbcs",errors="replace",timeout=30)
            ret_lines=re.findall(r"^\s*[0-9A-F]+:\s+ret(?:\s+(?:0x([0-9A-F]+)|([0-9]+)))?\s*$",proc.stdout,re.I|re.M)
            if ret_lines:
                immediate=next((entry for entry in ret_lines if entry[0] or entry[1]),None)
                item["ret_n_bytes"]=int(immediate[0],16) if immediate and immediate[0] else int(immediate[1]) if immediate else 0
                item["ret_n"]=item["ret_n_bytes"]
                item["ret_n_parameters_x86_stdcall"]=(item["ret_n_bytes"]//4)
            item["dumpbin_returncode"]=proc.returncode
            if proc.stderr.strip(): item["dumpbin_stderr"]=proc.stderr.strip()[-1000:]
        else:
            item["dumpbin_error"]="dumpbin executable not found"
    result={"dll":str(dll),"export_count":len(exports),"exports":exports,
            "keyword_filter":"Load|Open|Save|File|Append|Create","key_exports":key}
    output=Path(__file__).resolve().parents[2]/"temp"/"basfile_exports.json"
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return result


@_dogserver_lifecycle
def probe_area_with_cwd(workdir: Path, cwd_mode: str = "program") -> dict:
    """Compare Area activation with process cwd and GISENV CUR aligned per mode."""
    if cwd_mode not in {"program", "workdir"}:
        raise ValueError("cwd_mode must be program or workdir")
    workdir = Path(workdir).resolve()
    program = worker_runtime._mapgis_root() / "Program"
    child_cwd = program if cwd_mode == "program" else workdir
    code = r'''import ctypes,json,struct,sys
from pathlib import Path
from mapgis_mcp import worker_runtime as w
program=Path(sys.argv[1]); mode=sys.argv[2]
out={"cwd_mode":mode,"actual_cwd":str(Path.cwd()),"hr_coinitializeex":None,"cur_injected":"","results":[],"creatable":[],"dialogs_detected":[],"crashed":False,"error":None}
items=[("PntArea","815b7c63-500e-4d86-bffd-35677b9cec53","2ae04736-0bd6-43bc-b0eb-f3665c45f970"),("LinArea","c18776c2-9af5-4a6f-88c9-7f96f2e6ddf8","1f6c4870-83a1-4097-861d-348dafdb8be6"),("RegArea","6f5430c6-5a6d-4d4c-88c4-caffaff66af1","c4998416-dab4-4a86-8fe0-324bc01ca018"),("NetArea","6e94d263-d368-4b54-b25d-d9284dcff1b4",""),("TblArea","c398c95f-b378-455c-89f1-8404ca007df6",""),("MapGis","8cfa9957-4a0f-4986-8b8f-0e46cff871fe",""),("Analysis","9f9d6574-efb8-4470-9e6e-e33ebdbf3e50","ff7ebc59-b3b8-4ca6-9949-db5b934262eb")]
class G(ctypes.Structure): _fields_=[("a",ctypes.c_uint32),("b",ctypes.c_uint16),("c",ctypes.c_uint16),("d",ctypes.c_ubyte*8)]
def g(s):
 import uuid
 u=uuid.UUID(s); return G(u.time_low,u.time_mid,u.time_hi_version,(ctypes.c_ubyte*8).from_buffer_copy(u.bytes[8:]))
def rel(p):
 if p.value: ctypes.WINFUNCTYPE(ctypes.c_ulong,ctypes.c_void_p)(ctypes.cast(p,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0][2])(p)
refs=[]; libs={}
try:
 if struct.calcsize("P")!=4: raise RuntimeError("requires 32-bit process")
 ole=ctypes.WinDLL("ole32"); ole.CoInitializeEx.argtypes=[ctypes.c_void_p,ctypes.c_uint]; ole.CoInitializeEx.restype=ctypes.c_long
 hr=int(ole.CoInitializeEx(None,2)); out["hr_coinitializeex"]=hr
 basroot,meta=w._prepare_gis_env(program); ptr=int(basroot.rt_GetEnv()); cur=str(Path.cwd()).encode("mbcs").ljust(128,b"\0")[:128]; ctypes.memmove(ptr+0x100,cur,128); out["cur_injected"]=cur.split(b"\0",1)[0].decode("mbcs")
 k=ctypes.WinDLL("kernel32"); k.LoadLibraryW.argtypes=[ctypes.c_wchar_p]; k.LoadLibraryW.restype=ctypes.c_void_p; k.GetProcAddress.argtypes=[ctypes.c_void_p,ctypes.c_char_p]; k.GetProcAddress.restype=ctypes.c_void_p
 fi=g("00000001-0000-0000-C000-000000000046"); ui=g("00000000-0000-0000-C000-000000000046")
 for name,cls,iid in items:
  item={"coclass":name,"hr_getclassobject":None,"hr_getclassobject_hex":None,"hr_createinstance":None,"hr_createinstance_hex":None,"ptr_ok":False}; out["results"].append(item)
  dllname="MapGisMapCom.dll" if name=="MapGis" else "MapGisBasCom1.dll"; h=libs.get(dllname)
  if h is None: h=k.LoadLibraryW(str(program/dllname)); libs[dllname]=h
  if not h: continue
  addr=k.GetProcAddress(h,b"DllGetClassObject")
  if not addr: continue
  get=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.POINTER(G),ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(addr)
  c=g(cls); f=ctypes.c_void_p(); u=ctypes.c_void_p(); hr=int(get(ctypes.byref(c),ctypes.byref(fi),ctypes.byref(f))); item["hr_getclassobject"]=hr; item["hr_getclassobject_hex"]=f"0x{hr&0xffffffff:08X}"
  if hr==0 and f.value:
   refs.append(f); vt=ctypes.cast(f,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; ci=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(vt[3]); hr=int(ci(f,None,ctypes.byref(ui),ctypes.byref(u))); item["hr_createinstance"]=hr; item["hr_createinstance_hex"]=f"0x{hr&0xffffffff:08X}"
   if hr==0 and u.value:
    refs.append(u); item["ptr_ok"]=True
    if iid:
     uv=ctypes.cast(u,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; qi=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(uv[0]); p=ctypes.c_void_p(); hr=int(qi(u,ctypes.byref(g(iid)),ctypes.byref(p))); item["ptr_ok"]=hr==0 and bool(p.value)
     if p.value: refs.append(p)
   if item["ptr_ok"]: out["creatable"].append(name)
  out["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
except Exception as e: out["crashed"]=True; out["error"]=f"{type(e).__name__}: {e}"
finally:
 for p in reversed(refs):
  try: rel(p)
  except Exception: pass
 for h in libs.values():
  if h:
   try: ctypes.WinDLL("kernel32").FreeLibrary(ctypes.c_void_p(h))
   except Exception: pass
 out["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
print(json.dumps(out,ensure_ascii=False))'''
    result = {"cwd_mode": cwd_mode, "actual_cwd": str(child_cwd), "hr_coinitializeex": None,
              "cur_injected": "", "results": [], "creatable": [], "dialogs_detected": [],
              "crashed": False, "error": None}
    if not _dog_authorized():
        result.update(error="ERR_SDK_DONGLE_NOT_RUNNING")
        return result
    before = _dog_snapshot()
    try:
        result = _run_iworkarea_child(child_cwd, code, str(program), cwd_mode)
    except Exception as exc:
        result.update(crashed=True, error=f"{type(exc).__name__}: {exc}")
    after = _dog_snapshot()
    result["orphan_killed"] = sorted(set(after) - set(before))
    return result


@_dogserver_lifecycle
def probe_area_coclasses(workdir: Path, com_mode: str = "STA") -> dict:
    if com_mode not in {"STA", "MTA", "NONE"}:
        raise ValueError("com_mode must be STA, MTA, or NONE")
    modes = ("STA", "MTA") if com_mode == "STA" else (com_mode,)
    attempts = [_probe_area_coclasses_once(workdir, mode) for mode in modes]
    by_mode = {item["com_mode"]: item.get("creatable", []) for item in attempts}
    working = next((mode for mode in modes if by_mode.get(mode)), None)
    result = dict(attempts[0])
    result.update(attempts=attempts, creatable_by_mode=by_mode, working_mode=working)
    return result


def _probe_linarea_appendfile_once(workdir: Path, source: Path, com_mode: str) -> dict:
    """Load a disposable WL copy through ILinArea::AppendFile and verify source integrity."""
    workdir, source = Path(workdir).resolve(), Path(source).resolve()
    source.relative_to(workdir)
    original = _sha256(source)
    copy_dir = workdir / f".linarea-{uuid4().hex}"
    copy_dir.mkdir()
    copy_path = copy_dir / source.name
    shutil.copy2(source, copy_path)
    base = {"status": "failed", "clsid": "c18776c2-9af5-4a6f-88c9-7f96f2e6ddf8", "copy_path": str(copy_path), "com_mode": com_mode, "which_area": None,
            "source_sha256": original, "copy_sha256": original, "sha256_unchanged": False, "count_before": None,
            "appendfile": None, "count_after": None, "log_count": None, "file_name": None,
            "dialogs_detected": [], "crashed": False, "error": None}
    if not _dog_authorized():
        base.update(status="skipped", reason="ERR_SDK_DONGLE_NOT_RUNNING")
    else:
        # Native calls run in the established isolated x86 child; input paths are confined to workdir.
        code = r'''import ctypes,json,struct,sys
from pathlib import Path
from mapgis_mcp import worker_runtime as w
out={"count_before":None,"appendfile":None,"count_after":None,"log_count":None,"file_name":None,"dialogs_detected":[],"crashed":False,"error":None,"slib_dir":"","com_mode":sys.argv[3],"which_area":None}
class G(ctypes.Structure): _fields_=[("a",ctypes.c_uint32),("b",ctypes.c_uint16),("c",ctypes.c_uint16),("d",ctypes.c_ubyte*8)]
def g(s):
 import uuid
 u=uuid.UUID(s); return G(u.time_low,u.time_mid,u.time_hi_version,(ctypes.c_ubyte*8).from_buffer_copy(u.bytes[8:]))
def rel(p):
 if p.value: ctypes.WINFUNCTYPE(ctypes.c_ulong,ctypes.c_void_p)(ctypes.cast(p,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0][2])(p)
refs=[]; h=0
try:
 ole32=ctypes.WinDLL("ole32",use_last_error=True); ole32.CoInitializeEx.argtypes=[ctypes.c_void_p,ctypes.c_uint]; ole32.CoInitializeEx.restype=ctypes.c_long
 mode=sys.argv[3]
 if mode=="STA": hr_init=int(ole32.CoInitializeEx(None,0x2))
 elif mode=="MTA": hr_init=int(ole32.CoInitializeEx(None,0x0))
 else: hr_init=None
 out["hr_coinitializeex"]=hr_init; out["hr_coinitializeex_hex"]=None if hr_init is None else f"0x{hr_init&0xffffffff:08X}"
 if struct.calcsize("P")!=4: raise RuntimeError("requires 32-bit process")
 prog=Path(sys.argv[1]); _,meta=w._prepare_gis_env(prog); out["slib_dir"]=str(meta.get("slib_dir") or ""); k=ctypes.WinDLL("kernel32"); k.LoadLibraryW.argtypes=[ctypes.c_wchar_p]; k.LoadLibraryW.restype=ctypes.c_void_p; h=k.LoadLibraryW(str(prog/"MapGisBasCom1.dll"))
 if not h: raise OSError("LoadLibrary failed")
 addr=k.GetProcAddress(ctypes.c_void_p(h),b"DllGetClassObject"); get=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.POINTER(G),ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(addr); fi=g("00000001-0000-0000-C000-000000000046"); ui=g("00000000-0000-0000-C000-000000000046")
 areas=[("LinArea","c18776c2-9af5-4a6f-88c9-7f96f2e6ddf8","1f6c4870-83a1-4097-861d-348dafdb8be6",91),("PntArea","815b7c63-500e-4d86-bffd-35677b9cec53","2ae04736-0bd6-43bc-b0eb-f3665c45f970",94),("RegArea","6f5430c6-5a6d-4d4c-88c4-caffaff66af1","c4998416-dab4-4a86-8fe0-324bc01ca018",109)]
 chosen=None; errors=[]
 for area,clsid,iidstr,appslot in areas:
  f=ctypes.c_void_p(); u=ctypes.c_void_p(); p=ctypes.c_void_p(); cls=g(clsid); iid=g(iidstr)
  hr=int(get(ctypes.byref(cls),ctypes.byref(fi),ctypes.byref(f)))
  if hr: errors.append(area+" DllGetClassObject "+f"0x{hr&0xffffffff:08X}"); continue
  refs.append(f); fv=ctypes.cast(f,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; ci=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(fv[3]); hr=int(ci(f,None,ctypes.byref(ui),ctypes.byref(u)))
  if hr: errors.append(area+" CreateInstance "+f"0x{hr&0xffffffff:08X}"); continue
  refs.append(u); uv=ctypes.cast(u,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; qi=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(G),ctypes.POINTER(ctypes.c_void_p))(uv[0]); hr=int(qi(u,ctypes.byref(iid),ctypes.byref(p)))
  if hr: errors.append(area+" QueryInterface "+f"0x{hr&0xffffffff:08X}"); continue
  refs.append(p); chosen=(area,p,appslot); break
 if chosen is None: raise RuntimeError("No Area creatable: "+"; ".join(errors))
 area,p,appslot=chosen; out["which_area"]=area; vt=ctypes.cast(p,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]; countfn=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.POINTER(ctypes.c_long))(vt[40]); val=ctypes.c_long(); hr=int(countfn(p,ctypes.byref(val)))
 if hr: raise RuntimeError(f"count HRESULT 0x{hr&0xffffffff:08X}")
 out["count_before"]=val.value
 app=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_short))(vt[appslot]); rtl=ctypes.c_short(); hr=int(app(p,sys.argv[2],"","","",ctypes.byref(rtl))); out["appendfile"]={"hr":hr,"hr_hex":f"0x{hr&0xffffffff:08X}","rtl":int(rtl.value),"call_mode":"vtable"}
 val=ctypes.c_long(); countfn(p,ctypes.byref(val)); out["count_after"]=val.value
 out["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
except Exception as e: out["error"]=f"{type(e).__name__}: {e}"; out["crashed"]=True
finally:
 for p in reversed(refs):
  try: rel(p)
  except Exception: pass
 if h: ctypes.WinDLL("kernel32").FreeLibrary(ctypes.c_void_p(h))
 out["dialogs_detected"]+=w.detect_modal_dialogs(auto_dismiss=True)
print(json.dumps(out,ensure_ascii=False))'''
        try:
            native = _run_iworkarea_child(workdir, code, str(worker_runtime._mapgis_root() / "Program"), str(copy_path), com_mode)
            base.update(native)
            if base.get("appendfile") and base["appendfile"].get("hr") == 0 and base.get("count_after") is not None and base.get("count_before") is not None:
                if base["count_after"] > base["count_before"] or base["count_after"] > 0:
                    base["status"] = "loaded"
        except Exception as exc:
            base.update(crashed=True, error=f"{type(exc).__name__}: {exc}")
    base["copy_sha256"] = _sha256(copy_path)
    base["sha256_unchanged"] = base["source_sha256"] == _sha256(source) == base["copy_sha256"]
    shutil.rmtree(copy_dir, ignore_errors=True)
    return base


@_dogserver_lifecycle
def probe_linarea_appendfile(workdir: Path, source: Path, com_mode: str = "STA") -> dict:
    if com_mode not in {"STA", "MTA", "NONE"}:
        raise ValueError("com_mode must be STA, MTA, or NONE")
    modes = ("STA", "MTA") if com_mode == "STA" else (com_mode,)
    attempts = [_probe_linarea_appendfile_once(workdir, source, mode) for mode in modes]
    creatable = {item["com_mode"]: [item["which_area"]] if item.get("which_area") else [] for item in attempts}
    working = next((mode for mode in modes if creatable.get(mode)), None)
    result = dict(attempts[0])
    result.update(attempts=attempts, creatable_by_mode=creatable, working_mode=working)
    return result


def build_regions_native_vb(source: Path, target: Path, *, workdir: Path) -> dict:
    source, target, workdir = Path(source).resolve(), Path(target).resolve(), Path(workdir).resolve()
    source.relative_to(workdir)
    target.relative_to(workdir)
    if not target.parent.is_dir():
        raise FileNotFoundError(str(target.parent))
    if target.exists():
        raise FileExistsError(str(target))
    before = _sha256(source)
    stage = target.parent / f".{uuid4().hex}.wp.tmp"
    load_outcome, regask, dialogs = {}, {"attempts": [], "dialogs_detected": []}, []
    regfree_activation = None
    iworkarea_probe = probe_iworkarea_load(workdir, source)
    area_coclasses = probe_area_coclasses(workdir)
    linarea_appendfile = probe_linarea_appendfile(workdir, source)
    workarea_coclass = probe_workarea_coclass(workdir)
    area_limits = probe_area_limits(workdir)
    table_slots = probe_table_slots(workdir)
    type_code_probe = probe_open_with_type_code(workdir, source)
    noninteractive_probe = probe_noninteractive_load(workdir, source)
    dialogs.extend(noninteractive_probe.get("dialogs_detected", []))
    dialogs.extend(table_slots.get("dialogs_detected", []))
    init_workarea = probe_init_workarea_effect(workdir, source)
    dialogs.extend(init_workarea.get("dialogs_detected", []))
    link_list_state = probe_link_list_state(workdir, source)
    dialogs.extend(link_list_state.get("dialogs_detected", []))
    reason, failed_step, published = "ERR_LOAD_NO_SIDE_EFFECT", "open_or_load", False
    readback = {"ok": False, "lin_count": 0, "region_count": 0}
    try:
        load_outcome = probe_load_outcome(workdir, source)
        dialogs.extend(load_outcome.get("dialogs_detected", []))
        if noninteractive_probe.get("dialog_leak"):
            reason, failed_step = "ERR_DIALOG_LEAK", "dialog_cleanup"
        elif dialogs:
            reason, failed_step = "ERR_MODAL_DIALOG_BLOCKED", "open_or_load"
        elif not table_slots.get("crashed_any") and not table_slots.get("table_base_nonnull"):
            reason, failed_step = "ERR_TABLE_SLOTS_EMPTY: table_base is null", "table_slots"
        elif not table_slots.get("crashed_any") and not table_slots.get("any_slot_positive"):
            reason, failed_step = "ERR_TABLE_SLOT_NOT_ACTIVE: no positive slot word", "table_slot_activation"
        elif not (link_list_state.get("criterion_A_link_built")
                  and link_list_state.get("is_open_ret")
                  and not link_list_state.get("crashed_any")):
            reason = ("ERR_NO_NONINTERACTIVE_ENTRY: no candidate produced a noninteractive link"
                      if noninteractive_probe.get("noninteractive_working_entry") is None
                      else "ERR_LOAD_NO_SIDE_EFFECT")
            failed_step = "open_or_load"
        else:
            # Regask signatures remain isolated in the established probing path.
            regask = probe_regask_signatures(workdir, source, 0, "handle")
            dialogs.extend(regask.get("dialogs_detected", []))
            selected = next((a for a in regask.get("attempts", [])
                             if a.get("symbol") == "bRegAskLinToArea" and a.get("ret")
                             and not a.get("crashed")), None)
            reason = "ERR_REGASK_NO_NONZERO_RETURN" if selected is None else "ERR_BSAVEFILEAS_FAILED"
            failed_step = "regask" if selected is None else "save_as"
            # The established native build helper needs a return-code prerequisite; do not
            # publish unless its staging side effect is independently verified.
            if selected is not None:
                matrix = probe_open_load_matrix(workdir, source)
                combination = matrix.get("working_combination") or {"mode": 0, "load_form": "handle"}
                directory, copied = _copy_probe_source(workdir, source)
                try:
                    native = _run_vb_probe(directory, {
                        "action": "matrix", "source": str(copied), **combination,
                        "stage": str(stage),
                        "regask": {"symbol": selected["symbol"], "args": selected["args_template"]},
                    })
                    dialogs.extend(native.get("dialogs", []))
                finally:
                    shutil.rmtree(directory, ignore_errors=True)
                if stage.is_file() and stage.stat().st_size > 0 and not dialogs:
                    from pymapgis.reader import Reader
                    reader = Reader(str(stage))
                    readback = {"ok": True, "lin_count": int(reader.lin_count),
                                "region_count": int(reader.region_count)}
                    os.replace(stage, target)
                    published, failed_step = True, None
                    reason = None if readback["region_count"] else "ERR_TOPO_ENTRY_NOT_RELEASED"
    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}"
    finally:
        stage.unlink(missing_ok=True)
        unresolved_dialogs = [d for d in dialogs if not d.get("dismissed")]
        try:
            assert not [d for d in dialogs if not d.get("dismissed")]
        except AssertionError as exc:
            raise RuntimeError("ERR_DIALOG_LEAK") from exc
    after = _sha256(source)
    if after != before:
        raise RuntimeError("source SHA-256 changed during native build")
    return {
        "status": "success" if published and readback["region_count"] > 0 else "failed",
        "reason": reason, "failed_step": failed_step, "source": str(source), "target": str(target),
        "source_sha256_before": before, "source_sha256_after": after,
        "target_exists": target.exists(), "target_size": target.stat().st_size if target.exists() else 0,
        "readback": readback, "staging_residue": [str(stage)] if stage.exists() else [],
        "dialogs_detected": dialogs, "vb_steps": [], "slib_dir": "", "slib_dir_after_dll_load": "",
        "rt_loadenv_patch": {}, "open_load_matrix": {}, "regask_attempts": regask.get("attempts", []),
        "load_outcome": load_outcome, "return_semantics_guess": load_outcome.get("return_semantics_guess", "unknown"),
        "init_workarea": init_workarea, "link_list_state": link_list_state,
        "area_limits": area_limits, "table_slots": table_slots,
        "type_code_probe": type_code_probe, "noninteractive_probe": noninteractive_probe,
        "regfree_activation": regfree_activation, "iworkarea_probe": iworkarea_probe,
        "workarea_coclass": workarea_coclass,
        "area_coclasses": area_coclasses, "linarea_appendfile": linarea_appendfile,
    }



def _table_probe_child(payload: dict, report_path: str) -> None:
    """Checkpoint real table/linked-list reads in one disposable non-NX x86 child."""
    result = {"dialogs": [], "crashed": False, "steps": [],
              "failed_step": "initialization"}
    report = Path(report_path)
    checkpoint = report.with_suffix(".writing")

    def flush() -> None:
        checkpoint.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        os.replace(checkpoint, report)

    def check_dialogs() -> None:
        current = worker_runtime.detect_modal_dialogs(auto_dismiss=True)
        result["dialogs"].extend(d for d in current if d not in result["dialogs"])
        flush()
        if current:
            raise RuntimeError("ERR_MODAL_DIALOG_BLOCKED")

    def invoke(symbol: str, *args: int) -> int:
        check_dialogs()
        result["failed_step"] = symbol
        flush()
        value = int(getattr(dll, symbol)(*args))
        check_dialogs()
        return value

    def links() -> dict:
        return {"link_head": ctypes.c_uint32.from_address(base + 0x8D898).value,
                "cache_id": ctypes.c_uint16.from_address(base + 0x8C2C8).value,
                "cache_node": ctypes.c_uint32.from_address(base + 0x8D8A0).value}

    def slots(count: int) -> dict:
        capacity = ctypes.c_uint16.from_address(base + 0x8D878).value
        table = ctypes.c_uint32.from_address(base + 0x8D8A4).value
        # NULL has no readable slots: [] is an observation, not eight invented zeros.
        words = [ctypes.c_int16.from_address(table + i * 0xDA).value
                 for i in range(count)] if table else []
        return {"capacity": capacity, "table_base": table,
                "link_head": links()["link_head"], "slot_words": words}

    try:
        flush()
        if struct.calcsize("P") != 4:
            raise RuntimeError("requires 32-bit process")
        check_dialogs()
        program = Path(os.environ.get("MAPGIS_HOME", r"D:\GIS\mapgis67")) / "Program"
        basroot, env = worker_runtime._prepare_gis_env(program)
        ext = ctypes.WinDLL(str(program / "BaseExt.dll"))
        bas60 = ctypes.WinDLL(str(program / "bas60.dll"))
        base = int(bas60._handle)
        dll = ctypes.WinDLL(str(program / "vbW60Area.dll"))
        slib = ctypes.string_at(int(basroot.rt_GetEnv()) + 0x200, 128).split(b"\0", 1)[0].decode("gb18030")
        if (not env["rt_loadenv_patch"].get("patched")
                or Path(env["slib_dir"]).resolve() != (program.parent / "Slib").resolve()
                or Path(slib).resolve() != (program.parent / "Slib").resolve()):
            raise RuntimeError("rt_LoadEnv/GISENV/Slib validation failed")
        result["bas60_base"] = f"0x{base:08X}"
        for name in ("bInitWorkArea", "bLoadFile", "bIsOpenArea", "bIsAreaEmpty", "bGetAreaNumber"):
            f = getattr(dll, name)
            f.argtypes = [ctypes.c_int32]
            f.restype = ctypes.c_int32
        dll.bOpenArea.argtypes = [ctypes.c_int32, ctypes.c_int16]
        dll.bOpenArea.restype = ctypes.c_int32
        result["before_init"] = slots(8)
        flush()
        result["init_ret"] = invoke("bInitWorkArea", 0)
        result["after_init"] = slots(8)
        flush()
        if payload["action"] == "type_code":
            result.update(arg1=payload["arg1"], arg2=payload["arg2"])
            result.update(slots(4))
            # Static evidence: ordinal 12, RVA 0x16960, activates a slot at +0x16AA6.
            if not any(w > 0 for w in result["slot_words"]):
                result["activation_ret"] = invoke("bInitWorkArea", 0)
                result.update(slots(4))
                if not any(w > 0 for w in result["slot_words"]):
                    result["reason"] = "ERR_TABLE_SLOT_NOT_ACTIVE"
                    result["activation_note"] = "bInitWorkArea 激活后仍无正槽位；需要先发现表项激活入口"
            flush()
            result["open_ret"] = invoke("bOpenArea", payload["arg1"], payload["arg2"])
            result.update(links())
            result["link_built"] = result["link_head"] != 0
            flush()
            handle = result["open_ret"]
            result["is_open_ret"] = invoke("bIsOpenArea", handle)
            flush()
            result["is_empty_ret"] = invoke("bIsAreaEmpty", handle)
            flush()
            if result["link_built"] and result["is_open_ret"]:
                result["load_ret"] = invoke("bLoadFile", handle)
                flush()
                result["after_load"] = {**links(),
                                        "is_open_ret": invoke("bIsOpenArea", handle),
                                        "is_empty_ret": invoke("bIsAreaEmpty", handle),
                                        "area_number": invoke("bGetAreaNumber", handle)}
                flush()
        result["failed_step"] = None
    except Exception as exc:
        result.update(reason=f"{type(exc).__name__}: {exc}", crashed=isinstance(exc, OSError))
    finally:
        current = _dismiss_all_owned_dialogs()
        result["dialogs"].extend(d for d in current if d not in result["dialogs"])
        flush()


@_dogserver_lifecycle
def probe_table_slots(workdir: Path) -> dict:
    """Read eight slot words before/after init in a fresh non-NX x86 process."""
    native = _run_vb_probe(Path(workdir).resolve(), {"action": "table_slots"})
    before, after = native.get("before_init"), native.get("after_init")
    words = (after or {}).get("slot_words", [])
    result = {
        "bas60_base": native.get("bas60_base"),
        "before_init": before, "after_init": after,
        "init_ret": native.get("init_ret"),
        "table_base_nonnull": bool((after or {}).get("table_base")),
        "any_slot_positive": any(word > 0 for word in words),
        "dialogs_detected": native.get("dialogs", []),
        "crashed_any": bool(native.get("crashed") or native.get("reason")),
    }
    if native.get("reason"):
        result["error"] = native["reason"]
    return result


@_dogserver_lifecycle
def probe_open_with_type_code(workdir: Path, source: Path) -> dict:
    """Try file type codes 0 (.WL)/2 (.WP), not modes; six independent children."""
    workdir, source = Path(workdir).resolve(), Path(source).resolve()
    source.relative_to(workdir)
    before = _sha256(source)
    result = {"attempts": [], "working_combination": None, "criterion_link_built": False,
              "dialogs_detected": [], "crashed_any": False}
    for arg2 in (0, 2):
        for arg1 in (0, 1, 0x100):
            directory, copied = _copy_probe_source(workdir, source)
            try:
                native = _run_vb_probe(directory, {"action": "type_code", "source": str(copied),
                                                   "arg1": arg1, "arg2": arg2})
                item = {key: native.get(key) for key in (
                    "capacity", "table_base", "slot_words", "open_ret", "link_head",
                    "cache_id", "cache_node", "is_open_ret", "is_empty_ret", "load_ret")}
                item.update(arg1=arg1, arg2=arg2, link_built=bool(native.get("link_built")),
                            crashed=bool(native.get("crashed") or (native.get("reason")
                                         and native.get("reason") != "ERR_TABLE_SLOT_NOT_ACTIVE")),
                            dialogs=native.get("dialogs", []))
                for key in ("after_load", "reason", "activation_ret", "activation_note"):
                    if key in native:
                        item[key] = native[key]
                result["attempts"].append(item)
                result["criterion_link_built"] |= item["link_built"]
                result["crashed_any"] |= item["crashed"]
                result["dialogs_detected"].extend(d for d in item["dialogs"]
                                                   if d not in result["dialogs_detected"])
                if item["link_built"] and item["is_open_ret"] not in (None, 0):
                    if result["working_combination"] is None:
                        result["working_combination"] = {"arg1": arg1, "arg2": arg2}
            finally:
                shutil.rmtree(directory)
                if _sha256(source) != before:
                    raise RuntimeError("source SHA-256 changed during type-code probe")
    return result


@_dogserver_lifecycle
def probe_area_limits(workdir: Path) -> dict:
    """Read bas60 area globals in four isolated non-NX x86 children."""
    repo_src = Path(__file__).resolve().parents[1]
    offsets = {"area_limit_sub878": 0x8D878, "area_limit_6d878": 0x8D86D,
               "table_base_8D8A4": 0x8D8A4, "link_head_8D898": 0x8D898,
               "cache_id_8C2C8": 0x8C2C8, "cache_node_8D8A0": 0x8D8A0}
    trials, dialogs, crashed = [], [], False
    code = r'''import ctypes,json,struct,time
from pathlib import Path
from mapgis_mcp import worker_runtime as w
arg=int(ARG); r={"samples":{},"dialog_detected":[]}
try:
 if struct.calcsize("P")!=4: raise RuntimeError("requires 32-bit process")
 program=Path(__import__('os').environ.get("MAPGIS_HOME",r"D:\\GIS\\mapgis67"))/"Program"
 basroot,env=w._prepare_gis_env(program)
 def rd(base): return {"area_limit_sub878":ctypes.c_uint16.from_address(base+0x8D878).value,"area_limit_6d878":ctypes.c_uint16.from_address(base+0x8D86D).value,"table_base_8D8A4":ctypes.c_uint32.from_address(base+0x8D8A4).value,"link_head_8D898":ctypes.c_uint32.from_address(base+0x8D898).value,"cache_id_8C2C8":ctypes.c_uint16.from_address(base+0x8C2C8).value,"cache_node_8D8A0":ctypes.c_uint32.from_address(base+0x8D8A0).value}
 bas=ctypes.WinDLL(str(program/'bas60.dll')); r['bas60_base']=int(bas._handle); base=r['bas60_base']; r['samples']['after_rt_loadenv']=rd(base); r['samples']['after_load_bas60']=rd(base)
 d=ctypes.WinDLL(str(program/'vbW60Area.dll')); r['samples']['after_load_vbarea']=rd(base); d.bInitWorkArea.argtypes=[ctypes.c_int32]; d.bInitWorkArea.restype=ctypes.c_int32
 r['init_ret']=int(d.bInitWorkArea(arg)); r['after_init']=rd(base); r['samples']['after_init_'+str(arg)]=r['after_init']; time.sleep(.05); r['after_settle']=rd(base); r['samples']['after_settle_'+str(arg)]=r['after_settle']
 r['slib_dir']=env.get('slib_dir'); r['rt_loadenv_patch']=env.get('rt_loadenv_patch'); r['dialog_detected']=w.detect_modal_dialogs(auto_dismiss=True)
except BaseException as e:r['error']=type(e).__name__+': '+str(e);r['crashed']=True
print(json.dumps(r))'''
    for init_arg in (0, 1, 10, 100):
        exe, env = _child_env(repo_src)
        done = subprocess.run([str(exe), "-X", "utf8", "-c", code.replace("ARG", str(init_arg))],
                              cwd=str(Path(workdir).resolve()), env=env, capture_output=True,
                              text=True, timeout=60)
        try: item=json.loads(done.stdout.splitlines()[-1])
        except Exception: item={"error":(done.stderr or done.stdout)[-2000:],"crashed":True}
        trials.append({"init_arg":init_arg,"init_ret":item.get("init_ret"),
                       "after_load_vbarea":item.get("samples",{}).get("after_load_vbarea"),
                       "after_init":item.get("after_init"),"after_settle":item.get("after_settle"),
                       "samples":item.get("samples",{}),"bas60_base":item.get("bas60_base"),"error":item.get("error")})
        crashed |= bool(item.get("crashed") or done.returncode)
        dialogs.extend(item.get("dialog_detected",[]))
    first=next((t for t in trials if t.get("samples")),{})
    return {"bas60_base":hex(first.get("bas60_base",0)),
            "offsets":{k:hex(v) for k,v in offsets.items()},"init_trials":trials,
            "dialog_detected":dialogs,"crashed_any":crashed}


@_dogserver_lifecycle
def probe_open_with_legal_mode(workdir: Path, source: Path) -> dict:
    """Try legal modes after independently initializing each eligible area limit."""
    area=probe_area_limits(workdir); attempts=[]
    for trial in area["init_trials"]:
        after=trial.get("after_init") or {}; limit=after.get("area_limit_sub878",0)
        if limit < 1: continue
        for mode in dict.fromkeys((1,limit)):
            directory,copied=_copy_probe_source(Path(workdir),Path(source))
            result={"init_arg":trial["init_arg"],"mode":mode,"limit":limit}
            try:
                native=_run_vb_probe(directory,{"action":"matrix","source":str(copied),"mode":mode,"load_form":"handle"})
                result.update(open_ret=_vb_step(native,"open").get("ret"),vb_steps=native.get("steps",[]),
                              dialogs=native.get("dialogs",[]),crashed=native.get("crashed",False))
                attempts.append(result)
            finally: shutil.rmtree(directory,ignore_errors=True)
    return {"area_limits":area,"attempts":attempts,"dialog_detected":area.get("dialog_detected",[]),"crashed_any":area.get("crashed_any",False)}


_OPENAREA_WITH_PREINIT_SYMBOLS = {
    "ctor": "??0C60_WorkArea@@QAE@XZ",
    "openarea": "?_OpenArea@C60_WorkArea@@QAEFFFF@Z",
    "loadafile": "?_LoadAFile@C60_WorkArea@@QAEFPAD000@Z",
    "saveafile": "?_SaveAFile@C60_WorkArea@@QAEFPAD000@Z",
    "getlinum": "?_GetLinNum@C60_WorkArea@@QAEFPAJ0@Z",
}


def _r30_state(call_thiscall, procs, kernel, bas60, area, buf):
    arc_address = kernel.GetProcAddress(ctypes.c_void_p(bas60._handle), ctypes.c_char_p(849))
    vb_address = kernel.GetProcAddress(ctypes.c_void_p(area._handle), ctypes.c_char_p(298))
    if not arc_address or not vb_address:
        raise OSError("r30 arc getter ordinal unavailable")
    lin_num, lin_total = ctypes.c_long(), ctypes.c_long()
    reg_num, reg_total = ctypes.c_long(), ctypes.c_long()
    lin_ret = int(call_thiscall(procs["getlinum"], ctypes.c_short,
                              [ctypes.POINTER(ctypes.c_long)] * 2,
                              (ctypes.byref(lin_num), ctypes.byref(lin_total))))
    reg_ret = int(call_thiscall(procs["getregnum"], ctypes.c_short,
                              [ctypes.POINTER(ctypes.c_long)] * 2,
                              (ctypes.byref(reg_num), ctypes.byref(reg_total))))
    arc_num = int(call_thiscall(int(arc_address), ctypes.c_long, [], ()))
    ai = ctypes.c_uint16.from_buffer(buf, 0x0E).value
    vb_arc_num = int(ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_short)(vb_address)(ai))
    return {"lin_num": lin_num.value, "lin_total": lin_total.value,
            "arc_num": arc_num, "vb_arc_num": vb_arc_num,
            "arc_getters_agree": arc_num == vb_arc_num,
            "reg_num": reg_num.value, "reg_total": reg_total.value,
            "lin_ret": lin_ret, "reg_ret": reg_ret,
            "obj_0xACD": ctypes.c_uint8.from_buffer(buf, 0xACD).value}


def _r30_loaded_operation(out, report_path, options, call_thiscall, procs,
                          kernel, bas60, area, buf, this_ptr, topo):
    states = out.setdefault("r30_states", {})
    saves = out.setdefault("r30_saves", {})

    def checkpoint():
        destination = Path(report_path)
        temporary = destination.with_name("." + destination.name + ".tmp")
        try:
            temporary.write_text(json.dumps(out, ensure_ascii=True, indent=2), encoding="utf-8")
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)

    def state(name):
        out["active_step"] = name
        checkpoint()
        states[name] = _r30_state(call_thiscall, procs, kernel, bas60, area, buf)
        checkpoint()

    def invoke(name, ordinal, arguments):
        out["active_step"] = name
        out[name] = {"args": arguments, "ret": None}
        checkpoint()
        address = kernel.GetProcAddress(ctypes.c_void_p(topo._handle), ctypes.c_char_p(ordinal))
        if not address:
            raise OSError(f"Topo60 ordinal {ordinal} unavailable")
        out[name]["ret"] = int(ctypes.WINFUNCTYPE(
            ctypes.c_int32, *([ctypes.c_uint32] * len(arguments)))(address)(*arguments))
        state(name)

    def save(name, existing=None):
        published = Path(report_path).parent / (name + ".wp")
        staging = published.with_name("." + published.name + ".staging.wp")
        item = {"ret": None, "path": str(published)}
        saves[name] = item
        out["active_step"] = name
        if existing:
            shutil.copy2(existing, staging)
            item["before_size"] = staging.stat().st_size
            item["before_sha256"] = _sha256(staging)
        checkpoint()
        try:
            item["ret"] = int(call_thiscall(procs["saveafile"], ctypes.c_short,
                [ctypes.c_char_p] * 4, (str(staging).encode("gb18030"), b"", b"", b"")))
            item["size"] = staging.stat().st_size if staging.is_file() else 0
            item["sha256"] = _sha256(staging) if staging.is_file() else None
            if existing:
                item["changed"] = item["before_sha256"] != item["sha256"]
            try:
                from pymapgis.reader import Reader
                reader = Reader(str(staging))
                item["readback"] = {"ok": True, "lin_count": int(reader.lin_count),
                                    "region_count": int(reader.region_count)}
            except Exception as exc:
                item["readback"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            if item["size"] > 0:
                os.replace(staging, published)
            item["generated"] = bool(item["size"] > 0 and item["readback"]["ok"])
        finally:
            staging.unlink(missing_ok=True)
            checkpoint()

    pointer = int(this_ptr.value)
    ai = ctypes.c_uint16.from_buffer(buf, 0x0E).value
    state("load")
    invoke("autolink", 36, [0, ai, ai, 0, 0, 0])
    save("after_autolink")
    invoke("topo", 20, [pointer, 0, 0, 0])
    invoke("topocheck", 6, [pointer, ai])
    for name, reference in (("automake_a", bytes(32)),
                            ("automake_b", struct.pack("<dd", 0.0, 0.0))):
        point = ctypes.create_string_buffer(reference, len(reference))
        output = ctypes.create_string_buffer(256)
        invoke(name, 19, [pointer, ctypes.addressof(point), 0, 0, ctypes.addressof(output), 0])
        out[name]["p2_hex"] = point.raw.hex()
        out[name]["p5_first_32_hex"] = output.raw[:32].hex()
        checkpoint()
    save("after_automake")
    if options.get("r30_wp_target"):
        save("existing_wp_target", options["r30_wp_target"])
    out["active_step"] = None
    checkpoint()


def _r24_loaded_operation(out, report_path, source_path, operation, options,
                          call, procs, kernel, bas60, area, buf, this_ptr, topo):
    def checkpoint():
        Path(report_path).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")

    def snapshot():
        path = Path(source_path)
        return {"size": path.stat().st_size, "sha256": _sha256(path)}

    if operation == "savefile_baseline":
        out["copy_before"] = snapshot()
        for name, symbol in (("savefile", "?_SaveFile@C60_WorkArea@@QAEFXZ"),):
            out["active_step"] = name
            out[name] = {"ret": None, "error": None, "crashed": False}
            checkpoint()
            try:
                address = kernel.GetProcAddress(ctypes.c_void_p(bas60._handle), symbol.encode("ascii"))
                if not address:
                    raise OSError(f"GetProcAddress failed: {symbol}")
                if int(address) - bas60._handle != 0x3950:
                    raise RuntimeError("unexpected _SaveFile RVA")
                out[name]["ret"] = int(call(int(address), ctypes.c_short, [], ()))
            except Exception as exc:
                out[name]["error"] = f"{type(exc).__name__}: {exc}"
                out[name]["crashed"] = isinstance(exc, OSError)
            out[name]["after"] = snapshot()
            previous = out["copy_before"] if name == "savefile" else out["savefile"]["after"]
            out[name]["changed"] = out[name]["after"] != previous
            checkpoint()
        out["active_step"] = None
        return

    ai = ctypes.c_uint16.from_buffer(buf, 0x0E).value

    def record_obj_step(name):
        value = ctypes.c_uint8.from_buffer(buf, 0x0ACD).value
        out.setdefault("obj_0xACD_after_steps", {})[name] = value
        return value

    if options.get("r31_sequence") or options.get("r30_sequence"):
        return _r30_loaded_operation(out, report_path, options, call, procs,
                                     kernel, bas60, area, buf, this_ptr, topo)

    if options.get("topocheck_only"):
        arguments = [int(this_ptr.value), ai if options["topocheck_ai"] else 0]
        out["active_step"] = "topocheck"
        out["topocheck"] = {"args": arguments, "ret": None}
        checkpoint()
        address = kernel.GetProcAddress(ctypes.c_void_p(topo._handle), ctypes.c_char_p(6))
        if not address or int(address) - topo._handle != 0xD020:
            raise RuntimeError("unexpected Topo60 ordinal 6 RVA")
        out["topocheck"]["ret"] = int(ctypes.WINFUNCTYPE(
            ctypes.c_int32, ctypes.c_uint32, ctypes.c_uint32)(address)(*arguments))
        out["active_step"] = None
        checkpoint()
        return
    if options.get("r29_sequence"):
        pointer = int(this_ptr.value)
        out["matrix_case"] = "C"
        out["ai"] = ai

        def invoke_topo(name, ordinal, arguments):
            item = {"args": arguments, "ret": None, "crashed": False, "error": None}
            out[name] = item
            out["active_step"] = name
            checkpoint()
            try:
                address = kernel.GetProcAddress(ctypes.c_void_p(topo._handle), ctypes.c_char_p(ordinal))
                if not address:
                    raise OSError(f"GetProcAddress ordinal {ordinal} failed")
                expected_rva = {36: 0xFA20, 20: 0xF900, 6: 0xD020, 19: 0x1A6F0}[ordinal]
                item["rva"] = int(address) - topo._handle
                if item["rva"] != expected_rva:
                    raise RuntimeError(f"unexpected Topo60 ordinal {ordinal} RVA")
                item["ret"] = int(ctypes.WINFUNCTYPE(
                    ctypes.c_int32, *([ctypes.c_uint32] * len(arguments)))(address)(*arguments))
            except Exception as exc:
                item["crashed"] = isinstance(exc, OSError)
                item["error"] = f"{type(exc).__name__}: {exc}"
            finally:
                item["obj_0xACD_after"] = record_obj_step(name)
                out["active_step"] = None
                checkpoint()
            return item

        autolink = invoke_topo("autolinklin", 36, [0, ai, ai, 0, 0, 0])
        num, total = ctypes.c_long(0), ctypes.c_long(0)
        call(procs["getlinum"], ctypes.c_short, [ctypes.POINTER(ctypes.c_long)] * 2,
             (ctypes.byref(num), ctypes.byref(total)))
        autolink["lin_num_after"] = num.value

        invoke_topo("topo", 20, [pointer, 0, 0, 0])
        invoke_topo("topocheck", 6, [pointer, ai])

        p2 = ctypes.create_string_buffer(32)
        p5 = ctypes.create_string_buffer(256)
        automake_arguments = [pointer, ctypes.addressof(p2), 0, 0,
                              ctypes.addressof(p5), 0]
        automake = invoke_topo("automakeregion", 19, automake_arguments)
        automake["attempts"] = [{"args": automake_arguments, "ret": automake["ret"],
                                 "p2_hex": p2.raw.hex(), "p5_first_32_hex": p5.raw[:32].hex()}]
        if automake["ret"] == 0:
            automake["initial_ret"] = automake["ret"]
            struct.pack_into("<4i", p2, 0,
                             ctypes.c_uint16.from_buffer(buf, 4).value,
                             ctypes.c_uint16.from_buffer(buf, 6).value, ai, 0)
            retry_arguments = [pointer, ctypes.addressof(p2), 0, 0,
                               ctypes.addressof(p5), 0]
            retry = invoke_topo("automakeregion_retry_filled", 19, retry_arguments)
            automake["retry_ret"] = retry["ret"]
            automake["ret"] = retry["ret"]
            automake["attempts"].append({"args": retry_arguments, "ret": retry["ret"],
                                         "p2_hex": p2.raw.hex(),
                                         "p5_first_32_hex": p5.raw[:32].hex()})
        automake["final_ret"] = automake["ret"]

        out["active_step"] = "getregnum"
        checkpoint()
        region_count, region_total = ctypes.c_long(0), ctypes.c_long(0)
        out["getregnum_ret"] = int(call(
            procs["getregnum"], ctypes.c_short,
            [ctypes.POINTER(ctypes.c_long)] * 2,
            (ctypes.byref(region_count), ctypes.byref(region_total))))
        out["reg_num_after"], out["reg_total_after"] = region_count.value, region_total.value
        automake["reg_num_after"] = region_count.value
        record_obj_step("getregnum")
        checkpoint()

        staging = Path(report_path).parent / ".regions.staging.wp"
        out["saveafile"] = {"ret": None, "path": str(staging), "size": 0,
                            "generated": False, "error": None}
        out["active_step"] = "saveafile"
        checkpoint()
        try:
            out["saveafile"]["ret"] = int(call(
                procs["saveafile"], ctypes.c_short, [ctypes.c_char_p] * 4,
                (str(staging).encode("gb18030"), b"", b"", b"")))
            out["saveafile"]["size"] = staging.stat().st_size if staging.is_file() else 0
            if out["saveafile"]["size"] > 0:
                published = staging.with_name("regions.wp")
                os.replace(staging, published)
                out["saveafile"].update(path=str(published), generated=True)
        except Exception as exc:
            out["saveafile"]["error"] = f"{type(exc).__name__}: {exc}"
            out["saveafile"]["crashed"] = isinstance(exc, OSError)
        finally:
            out["saveafile"]["obj_0xACD_after"] = record_obj_step("saveafile")
            if staging.exists():
                staging.unlink()
            out["active_step"] = None
            checkpoint()
        return
    structure = ctypes.create_string_buffer(32)
    if options["struct_variant"] == "this_fields":
        struct.pack_into("<4i", structure, 0, ctypes.c_uint16.from_buffer(buf, 4).value,
                         ctypes.c_uint16.from_buffer(buf, 6).value, ai, 0)
    elif options["struct_variant"] == "ones":
        struct.pack_into("<4i", structure, 0, 1, 1, ai, 0)
    output = ctypes.create_string_buffer(256)
    pointer = int(this_ptr.value)
    out["matrix_case"] = options.get("matrix_case")
    autolink_args = [
        pointer if value == "this" else ai if value == "ai" else value
        for value in options.get("autolink_args", [0, 0, "ai", 0, 0, 0])
    ]
    out["ai"] = ai
    definitions = (
        ("autolinklin", 36, autolink_args),
        ("topo", 20, [pointer, 0, 0, 0]),
        ("topocheck", 6, [pointer, ai if options.get("topocheck_ai", True) else 0]),
        ("automakeregion", 19, [pointer, ctypes.addressof(structure),
                                ai if options.get("arg3_ai") else 0, 0,
                                ctypes.addressof(output), options.get("arg6", 0)]),
    )
    for name, ordinal, arguments in definitions:
        if name != "autolinklin" and (out["autolinklin"].get("ret") or 0) <= 0:
            out[name] = {"args": arguments, "ret": None, "crashed": False,
                         "error": "skipped: AutoLinkLine.ret <= 0"}
            continue
        item = {"args": arguments, "ret": None, "crashed": False, "error": None}
        if name == "autolinklin":
            item["lin_num_after"] = None
        if name == "automakeregion":
            item.update(struct_variant=options["struct_variant"], out_first_32_hex=output.raw[:32].hex())
        out[name] = item
        out["active_step"] = name
        checkpoint()
        try:
            address = kernel.GetProcAddress(ctypes.c_void_p(topo._handle), ctypes.c_char_p(ordinal))
            if not address:
                raise OSError(f"GetProcAddress ordinal {ordinal} failed")
            expected_rva = {36: 0xFA20, 20: 0xF900, 6: 0xD020, 19: 0x1A6F0}[ordinal]
            item["rva"] = int(address) - topo._handle
            if item["rva"] != expected_rva:
                raise RuntimeError(f"unexpected Topo60 ordinal {ordinal} RVA")
            item["ret"] = int(ctypes.WINFUNCTYPE(ctypes.c_int32, *([ctypes.c_uint32] * len(arguments)))(address)(*arguments))
            if name == "autolinklin":
                num, total = ctypes.c_long(0), ctypes.c_long(0)
                call(procs["getlinum"], ctypes.c_short, [ctypes.POINTER(ctypes.c_long)] * 2,
                     (ctypes.byref(num), ctypes.byref(total)))
                item["lin_num_after"] = num.value
        except Exception as exc:
            item["crashed"] = isinstance(exc, OSError)
            item["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            if name == "automakeregion":
                item["out_first_32_hex"] = output.raw[:32].hex()
            checkpoint()
    out["active_step"] = "getregnum"
    checkpoint()
    num, total = ctypes.c_long(0), ctypes.c_long(0)
    out["getregnum_ret"] = int(call(procs["getregnum"], ctypes.c_short,
                                    [ctypes.POINTER(ctypes.c_long)] * 2,
                                    (ctypes.byref(num), ctypes.byref(total))))
    out["reg_num_after"], out["reg_total_after"] = num.value, total.value
    out["automakeregion"]["reg_num_after"] = num.value
    out["active_step"] = "bGetAreaNumber"
    checkpoint()
    number = area.bGetAreaNumber
    number.argtypes, number.restype = [ctypes.c_short], ctypes.c_short
    out["area_number_after"] = int(number(ai))
    staging = Path(report_path).parent / ".regions.staging.wp"
    out["saveafile"] = {"ret": None, "path": str(staging), "size": 0,
                        "generated": False, "error": None}
    out["active_step"] = "saveafile"
    checkpoint()
    out["saveafile"]["ret"] = int(call(procs["saveafile"], ctypes.c_short,
                                       [ctypes.c_char_p] * 4,
                                       (str(staging).encode("gb18030"), b"", b"", b"")))
    out["saveafile"]["size"] = staging.stat().st_size if staging.is_file() else 0
    if out["saveafile"]["size"] > 0:
        published = staging.with_name("regions.wp")
        os.replace(staging, published)
        out["saveafile"].update(path=str(published), generated=True)
        try:
            from pymapgis.reader import Reader
            reader = Reader(str(published))
            out["pymapgis_readback"] = {"ok": True, "lin_count": int(reader.lin_count),
                                       "region_count": int(reader.region_count)}
        except Exception as exc:
            out["pymapgis_readback"] = {"ok": False, "lin_count": 0, "region_count": 0,
                                       "error": f"{type(exc).__name__}: {exc}"}
    elif staging.exists():
        staging.unlink()
    out["active_step"] = None
    checkpoint()


def _r24_attempt(workdir: Path, source: Path, operation: str, options: dict) -> dict:
    attempt_dir = Path(tempfile.mkdtemp(prefix="r24-", dir=workdir))
    copy_path = attempt_dir / source.name
    shutil.copy2(source, copy_path)
    report = attempt_dir / "result.json"
    exe, env = _child_env(Path(__file__).resolve().parents[1])
    code = ("from mapgis_mcp.p1_region_build import _openarea_preinit_child; "
            f"_openarea_preinit_child({str(report)!r}, {str(copy_path)!r}, 0, {operation!r}, {options!r})")
    dialogs = []
    failure = None
    returncode = None
    with (attempt_dir / "stdout.txt").open("w", encoding="utf-8") as stdout, (attempt_dir / "stderr.txt").open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen([str(exe), "-X", "utf8", "-c", code], cwd=str(workdir),
                                   env=env, stdout=stdout, stderr=stderr)
        try:
            deadline = time.monotonic() + 120
            while process.poll() is None:
                found = worker_runtime.detect_modal_dialogs(auto_dismiss=True)
                dialogs.extend(found)
                if found:
                    failure = "modal dialog detected and dismissed"
                    process.kill()
                    break
                if time.monotonic() >= deadline:
                    failure = "child timeout after 120 seconds"
                    process.kill()
                    break
                time.sleep(0.1)
        finally:
            if process.poll() is None:
                process.kill()
            returncode = process.wait()
    child = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else {}
    child.setdefault("dialogs_detected", []).extend(dialogs)
    child["child_exit"] = returncode
    child["copy_path"] = str(copy_path)
    if failure or returncode:
        child["crashed"] = True
        child["error"] = failure or f"child_exit_{returncode} (0x{returncode & 0xffffffff:08X}): " + (attempt_dir / "stderr.txt").read_text(encoding="utf-8")[-2000:]
        active = child.get("active_step")
        if active and isinstance(child.get(active), dict):
            child[active].update(crashed=True, error=child["error"])
    return child


def probe_savefile_baseline(workdir: Path, source: Path) -> dict:
    with _managed_dogserver() as dog:
        workdir, source = Path(workdir).resolve(), Path(source).resolve()
        source.relative_to(workdir)
        before = _sha256(source)
        result = _r24_attempt(workdir, source, "savefile_baseline", {})
        result["savefile_ret"] = result.get("savefile", {}).get("ret")
        result["savefileas_ret"] = result.get("savefileas", {}).get("ret")
        result["source_sha256"] = before
        result["source_sha256_after"] = _sha256(source)
        result["sha256_unchanged"] = before == result["source_sha256_after"]
        result["status"] = "success" if result.get("savefile", {}).get("changed") else "failed"
    result.update(dogserver_before=dog["before"],
                  dogserver_started_by_probe=dog["started"],
                  dogserver_after=dog["dogserver_after"],
                  orphan_killed=dog["orphan_killed"])
    return result


def probe_build_regions_capi(workdir: Path, source: Path) -> dict:
    with _managed_dogserver() as dog:
        workdir, source = Path(workdir).resolve(), Path(source).resolve()
        source.relative_to(workdir)
        before = _sha256(source)
        attempts = []
        region_matrix = (
            {"matrix_case": "A", "struct_variant": "zeros"},
            {"matrix_case": "B", "struct_variant": "this_fields"},
            {"matrix_case": "C", "struct_variant": "zeros", "arg3_ai": True},
            {"matrix_case": "D", "struct_variant": "zeros", "arg6": 1},
            {"matrix_case": "E", "struct_variant": "ones"},
        )
        autolink_matrix = (
            ("A", [0, 0, "ai", 0, 0, 0]),
            ("B", ["this", 0, "ai", 0, 0, 0]),
            ("C", [0, "ai", "ai", 0, 0, 0]),
            ("D", [0, 0, "ai", 0, 1, 0]),
            ("E", [0, 0, "ai", 0, 0, 1]),
            ("F", ["this", "ai", "ai", 0, 0, 0]),
            ("G", [0, 0, 1, 0, 0, 0]),
        )
        for case, arguments in autolink_matrix:
            options = dict(region_matrix[0], matrix_case=case, autolink_args=arguments,
                           topocheck_ai=True, region_case="A")
            child = _r24_attempt(workdir, source, "build_regions_capi", options)
            child.update(matrix_case=case, region_case="A", topocheck_ai=True)
            attempts.append(child)
        for initial in tuple(attempts):
            if (initial.get("autolinklin", {}).get("ret") or 0) <= 0:
                continue
            arguments = dict(autolink_matrix)[initial["matrix_case"]]
            for region_options in region_matrix:
                for check_ai in (True, False):
                    if region_options["matrix_case"] == "A" and check_ai:
                        continue
                    options = dict(region_options, matrix_case=initial["matrix_case"],
                                   region_case=region_options["matrix_case"],
                                   autolink_args=arguments, topocheck_ai=check_ai)
                    child = _r24_attempt(workdir, source, "build_regions_capi", options)
                    child.update(matrix_case=options["matrix_case"],
                                 region_case=options["region_case"], topocheck_ai=check_ai)
                    attempts.append(child)
        child = next((item for item in attempts if (item.get("reg_num_after") or 0) > 0
                      and item.get("saveafile", {}).get("generated")), attempts[-1])
        result = {"status": "failed", "globals": child.get("globals_after_init", {}),
                  "ctor_ok": child.get("ctor_ok", False), "ai": child.get("ai_after"),
                  "is_open": child.get("is_open"), "loadafile_ret": child.get("loadafile_ret"),
                  "capacity": child.get("globals_after_init", {}).get("capacity"),
                  "lin_num_before": child.get("lin_num"), "lin_total_before": child.get("lin_total"),
                  "reg_num_after": child.get("reg_num_after"), "reg_total_after": child.get("reg_total_after"),
                  "area_number_after": child.get("area_number_after"),
                  "saveafile": child.get("saveafile", {"ret": None, "path": "", "size": 0, "generated": False}),
                  "pymapgis_readback": child.get("pymapgis_readback"),
                  "source_sha256": before, "source_sha256_after": _sha256(source),
                  "dialogs_detected": [dialog for item in attempts for dialog in item.get("dialogs_detected", [])],
                  "crashed_any": any(item.get("crashed") or any(item.get(step, {}).get("crashed") for step in ("autolinklin", "topo", "topocheck", "automakeregion")) for item in attempts),
                  "slib_dir": child.get("slib_dir", _EXPECTED_SLIB), "attempts": attempts,
                  "error": child.get("error")}
        for name in ("autolinklin", "topo", "topocheck", "automakeregion"):
            fallback = {"args": [], "ret": None, "crashed": False,
                        "error": "not reached: " + str(child.get("error"))}
            if name == "autolinklin":
                fallback["lin_num_after"] = None
            result[name] = child.get(name, fallback)
        result["automakeregion"].setdefault("struct_variant", options["struct_variant"])
        result["automakeregion"].setdefault("out_first_32_hex", "")
        result["sha256_unchanged"] = before == result["source_sha256_after"]
        result["topocheck_comparison"] = [
            _r24_attempt(workdir, source, "build_regions_capi",
                         {"topocheck_only": True, "topocheck_ai": check_ai})
            for check_ai in (True, False)
        ]
        if result["saveafile"]["generated"] and result["saveafile"]["size"] > 0 and (result["reg_num_after"] or 0) > 0 and not result["dialogs_detected"] and not result["crashed_any"]:
            result["status"] = "success"
    result.update(dogserver_before=dog["before"],
                  dogserver_started_by_probe=dog["started"],
                  dogserver_after=dog.get("dogserver_after", dog.get("after_start", [])),
                  orphan_killed=dog.get("orphan_killed", []),
                  dogserver_external=bool(dog.get("external", False)))
    return result


def _openarea_preinit_child(report_path: str, source_path: str, arg3: int,
                            operation: str | None = None, options: dict | None = None) -> None:
    out = {"arg3": arg3, "ret": None, "ai_after": None, "is_open": None,
           "crashed": False, "error": None, "loadafile_ret": None,
           "lin_num": None, "lin_total": None, "saveafile_ret": None,
           "staging_size": None, "object_fields": {},
           "obj_0xACD_after_steps": {}, "dialogs_detected": []}
    allocations = []
    buf = None
    phase = "prepare"
    try:
        if struct.calcsize("P") != 4:
            raise RuntimeError("requires 32-bit process")
        program = worker_runtime._mapgis_root() / "Program"
        basroot, env = worker_runtime._prepare_gis_env(program)
        out["slib_dir"] = env["slib_dir"]
        if out["slib_dir"] != _EXPECTED_SLIB:
            raise RuntimeError(f"unexpected Slib: {out['slib_dir']}")
        baseext = ctypes.WinDLL(str(program / "BaseExt.dll"))
        bas60 = ctypes.WinDLL(str(program / "bas60.dll"))
        area = ctypes.WinDLL(str(program / "vbW60Area.dll"))
        topo = ctypes.WinDLL(str(program / "Topo60.dll")) if operation == "build_regions_capi" else None
        base = int(bas60._handle)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        kernel.GetProcAddress.restype = ctypes.c_void_p

        def global_state():
            return {"capacity": ctypes.c_uint16.from_address(base + 0x8D878).value,
                    "table_base": ctypes.c_uint32.from_address(base + 0x8D8A4).value,
                    "link_head": ctypes.c_uint32.from_address(base + 0x8D898).value}

        out["globals_before"] = global_state()
        init_addr = kernel.GetProcAddress(ctypes.c_void_p(area._handle), ctypes.c_char_p(128))
        if not init_addr:
            raise OSError("GetProcAddress ordinal 128 (bInitWorkArea) failed")
        phase = "bInitWorkArea(0)"
        if operation is None:
            out["init_ret"] = int(ctypes.WINFUNCTYPE(ctypes.c_short, ctypes.c_short)(init_addr)(0))
        out["globals_after_init"] = global_state()
        Path(report_path).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        procs = {}
        symbols = dict(_OPENAREA_WITH_PREINIT_SYMBOLS)
        if operation == "build_regions_capi":
            symbols["getregnum"] = "?_GetRegNum@C60_WorkArea@@QAEFPAJ0@Z"
        for key, symbol in symbols.items():
            address = kernel.GetProcAddress(ctypes.c_void_p(base), symbol.encode("ascii"))
            if not address:
                raise OSError(f"GetProcAddress failed: {symbol}")
            procs[key] = int(address)
            expected_rva = {"ctor": 0x3850, "openarea": 0x6510,
                            "loadafile": 0x38E0, "saveafile": 0x3970}.get(key)
            if expected_rva is not None and int(address) - base != expected_rva:
                raise RuntimeError(f"unexpected bas60 {key} RVA")
        kernel.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
        kernel.VirtualAlloc.restype = ctypes.c_void_p
        kernel.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
        kernel.VirtualFree.restype = ctypes.c_int
        buf = ctypes.create_string_buffer(_OBJECT_SIZE)
        this_ptr = ctypes.cast(buf, ctypes.c_void_p)

        def call(address, restype, argtypes, values):
            count = len(argtypes)
            code = bytearray(b"\x8B\x4C\x24\x04")
            for unused in range(count):
                code.extend(b"\xFF\x74\x24" + bytes((4 + 4 * count,)))
            code.extend(b"\xB8" + struct.pack("<I", address) + b"\xFF\xD0\xC2\x04\x00")
            thunk = kernel.VirtualAlloc(None, 0x1000, 0x3000, 0x40)
            if not thunk:
                raise ctypes.WinError(ctypes.get_last_error())
            allocations.append(thunk)
            try:
                ctypes.memmove(thunk, bytes(code), len(code))
                return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(thunk)(this_ptr, *values)
            finally:
                kernel.VirtualFree(thunk, 0, 0x8000)
                allocations.remove(thunk)

        def object_fields():
            return {
                "obj_0x0C": ctypes.c_uint16.from_buffer(buf, 0x0C).value,
                "obj_0x10": ctypes.c_uint16.from_buffer(buf, 0x10).value,
                "obj_0x143": ctypes.c_uint32.from_buffer(buf, 0x143).value,
                "obj_0xACD": ctypes.c_uint8.from_buffer(buf, 0x0ACD).value,
                "obj_0xAD6": ctypes.c_uint32.from_buffer(buf, 0x0AD6).value,
                "obj_0xADE": ctypes.c_uint32.from_buffer(buf, 0x0ADE).value,
            }

        def record_obj_step(name):
            out.setdefault("obj_0xACD_after_steps", {})[name] = object_fields()["obj_0xACD"]

        phase = "constructor"
        call(procs["ctor"], ctypes.c_void_p, [], ())
        out["constructor"] = {
            "vtable": ctypes.c_uint32.from_buffer(buf).value,
            "field_4": ctypes.c_uint16.from_buffer(buf, 4).value,
            "field_6": ctypes.c_uint16.from_buffer(buf, 6).value,
            "ai": ctypes.c_uint16.from_buffer(buf, 0x0E).value,
        }
        if out["constructor"] != {"vtable": base + 0x7B424, "field_4": 0x4460,
                                   "field_6": 0x4460, "ai": 0}:
            raise RuntimeError(f"C60_WorkArea constructor validation failed: {out['constructor']}")
        out["ctor_ok"] = True
        out["object_fields"]["after_constructor"] = object_fields()
        record_obj_step("constructor")
        Path(report_path).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        if operation is not None:
            phase = "bInitWorkArea(0)"
            out["init_ret"] = int(ctypes.WINFUNCTYPE(ctypes.c_short, ctypes.c_short)(init_addr)(0))
            out["globals_after_init"] = global_state()
            record_obj_step("bInitWorkArea")
            if out["globals_after_init"]["capacity"] != 256:
                raise RuntimeError("unexpected workarea capacity")
        phase = f"_OpenArea(0, 0, {arg3})"
        out["ret"] = int(call(procs["openarea"], ctypes.c_short,
                              [ctypes.c_short] * 3, (0, 0, arg3)))
        out["ai_after"] = ctypes.c_uint16.from_buffer(buf, 0x0E).value
        out["is_open"] = ctypes.c_uint8.from_buffer(buf, 0x10).value
        out["object_fields"]["after_openarea"] = object_fields()
        record_obj_step("_OpenArea")
        if operation is not None and (not out["ai_after"] or out["is_open"] != 1):
            raise RuntimeError("workarea did not open")
        if out["is_open"] == 1:
            if (options or {}).get("r31_sequence") or (options or {}).get("r30_sequence"):
                out["r30_states"] = {"baseline": _r30_state(
                    call, procs, kernel, bas60, area, buf)}
            phase = "_LoadAFile"
            path = str(Path(source_path).resolve()).encode("gb18030")
            out["loadafile_ret"] = int(call(procs["loadafile"], ctypes.c_short,
                                           [ctypes.c_char_p] * 4, (path, b"", b"", b"")))
            out["object_fields"]["after_loadafile"] = object_fields()
            record_obj_step("_LoadAFile")
            if operation is not None and not out["loadafile_ret"]:
                raise RuntimeError("_LoadAFile failed")
            phase = "_GetLinNum"
            num, total = ctypes.c_long(0), ctypes.c_long(0)
            call(procs["getlinum"], ctypes.c_short, [ctypes.POINTER(ctypes.c_long)] * 2,
                 (ctypes.byref(num), ctypes.byref(total)))
            out["lin_num"], out["lin_total"] = num.value, total.value
            record_obj_step("_GetLinNum")
            if operation is not None:
                phase = operation
                _r24_loaded_operation(out, report_path, source_path, operation, options or {},
                                      call, procs, kernel, bas60, area, buf, this_ptr, topo)
            elif num.value > 0:
                phase = "_SaveAFile"
                staging = Path(report_path).parent.parent / f".staging_{uuid4().hex[:8]}.wp"
                out["saveafile_ret"] = int(call(procs["saveafile"], ctypes.c_short,
                                               [ctypes.c_char_p] * 4,
                                               (str(staging).encode("mbcs"), b"", b"", b"")))
                out["staging_size"] = staging.stat().st_size if staging.is_file() else 0
    except BaseException as exc:
        out["crashed"] = isinstance(exc, (OSError, SystemExit))
        out["error"] = f"{phase}: {type(exc).__name__}: {exc}"
    finally:
        if buf is not None:
            out["ai_after"] = ctypes.c_uint16.from_buffer(buf, 0x0E).value
            out["is_open"] = ctypes.c_uint8.from_buffer(buf, 0x10).value
        out["dialogs_detected"] = worker_runtime.detect_modal_dialogs(auto_dismiss=True)
        for pointer in allocations:
            kernel.VirtualFree(pointer, 0, 0x8000)
        Path(report_path).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")


@_dogserver_lifecycle
def probe_openarea_with_preinit(workdir: Path, source: Path) -> dict:
    workdir, source = Path(workdir).resolve(), Path(source).resolve()
    source.relative_to(workdir)
    before_hash = _sha256(source)
    result = {"globals_before": {}, "globals_after_init": {}, "attempts": [],
              "working_arg3": None, "source_sha256": before_hash,
              "source_sha256_after": None, "sha256_unchanged": False,
              "dialogs_detected": [], "crashed_any": False, "slib_dir": _EXPECTED_SLIB}
    probe_dir = Path(tempfile.mkdtemp(prefix="openarea-preinit-", dir=workdir))
    copy_path = probe_dir / source.name
    try:
        shutil.copy2(source, copy_path)
        exe, env = _child_env(Path(__file__).resolve().parents[1])
        for arg3 in range(9):
            report = probe_dir / f"attempt-{arg3}.json"
            code = ("from mapgis_mcp.p1_region_build import _openarea_preinit_child; "
                    f"_openarea_preinit_child({str(report)!r}, {str(copy_path)!r}, {arg3!r})")
            item = {"arg3": arg3, "ret": None, "ai_after": None, "is_open": None,
                    "crashed": False, "error": None, "loadafile_ret": None,
                    "lin_num": None, "lin_total": None, "saveafile_ret": None,
                    "staging_size": None, "constructor": None}
            try:
                done = subprocess.run([str(exe), "-X", "utf8", "-c", code],
                                      cwd=str(workdir), env=env, capture_output=True,
                                      text=True, encoding="utf-8", errors="replace", timeout=120)
                if report.is_file():
                    child = json.loads(report.read_text(encoding="utf-8"))
                    for key in item:
                        item[key] = child.get(key, item[key])
                    if not result["globals_before"]:
                        result["globals_before"] = child.get("globals_before", {})
                        result["globals_after_init"] = child.get("globals_after_init", {})
                    result["slib_dir"] = child.get("slib_dir", result["slib_dir"])
                    result["dialogs_detected"].extend(child.get("dialogs_detected", []))
                if done.returncode or not report.is_file():
                    item["crashed"] = True
                    item["error"] = (f"child_exit_{done.returncode} (0x{done.returncode & 0xffffffff:08X}): "
                                     + (done.stderr or done.stdout)[-2000:])
            except (OSError, subprocess.TimeoutExpired) as exc:
                item["crashed"] = True
                item["error"] = f"{type(exc).__name__}: {exc}"
            result["attempts"].append(item)
            result["crashed_any"] |= item["crashed"]
            if not item["crashed"] and item["is_open"] == 1 and result["working_arg3"] is None:
                result["working_arg3"] = arg3
    finally:
        result["source_sha256_after"] = _sha256(source)
        result["sha256_unchanged"] = (before_hash == result["source_sha256_after"]
                                       and copy_path.is_file() and _sha256(copy_path) == before_hash)
        shutil.rmtree(probe_dir, ignore_errors=True)
    return result
