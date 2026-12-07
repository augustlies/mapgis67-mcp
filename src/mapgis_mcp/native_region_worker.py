"""Isolated optional x86 worker. Never starts DogServer or registers components."""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import traceback
import uuid

from .native_preflight import check_readiness


SYMBOLS = {
    "ctor": "??0C60_WorkArea@@QAE@XZ",
    "open": "?_OpenArea@C60_WorkArea@@QAEFFFF@Z",
    "load": "?_LoadAFile@C60_WorkArea@@QAEFPAD000@Z",
    "regnum": "?_GetRegNum@C60_WorkArea@@QAEFPAJ0@Z",
    "save": "?_SaveAFile@C60_WorkArea@@QAEFPAD000@Z",
    "delreg": "?_DelReg@C60_WorkArea@@QAEFJ@Z",
    "getparam": "?_GetMapParam@C60_WorkArea@@QAEFPAX@Z",
    "setparam": "?_SetMapParam@C60_WorkArea@@QAEFPAX@Z",
}


def _planner_command(request):
    command = [request["reader_python"], "-B", "-m", "mapgis_mcp.prune_inner_regions",
               "--wp", request["snapshot"]]
    if request.get("nested_hole", "strict") == "allow":
        command.append("--allow-nested-hole")
    return command


def _run(request, result):
    gate = check_readiness()
    result["child_preflight"] = gate
    if not gate["allowed"]:
        result.update(status="failed", reason=gate["code"], error_code=gate["code"])
        return
    if struct.calcsize("P") != 4 or sys.platform != "win32":
        raise RuntimeError("ERR_X86_NONX_REQUIRED")
    from . import worker_runtime

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.SetErrorMode(0x8003)
    kernel.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel.GetProcAddress.restype = ctypes.c_void_p
    kernel.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
    kernel.VirtualAlloc.restype = ctypes.c_void_p
    kernel.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32]
    kernel.VirtualFree.restype = ctypes.c_int
    kernel.GetProcessHeap.restype = ctypes.c_void_p
    kernel.HeapValidate.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
    kernel.HeapValidate.restype = ctypes.c_int
    heap = kernel.GetProcessHeap()
    program = worker_runtime._mapgis_root() / "Program"
    if hashlib.sha256((program / "bas60.dll").read_bytes()).hexdigest() != "440fc0d0c1ace6fc222cbdebfab600ed4b1f9eb56e8e98db4928f4f3690bba2b":
        raise RuntimeError("ERR_NATIVE_BINARY_MISMATCH")
    basroot, environment = worker_runtime._prepare_gis_env(program)
    libraries = [basroot, ctypes.WinDLL(str(program / "BaseExt.dll")),
                 ctypes.WinDLL(str(program / "bas60.dll"))]
    base = libraries[-1]._handle

    def address(library, symbol):
        value = ctypes.c_char_p(symbol.encode("ascii")) if isinstance(symbol, str) else ctypes.c_void_p(symbol)
        resolved = kernel.GetProcAddress(library, ctypes.cast(value, ctypes.c_void_p))
        if not resolved:
            raise RuntimeError("ERR_NATIVE_EXPORT:" + str(symbol))
        return resolved

    methods = {name: address(base, symbol) for name, symbol in SYMBOLS.items()}
    if methods["delreg"] != base + 0x4F00:
        raise RuntimeError("ERR_DELREG_EXPORT_MISMATCH")
    area = ctypes.WinDLL(str(program / "vbW60Area.dll"))
    topology = ctypes.WinDLL(str(program / "Topo60.dll"))
    libraries.extend((area, topology))
    topo_address = address(topology._handle, 20)
    if topo_address != topology._handle + 0xF900:
        raise RuntimeError("ERR_TOPO_EXPORT_MISMATCH")
    result["calls"] = []
    result["worker_pid"] = os.getpid()
    result["slib_dir"] = environment["slib_dir"]

    def heap_check():
        if not kernel.HeapValidate(heap, 0, None):
            raise RuntimeError("ERR_HEAP_CORRUPTED")

    def invoke(name, workspace, restype, types=(), values=()):
        count = len(types)
        if name == "delreg":
            code = bytearray(b"\x56\x8B\x4C\x24\x08")
            for unused in range(count):
                code.extend(b"\xFF\x74\x24" + bytes((8 + 4 * count,)))
            code.extend(b"\xB8" + struct.pack("<I", methods[name]))
            code.extend(b"\xBE\x01\x00\x00\x00\xFF\xD0\x5E")
        else:
            code = bytearray(b"\x8B\x4C\x24\x04")
            for unused in range(count):
                code.extend(b"\xFF\x74\x24" + bytes((4 + 4 * count,)))
            code.extend(b"\xB8" + struct.pack("<I", methods[name]) + b"\xFF\xD0")
        code.extend(b"\xC2" + struct.pack("<H", 4 * (count + 1)))
        thunk = kernel.VirtualAlloc(None, len(code), 0x3000, 0x40)
        if not thunk:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            ctypes.memmove(thunk, bytes(code), len(code))
            function = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *types)(thunk)
            returned = function(ctypes.addressof(workspace), *values)
        finally:
            kernel.VirtualFree(thunk, 0, 0x8000)
        result["calls"].append(dict(name=name, returned=returned))
        heap_check()
        return returned

    def require(returned, name):
        if returned <= 0:
            raise RuntimeError("ERR_NATIVE_RETURN:" + name + ":" + str(returned))
        return returned

    def file_call(name, workspace, path):
        destination = Path(path)
        if name == "save":
            path = destination.with_name("." + destination.stem + "." + uuid.uuid4().hex + ".tmp.wp")
        encoded = str(path).encode("gb18030", errors="strict")
        if encoded.decode("gb18030", errors="strict") != str(path):
            raise ValueError("ERR_GB18030_PATH")
        try:
            returned = invoke(name, workspace, ctypes.c_short, [ctypes.c_char_p] * 4,
                              (encoded, b"", b"", b""))
            require(returned, name)
            if name == "save":
                if not Path(path).is_file() or Path(path).stat().st_size == 0:
                    raise RuntimeError("ERR_NATIVE_EMPTY_SAVE")
                os.replace(path, destination)
        finally:
            if name == "save":
                Path(path).unlink(missing_ok=True)

    def count_regions():
        active, total = ctypes.c_long(), ctypes.c_long()
        require(invoke("regnum", workspace_b, ctypes.c_short,
                       [ctypes.POINTER(ctypes.c_long)] * 2,
                       (ctypes.byref(active), ctypes.byref(total))), "regnum")
        return active.value

    workspace_a = ctypes.create_string_buffer(0x4000)
    invoke("ctor", workspace_a, None)
    init = ctypes.WINFUNCTYPE(ctypes.c_short, ctypes.c_short)(address(area._handle, 128))
    require(init(0), "bInitWorkArea")
    require(invoke("open", workspace_a, ctypes.c_short, [ctypes.c_short] * 3, (1, 0, 0x4460)), "open_a")
    if ctypes.c_short.from_buffer(workspace_a, 0x0E).value != 1:
        raise RuntimeError("ERR_A_AI")
    file_call("load", workspace_a, request["source"])
    workspace_b = ctypes.create_string_buffer(0x4000)
    invoke("ctor", workspace_b, None)
    require(invoke("open", workspace_b, ctypes.c_short, [ctypes.c_short] * 3, (0, 2, 0x4460)), "open_b")
    if ctypes.c_short.from_buffer(workspace_b, 0x0E).value != 2:
        raise RuntimeError("ERR_B_AI")
    topo = ctypes.WINFUNCTYPE(ctypes.c_short, ctypes.c_int32, ctypes.c_int32,
                             ctypes.c_float, ctypes.c_float)(topo_address)
    returned = topo(1, 2, request["tolerance"], request["tolerance"])
    result["topology"] = dict(arguments=[1, 2, request["tolerance"], request["tolerance"]], returned=returned)
    heap_check()
    require(returned, "_Topo")
    initial_count = count_regions()
    if initial_count <= 0:
        raise RuntimeError("ERR_NATIVE_NO_REGIONS")
    file_call("save", workspace_b, request["snapshot"])
    reader_environment = dict(os.environ, PYTHONPATH=os.pathsep.join(request["reader_paths"]))
    planner = subprocess.run(
        _planner_command(request),
        capture_output=True, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW, env=reader_environment,
    )
    selection = json.loads(planner.stdout.decode("utf-8"))
    result["selection"] = selection
    if selection.get("status") == "needs_review":
        review_ids = set(selection["candidate_delete_ids"])
        for case in selection["cases"]:
            review_ids.update(case.get("outer_region_ids", []))
            review_ids.update(case[field] for field in ("deleted_region_id", "contained_region_id")
                              if case.get(field) is not None)
        result.update(status="needs_review", reason="ERR_PRUNE_NEEDS_REVIEW",
                      error_code="ERR_PRUNE_NEEDS_REVIEW", needs_review=True,
                      region_count=initial_count, review_ids=sorted(review_ids))
        return
    if planner.returncode or selection.get("status") != "ok":
        raise RuntimeError("ERR_PRUNE_PLANNER:" + planner.stderr.decode("utf-8", errors="replace"))
    if initial_count != len(selection["keep_ids"]) + len(selection["delete_ids"]):
        raise RuntimeError("ERR_READER_NATIVE_COUNT_MISMATCH")
    for native_id in selection["delete_ids"]:
        before = count_regions()
        require(invoke("delreg", workspace_b, ctypes.c_short, [ctypes.c_long], (native_id,)), "delreg")
        if count_regions() != before - 1:
            raise RuntimeError("ERR_DELREG_COUNT_DID_NOT_DECREASE_BY_ONE")
        result["pruned_ids"].append(native_id)
    result["region_count"] = count_regions()
    if result["region_count"] != len(selection["keep_ids"]):
        raise RuntimeError("ERR_FINAL_COUNT_MISMATCH")
    if request["set_crs"]:
        file_call("save", workspace_b, request["before_crs"])
        disk_before = Path(request["before_crs"]).read_bytes()[91:260]
        methods["crs_ctor"] = base + 0x329C0
        crs_workspace = ctypes.create_string_buffer(0x4000)
        invoke("crs_ctor", crs_workspace, ctypes.c_void_p, [ctypes.c_short], (2,))
        if (ctypes.c_short.from_buffer(crs_workspace, 0x0E).value != 2
                or ctypes.c_uint32.from_buffer(crs_workspace).value != base + 0x7B9E0):
            raise RuntimeError("ERR_CRS_WORKSPACE_BINDING")
        parameters = ctypes.create_string_buffer(172)
        require(invoke("getparam", crs_workspace, ctypes.c_short, [ctypes.c_void_p],
                       (ctypes.addressof(parameters),)), "getparam")
        before = bytes(parameters.raw[:169])
        data = bytearray(before)
        data[109 - 91] = 0
        data[110 - 91] = 2
        struct.pack_into("<d", data, 143 - 91, 1000.0)
        struct.pack_into("<d", data, 151 - 91, 0.0)
        ctypes.memmove(parameters, bytes(data), 169)
        require(invoke("setparam", crs_workspace, ctypes.c_short, [ctypes.c_void_p],
                       (ctypes.addressof(parameters),)), "setparam")
        require(invoke("getparam", crs_workspace, ctypes.c_short, [ctypes.c_void_p],
                       (ctypes.addressof(parameters),)), "getparam_after")
        after = bytes(parameters.raw[:169])
        result["crs_effects"] = dict(disk_before_hex=disk_before.hex(), before_hex=before.hex(),
            requested_hex=data.hex(), after_hex=after.hex(),
            getter_changed_header_offsets=[91 + index for index in range(169) if disk_before[index] != before[index]],
            changed_header_offsets=[91 + index for index in range(169) if data[index] != after[index]],
            normalization=[dict(header_offset=offset, disk_before=struct.unpack_from("<d", disk_before, offset - 91)[0],
                                before=struct.unpack_from("<d", before, offset - 91)[0],
                                requested=struct.unpack_from("<d", data, offset - 91)[0],
                                after=struct.unpack_from("<d", after, offset - 91)[0]) for offset in (244, 252)])
    file_call("save", workspace_b, request["stage"])
    if request["set_crs"]:
        result["crs_effects"]["saved_hex"] = Path(request["stage"]).read_bytes()[91:260].hex()
    result.update(status="success", crs_applied=request["set_crs"])


def main():
    request = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    result = dict(engine_used="native", status="failed", region_count=0, pruned_ids=[],
                  wp_path=None, bytes=0, sha256=None,
                  nested_hole=request.get("nested_hole", "strict"), needs_review=False)
    try:
        _run(request, result)
    except Exception as error:
        result.update(status="failed", reason=str(error), error_code=str(error).split(":")[0],
                      traceback=traceback.format_exc())
    report = Path(request["report"])
    staging = report.with_name("." + report.name + ".tmp")
    try:
        staging.write_text(json.dumps(result, ensure_ascii=True, indent=2), encoding="utf-8")
        os.replace(staging, report)
    finally:
        staging.unlink(missing_ok=True)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0 if result["status"] in {"success", "needs_review"} else 1)


if __name__ == "__main__":
    main()
