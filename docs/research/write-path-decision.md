# R2 native write-path decision

## Decision

**NO-GO for implementing or enabling native `.WT`/`.WL`/`.WP` write-back on current evidence.** This is not a claim that no possible route exists. The R2 route remains **blocked/unproven**, pending deeper allowed static metadata interpretation and eventual behavior validation. This records the current decision; it does not claim that all R2 investigation is complete or that a route has reached GO.

## Static evidence and limits

The current [generated R2 evidence](r2-local-evidence/r2-static-evidence.json) records 11/11 expected components with PE `TYPELIB` resources. Presence of a resource is not decoded interface or method metadata. Export names and counts establish only that symbols are present; they do **not** establish function signatures, calling conventions, behavior, ownership, or operator rights. Do not infer ownership or operator rights from export names. The raw help scan searched 24 files and found 3 raw-string hits (all ASCII `SaveFile`, in `Gisbb.hlp`, `Msimgdb.hlp`, and `Netanaly.chm`); it is not full-text search, and compressed CHM/HLP content is not fully indexed.

No DLL/OCX/COM was loaded, registered, instantiated, or executed for this evidence collection. No write operation was tested. Static PE resource and export findings are leads only, not behavioral validation.

| MapGIS component | Relative program path | TYPELIB resource size (bytes) |
|---|---|---:|
| AttCom.dll | `program/AttCom.dll` | 33304 |
| AttStruEdit.ocx | `program/AttStruEdit.ocx` | 3268 |
| EditView.ocx | `program/EditView.ocx` | 36920 |
| GisAttEdit.ocx | `program/GisAttEdit.ocx` | 23980 |
| MapGisBasCom1.dll | `program/MapGisBasCom1.dll` | 237132 |
| MapGisDspCom.dll | `program/MapGisDspCom.dll` | 14012 |
| MapgisLayerCom.dll | `program/MapgisLayerCom.dll` | 12336 |
| MapGisMapCom.dll | `program/MapGisMapCom.dll` | 16752 |
| MapTree.ocx | `program/MapTree.ocx` | 2352 |
| proj60.dll | `program/proj60.dll` | 7880 |
| w60_cpnt.dll | `program/w60_cpnt.dll` | 2348 |

The static export scan recorded 379 named exports for `bas60.dll` and 685 for `vbW60Area.dll`. These counts and any suggestive names do not identify safe write entry points or prove their signatures or runtime behavior.

## Samples and current capability boundary

The [R0 authorized-sample inventory](authorized-sample-inventory.json) is filesystem metadata only (no sample content reads or hashes): it lists 457 files, of which 231 have `.WT`, `.WL`, or `.WP` extensions. These are candidate native-format files, not content-validated test inputs. The customer sample remains **pending**; its path has not been provided. [R0 workflow candidates](r0-workflow-candidates.json) are candidate-only, not confirmed workflows or acceptance requirements.

[R1 evidence](r1-local-mvp-evidence.json) establishes `pymapgis` read/query and standard-format export capability, not native MapGIS write-back. R1 success therefore does not support enabling native writes.

## Evidence still required before reconsidering

- Decode interfaces and methods using a permitted static extraction/parsing route, or obtain owner authorization for a non-activating metadata loader; do not assume that loader use is permitted.
- Establish a traceable write function signature, parameters, ownership/lifetime rules, and error behavior.
- Establish authorization, licence, and dongle status.
- Obtain the customer sample and confirm its applicable workflow and acceptance criteria.
- Complete clone-only behavioral validation: write to a clone, independently read it back with `pymapgis` and confirm equality, then open it in MapGIS GUI and confirm equality. No original input may be used as the write target.

Until these gaps are closed, native write-back must remain unavailable.

## Reproduction record

The JSON records this exact invocation and output location:

```text
"C:\Users\ASUS\AppData\Local\Python\pythoncore-3.14-64\python.exe" scripts/collect_r2_static_evidence.py --root "D:\AI Playground\GIS\mapgis67"
```

Outputs: [JSON](r2-local-evidence/r2-static-evidence.json) and [collector log](r2-local-evidence/r2-static-evidence.log). SHA-256 values:

| Artifact | SHA-256 |
|---|---|
| `scripts/collect_r2_static_evidence.py` | `e7b6ca0110f34ddd16cc10f93d34e92b02ec8b7fec96cd71a1c83f9868a53734` |
| [R2 JSON](r2-local-evidence/r2-static-evidence.json) | `99b168e33a9f25ffec6349b519c7b7a73d0ec48de71a294d3f7fbf7c9a3cb5ca` |
| [R2 log](r2-local-evidence/r2-static-evidence.log) | `cc58bfd16c4e63d6874497984f9eae7a9eb4ed61cff13846ab0c77530e722cc1` |

For machine-generated environment facts and current project status, see [environment](../environment.md), [SDK status](../status/sdk.md), and [MCP status](../status/mcp.md).
