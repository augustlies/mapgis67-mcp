import importlib.util
import struct
import sys
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "decode_embedded_typelibs.py"
sys.path.insert(0, str(SCRIPT.parent))
_spec = importlib.util.spec_from_file_location("decode_embedded_typelibs", SCRIPT)
decoder = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(decoder)


def synthetic_typelib(references, *, implemented_count=None, owner_kind=5, datatype1=0):
    """Build two TypeInfo records and caller-supplied MSFT ref records."""
    ntypes = 2
    directory = 0x54 + ntypes * 4
    blob = bytearray(0x180)
    struct.pack_into("<21i", blob, 0, 0, 2, 0, 0, 0, 0, 0, 0, ntypes, *([0] * 12))
    blob[:4] = b"MSFT"

    typeinfo_offset = 0x180
    references_offset = typeinfo_offset + ntypes * 0x64
    references_data = b"".join(struct.pack("<4i", *record) for record in references)
    names_offset = references_offset + len(references_data)
    names_data = bytearray()
    name_offsets = []
    for name in (b"ITest", b"CTest"):
        name_offsets.append(len(names_data))
        intro = bytearray(12)
        intro[8] = len(name)
        names_data.extend(intro + name)

    segments = {"typeinfo": (typeinfo_offset, ntypes * 0x64),
                "references": (references_offset, len(references_data)),
                "names": (names_offset, len(names_data))}
    all_segments = ["typeinfo", "impinfo", "impfiles", "references", "guid_hash", "guids",
                    "name_hash", "names", "strings", "typedesc", "arraydesc", "custom_data",
                    "custom_guids", "reserved_0e", "reserved_0f"]
    cursor = directory
    for name in all_segments:
        offset, length = segments.get(name, (0, 0))
        struct.pack_into("<4i", blob, cursor, offset, length, 0, 0)
        cursor += 16

    blob.extend(bytes(typeinfo_offset + ntypes * 0x64 - len(blob)))
    for idx, (kind, nameoff) in enumerate(((3, name_offsets[0]), (owner_kind, name_offsets[1]))):
        words = [0] * 25
        words[0] = kind
        words[11] = -1  # No GUID in this synthetic fixture.
        words[13] = nameoff
        if idx == 1:
            words[19] = len(references) if implemented_count is None else implemented_count
            words[21] = datatype1
        struct.pack_into("<25i", blob, typeinfo_offset + idx * 0x64, *words)
    blob.extend(references_data)
    blob.extend(names_data)
    return bytes(blob)


def decode(blob):
    return decoder.decode_msft(blob, source="synthetic", input_path="synthetic", input_sha256="",
                               resource_sha256="", resource_index=1)


def test_coclass_implemented_interface_local_resolution_and_flags():
    report = decode(synthetic_typelib([(0, 0xB, -1, -1)]))
    interface, coclass = report["types"]
    assert interface["kind"] == "interface"
    assert coclass["kind"] == "coclass"
    assert coclass["implemented_type_count"] == 1
    assert coclass["datatype1_raw"] == 0
    assert coclass["guid"] is None
    impl = coclass["implemented_types"][0]
    assert impl["resolution_status"] == "resolved_local"
    assert (impl["resolved_type_index"], impl["resolved_type_name"], impl["resolved_type_kind"]) == (0, "ITest", "interface")
    assert impl["resolved_type_guid"] is None
    assert impl["resolved_type_iid"] is None
    assert coclass["implemented_types_status"] == "decoded"
    assert impl["raw_flags"] == 0xB
    assert impl["flag_names"] == ["FDEFAULT", "FSOURCE", "FDEFAULTVTABLE"]


def test_external_href_retained_unresolved():
    report = decode(synthetic_typelib([(5, 0x4, -1, -1)]))
    impl = report["types"][1]["implemented_types"][0]
    assert impl["href_raw"] == 5
    assert impl["raw_flags"] == 4
    assert impl["flag_names"] == ["FRESTRICTED"]
    assert impl["resolution_status"] == "unresolved_external_or_tagged"
    assert "resolved_type_index" not in impl


def test_dispatch_datatype1_is_not_parsed_as_coclass_ref_chain():
    report = decode(synthetic_typelib([], implemented_count=1, owner_kind=4, datatype1=0))
    dispatch = report["types"][1]
    assert dispatch["kind"] == "dispatch"
    assert dispatch["implemented_type_count"] == 1
    assert dispatch["datatype1_raw"] == 0
    assert dispatch["implemented_types"] == []
    assert dispatch["implemented_types_status"] == "not_decoded_non_coclass_datatype1_semantics"
    assert dispatch["implemented_types_note"]
    assert report["unsupported_items"] == []
    assert report["implemented_type_counts"]["non_coclass_skipped_references"] == 1
    assert report["implemented_type_counts"]["coclass_references"] == 0


def test_malformed_and_cyclic_chains_are_not_guessed():
    malformed = decode(synthetic_typelib([(0, 0, -1, 99)], implemented_count=2))["types"][1]["implemented_types"]
    assert malformed[0]["resolution_status"] == "resolved_local"
    assert malformed[1]["resolution_status"] == "unsupported"
    assert "out of bounds" in malformed[1]["unsupported_reason"]

    cyclic = decode(synthetic_typelib([(0, 0, -1, 0), (0, 0, -1, 0)]))["types"][1]["implemented_types"]
    assert cyclic[0]["resolution_status"] == "resolved_local"
    assert cyclic[1]["resolution_status"] == "unsupported"
    assert "cyclic" in cyclic[1]["unsupported_reason"]
