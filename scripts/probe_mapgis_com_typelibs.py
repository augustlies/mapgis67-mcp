#!/usr/bin/env python3
"""Read registered COM TypeLib metadata with 32-bit pywin32, without activation."""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path
from typing import Any, Callable


DISCLAIMER = (
    "This probe reads registered TypeLib metadata only. It does not activate COM "
    "classes, register components, or call business methods. Use only on a Windows "
    "installation and software for which you have valid authorization. An archived "
    "TypeLib or runtime backup is not proof of a MapGIS license."
)

TYPEKINDS = {
    0: "enum",
    1: "record",
    2: "module",
    3: "interface",
    4: "dispatch",
    5: "coclass",
    6: "alias",
    7: "union",
    8: "max",
}

INVKINDS = {
    1: "func",
    2: "propget",
    4: "propput",
    8: "propputref",
}

CALLCONVS = {
    0: "fastcall",
    1: "cdecl",
    2: "mscpascal_pascal",
    3: "macpascal",
    4: "stdcall",
    5: "fpfastcall",
    6: "syspascal",
    7: "mpwcdecl",
    8: "mpwpascal",
}

PARAMFLAGS = {
    0x01: "FIN",
    0x02: "FOUT",
    0x04: "FLCID",
    0x08: "FRETVAL",
    0x10: "FOPT",
    0x20: "FHASDEFAULT",
    0x40: "FHASCUSTDATA",
}

VARTYPES = {
    0: "EMPTY",
    1: "NULL",
    2: "I2",
    3: "I4",
    4: "R4",
    5: "R8",
    6: "CY",
    7: "DATE",
    8: "BSTR",
    9: "DISPATCH",
    10: "ERROR",
    11: "BOOL",
    12: "VARIANT",
    13: "UNKNOWN",
    14: "DECIMAL",
    16: "I1",
    17: "UI1",
    18: "UI2",
    19: "UI4",
    20: "I8",
    21: "UI8",
    22: "INT",
    23: "UINT",
    24: "VOID",
    25: "HRESULT",
    26: "PTR",
    27: "SAFEARRAY",
    28: "CARRAY",
    29: "USERDEFINED",
    30: "LPSTR",
    31: "LPWSTR",
    36: "RECORD",
    37: "INT_PTR",
    38: "UINT_PTR",
    64: "FILETIME",
    65: "BLOB",
    66: "STREAM",
    67: "STORAGE",
    68: "STREAMED_OBJECT",
    69: "STORED_OBJECT",
    70: "BLOB_OBJECT",
    71: "CF",
    72: "CLSID",
    73: "VERSIONED_STREAM",
    0x1000: "VECTOR",
    0x2000: "ARRAY",
    0x4000: "BYREF",
    0x8000: "RESERVED",
}


def _value(value: Any) -> Any:
    """Convert pywin32 values into JSON-compatible primitives."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, (tuple, list)):
        return [_value(item) for item in value]
    return str(value)


def _sequence_items(value: Any) -> list[Any] | None:
    """Read tuple-compatible pywin32 COM structures, including extension wrappers."""
    if isinstance(value, (str, bytes, bytearray)):
        return None
    try:
        count = len(value)
        return [value[index] for index in range(count)]
    except (TypeError, AttributeError, IndexError, KeyError):
        return None


def _named_constant(module: Any, prefix: str, value: int, table: dict[int, str]) -> str:
    for name, number in vars(module).items():
        if name.startswith(prefix) and number == value:
            return name
    return table.get(value, f"unknown_{value}")


def _type_description(
    tdesc: Any,
    pythoncom: Any,
    type_info: Any | None = None,
    depth: int = 0,
) -> dict[str, Any]:
    if depth > 8:
        return {"description": "maximum_type_depth_reached", "raw": _value(tdesc)}
    tdesc_items = _sequence_items(tdesc)
    if not tdesc_items:
        return {"description": "unrecognized_typedesc", "raw": _value(tdesc)}

    vartype = int(tdesc_items[0])
    base_vartype = vartype & 0x0FFF
    result: dict[str, Any] = {
        "vt": vartype,
        "base_vt": base_vartype,
        "name": VARTYPES.get(base_vartype, f"VT_{base_vartype}"),
    }
    if vartype & 0x4000:
        result["byref"] = True
    if vartype & 0x2000:
        result["array"] = True
    if vartype & 0x1000:
        result["vector"] = True

    if base_vartype in (26, 27) and len(tdesc_items) > 1:
        result["element_type"] = _type_description(
            tdesc_items[1], pythoncom, type_info, depth + 1
        )
    elif base_vartype == 29 and len(tdesc_items) > 1 and type_info is not None:
        try:
            referenced = type_info.GetRefTypeInfo(tdesc_items[1])
            result["user_type"] = referenced.GetDocumentation(-1)[0]
            result["user_type_guid"] = str(referenced.GetTypeAttr()[0])
        except Exception as exc:  # pywin32 exposes COM errors as varied exception classes.
            result["user_type_error"] = str(exc)
            result["href_type"] = _value(tdesc_items[1])
    elif len(tdesc_items) > 1:
        result["detail"] = _value(tdesc_items[1])
    return result


def _param_description(element_desc: Any, pythoncom: Any, type_info: Any) -> dict[str, Any]:
    element_items = _sequence_items(element_desc)
    if element_items is None or len(element_items) < 2:
        return {"type": _type_description(element_desc, pythoncom, type_info), "error": "bad ELEMDESC"}

    tdesc, param_desc = element_items[0], element_items[1]
    flags = 0
    default_value = None
    param_items = _sequence_items(param_desc)
    if param_items is not None and len(param_items) > 1:
        flags = int(param_items[1])
        if flags & 0x20 and len(param_items) > 0:
            try:
                default_value = _value(param_items[0].GetValue())
            except Exception:
                default_value = "present_but_unreadable"

    return {
        "type": _type_description(tdesc, pythoncom, type_info),
        "paramflags": flags,
        "paramflag_names": [name for bit, name in PARAMFLAGS.items() if flags & bit],
        "default_value": default_value,
    }


def _normalize_func_desc(func: Any) -> dict[str, Any]:
    """Normalize pywin32's sequence wrapper and the 11-slot raw FUNCDESC tuple."""
    fields = _sequence_items(func)
    if fields is not None and len(fields) == 11:
        return {
            "memid": int(fields[0]),
            "parameters": fields[3] or [],
            "funckind": int(fields[4]),
            "invkind": int(fields[5]),
            "callconv": int(fields[6]),
            "c_params": int(fields[7]),
            "c_params_opt": int(fields[8]),
            "o_vft": int(fields[9]),
            "return_desc": fields[2],
            "function_flags": int(fields[10]),
        }
    if fields is not None and len(fields) == 10:
        # Current pywin32 PyFUNCDESC sequence, see PyFUNCDESC.cpp tupleitem annotations.
        # https://github.com/mhammond/pywin32/blob/main/com/win32com/src/extensions/PyFUNCDESC.cpp
        params = fields[2] or []
        return {
            "memid": int(fields[0]),
            "parameters": params,
            "funckind": int(fields[3]),
            "invkind": int(fields[4]),
            "callconv": int(fields[5]),
            "c_params": len(params),
            "c_params_opt": int(fields[6]),
            "o_vft": int(fields[7]),
            "return_desc": fields[8],
            "function_flags": int(fields[9]),
        }
    field_count = len(fields) if fields is not None else "non-sequence"
    raise ValueError(f"unsupported FUNCDESC representation with {field_count} fields")


def _format_library_spec(spec: Any) -> tuple[Any, Any, Any, Any, Any]:
    if not isinstance(spec, (tuple, list)) or len(spec) < 4:
        raise ValueError(f"unexpected EnumTypeLibs item: {spec!r}")
    flags = spec[4] if len(spec) > 4 else None
    return spec[0], int(spec[1]), int(spec[2]), int(spec[3]), flags


def _inspect_type_library(spec: Any, pythoncom: Any) -> dict[str, Any]:
    guid, lcid, major, minor, registry_flags = _format_library_spec(spec)
    item: dict[str, Any] = {
        "registry_entry": {
            "libid": str(guid),
            "lcid": lcid,
            "major_version": major,
            "minor_version": minor,
            "flags": _value(registry_flags),
        },
        "types": [],
        "errors": [],
    }
    try:
        library = pythoncom.LoadRegTypeLib(guid, major, minor, lcid)
        attr = library.GetLibAttr()
        item["attributes"] = {
            "libid": str(attr[0]),
            "lcid": int(attr[1]),
            "syskind": int(attr[2]),
            "syskind_name": _named_constant(pythoncom, "SYS_", int(attr[2]), {}),
            "major_version": int(attr[3]),
            "minor_version": int(attr[4]),
            "flags": int(attr[5]) if len(attr) > 5 else None,
        }
        try:
            doc = library.GetDocumentation(-1)
            item["documentation"] = {
                "name": _value(doc[0]),
                "help_string": _value(doc[1]),
                "help_context": _value(doc[2]),
                "help_file": _value(doc[3]),
            }
        except Exception as exc:
            item["errors"].append({"stage": "library_documentation", "error": str(exc)})

        for index in range(library.GetTypeInfoCount()):
            try:
                type_info = library.GetTypeInfo(index)
                type_attr = type_info.GetTypeAttr()
                kind = int(type_attr[7])
                try:
                    documentation = type_info.GetDocumentation(-1)
                    type_name = _value(documentation[0])
                    help_string = _value(documentation[1])
                except Exception as exc:
                    type_name = f"type_{index}"
                    help_string = None
                    item["errors"].append({
                        "stage": "type_documentation",
                        "type_index": index,
                        "error": str(exc),
                    })

                type_entry: dict[str, Any] = {
                    "index": index,
                    "name": type_name,
                    "help_string": help_string,
                    "type_kind": kind,
                    "type_kind_name": TYPEKINDS.get(kind, f"unknown_{kind}"),
                    "guid": str(type_attr[0]),
                    "iid": str(type_attr[0]) if kind in (3, 4) else None,
                    "clsid": str(type_attr[0]) if kind == 5 else None,
                    "function_count": int(type_attr[8]),
                    "variable_count": int(type_attr[9]),
                    "functions": [],
                }

                for func_index in range(int(type_attr[8])):
                    try:
                        func = _normalize_func_desc(type_info.GetFuncDesc(func_index))
                        memid = func["memid"]
                        invkind = func["invkind"]
                        callconv = func["callconv"]
                        try:
                            names = type_info.GetNames(memid)
                        except Exception as exc:
                            names = [f"member_{memid}"]
                            item["errors"].append({
                                "stage": "function_names",
                                "type_index": index,
                                "function_index": func_index,
                                "error": str(exc),
                            })
                        params = [
                            _param_description(param, pythoncom, type_info)
                            for param in func["parameters"]
                        ]
                        type_entry["functions"].append({
                            "memid": memid,
                            "name": _value(names[0]) if names else f"member_{memid}",
                            "parameter_names": [_value(name) for name in names[1:]],
                            "funckind": func["funckind"],
                            "invkind": invkind,
                            "invkind_name": INVKINDS.get(invkind, f"unknown_{invkind}"),
                            "callconv": callconv,
                            "callconv_name": CALLCONVS.get(callconv, f"unknown_{callconv}"),
                            "c_params": func["c_params"],
                            "c_params_opt": func["c_params_opt"],
                            "o_vft": func["o_vft"],
                            "function_flags": func["function_flags"],
                            "return_type": _type_description(
                                func["return_desc"][0], pythoncom, type_info
                            ),
                            "parameters": params,
                        })
                    except Exception as exc:
                        item["errors"].append({
                            "stage": "function",
                            "type_index": index,
                            "function_index": func_index,
                            "error": str(exc),
                        })
                item["types"].append(type_entry)
            except Exception as exc:
                item["errors"].append({"stage": "type_info", "type_index": index, "error": str(exc)})
    except Exception as exc:
        item["errors"].append({"stage": "load_typelib", "error": str(exc)})
    return item


def probe(pythoncom: Any) -> dict[str, Any]:
    result: dict[str, Any] = {
        "schema_version": 1,
        "probe": "registered_com_typelib_metadata_only",
        "process_bits": struct.calcsize("P") * 8,
        "disclaimer": DISCLAIMER,
        "libraries": [],
        "errors": [],
    }
    if result["process_bits"] != 32:
        result["errors"].append({
            "stage": "architecture_check",
            "error": "Run with 32-bit Python and 32-bit pywin32 to inspect 32-bit registrations.",
        })
        return result
    try:
        specs = pythoncom.EnumTypeLibs()
    except Exception as exc:
        result["errors"].append({"stage": "enumerate_typelibs", "error": str(exc)})
        return result

    for index, spec in enumerate(specs):
        try:
            result["libraries"].append(_inspect_type_library(spec, pythoncom))
        except Exception as exc:
            result["errors"].append({"stage": "library", "index": index, "error": str(exc)})
    return result


def render_text(result: dict[str, Any]) -> str:
    lines = ["MapGIS COM TypeLib metadata probe", DISCLAIMER, ""]
    if result["errors"]:
        lines.append("Probe errors:")
        lines.extend(f"- {entry}" for entry in result["errors"])
    for library in result["libraries"]:
        reg = library["registry_entry"]
        attrs = library.get("attributes", {})
        lines.append(
            f"TypeLib {reg['libid']} v{reg['major_version']}.{reg['minor_version']} "
            f"LCID={attrs.get('lcid', reg['lcid'])} SYSKIND={attrs.get('syskind_name', 'unknown')}"
        )
        doc = library.get("documentation", {})
        if doc.get("name"):
            lines.append(f"  Name: {doc['name']}")
        for type_entry in library["types"]:
            identity = type_entry.get("iid") or type_entry.get("clsid") or type_entry.get("guid")
            lines.append(
                f"  {type_entry['type_kind_name']} {type_entry['name']} "
                f"GUID={identity}"
            )
            for function in type_entry["functions"]:
                params = ", ".join(
                    f"{pname}: {param['type'].get('name')} flags=0x{param['paramflags']:02x}"
                    for pname, param in zip(
                        function["parameter_names"], function["parameters"]
                    )
                )
                lines.append(
                    f"    memid={function['memid']} {function['name']} "
                    f"invkind={function['invkind_name']} callconv={function['callconv_name']} "
                    f"returns={function['return_type'].get('name')} ({params})"
                )
        lines.extend(f"  Error: {error}" for error in library["errors"])
    return "\n".join(lines) + "\n"


class _FakeSequence:
    """Model pywin32's tuple-compatible extension structures."""

    def __init__(self, values: Any) -> None:
        self.values = values

    def __len__(self) -> int:
        return len(self.values)

    def __getitem__(self, index: int) -> Any:
        return self.values[index]


class _FakeTypeInfo:
    def __init__(self) -> None:
        self.functions = [
            (
                7,
                None,
                ((25,), None),
                [((8,), (None, 0x31)), ((0x400B,), (None, 0x0A))],
                0,
                1,
                4,
                2,
                0,
                0,
                0,
            ),
            (
                10,
                None,
                [((8,), (None, 0x0A))],
                4,
                2,
                4,
                0,
                0,
                ((25,), None),
                0,
            ),
            (
                10,
                None,
                [((8,), (None, 0x01))],
                4,
                4,
                4,
                0,
                0,
                ((25,), None),
                0,
            ),
        ]

    def GetTypeAttr(self) -> tuple[Any, ...]:
        return ("{11111111-2222-3333-4444-555555555555}", 0, 0, 0, 0, None, 0, 4, 3, 0, 0, 0, 0, 0, 1, 0, None, None)

    def GetDocumentation(self, index: int) -> tuple[str, str, int, str]:
        return ("IExample", "synthetic interface", 0, "")

    def GetFuncDesc(self, index: int) -> Any:
        func = list(self.functions[index])
        param_index = 3 if len(func) == 11 else 2
        func[param_index] = [
            _FakeSequence((_FakeSequence(param[0]), _FakeSequence(param[1])))
            for param in (func[param_index] or [])
        ]
        return _FakeSequence(func)

    def GetNames(self, memid: int) -> tuple[str, ...]:
        if memid == 7:
            return ("Load", "fName", "rtl")
        if memid == 10 and self.functions[1][4] == 2:
            return ("Caption", "value")
        return ("Caption", "value")


class _FakeTypeLibrary:
    def GetLibAttr(self) -> tuple[Any, ...]:
        return ("{AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE}", 1033, 1, 1, 0, 0)

    def GetDocumentation(self, index: int) -> tuple[str, str, int, str]:
        return ("SyntheticTypeLib", "synthetic only", 0, "")

    def GetTypeInfoCount(self) -> int:
        return 1

    def GetTypeInfo(self, index: int) -> _FakeTypeInfo:
        return _FakeTypeInfo()


class _FakePythonCom:
    SYS_WIN32 = 1

    @staticmethod
    def EnumTypeLibs() -> list[tuple[str, int, int, int, int]]:
        return [("{AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE}", 1033, 1, 0, 0)]

    @staticmethod
    def LoadRegTypeLib(guid: str, major: int, minor: int, lcid: int) -> _FakeTypeLibrary:
        return _FakeTypeLibrary()


def self_test() -> None:
    library = _inspect_type_library(_FakePythonCom.EnumTypeLibs()[0], _FakePythonCom)
    assert library["attributes"]["syskind_name"] == "SYS_WIN32"
    functions = library["types"][0]["functions"]
    assert functions[0]["parameters"][0]["paramflags"] == 0x31
    assert functions[0]["parameters"][1]["paramflags"] == 0x0A
    assert functions[0]["return_type"]["name"] == "HRESULT"
    assert functions[0]["c_params"] == 2 and functions[0]["callconv"] == 4
    assert functions[1]["invkind_name"] == "propget"
    assert functions[1]["parameters"][0]["paramflags"] == 0x0A
    assert functions[2]["invkind_name"] == "propput"
    assert functions[2]["parameters"][0]["paramflags"] == 0x01
    rendered = render_text({"errors": [], "libraries": [library]})
    assert "flags=0x31" in rendered and "propget" in rendered and "propput" in rendered
    print("synthetic TypeLib metadata test passed; no real COM or MapGIS component loaded")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json-output", type=Path, help="write JSON report to this path")
    parser.add_argument("--text-output", type=Path, help="write readable text report to this path")
    parser.add_argument("--self-test", action="store_true", help="run only synthetic metadata tests")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return 0

    if struct.calcsize("P") != 4:
        parser.error("run this script with 32-bit Python and 32-bit pywin32")
    try:
        import pythoncom  # type: ignore[import-not-found]
    except ImportError as exc:
        parser.error(f"pywin32 pythoncom is required: {exc}")

    result = probe(pythoncom)
    json_text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    text_output = render_text(result)
    if args.json_output:
        args.json_output.parent.mkdir(parents=True, exist_ok=True)
        args.json_output.write_text(json_text, encoding="utf-8")
    if args.text_output:
        args.text_output.parent.mkdir(parents=True, exist_ok=True)
        args.text_output.write_text(text_output, encoding="utf-8")
    if not args.json_output and not args.text_output:
        sys.stdout.write(json_text)
    elif not args.json_output:
        sys.stdout.write(json_text)
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
