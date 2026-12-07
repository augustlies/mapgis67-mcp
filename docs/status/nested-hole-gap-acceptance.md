# Nested-hole parameter and review-result gap closure

Date: 2026-12-07 (Asia/Shanghai). Scope: parameter forwarding and structured
review results only. Existing unrelated working-tree changes were preserved.
No agent MCP tools were invoked. No commits, service autostart flags, registry
changes, sample changes, or geometry algorithm changes were made.

## Public contract

```python
region_engine.build_regions(source, target, *, engine="python",
    nested_hole: Literal["strict", "allow"] = "strict",
    workdir=None, tolerance=None, set_crs=False, **python_options)

async def mapgis_build_regions(path, out_path, engine="python",
    tolerance=0.2, set_crs=False,
    nested_hole: Literal["strict", "allow"] = "strict")
```

The MCP function retains its existing Field(default=0.2, ge=0) declaration
for tolerance. The new switch flows through execute, local dispatch,
region_engine, worker request JSON and the planner CLI. `strict` adds no CLI
flag; `allow` adds `--allow-nested-hole`.

EngineRegionBuildData adds `nested_hole: str | None = None` and
`needs_review: bool = False`. Python reports effective semantics `strict`;
explicit Python `allow` raises ValueError (MCP maps this to
ERR_INVALID_ARGUMENT). Auto fallback on unavailable prerequisites reports
effective `strict`, with the requested native semantics in native_attempt.

On review, data.status is `needs_review`, data.needs_review is true,
data.error_code and data.reason are both ERR_PRUNE_NEEDS_REVIEW, and review_ids
contains the involved region IDs. The enclosing ToolResult has status
`failed` and the same error code, preserving the existing ToolResult status
enum. Native and auto both stop without publishing on review; auto no longer
converts that review into a Python write. The original geometry validation,
topology construction and region deletion logic were not changed.

## File responsibilities

| File | Change |
|---|---|
| src/mapgis_mcp/server.py | Expose the Literal parameter and forward it to execute. |
| src/mapgis_mcp/local_backend.py | Forward the parameter; map review to structured failure with its code. |
| src/mapgis_mcp/models.py | Add both result fields and admit ERR_PRUNE_NEEDS_REVIEW in ToolError. |
| src/mapgis_mcp/region_engine.py | Validate/forward the switch; report effective semantics and review; stop publication/fallback on review. |
| src/mapgis_mcp/native_region_worker.py | Build planner argv with the conditional flag; expose review fields. |
| tests/test_region_engine.py | Compare complete Python output bytes with FILETIME frozen; require auto review to stop. |
| tests/test_nested_hole_contract.py | Mock worker JSON, CLI argv, review/publication, MCP fields, invalid/Python allow behavior. |

Complete bytes, line counts, UTF-8 BOM flags and SHA-256 values are recorded
in [files.json](../../temp/codex-nested/files.json), including this report and
the acceptance harness. No originals under sdk/samples were written.

## Verification

| Run | Result | Exit |
|---|---|---|
| Focused engine and new contract tests | 25 passed | 0 |
| Three native dual-engine cases | 3 passed, 3 deselected, 5 warnings | 0 |
| Full suite, service running | 335 passed, 24 skipped, 88 warnings in 55.64s | 0 |
| Full suite, service stopped | 331 passed, 28 skipped, 83 warnings in 44.55s | 0 |

Both final full-suite runs exceed the requested 306-passed floor and have
zero failures. Skips include existing restricted process probes and,
after stopping, real native cases requiring the service. Tests were not
weakened to turn these skips into passes.

The unchanged v1 Python path is tested byte for byte with only the writer's
FILETIME clock frozen in the test. Without freezing, successive calls carry
different creation times. No production writer or geometry code was changed.

The three native tests prove island and FRAM geometry against genuine files:
symmetric-difference area and Hausdorff distance are both exactly 0. The
independent island switch experiment used the existing noded island input:

| Mode | Regions | Net area | Holes | Difference area vs truth | Hausdorff vs truth |
|---|---:|---:|---:|---:|---:|
| strict | 1 | 800 | 1 | 0 | 0 |
| allow | 1 | 800 | 1 | 0 | 0 |

The two modes also differ by 0 in both geometry metrics. The switch has no
observable geometry difference on this link/input; no difference is claimed.
See [comparison.json](../../temp/codex-nested/comparison.json), strict-result.json
and allow-result.json in the same directory.

The full [needs-review-example.json](../../temp/codex-nested/needs-review-example.json)
is an actual MCP entry-function result using a mocked worker report. It has
review_ids [1, 2, 3], needs_review true, matching reason/error codes, wp_path
null and bytes 0. The harness asserts no target or staging file remains.
Separate tests cover preserving an already existing target.

## Service, samples and cleanup

Final cleanup qualification: after samples 4-6, another python-mapgis-nonx
worker appeared (PID 144616, start 18:23:53 local). After stopping that
path-verified PID, final samples 7-9 observed PID 143688. These final residue
assertions failed, so sustained zero-process cleanup is NOT certified. Tests
also changed concurrently on disk after the full runs: the final focused run
passes 26 tests (focused-final.log). The two full-suite results below apply to
their recorded execution snapshots; no claim is made that an external session
has stopped creating workers. No unidentified launcher was terminated.

Independent readiness checks verified a successful TCP connection to
127.0.0.1:10001 and netstat listener ownership by DogServer67 PID 119368;
see [readiness.json](../../temp/codex-nested/readiness.json).
The process name and executable path were checked before explicitly stopping
that owned PID. No probe, test or production path used launch=True.

All 22 protected source/sample hashes match before and after; see
samples-before.json and samples-after.json in temp/codex-nested. Coverage
includes sdk/samples, the active pymapgis LDZOFBB002.WP fixture, original
FRAM input/truth and island fixtures.

| UTC sample | DogServer67 / python-mapgis-nonx / MAPGIS | Readable *.tmp / *.tmp.wp | Unreadable directories |
|---|---|---:|---:|
| 10:23:52.635654 | all absent | 0 | 12 |
| 10:23:53.299576 | all absent | 0 | 12 |
| 10:23:53.994469 | all absent | 0 | 12 |

The process check completed successfully in all three samples. Temp scanning
has partial coverage: twelve historical directories return WinError 5. Their
exact paths are retained in residue-4.json through residue-6.json. This report
does not certify zero residue inside unreadable directories; permissions were
not changed. All new request/staging paths exercised by the tests are checked.

Earlier samples 1-3 are also retained. A later final check observed x86 worker
PID 139848, started at 18:22:36 local time, after our test runs had finished.
Its origin could not be confirmed through the restricted CIM query. The
process name and exact installed python-mapgis-nonx executable path were
verified, then that PID was stopped under the requested named-process cleanup
scope. Samples 4-6 above were taken after that stop.

## Raw commands and outputs

- [Running-service pytest raw output](../../temp/codex-nested-service-on-final.log)
- [Stopped-service pytest raw output](../../temp/codex-nested-service-off-final.log)
- [Native cases and zero-error evidence](../../temp/codex-nested-native.log)
- [Command log](../../temp/codex-nested-commands.log)
- [Codex and service command text](../../temp/codex-nested-delivery.log)

Each pytest run has an accompanying *-exit.json containing its argument array,
raw output path and exit code. The harness is temp/codex-nested-acceptance.py;
its architecture-specific Python bootstrap is temp/codex-runtime/sitecustomize.py.

The first diagnostic full run (service-on.log) had two environment failures:
an overlong MapGIS environment path and x64 dependency paths inherited by an
x86 worker. Short explicit basetemp paths and architecture-specific verification
dependencies resolved both; the environment-check.log records their successful
focused rerun. Initial diagnostic logs are retained, distinct from final logs.

The installed executable reports codex-cli 0.174.0-alpha.17. Exact patch and
verification invocations are recorded. The outer command that launched this
GUI/agent session is not exposed to the agent and is not reconstructed.
