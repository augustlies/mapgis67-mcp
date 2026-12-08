from __future__ import annotations

import asyncio
import contextlib
import os
import socket
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client


ROOT = Path(__file__).parents[1]
TOOL_NAMES = {
    "mapgis_diagnose", "mapgis_inspect_layer", "mapgis_query_features", "mapgis_get_crs",
    "mapgis_update_attributes", "mapgis_append_features", "mapgis_delete_features",
    "mapgis_reproject_layer", "mapgis_topology_check", "mapgis_topology_build_regions",
    "mapgis_get_job_status", "mapgis_export_standard", "mapgis_build_regions",
    "mapgis_buffer", "mapgis_overlay", "mapgis_clip", "mapgis_stats", "mapgis_spatial_join",
    "mapgis_parse_mpj",
    "mapgis_contour_assign_elevation",
    "mapgis_sample_profile",
    "mapgis_generate_layer_chart",
    "mapgis_attribute_join",
    "mapgis_excel_convert",
    "mapgis_project_clip",
    "mapgis_profile_render",
    "mapgis_generate_report",
    "mapgis_mapdb_inspect",
    "mapgis_edge_match", "mapgis_layout_export", "mapgis_raster_vectorize",
}


def child_environment(workspace: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["MAPGIS_BACKEND"] = "bridge"
    env["MAPGIS_MCP_WORKSPACES"] = str(workspace)
    env["MAPGIS_BRIDGE_TOKEN"] = "test-only-token"
    # Isolate transport tests from a real bridge that may be reachable through a
    # developer's SSH tunnel. An unroutable host keeps ERR_BRIDGE_UNAVAILABLE the
    # deterministic expected result for these hermetic contract checks.
    env["MAPGIS_BRIDGE_HOST"] = "127.0.0.2"
    env["PYTHONPATH"] = os.pathsep.join((str(ROOT / "src"), env.get("PYTHONPATH", "")))
    return env


@pytest.mark.asyncio
async def test_stdio_tools_discover_call_and_return_bridge_error(tmp_path: Path) -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "mapgis_mcp.server", "--transport", "stdio"], env=child_environment(tmp_path), cwd=ROOT)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            initialized = await session.initialize()
            listed = await session.list_tools()
            assert {tool.name for tool in listed.tools} == TOOL_NAMES
            diagnose_tool = next(tool for tool in listed.tools if tool.name == "mapgis_diagnose")
            assert set(diagnose_tool.input_schema["properties"]) == {"check_dongle"}
            result = await session.call_tool("mapgis_diagnose", {"check_dongle": False})
            assert result.is_error is False
            assert result.structured_content["simulated"] is True
            assert result.structured_content["status"] == "failed"
            assert result.structured_content["error"]["code"] == "ERR_BRIDGE_UNAVAILABLE"
            assert result.structured_content["data"]["mcp_version"] == initialized.protocol_version
            outside_file = tmp_path.parent / f"{tmp_path.name}-outside.txt"
            outside_file.write_text("outside workspace", encoding="utf-8")
            escaped = await session.call_tool("mapgis_inspect_layer", {"path": str(outside_file.resolve())})
            assert escaped.structured_content["error"]["code"] == "ERR_PATH_OUT_OF_WORKSPACE"


@pytest.mark.asyncio
async def test_stdio_to_mock_bridge_diagnose_succeeds_simulated(tmp_path: Path) -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = child_environment(tmp_path)
    env["MAPGIS_BRIDGE_HOST"] = "127.0.0.1"
    env["MAPGIS_BRIDGE_PORT"] = str(port)
    bridge = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "mapgis_mcp.mock_bridge", "--host", "127.0.0.1", "--port", str(port),
        cwd=ROOT, env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    try:
        for _ in range(80):
            if bridge.returncode is not None:
                stderr = await bridge.stderr.read()
                raise AssertionError(f"Mock bridge exited early: {stderr.decode(errors='replace')}")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    break
            except OSError:
                await asyncio.sleep(0.05)
        else:
            raise AssertionError("Mock bridge did not start")
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "mapgis_mcp.server", "--transport", "stdio"],
            env=env, cwd=ROOT,
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                initialized = await session.initialize()
                listed = await session.list_tools()
                assert {tool.name for tool in listed.tools} == TOOL_NAMES
                result = await session.call_tool("mapgis_diagnose", {"check_dongle": False})
                assert result.is_error is False
                assert result.structured_content["simulated"] is True
                assert result.structured_content["status"] == "succeeded"
                assert result.structured_content["data"]["mcp_version"] == initialized.protocol_version
    finally:
        if bridge.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                bridge.terminate()
            try:
                await asyncio.wait_for(bridge.wait(), timeout=3)
            except asyncio.TimeoutError:
                with contextlib.suppress(ProcessLookupError):
                    bridge.kill()
                await bridge.wait()


@pytest.mark.asyncio
async def test_stateless_streamable_http_tools_discover_and_call(tmp_path: Path) -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "mapgis_mcp.server", "--transport", "http", "--host", "127.0.0.1", "--port", str(port),
        cwd=ROOT, env=child_environment(tmp_path), stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    try:
        for _ in range(80):
            if process.returncode is not None:
                stderr = await process.stderr.read()
                raise AssertionError(f"HTTP MCP process exited early: {stderr.decode(errors='replace')}")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    break
            except OSError:
                await asyncio.sleep(0.05)
        else:
            raise AssertionError("HTTP MCP server did not start")
        async with streamable_http_client(f"http://127.0.0.1:{port}/mcp", terminate_on_close=False) as (read, write):
            async with ClientSession(read, write) as session:
                initialized = await session.initialize()
                listed = await session.list_tools()
                assert {tool.name for tool in listed.tools} == TOOL_NAMES
                result = await session.call_tool("mapgis_diagnose", {})
                assert result.is_error is False
                assert result.structured_content["simulated"] is True
                assert result.structured_content["error"]["code"] == "ERR_BRIDGE_UNAVAILABLE"
                assert result.structured_content["data"]["mcp_version"] == initialized.protocol_version
                outside_file = tmp_path.parent / f"{tmp_path.name}-outside.txt"
                outside_file.write_text("outside workspace", encoding="utf-8")
                escaped = await session.call_tool("mapgis_inspect_layer", {"path": str(outside_file.resolve())})
                assert escaped.is_error is False
                assert escaped.structured_content["simulated"] is True
                assert escaped.structured_content["status"] == "failed"
                assert escaped.structured_content["error"]["code"] == "ERR_PATH_OUT_OF_WORKSPACE"
    finally:
        process.terminate()
        try:
            await asyncio.wait_for(process.wait(), timeout=3)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()
