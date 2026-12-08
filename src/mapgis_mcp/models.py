from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

ErrorCode = Literal[
    "ERR_AUTHENTICATION_FAILED", "ERR_PATH_OUT_OF_WORKSPACE", "ERR_PATH_SYMLINK",
    "ERR_PATH_PARENT_MISSING", "ERR_PATH_INVALID", "ERR_HASH_MISMATCH",
    "ERR_INCONSISTENT_ACTIVE_FLAGS",
    "ERR_BRIDGE_TIMEOUT", "ERR_BRIDGE_UNAVAILABLE", "ERR_FRAME_TOO_LARGE",
    "ERR_BRIDGE_PROTOCOL", "ERR_WORKER_SESSION_INVALID", "ERR_SDK_DONGLE_NOT_FOUND",
    "ERR_MODAL_DIALOG_BLOCKED", "ERR_WORKER_CRASHED_DUMP_CAPTURED", "ERR_JOB_NOT_FOUND",
    "ERR_INVALID_ARGUMENT", "ERR_INTERNAL",
    "ERR_DOGSERVER_NOT_RUNNING", "ERR_DOGSERVER_STATUS_UNKNOWN", "ERR_NATIVE_RUNTIME_UNAVAILABLE",
    "ERR_NATIVE_WORKER", "ERR_NATIVE_TIMEOUT", "ERR_NATIVE_WORKER_EXIT", "ERR_OUTPUT_EXISTS",
    "ERR_REGION_BUILD", "ERR_PRUNE_NEEDS_REVIEW", "ERR_LICENSE_UNCERTAIN",
]


class AttributeUpdate(BaseModel):
    ent_id: int = Field(ge=0)
    fields: dict[str, str | int | float | bool | None]


class Feature(BaseModel):
    geometry_geojson: dict[str, Any]
    attributes: dict[str, str | int | float | bool | None]
    style: dict[str, Any] | None = None


class FieldDefinition(BaseModel):
    name: str = ""
    type: str = ""
    byte_length: int | None = None


class FeatureRecord(BaseModel):
    ent_id: int = 0
    attributes: dict[str, Any] = Field(default_factory=dict)
    geometry: dict[str, Any] | str | None = None


class ControlPointCheck(BaseModel):
    source: list[float] = Field(default_factory=list)
    target: list[float] = Field(default_factory=list)
    error: float | None = None


class TopologyError(BaseModel):
    code: str = ""
    ent_ids: list[int] = Field(default_factory=list)
    coordinate: list[float] | None = None


class DiagnoseData(BaseModel):
    mcp_version: str | None = None
    bridge_rtt_ms: float | None = None
    worker_pid: int | None = None
    worker_memory_bytes: int | None = None
    session_id: int | None = None
    worker_session_valid: bool | None = None
    licence_service: str | None = None
    dongle_available: bool | None = None
    staging_free_bytes: int | None = None


class LayerInfoData(BaseModel):
    file_type: str = ""
    logical_feature_count: int = 0
    physical_slot_count: int = 0
    soft_deleted_count: int = 0
    bbox: list[float] | None = None
    fields: list[FieldDefinition] = Field(default_factory=list)
    crs: dict[str, Any] | None = None
    backend: str = "auto"


class QueryData(BaseModel):
    features: list[FeatureRecord] = Field(default_factory=list)
    total_matched: int = 0
    has_more: bool = False
    offset: int = 0
    limit: int = 100


class CRSData(BaseModel):
    projection: str | None = None
    epsg_hint: int | str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)


class UpdateData(BaseModel):
    dry_run: bool = True
    updated: int = 0
    skipped: int = 0
    change_summary: str = ""


class AppendData(BaseModel):
    appended: int = 0
    ent_ids: list[int] = Field(default_factory=list)
    created: bool = False


class DeleteData(BaseModel):
    deleted: int = 0
    skipped: int = 0
    compacted: bool = False


class ReprojectData(BaseModel):
    before_bbox: list[float] | None = None
    after_bbox: list[float] | None = None
    control_points: list[ControlPointCheck] = Field(default_factory=list)
    output_path: str | None = None


class TopologyCheckData(BaseModel):
    errors: list[TopologyError] = Field(default_factory=list)
    checked_rules: list[str] = Field(default_factory=list)
    job_id: str | None = None
    status: str | None = None


class RegionBuildData(BaseModel):
    job_id: str | None = None
    status: str | None = None
    regions_created: int = 0
    unclosed_residuals: list[TopologyError] = Field(default_factory=list)
    output_wp_path: str | None = None


class EngineRegionBuildData(BaseModel):
    engine_used: str | None = None
    nested_hole: str | None = None
    needs_review: bool = False
    region_count: int = 0
    pruned_ids: list[int] = Field(default_factory=list)
    status: str | None = None
    wp_path: str | None = None
    bytes: int = 0
    sha256: str | None = None
    reason: str | None = None
    error_code: str | None = None
    fallback_reason: str | None = None
    review_ids: list[int] = Field(default_factory=list)
    selection: dict[str, Any] | None = None
    native_attempt: dict[str, Any] | None = None
    crs_applied: bool = False
    crs_effects: dict[str, Any] | None = None
    crs_geometry_check: dict[str, Any] | None = None
    preflight: dict[str, Any] | None = None


class JobStatusData(BaseModel):
    job_id: str = ""
    status: Literal["pending", "running", "succeeded", "failed"] = "pending"
    progress: int = Field(default=0, ge=0, le=100)
    elapsed_ms: int = 0
    output_path: str | None = None
    polls: int | None = None


class ExportData(BaseModel):
    format: str = ""
    output_path: str | None = None
    feature_count: int = 0


class ToolError(BaseModel):
    code: ErrorCode
    message: str
    hint: str


T = TypeVar("T", bound=BaseModel)


class ToolResult(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="allow")
    simulated: bool
    operation: str
    status: Literal["pending", "running", "succeeded", "failed"] = "succeeded"
    data: T
    error: ToolError | None = None


Backend = Literal["auto", "sdk", "python"]
TopologyRule = Literal["dangles", "self_intersections", "micro_short_lines", "overlapping_arcs"]
ExportFormat = Literal["gpkg", "shp", "geojson"]


class BufferData(BaseModel):
    output_path: str = ""
    input_feature_count: int = 0
    output_feature_count: int = 0
    distance: float = 0.0
    cap_style: str = "round"
    join_style: str = "round"
    resolution: int = 16
    dissolve: bool = False
    output_geometry_type: str = "polygon"
    crs: dict[str, Any] | None = None
    crs_warning: str | None = None
    header_ok: bool = False


class OverlayData(BaseModel):
    output_path: str = ""
    overlay_operation: str = ""
    input_feature_count_a: int = 0
    input_feature_count_b: int = 0
    output_feature_count: int = 0
    output_geometry_type: str = "polygon"
    crs: dict[str, Any] | None = None
    crs_warning: str | None = None
    header_ok: bool = False


class ClipData(BaseModel):
    output_path: str = ""
    input_feature_count: int = 0
    clipped_feature_count: int = 0
    removed_feature_count: int = 0
    output_geometry_type: str = "polygon"
    crs: dict[str, Any] | None = None
    crs_warning: str | None = None
    header_ok: bool = False


class StatsData(BaseModel):
    feature_count: int = 0
    geometry_type: str = ""
    total_area: float | None = None
    total_length: float | None = None
    per_feature: list[dict[str, Any]] = Field(default_factory=list)
    fields: list[str] = Field(default_factory=list)
    field_definitions: list[FieldDefinition] = Field(default_factory=list)
    tolerance: float | None = None
    crs: dict[str, Any] | None = None
    crs_warning: str | None = None


class SpatialJoinData(BaseModel):
    output_path: str = ""
    predicate: str = "within"
    how: str = "inner"
    input_point_count: int = 0
    input_polygon_count: int = 0
    matched_count: int = 0
    unmatched_count: int = 0
    output_feature_count: int = 0
    attached_fields: dict[str, str] = Field(default_factory=dict)
    output_geometry_type: str = "point"
    crs: dict[str, Any] | None = None
    crs_warning: str | None = None
    header_ok: bool = False


class MpjExtent(BaseModel):
    xmin: float = 0.0
    ymin: float = 0.0
    xmax: float = 0.0
    ymax: float = 0.0


class MpjEngine(BaseModel):
    version: str = ""
    title: str | None = None
    extent: MpjExtent | None = None
    declared_layer_count: int = 0
    mpj_path: str = ""
    mpj_dir: str = ""


class MpjLayer(BaseModel):
    path: str = ""
    type: str = "unknown"
    status: str = "missing"
    editable: bool = False
    description: str = ""
    resolved_path: str | None = None
    resolved_via: str | None = None
    absolute_path_fragment: str | None = None
    record_index: int = 0


class ParseMpjData(BaseModel):
    engine: MpjEngine = Field(default_factory=MpjEngine)
    layers: list[MpjLayer] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)


class ContourAssignSeriesItem(BaseModel):
    ent_id: int = 0
    elevation: float = 0.0


class ContourAssignData(BaseModel):
    output_path: str = ""
    elevation_field: str = ""
    total: int = 0
    updated: int = 0
    nonnull_before: float = 0.0
    nonnull_after: float = 0.0
    start_elevation: float | None = None
    interval: float | None = None
    reference_line_used: bool = False
    interpolated_count: int = 0
    dry_run: bool = False
    series: list[ContourAssignSeriesItem] = Field(default_factory=list)
    backup_path: str | None = None


class ProfilePoint(BaseModel):
    distance: float = 0.0
    elevation: float = 0.0


class SampleProfileData(BaseModel):
    output_path: str = ""
    elevation_field: str = ""
    method: str = "pchip"
    contour_count: int = 0
    cross_count: int = 0
    sample_count: int = 0
    profile_length: float = 0.0
    elevation_min: float | None = None
    elevation_max: float | None = None
    strictly_increasing: bool = False
    backup_path: str | None = None
    profile: list[ProfilePoint] = Field(default_factory=list)


class ChartData(BaseModel):
    output_path: str = ""
    layer_count: int = 0
    image_size: list[int] = Field(default_factory=list)
    scale: str = "proportional"
    legend_source: str = "hardcoded"
    warnings: list[str] = Field(default_factory=list)
    backup_path: str | None = None


class AttributeJoinData(BaseModel):
    output_path: str = ""
    layer_path: str = ""
    table_path: str = ""
    layer_key: str = ""
    table_key: str = ""
    total: int = 0
    matched: int = 0
    unmatched: int = 0
    added_fields: list[str] = Field(default_factory=list)
    renamed: dict[str, str] = Field(default_factory=dict)
    table_rows: int = 0


class ExcelConvertData(BaseModel):
    direction: str = ""
    source_path: str = ""
    output_path: str = ""
    sheet: int | str = 0
    fields: int = 0
    rows: int = 0
    backup_path: str | None = None


class ClipLayerResult(BaseModel):
    name: str = ""
    type: str = "unknown"
    status: str = "skipped"
    output_path: str | None = None
    feature_count: int = 0
    error: str | None = None


class ProjectClipData(BaseModel):
    mpj_path: str = ""
    output_dir: str = ""
    clip_area: float = 0.0
    total: int = 0
    succeeded: int = 0
    failed: int = 0
    skipped: int = 0
    empty: int = 0
    layers: list[ClipLayerResult] = Field(default_factory=list)


class ProfileRenderData(BaseModel):
    output_path: str = ""
    format: str = "png"
    point_count: int = 0
    distance_range: list[float] = Field(default_factory=list)
    elevation_range: list[float] = Field(default_factory=list)
    vertical_exaggeration: float = 1.0
    title: str = ""
    image_size: list[int] = Field(default_factory=list)
    backup_path: str | None = None


class ReportData(BaseModel):
    output_path: str = ""
    format: str = "docx"
    section_count: int = 0
    image_count: int = 0
    table_count: int = 0
    file_size: int = 0
    template_used: bool = False
    warnings: list[str] = Field(default_factory=list)


class MapdbLayerClass(BaseModel):
    name: str = ""
    index: int = 0
    offset: int = 0
    inferred_extra: bool = True


class MapdbSection(BaseModel):
    index: int = 0
    start: int = 0
    len: int = 0


class MapdbFileRow(BaseModel):
    index: int = 0
    filename: str = ""
    metadata_hex: str = ""
    metadata_inferred: bool = True


class MapdbSheetSpan(BaseModel):
    index: int = 0
    offset: int = 0
    head_ascii: str = ""
    inferred: bool = True
    anomaly: str | None = None


class MapdbHeaderInfo(BaseModel):
    header_const: dict = Field(default_factory=dict)


class MapdbInspectData(BaseModel):
    dbs_path: str = ""
    size: int = 0
    sha256: str = ""
    magic_hex: str = ""
    header: MapdbHeaderInfo = Field(default_factory=MapdbHeaderInfo)
    data_root: dict | None = None
    layer_classes: list[MapdbLayerClass] = Field(default_factory=list)
    embedded_block: dict = Field(default_factory=dict)
    sections: list[MapdbSection] = Field(default_factory=list)
    file_rows: list[MapdbFileRow] = Field(default_factory=list)
    sheet_spans: list[MapdbSheetSpan] = Field(default_factory=list)
    inferred: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class EdgeMatchPair(BaseModel):
    layer_a: int = 0
    ent_id_a: int = 0
    vertex_a: int = 0
    layer_b: int = 0
    ent_id_b: int = 0
    vertex_b: int = 0
    distance: float = 0.0


class EdgeMatchData(BaseModel):
    mode: str = "detect"
    tolerance: float = 0.0
    layer_count: int = 0
    vertex_count: int = 0
    matched: int = 0
    unmatched: int = 0
    attribute_mismatch: int = 0
    tie_count: int = 0
    max_residual: float = 0.0
    key_field: str | None = None
    layers: list[str] = Field(default_factory=list)
    pairs: list[EdgeMatchPair] = Field(default_factory=list)
    output_dir: str | None = None
    warnings: list[str] = Field(default_factory=list)


class LayoutExportData(BaseModel):
    output_path: str = ""
    format: str = "png"
    dpi: int = 150
    page_mm: list[float] = Field(default_factory=list)
    element_count: int = 0
    feature_count: int = 0
    warnings: list[str] = Field(default_factory=list)
    image_size: list[int] = Field(default_factory=list)
    backup_path: str | None = None


class RasterLayerStats(BaseModel):
    name: str = ""
    output_type: str = "line"
    output_path: str = ""
    mask_pixels: int = 0
    features: int = 0
    total_length: float | None = None
    total_area: float | None = None
    dropped_small: int = 0
    linked_segments: int = 0
    preset: str | None = None
    gap_used: float = 0.0
    warnings: list[str] = Field(default_factory=list)
    region_features: int = 0
    region_area: float = 0.0
    drop_text: bool = False
    dropped_text: int = 0


class RasterVectorizeData(BaseModel):
    image_path: str = ""
    image_size: list[int] = Field(default_factory=list)
    scale_factor: float = 1.0
    output_dir: str = ""
    pixel_to_map_applied: bool = False
    gap_tolerance: float = 0.0
    layers: list[RasterLayerStats] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
