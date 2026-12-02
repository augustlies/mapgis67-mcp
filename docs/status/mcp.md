# MCP Architect Status

## 2026-12-02 单机模式重置与 R1 本地真实后端验收

- **默认后端已切换为进程内 `pymapgis`**：新增 [src/mapgis_mcp/local_backend.py](../../src/mapgis_mcp/local_backend.py)，更新 [src/mapgis_mcp/server.py](../../src/mapgis_mcp/server.py) 默认 `MAPGIS_BACKEND=local`（`bridge`/`mock` 仅用于协议回归测试）。
- 已支持真实（`simulated: false`、`backend: "pymapgis"`）执行：`mapgis_diagnose`、`mapgis_inspect_layer`、`mapgis_query_features`（AST 白名单 `where`、bbox、分页、GeoJSON 几何）、`mapgis_get_crs`、`mapgis_export_standard`（GPKG/GeoJSON/SHP 原子写入）及 `mapgis_reproject_layer`（输出到标准格式）。原生写入与拓扑工具在 `R2` 决策前诚实返回 `ERR_INVALID_ARGUMENT`（`simulated: false`）。
- **全量 pytest**：`C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` → **`69 passed in 12.35s`**（0 skipped；含原有 68 项契约测试及新增 [tests/test_local_backend.py](../../tests/test_local_backend.py) 真实 `stdio` 端到端测试）。
- **R1 自动化实测**：`C:\Users\ASUS\AppData\Local\mapgis67-mcp\venv\Scripts\python.exe scripts/verify_r1_local.py` → 通过，输出证据 [r1-local-mvp-evidence.json](../research/r1-local-mvp-evidence.json)：真实 MCP `stdio` 客户端连接本机 `session_id=3`、`simulated=false`、`backend="pymapgis"`，完成点（`01_图列.WT`，113 要素）、线（`00_图列.WL`，92 要素）、面（`D:\GIS\mapgis67\sample\FRAM 1000.WP`，1 要素含 CRS）读取、查询、GPKG 导出并由 `geopandas` 独立读回校验，原件 SHA-256 全部未变。

---

Updated 2026-12-01. The Linux MCP control plane is implemented. A Windows-side TCP bridge connection was recorded historically through an SSH tunnel, but this does not establish current reachability or acceptance. Bridge data responses were explicitly marked `simulated: true`; simulated results do not verify the real MapGIS SDK, GIS operations, or a currently usable Bridge. Signatures, layouts and an interactive Session 1+ Worker remain unverified.

## 2026-12-01 historical bridge connection (not current verification)

- `src/mapgis_mcp/real_bridge.py`: stdlib-only JSON-RPC bridge that follows `protocol/rpc_schema.json` (runtime token, recomputed SHA-256 artifact digests, `job_id` polling, fixed error codes). It runs under the 64-bit Python 3.14.2 on the Windows host. It deliberately emits no MapGIS SDK calls; every data answer carries `simulated: true` and values such as `licence_service: unverified` until SDK evidence exists.
- `tests/test_real_bridge.py`: unit and TCP end-to-end tests for the real bridge, including authentication failure, hash mismatch, async job lifecycle and client call through a live `serve()` instance.
- `tests/test_tunnel_e2e.py`: optional real-link check, enabled with `MAPGIS_E2E_TUNNEL=1` plus a live tunnel. It asserts the bridge platform is Windows.
- `tests/test_transports.py`: hermetic transport tests now pin `MAPGIS_BRIDGE_HOST=127.0.0.2` so a developer's live tunnel cannot make `ERR_BRIDGE_UNAVAILABLE` flaky.

Observed on 2026-12-01 (Titan `python3` 3.11.2):
- Default suite: `cd /tmp/mapgis67-mcp-work && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.runtime:src python3 -m pytest -q -p no:cacheprovider` -> `12 passed, 1 skipped in 2.51s`.
- Real link: Windows bridge listening on `127.0.0.1:18765` (PID 225332); Titan local forward `ssh -i /root/.ssh/_mapgis_win -N -L 127.0.0.1:18765:127.0.0.1:18765 AugustLies@127.0.0.1 -p 2222` listening on `127.0.0.1:18765`.
- `MAPGIS_E2E_TUNNEL=1 ... python3 -m pytest -q tests/test_tunnel_e2e.py -p no:cacheprovider` -> `1 passed in 0.44s`. Direct client call returned `simulated: true`, `status: succeeded`, `licence_service: unverified`, `bridge_platform: Windows-11-10.0.26300-SP0`, proving the request crossed to the PC.

- `src/mapgis_mcp/server.py` now preserves bridge provenance (`simulated`, `backend`, `bridge_platform`, `worker_pid`, `session_id`) instead of hard-coding `simulated: true`. A Worker that reports real session/pid evidence is no longer relabelled as a simulation; failures and mock-bridge responses remain simulated because no verified backend answered.
- `scripts/bridge_tunnel.sh start|stop` repeats the Titan local forward reproducibly. It copies the Windows-authorized key to Titan only for the life of the forward and removes it on stop. It uses `-L`, not reverse forwarding, so it works even though the Titan key is restricted to `permitlisten=127.0.0.1:2222`.
- After the provenance change: `12 passed` base tests plus `test_server_preserves_bridge_provenance` -> `13 passed, 1 skipped in 2.52s`.

Still unverified: real SDK/ABI, licence dongle, interactive Worker Session 1+, real `.wt/.wl/.wp` reads and writes. The Windows bridge is a transport endpoint and honest simulator, not a GIS engine. The SSH forward process (`/root/.ssh/_mapgis_win`, source copy of the existing authorized key) is a temporary development artifact on Titan, not a deployment credential; the runtime token must be injected at deployment.

## Delivered

- Local Git metadata initialized in `/data/OpenBot/Shared/mapgis67-mcp`, preserving the existing `AGENTS.md` and `docs/phase-0.md`.
- Python 3.11+ project configuration pins official `mcp==2.3.0` and uses Pydantic v2.
- `MCPServer` serves stdio and stateless Streamable HTTP. Tool discovery and calls were exercised through the official Python SDK client on both transports.
- Twelve named tools are registered with typed input/output models and MCP behavior annotations.
- Workspace paths reject escape, symlinks, missing output parents, and non-regular files. Input files are SHA-256 hashed before bridge calls.
- Independent `mapgis-mock-bridge` supports newline-framed TCP JSON-RPC, partial input frames, per-request token checks, digest verification, async `job_id` polling, and stable errors.
- `protocol/rpc_schema.json` and `protocol/README.md` document framing, the 8 MiB cap, 15-second frame/request timeout, token, artifact digest, job states, and error mapping.

## Titan verification

On Titan (`Python 3.11.2`), inspected installed APIs after downloading `mcp==2.3.0` and `pydantic==2.14.4` into a temporary target directory. Verified `mcp.server.MCPServer`, the `tool` decorator, `run_stdio_async`, `run_streamable_http_async`, and `stateless_http` parameters. PyPI metadata reports `mcp 2.3.0`, requires Python `>=3.10`. The 2026-07-28 MCP transport pages were fetched from modelcontextprotocol.io. The Inspector modern-era stdio handshake was run successfully.

Reproduction command used for Inspector `tools/list` on Titan:

```sh
cd /tmp/mapgis67-mcp-work
npx -y @modelcontextprotocol/inspector --cli --protocol-era modern \
  --cwd /tmp/mapgis67-mcp-work \
  -e MAPGIS_MCP_WORKSPACES=/tmp/mapgis67-mcp-work \
  -e MAPGIS_BRIDGE_TOKEN=inspector-test-token \
  -e PYTHONPATH=/tmp/mapgis67-mcp-work/src:/tmp/mapgis67-mcp-work/.runtime \
  python3 -m mapgis_mcp.server --transport stdio --method tools/list
```

Result: exit code 0. Inspector returned all 12 tools with input schemas, typed output schemas, and annotations. Its output was inspected for the exact tool names and schema structure.

With the Mock Bridge running separately on `127.0.0.1:18765` and the same test token injected into both processes, Inspector `tools/call` for `mapgis_diagnose(check_dongle=true)` exited 0. Structured result: `simulated: true`, `status: succeeded`, `bridge_rtt_ms: null`, `worker_pid: null`, `session_id: null`, `licence_service: unverified`, and `dongle_available: null`.

Test command used on Titan:

```sh
cd /tmp/mapgis67-mcp-work
PYTHONPATH=.runtime:src python3 -m compileall -q src tests
PYTHONPATH=.runtime:src python3 -m pytest -q
```

Result: `10 passed in 2.48s`. `compileall` completed without errors. Tests cover stdio and stateless Streamable HTTP discovery/calls, exact tool names, Pydantic output, workspace escapes, symlink rejection, missing output parents, partial TCP frames, bad authentication, bad SHA-256, async job polling, bridge response timeout, and frame-size rejection.

An additional rerun was reported by MapGIS 总控 on 2026-11-30 using the same Titan pytest command, with result `10 passed in 2.62s`. This is a teammate-reported result and was not independently run by this report update.

To strengthen the no-Windows path, `tests/test_transports.py` now also calls `mapgis_inspect_layer` with `/etc/passwd` through the stateless Streamable HTTP MCP transport and checks for a simulated structured `ERR_PATH_OUT_OF_WORKSPACE` failure before any bridge access. The updated test file alone was synced to the independent Titan checkout, then the full suite was run with:

```sh
cd /tmp/mapgis67-mcp-work
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.runtime:src python3 -m pytest -q -p no:cacheprovider
```

Result on Titan: `10 passed in 2.45s`. This extends HTTP transport path-policy coverage without contacting Windows or changing host networking/services. It remains Mock-only evidence.

## Not yet verified

- The Windows MapGIS SDK, Supervisor, Worker, licence service, dongle, interactive session, and real layer formats are not connected. The Mock reports this with `simulated: true` and diagnostic values such as `unverified` or `null`.
- No KVM/Windows execution is attempted on Titan, consistent with the shared infrastructure findings. Real SDK ABI and production bridge acceptance remain for the Windows/SDK line.

## Deployment path and network assessment

Read-only assessment on 2026-11-30 found Titan has only its public `enp1s0` interface and local Docker bridges, with no VPC interface. The current Phase 0 contract specifies Docker-private TCP JSON-RPC. The Compose port mapping binds bridge port 18765 to host `127.0.0.1`, so it is not exposed on Titan's public interface; that loopback mapping alone does not provide routed private connectivity from a separate host.

Joining Titan to a Vultr VPC would provide private interconnect, but the documented attach flow requires an instance reboot and interrupts its current SSH session. It therefore does not meet the current no-SSH-interruption constraint. An overlay such as Tailscale or WireGuard can provide private addressing without publishing the bridge port publicly, but deploying it on Titan changes host networking or adds a local proxy/relay and requires route, access-policy, and SSH-continuity validation. No overlay is installed or tested here.

SSH local port forwarding from the MCP-side host to Titan's existing SSH service can reach the loopback-published bridge while keeping bridge port 18765 off public interfaces. This is a possible private tunnel transport, but the TCP connection is carried inside SSH over the existing public network path and is not literal Docker-private network routing. It is not implemented or tested. Adopting it would change the stated transport path, so the project owner must explicitly accept that alternative before the shared contract is amended. The JSON-RPC framing, runtime token authentication, and artifact SHA-256 checks can remain unchanged.

SSH forwarding depends on authenticated SSH access and a live tunnel, adds a tunnel failure/reconnect dependency, and may make access control less visible at the bridge layer because the bridge sees the local forwarded connection. SSH keys and forwarding permissions must be restricted to the required destination/port, and the existing public SSH service remains part of the trust boundary. These are design risks only; no code, network, service, or deployment changes were made for this assessment.

## Zero-additional-cost and Mock-only scope

The current verification path uses the existing Titan temporary checkout and Mock Bridge tests. The most recent local rerun by this agent used `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.runtime:src python3 -m pytest -q -p no:cacheprovider` and passed all 10 tests in 2.38 seconds; MapGIS 总控 separately reported 10 passed in 2.62 seconds. These tests can verify the MCP stdio/stateless HTTP entry points, tool discovery and calls, workspace path policy, JSON-RPC framing, runtime token authentication, SHA-256 checks, async jobs, timeout, frame-size handling, and error mapping. They do not exercise Tailscale, SSH tunnel routing, or a real Windows bridge.

No paid service, free trial, Tailscale client, tunnel, network, or contract change was used for these runs. Tailscale's Personal plan is listed as free for non-commercial use and limited to six users; MapGIS use has not been established as eligible. Tailscale's free GitHub community offer requires an OSI-licensed open-source project, and this checkout contains no `LICENSE` file. Its pricing page says custom-domain signups start a 14-day Enterprise trial, which is excluded by the no-trial constraint. Sources: [Tailscale pricing and Personal use](https://tailscale.com/pricing), [free plans and GitHub eligibility](https://tailscale.com/docs/account/manage-plans/free-plans-discounts).

Existing Titan SSH forwarding adds no new service or subscription cost, but traverses the public SSH endpoint and is not the current Docker-private TCP path. Its use remains unimplemented; Windows OpenSSH availability, outbound reachability, key-level forwarding restrictions, traffic charges, and a safe route from an MCP container to a loopback-only forward are unverified. Therefore, the verified zero-additional-cost scope remains Mock-only, and no currently evidenced transport completes the real Windows link while preserving the literal shared contract.

## 2026-12-01 Windows local incremental verification

- Hardened `src/mapgis_mcp/real_bridge.py` auth parsing: absent or null `auth` retains `ERR_AUTHENTICATION_FAILED`; non-object auth values return `ERR_INVALID_ARGUMENT` without raising. Added regression cases in `tests/test_real_bridge.py` for absent/null credentials and list/string/number/boolean auth values.
- Ran in the isolated venv `C:\Users\ASUS\AppData\Local\Temp\mapgis67-mcp-test-venv`: `python scripts/scan_mapgis_sdk.py --self-test` -> passed; `python -m pytest -q` -> `15 passed, 1 skipped in 7.13s`; `git diff --check` -> passed (exit 0).
- This verifies local protocol/error handling and tests only; it does not establish live Bridge, real SDK calls, ABI/layout, or interactive Worker acceptance.

## 2026-12-02 isolated-copy full local pytest verification

- Re-ran the full local test suite in the temporary isolated copy `C:\Users\ASUS\AppData\Local\Temp\mapgis67-mcp-control-review-79b9dd68ba1d4cb1b086237fbf1f24d4`, based on HEAD `9b8d0b349475b339c980c2431ef37c5e8efde018`. The overlay contained exactly these 10 control-plane source/test files: `src/mapgis_mcp/bridge_client.py`, `src/mapgis_mcp/mock_bridge.py`, `src/mapgis_mcp/real_bridge.py`, `src/mapgis_mcp/server.py`, `tests/test_real_bridge.py`, `tests/test_transports.py`, `tests/test_bridge_boundaries.py`, `tests/test_bridge_client_errors.py`, `tests/test_real_bridge_frame_limits.py`, and `tests/test_real_bridge_frames.py`. `PYTHONPATH` pointed to that copy's `src` directory.
- Reproducible PowerShell environment and command (working directory is the isolated-copy path above):
  ```powershell
  $env:PYTHONPATH = 'C:\Users\ASUS\AppData\Local\Temp\mapgis67-mcp-control-review-79b9dd68ba1d4cb1b086237fbf1f24d4\src'
  $env:PYTHONDONTWRITEBYTECODE = '1'
  $env:MAPGIS_E2E_TUNNEL = '0'
  $env:MAPGIS_BRIDGE_HOST = '127.0.0.2'
  $env:MAPGIS_BRIDGE_PORT = '18765'
  $env:MAPGIS_BRIDGE_TOKEN = 'test-only-control-review-token'
  & 'C:\Users\ASUS\AppData\Local\Temp\mapgis67-mcp-test-venv\Scripts\python.exe' -B -m pytest -q -p no:cacheprovider
  ```
- Result: `68 passed, 1 skipped in 8.30s`, exit code `0`. The only skipped test was `tests/test_tunnel_e2e.py`, which requires `MAPGIS_E2E_TUNNEL=1` and a live SSH tunnel. Tests used local temporary endpoints/mock behavior; no external Bridge, SDK, DLL, Titan, service, or container was contacted. `git diff --check` passed in the isolated copy.
- This is local isolated/mock evidence only. It does not verify a real Bridge, GIS operations, SDK calls, Titan, Worker, ABI, or layout.

## 2026-12-02 current-checkout M1 evidence (reported by Infra)

- Current checkout HEAD: `9b8d0b349475b339c980c2431ef37c5e8efde018`. Infra reports running the full pytest suite on this **current dirty checkout** with Python 3.14.2 at `C:\Users\ASUS\AppData\Local\Temp\mapgis67-mcp-test-venv\Scripts\python.exe`; `PYTHONPATH=.runtime;src`, `MAPGIS_E2E_TUNNEL=0`, `MAPGIS_BRIDGE_HOST=127.0.0.2`, `MAPGIS_BRIDGE_PORT=18765`, and a test-only token. Command: `python -B -m pytest -q -p no:cacheprovider`. Result: `68 passed, 1 skipped in 8.04s`, exit 0. The only skip is `tests/test_tunnel_e2e.py`, requiring `MAPGIS_E2E_TUNNEL=1` and a live SSH tunnel. Infra confirmed `mapgis_mcp` imported from the current checkout `src`.
- Infra reports `python -B scripts/scan_mapgis_sdk.py --self-test` output exactly `synthetic scanner test passed (temporary inputs only; no SDK scanned)`; `git diff --check` exited 0.
- Architecture confirmed current-tree bridge test coverage for malformed auth/error mappings and response handling; `RealBridge` EOF without LF does not dispatch a residual frame. Frame tests cover exact maximum accepted with LF/CRLF, max+1 rejected and closed, oversized unterminated rejected, and in-limit unterminated timeout. `tests/test_transports.py` covers stdio → Mock success and asserts `simulated=true`, plus Bridge unavailable/error response. Independent Architecture review noted residual risks: server-side JSON decoding does not catch `RecursionError` for deeply nested requests; client accepts a JSON-RPC envelope containing both `error` and `result` (should be rejected), and this is not covered.
- These are Infra-reported test results and Architecture-confirmed coverage, not tests run by this pi edit. Mock/local evidence is not live Bridge/GIS/SDK/Worker acceptance. Real SDK calls, ABI/layout, and data read/write remain unverified. No external Bridge/Titan/services/containers were contacted for this test. The preceding isolated-copy result is historical isolated-copy evidence, not this current-checkout run.
