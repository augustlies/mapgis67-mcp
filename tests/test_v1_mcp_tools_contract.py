from __future__ import annotations

import hashlib
import os
import shutil
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

import pytest
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from pymapgis import Reader

import ast
import importlib.util
import json
import re

ROOT = Path(__file__).parents[1]
FIXTURES = ROOT / "temp" / "p1_fixtures" / "minimal"
RECT3_WL_SHA256 = "05a122401bb803f7631c55f35bee2554849e4cc0b7d839d973ff8bb831c458b8"

EXPECTED_TOOLS = {
    "mapgis_diagnose": "READ_ONLY",
    "mapgis_inspect_layer": "READ_ONLY",
    "mapgis_query_features": "READ_ONLY",
    "mapgis_get_crs": "READ_ONLY",
    "mapgis_update_attributes": "WRITE",
    "mapgis_append_features": "WRITE",
    "mapgis_delete_features": "WRITE",
    "mapgis_reproject_layer": "OUTPUT",
    "mapgis_topology_check": "READ_ONLY",
    "mapgis_topology_build_regions": "OUTPUT",
    "mapgis_build_regions": "OUTPUT",
    "mapgis_get_job_status": "READ_ONLY",
    "mapgis_export_standard": "OUTPUT",
    "mapgis_buffer": "OUTPUT",
    "mapgis_overlay": "OUTPUT",
    "mapgis_clip": "OUTPUT",
    "mapgis_stats": "READ_ONLY",
    "mapgis_spatial_join": "OUTPUT",
    "mapgis_parse_mpj": "READ_ONLY",
    "mapgis_contour_assign_elevation": "OUTPUT",
    "mapgis_sample_profile": "OUTPUT",
    "mapgis_generate_layer_chart": "OUTPUT",
    "mapgis_attribute_join": "OUTPUT",
    "mapgis_excel_convert": "OUTPUT",
    "mapgis_project_clip": "OUTPUT",
    "mapgis_profile_render": "OUTPUT",
    "mapgis_generate_report": "OUTPUT",
    "mapgis_mapdb_inspect": "READ_ONLY",
    "mapgis_edge_match": "OUTPUT",
    "mapgis_layout_export": "OUTPUT",
    "mapgis_raster_vectorize": "OUTPUT",
}

FORBIDDEN_IMPORTS = {
    "shapely",
    "geopandas",
    "pymapgis",
    "numpy",
    "pyproj",
    "mapgis_mcp.native_writer",
    "mapgis_mcp.native_verify",
    "mapgis_mcp.topology",
}

FORBIDDEN_BODY_TOKENS = (
    "polygonize",
    "os.replace",
    "gdf",
    "GeoDataFrame",
    ".geometry",
    "to_file",
    "read_file",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _wp_header_ok(path: Path) -> bool:
    header = Path(path).read_bytes()[:20]
    return (
        len(header) >= 20
        and header[:4] == b"WMAP"
        and header[4:8] == b"`D23"
        and int.from_bytes(header[8:12], "little") == 2
        and int.from_bytes(header[12:16], "little") == 657
        and int.from_bytes(header[16:20], "little") == 16
    )


def _local_env(workspace: Path) -> dict[str, str]:
    env = os.environ.copy()
    for key in ("MAPGIS_BACKEND", "MAPGIS_BRIDGE_TOKEN", "MAPGIS_BRIDGE_HOST", "MAPGIS_BRIDGE_PORT"):
        env.pop(key, None)
    env["MAPGIS_MCP_WORKSPACES"] = str(workspace)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    return env


@asynccontextmanager
async def _session(workspace: Path) -> AsyncIterator[ClientSession]:
    params = StdioServerParameters(command=sys.executable, args=["-m", "mapgis_mcp.server", "--transport", "stdio"], env=_local_env(workspace), cwd=ROOT)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield session


def _fixture_hashes() -> dict[str, str]:
    return {
        str(path.relative_to(FIXTURES)): _sha256(path)
        for path in sorted(FIXTURES.rglob("*"))
        if path.is_file()
    }


@pytest.fixture(scope="module", autouse=True)
def _fixtures_unchanged():
    before = _fixture_hashes()
    try:
        yield
    finally:
        after = _fixture_hashes()
        assert after == before, "files under temp/p1_fixtures/minimal were modified during the test session"


def _payload(result: object) -> dict:
    structured = getattr(result, "structured_content", None)
    if structured is not None:
        return structured
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if text:
            return json.loads(text)
    raise AssertionError("tool call returned neither structured_content nor a text content block")


def _module_import_names(tree: ast.Module) -> list[str]:
    names: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            names.append(module)
            names.extend(module + "." + alias.name for alias in node.names)
    return names


def _import_hits(name: str) -> bool:
    stripped = name.lstrip(".")
    relative = stripped.split(".")[-1] if stripped else ""
    if relative in {"native_writer", "native_verify", "topology"}:
        return True
    return any(stripped == item or stripped.startswith(item + ".") for item in FORBIDDEN_IMPORTS)


def _tool_functions(tree: ast.Module) -> dict[str, ast.AST]:
    found: dict[str, ast.AST] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            if (
                isinstance(target, ast.Attribute)
                and target.attr == "tool"
                and isinstance(target.value, ast.Name)
                and target.value.id == "server"
            ):
                found[node.name] = node
    return found


async def test_all_tools_registered_with_correct_annotations(tmp_path: Path) -> None:
    async with _session(tmp_path) as session:
        tools = (await session.list_tools()).tools
    names = {tool.name for tool in tools}
    assert names == set(EXPECTED_TOOLS), f"registered tools differ: missing={set(EXPECTED_TOOLS) - names}, unexpected={names - set(EXPECTED_TOOLS)}"
    for tool in tools:
        assert tool.description and tool.description.strip(), f"{tool.name} has an empty description"
        assert len(tool.description.strip()) >= 10 and all(ord(ch) >= 32 for ch in tool.description), (
            f"{tool.name} has invalid/control description: {tool.description!r}"
        )
        annotations = tool.annotations
        assert annotations is not None, f"{tool.name} has no annotations"
        read_only = getattr(annotations, "readOnlyHint", getattr(annotations, "read_only_hint", None))
        destructive = getattr(annotations, "destructiveHint", getattr(annotations, "destructive_hint", None))
        expected = EXPECTED_TOOLS[tool.name]
        if expected == "READ_ONLY":
            assert read_only is True, f"{tool.name} should be READ_ONLY"
        elif expected == "WRITE":
            assert read_only is False, f"{tool.name} should not be read-only"
            assert destructive is True, f"{tool.name} should be destructive"
        else:
            assert read_only is False, f"{tool.name} should not be read-only"


def test_architecture_server_py_is_routing_only() -> None:
    source = (ROOT / "src" / "mapgis_mcp" / "server.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    for name in _module_import_names(tree):
        assert not _import_hits(name), f"server.py imports business module {name!r}"
    tools = _tool_functions(tree)
    assert set(tools) == set(EXPECTED_TOOLS), f"server.py tool definitions differ: {sorted(tools)}"
    for name, node in tools.items():
        body = "\n".join(ast.unparse(statement) for statement in node.body)
        for token in FORBIDDEN_BODY_TOKENS:
            marker = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(token)}\s*\(")
            assert not marker.search(body), f"tool {name!r} body contains business call marker {token!r}"
        assert "execute(" in body, f"tool {name!r} body does not delegate to execute(...)"


async def test_readonly_tool_returns_toolresult_contract(tmp_path: Path) -> None:
    src = tmp_path / "rect3.WL"
    shutil.copy2(FIXTURES / "rect3.WL", src)
    before = _sha256(src)
    assert before == RECT3_WL_SHA256
    async with _session(tmp_path) as session:
        result = await session.call_tool("mapgis_inspect_layer", {"path": str(src), "backend": "auto"})
    payload = _payload(result)
    for key in ("simulated", "operation", "status", "data"):
        assert key in payload, f"ToolResult is missing {key!r}"
    assert payload["operation"] == "mapgis.inspect_layer"
    assert payload["status"] == "succeeded"
    data = payload["data"]
    assert "file_type" in data and "logical_feature_count" in data
    assert data["logical_feature_count"] == 3
    assert _sha256(src) == before


async def test_build_regions_stdio_end_to_end(tmp_path: Path, require_external_dogserver) -> None:
    src = tmp_path / "rect3.WL"
    out = tmp_path / "out.wp"
    shutil.copy2(FIXTURES / "rect3.WL", src)
    before = _sha256(src)
    async with _session(tmp_path) as session:
        result = await session.call_tool(
            "mapgis_topology_build_regions",
            {
                "input_wl_path": str(src),
                "output_wp_path": str(out),
                "auto_clip": True,
                "min_line_length": 0.0,
                "async_mode": False,
            },
        )
    payload = _payload(result)
    assert payload["operation"] == "mapgis.topology_build_regions"
    assert payload["status"] == "succeeded", payload.get("error")
    data = payload["data"]
    assert data["regions_created"] == 3
    assert data["output_wp_path"] is not None
    assert out.is_file()
    assert _wp_header_ok(out), f"unexpected WP header: {out.read_bytes()[:20].hex()}"
    with Reader(str(out)) as reader:
        gdf = reader.geodataframe
    assert len(gdf) == 3
    assert bool(gdf.geometry.is_valid.all())
    assert _sha256(src) == before
    if importlib.util.find_spec("mapgis_mcp.native_verify") is None:
        pytest.skip("native verifier unavailable")
    from mapgis_mcp.native_verify import verify_native_readback

    readback = verify_native_readback(out)
    if readback["ok"] is not True and readback.get("reason") in {
        "ERR_DOGSERVER_PROBE_DENIED",
        "ERR_MODAL_DIALOG_BLOCKED",
        "ERR_NATIVE_UNAVAILABLE",
        "ERR_TIMEOUT",
    }:
        pytest.skip(f"native readback environment limit: {readback.get('reason')!r}")
    assert readback["ok"] is True, readback
    assert readback["reg_num"] == 3, readback


def test_write_tools_default_to_save_as_with_backup_support() -> None:
    """Write tools must save-as by default and back up before in-place replace."""
    backend_source = (ROOT / "src" / "mapgis_mcp" / "local_backend.py").read_text(encoding="utf-8")
    for method in ("mapgis.update_attributes", "mapgis.append_features", "mapgis.delete_features"):
        pattern = re.compile(
            r'if method == "' + re.escape(method) + r'":(.*?)(?=\n    if method == |\n    raise MapGISError|\Z)',
            re.S,
        )
        match = pattern.search(backend_source)
        assert match, f"local_backend.py has no {method} branch"
        branch = match.group(1)
        assert "_resolve_write_path(" in branch, f"{method} does not use the save-as resolver"
        if method == "mapgis.update_attributes":
            # dry_run=True validates only and writes nothing, so it may keep
            # the legacy placeholder; the real write branch must use the resolver.
            non_dry_branch = branch.split("else:", 1)[1]
            assert 'params.get("output_path") or in_path' not in non_dry_branch, (
                f"{method} still falls back to in_path when output_path is None"
            )
        else:
            assert 'params.get("output_path") or in_path' not in branch, (
                f"{method} still falls back to in_path when output_path is None"
            )
    assert "def _resolve_write_path(" in backend_source
    writer_source = (ROOT / "src" / "mapgis_mcp" / "native_writer.py").read_text(encoding="utf-8")
    assert "def backup_before_replace(" in writer_source
    assert "shutil.copy2(path, backup_path)" in writer_source
