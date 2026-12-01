# TCP JSON-RPC Bridge Contract

`rpc_schema.json` defines the custom Linux-to-Windows bridge binding. It uses JSON-RPC 2.0 objects encoded as UTF-8, terminated by LF, with CRLF accepted. The receiver buffers partial reads until a newline, accepts multiple messages per connection, and enforces an 8 MiB encoded-frame limit. A request that has not completed within 15 seconds is closed.

Every request includes `auth.token`, injected at runtime through `MAPGIS_BRIDGE_TOKEN`, and an `artifacts` array. The MCP process hashes input files with SHA-256. The receiving bridge recomputes each digest before dispatch. Long operations return a `job_id` and are polled through `mapgis.get_job_status`.

Application errors use fixed string codes plus JSON-RPC numeric codes, a readable `message`, and an actionable `hint`. The MCP tool layer preserves these fields in its structured result. `ERR_PATH_OUT_OF_WORKSPACE`, `ERR_PATH_SYMLINK`, and `ERR_PATH_PARENT_MISSING` are enforced before crossing the bridge.

The checked-in `mapgis67-mcp` currently returns `simulated: true`. `mapgis-mock-bridge` is a separate TCP process used for contract and transport verification. It is not a MapGIS Worker and does not perform GIS reads or writes.

## MCP server and tools

The server requires Python 3.11+, the official `mcp` Python distribution pinned to 2.3.0, and Pydantic v2. `src/mapgis_mcp/server.py` registers the twelve tools on the verified `mcp.server.MCPServer` API. Tool inputs and outputs use typed Pydantic-compatible models, constraints, and enums. Each tool declares MCP behavior annotations.

Run `mapgis-mcp --transport stdio` or `mapgis-mcp --transport http --host 127.0.0.1 --port 8000`. HTTP mode sets `stateless_http=True` and `json_response=True` on the SDK's Streamable HTTP transport. Both transports use the same server and bridge client.

Start the separate Mock Bridge for local integration checks with `MAPGIS_BRIDGE_TOKEN=development-only-token mapgis-mock-bridge --host 127.0.0.1 --port 18765`. Start the MCP process with the same token supplied through its runtime environment. The test token is illustrative and must not be reused as a deployment credential.

`MAPGIS_MCP_WORKSPACES` is a path-separated list of existing absolute directory roots. Input paths must resolve to existing regular files under one of those roots. Output files may be new, but their parent directory must already exist. Symlinks in any path component are rejected. The same canonicalized path checks run before any bridge request. Reprojection also rejects identical resolved input and output paths.

The MCP process connects to `MAPGIS_BRIDGE_HOST:MAPGIS_BRIDGE_PORT`, defaulting to `127.0.0.1:18765`. `MAPGIS_BRIDGE_TOKEN` is read at runtime and sent on every bridge request. The server computes streaming SHA-256 digests for existing input files. The receiving bridge re-hashes the files before dispatch.

## Local setup and Inspector

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
```

After installing dependencies, the Inspector CLI discovers tools over stdio with:

```sh
npx -y @modelcontextprotocol/inspector --cli --protocol-era modern \
  --cwd "$PWD" \
  -e "MAPGIS_MCP_WORKSPACES=$PWD" \
  -e "MAPGIS_BRIDGE_TOKEN=development-only-token" \
  -e "PYTHONPATH=$PWD/src" \
  python3 -m mapgis_mcp.server --transport stdio --method tools/list
```

Use a runtime-injected token in non-test environments. The example token is only for local contract tests.

## References

- MCP 2026-07-28 transport specification: https://modelcontextprotocol.io/specification/2026-07-28/basic/transports.md
- MCP 2026-07-28 Streamable HTTP binding: https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http.md
- Official Python SDK release 2.3.0: https://pypi.org/project/mcp/2.3.0/
