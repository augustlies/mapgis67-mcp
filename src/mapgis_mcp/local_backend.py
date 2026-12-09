from __future__ import annotations

import ast
import asyncio
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
import ctypes
import datetime as dt
import hashlib
import math
import os
import re
import shutil
import threading
import time
import sys
import uuid
from pathlib import Path
from typing import Any

import pandas as pd
from pymapgis import Reader, write as pymapgis_write
from shapely import affinity
from shapely.geometry import box, mapping

from .active_records import active_mask
from .errors import MapGISError
from .native_writer import append_features, delete_features, update_native_attributes
from .topology import build_regions, build_regions_preview, check_topology


_EXPORT_DRIVERS: dict[str, tuple[str, str]] = {
    "gpkg": ("GPKG", ".gpkg"),
    "geojson": ("GeoJSON", ".geojson"),
    "shp": ("ESRI Shapefile", ".shp"),
}

_SUFFIX_TO_FORMAT: dict[str, str] = {
    ".gpkg": "gpkg",
    ".geojson": "geojson",
    ".shp": "shp",
}

# Native MapGIS suffixes are not geopandas drivers: ``pymapgis.write`` selects
# its encoder from the suffix, so they are kept in a separate mapping.
_NATIVE_SUFFIXES: dict[str, str] = {".wt": "point", ".wl": "line", ".wp": "region"}
_NATIVE_HEADER_SIGNATURES: dict[str, bytes] = {
    ".wt": b"\x60D22",
    ".wl": b"\x60D21",
    ".wp": b"\x60D23",
}
_NATIVE_HEADER_KIND_CODES: dict[str, int] = {".wt": 1, ".wl": 0, ".wp": 2}
_NATIVE_WRITE_TYPES: dict[str, str] = {".wt": "POINT", ".wl": "LINE", ".wp": "POLYGON"}

_LAYER_CACHE_MAX = 8
_LAYER_CACHE: OrderedDict[tuple[str, int, int, str], tuple[str, list[tuple[str, str, int | None]], list[float] | None, Any]] = OrderedDict()
_LAYER_CACHE_LOCK = threading.Lock()

_JOB_LOCK = threading.Lock()
_JOB_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mapgis-job")
_LOCAL_JOBS: OrderedDict[str, dict[str, Any]] = OrderedDict()
_LOCAL_JOBS_MAX = 256


def _process_session_id() -> int | None:
    if sys.platform != "win32":
        return None
    try:
        sid = ctypes.c_uint32(0)
        ok = ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid))
        return int(sid.value) if ok else None
    except (AttributeError, OSError):
        return None


def _normalize_value(value: Any) -> Any:
    if value is None or value is pd.NA:
        return None
    if isinstance(value, (dt.date, dt.datetime, dt.time)):
        return value.isoformat()
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, dict):
        return {str(key): _normalize_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize_value(item) for item in value]
    return value


def _bounds_list(gdf: Any) -> list[float] | None:
    if len(gdf) == 0:
        return None
    bounds = gdf.total_bounds
    values = [float(v) for v in bounds]
    if any(math.isnan(v) for v in values):
        return None
    return values


def _file_cache_key(path: Path) -> tuple[str, int, int, str] | None:
    try:
        resolved = path.resolve()
        st = resolved.stat()
        with resolved.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        return (os.path.normcase(str(resolved)), int(st.st_size), int(st.st_mtime_ns), digest)
    except OSError:
        return None


def _crs_summary(crs: Any) -> dict[str, Any] | None:
    if crs is None:
        return None
    epsg = None
    try:
        epsg = crs.to_epsg()
    except Exception:
        epsg = None
    return {
        "summary": str(crs),
        "epsg": epsg,
        "wkt": crs.to_wkt(),
    }


def _resolve_crs_param(spec: dict[str, Any], label: str) -> Any:
    if not isinstance(spec, dict) or not spec:
        raise MapGISError("ERR_INVALID_ARGUMENT", f"{label} must be a non-empty CRS parameter mapping")
    if "epsg" in spec and spec["epsg"] is not None:
        raw_epsg = spec["epsg"]
        if isinstance(raw_epsg, int):
            return f"EPSG:{raw_epsg}"
        if isinstance(raw_epsg, str) and raw_epsg.strip():
            text = raw_epsg.strip()
            return text if text.upper().startswith("EPSG:") else f"EPSG:{text}"
    for key in ("wkt", "proj4", "crs"):
        val = spec.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    raise MapGISError(
        "ERR_INVALID_ARGUMENT",
        f"{label} must specify one of 'epsg', 'wkt', 'proj4', or 'crs'",
        "Provide e.g. {'epsg': 4326} or a WKT/PROJ4 string.",
    )


def _open_layer(path_str: str) -> tuple[str, list[tuple[str, str, int | None]], list[float] | None, Any]:
    path = Path(path_str)
    cache_key = _file_cache_key(path)
    if cache_key is not None:
        with _LAYER_CACHE_LOCK:
            cached = _LAYER_CACHE.get(cache_key)
            if cached is not None:
                _LAYER_CACHE.move_to_end(cache_key)
                c_shape, c_fields, c_bbox, c_gdf = cached
                copied = c_gdf.copy()
                copied.attrs = dict(c_gdf.attrs)
                return c_shape, list(c_fields), (list(c_bbox) if c_bbox is not None else None), copied
    try:
        with Reader(path) as reader:
            gdf = reader.geodataframe.copy()
            mask, evidence = active_mask(path)
            shape_type = str(reader.shapeType or "").lower()
            if mask is not None:
                if len(mask) != len(gdf):
                    raise MapGISError(
                        "ERR_INCONSISTENT_ACTIVE_FLAGS",
                        f"{path.name}: active mask has {len(mask)} records but pymapgis read {len(gdf)} features",
                    )
                slots = [slot for slot, keep in enumerate(mask, start=1) if keep]
                if not all(mask):
                    gdf = gdf[mask].reset_index(drop=True)
            elif shape_type == "polygon" and len(reader._polygon_active_ids) == len(gdf):
                slots = [int(pid) for pid in reader._polygon_active_ids]
            else:
                slots = list(range(1, len(gdf) + 1))
            gdf.attrs["active_records"] = evidence
            gdf.attrs["mapgis_record_slots"] = slots
            fields = [
                (str(item[0]), str(item[1]), int(item[2]) if len(item) > 2 and item[2] is not None else None)
                for item in (reader.fields or ())
            ]
            bbox = [float(v) for v in reader.bbox] if reader.bbox is not None else _bounds_list(gdf)
            if bbox is not None and any(math.isnan(v) for v in bbox):
                bbox = None
            if cache_key is not None:
                with _LAYER_CACHE_LOCK:
                    cached_gdf = gdf.copy()
                    cached_gdf.attrs = dict(gdf.attrs)
                    _LAYER_CACHE[cache_key] = (
                        shape_type,
                        list(fields),
                        list(bbox) if bbox is not None else None,
                        cached_gdf,
                    )
                    _LAYER_CACHE.move_to_end(cache_key)
                    while len(_LAYER_CACHE) > _LAYER_CACHE_MAX:
                        _LAYER_CACHE.popitem(last=False)
            return shape_type, fields, bbox, gdf
    except MapGISError:
        raise
    except Exception as exc:
        raise MapGISError(
            "ERR_INVALID_ARGUMENT",
            f"Failed to read MapGIS layer '{path.name}': {exc}",
            "Verify the file is a readable MapGIS 6.x .wt, .wl, or .wp layer.",
        ) from None


def _safe_where_mask(df: pd.DataFrame, expr: str) -> pd.Series:
    if not isinstance(expr, str) or not expr.strip():
        raise MapGISError("ERR_INVALID_ARGUMENT", "where expression must be a non-empty string")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise MapGISError("ERR_INVALID_ARGUMENT", f"Invalid where expression syntax: {exc.msg}") from None

    columns = {str(col) for col in df.columns if col != df.geometry.name}

    def _to_bool_series(val: Any) -> pd.Series:
        if isinstance(val, pd.Series):
            return val.fillna(False).astype(bool)
        if isinstance(val, bool):
            return pd.Series(val, index=df.index, dtype=bool)
        raise MapGISError("ERR_INVALID_ARGUMENT", "where sub-expression must evaluate to a boolean condition")

    def _eval_node(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return _eval_node(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (str, int, float, bool)) or node.value is None:
                return node.value
            raise MapGISError("ERR_INVALID_ARGUMENT", f"Unsupported constant in where: {type(node.value).__name__}")
        if isinstance(node, (ast.List, ast.Tuple)):
            items = [_eval_node(elt) for elt in node.elts]
            if any(isinstance(item, pd.Series) for item in items):
                raise MapGISError("ERR_INVALID_ARGUMENT", "Sequence literals in where may only contain constants")
            return tuple(items)
        if isinstance(node, ast.Name):
            if node.id not in columns:
                raise MapGISError(
                    "ERR_INVALID_ARGUMENT",
                    f"Unknown field '{node.id}' in where expression",
                    f"Available fields: {', '.join(sorted(columns)) or '(none)'}",
                )
            return df[node.id]
        if isinstance(node, ast.UnaryOp):
            operand = _eval_node(node.operand)
            if isinstance(node.op, ast.Not):
                return ~_to_bool_series(operand)
            if isinstance(node.op, ast.USub) and isinstance(operand, (int, float)) and not isinstance(operand, bool):
                return -operand
            if isinstance(node.op, ast.UAdd) and isinstance(operand, (int, float)) and not isinstance(operand, bool):
                return +operand
            raise MapGISError("ERR_INVALID_ARGUMENT", f"Unsupported unary operator in where: {type(node.op).__name__}")
        if isinstance(node, ast.BoolOp):
            if not node.values:
                raise MapGISError("ERR_INVALID_ARGUMENT", "Empty boolean expression in where")
            acc = _to_bool_series(_eval_node(node.values[0]))
            for sub in node.values[1:]:
                rhs = _to_bool_series(_eval_node(sub))
                if isinstance(node.op, ast.And):
                    acc = acc & rhs
                elif isinstance(node.op, ast.Or):
                    acc = acc | rhs
                else:
                    raise MapGISError("ERR_INVALID_ARGUMENT", "Unsupported boolean operator in where")
            return acc
        if isinstance(node, ast.Compare):
            left = _eval_node(node.left)
            acc = pd.Series(True, index=df.index, dtype=bool)
            cur = left
            for op, comp in zip(node.ops, node.comparators):
                right = _eval_node(comp)
                if isinstance(op, ast.Eq):
                    step = cur.isna() if right is None else (right.isna() if cur is None and isinstance(right, pd.Series) else cur == right)
                elif isinstance(op, ast.NotEq):
                    step = cur.notna() if right is None else (right.notna() if cur is None and isinstance(right, pd.Series) else cur != right)
                elif isinstance(op, ast.Lt):
                    step = cur < right
                elif isinstance(op, ast.LtE):
                    step = cur <= right
                elif isinstance(op, ast.Gt):
                    step = cur > right
                elif isinstance(op, ast.GtE):
                    step = cur >= right
                elif isinstance(op, ast.In):
                    if not isinstance(cur, pd.Series) or not isinstance(right, (tuple, list)):
                        raise MapGISError("ERR_INVALID_ARGUMENT", "'in' requires a field on the left and a constant list/tuple on the right")
                    step = cur.isin(right)
                elif isinstance(op, ast.NotIn):
                    if not isinstance(cur, pd.Series) or not isinstance(right, (tuple, list)):
                        raise MapGISError("ERR_INVALID_ARGUMENT", "'not in' requires a field on the left and a constant list/tuple on the right")
                    step = ~cur.isin(right)
                else:
                    raise MapGISError("ERR_INVALID_ARGUMENT", f"Unsupported comparison operator in where: {type(op).__name__}")
                acc = acc & _to_bool_series(step)
                cur = right
            return acc
        raise MapGISError(
            "ERR_INVALID_ARGUMENT",
            f"Disallowed expression construct in where: {type(node).__name__}",
            "Use field names, constants, comparisons (==, !=, <, <=, >, >=, in), and boolean operators (and, or, not).",
        )

    return _to_bool_series(_eval_node(tree))


def _safe_gpkg_layer_name(stem: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", stem).strip("_") or "layer"
    if cleaned[0].isdigit():
        cleaned = f"layer_{cleaned}"
    return cleaned


def _same_file(left: Path, right: Path) -> bool:
    return os.path.normcase(str(Path(left).resolve())) == os.path.normcase(str(Path(right).resolve()))


def _resolve_write_path(in_path: Path, params: dict[str, Any], *, overwrite: bool) -> Path:
    """Decide the write target, enforcing "save-as by default, never clobber".

    Rules (in order):
    1) ``params["output_path"]`` is given:
       - resolves to ``in_path`` -> only allowed with ``overwrite=True`` (the
         writer then backs the source up to ``.bak`` before publishing);
         otherwise ``ERR_INVALID_ARGUMENT``.
       - a distinct path that already exists -> only with ``overwrite=True``.
    2) no ``output_path``: write ``<stem>_out<suffix>`` next to the source,
       adding ``_out2``, ``_out3`` ... up to 100 attempts when taken.
    """
    in_path = Path(in_path)
    raw_output = params.get("output_path")
    if raw_output is None or str(raw_output).strip() == "":
        for attempt in range(1, 101):
            stem = f"{in_path.stem}_out" if attempt == 1 else f"{in_path.stem}_out{attempt}"
            candidate = in_path.with_name(f"{stem}{in_path.suffix}")
            if candidate.exists():
                continue
            if not candidate.parent.is_dir():
                raise MapGISError(
                    "ERR_INVALID_ARGUMENT",
                    f"output_path parent directory does not exist: {candidate.parent}",
                )
            return candidate
        raise MapGISError(
            "ERR_INVALID_ARGUMENT",
            f"cannot allocate a unique default output name next to {in_path.name} after 100 attempts",
            "Pass an explicit output_path instead.",
        )

    out_path = Path(str(raw_output))
    if not out_path.parent.is_dir():
        raise MapGISError(
            "ERR_INVALID_ARGUMENT",
            f"output_path parent directory does not exist: {out_path.parent}",
        )
    if _same_file(out_path, in_path):
        if not overwrite:
            raise MapGISError(
                "ERR_INVALID_ARGUMENT",
                "refusing to overwrite source layer in place; pass overwrite=True to backup and replace",
                "Pass a distinct output_path to keep the source intact.",
            )
        return out_path
    if out_path.exists() and not overwrite:
        raise MapGISError(
            "ERR_INVALID_ARGUMENT",
            f"output_path already exists and overwrite=False: {out_path}",
            "Pass overwrite=True to replace an existing output file.",
        )
    return out_path


def _atomic_export_gdf(gdf: Any, output_path: Path, fmt: str) -> None:
    if fmt not in _EXPORT_DRIVERS:
        raise MapGISError("ERR_INVALID_ARGUMENT", f"Unsupported export format: {fmt}")
    driver, default_ext = _EXPORT_DRIVERS[fmt]
    if fmt == "shp":
        tmp_dir = output_path.parent / f".{output_path.stem}.{uuid.uuid4().hex}.tmp_shp"
        tmp_dir.mkdir(parents=True, exist_ok=False)
        try:
            tmp_shp = tmp_dir / f"{output_path.stem}.shp"
            try:
                gdf.to_file(tmp_shp, driver=driver, index=False, encoding="utf-8")
            except MapGISError:
                raise
            except Exception as exc:
                raise MapGISError("ERR_INTERNAL", f"{driver} export failed: {exc}") from None
            if not tmp_shp.is_file() or tmp_shp.stat().st_size == 0:
                raise MapGISError("ERR_INTERNAL", "Shapefile export produced an empty output")
            for part in tmp_dir.iterdir():
                if part.is_file():
                    os.replace(part, output_path.parent / part.name)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        return

    tmp_file = output_path.parent / f".{output_path.name}.{uuid.uuid4().hex}.tmp{default_ext}"
    try:
        export_kwargs: dict[str, Any] = {"driver": driver, "index": False}
        if fmt == "gpkg":
            export_kwargs["layer"] = _safe_gpkg_layer_name(output_path.stem)
        try:
            gdf.to_file(tmp_file, **export_kwargs)
        except MapGISError:
            raise
        except Exception as exc:
            raise MapGISError("ERR_INTERNAL", f"{driver} export failed: {exc}") from None
        if not tmp_file.is_file() or tmp_file.stat().st_size == 0:
            raise MapGISError("ERR_INTERNAL", f"{driver} export produced an empty output")
        os.replace(tmp_file, output_path)
    finally:
        if tmp_file.exists():
            try:
                tmp_file.unlink()
            except OSError:
                pass


def _atomic_write_native(
    gdf: Any,
    output_path: Path,
    *,
    geometry_type: str | None = None,
    require_features: bool = True,
) -> dict[str, Any]:
    """Atomically write a GeoDataFrame to a native MapGIS ``.wt``/``.wl``/``.wp``.

    ``pymapgis.write`` cannot patch an existing file, so a full encode to a
    hidden same-directory temporary file is validated (non-empty, 16-byte
    native header, readable feature count) before ``os.replace`` publishes it.
    """
    output_path = Path(output_path)
    suffix = output_path.suffix.lower()
    if suffix not in _NATIVE_SUFFIXES:
        raise MapGISError(
            "ERR_INVALID_ARGUMENT",
            f"Unsupported native MapGIS suffix: {suffix or '(none)'}",
            "Use .wt (point), .wl (line), or .wp (region) for native output.",
        )
    if not output_path.parent.is_dir():
        raise MapGISError(
            "ERR_INVALID_ARGUMENT",
            f"output_path parent directory does not exist: {output_path.parent}",
        )

    tmp_path = output_path.parent / f".{output_path.name}.{uuid.uuid4().hex}.tmp{output_path.suffix}"
    try:
        try:
            pymapgis_write(
                gdf,
                tmp_path,
                make_valid=True,
                on_empty="error",
                geometry_type=(geometry_type or _NATIVE_WRITE_TYPES[suffix]),
                preserve_utm=True,
            )
        except MapGISError:
            raise
        except Exception as exc:
            raise MapGISError("ERR_INTERNAL", f"Native {suffix} write failed: {exc}") from None

        if not tmp_path.is_file() or tmp_path.stat().st_size == 0:
            raise MapGISError("ERR_INTERNAL", f"Native writer produced an empty {suffix} output")
        size = int(tmp_path.stat().st_size)

        with tmp_path.open("rb") as stream:
            header = stream.read(20)
        header_ok = (
            len(header) >= 20
            and header[:4] == b"WMAP"
            and header[4:8] == _NATIVE_HEADER_SIGNATURES[suffix]
            and int.from_bytes(header[8:12], "little") == _NATIVE_HEADER_KIND_CODES[suffix]
            and int.from_bytes(header[12:16], "little") == 657
            and int.from_bytes(header[16:20], "little") == 16
        )
        if not header_ok:
            raise MapGISError(
                "ERR_INTERNAL",
                f"Native writer produced an invalid {suffix} header: {header.hex()}",
            )

        with Reader(str(tmp_path)) as reader:
            feature_count = len(reader.geodataframe)
        if require_features and feature_count == 0:
            raise MapGISError("ERR_INTERNAL", f"Native writer produced a {suffix} layer with zero features")

        os.replace(tmp_path, output_path)
        return {
            "output_path": str(output_path),
            "size": size,
            "header_ok": True,
            "feature_count": feature_count,
        }
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _submit_local_job(fn: Any, *, output_path: str | None = None) -> str:
    job_id = f"job-{uuid.uuid4().hex[:12]}"
    record: dict[str, Any] = {
        "job_id": job_id,
        "started_monotonic": time.monotonic(),
        "output_path": output_path,
        "polls": 0,
        "future": None,
    }
    with _JOB_LOCK:
        future: Future[Any] = _JOB_EXECUTOR.submit(fn)
        record["future"] = future
        _LOCAL_JOBS[job_id] = record
        while len(_LOCAL_JOBS) > _LOCAL_JOBS_MAX:
            _LOCAL_JOBS.popitem(last=False)
    return job_id


def _dispatch_sync(method: str, params: dict[str, Any]) -> dict[str, Any]:
    if method == "mapgis.build_regions":
        from .region_engine import build_regions as engine_build

        result = engine_build(params["path"], params["out_path"],
                              engine=params.get("engine", "python"),
                              tolerance=params.get("tolerance", 0.2),
                              set_crs=params.get("set_crs", False),
                              nested_hole=params.get("nested_hole", "strict"))
        failed = result["status"] in {"failed", "unsupported", "needs_review"}
        response = dict(simulated=False, status="failed" if failed else "succeeded",
                        backend=result["engine_used"], data=result)
        if failed:
            code = result.get("error_code") or result.get("reason")
            known = {"ERR_DOGSERVER_NOT_RUNNING", "ERR_DOGSERVER_STATUS_UNKNOWN", "ERR_NATIVE_RUNTIME_UNAVAILABLE",
                     "ERR_NATIVE_WORKER", "ERR_NATIVE_TIMEOUT", "ERR_NATIVE_WORKER_EXIT", "ERR_OUTPUT_EXISTS",
                     "ERR_PRUNE_NEEDS_REVIEW", "ERR_LICENSE_UNCERTAIN"}
            response["error"] = dict(code=code if code in known else "ERR_REGION_BUILD",
                                     message=result.get("reason") or "Region build failed", hint="Check engine result details and readiness evidence.")
        return response

    if method == "mapgis.diagnose":
        sid = _process_session_id()
        workspace_root = os.environ.get("MAPGIS_MCP_WORKSPACES", "").split(os.pathsep)[0].strip()
        disk_target = workspace_root if workspace_root and Path(workspace_root).exists() else str(Path.cwd())
        free_bytes = shutil.disk_usage(disk_target).free
        return {
            "simulated": False,
            "status": "succeeded",
            "backend": "pymapgis",
            "worker_pid": os.getpid(),
            "session_id": sid,
            "data": {
                "bridge_rtt_ms": 0.0,
                "worker_pid": os.getpid(),
                "session_id": sid,
                "worker_session_valid": (sid > 0 if sid is not None else None),
                "licence_service": "not_required_for_local_readonly",
                "dongle_available": None,
                "staging_free_bytes": free_bytes,
            },
        }

    if method == "mapgis.inspect_layer":
        requested_backend = str(params.get("backend", "auto"))
        if requested_backend == "sdk":
            raise MapGISError(
                "ERR_INVALID_ARGUMENT",
                "Native MapGIS SDK backend is not enabled in local read-only mode.",
                "Use backend='auto' or 'python' for pymapgis read-only access.",
            )
        shape_type, fields, bbox, gdf = _open_layer(str(params["path"]))
        count = len(gdf)
        evidence = gdf.attrs.get("active_records") or {}
        physical_slots = int(evidence.get("physical_slot_count", count))
        soft_deleted = int(evidence.get("soft_deleted_count", max(0, physical_slots - count)))
        field_defs = [{"name": name, "type": ftype, "byte_length": blen} for name, ftype, blen in fields]
        return {
            "simulated": False,
            "status": "succeeded",
            "backend": "pymapgis",
            "data": {
                "file_type": shape_type,
                "logical_feature_count": count,
                "physical_slot_count": physical_slots,
                "soft_deleted_count": soft_deleted,
                "active_records": evidence,
                "bbox": bbox,
                "fields": field_defs,
                "crs": _crs_summary(gdf.crs),
                "backend": "pymapgis",
            },
        }

    if method == "mapgis.query_features":
        _, _, _, gdf = _open_layer(str(params["path"]))
        filtered = gdf
        bbox = params.get("bbox")
        if bbox is not None:
            if len(bbox) != 4:
                raise MapGISError("ERR_INVALID_ARGUMENT", "bbox must contain exactly 4 numbers [minx, miny, maxx, maxy]")
            bbox_geom = box(float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
            filtered = filtered[filtered.geometry.notna() & filtered.geometry.intersects(bbox_geom)]
        where = params.get("where")
        if where is not None:
            mask = _safe_where_mask(filtered, str(where))
            filtered = filtered[mask]

        total_matched = len(filtered)
        offset = int(params.get("offset", 0))
        limit = int(params.get("limit", 100))
        include_geometry = bool(params.get("include_geometry", False))
        page = filtered.iloc[offset : offset + limit]
        has_more = (offset + len(page)) < total_matched

        geom_col = filtered.geometry.name
        attr_cols = [str(col) for col in filtered.columns if col != geom_col]
        slots = gdf.attrs.get("mapgis_record_slots")
        features: list[dict[str, Any]] = []
        for idx, (row_label, row) in enumerate(page.iterrows(), start=offset + 1):
            attrs = {col: _normalize_value(row[col]) for col in attr_cols}
            if slots is not None and isinstance(row_label, int) and 0 <= row_label < len(slots):
                ent_id = int(slots[row_label])
            elif isinstance(row_label, int) and row_label >= 0:
                ent_id = row_label + 1
            else:
                ent_id = idx
            geom_payload: dict[str, Any] | None = None
            if include_geometry:
                geom = row[geom_col]
                if geom is not None and not geom.is_empty:
                    geom_payload = mapping(geom)
            features.append({"ent_id": ent_id, "attributes": attrs, "geometry": geom_payload})

        return {
            "simulated": False,
            "status": "succeeded",
            "backend": "pymapgis",
            "data": {
                "features": features,
                "total_matched": total_matched,
                "has_more": has_more,
                "offset": offset,
                "limit": limit,
            },
        }

    if method == "mapgis.get_crs":
        _, _, _, gdf = _open_layer(str(params["path"]))
        crs = gdf.crs
        if crs is None:
            return {
                "simulated": False,
                "status": "succeeded",
                "backend": "pymapgis",
                "data": {
                    "projection": None,
                    "epsg_hint": None,
                    "parameters": {"note": "pymapgis returned null CRS for this layer"},
                },
            }
        epsg = None
        try:
            epsg = crs.to_epsg()
        except Exception:
            epsg = None
        proj4 = None
        try:
            proj4 = crs.to_proj4()
        except Exception:
            proj4 = None
        return {
            "simulated": False,
            "status": "succeeded",
            "backend": "pymapgis",
            "data": {
                "projection": str(crs),
                "epsg_hint": epsg,
                "parameters": {"wkt": crs.to_wkt(), "proj4": proj4},
            },
        }

    if method == "mapgis.export_standard":
        in_path = Path(str(params["input_path"]))
        out_path = Path(str(params["output_path"]))
        _, _, _, gdf = _open_layer(str(in_path))
        scale_factor = params.get("scale_factor")
        if scale_factor is not None:
            sf = float(scale_factor)
            if sf <= 0:
                raise MapGISError("ERR_INVALID_ARGUMENT", "scale_factor must be positive")
            if sf != 1.0:
                gdf = gdf.copy()
                gdf.geometry = gdf.geometry.apply(
                    lambda g: affinity.scale(g, xfact=sf, yfact=sf, origin=(0.0, 0.0)) if g is not None else None
                )
        wkid = params.get("wkid")
        if wkid is not None and gdf.crs is None:
            gdf = gdf.set_crs(epsg=int(wkid))

        if out_path.suffix.lower() in _NATIVE_SUFFIXES:
            from .analysis import export_native_layer
            data = export_native_layer(gdf, out_path, input_path=in_path)
            return {
                "simulated": False,
                "status": "succeeded",
                "backend": "pymapgis_native",
                "data": {
                    "format": out_path.suffix.lower().lstrip("."),
                    "output_path": data["output_path"],
                    "feature_count": data["feature_count"],
                    "header_ok": data["header_ok"],
                    "size": data["size"],
                    "converted_from": data["source_geometry_type"],
                },
            }

        fmt = str(params.get("format") or _SUFFIX_TO_FORMAT.get(out_path.suffix.lower(), "")).lower()
        if not fmt:
            raise MapGISError(
                "ERR_INVALID_ARGUMENT",
                f"Unsupported export suffix: {out_path.suffix or '(none)'}",
                "Use .gpkg, .geojson, .shp, .wt, .wl, or .wp for output_path.",
            )
        _atomic_export_gdf(gdf, out_path, fmt)
        return {
            "simulated": False,
            "status": "succeeded",
            "backend": "pymapgis",
            "data": {
                "format": fmt,
                "output_path": str(out_path),
                "feature_count": len(gdf),
            },
        }

    if method == "mapgis.reproject_layer":
        in_path = Path(str(params["input_path"]))
        out_path = Path(str(params["output_path"]))
        suffix = out_path.suffix.lower()
        native_output = suffix in _NATIVE_SUFFIXES
        if not native_output and suffix not in _SUFFIX_TO_FORMAT:
            raise MapGISError(
                "ERR_INVALID_ARGUMENT",
                f"Unsupported reproject output suffix: {suffix or '(none)'}",
                "Use .gpkg, .geojson, .shp, .wt, .wl, or .wp for output_path.",
            )
        if os.path.normcase(str(out_path.resolve())) == os.path.normcase(str(in_path.resolve())):
            raise MapGISError(
                "ERR_INVALID_ARGUMENT",
                "output_path must differ from input_path",
                "Choose a new output path so the source layer is preserved.",
            )
        _, _, _, gdf = _open_layer(str(in_path))
        before_bbox = _bounds_list(gdf)
        source_override = params.get("source_crs_override")
        if source_override is not None:
            src_crs = _resolve_crs_param(source_override, "source_crs_override")
            gdf = gdf.set_crs(src_crs, allow_override=True)
        if gdf.crs is None:
            raise MapGISError(
                "ERR_INVALID_ARGUMENT",
                "Source layer has no CRS metadata; provide source_crs_override to reproject.",
                "Pass source_crs_override={'epsg': ...} or a layer with embedded CRS.",
            )
        target_crs = _resolve_crs_param(params.get("target_crs_params") or {}, "target_crs_params")
        try:
            reprojected = gdf.to_crs(target_crs)
        except Exception as exc:
            raise MapGISError("ERR_INVALID_ARGUMENT", f"Reprojection failed: {exc}") from None
        after_bbox = _bounds_list(reprojected)

        if native_output:
            from .analysis import export_native_layer
            data = export_native_layer(reprojected, out_path, input_path=in_path)
            return {
                "simulated": False,
                "status": "succeeded",
                "backend": "pymapgis_native",
                "data": {
                    "before_bbox": before_bbox,
                    "after_bbox": after_bbox,
                    "control_points": [],
                    "output_path": data["output_path"],
                    "output_format": suffix.lstrip("."),
                    "size": data["size"],
                    "header_ok": data["header_ok"],
                    "feature_count": data["feature_count"],
                },
            }

        _atomic_export_gdf(reprojected, out_path, _SUFFIX_TO_FORMAT[suffix])
        return {
            "simulated": False,
            "status": "succeeded",
            "backend": "pymapgis",
            "data": {
                "before_bbox": before_bbox,
                "after_bbox": after_bbox,
                "control_points": [],
                "output_path": str(out_path),
            },
        }

    if method == "mapgis.update_attributes":
        in_path = Path(str(params["path"]))
        dry_run = bool(params.get("dry_run", True))
        if dry_run:
            # Validation only: no file is written, so no target path is needed.
            out_path = Path(str(params.get("output_path") or in_path))
        else:
            out_path = _resolve_write_path(in_path, params, overwrite=bool(params.get("overwrite", False)))
        result_data = update_native_attributes(
            in_path,
            out_path,
            list(params.get("updates") or []),
            dry_run=dry_run,
        )
        return {
            "simulated": False,
            "status": "succeeded",
            "backend": "pymapgis_native",
            "data": result_data,
        }

    if method == "mapgis.append_features":
        in_path = Path(str(params["path"]))
        out_path = _resolve_write_path(in_path, params, overwrite=bool(params.get("overwrite", False)))
        result_data = append_features(
            in_path,
            out_path,
            list(params.get("features") or []),
            create_if_missing=bool(params.get("create_if_missing", False)),
        )
        return {
            "simulated": False,
            "status": "succeeded",
            "backend": "pymapgis_native",
            "data": result_data,
        }

    if method == "mapgis.delete_features":
        in_path = Path(str(params["path"]))
        out_path = _resolve_write_path(in_path, params, overwrite=bool(params.get("overwrite", False)))
        result_data = delete_features(
            in_path,
            out_path,
            list(params.get("ent_ids") or []),
            compact=bool(params.get("compact", True)),
        )
        return {
            "simulated": False,
            "status": "succeeded",
            "backend": "pymapgis_native",
            "data": result_data,
        }

    if method == "mapgis.import_layer":
        from .analysis import import_layer
        data = import_layer(
            params["input_path"],
            params["output_path"],
            overwrite=bool(params.get("overwrite", False)),
        )
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis_native", "data": data}

    if method == "mapgis.query_stats":
        from .analysis import field_statistics
        data = field_statistics(
            params["input_path"],
            fields=params.get("fields"),
            where=params.get("where"),
        )
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": data}

    if method == "mapgis.clean_attributes":
        from .analysis import clean_attributes
        data = clean_attributes(
            params["input_path"],
            params["output_path"],
            params.get("rules") or {},
            overwrite=bool(params.get("overwrite", False)),
        )
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": data}

    if method == "mapgis.update_geometry":
        from .analysis import update_geometry
        data = update_geometry(
            params["input_path"],
            params["output_path"],
            params.get("updates") or [],
            overwrite=bool(params.get("overwrite", False)),
        )
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": data}

    if method == "mapgis.topology_check":
        rules = params.get("rules")
        tolerance = float(params.get("tolerance", 1e-6))
        if bool(params.get("async_mode", False)):
            from .topology import TOPOLOGY_RULES

            if rules is not None:
                unknown = set(rules) - set(TOPOLOGY_RULES)
                if unknown:
                    raise MapGISError("ERR_INVALID_ARGUMENT", f"Unknown topology rules: {sorted(unknown)}")
                if not rules:
                    raise MapGISError("ERR_INVALID_ARGUMENT", "rules must not be empty")
                checked_rules = [r for r in TOPOLOGY_RULES if r in rules]
            else:
                checked_rules = list(TOPOLOGY_RULES)
            if tolerance < 0 or not math.isfinite(tolerance):
                raise MapGISError("ERR_INVALID_ARGUMENT", "tolerance must be finite and non-negative")
            path_str = str(params["path"])
            job_id = _submit_local_job(lambda: check_topology(path_str, rules=rules, tolerance=tolerance))
            return {
                "simulated": False,
                "status": "pending",
                "backend": "pymapgis",
                "data": {
                    "errors": [],
                    "checked_rules": checked_rules,
                    "job_id": job_id,
                    "status": "pending",
                },
            }
        try:
            result = check_topology(str(params["path"]), rules=rules, tolerance=tolerance)
        except ValueError as exc:
            raise MapGISError("ERR_INVALID_ARGUMENT", str(exc)) from exc
        return {
            "simulated": False,
            "status": "succeeded",
            "backend": "pymapgis",
            "data": {
                "errors": [{"code": e.code, "ent_ids": e.ent_ids, "coordinate": e.coordinate} for e in result.errors],
                "checked_rules": result.checked_rules,
                "job_id": None,
                "status": "succeeded",
            },
        }

    if method == "mapgis.topology_build_regions":
        if not params.get("output_wp_path"):
            try:
                preview = build_regions_preview(str(params["input_wl_path"]), auto_clip=bool(params.get("auto_clip", True)), min_line_length=float(params.get("min_line_length", 0.0)))
            except ValueError as exc:
                raise MapGISError("ERR_INVALID_ARGUMENT", str(exc)) from exc
            return {
                "simulated": False,
                "status": "succeeded",
                "backend": "pymapgis",
                "data": {
                    "job_id": None,
                    "status": "preview_only",
                    "regions_created": preview.regions_created,
                    "unclosed_residuals": [{"code": e.code, "ent_ids": e.ent_ids, "coordinate": e.coordinate} for e in preview.unclosed_residuals],
                    "output_wp_path": None,
                },
            }
        if bool(params.get("async_mode", False)):
            in_wl = str(params["input_wl_path"])
            out_wp = str(params["output_wp_path"])
            tol = float(params.get("tolerance", 1e-6))
            auto_clip = bool(params.get("auto_clip", True))
            min_len = float(params.get("min_line_length", 0.0))
            attr_fields = params.get("attr_fields")
            overwrite_flag = bool(params.get("overwrite", False))
            if not math.isfinite(tol) or tol < 0:
                raise MapGISError("ERR_INVALID_ARGUMENT", "tolerance must be finite and non-negative")
            if not math.isfinite(min_len) or min_len < 0:
                raise MapGISError("ERR_INVALID_ARGUMENT", "min_line_length must be finite and non-negative")

            def _run_region_job() -> dict[str, Any]:
                res = build_regions(
                    in_wl,
                    out_wp,
                    tolerance=tol,
                    auto_clip=auto_clip,
                    min_line_length=min_len,
                    attr_fields=attr_fields,
                    overwrite=overwrite_flag,
                )
                if res.get("status") != "success":
                    raise MapGISError("ERR_REGION_BUILD", str(res.get("reason") or "Region build failed"))
                return res

            job_id = _submit_local_job(_run_region_job, output_path=out_wp)
            return {
                "simulated": False,
                "status": "pending",
                "backend": "pymapgis",
                "data": {
                    "job_id": job_id,
                    "status": "pending",
                    "regions_created": 0,
                    "unclosed_residuals": [],
                    "output_wp_path": out_wp,
                },
            }
        try:
            result = build_regions(
                str(params["input_wl_path"]),
                str(params["output_wp_path"]),
                tolerance=float(params.get("tolerance", 1e-6)),
                auto_clip=bool(params.get("auto_clip", True)),
                min_line_length=float(params.get("min_line_length", 0.0)),
                attr_fields=params.get("attr_fields"),
                overwrite=bool(params.get("overwrite", False)),
            )
        except ValueError as exc:
            raise MapGISError("ERR_INVALID_ARGUMENT", str(exc)) from exc
        return {
            "simulated": False,
            "status": "succeeded",
            "backend": "pymapgis",
            "data": {
                "job_id": None,
                "status": result["status"],
                "regions_created": result["region_count"],
                "unclosed_residuals": result["unclosed_residuals"],
                "output_wp_path": result["output_wp_path"],
                "output_size": result["output_size"],
                "header_ok": result["header_ok"],
                "attr_attached": result["attr_attached"],
                "reason": result["reason"],
            },
        }

    if method == "mapgis.get_job_status":
        job_id = str(params.get("job_id") or "")
        with _JOB_LOCK:
            record = _LOCAL_JOBS.get(job_id)
            if record is None:
                raise MapGISError("ERR_INVALID_ARGUMENT", f"Unknown job_id '{job_id}'", "Pass a job_id returned by an async topology tool.")
            record["polls"] += 1
            polls = int(record["polls"])
            elapsed_ms = int((time.monotonic() - float(record["started_monotonic"])) * 1000)
            future: Future[Any] = record["future"]
            output_path = record.get("output_path")
        if not future.done():
            return {
                "simulated": False,
                "status": "succeeded",
                "backend": "pymapgis",
                "data": {
                    "job_id": job_id,
                    "status": "running",
                    "progress": 50,
                    "elapsed_ms": elapsed_ms,
                    "output_path": output_path,
                    "polls": polls,
                },
            }
        try:
            job_result = future.result()
            if isinstance(job_result, dict) and job_result.get("output_wp_path"):
                output_path = str(job_result["output_wp_path"])
            return {
                "simulated": False,
                "status": "succeeded",
                "backend": "pymapgis",
                "data": {
                    "job_id": job_id,
                    "status": "succeeded",
                    "progress": 100,
                    "elapsed_ms": elapsed_ms,
                    "output_path": output_path,
                    "polls": polls,
                },
            }
        except MapGISError as exc:
            return {
                "simulated": False,
                "status": "failed",
                "backend": "pymapgis",
                "data": {
                    "job_id": job_id,
                    "status": "failed",
                    "progress": 100,
                    "elapsed_ms": elapsed_ms,
                    "output_path": output_path,
                    "polls": polls,
                },
                "error": {"code": exc.code, "message": exc.message, "hint": exc.hint},
            }
        except Exception as exc:
            return {
                "simulated": False,
                "status": "failed",
                "backend": "pymapgis",
                "data": {
                    "job_id": job_id,
                    "status": "failed",
                    "progress": 100,
                    "elapsed_ms": elapsed_ms,
                    "output_path": output_path,
                    "polls": polls,
                },
                "error": {"code": "ERR_INTERNAL", "message": str(exc), "hint": "Inspect the async topology input layer and parameters."},
            }

    if method == "mapgis.buffer":
        from .analysis import buffer_layer
        data = buffer_layer(
            params["input_path"],
            params["output_path"],
            params["distance"],
            cap_style=str(params.get("cap_style", "round")),
            join_style=str(params.get("join_style", "round")),
            resolution=int(params.get("resolution", 16)),
            dissolve=bool(params.get("dissolve", False)),
            target_crs_params=params.get("target_crs_params"),
            overwrite=bool(params.get("overwrite", False)),
        )
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": data}

    if method == "mapgis.overlay":
        from .analysis import overlay_layers
        data = overlay_layers(
            params["input_path_a"],
            params["input_path_b"],
            params["output_path"],
            str(params["operation"]),
            target_crs_params=params.get("target_crs_params"),
            overwrite=bool(params.get("overwrite", False)),
        )
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": data}

    if method == "mapgis.clip":
        from .analysis import clip_layer
        data = clip_layer(
            params["target_path"],
            params["clip_path"],
            params["output_path"],
            target_crs_params=params.get("target_crs_params"),
            overwrite=bool(params.get("overwrite", False)),
        )
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": data}

    if method == "mapgis.stats":
        from .analysis import layer_statistics
        data = layer_statistics(
            params["input_path"],
            fields=params.get("fields"),
            area=bool(params.get("area", True)),
            length=bool(params.get("length", True)),
            centroid=bool(params.get("centroid", True)),
            tolerance=params.get("tolerance"),
        )
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": data}

    if method == "mapgis.mapdb_inspect":
        from .mapdb_parser import inspect_dbs

        return {"simulated": False, "status": "succeeded", "backend": "mapdb",
                "data": inspect_dbs(params["dbs_path"])}

    if method == "mapgis.parse_mpj":
        from .mpj_parser import parse_mpj

        data = parse_mpj(
            params["mpj_path"],
            resolve_relative=bool(params.get("resolve_relative", True)),
            fallback_to_filename=bool(params.get("fallback_to_filename", True)),
        )
        return {"simulated": False, "status": "succeeded", "backend": "mpj_parser", "data": data}

    if method == "mapgis.contour_assign_elevation":
        from .analysis import contour_assign_elevation

        data = contour_assign_elevation(
            params["input_path"], params["output_path"],
            elevation_field=params.get("elevation_field", "auto"),
            start_elevation=params.get("start_elevation"),
            interval=params.get("interval"),
            reference_line=params.get("reference_line"),
            overwrite=bool(params.get("overwrite", False)),
            dry_run=bool(params.get("dry_run", False)),
        )
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": data}

    if method == "mapgis.sample_profile":
        from .analysis import sample_profile

        data = sample_profile(
            params["contour_path"], params["output_path"],
            profile_line=params["profile_line"],
            elevation_field=params.get("elevation_field", "auto"),
            method=params.get("method", "pchip"),
            sample_count=params.get("sample_count"),
            overwrite=bool(params.get("overwrite", False)),
        )
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": data}

    if method == "mapgis.spatial_join":
        from .analysis import spatial_join
        data = spatial_join(
            params["points_path"],
            params["polygons_path"],
            params["output_path"],
            predicate=str(params.get("predicate", "within")),
            how=str(params.get("how", "inner")),
            fields=params.get("fields"),
            target_crs_params=params.get("target_crs_params"),
            overwrite=bool(params.get("overwrite", False)),
        )
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": data}

    if method == "mapgis.attribute_join":
        from .analysis import attribute_join

        data = attribute_join(
            params["layer_path"], params["table_path"], params["layer_key"], params["table_key"],
            params["output_path"], fields=params.get("fields"),
            overwrite=bool(params.get("overwrite", False)),
        )
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": data}

    if method == "mapgis.excel_convert":
        from .analysis import excel_convert

        data = excel_convert(
            params["direction"], params["source_path"], params["output_path"],
            sheet=params.get("sheet", 0), overwrite=bool(params.get("overwrite", False)),
        )
        return {"simulated": False, "status": "succeeded", "backend": "openpyxl", "data": data}

    if method == "mapgis.project_clip":
        from .analysis import project_clip

        data = project_clip(params["mpj_path"], params["clip_geometry"], params["output_dir"],
                            overwrite=bool(params.get("overwrite", False)))
        return {"simulated": False, "status": "succeeded", "backend": "pymapgis", "data": data}

    if method == "mapgis.profile_render":
        from .analysis import profile_render

        data = profile_render(params["profile_data"], params["output_path"],
                              format=params.get("format", "png"),
                              title=params.get("title", ""),
                              vertical_exaggeration=float(params.get("vertical_exaggeration", 1.0)),
                              overwrite=bool(params.get("overwrite", False)))
        return {"simulated": False, "status": "succeeded", "backend": "matplotlib", "data": data}

    if method == "mapgis.generate_layer_chart":
        from .chart_generator import generate_layer_chart

        result = generate_layer_chart(**params)
        payload = {key: value for key, value in result.items() if key not in {"status", "error"}}
        if result.get("status") != "success":
            error = result.get("error") or {}
            return {
                "simulated": False, "status": "failed", "backend": "matplotlib",
                "data": payload,
                "error": {
                    "code": str(error.get("code") or "ERR_CHART_GENERATION"),
                    "message": str(error.get("message") or "Layer chart generation failed"),
                    "hint": "Check the thickness table, output directory, font availability, and overwrite flag.",
                },
            }
        return {"simulated": False, "status": "succeeded", "backend": "matplotlib", "data": payload}

    if method == "mapgis.edge_match":
        from .edge_match import edge_match

        data = edge_match(params["layer_paths"], float(params["tolerance"]),
                          params.get("output_path"),
                          key_field=params.get("key_field"), mode=params.get("mode", "detect"),
                          overwrite=bool(params.get("overwrite", False)))
        return {"simulated": False, "status": "succeeded", "backend": "shapely", "data": data}

    if method == "mapgis.raster_vectorize":
        from .raster_vectorize import raster_vectorize

        data = raster_vectorize(params["image_path"], params["layers"], params["output_dir"],
                                pixel_to_map=params.get("pixel_to_map"),
                                gap_tolerance=float(params.get("gap_tolerance", 0.0) or 0.0),
                                overwrite=bool(params.get("overwrite", False)),
                                max_dimension=params.get("max_dimension"))
        return {"simulated": False, "status": "succeeded", "backend": "numpy", "data": data}

    if method == "mapgis.layout_export":
        from .layout_export import layout_export

        data = layout_export(params["layout"], params["output_path"],
                             format=params.get("format", "png"), dpi=params.get("dpi", 150),
                             overwrite=bool(params.get("overwrite", False)))
        return {"simulated": False, "status": "succeeded", "backend": "matplotlib", "data": data}

    if method == "mapgis.generate_report":
        from .report_generator import generate_report

        result = generate_report(**params)
        payload = {key: value for key, value in result.items() if key not in {"status", "error"}}
        if result.get("status") != "success":
            error = result.get("error") or {}
            return {
                "simulated": False, "status": "failed", "backend": "python-docx",
                "data": payload,
                "error": {
                    "code": str(error.get("code") or "ERR_REPORT_GENERATION"),
                    "message": str(error.get("message") or "Report generation failed"),
                    "hint": "Check the section list, template path, output suffix, and overwrite flag.",
                },
            }
        return {"simulated": False, "status": "succeeded", "backend": "python-docx", "data": payload}

    raise MapGISError("ERR_INVALID_ARGUMENT", f"Unknown method '{method}'")


async def call_local(method: str, params: dict[str, Any], artifacts: list[Path] | None = None) -> dict[str, Any]:
    del artifacts
    return await asyncio.to_thread(_dispatch_sync, method, params)
