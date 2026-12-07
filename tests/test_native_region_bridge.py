import pytest

from mapgis_mcp import p1_region_build, region_engine


@pytest.mark.parametrize("engine_result", [
    {"status": "success", "region_count": 3},
    {"status": "failed", "error_code": "ERR_DOGSERVER_NOT_RUNNING"},
    {"status": "failed", "error_code": "ERR_DOGSERVER_STATUS_UNKNOWN"},
    {"status": "needs_review", "review_ids": [2, 3]},
])
@pytest.mark.parametrize("existing", [False, True])
def test_native_bridge_preserves_contract(monkeypatch, tmp_path, engine_result, existing):
    source, target = tmp_path / "source.wl", tmp_path / "target.wp"
    source.write_bytes(b"source")
    if existing:
        target.write_bytes(b"original")
    calls = []

    def build(source_path, target_path, **options):
        calls.append((source_path, target_path, options))
        if engine_result["status"] == "success":
            target_path.write_bytes(b"published")
        return engine_result

    monkeypatch.setattr(region_engine, "build_regions", build)
    result = p1_region_build.build_regions_native(source, target, workdir=tmp_path)
    assert calls == [(source, target, {"engine": "native", "workdir": tmp_path})]
    assert result["status"] == engine_result["status"]
    assert result["reason"] == engine_result.get("error_code")
    assert result["source_sha256_before"] == result["source_sha256_after"]
    assert source.read_bytes() == b"source"
    assert result["target_exists"] == (existing or engine_result["status"] == "success")
    assert result["staging_residue"] == result["dialogs_detected"] == []
    if engine_result["status"] == "needs_review":
        assert result["review_ids"] == [2, 3]
    if engine_result["status"] != "success":
        assert target.read_bytes() == b"original" if existing else not target.exists()


def test_native_bridge_reports_staging_and_dialogs(monkeypatch, tmp_path):
    source = tmp_path / "source.wl"
    source.write_bytes(b"source")
    residue = tmp_path / ".unrelated.tmp.wp"
    residue.touch()
    monkeypatch.setattr(region_engine, "build_regions", lambda *args, **kwargs:
                        {"status": "failed", "reason": "worker failed", "dialogs_detected": ["dialog"]})
    try:
        result = p1_region_build.build_regions_native(source, tmp_path / "out.wp", workdir=tmp_path)
        assert result["reason"] == "worker failed"
        assert result["dialogs_detected"] == ["dialog"]
        assert result["staging_residue"] == [str(residue)]
    finally:
        residue.unlink()
