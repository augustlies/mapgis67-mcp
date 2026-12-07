from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

ErrorCode = Literal[
    "ERR_AUTHENTICATION_FAILED", "ERR_PATH_OUT_OF_WORKSPACE", "ERR_PATH_SYMLINK",
    "ERR_PATH_PARENT_MISSING", "ERR_PATH_INVALID", "ERR_HASH_MISMATCH",
    "ERR_BRIDGE_TIMEOUT", "ERR_BRIDGE_UNAVAILABLE", "ERR_FRAME_TOO_LARGE",
    "ERR_BRIDGE_PROTOCOL", "ERR_WORKER_SESSION_INVALID", "ERR_SDK_DONGLE_NOT_FOUND",
    "ERR_MODAL_DIALOG_BLOCKED", "ERR_WORKER_CRASHED_DUMP_CAPTURED", "ERR_JOB_NOT_FOUND",
    "ERR_INVALID_ARGUMENT", "ERR_INTERNAL",
    "ERR_DOGSERVER_NOT_RUNNING", "ERR_DOGSERVER_STATUS_UNKNOWN", "ERR_NATIVE_RUNTIME_UNAVAILABLE",
    "ERR_NATIVE_WORKER", "ERR_NATIVE_TIMEOUT", "ERR_NATIVE_WORKER_EXIT", "ERR_OUTPUT_EXISTS",
    "ERR_REGION_BUILD", "ERR_PRUNE_NEEDS_REVIEW",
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
