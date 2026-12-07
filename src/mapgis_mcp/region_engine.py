"""Optional native region engine; default delegates to the unchanged v1 writer."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import struct
import sys
import tempfile
import uuid
from typing import Literal


def _result(target, **values):
    result = dict(engine_used="native", region_count=0, pruned_ids=[], status="failed",
                  wp_path=None, bytes=0, sha256=None, target=str(target), needs_review=False)
    result.update(values)
    return result


def _metadata(path):
    path = Path(path)
    return dict(wp_path=str(path.resolve()), bytes=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def _python_build(source, target, tolerance, options):
    from .topology import build_regions as python_build

    kwargs = dict(options)
    if tolerance is not None:
        kwargs["tolerance"] = tolerance
    result = python_build(source, target, **kwargs)
    result.update(engine_used="python", pruned_ids=[], wp_path=None, bytes=0, sha256=None,
                  nested_hole="strict", needs_review=False)
    if result["status"] == "success":
        result.update(_metadata(result["output_wp_path"]))
    return result


def _verify_native(path, expected_count, before_crs=None):
    from pymapgis import Reader
    import numpy as np
    import shapely

    with Reader(str(path), make_valid=False) as reader:
        geometries = list(reader.geom)
    if len(geometries) != expected_count or not geometries or not all(item.is_valid for item in geometries):
        raise ValueError("ERR_NATIVE_READBACK")
    if before_crs is not None:
        header = Path(path).read_bytes()[:260]
        if (header[109:111] != bytes((0, 2))
                or struct.unpack_from("<d", header, 143)[0] != 1000.0
                or struct.unpack_from("<d", header, 151)[0] != 0.0):
            raise ValueError("ERR_CRS_READBACK")
        with Reader(str(before_crs), make_valid=False) as reader:
            previous = list(reader.geom)
        if len(previous) != len(geometries):
            raise ValueError("ERR_CRS_GEOMETRY_CHANGED")
        maximum_error = 0.0
        coordinate_count = 0
        for old, new in zip(previous, geometries):
            old_xy, new_xy = shapely.get_coordinates(old), shapely.get_coordinates(new)
            if (old_xy.shape != new_xy.shape
                    or not np.all(np.abs(old_xy - new_xy) <= 1e-9 * np.maximum(1, np.abs(old_xy)))
                    or not old.equals_exact(new, 0.0) or old.area != new.area):
                raise ValueError("ERR_CRS_GEOMETRY_CHANGED")
            maximum_error = max(maximum_error, float(np.max(np.abs(old_xy - new_xy))))
            coordinate_count += len(old_xy)
        return dict(coordinate_count=coordinate_count, maximum_vertex_error=maximum_error,
                    geometry_unchanged=True, net_area_unchanged=True,
                    relative_tolerance=1e-9, coordinate_multiplier=1.0)
    return None


def _native_build(source, target, *, workdir, tolerance, set_crs, overwrite, nested_hole="strict"):
    from .native_preflight import check_readiness

    gate = check_readiness()
    license_details = dict(license_mode=gate.get("license_mode"), license_source=gate.get("license_source"))
    if not gate["allowed"]:
        return _result(target, **license_details, reason=gate["code"], error_code=gate["code"], preflight=gate)
    executable = Path(os.environ.get("MAPGIS_NATIVE_PYTHON", str(
        Path(os.environ.get("LOCALAPPDATA", "")) / "mapgis67-mcp/python-3.14.10-x86/python-mapgis-nonx.exe")))
    if not executable.is_file():
        return _result(target, **license_details, reason="ERR_NATIVE_RUNTIME_UNAVAILABLE", error_code="ERR_NATIVE_RUNTIME_UNAVAILABLE")
    source, target = Path(source).resolve(), Path(target).resolve()
    if source.suffix.lower() != ".wl" or target.suffix.lower() != ".wp":
        raise ValueError("native engine requires .wl input and .wp output")
    if not source.is_file() or not target.parent.is_dir():
        raise ValueError("input file and output directory must exist")
    if source == target or (source.parent == target.parent and source.stem.casefold() == target.stem.casefold()):
        raise ValueError("output must preserve the source file family")
    if target.exists() and not overwrite:
        return _result(target, **license_details, reason="ERR_OUTPUT_EXISTS", error_code="ERR_OUTPUT_EXISTS")
    if workdir is not None:
        workdir = Path(workdir).resolve()
        workdir.mkdir(parents=True, exist_ok=True)
    stage = target.with_name(f".{target.stem}.{uuid.uuid4().hex}.tmp.wp")
    environment = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
                       PYTHONDONTWRITEBYTECODE="1", MAPGIS_DOGSERVER_EXTERNAL="1")
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    before_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    try:
        with tempfile.TemporaryDirectory(prefix="native-regions-", dir=workdir) as directory:
            job = Path(directory)
            copied = job / "source.wl"
            shutil.copyfile(source, copied)
            request = dict(source=str(copied), stage=str(stage), snapshot=str(job / "before.wp"),
                           before_crs=str(job / "before-crs.wp"), tolerance=tolerance,
                           set_crs=set_crs, nested_hole=nested_hole, reader_python=sys.executable,
                           reader_paths=list(sys.path), report=str(job / "result.json"))
            request_path = job / "request.json"
            request_path.write_text(json.dumps(request), encoding="utf-8")
            command = [str(executable), "-B", "-m", "mapgis_mcp.native_region_worker", str(request_path)]
            completed = subprocess.run(command, cwd=job, env=environment, capture_output=True,
                                       timeout=360, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if not Path(request["report"]).exists():
                return _result(target, **license_details, reason="ERR_NATIVE_WORKER", error_code="ERR_NATIVE_WORKER",
                               worker_exit_code=completed.returncode,
                               stderr=completed.stderr.decode("utf-8", errors="replace"))
            result = json.loads(Path(request["report"]).read_text(encoding="utf-8"))
            result.update(nested_hole=nested_hole, needs_review=result["status"] == "needs_review")
            if result["needs_review"]:
                result.update(reason="ERR_PRUNE_NEEDS_REVIEW", error_code="ERR_PRUNE_NEEDS_REVIEW")
            result.update(worker_exit_code=completed.returncode, preflight=gate, **license_details)
            if result["status"] != "success":
                return dict(_result(target), **result)
            if completed.returncode:
                return _result(target, **license_details, reason="ERR_NATIVE_WORKER_EXIT", worker_exit_code=completed.returncode)
            result["crs_geometry_check"] = _verify_native(
                stage, result["region_count"], request["before_crs"] if set_crs else None)
            if hashlib.sha256(source.read_bytes()).hexdigest() != before_hash:
                raise ValueError("ERR_SOURCE_CHANGED")
            if target.exists() and not overwrite:
                return _result(target, **license_details, reason="ERR_OUTPUT_EXISTS", error_code="ERR_OUTPUT_EXISTS")
            os.replace(stage, target)
            result.update(_metadata(target), engine_used="native", source_sha256=before_hash)
            return result
    except subprocess.TimeoutExpired:
        return _result(target, **license_details, reason="ERR_NATIVE_TIMEOUT", error_code="ERR_NATIVE_TIMEOUT")
    except (OSError, ValueError) as error:
        return _result(target, **license_details, reason=str(error), error_code="ERR_NATIVE_VALIDATION")
    finally:
        stage.unlink(missing_ok=True)


def build_regions(source: str | Path, target: str | Path, *,
                  engine: Literal["python", "native", "auto"] = "python",
                  nested_hole: Literal["strict", "allow"] = "strict",
                  workdir: str | Path | None = None, tolerance: float | None = None,
                  set_crs: bool = False, **python_options) -> dict:
    """None preserves Python's 1e-6 tolerance; native defaults to 0.2.

    set_crs explicitly applies FRAM map parameters without reprojection.
    Python rejects allow; auto fallback records strict Python semantics.
    Review stops publication for both native and auto engines.
    """
    if engine not in {"python", "native", "auto"}:
        raise ValueError("engine must be python, native or auto")
    if nested_hole not in {"strict", "allow"}:
        raise ValueError("nested_hole must be strict or allow")
    if tolerance is not None and (not math.isfinite(tolerance) or tolerance < 0):
        raise ValueError("tolerance must be finite and non-negative")
    if type(set_crs) is not bool:
        raise ValueError("set_crs must be a boolean")
    if engine == "python":
        if nested_hole != "strict":
            raise ValueError("nested_hole=allow requires native or auto engine")
        if set_crs:
            raise ValueError("set_crs requires native or auto engine")
        return _python_build(source, target, tolerance, python_options)
    unsupported = set(python_options) - {"overwrite"}
    if unsupported:
        raise ValueError("native engine does not support: " + ", ".join(sorted(unsupported)))
    result = _native_build(source, target, workdir=workdir,
                           tolerance=0.2 if tolerance is None else tolerance,
                           set_crs=set_crs, overwrite=python_options.get("overwrite", False),
                           nested_hole=nested_hole)
    result.setdefault("nested_hole", nested_hole)
    unavailable = result.get("error_code") in {
        "ERR_DOGSERVER_NOT_RUNNING", "ERR_DOGSERVER_STATUS_UNKNOWN", "ERR_NATIVE_RUNTIME_UNAVAILABLE",
    }
    if engine == "auto" and unavailable:
        fallback = _python_build(source, target, tolerance, python_options)
        fallback.update(nested_hole="strict", needs_review=False,
                        fallback_reason=result.get("reason") or "ERR_PRUNE_NEEDS_REVIEW",
                        native_attempt=result)
        if set_crs:
            fallback["crs_applied"] = False
        return fallback
    return result
