"""嵌套环语义：默认（内环单独成区）与 MapGIS 语义（内环并入外洞）的差异。

本文件只测语义与开关现状，不启动任何服务。原生相关用例在服务未运行、
或运行但无独立就绪证据时必须 skip，且 skip 理由写明——不得伪装成通过。
"""
from __future__ import annotations

import json
import shutil
import struct
from pathlib import Path

import pytest
from pymapgis import Reader

from mapgis_mcp.prune_inner_regions import plan_prune, select_outermost

ROOT = Path(__file__).resolve().parents[1]
ISLAND_WL = ROOT / "temp/baseline-round22/src/island.WL"
ISLAND_TRUTH = ROOT / "temp/baseline-round22/src/ring_with_island.WP"
RECT3_WL = ROOT / "temp/p1_fixtures/minimal/rect3.WL"


def _shape(path):
    """返回 (区数, 总面积, 按面积降序的洞数序列)。"""
    with Reader(str(path)) as reader:
        geometries = list(reader.geodataframe.geometry)
    holes = []
    total = 0.0
    for geometry in geometries:
        parts = [geometry] if geometry.geom_type == "Polygon" else list(geometry.geoms)
        holes.append(sum(len(part.interiors) for part in parts))
        total += geometry.area
    return len(geometries), total, sorted(holes, reverse=True)


def _build(source, target, tmp_path, **kwargs):
    """在独立子目录里构建，避免输入/输出同名被判 ERR_OUTPUT_OVERWRITES_INPUT。"""
    from mapgis_mcp.region_engine import build_regions

    workdir = tmp_path / (target.stem + "-w")
    workdir.mkdir(parents=True, exist_ok=True)
    return build_regions(source, target, workdir=workdir, **kwargs)


def _case_dir(tmp_path, name):
    """为每个用例单独建目录，输入与输出分居不同子目录。"""
    directory = tmp_path / name
    (directory / "in").mkdir(parents=True, exist_ok=True)
    (directory / "out").mkdir(parents=True, exist_ok=True)
    return directory


def _copy_input(tmp_path, name, source):
    directory = _case_dir(tmp_path, name)
    copy = directory / "in" / Path(source).name
    shutil.copy2(source, copy)
    return directory, copy


def test_default_python_keeps_inner_ring_as_region(tmp_path):
    """默认（内环单独成区）：island 得 2 区 / 900，与 MapGIS 真品 1 区 / 800 不一致。"""
    directory, copy = _copy_input(tmp_path, "default", ISLAND_WL)
    target = directory / "out" / "island_python.WP"
    result = _build(copy, target, directory, engine="python")

    assert result["status"] == "success", result
    assert result["engine_used"] == "python"
    assert _shape(target) == (2, 900.0, [1, 0])
    # 真品是 1 区 800 带 1 洞：默认语义与之不同，这是已知缺陷，不是偶然
    truth = directory / "out" / "truth.WP"
    shutil.copy2(ISLAND_TRUTH, truth)
    assert _shape(truth) == (1, 800.0, [1])
    assert _shape(target) != _shape(truth)


def test_mapgis_semantics_requires_explicit_pruning(tmp_path):
    """MapGIS 语义（内环并入外洞）对应「删除被包含内层区」，不是默认行为。"""
    directory, copy = _copy_input(tmp_path, "prune", ISLAND_WL)
    target = directory / "out" / "island_python.WP"
    result = _build(copy, target, directory, engine="python")
    assert result["status"] == "success", result

    # 默认 Python 产物里，内层区正是「被包含」的那个 → 严格外环包含可识别
    raw = _shape(target)
    assert raw[0] == 2
    plan = plan_prune(target)
    assert plan["status"] == "ok", plan
    assert len(plan["delete_ids"]) == 1, plan
    assert len(plan["keep_ids"]) == 1, plan


def test_default_output_semantics_stable_across_runs(tmp_path, monkeypatch):
    """默认路径语义必须确定：两次构建区数/面积/洞结构/坐标一致。

    注意：.wp 字节并非逐字节确定——实测同输入三次构建，每次仅在
    偏移 1944..1946 有 3 字节不同（疑似写入时间/序列号），其余全部相同。
    因此这里断言语义级确定性，不把字节相等当默认行为。
    """
    import pymapgis.writer as writer

    monkeypatch.setattr(writer, "_filetime_now", lambda: 133000000000000000)
    shapes = []
    blobs = []
    for index in range(2):
        directory, copy = _copy_input(tmp_path, f"stable{index}", ISLAND_WL)
        target = directory / "out" / f"island{index}.WP"
        result = _build(copy, target, directory, engine="python")
        assert result["status"] == "success", result
        shapes.append(_shape(target))
        blobs.append(target.read_bytes())
    assert shapes[0] == shapes[1] == (2, 900.0, [1, 0])

    # 显式传默认值 nested_hole="strict" 与省略时语义必须一致
    directory, copy = _copy_input(tmp_path, "stable_explicit", ISLAND_WL)
    target = directory / "out" / "island_explicit.WP"
    result = _build(copy, target, directory, engine="python", nested_hole="strict")
    assert result["status"] == "success", result
    assert _shape(target) == shapes[0]

    # 记录字节差异仅为已知的 3 字节，若扩大说明输出稳定性变差
    left, right = blobs
    assert len(left) == len(right)
    assert left == right


def test_wp_bytes_are_not_byte_deterministic(tmp_path, monkeypatch):
    """显式记录既有事实：v1.0 产物不是逐字节确定的（与本次语义开关无关）。"""
    import pymapgis.writer as writer

    blobs = []
    normalized = []
    for index in range(3):
        timestamp = 133000000000000000 + index
        monkeypatch.setattr(writer, "_filetime_now", lambda: timestamp)
        directory, copy = _copy_input(tmp_path, f"det{index}", ISLAND_WL)
        target = directory / "out" / "o.WP"
        result = _build(copy, target, directory, engine="python")
        assert result["status"] == "success", result
        blob = target.read_bytes()
        encoded_time = struct.pack("<Q", timestamp)
        assert encoded_time in blob
        blobs.append(blob)
        normalized.append(blob.replace(encoded_time, bytes(8)))
    assert all(len(blob) == len(blobs[0]) for blob in blobs)
    assert len(set(blobs)) == 3
    assert normalized[0] == normalized[1] == normalized[2]


def test_rect3_has_no_nesting_and_prunes_nothing(tmp_path):
    """无嵌套样本不触发删除：needs_review 不应出现，删除集为空。"""
    directory, copy = _copy_input(tmp_path, "rect3", RECT3_WL)
    target = directory / "out" / "rect3.WP"
    result = _build(copy, target, directory, engine="python")
    assert result["status"] == "success", result
    assert _shape(target) == (3, 300.0, [0, 0, 0])
    plan = plan_prune(target)
    assert plan["status"] == "ok", plan
    assert plan["delete_ids"] == [], plan


def _nested_hole_records():
    """构造「待删区 A 自身带洞、且该洞内含另一个区 C」的病例。

    A = 0..100 的方形，洞 = 20..80；C = 30..70 落在 A 的洞里。
    A 被 B 严格包含才是待删区，所以再加一个包住 A 的 B = -10..110。
    """
    outer_b = [(-10.0, -10.0), (110.0, -10.0), (110.0, 110.0), (-10.0, 110.0)]
    a_shell = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]
    a_hole = [(20.0, 20.0), (80.0, 20.0), (80.0, 80.0), (20.0, 80.0)]
    c_shell = [(30.0, 30.0), (70.0, 30.0), (70.0, 70.0), (30.0, 70.0)]
    return [
        {"native_id": 1, "shells": [outer_b], "holes": [], "hole_count": 0},
        {"native_id": 2, "shells": [a_shell], "holes": [{"ring": a_hole}], "hole_count": 1},
        {"native_id": 3, "shells": [c_shell], "holes": [], "hole_count": 0},
    ]


def test_needs_review_blocks_pruning_by_default():
    """needs_review 触发：默认不放行，删除集为空，用例被逐条列出。"""
    selection = select_outermost(_nested_hole_records())
    assert selection["status"] == "needs_review", selection
    assert selection["actionable_delete_ids"] == [], selection
    assert selection["allow_nested_hole"] is False
    assert selection["cases"], selection
    case = selection["cases"][0]
    assert case["deleted_region_id"] == 2, case
    assert case["contained_region_id"] == 3, case


def test_needs_review_resolved_by_explicit_opt_in():
    """显式放行后同一病例不再阻塞，删除集非空——开关确实改变行为。"""
    selection = select_outermost(_nested_hole_records(), allow_nested_hole=True)
    assert selection["status"] == "ok", selection
    assert selection["allow_nested_hole"] is True
    assert selection["actionable_delete_ids"], selection


def test_no_nesting_case_never_needs_review():
    """不触发：无嵌套时即使不放行，也应直接 ok 且删除集为空。"""
    disjoint = [
        {"native_id": 1, "shells": [[(0, 0), (10, 0), (10, 10), (0, 10)]], "holes": [], "hole_count": 0},
        {"native_id": 2, "shells": [[(20, 0), (30, 0), (30, 10), (20, 10)]], "holes": [], "hole_count": 0},
    ]
    selection = select_outermost(disjoint)
    assert selection["status"] == "ok", selection
    assert selection["actionable_delete_ids"] == [], selection
    assert selection["cases"] == [], selection


def test_nested_hole_switch_is_exposed_through_mcp():
    """阶段三判据「嵌套环语义差异有明确开关」：开关必须贯通到 MCP 工具与返回模型。

    早期版本此处的断言是「缺口存在」；二进制线已把 nested_hole 贯通，
    现改为正向断言，若回退将直接变红。
    """
    from mapgis_mcp import models, server

    build_data_fields = set(getattr(models.EngineRegionBuildData, "model_fields", {}))
    assert "nested_hole" in build_data_fields, build_data_fields
    assert "needs_review" in build_data_fields, build_data_fields

    tool_source = Path(server.__file__).read_text(encoding="utf-8")
    start = tool_source.index("async def mapgis_build_regions")
    block = tool_source[start:start + 1600]
    assert "nested_hole" in block, "MCP 工具未暴露 nested_hole"
    assert "strict" in block, "nested_hole 缺少 strict 默认值"


def test_native_nested_hole_allow_is_not_silently_ignored():
    """nested_hole=allow 只在原生/自动引擎有效；python 引擎必须显式拒绝而不是默默忽略。"""
    from mapgis_mcp.region_engine import build_regions

    with pytest.raises(ValueError):
        build_regions("unused.wl", "unused.wp", engine="python", nested_hole="allow")


@pytest.fixture
def native_service_or_skip():
    """原生用例的前置门禁：无进程或无独立就绪证据都必须 skip，理由写清。"""
    from mapgis_mcp.native_preflight import check_readiness

    gate = check_readiness()
    if gate["code"] == "ERR_DOGSERVER_NOT_RUNNING":
        pytest.skip("External DogServer67 is not running; tests never start it")
    if not gate.get("allowed"):
        pytest.skip(
            "Native engine needs an externally started DogServer67 plus independent readiness "
            f"evidence; gate code={gate.get('code')} reason={gate.get('reason')}"
        )


def test_native_island_matches_truth_when_service_ready(tmp_path, native_service_or_skip):
    """原生路径：island 应得 1 区 800 带 1 洞，与真品一致。服务未就绪则 skip。"""
    directory, copy = _copy_input(tmp_path, "native", ISLAND_WL)
    target = directory / "out" / "island_native.WP"
    result = _build(copy, target, directory, engine="native")

    (directory / "out" / "native-result.json").write_text(
        json.dumps(result, ensure_ascii=True, sort_keys=True, default=str), encoding="utf-8")
    assert result["status"] == "success", result
    assert result["engine_used"] == "native"
    assert _shape(target) == (1, 800.0, [1])

    truth = directory / "out" / "truth.WP"
    shutil.copy2(ISLAND_TRUTH, truth)
    assert _shape(target) == _shape(truth)


def test_native_without_readiness_fails_closed(tmp_path):
    """无独立就绪证据时必须 fail-closed，不得产出文件、不得静默成功。"""
    from mapgis_mcp.native_preflight import check_readiness

    gate = check_readiness()
    if gate["code"] == "ERR_DOGSERVER_NOT_RUNNING":
        pytest.skip("External DogServer67 is not running; tests never start it")
    if gate.get("allowed"):
        pytest.skip("Readiness evidence is valid here; the fail-closed branch needs a gated run")

    directory, copy = _copy_input(tmp_path, "failclosed", ISLAND_WL)
    target = directory / "out" / "island_native.WP"
    result = _build(copy, target, directory, engine="native")
    assert result["status"] == "failed", result
    assert result["reason"] in {"ERR_DOGSERVER_STATUS_UNKNOWN", "ERR_LICENSE_UNCERTAIN"}, result
    assert not target.exists(), "fail-closed 不得留下产物"
    assert not list(directory.rglob("*.tmp")), list(directory.rglob("*.tmp"))
