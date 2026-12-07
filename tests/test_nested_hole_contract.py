import json
from pathlib import Path
import subprocess

import pytest

from mapgis_mcp import native_preflight, native_region_worker, region_engine


@pytest.mark.parametrize("nested_hole", ["strict", "allow"])
@pytest.mark.parametrize("review", [False, True])
@pytest.mark.parametrize("existing", [False, True])
def test_worker_request_and_review(monkeypatch, tmp_path, nested_hole, review, existing):
    source, target, executable = (tmp_path / name for name in ("input.wl", "out.wp", "worker.exe"))
    source.write_bytes(b"source")
    executable.write_bytes(b"mock")
    if existing:
        target.write_bytes(b"original")
    monkeypatch.setenv("MAPGIS_NATIVE_PYTHON", str(executable))
    monkeypatch.setattr(native_preflight, "check_readiness", lambda: dict(allowed=True))
    monkeypatch.setattr(region_engine, "_verify_native", lambda *args: None)

    def worker(command, **kwargs):
        request = json.loads(Path(command[-1]).read_text(encoding="utf-8"))
        assert request["nested_hole"] == nested_hole
        planner = native_region_worker._planner_command(request)
        assert ("--allow-nested-hole" in planner) == (nested_hole == "allow")
        Path(request["stage"]).write_bytes(b"published")
        report = dict(status="needs_review" if review else "success", region_count=3,
                      pruned_ids=[], review_ids=[1, 2, 3] if review else [])
        Path(request["report"]).write_text(json.dumps(report), encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(region_engine.subprocess, "run", worker)
    result = region_engine.build_regions(source, target, engine="native", nested_hole=nested_hole,
                                         workdir=tmp_path, overwrite=True)
    assert result["nested_hole"] == nested_hole
    assert result["needs_review"] is review
    if review:
        assert result["status"] == "needs_review"
        assert result["error_code"] == result["reason"] == "ERR_PRUNE_NEEDS_REVIEW"
        assert result["review_ids"] == [1, 2, 3]
        assert target.read_bytes() == b"original" if existing else not target.exists()
    else:
        assert result["status"] == "success"
        assert target.read_bytes() == b"published"
    assert source.read_bytes() == b"source"
    assert not list(tmp_path.glob(".*.tmp*"))
    assert not list(tmp_path.glob("native-regions-*"))


@pytest.mark.parametrize("nested_hole", ["strict", "allow"])
@pytest.mark.parametrize("review", [False, True])
@pytest.mark.asyncio
async def test_mcp_nested_hole_result(monkeypatch, tmp_path, nested_hole, review):
    from mapgis_mcp.server import mapgis_build_regions

    monkeypatch.setenv("MAPGIS_BACKEND", "local")
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    source, target = tmp_path / "source.wl", tmp_path / "out.wp"
    source.write_bytes(b"source")
    target.write_bytes(b"original")

    def build(source_path, target_path, **options):
        assert options["nested_hole"] == nested_hole
        return dict(engine_used="native", nested_hole=nested_hole,
                    status="needs_review" if review else "success", needs_review=review,
                    error_code="ERR_PRUNE_NEEDS_REVIEW" if review else None,
                    reason="ERR_PRUNE_NEEDS_REVIEW" if review else None,
                    review_ids=[2, 3] if review else [])

    monkeypatch.setattr(region_engine, "build_regions", build)
    result = await mapgis_build_regions(str(source), str(target), engine="native", nested_hole=nested_hole)
    assert result.data.nested_hole == nested_hole
    assert result.data.needs_review is review
    if review:
        assert result.status == "failed"
        assert result.data.status == "needs_review"
        assert result.error.code == result.data.error_code == "ERR_PRUNE_NEEDS_REVIEW"
        assert result.data.review_ids == [2, 3]
    else:
        assert result.status == "succeeded"
        assert result.data.status == "success"
        assert result.error is None
        assert result.data.error_code is None
    assert target.read_bytes() == b"original"


def test_python_allow_rejected_before_writing(tmp_path):
    target = tmp_path / "out.wp"
    target.write_bytes(b"original")
    with pytest.raises(ValueError, match="requires native or auto"):
        region_engine.build_regions("missing.wl", target, nested_hole="allow")
    assert target.read_bytes() == b"original"


def test_invalid_nested_hole_rejected():
    with pytest.raises(ValueError, match="nested_hole must"):
        region_engine.build_regions("missing.wl", "missing.wp", nested_hole="invalid")


def test_planner_missing_parameter_is_strict():
    assert "--allow-nested-hole" not in native_region_worker._planner_command(
        dict(reader_python="python", snapshot="snapshot.wp"))
