#!/usr/bin/env python3
"""Automated R1 local MVP verification over real MCP stdio client."""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import geopandas as gpd
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from pymapgis.testing import testdata_path


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_PATH = ROOT / "docs" / "research" / "r1-local-mvp-evidence.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def select_polygon_sample() -> tuple[Path, str]:
    local_candidates = [
        Path(r"D:\GIS\mapgis67\sample\FRAM 1000.WP"),
        Path(r"D:\GIS\mapgis67\sample\analysis\Dsg1.wp"),
    ]
    for candidate in local_candidates:
        if candidate.is_file():
            try:
                from pymapgis import Reader
                with Reader(candidate) as r:
                    if len(r) > 0:
                        return candidate, "D_GIS_sample"
            except Exception:
                continue
    return testdata_path() / "LDZOFBB002.WP", "pymapgis_testdata_fallback"


async def verify() -> dict[str, Any]:
    wt_orig = ROOT / "sdk" / "samples" / "01_图列.WT"
    wl_orig = ROOT / "sdk" / "samples" / "00_图列.WL"
    wp_orig, wp_source_kind = select_polygon_sample()

    orig_hashes_before = {
        str(wt_orig): sha256_file(wt_orig),
        str(wl_orig): sha256_file(wl_orig),
        str(wp_orig): sha256_file(wp_orig),
    }

    with tempfile.TemporaryDirectory(prefix="mapgis67-r1-verify-") as tmp:
        work = Path(tmp)
        wt_copy = work / wt_orig.name
        wl_copy = work / wl_orig.name
        wp_copy = work / wp_orig.name
        shutil.copy2(wt_orig, wt_copy)
        shutil.copy2(wl_orig, wl_copy)
        shutil.copy2(wp_orig, wp_copy)

        copy_hashes_before = {p.name: sha256_file(p) for p in (wt_copy, wl_copy, wp_copy)}

        env = os.environ.copy()
        for key in ("MAPGIS_BACKEND", "MAPGIS_BRIDGE_TOKEN", "MAPGIS_BRIDGE_HOST", "MAPGIS_BRIDGE_PORT"):
            env.pop(key, None)
        env["MAPGIS_MCP_WORKSPACES"] = str(work)
        env["PYTHONPATH"] = os.pathsep.join((str(ROOT / "src"), env.get("PYTHONPATH", "")))

        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mapgis_mcp.server", "--transport", "stdio"],
            env=env,
            cwd=ROOT,
        )

        layer_reports: list[dict[str, Any]] = []
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                initialized = await session.initialize()
                tools = await session.list_tools()

                diag = await session.call_tool("mapgis_diagnose", {"check_dongle": False})
                diag_res = diag.structured_content
                assert diag_res["simulated"] is False
                assert diag_res["status"] == "succeeded"
                assert diag_res["backend"] == "pymapgis"

                for sample_path, orig_path in ((wt_copy, wt_orig), (wl_copy, wl_orig), (wp_copy, wp_orig)):
                    inspect_res = (await session.call_tool("mapgis_inspect_layer", {"path": str(sample_path)})).structured_content
                    assert inspect_res["simulated"] is False
                    assert inspect_res["status"] == "succeeded"
                    assert inspect_res["backend"] == "pymapgis"

                    query_res = (
                        await session.call_tool(
                            "mapgis_query_features",
                            {"path": str(sample_path), "limit": 5, "offset": 0, "include_geometry": True},
                        )
                    ).structured_content
                    assert query_res["simulated"] is False
                    assert query_res["status"] == "succeeded"

                    gpkg_out = work / f"{sample_path.stem}.gpkg"
                    export_res = (
                        await session.call_tool(
                            "mapgis_export_standard",
                            {"input_path": str(sample_path), "output_path": str(gpkg_out), "format": "gpkg"},
                        )
                    ).structured_content
                    assert export_res["simulated"] is False
                    assert export_res["status"] == "succeeded"

                    reopened = gpd.read_file(gpkg_out)
                    expected_count = inspect_res["data"]["logical_feature_count"]
                    assert len(reopened) == expected_count

                    layer_reports.append({
                        "file": sample_path.name,
                        "source_path": str(orig_path),
                        "sha256": copy_hashes_before[sample_path.name],
                        "file_type": inspect_res["data"]["file_type"],
                        "logical_feature_count": expected_count,
                        "fields": inspect_res["data"]["fields"],
                        "bbox": inspect_res["data"]["bbox"],
                        "crs": inspect_res["data"]["crs"],
                        "queried_sample_count": len(query_res["data"]["features"]),
                        "gpkg_export_reopened_count": len(reopened),
                        "gpkg_export_bytes": gpkg_out.stat().st_size,
                    })

        copy_hashes_after = {p.name: sha256_file(p) for p in (wt_copy, wl_copy, wp_copy)}
        assert copy_hashes_before == copy_hashes_after

    orig_hashes_after = {
        str(wt_orig): sha256_file(wt_orig),
        str(wl_orig): sha256_file(wl_orig),
        str(wp_orig): sha256_file(wp_orig),
    }
    assert orig_hashes_before == orig_hashes_after

    return {
        "verified_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "python": sys.version,
        "executable": sys.executable,
        "mcp_protocol_version": initialized.protocol_version,
        "tool_count": len(tools.tools),
        "wp_source_kind": wp_source_kind,
        "originals_unchanged": True,
        "diagnose": diag_res,
        "layers": layer_reports,
    }


def main() -> int:
    report = asyncio.run(verify())
    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"R1 verification passed: {len(report['layers'])} layers verified; evidence -> {EVIDENCE_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
