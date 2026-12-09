from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path
from typing import Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field, ValidationError

from . import __version__
from .bridge_client import call_bridge
from .errors import ERRORS, MapGISError
from .local_backend import call_local
from .models import (
    AppendData, AttributeUpdate, Backend, CRSData, DiagnoseData, DeleteData, ExportData,
    BufferData, OverlayData, ClipData, StatsData, SpatialJoinData,
    ExportFormat, Feature, JobStatusData, LayerInfoData, QueryData, RegionBuildData,
    ReprojectData, ToolResult, TopologyCheckData, TopologyRule, UpdateData, EngineRegionBuildData,
    ParseMpjData, ContourAssignData, SampleProfileData, ChartData,
    AttributeJoinData, ExcelConvertData,
    ProjectClipData, ProfileRenderData, ReportData, MapdbInspectData,
    EdgeMatchData, LayoutExportData, RasterVectorizeData,
)
from .path_policy import validate_workspace_directory, validate_workspace_member, validate_workspace_path


server = MCPServer(
    name="mapgis67-mcp",
    version=__version__,
    instructions=(
        "MapGIS 6.7 standalone Windows MCP server. Defaults to the in-process pure-Python "
        "read/write/analysis backend (simulated=false); optional 32-bit native topology build "
        "requires DogServer67 and an x86 runtime. Set MAPGIS_MCP_WORKSPACES to allowed workspace "
        "directories before calling file tools; set MAPGIS_BACKEND=bridge only for bridge testing."
    ),
)

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)
OUTPUT = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)


def _backend_mode() -> str:
    mode = os.environ.get("MAPGIS_BACKEND", "local").strip().lower() or "local"
    if mode not in {"local", "hybrid", "bridge", "mock"}:
        raise MapGISError(
            "ERR_INVALID_ARGUMENT",
            f"Unsupported MAPGIS_BACKEND '{mode}'",
            "Set MAPGIS_BACKEND to 'local' (default), 'hybrid', 'bridge', or 'mock'.",
        )
    return mode


def _should_use_bridge(mode: str, method: str, params: dict[str, Any]) -> bool:
    if mode in {"bridge", "mock"}:
        return True
    if mode == "local":
        return False
    if mode == "hybrid":
        return (
            params.get("backend") == "sdk"
            or (method == "mapgis.diagnose" and bool(params.get("check_dongle", False)))
            or method == "mapgis.get_job_status"
        )
    return False


def _validate_nested_inputs(kind: str, checked: dict[str, Any], artifacts: list[Path]) -> None:
    if kind == "profile_data_if_path":
        raw = checked.get("profile_data")
        if isinstance(raw, str):
            validated = validate_workspace_path(raw)
            checked["profile_data"] = str(validated)
            artifacts.append(validated)
    elif kind == "report_sections":
        raw_sections = checked.get("sections")
        if isinstance(raw_sections, list):
            updated_sections = []
            for section in raw_sections:
                if isinstance(section, dict) and section.get("type") == "image" and "path" in section:
                    raw_path = section.get("path")
                    if not isinstance(raw_path, str):
                        raise MapGISError("ERR_PATH_INVALID", "Image section path must be a string path")
                    validated = validate_workspace_path(raw_path)
                    artifacts.append(validated)
                    section = {**section, "path": str(validated)}
                updated_sections.append(section)
            checked["sections"] = updated_sections
    elif kind == "layout_elements":
        raw_layout = checked.get("layout")
        if isinstance(raw_layout, dict) and isinstance(raw_layout.get("elements"), list):
            updated_elements = []
            for element in raw_layout["elements"]:
                if isinstance(element, dict):
                    elem_type = element.get("type", "text")
                    if elem_type == "map_frame" and isinstance(element.get("layers"), list):
                        validated_layers = []
                        for layer in element["layers"]:
                            if not isinstance(layer, str):
                                raise MapGISError("ERR_PATH_INVALID", "map_frame layer path must be a string path")
                            validated = validate_workspace_path(layer)
                            artifacts.append(validated)
                            validated_layers.append(str(validated))
                        element = {**element, "layers": validated_layers}
                    elif elem_type in {"legend", "image"}:
                        key = "image_path" if elem_type == "legend" else "path"
                        raw_img = element.get(key)
                        if not isinstance(raw_img, str):
                            raise MapGISError("ERR_PATH_INVALID", f"{elem_type} {key} must be a string path")
                        validated = validate_workspace_path(raw_img)
                        artifacts.append(validated)
                        element = {**element, key: str(validated)}
                updated_elements.append(element)
            checked["layout"] = {**raw_layout, "elements": updated_elements}


async def execute(
    method: str,
    params: dict[str, Any],
    output_model: type[BaseModel],
    *,
    inputs: tuple[str, ...] = (),
    optional_inputs: tuple[str, ...] = (),
    optional_workspace_members: tuple[str, ...] = (),
    input_lists: tuple[str, ...] = (),
    outputs: tuple[str, ...] = (),
    output_dirs: tuple[str, ...] = (),
    optional_output_dirs: tuple[str, ...] = (),
    nested_inputs: str | None = None,
    must_differ: tuple[str, str] | None = None,
) -> ToolResult:
    mode = "local"
    use_bridge = False
    try:
        mode = _backend_mode()
        use_bridge = _should_use_bridge(mode, method, params)
        checked = dict(params)
        artifacts = []
        for field in inputs:
            checked[field] = str(validate_workspace_path(checked[field]))
            artifacts.append(Path(checked[field]))
        for field in optional_inputs:
            if checked.get(field) is not None:
                checked[field] = str(validate_workspace_path(str(checked[field])))
                artifacts.append(Path(checked[field]))
        for field in optional_workspace_members:
            if checked.get(field) is not None:
                validated = validate_workspace_member(str(checked[field]))
                checked[field] = str(validated)
                if validated.is_file():
                    artifacts.append(validated)
        for field in input_lists:
            raw_items = checked.get(field)
            if not isinstance(raw_items, list):
                raise MapGISError("ERR_INVALID_ARGUMENT", f"{field} must be a list of file paths")
            validated_items = []
            for item in raw_items:
                validated = validate_workspace_path(str(item))
                artifacts.append(validated)
                validated_items.append(str(validated))
            checked[field] = validated_items
        if nested_inputs is not None:
            _validate_nested_inputs(nested_inputs, checked, artifacts)
        for field in outputs:
            checked[field] = str(validate_workspace_path(checked[field], output=True))
        for field in output_dirs:
            checked[field] = str(validate_workspace_directory(str(checked[field])))
        for field in optional_output_dirs:
            if checked.get(field) is not None:
                checked[field] = str(validate_workspace_directory(str(checked[field])))
        if must_differ and checked[must_differ[0]] == checked[must_differ[1]]:
            raise MapGISError("ERR_INVALID_ARGUMENT", "Input and output paths must be different", "Choose a new output path and preserve the original source layer.")
        use_bridge = _should_use_bridge(mode, method, checked)
        if use_bridge:
            response = await call_bridge(method, checked, artifacts)
        else:
            response = await call_local(method, checked, artifacts)
        try:
            data = response.get("data", {})
            status = response.get("status", "succeeded")
            error = response.get("error")
            if (status == "failed") != (error is not None):
                raise MapGISError("ERR_BRIDGE_PROTOCOL", "Bridge result status and error do not match")
            simulated = bool(response.get("simulated", True))
            # Preserve transport/provenance metadata from the backend/bridge. A real backend
            # that reports real data or session/pid evidence must not be relabelled as simulated.
            provenance = {key: value for key, value in response.items()
                          if key in {"backend", "bridge_platform", "worker_pid", "session_id"}}
            return ToolResult(simulated=simulated, operation=method, status=status,
                              data=output_model.model_validate(data), error=response.get("error"), **provenance)
        except ValidationError:
            raise MapGISError("ERR_BRIDGE_PROTOCOL", "Bridge result does not match the tool result contract") from None
    except MapGISError as exc:
        return ToolResult(
            simulated=use_bridge,
            operation=method,
            status="failed",
            data=output_model(),
            error={"code": exc.code, "message": exc.message, "hint": exc.hint},
        )
    except (KeyError, TypeError, ValueError) as exc:
        payload = ERRORS["ERR_INVALID_ARGUMENT"]
        return ToolResult(
            simulated=use_bridge,
            operation=method,
            status="failed",
            data=output_model(),
            error={"code": "ERR_INVALID_ARGUMENT", "message": str(exc) or payload[1], "hint": payload[2]},
        )


@server.tool(annotations=READ_ONLY, description="Check MCP-to-bridge health and expose Worker, licence, dongle, session, and staging diagnostics.")
async def mapgis_diagnose(ctx: Context, check_dongle: bool = False) -> ToolResult[DiagnoseData]:
    result = await execute("mapgis.diagnose", {"check_dongle": check_dongle}, DiagnoseData)
    # The bridge cannot know what this MCP session negotiated; report the SDK's value.
    result.data.mcp_version = ctx.protocol_version
    return result


@server.tool(annotations=READ_ONLY, description="Inspect a MapGIS vector layer and return its type, counts, fields, bbox, and CRS summary.")
async def mapgis_inspect_layer(path: str, backend: Backend = "auto") -> ToolResult[LayerInfoData]:
    return await execute("mapgis.inspect_layer", {"path": path, "backend": backend}, LayerInfoData, inputs=("path",))


@server.tool(annotations=READ_ONLY, description="Query features with an optional where expression or bbox and bounded pagination.")
async def mapgis_query_features(
    path: str,
    where: str | None = None,
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4),
    limit: int = Field(default=100, ge=1, le=1000),
    offset: int = Field(default=0, ge=0),
    include_geometry: bool = False,
) -> ToolResult[QueryData]:
    return await execute("mapgis.query_features", {"path": path, "where": where, "bbox": bbox, "limit": limit, "offset": offset, "include_geometry": include_geometry}, QueryData, inputs=("path",))


@server.tool(annotations=READ_ONLY, description="Read a MapGIS layer's native coordinate reference parameters and EPSG hint.")
async def mapgis_get_crs(path: str) -> ToolResult[CRSData]:
    return await execute("mapgis.get_crs", {"path": path}, CRSData, inputs=("path",))


@server.tool(annotations=WRITE, description="Update attributes by stable entity ID. Dry-run defaults to true. Writes may target a separate output file.")
async def mapgis_update_attributes(
    path: str,
    updates: list[AttributeUpdate],
    output_path: str | None = None,
    overwrite: bool = False,
    dry_run: bool = True,
    pack_on_save: bool = True,
) -> ToolResult[UpdateData]:
    params = {"path": path, "updates": [item.model_dump() for item in updates], "output_path": output_path, "overwrite": overwrite, "dry_run": dry_run, "pack_on_save": pack_on_save}
    outputs = ()
    if output_path and not overwrite:
        outputs = ("output_path",)
    elif overwrite:
        outputs = ("path",)
    return await execute("mapgis.update_attributes", params, UpdateData, inputs=("path",), outputs=outputs, must_differ=(() if overwrite else (("path", "output_path") if output_path else ())))


@server.tool(annotations=WRITE, description="Append point, line, or region features to a layer, optionally writing to a separate output.")
async def mapgis_append_features(
    path: str,
    features: list[Feature],
    output_path: str | None = None,
    overwrite: bool = False,
    create_if_missing: bool = False,
) -> ToolResult[AppendData]:
    params = {"path": path, "features": [item.model_dump() for item in features], "output_path": output_path, "overwrite": overwrite, "create_if_missing": create_if_missing}
    inputs = () if create_if_missing else ("path",)
    outputs = ("path",) if create_if_missing or overwrite else ()
    if output_path and not overwrite:
        outputs += ("output_path",)
    return await execute("mapgis.append_features", params, AppendData, inputs=inputs, outputs=outputs, must_differ=(() if overwrite else (("path", "output_path") if output_path else ())))


@server.tool(annotations=WRITE, description="Soft-delete features by entity ID, optionally compacting the layer.")
async def mapgis_delete_features(
    path: str,
    ent_ids: list[int],
    compact: bool = True,
    output_path: str | None = None,
    overwrite: bool = False,
    confirm_token: str | None = None,
) -> ToolResult[DeleteData]:
    params = {"path": path, "ent_ids": ent_ids, "compact": compact, "output_path": output_path, "overwrite": overwrite, "confirm_token": confirm_token}
    outputs = ()
    if output_path and not overwrite:
        outputs = ("output_path",)
    elif overwrite:
        outputs = ("path",)
    return await execute("mapgis.delete_features", params, DeleteData, inputs=("path",), outputs=outputs, must_differ=(() if overwrite else (("path", "output_path") if output_path else ())))


@server.tool(annotations=OUTPUT, description="Reproject to a new output layer. In-place output is rejected by the bridge contract.")
async def mapgis_reproject_layer(
    input_path: str,
    output_path: str,
    target_crs_params: dict[str, Any],
    source_crs_override: dict[str, Any] | None = None,
) -> ToolResult[ReprojectData]:
    return await execute("mapgis.reproject_layer", {"input_path": input_path, "output_path": output_path, "target_crs_params": target_crs_params, "source_crs_override": source_crs_override}, ReprojectData, inputs=("input_path",), outputs=("output_path",), must_differ=("input_path", "output_path"))


@server.tool(annotations=READ_ONLY, description="Check selected topology rules; large jobs may return a job_id for polling.")
async def mapgis_topology_check(
    path: str,
    rules: list[TopologyRule],
    tolerance: float = Field(default=0.0, ge=0),
    async_mode: bool = False,
) -> ToolResult[TopologyCheckData]:
    return await execute("mapgis.topology_check", {"path": path, "rules": rules, "tolerance": tolerance, "async_mode": async_mode}, TopologyCheckData, inputs=("path",))


@server.tool(annotations=OUTPUT, description="Legacy Python-only region builder from .wl to .wp (supports async_mode jobs). Note: on nested holes Python creates inner rings as separate polygons; use mapgis_build_regions with engine='native' (tolerance>=0.2) when MapGIS-exact nesting is required.")
async def mapgis_topology_build_regions(
    input_wl_path: str,
    output_wp_path: str,
    auto_clip: bool = True,
    min_line_length: float = Field(default=0.0, ge=0),
    async_mode: bool = True,
) -> ToolResult[RegionBuildData]:
    return await execute("mapgis.topology_build_regions", {"input_wl_path": input_wl_path, "output_wp_path": output_wp_path, "auto_clip": auto_clip, "min_line_length": min_line_length, "async_mode": async_mode}, RegionBuildData, inputs=("input_wl_path",), outputs=("output_wp_path",))


@server.tool(annotations=OUTPUT, description="Build regions with engine='python' (default; builds inner rings as separate polygons on nested holes), 'native' (MapGIS-exact, requires external DogServer, x86 runtime, tolerance>=0.2), or 'auto'. set_crs applies FRAM map parameters.")
async def mapgis_build_regions(
    path: str,
    out_path: str,
    engine: Literal["python", "native", "auto"] = "python",
    tolerance: float = Field(default=0.2, ge=0),
    set_crs: bool = False,
    nested_hole: Literal["strict", "allow"] = "strict",
) -> ToolResult[EngineRegionBuildData]:
    return await execute("mapgis.build_regions", {"path": path, "out_path": out_path,
                         "engine": engine, "tolerance": tolerance, "set_crs": set_crs,
                         "nested_hole": nested_hole},
                         EngineRegionBuildData, inputs=("path",), outputs=("out_path",),
                         must_differ=("path", "out_path"))


@server.tool(annotations=READ_ONLY, description="Poll the state, progress, elapsed time, and output path of an asynchronous operation.")
async def mapgis_get_job_status(job_id: str) -> ToolResult[JobStatusData]:
    return await execute("mapgis.get_job_status", {"job_id": job_id}, JobStatusData)


@server.tool(annotations=OUTPUT, description="Export to GeoPackage, Shapefile, or GeoJSON.")
async def mapgis_export_standard(
    input_path: str,
    output_path: str,
    format: ExportFormat,
    scale_factor: float | None = None,
    wkid: int | None = None,
) -> ToolResult[ExportData]:
    return await execute("mapgis.export_standard", {"input_path": input_path, "output_path": output_path, "format": format, "scale_factor": scale_factor, "wkid": wkid}, ExportData, inputs=("input_path",), outputs=("output_path",))


@server.tool(annotations=OUTPUT, description="按距离生成缓冲面并另存新的 .wp 文件，不覆盖原图；负距离对线/面无效。")
async def mapgis_buffer(
    input_path: str,
    output_path: str,
    distance: float,
    cap_style: str = "round",
    join_style: str = "round",
    resolution: int = 16,
    dissolve: bool = False,
    target_crs_params: dict | None = None,
    overwrite: bool = False,
) -> ToolResult[BufferData]:
    return await execute("mapgis.buffer", {"input_path": input_path, "output_path": output_path, "distance": distance, "cap_style": cap_style, "join_style": join_style, "resolution": resolution, "dissolve": dissolve, "target_crs_params": target_crs_params, "overwrite": overwrite}, BufferData, inputs=("input_path",), outputs=("output_path",))


@server.tool(annotations=OUTPUT, description="对两个面图层执行叠加分析并另存新的 .wp 文件，不覆盖原图。")
async def mapgis_overlay(
    input_path_a: str,
    input_path_b: str,
    output_path: str,
    operation: str,
    target_crs_params: dict | None = None,
    overwrite: bool = False,
) -> ToolResult[OverlayData]:
    return await execute("mapgis.overlay", {"input_path_a": input_path_a, "input_path_b": input_path_b, "output_path": output_path, "operation": operation, "target_crs_params": target_crs_params, "overwrite": overwrite}, OverlayData, inputs=("input_path_a", "input_path_b"), outputs=("output_path",))


@server.tool(annotations=OUTPUT, description="用裁剪面裁剪目标面图层并另存新的 .wp 文件，不覆盖原图。")
async def mapgis_clip(
    target_path: str,
    clip_path: str,
    output_path: str,
    target_crs_params: dict | None = None,
    overwrite: bool = False,
) -> ToolResult[ClipData]:
    return await execute("mapgis.clip", {"target_path": target_path, "clip_path": clip_path, "output_path": output_path, "target_crs_params": target_crs_params, "overwrite": overwrite}, ClipData, inputs=("target_path", "clip_path"), outputs=("output_path",))


@server.tool(annotations=READ_ONLY, description="只读统计图层要素的面积、长度、质心及指定属性，不写入文件。")
async def mapgis_stats(
    input_path: str,
    fields: list[str] | None = None,
    area: bool = True,
    length: bool = True,
    centroid: bool = True,
    tolerance: float | None = None,
) -> ToolResult[StatsData]:
    return await execute("mapgis.stats", {"input_path": input_path, "fields": fields, "area": area, "length": length, "centroid": centroid, "tolerance": tolerance}, StatsData, inputs=("input_path",))


@server.tool(annotations=OUTPUT, description="按空间关系将面属性连接到点并另存新的 .wt 文件，不覆盖原图。")
async def mapgis_spatial_join(
    points_path: str,
    polygons_path: str,
    output_path: str,
    predicate: str = "within",
    how: str = "inner",
    fields: list[str] | None = None,
    target_crs_params: dict | None = None,
    overwrite: bool = False,
) -> ToolResult[SpatialJoinData]:
    return await execute("mapgis.spatial_join", {"points_path": points_path, "polygons_path": polygons_path, "output_path": output_path, "predicate": predicate, "how": how, "fields": fields, "target_crs_params": target_crs_params, "overwrite": overwrite}, SpatialJoinData, inputs=("points_path", "polygons_path"), outputs=("output_path",))


@server.tool(annotations=READ_ONLY, description="只读解析 MapGIS 6.7 工程文件（.MPJ），返回工程标题、图形范围与图层清单；三级路径回退定位，不修改原文件。")
async def mapgis_parse_mpj(
    mpj_path: str,
    resolve_relative: bool = True,
    fallback_to_filename: bool = True,
) -> ToolResult[ParseMpjData]:
    return await execute("mapgis.parse_mpj",
                         {"mpj_path": mpj_path, "resolve_relative": resolve_relative,
                          "fallback_to_filename": fallback_to_filename},
                         ParseMpjData, inputs=("mpj_path",))


@server.tool(annotations=OUTPUT, description="按参考线法向求交排序给等高线批量赋高程（start_elevation + i*interval），结果写入新的 .wl 副本，不修改原图。")
async def mapgis_contour_assign_elevation(
    input_path: str,
    output_path: str,
    elevation_field: str = "auto",
    start_elevation: float | None = None,
    interval: float | None = None,
    reference_line: list[list[float]] | None = None,
    overwrite: bool = False,
    dry_run: bool = False,
) -> ToolResult[ContourAssignData]:
    return await execute("mapgis.contour_assign_elevation",
                         {"input_path": input_path, "output_path": output_path,
                          "elevation_field": elevation_field, "start_elevation": start_elevation,
                          "interval": interval, "reference_line": reference_line,
                          "overwrite": overwrite, "dry_run": dry_run},
                         ContourAssignData, inputs=("input_path",), outputs=("output_path",))


@server.tool(annotations=OUTPUT, description="沿剖面线采样等高线高程，输出严格递增的 (距离, 高程) 序列到 JSON/CSV，不修改原图层。")
async def mapgis_sample_profile(
    contour_path: str,
    output_path: str,
    profile_line: list[list[float]],
    elevation_field: str = "auto",
    method: str = "pchip",
    sample_count: int | None = None,
    overwrite: bool = False,
) -> ToolResult[SampleProfileData]:
    return await execute("mapgis.sample_profile",
                         {"contour_path": contour_path, "output_path": output_path,
                          "profile_line": profile_line, "elevation_field": elevation_field,
                          "method": method, "sample_count": sample_count,
                          "overwrite": overwrite},
                         SampleProfileData, inputs=("contour_path",), outputs=("output_path",))


@server.tool(annotations=OUTPUT, description="从外部厚度表生成综合地层柱状图 PNG，支持等比与压缩模式，不读取原始地质图层。")
async def mapgis_generate_layer_chart(
    layers: list[dict],
    output_path: str,
    title: str = "",
    scale: str = "proportional",
    total_height_cm: float = 20.0,
    min_visible_mm: float = 0.8,
    columns: list[str] | None = None,
    legend_source: str | None = None,
    overwrite: bool = False,
    dpi: int = 150,
) -> ToolResult[ChartData]:
    return await execute(
        "mapgis.generate_layer_chart",
        {
            "layers": layers, "output_path": output_path, "title": title, "scale": scale,
            "total_height_cm": total_height_cm, "min_visible_mm": min_visible_mm,
            "columns": columns, "legend_source": legend_source, "overwrite": overwrite, "dpi": dpi,
        },
        ChartData,
        optional_workspace_members=("legend_source",),
        outputs=("output_path",),
    )


@server.tool(annotations=OUTPUT, description="按关键字段把明码表(.WAT)属性左连接到 .WL/.WP/.WT，未匹配行保留并计空，另存新图层，不修改原图。")
async def mapgis_attribute_join(
    layer_path: str,
    table_path: str,
    layer_key: str,
    table_key: str,
    output_path: str,
    fields: list[str] | None = None,
    overwrite: bool = False,
) -> ToolResult[AttributeJoinData]:
    return await execute("mapgis.attribute_join",
                         {"layer_path": layer_path, "table_path": table_path, "layer_key": layer_key,
                          "table_key": table_key, "output_path": output_path, "fields": fields,
                          "overwrite": overwrite},
                         AttributeJoinData, inputs=("layer_path", "table_path"), outputs=("output_path",))


@server.tool(annotations=OUTPUT, description="Excel(.xlsx) 与 MapGIS 明码表(.WAT) 双向转换，源文件只读，输出走 overwrite/.bak。")
async def mapgis_excel_convert(
    direction: str,
    source_path: str,
    output_path: str,
    sheet: int | str = 0,
    overwrite: bool = False,
) -> ToolResult[ExcelConvertData]:
    return await execute("mapgis.excel_convert",
                         {"direction": direction, "source_path": source_path, "output_path": output_path,
                          "sheet": sheet, "overwrite": overwrite},
                         ExcelConvertData, inputs=("source_path",), outputs=("output_path",))


@server.tool(annotations=OUTPUT, description="解析 .MPJ 后用裁剪多边形批量裁剪工程内所有矢量图层，逐层另存到新目录，原工程与源图层只读。")
async def mapgis_project_clip(
    mpj_path: str,
    clip_geometry: list[list[float]] | str,
    output_dir: str,
    overwrite: bool = False,
) -> ToolResult[ProjectClipData]:
    return await execute("mapgis.project_clip",
                         {"mpj_path": mpj_path, "clip_geometry": clip_geometry,
                          "output_dir": output_dir, "overwrite": overwrite},
                         ProjectClipData, inputs=("mpj_path",), output_dirs=("output_dir",))


@server.tool(annotations=OUTPUT, description="把剖面采样 (距离, 高程) 序列或采样 JSON 渲染成 PNG/SVG 剖面曲线，支持中文标题与纵轴拉伸，不修改采样数据。")
async def mapgis_profile_render(
    profile_data: list[list[float]] | list[dict] | str,
    output_path: str,
    format: str = "png",
    title: str = "",
    vertical_exaggeration: float = 1.0,
    overwrite: bool = False,
) -> ToolResult[ProfileRenderData]:
    return await execute("mapgis.profile_render",
                         {"profile_data": profile_data, "output_path": output_path, "format": format,
                          "title": title, "vertical_exaggeration": vertical_exaggeration,
                          "overwrite": overwrite},
                         ProfileRenderData, outputs=("output_path",), nested_inputs="profile_data_if_path")

@server.tool(annotations=OUTPUT, description="按结构化章节（标题/段落/表格/图片/分页）生成 .docx 报告，支持模板占位符，输出走 overwrite/.bak。")
async def mapgis_generate_report(
    sections: list[dict],
    output_path: str,
    title: str = "",
    subtitle: str = "",
    template_path: str | None = None,
    format: str = "docx",
    overwrite: bool = False,
) -> ToolResult[ReportData]:
    return await execute("mapgis.generate_report",
                         {"sections": sections, "output_path": output_path, "title": title,
                          "subtitle": subtitle, "template_path": template_path,
                          "format": format, "overwrite": overwrite},
                         ReportData, optional_inputs=("template_path",), outputs=("output_path",),
                         nested_inputs="report_sections")


@server.tool(annotations=READ_ONLY, description="只读解析 MapGIS 图库 .DBS：层类清单、文件条目、段表与内嵌块；未核验字段标注 inferred，不写文件。")
async def mapgis_mapdb_inspect(dbs_path: str) -> ToolResult[MapdbInspectData]:
    return await execute("mapgis.mapdb_inspect", {"dbs_path": dbs_path},
                         MapdbInspectData, inputs=("dbs_path",))

@server.tool(annotations=OUTPUT, description="相邻图幅接边：按容差与可选属性键检测/对齐跨图幅同名要素端点，detect 只报告，apply 写新副本，源文件只读。")
async def mapgis_edge_match(
    layer_paths: list[str],
    tolerance: float,
    output_path: str | None = None,
    key_field: str | None = None,
    mode: str = "detect",
    overwrite: bool = False,
) -> ToolResult[EdgeMatchData]:
    return await execute("mapgis.edge_match",
                         {"layer_paths": layer_paths, "tolerance": tolerance,
                          "output_path": output_path, "key_field": key_field,
                          "mode": mode, "overwrite": overwrite},
                         EdgeMatchData, input_lists=("layer_paths",),
                         optional_output_dirs=("output_path",))


@server.tool(annotations=OUTPUT, description="按版面模型导出成品页（图框/标题/图例/比例尺/指北针/插图）为 PNG/SVG，不调用打印机驱动。")
async def mapgis_layout_export(
    layout: dict,
    output_path: str,
    format: str = "png",
    dpi: int = 150,
    overwrite: bool = False,
) -> ToolResult[LayoutExportData]:
    return await execute("mapgis.layout_export",
                         {"layout": layout, "output_path": output_path,
                          "format": format, "dpi": dpi, "overwrite": overwrite},
                         LayoutExportData, outputs=("output_path",),
                         nested_inputs="layout_elements")


@server.tool(annotations=OUTPUT, description="按颜色/灰度分层把扫描图矢量化为 .wl/.wp：颜色掩膜→去噪→细化→折线追踪→简化→断线连接，或轮廓追踪出闭合区；源图只读。")
async def mapgis_raster_vectorize(
    image_path: str,
    layers: list[dict],
    output_dir: str,
    pixel_to_map: dict | None = None,
    gap_tolerance: float = 0.0,
    overwrite: bool = False,
    max_dimension: int | None = None,
) -> ToolResult[RasterVectorizeData]:
    return await execute("mapgis.raster_vectorize",
                         {"image_path": image_path, "layers": layers, "output_dir": output_dir,
                          "pixel_to_map": pixel_to_map, "gap_tolerance": gap_tolerance,
                          "overwrite": overwrite, "max_dimension": max_dimension},
                         RasterVectorizeData, inputs=("image_path",), output_dirs=("output_dir",))


def main() -> None:
    parser = argparse.ArgumentParser(description="MapGIS 6.7 MCP server")
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.transport == "stdio":
        asyncio.run(server.run_stdio_async())
    else:
        asyncio.run(server.run_streamable_http_async(host=args.host, port=args.port, stateless_http=True, json_response=True))


if __name__ == "__main__":
    main()
