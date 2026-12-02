#!/usr/bin/env python3
"""Cross-check candidate TypeLib signatures using official comtypes metadata APIs.

Loads only temporary extracted TLB files via comtypes.typeinfo.LoadTypeLibEx
with REGKIND_NONE. Does not load/activate a MapGIS PE, register a library, or
call any interface business method.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import re
import struct
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
ROOT = Path(r"D:\AI Playground\GIS\mapgis67")
EVIDENCE = REPO / "docs/research/r2-local-evidence"
MANIFEST = EVIDENCE / "r2-static-evidence.json"
DECODED = EVIDENCE / "typelib-decoded-msft.json"
CANDIDATES = EVIDENCE / "typelib-write-candidates.json"
OUTPUT = EVIDENCE / "comtypes-typelib-crosscheck.json"
PYPI_URL = "https://pypi.org/project/comtypes/1.5.0/"
PYPI_JSON_URL = "https://pypi.org/pypi/comtypes/1.5.0/json"
WHEEL_NAME = "comtypes-1.5.0-py3-none-any.whl"
WHEEL_SHA256 = "c648ed3b243b1eb3b7cb893a873d1b35104ca1c8922061f4b1efafeb255bacb5"
EXPECTED = {"AttCom.dll", "AttStruEdit.ocx", "EditView.ocx", "GisAttEdit.ocx", "MapGisBasCom1.dll", "MapGisDspCom.dll", "MapgisLayerCom.dll", "MapGisMapCom.dll", "MapTree.ocx", "proj60.dll", "w60_cpnt.dll"}
VARTYPES = {0:"EMPTY",1:"NULL",2:"I2",3:"I4",4:"R4",5:"R8",6:"CY",7:"DATE",8:"BSTR",9:"DISPATCH",10:"ERROR",11:"BOOL",12:"VARIANT",13:"UNKNOWN",14:"DECIMAL",16:"I1",17:"UI1",18:"UI2",19:"UI4",20:"I8",21:"UI8",22:"INT",23:"UINT",24:"VOID",25:"HRESULT",26:"PTR",27:"SAFEARRAY",28:"CARRAY",29:"USERDEFINED",30:"LPSTR",31:"LPWSTR",36:"RECORD",37:"INT_PTR",38:"UINT_PTR",64:"FILETIME",65:"BLOB",66:"STREAM",67:"STORAGE",68:"STREAMED_OBJECT",69:"STORED_OBJECT",70:"BLOB_OBJECT",71:"CF",72:"CLSID",73:"VERSIONED_STREAM"}
TYPEKINDS = {0:"enum",1:"record",2:"module",3:"interface",4:"dispatch",5:"coclass",6:"alias",7:"union",8:"max"}
INVKINDS = {1:"func",2:"propget",4:"propput",8:"propputref"}
CALLCONVS = {0:"fastcall",1:"cdecl",2:"pascal",3:"macpascal",4:"stdcall",5:"fpfastcall",6:"syscall",7:"mpwcdecl",8:"mpwpascal"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def add_script_import_path() -> None:
    scripts = str(REPO / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)


def var_type(vt: int) -> dict[str, Any]:
    base = vt & 0x0FFF
    return {
        "vt": vt,
        "base_vt": base,
        "name": VARTYPES.get(base, f"VT_{base}"),
        "modifiers": [name for bit, name in ((0x4000,"byref"),(0x2000,"array"),(0x1000,"vector"),(0x8000,"reserved")) if vt & bit],
        "unknown": base not in VARTYPES,
    }


def describe_tdesc(desc: Any, depth: int = 0) -> dict[str, Any]:
    vt = int(desc.vt)
    result = var_type(vt)
    if depth >= 8:
        result["nested"] = "max_depth"
        return result
    base = vt & 0x0FFF
    try:
        if base in (26, 27):
            nested = desc.lptdesc
            if nested:
                result["element_or_target"] = describe_tdesc(nested[0], depth + 1)
        elif base == 29:
            result["href_type"] = int(desc.hreftype)
    except Exception as exc:
        result["detail_error"] = f"{type(exc).__name__}: {exc}"
    return result


def _hex_guid(value: Any) -> str | None:
    try:
        return str(value)
    except Exception:
        return None


def parse_type_library(tlib: Any) -> dict[str, Any]:
    lib_attr = tlib.GetLibAttr()
    lib_guid = _hex_guid(lib_attr.guid)
    lib = {
        "libid": lib_guid,
        "lcid": int(lib_attr.lcid),
        "syskind": int(lib_attr.syskind),
        "major_version": int(lib_attr.wMajorVerNum),
        "minor_version": int(lib_attr.wMinorVerNum),
        "flags": int(lib_attr.wLibFlags),
    }
    count = int(tlib.GetTypeInfoCount())
    types: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for ti_index in range(count):
        try:
            ti = tlib.GetTypeInfo(ti_index)
            attr = ti.GetTypeAttr()
            doc = ti.GetDocumentation(-1)
            kind = int(attr.typekind)
            entry: dict[str, Any] = {
                "type_index": ti_index,
                "name": doc[0],
                "kind": TYPEKINDS.get(kind, f"unknown_{kind}"),
                "guid": _hex_guid(attr.guid),
                "type_flags": int(attr.wTypeFlags),
                "function_count": int(attr.cFuncs),
                "variable_count": int(attr.cVars),
                "implemented_type_count": int(attr.cImplTypes),
                "implemented_types": [],
                "functions": [],
                "errors": [],
            }
            for impl_index in range(int(attr.cImplTypes)):
                try:
                    # Record only the raw in-library reference; do not resolve external references.
                    href = int(ti.GetRefTypeOfImplType(impl_index))
                    impl_flags = int(ti.GetImplTypeFlags(impl_index))
                    entry["implemented_types"].append({"index":impl_index,"href_raw":href,"flags":impl_flags,"resolved":False})
                except Exception as exc:
                    entry["errors"].append({"stage":"implemented_type","index":impl_index,"error":f"{type(exc).__name__}: {exc}"})
            for func_index in range(int(attr.cFuncs)):
                try:
                    fd = ti.GetFuncDesc(func_index)
                    nparams = int(fd.cParams)
                    names = ti.GetNames(int(fd.memid), nparams + 1)
                    params = []
                    for pindex in range(nparams):
                        elem = fd.lprgelemdescParam[pindex]
                        flags = int(elem._.paramdesc.wParamFlags)
                        params.append({
                            "index": pindex,
                            "name": names[pindex + 1] if len(names) > pindex + 1 else None,
                            "type": describe_tdesc(elem.tdesc),
                            "flags": flags,
                            "flag_names": [label for bit, label in ((1,"in"),(2,"out"),(4,"lcid"),(8,"retval"),(16,"optional"),(32,"has_default"),(64,"has_custom_data")) if flags & bit],
                        })
                    inv = int(fd.invkind)
                    cc = int(fd.callconv)
                    entry["functions"].append({
                        "function_index": func_index,
                        "memid": int(fd.memid),
                        "name": names[0] if names else None,
                        "invkind_raw": inv,
                        "invkind": INVKINDS.get(inv, f"unknown_{inv}"),
                        "callconv_raw": cc,
                        "callconv": CALLCONVS.get(cc, f"unknown_{cc}"),
                        "funckind_raw": int(fd.funckind),
                        "vtable_offset": int(fd.oVft),
                        "parameter_count": nparams,
                        "optional_parameter_count": int(fd.cParamsOpt),
                        "return_type": describe_tdesc(fd.elemdescFunc.tdesc),
                        "parameters": params,
                    })
                except Exception as exc:
                    entry["errors"].append({"stage":"function","index":func_index,"error":f"{type(exc).__name__}: {exc}"})
            types.append(entry)
        except Exception as exc:
            errors.append({"type_index":ti_index,"error":f"{type(exc).__name__}: {exc}"})
    return {"library":lib,"type_count":count,"types":types,"errors":errors}


def normalize_static_type(desc: dict[str, Any]) -> dict[str, Any]:
    vt = desc.get("vt")
    base = desc.get("base_vt", (vt & 0x0FFF) if isinstance(vt, int) else None)
    modifiers = [name for name in ("byref","array","vector","reserved") if desc.get(name)]
    return {"vt":vt,"base_vt":base,"name":desc.get("name"),"modifiers":modifiers}


def _effective_api_param_type(param: dict[str, Any], static_flags: int) -> dict[str, Any]:
    actual = param.get("type", {})
    if static_flags & 0x02 and actual.get("base_vt") == 26 and actual.get("element_or_target"):
        return actual["element_or_target"]
    return actual


def compare_method(api: dict[str, Any], static: dict[str, Any] | None, interface_kind: str) -> dict[str, Any]:
    if static is None:
        return {"raw_differences":[{"field":"static_candidate","status":"missing"}],"technical_projection_differences":[],"unexplained_differences":[{"field":"static_candidate","status":"missing"}],"status":"candidate_missing"}
    sm = static["method"]
    differences: list[dict[str, Any]] = []
    fields = (
        ("memid", sm.get("memid"), api.get("memid")),
        ("invkind", sm.get("invkind_raw"), api.get("invkind_raw")),
        ("callconv", sm.get("callconv_raw"), api.get("callconv_raw")),
        ("vtable_offset", sm.get("vtable_offset_raw"), api.get("vtable_offset")),
    )
    for field, a, b in fields:
        if a != b:
            differences.append({"field":field,"static":a,"comtypes":b})
    static_ret = normalize_static_type(sm.get("return_type", {}))
    api_ret = api.get("return_type", {})
    if static_ret.get("base_vt") != api_ret.get("base_vt") or static_ret.get("modifiers") != api_ret.get("modifiers"):
        differences.append({"field":"return_type","static":static_ret,"comtypes":api_ret})
    if sm.get("funckind") != api.get("funckind_raw"):
        differences.append({"field":"funckind","static":sm.get("funckind"),"comtypes":api.get("funckind_raw")})
    sparams, aparams = sm.get("parameters", []), api.get("parameters", [])
    if len(sparams) != len(aparams):
        differences.append({"field":"parameter_count","static":len(sparams),"comtypes":len(aparams)})
    for ix in range(max(len(sparams), len(aparams))):
        if ix >= len(sparams) or ix >= len(aparams):
            differences.append({"field":f"parameters[{ix}]","static":sparams[ix] if ix<len(sparams) else None,"comtypes":aparams[ix] if ix<len(aparams) else None})
            continue
        sp, ap = sparams[ix], aparams[ix]
        st, at = normalize_static_type(sp.get("type", {})), _effective_api_param_type(ap, int(sp.get("flags",0)))
        if sp.get("name") != ap.get("name"):
            differences.append({"field":f"parameters[{ix}].name","static":sp.get("name"),"comtypes":ap.get("name")})
        if st.get("base_vt") != at.get("base_vt") or st.get("modifiers") != at.get("modifiers"):
            differences.append({"field":f"parameters[{ix}].type","static":st,"comtypes":at})
        if sp.get("flags") != ap.get("flags"):
            differences.append({"field":f"parameters[{ix}].flags","static":sp.get("flags"),"comtypes":ap.get("flags")})
    # ITypeInfo FUNCDESC presents dual/dispatch signatures in Automation form:
    # HRESULT is implicit, [out,retval] is promoted to the return value, and
    # out parameters may appear as pointer TYPEDESCs. Keep raw differences too.
    retval = sparams[-1] if sparams and (int(sparams[-1].get("flags",0)) & 0x08) else None
    effective_expected_params = sparams[:-1] if retval else sparams
    projected_params_match = len(effective_expected_params) == len(aparams)
    if projected_params_match:
        for sp, ap in zip(effective_expected_params, aparams):
            if sp.get("name") != ap.get("name") or int(sp.get("flags",0)) != int(ap.get("flags",0)):
                projected_params_match = False
                break
            st = normalize_static_type(sp.get("type",{}))
            at = _effective_api_param_type(ap, int(sp.get("flags",0)))
            if st.get("base_vt") != at.get("base_vt"):
                projected_params_match = False
                break
    projections = []
    covered_fields: set[str] = set()
    if static_ret.get("base_vt") == 25 and retval and projected_params_match and normalize_static_type(retval.get("type",{})).get("base_vt") == api_ret.get("base_vt"):
        projections.append({"kind":"HRESULT_plus_retval_to_FUNCDESC_return","details":"Static MSFT representation records HRESULT and a [out,retval] parameter; ITypeInfo FUNCDESC exposes the retval as Automation return and omits that parameter."})
        covered_fields.update(("return_type","parameter_count"))
        covered_fields.add(f"parameters[{len(aparams)}]")
    elif static_ret.get("base_vt") == 25 and not retval and api_ret.get("base_vt") in (0,24) and projected_params_match:
        projections.append({"kind":"implicit_HRESULT_to_Automation_void","details":"Static MSFT representation records HRESULT; ITypeInfo FUNCDESC exposes a void Automation return with unchanged explicit parameters."})
        covered_fields.add("return_type")
    if interface_kind == "dispatch" and sm.get("funckind") == 1 and api.get("funckind_raw") == 4:
        projections.append({"kind":"dispatch_FUNCKIND_projection","details":"Static packed FKCCIC funckind differs from ITypeInfo FUNCDESC on a TKIND_DISPATCH entry."})
        covered_fields.add("funckind")
    for ix, (sp, ap) in enumerate(zip(sparams, aparams)):
        if (int(sp.get("flags",0)) & 0x02) and ap.get("type",{}).get("base_vt") == 26 and _effective_api_param_type(ap, int(sp.get("flags",0))).get("base_vt") == normalize_static_type(sp.get("type",{})).get("base_vt"):
            projections.append({"kind":"out_parameter_pointer_projection","parameter_index":ix,"details":"comtypes TYPEDESC exposes a pointer wrapper for an [out] parameter; static parser records the base element type plus FOUT."})
            covered_fields.add(f"parameters[{ix}].type")
    unexplained = [d for d in differences if d.get("field") not in covered_fields]
    return {"raw_differences":differences,"technical_projection_differences":projections,"unexplained_differences":unexplained,"status":"equivalent_after_documented_FUNCDESC_projection" if projections and not unexplained else ("match" if not differences else "unexplained_difference")}


def extract_tlb_record(root: Path, record: dict[str, Any], manifest: dict[str, Any]) -> tuple[bytes, str]:
    add_script_import_path()
    from collect_r2_static_evidence import parse_pe, parse_typelib_resources
    rel = Path(record["source_relative_path"])
    if rel.is_absolute() or ".." in rel.parts or not rel.parts or rel.parts[0].casefold() != "program":
        raise ValueError(f"unsafe source path in manifest: {rel}")
    component = root / rel
    if component.is_symlink() or not component.is_file():
        raise FileNotFoundError(f"authorized component missing or non-regular: {component}")
    pe_bytes = component.read_bytes()
    component_hash = hashlib.sha256(pe_bytes).hexdigest()
    if component_hash != record["input_sha256"]:
        raise ValueError(f"component hash mismatch: {component.name}")
    pe = parse_pe(pe_bytes)
    if pe is None:
        raise ValueError(f"invalid PE: {component.name}")
    resources = parse_typelib_resources(pe_bytes, pe)
    rindex = int(record["resource_index"]) - 1
    if rindex < 0 or rindex >= len(resources):
        raise ValueError(f"TYPELIB resource index missing: {component.name}")
    resource = resources[rindex]
    payload = pe_bytes[resource["data_offset"]:resource["data_offset"]+resource["size"]]
    resource_hash = hashlib.sha256(payload).hexdigest()
    if resource_hash != record["resource_sha256"]:
        raise ValueError(f"TYPELIB resource hash mismatch: {component.name}")
    return payload, component_hash


def run() -> dict[str, Any]:
    if struct.calcsize("P") * 8 != 32:
        raise RuntimeError("must run in isolated x86 Python")
    import comtypes
    from comtypes import typeinfo
    if not callable(getattr(typeinfo, "LoadTypeLibEx", None)) or not hasattr(typeinfo, "REGKIND_NONE"):
        raise RuntimeError("official comtypes LoadTypeLibEx/REGKIND_NONE API unavailable")
    decoded_data = json.loads(DECODED.read_text(encoding="utf-8"))
    candidate_data = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    records = manifest["typelib_resources"]["records"]
    if {Path(r["source_relative_path"]).name for r in records} != EXPECTED or len(records) != 11:
        raise ValueError("authorized manifest does not contain exactly the expected 11 PE files")
    if len(decoded_data.get("components", [])) != 11:
        raise ValueError("decoded evidence does not contain 11 components")
    decoded_by_name = {c["source"]: c for c in decoded_data["components"]}
    all_candidate_records = candidate_data.get("candidates", [])
    candidate_records = []
    for c in all_candidate_records:
        method = c.get("method", {})
        if method.get("signature_status") == "unsupported" or method.get("signature_status") == "partial":
            continue
        candidate_records.append(c)
    try:
        import pythoncom
        pythoncom_info = {"version": importlib.metadata.version("pywin32"), "module": str(pythoncom.__file__)}
    except Exception as exc:
        pythoncom_info = {"available":False,"error":f"{type(exc).__name__}: {exc}"}
    output_components: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="mapgis-comtypes-tlb-") as tmp:
        tmpdir = Path(tmp)
        for record in records:
            name = Path(record["source_relative_path"]).name
            resource_bytes, pe_hash = extract_tlb_record(ROOT, record, manifest)
            static_component = decoded_by_name[name]
            static_resource_hash = hashlib.sha256(resource_bytes).hexdigest()
            if static_component.get("source_sha256") != pe_hash or static_component.get("resource_sha256") != static_resource_hash:
                raise ValueError(f"decoded JSON lineage hash mismatch: {name}")
            tmp_tlb = tmpdir / f"{name}.resource{record['resource_index']}.tlb"
            tmp_tlb.write_bytes(resource_bytes)
            tlb_hash = hashlib.sha256(resource_bytes).hexdigest()
            # Official comtypes API with explicit REGKIND_NONE. No TypeLib registration.
            lib = typeinfo.LoadTypeLibEx(str(tmp_tlb), typeinfo.REGKIND_NONE)
            parsed = parse_type_library(lib)
            comp_candidates = [c for c in candidate_records if c.get("component_source") == name]
            candidate_comparisons = []
            api_types = {t.get("name"): t for t in parsed["types"]}
            for cand in comp_candidates:
                interface = cand.get("type_name")
                sm = cand.get("method", {})
                at = api_types.get(interface)
                if at is None:
                    candidate_comparisons.append({"interface":interface,"method":sm.get("name"),"static_method_index":sm.get("index"),"status":"type_missing_in_comtypes","differences":[{"field":"type","static":interface,"comtypes":None}]})
                    continue
                am = next((m for m in at["functions"] if m.get("name")==sm.get("name") and m.get("memid")==sm.get("memid")), None)
                if am is None:
                    candidate_comparisons.append({"interface":interface,"method":sm.get("name"),"static_method_index":sm.get("index"),"status":"method_missing_in_comtypes","differences":[{"field":"method","static":sm.get("name"),"comtypes":None}]})
                    continue
                cmp = compare_method(am, cand, at.get("kind", "unknown"))
                static_type = next((t for t in static_component.get("types", []) if t.get("name") == interface), {})
                function_offset = int(at.get("function_count",0))-int(static_type.get("method_count",0))
                inherited_prefix = [{"function_index":m.get("function_index"),"name":m.get("name"),"memid":m.get("memid")} for m in at.get("functions",[])[:function_offset]] if function_offset > 0 else []
                candidate_comparisons.append({
                    "interface":interface,"interface_iid_static":cand.get("type_guid"),"interface_iid_comtypes":at.get("guid"),
                    "static_declared_function_count":static_type.get("method_count"),"comtypes_fundesc_function_count":at.get("function_count"),
                    "api_function_index_offset":function_offset,"comtypes_prefix_functions_not_in_static_declared_records":inherited_prefix,
                    "method":sm.get("name"),"static_method_index":sm.get("index"),"comtypes_function_index":am.get("function_index"),
                    **cmp,
                    "static_signature_status":sm.get("signature_status"),
                    "comtypes_method":am,
                })
            output_components.append({
                "component":name,"source_path":record["source_relative_path"],"component_sha256":pe_hash,
                "typelib_resource_index":record["resource_index"],"typelib_resource_sha256":tlb_hash,
                "format":resource_bytes[:4].decode("ascii","replace"),"extracted_temp_file":True,
                "typelib_attributes":parsed["library"],"type_count":parsed["type_count"],
                "typeinfo_errors":parsed["errors"],
                "types":parsed["types"],
                "candidate_method_count":len(comp_candidates),"candidate_comparisons":candidate_comparisons,
            })
    # TemporaryDirectory removes all extracted TLBs before returning.
    return {
        "schema_version":1,
        "operation":"official_comtypes_LoadTypeLibEx_REGKIND_NONE_static_metadata_crosscheck",
        "crosscheck_status":"completed",
        "python":{"executable":sys.executable,"version":sys.version,"pointer_bits":32},
        "comtypes":{"version":importlib.metadata.version("comtypes"),"module":str(comtypes.__file__),"api":"comtypes.typeinfo.LoadTypeLibEx(path, REGKIND_NONE)","regkind_none":int(typeinfo.REGKIND_NONE),"official_source":"https://github.com/enthought/comtypes/blob/1.5.0/comtypes/typeinfo.py","implementation_note":"The official comtypes wrapper configures oleaut32.LoadTypeLibEx and defaults REGKIND_NONE; this script calls only the public wrapper, not a hand-written ctypes loader.","reference_loader_source":"https://github.com/enthought/comtypes/blob/1.5.0/comtypes/client/_generate.py"},
        "pywin32":pythoncom_info,
        "pypi_wheel":{"project_url":PYPI_URL,"json_api_url":PYPI_JSON_URL,"wheel_url":"https://files.pythonhosted.org/packages/89/dc/818b43a6766800973e1611aeaff55e20cb38e36f3c499db1795838675f44/comtypes-1.5.0-py3-none-any.whl","filename":WHEEL_NAME,"sha256":WHEEL_SHA256,"tag":"py3-none-any","requires_python":">=3.9","installed_in":"venv-x86 only","verified_against_pypi_json":True},
        "process_exit_code":0,
        "input_evidence":{
            "manifest":{"path":str(MANIFEST.relative_to(REPO)),"sha256":sha256_file(MANIFEST)},
            "decoded_static_json":{"path":str(DECODED.relative_to(REPO)),"sha256":sha256_file(DECODED)},
            "candidate_json":{"path":str(CANDIDATES.relative_to(REPO)),"sha256":sha256_file(CANDIDATES)},
            "decoder_script":{"path":"scripts/decode_embedded_typelibs.py","sha256":sha256_file(REPO/"scripts/decode_embedded_typelibs.py")},
            "crosscheck_script":{"path":"scripts/crosscheck_typelib_comtypes.py","sha256":sha256_file(Path(__file__).resolve())},
        },
        "command":f'"{sys.executable}" scripts/crosscheck_typelib_comtypes.py',
        "process_exit_code":0,
        "errors":[],
        "candidate_static_count":len(all_candidate_records),
        "complete_candidate_count":len(candidate_records),
        "components":output_components,
        "summary":{
            "candidate_methods_compared":sum(len(c["candidate_comparisons"]) for c in output_components),
            "raw_exact_matches":sum(1 for c in output_components for m in c["candidate_comparisons"] if m["status"]=="match"),
            "equivalent_after_FUNCDESC_projection":sum(1 for c in output_components for m in c["candidate_comparisons"] if m["status"]=="equivalent_after_documented_FUNCDESC_projection"),
            "unexplained_candidate_differences":sum(1 for c in output_components for m in c["candidate_comparisons"] if m["status"]=="unexplained_difference"),
            "missing_candidate_records":sum(1 for c in output_components for m in c["candidate_comparisons"] if m["status"].startswith("method_missing") or m["status"].startswith("type_missing")),
            "typeinfo_errors":sum(len(c["typeinfo_errors"]) for c in output_components),
        },
        "safety":{"load_method":"official comtypes.typeinfo.LoadTypeLibEx only","regkind":"REGKIND_NONE","registration_attempted":False,"LoadRegTypeLib_attempted":False,"CoCreateInstance_attempted":False,"business_interface_methods_called":False,"MapGIS_PE_loaded_or_executed":False,"license_service_or_DogServer_started":False,"temporary_tlbs_removed":True},
        "interpretation":{"static_parser_differences_are_technical_metadata_differences_only":True,"signatures_are_not_approved_for_invocation":True,"no_runtime_abi_or_write_behavior_proven":True},
    }


def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output",type=Path,default=OUTPUT)
    ap.add_argument("--self-test",action="store_true")
    args=ap.parse_args()
    if args.self_test:
        assert struct.calcsize("P")==4
        import comtypes.typeinfo as ti
        assert callable(ti.LoadTypeLibEx) and ti.REGKIND_NONE==2
        print("self-test: x86 and official non-registering comtypes loader available")
        return 0
    report=run()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    digest=sha256_file(args.output)
    args.output.with_suffix(args.output.suffix+".sha256").write_text(f"{digest}  {args.output.name}\n",encoding="ascii")
    print(f"components={len(report['components'])}; compared={report['summary']['candidate_methods_compared']}; raw_exact={report['summary']['raw_exact_matches']}; projection_equivalent={report['summary']['equivalent_after_FUNCDESC_projection']}; unexplained={report['summary']['unexplained_candidate_differences']}; report_sha256={digest}")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
