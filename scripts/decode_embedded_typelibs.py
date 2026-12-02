#!/usr/bin/env python3
"""Decode embedded MSFT TypeLib metadata from the authorized local PE files.

Pure Python byte parsing only: never loads a DLL/OCX or calls COM. The output is
metadata evidence, not a claim of ABI, activation, or runtime behavior.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import locale
import struct
import sys
import uuid
from pathlib import Path
from typing import Any

from collect_r2_static_evidence import parse_pe, parse_typelib_resources

ROOT = Path(r"D:\AI Playground\GIS\mapgis67")
REPO = Path(__file__).resolve().parents[1]
MANIFEST = REPO / "docs/research/r2-local-evidence/r2-static-evidence.json"
OUTPUT = REPO / "docs/research/r2-local-evidence/typelib-implemented-types-msft.json"
EXPECTED = {
    "AttCom.dll", "AttStruEdit.ocx", "EditView.ocx", "GisAttEdit.ocx",
    "MapGisBasCom1.dll", "MapGisDspCom.dll", "MapgisLayerCom.dll",
    "MapGisMapCom.dll", "MapTree.ocx", "proj60.dll", "w60_cpnt.dll",
}
TYPEKINDS = {0: "enum", 1: "record", 2: "module", 3: "interface", 4: "dispatch", 5: "coclass", 6: "alias", 7: "union"}
VARTYPES = {0:"EMPTY",1:"NULL",2:"I2",3:"I4",4:"R4",5:"R8",6:"CY",7:"DATE",8:"BSTR",9:"DISPATCH",10:"ERROR",11:"BOOL",12:"VARIANT",13:"UNKNOWN",14:"DECIMAL",16:"I1",17:"UI1",18:"UI2",19:"UI4",20:"I8",21:"UI8",22:"INT",23:"UINT",24:"VOID",25:"HRESULT",26:"PTR",27:"SAFEARRAY",28:"CARRAY",29:"USERDEFINED",30:"LPSTR",31:"LPWSTR",36:"RECORD",37:"INT_PTR",38:"UINT_PTR",64:"FILETIME",65:"BLOB",66:"STREAM",67:"STORAGE",68:"STREAMED_OBJECT",69:"STORED_OBJECT",70:"BLOB_OBJECT",71:"CF",72:"CLSID",73:"VERSIONED_STREAM"}
INVKINDS = {1:"func", 2:"propget", 4:"propput", 8:"propputref"}
CALLCONVS = {0:"fastcall",1:"cdecl",2:"pascal",3:"macpascal",4:"stdcall",5:"fpfastcall",6:"syscall",7:"mpwcdecl",8:"mpwpascal"}
IMPLTYPEFLAGS = ((0x1, "FDEFAULT"), (0x2, "FSOURCE"), (0x4, "FRESTRICTED"), (0x8, "FDEFAULTVTABLE"))
SEGMENTS = ("typeinfo", "impinfo", "impfiles", "references", "guid_hash", "guids", "name_hash", "names", "strings", "typedesc", "arraydesc", "custom_data", "custom_guids", "reserved_0e", "reserved_0f")

class DecodeError(ValueError):
    pass


def _slice(data: bytes, offset: int, size: int, label: str) -> bytes:
    if offset < 0 or size < 0 or offset + size > len(data):
        raise DecodeError(f"{label} out of bounds: offset={offset} size={size} total={len(data)}")
    return data[offset:offset + size]


def _s32(data: bytes, offset: int, label: str) -> int:
    return struct.unpack("<i", _slice(data, offset, 4, label))[0]


def _decode_bytes(raw: bytes) -> str:
    # TypeLib string tables use the system ANSI code page; keep raw hex alongside text.
    encoding = locale.getpreferredencoding(False) or "cp1252"
    try:
        return raw.decode(encoding, errors="strict")
    except (LookupError, UnicodeDecodeError):
        return raw.decode("cp1252", errors="replace")


def _table_string(data: bytes, seg: dict[str, int], rel: int, *, names: bool) -> dict[str, Any] | None:
    if rel < 0:
        return None
    pos = seg["offset"] + rel
    end = seg["offset"] + seg["length"]
    if pos + (12 if names else 2) > end:
        raise DecodeError("string table offset out of bounds")
    if names:
        length = data[pos + 8]  # MSFT_NameIntro.namelen low byte
        start = pos + 12
    else:
        length = struct.unpack("<h", data[pos:pos + 2])[0]
        if length < 0:
            raise DecodeError("negative string table length")
        start = pos + 2
    raw = _slice(data, start, length, "table string")
    return {"text": _decode_bytes(raw), "raw_hex": raw.hex()}


def _type_desc(raw: int, data: bytes, typedesc: dict[str, int], local_types: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {"raw": raw}
    if raw < 0:
        vt = raw & 0xFFFF
        base_vt = vt & 0x0FFF
        result.update(vt=vt, base_vt=base_vt, name=VARTYPES.get(base_vt, f"VT_{base_vt}"), encoding="inline")
        for bit, label in ((0x4000,"byref"),(0x2000,"array"),(0x1000,"vector"),(0x8000,"reserved")):
            if vt & bit:
                result[label] = True
        if base_vt not in VARTYPES:
            result["unsupported"] = "unknown inline VARTYPE"
        return result
    # Non-negative values index the 8-byte MSFT typedesc table.
    idx, rem = divmod(raw, 8)
    pos = typedesc["offset"] + idx * 8
    if rem or idx * 8 + 8 > typedesc["length"]:
        result.update(unsupported="typedesc table reference out of bounds", table_index=idx)
        return result
    entry = _slice(data, pos, 8, "typedesc entry")
    union_value, vt = struct.unpack("<IH", entry[:6])
    base_vt = vt & 0x0FFF
    result.update(vt=vt, base_vt=base_vt, name=VARTYPES.get(base_vt, f"VT_{base_vt}"), encoding="typedesc_table", table_index=idx, union_raw=union_value, entry_hex=entry.hex())
    for bit, label in ((0x4000,"byref"),(0x2000,"array"),(0x1000,"vector"),(0x8000,"reserved")):
        if vt & bit:
            result[label] = True
    if vt == 29:
        href = struct.unpack("<i", struct.pack("<I", union_value))[0]
        result["href"] = href
        if href >= 0 and href & 3 == 0:
            type_index = href // 0x64
            result["local_type_index"] = type_index
            if type_index < len(local_types):
                result["user_type"] = local_types[type_index].get("name")
        else:
            result["unsupported"] = "external USERDEFINED reference not resolved from imported library"
    elif vt in (26, 27, 28):
        result["unsupported"] = "compound TYPEDESC detail retained raw; nested descriptor not decoded"
    elif vt not in VARTYPES:
        result["unsupported"] = "unknown typedesc VARTYPE"
    return result


def decode_msft(blob: bytes, *, source: str, input_path: str, input_sha256: str, resource_sha256: str, resource_index: int) -> dict[str, Any]:
    if len(blob) < 0x154 or blob[:4] != b"MSFT":
        raise DecodeError("unsupported TypeLib format (expected MSFT signature and complete header)")
    header = struct.unpack_from("<21i", blob, 0)
    if header[1] & 0xFFFF != 0x0002:
        raise DecodeError(f"unsupported MSFT version word: 0x{header[1] & 0xffffffff:08x}")
    ntypes = header[8]
    if ntypes < 0 or ntypes > 4096:
        raise DecodeError(f"invalid typeinfo count {ntypes}")
    # MSFT stores one 32-bit TypeInfo offset per type before the segment directory.
    index_start = 0x54
    _slice(blob, index_start, ntypes * 4, "typeinfo offset index")
    segments = {}
    off = index_start + ntypes * 4
    for name in SEGMENTS:
        seg_off, seg_len, _res, _flags = struct.unpack_from("<4i", blob, off)
        off += 16
        if seg_off == -1 and seg_len == 0:
            seg_off = 0
        if seg_off < 0 or seg_len < 0 or seg_off + seg_len > len(blob):
            raise DecodeError(f"invalid {name} segment bounds")
        segments[name] = {"offset": seg_off, "length": seg_len}
    if ntypes * 0x64 > segments["typeinfo"]["length"]:
        raise DecodeError(f"invalid typeinfo count {ntypes}")
    # Collect names first to resolve local references and implemented interfaces.
    types = []
    for i in range(ntypes):
        base = segments["typeinfo"]["offset"] + i * 0x64
        words = struct.unpack("<25i", _slice(blob, base, 0x64, "typeinfo record"))
        kind = words[0] & 0xF
        nelem = words[6]
        name_off = words[13]
        pos_guid = words[11]
        type_name = _table_string(blob, segments["names"], name_off, names=True)
        guid = None
        if pos_guid >= 0:
            guidpos = segments["guids"]["offset"] + pos_guid
            if pos_guid + 24 <= segments["guids"]["length"]:
                guidraw = _slice(blob, guidpos, 16, "GUID entry")
                guid = str(uuid.UUID(bytes_le=guidraw))
        types.append({"index":i, "name":type_name["text"] if type_name else None, "name_raw_hex":type_name["raw_hex"] if type_name else None, "kind":TYPEKINDS.get(kind, f"unknown_{kind}"), "kind_raw":kind, "guid":guid, "type_flags":words[12] & 0xFFFF, "version_raw":words[14] & 0xffffffff, "method_count":nelem & 0xFFFF, "variable_count":(nelem >> 16) & 0xFFFF, "implemented_type_count":struct.unpack_from("<H", _slice(blob, base + 0x4c, 2, "implemented type count"))[0], "datatype1_raw":_s32(blob, base + 0x54, "datatype1"), "implemented_types":[], "functions":[], "unsupported":[]})
    for typ in types:
        count = typ["implemented_type_count"]
        if typ["kind"] != "coclass":
            if count:
                typ["implemented_types_status"] = "not_decoded_non_coclass_datatype1_semantics"
                typ["implemented_types_note"] = (
                    "Non-coclass datatype1 semantics are not decoded as an MSFT_RefRecord chain; "
                    "the raw count and datatype1 value are retained without inferring an association."
                )
            else:
                typ["implemented_types_status"] = "not_present"
            continue
        typ["implemented_types_status"] = "decoded" if count else "empty"
        if not count:
            continue
        refseg = segments["references"]
        chain_offset = typ["datatype1_raw"]
        visited: set[int] = set()
        for chain_index in range(count):
            entry: dict[str, Any] = {"index":chain_index, "chain_offset":chain_offset, "href_raw":None, "raw_flags":None, "flag_names":[], "resolution_status":"unsupported"}
            typ["implemented_types"].append(entry)
            if chain_offset in visited:
                entry["resolution_status"] = "unsupported"
                entry["unsupported_reason"] = "cyclic implemented-type chain"
                break
            visited.add(chain_offset)
            if chain_offset < 0 or chain_offset + 16 > refseg["length"]:
                entry["unsupported_reason"] = "implemented-type reference record out of bounds"
                break
            try:
                href, raw_flags, _custom_data, next_offset = struct.unpack("<4i", _slice(blob, refseg["offset"] + chain_offset, 16, "implemented-type reference record"))
            except (DecodeError, struct.error) as exc:
                entry["unsupported_reason"] = str(exc)
                break
            entry.update(href_raw=href, raw_flags=raw_flags & 0xffffffff, flag_names=[name for bit, name in IMPLTYPEFLAGS if raw_flags & bit], next_chain_offset=next_offset)
            if href >= 0 and href & 3 == 0:
                type_index = href // 0x64
                if type_index < len(types):
                    target = types[type_index]
                    entry.update(resolution_status="resolved_local", resolved_type_index=type_index, resolved_type_name=target["name"], resolved_type_kind=target["kind"], resolved_type_guid=target["guid"])
                    if target["kind"] in ("interface", "dispatch"):
                        entry["resolved_type_iid"] = target["guid"]
                else:
                    entry.update(resolution_status="unsupported", unsupported_reason="local implemented-type index out of bounds", local_type_index=type_index)
            else:
                entry.update(resolution_status="unresolved_external_or_tagged", unsupported_reason="external or tagged implemented-type reference retained raw")
            chain_offset = next_offset
        if len(typ["implemented_types"]) < count:
            typ["implemented_types"].append({"index":len(typ["implemented_types"]), "chain_offset":chain_offset, "href_raw":None, "raw_flags":None, "flag_names":[], "resolution_status":"unsupported", "unsupported_reason":"implemented-type chain terminated before declared count"})
    for typ in types:
        base = segments["typeinfo"]["offset"] + typ["index"] * 0x64
        words = struct.unpack("<25i", _slice(blob, base, 0x64, "typeinfo record"))
        nfunc, nvar, memoffset = typ["method_count"], typ["variable_count"], words[1]
        if not nfunc:
            continue
        if memoffset < 0:
            reason = f"negative member offset {memoffset}"
            typ["unsupported"].append({"area":"functions", "reason":reason})
            typ["functions"].extend({"index":fi,"memid":None,"name":None,"name_raw_hex":None,"signature_status":"unsupported","unsupported_reason":reason,"return_type":{"raw":None,"name":None,"unsupported":"function signature record not decoded"},"parameters":[],"retval_parameters":[]} for fi in range(nfunc))
            continue
        try:
            infolen = _s32(blob, memoffset, "member info length")
            if infolen < 0 or infolen > 0x100000 or memoffset + infolen + (2*nfunc + nvar + nfunc + 2)*4 > len(blob):
                raise DecodeError("member name/id/offset arrays out of bounds")
            for fi in range(nfunc):
                memid = _s32(blob, memoffset + infolen + (fi+1)*4, "member id")
                nameoff = _s32(blob, memoffset + infolen + (nfunc+nvar+fi+1)*4, "function name offset")
                record_offset_field = memoffset + infolen + (2*nfunc+nvar+fi+1)*4
                recpos = memoffset + 4 + _s32(blob, record_offset_field, "function record offset")
                recsizeword = _s32(blob, recpos, "function record size")
                reclen = recsizeword & 0xFFFF
                if reclen < 24 or recpos + reclen > len(blob):
                    raise DecodeError(f"invalid function record length {reclen} at {recpos}")
                dtype = _s32(blob, recpos + 4, "function return type")
                flags = struct.unpack_from("<H", blob, recpos + 8)[0]
                vtbl_offset, _funcdesc_size = struct.unpack_from("<HH", blob, recpos + 12)
                fkccic = _s32(blob, recpos + 16, "FKCCIC")
                nparams, nopt = struct.unpack_from("<HH", blob, recpos + 20)
                if nparams > 1024 or nparams * 12 > reclen - 24:
                    raise DecodeError(f"invalid parameter count {nparams}")
                name = _table_string(blob, segments["names"], nameoff, names=True)
                params = []
                parambase = recpos + reclen - nparams * 12
                for pi in range(nparams):
                    po = parambase + pi*12
                    ptype, pnameoff, pflags = struct.unpack_from("<iii", blob, po)
                    pname = _table_string(blob, segments["names"], pnameoff, names=True)
                    params.append({"index":pi, "name":pname["text"] if pname else None, "name_raw_hex":pname["raw_hex"] if pname else None, "type":_type_desc(ptype, blob, segments["typedesc"], types), "flags":pflags & 0xffff, "flag_names":[label for bit,label in ((1,"in"),(2,"out"),(4,"lcid"),(8,"retval"),(16,"optional"),(32,"has_default")) if pflags & bit]})
                invkind=(fkccic >> 3)&0xF
                callconv=(fkccic >> 8)&0xF
                method={"index":fi,"memid":memid,"name":name["text"] if name else None,"name_raw_hex":name["raw_hex"] if name else None,"invkind":INVKINDS.get(invkind,f"unknown_{invkind}"),"invkind_raw":invkind,"callconv":CALLCONVS.get(callconv,f"unknown_{callconv}"),"callconv_raw":callconv,"funckind":fkccic&0x7,"flags":flags,"vtable_offset_raw":vtbl_offset,"optional_parameter_count":nopt,"return_type":_type_desc(dtype,blob,segments["typedesc"],types),"parameters":params,"retval_parameters":[p for p in params if "retval" in p["flag_names"]],"signature_status":"decoded"}
                if method["return_type"].get("unsupported") or any(p["type"].get("unsupported") for p in params):
                    method["signature_status"] = "partial"
                typ["functions"].append(method)
        except (DecodeError, struct.error) as exc:
            reason = str(exc)
            typ["unsupported"].append({"area":"functions", "reason":reason})
            # Preserve every declared member even when its signature record cannot be decoded.
            for fi in range(len(typ["functions"]), nfunc):
                memid = None
                name = None
                name_hex = None
                try:
                    memid = _s32(blob, memoffset + infolen + (fi + 1) * 4, "member id")
                    noff = _s32(blob, memoffset + infolen + (nfunc + nvar + fi + 1) * 4, "function name offset")
                    nentry = _table_string(blob, segments["names"], noff, names=True)
                    if nentry:
                        name, name_hex = nentry["text"], nentry["raw_hex"]
                except (DecodeError, struct.error):
                    pass
                typ["functions"].append({"index":fi,"memid":memid,"name":name,"name_raw_hex":name_hex,"signature_status":"unsupported","unsupported_reason":reason,"return_type":{"raw":None,"name":None,"unsupported":"function signature record not decoded"},"parameters":[],"retval_parameters":[]})
    unsupported = []
    for typ in types:
        for impl in typ["implemented_types"]:
            if impl.get("resolution_status") != "resolved_local":
                unsupported.append({"type_index":typ["index"],"type_name":typ["name"],"location":f"implemented_type[{impl['index']}]",**impl})
        for method in typ["functions"]:
            if method.get("signature_status") == "unsupported":
                unsupported.append({"type_index":typ["index"],"type_name":typ["name"],"method_index":method["index"],"method":method["name"],"location":"signature","reason":method["unsupported_reason"]})
            for where, descriptor in [("return", method["return_type"]), *((f"parameter[{p['index']}]", p["type"]) for p in method["parameters"])]:
                if descriptor.get("unsupported"):
                    unsupported.append({"type_index":typ["index"],"type_name":typ["name"],"method":method["name"],"location":where,"raw_type":descriptor,"reason":descriptor["unsupported"]})
        unsupported.extend({"type_index":typ["index"],"type_name":typ["name"],**entry} for entry in typ["unsupported"])
    implemented_counts = {"coclass_references": 0, "non_coclass_skipped_references": 0, "resolution_states": {}, "owner_type_kind": {}}
    for typ in types:
        kind_counts = implemented_counts["owner_type_kind"].setdefault(typ["kind"], {"coclass_references": 0, "non_coclass_skipped_references": 0, "resolution_states": {}})
        if typ["kind"] == "coclass":
            implemented_counts["coclass_references"] += len(typ["implemented_types"])
            kind_counts["coclass_references"] += len(typ["implemented_types"])
            for impl in typ["implemented_types"]:
                state = impl["resolution_status"]
                implemented_counts["resolution_states"][state] = implemented_counts["resolution_states"].get(state, 0) + 1
                kind_counts["resolution_states"][state] = kind_counts["resolution_states"].get(state, 0) + 1
        else:
            implemented_counts["non_coclass_skipped_references"] += typ["implemented_type_count"]
            kind_counts["non_coclass_skipped_references"] += typ["implemented_type_count"]
    return {"source":source,"source_path":input_path,"source_sha256":input_sha256,"resource_index":resource_index,"resource_sha256":resource_sha256,"format":"MSFT","format_version_raw":header[1]&0xffffffff,"lcid":header[3]&0xffffffff,"syskind_raw":header[5]&0xffffffff&0xF,"type_count":len(types),"implemented_type_counts":implemented_counts,"types":types,"unsupported_items":unsupported,"decoder_notes":["Static byte parsing only; no DLL/OCX load, COM call, registration, or activation.", "Coclass GUID values are typelib coclass GUIDs/CLSIDs; interface and dispatch GUID values are IIDs and are never conflated.","TypeLib metadata does not establish ABI correctness, runtime behavior, authorization, or safe write capability.","Compound TYPEDESC, external USERDEFINED references, variable signatures and default values may remain explicitly unsupported."]}


def run(root: Path, manifest_path: Path) -> dict[str, Any]:
    if root.resolve() != ROOT.resolve():
        raise DecodeError(f"only the explicitly authorized source root is accepted: {ROOT}")
    if not manifest_path.is_absolute():
        manifest_path = REPO / manifest_path
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    records = manifest["typelib_resources"]["records"]
    if {Path(r["source_relative_path"]).name for r in records} != EXPECTED or len(records) != 11:
        raise DecodeError("R2 manifest does not match the expected 11-component target set")
    decoded = []
    errors = []
    for record in records:
        rel = Path(record["source_relative_path"])
        if rel.is_absolute() or ".." in rel.parts or rel.parts[0].casefold() != "program":
            raise DecodeError(f"unsafe manifest path: {rel}")
        path = root / rel
        if path.is_symlink() or not path.is_file():
            errors.append({"source":str(rel),"error":"missing, non-regular, or symlink input"})
            continue
        pe_bytes = path.read_bytes()
        file_hash = hashlib.sha256(pe_bytes).hexdigest()
        if file_hash != record["input_sha256"]:
            errors.append({"source":str(rel),"error":"source SHA-256 differs from approved R2 manifest","actual_sha256":file_hash,"expected_sha256":record["input_sha256"]})
            continue
        pe = parse_pe(pe_bytes)
        if pe is None:
            errors.append({"source":str(rel),"error":"not a valid PE"})
            continue
        resources = parse_typelib_resources(pe_bytes, pe)
        index = record["resource_index"] - 1
        if index >= len(resources):
            errors.append({"source":str(rel),"error":"manifest TYPELIB resource index missing"})
            continue
        resource = resources[index]
        blob = pe_bytes[resource["data_offset"]:resource["data_offset"]+resource["size"]]
        digest = hashlib.sha256(blob).hexdigest()
        if digest != record["resource_sha256"]:
            errors.append({"source":str(rel),"error":"TYPELIB resource SHA-256 differs from manifest","actual_sha256":digest,"expected_sha256":record["resource_sha256"]})
            continue
        try:
            decoded.append(decode_msft(blob, source=path.name, input_path=str(rel).replace("\\","/"), input_sha256=file_hash, resource_sha256=digest, resource_index=record["resource_index"]))
        except (DecodeError, struct.error) as exc:
            errors.append({"source":str(rel),"resource_sha256":digest,"error":str(exc),"format_signature":blob[:4].decode("ascii","replace")})
    aggregate = {"coclass_references": 0, "non_coclass_skipped_references": 0, "error_count": len(errors), "resolution_states": {}, "owner_type_kind": {}}
    for component in decoded:
        stats = component["implemented_type_counts"]
        aggregate["coclass_references"] += stats["coclass_references"]
        aggregate["non_coclass_skipped_references"] += stats["non_coclass_skipped_references"]
        for state, count in stats["resolution_states"].items():
            aggregate["resolution_states"][state] = aggregate["resolution_states"].get(state, 0) + count
        for kind, kind_stats in stats["owner_type_kind"].items():
            total = aggregate["owner_type_kind"].setdefault(kind, {"coclass_references": 0, "non_coclass_skipped_references": 0, "resolution_states": {}})
            total["coclass_references"] += kind_stats["coclass_references"]
            total["non_coclass_skipped_references"] += kind_stats["non_coclass_skipped_references"]
            for state, count in kind_stats["resolution_states"].items():
                total["resolution_states"][state] = total["resolution_states"].get(state, 0) + count
    return {"schema_version":1,"decoder":"scripts/decode_embedded_typelibs.py","format_source_urls":{"typelib_h":"https://github.com/wine-mirror/wine/blob/master/dlls/oleaut32/typelib.h","typelib_c":"https://github.com/wine-mirror/wine/blob/master/dlls/oleaut32/typelib.c"},"decoder_source":"Wine MSFT TypeLib format structures, static layout reference: https://github.com/wine-mirror/wine/blob/master/dlls/oleaut32/typelib.h and parser: https://github.com/wine-mirror/wine/blob/master/dlls/oleaut32/typelib.c","com_or_dll_calls":False,"input_hashes":[{"source":item["source_path"],"sha256":item["source_sha256"],"resource_sha256":item["resource_sha256"]} for item in decoded],"input_root":str(root),"manifest_path":str(manifest_path.relative_to(REPO)),"extraction_command":f"python scripts/decode_embedded_typelibs.py --root \"{root}\" --manifest \"{manifest_path}\"","component_count":11,"decoded_component_count":len(decoded),"implemented_type_counts":aggregate,"errors":errors,"components":decoded,"limitations":["Only MSFT resources are decoded; any other signature is reported in errors, not silently skipped.","Complex descriptors and imported references are preserved as raw values and listed under unsupported_items.","No method is claimed to be callable or safe for writes based on TypeLib metadata alone."]}


def self_test() -> None:
    assert _type_desc(-65529, b"", {"offset":0,"length":0}, []) == {"raw":-65529,"vt":7,"base_vt":7,"name":"DATE","encoding":"inline"}
    assert _type_desc(-999, b"", {"offset":0,"length":0}, []).get("unsupported")
    typedesc = {"offset":0,"length":8}
    assert _type_desc(0, bytes.fromhex("1a000b400b000b80"), typedesc, [])["name"] == "BOOL"
    try:
        decode_msft(b"SLTG"+bytes(400), source="test", input_path="test", input_sha256="", resource_sha256="", resource_index=1)
    except DecodeError as exc:
        assert "unsupported TypeLib format" in str(exc)
    else:
        raise AssertionError("non-MSFT resource was accepted")
    report = run(ROOT, MANIFEST)
    assert report["decoded_component_count"] == 11 and not report["errors"]
    gis = next(c for c in report["components"] if c["source"] == "GisAttEdit.ocx")
    workarea = next(t for t in gis["types"] if t["name"] == "IWorkArea")
    for method_name in ("Load", "Save"):
        method = next(m for m in workarea["functions"] if m["name"] == method_name)
        assert method["return_type"]["name"] == "HRESULT" and method["signature_status"] == "decoded"
        assert [p["type"]["name"] for p in method["parameters"]] == ["BSTR"]*4 + ["BOOL"]
        assert [p["flags"] for p in method["parameters"]] == [0x31]*4 + [0x0A]
    assert all(len(t["functions"]) == t["method_count"] for c in report["components"] for t in c["types"])



def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("self-test: passed")
        return 0
    report = run(args.root, args.manifest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"decoded components: {report['decoded_component_count']}/11; errors: {len(report['errors'])}; output: {args.output}")
    return 0 if len(report["components"]) == 11 else 1

if __name__ == "__main__":
    raise SystemExit(main())
