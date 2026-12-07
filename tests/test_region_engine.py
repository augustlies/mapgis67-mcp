from datetime import datetime, timezone
from pathlib import Path
import json
import shutil
import subprocess

import pytest

from mapgis_mcp import native_preflight, region_engine
from mapgis_mcp.prune_inner_regions import select_outermost


def status(pids):
    return dict(status="enumerated", process_name="DogServer67", enumeration_succeeded=True,
                process_seen=bool(pids), pids=pids)


def test_preflight_absence_and_unknown():
    assert native_preflight.dogserver_preflight(status([]))["code"] == "ERR_DOGSERVER_NOT_RUNNING"
    for observed in ({}, status([1]), dict(status([1]), process_seen=False)):
        assert native_preflight.dogserver_preflight(observed)["code"] == "ERR_DOGSERVER_STATUS_UNKNOWN"
    evidence = dict(verified=True, ready=True, source="operator TCP readiness probe",
                    checked_at=datetime.now(timezone.utc).isoformat())
    assert native_preflight.dogserver_preflight(status([1]), evidence)["allowed"]
    for source in ("process_query", "process_enumeration", ""):
        assert not native_preflight.dogserver_preflight(status([1]), dict(evidence, source=source))["allowed"]


def test_gate_blocks_before_worker_and_preserves_target(monkeypatch, tmp_path):
    monkeypatch.setattr(native_preflight, "check_readiness", lambda: dict(allowed=False, code="ERR_DOGSERVER_NOT_RUNNING"))
    monkeypatch.setattr(region_engine.subprocess, "run", lambda *args, **kwargs: pytest.fail("worker must not launch"))
    target = tmp_path / "existing.wp"
    target.write_bytes(b"original")
    result = region_engine.build_regions("missing.wl", target, engine="native")
    assert result["error_code"] == "ERR_DOGSERVER_NOT_RUNNING"
    assert target.read_bytes() == b"original"


@pytest.mark.parametrize("readiness_evidence", [False, True])
def test_python_default_is_v1_identical(tmp_path, monkeypatch, readiness_evidence):
    from mapgis_mcp.topology import build_regions as original
    import pymapgis.writer as writer

    monkeypatch.setattr(writer, "_filetime_now", lambda: 133000000000000000)
    if readiness_evidence:
        evidence = tmp_path / "readiness.json"
        evidence.write_text(json.dumps(dict(verified=True, ready=True, source="unit test only",
            checked_at=datetime.now(timezone.utc).isoformat())), encoding="utf-8")
        monkeypatch.setenv(native_preflight.READINESS_EVIDENCE_ENV, str(evidence))
    else:
        monkeypatch.delenv(native_preflight.READINESS_EVIDENCE_ENV, raising=False)

    source = tmp_path / "input.wl"
    shutil.copyfile(Path(__file__).parents[1] / "temp/p1_fixtures/minimal/rect3.WL", source)
    monkeypatch.setattr(native_preflight, "check_readiness", lambda: pytest.fail("Python must not probe service"))
    calls = []
    def recorded(*args, **kwargs):
        calls.append(kwargs)
        return original(*args, **kwargs)
    monkeypatch.setattr("mapgis_mcp.topology.build_regions", recorded)
    baseline = original(source, tmp_path / "baseline.wp")
    result = region_engine.build_regions(source, tmp_path / "engine.wp")
    assert baseline["status"] == result["status"] == "success"
    assert result["engine_used"] == "python"
    assert calls == [{}]
    assert (tmp_path / "baseline.wp").read_bytes() == (tmp_path / "engine.wp").read_bytes()
    from pymapgis import Reader
    with Reader(str(tmp_path / "baseline.wp")) as baseline_reader, Reader(str(tmp_path / "engine.wp")) as engine_reader:
        assert all(first.equals_exact(second, 0) for first, second in zip(baseline_reader.geom, engine_reader.geom))
        assert len(baseline_reader.geom) == len(engine_reader.geom) == 3


@pytest.mark.parametrize("blocked", ["absent", "unknown"])
def test_auto_fallback_keeps_reason_and_review(monkeypatch, tmp_path, blocked):
    native = region_engine._result(tmp_path / "out.wp")
    if blocked == "needs_review":
        native.update(status="needs_review", review_ids=[2], selection=dict(cases=[dict(contained_region_id=3)]))
    else:
        native["error_code"] = "ERR_DOGSERVER_NOT_RUNNING" if blocked == "absent" else "ERR_DOGSERVER_STATUS_UNKNOWN"
        native["reason"] = native["error_code"]
    monkeypatch.setattr(region_engine, "_native_build", lambda *args, **kwargs: native)
    source = tmp_path / "input.wl"
    shutil.copyfile(Path(__file__).parents[1] / "temp/p1_fixtures/minimal/rect3.WL", source)
    result = region_engine.build_regions(source, tmp_path / "out.wp", engine="auto")
    assert result["engine_used"] == "python"
    assert result["native_attempt"] == native
    assert result["fallback_reason"]


def test_auto_review_stops_without_python_fallback(monkeypatch, tmp_path):
    native = region_engine._result(tmp_path / "out.wp", status="needs_review", review_ids=[2])
    monkeypatch.setattr(region_engine, "_native_build", lambda *args, **kwargs: native)
    monkeypatch.setattr(region_engine, "_python_build", lambda *args, **kwargs: pytest.fail("review must stop"))
    result = region_engine.build_regions("input.wl", tmp_path / "out.wp", engine="auto")
    assert result["status"] == "needs_review"
    assert not (tmp_path / "out.wp").exists()


def test_guard_does_not_authorize_nested_hole_deletion():
    ring = lambda minimum, maximum: [(minimum, minimum), (maximum, minimum), (maximum, maximum), (minimum, maximum)]
    records = [dict(native_id=1, shells=[ring(0, 10)]),
               dict(native_id=2, shells=[ring(1, 9)], holes=[ring(2, 8)]),
               dict(native_id=3, shells=[ring(3, 7)])]
    result = select_outermost(records)
    assert result["status"] == "needs_review"
    assert result["actionable_delete_ids"] == []
    assert result["cases"]


def test_native_failure_does_not_fallback(monkeypatch):
    monkeypatch.setattr(region_engine, "_native_build", lambda *args, **kwargs:
                        region_engine._result("out.wp", error_code="ERR_NATIVE_WORKER"))
    monkeypatch.setattr(region_engine, "_python_build", lambda *args, **kwargs: pytest.fail("unexpected fallback"))
    assert region_engine.build_regions("input.wl", "out.wp", engine="auto")["status"] == "failed"


def test_needs_review_does_not_publish_or_leave_staging(monkeypatch, tmp_path):
    source, target, executable = (tmp_path / name for name in ("input.wl", "output.wp", "worker.exe"))
    source.write_bytes(b"source")
    target.write_bytes(b"preserved")
    executable.write_bytes(b"test executable placeholder")
    monkeypatch.setenv("MAPGIS_NATIVE_PYTHON", str(executable))
    monkeypatch.setattr(native_preflight, "check_readiness", lambda: dict(allowed=True))
    def worker(command, **kwargs):
        request = json.loads(Path(command[-1]).read_text(encoding="utf-8"))
        Path(request["stage"]).write_bytes(b"unpublished")
        Path(request["report"]).write_text(json.dumps(dict(status="needs_review", region_count=3,
            pruned_ids=[], review_ids=[1, 2, 3])), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)
    monkeypatch.setattr(region_engine.subprocess, "run", worker)
    result = region_engine.build_regions(source, target, engine="native", workdir=tmp_path, overwrite=True)
    assert result["status"] == "needs_review"
    assert result["pruned_ids"] == []
    assert result["review_ids"] == [1, 2, 3]
    assert target.read_bytes() == b"preserved"
    assert not list(tmp_path.glob(".*.tmp*"))
    assert not list(tmp_path.glob("native-regions-*"))


@pytest.mark.asyncio
async def test_new_tool_default_and_native_block_are_structured(monkeypatch, tmp_path):
    from mapgis_mcp.server import mapgis_build_regions

    monkeypatch.setenv("MAPGIS_BACKEND", "local")
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    monkeypatch.setattr(native_preflight, "check_readiness", lambda: dict(allowed=False, code="ERR_DOGSERVER_STATUS_UNKNOWN"))
    source = tmp_path / "input.wl"
    shutil.copyfile(Path(__file__).parents[1] / "temp/p1_fixtures/minimal/rect3.WL", source)
    result = await mapgis_build_regions(str(source), str(tmp_path / "python.wp"), tolerance=0.2)
    assert result.status == "succeeded"
    assert result.data.engine_used == "python"
    assert result.data.region_count == 3
    blocked = await mapgis_build_regions(str(source), str(tmp_path / "native.wp"), engine="native", tolerance=0.2)
    assert blocked.status == "failed"
    assert blocked.error.code == "ERR_DOGSERVER_STATUS_UNKNOWN"
    assert blocked.data.error_code == blocked.error.code
    assert not (tmp_path / "native.wp").exists()
