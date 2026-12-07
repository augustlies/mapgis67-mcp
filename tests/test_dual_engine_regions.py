"""Preserve v1 history and verify the public native bridge against MapGIS truth."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
from pymapgis import Reader
from shapely.geometry import Polygon

from mapgis_mcp.topology import build_regions

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "temp/baseline-round22/baseline.json"
CASES = (
    ("rect3", ROOT / "temp/p1_fixtures/minimal/rect3.WL", 3, 300, "no_nesting"),
    ("island", ROOT / "temp/baseline-round22/src/island.WL", 2, 900, "inner_ring_as_region"),
    ("fram1000", Path("D:/GIS/mapgis67/sample/FRAM 1000.WL"), 841, 786465616, "inner_ring_as_region"),
)
RAW_REGIONS = {
    "rect3": [(100, []), (100, []), (100, [])],
    "island": [(800, [100]), (100, [])],
    "fram1000": [(775000000, []), (11240000, [775000000]), (225616, [786240000])],
}
TRUTH_REGIONS = {
    "island": [(800, [100])],
    "fram1000": [(225616, [786240000])],
}


def _regions(path):
    with Reader(str(path)) as reader:
        geometries = reader.geodataframe.geometry.copy()
    rows = []
    for geometry in geometries:
        assert geometry.is_valid and not geometry.is_empty
        parts = [geometry] if geometry.geom_type == "Polygon" else list(geometry.geoms)
        holes = sorted(float(Polygon(ring).area) for part in parts for ring in part.interiors)
        rows.append({"area": float(geometry.area), "interior_rings": len(holes), "hole_areas": holes})
    return sorted(rows, key=lambda row: (-row["area"], row["hole_areas"]))


def _expected_regions(pairs):
    return sorted((dict(area=area, interior_rings=len(holes), hole_areas=holes)
                   for area, holes in pairs), key=lambda row: (-row["area"], row["hole_areas"]))


def _assert_regions(actual, expected):
    assert len(actual) == len(expected)
    for observed, baseline in zip(actual, expected):
        assert observed["area"] == pytest.approx(baseline["area"], rel=1e-12, abs=1e-6)
        assert observed["interior_rings"] == baseline["interior_rings"]
        assert observed["hole_areas"] == pytest.approx(baseline["hole_areas"], rel=1e-12, abs=1e-6)


def _difference(name, python_regions, tag, native_regions=None):
    raw = _expected_regions(RAW_REGIONS[name])
    truth = _expected_regions(TRUTH_REGIONS[name]) if name in TRUTH_REGIONS else None
    return {"sample": name, "v1_region_count": len(python_regions),
            "native_region_count": len(native_regions) if native_regions is not None else len(raw), "v1_regions": python_regions,
            "native_regions": native_regions if native_regions is not None else raw,
            "native_authority": "measured" if native_regions is not None else "historical_expectation_not_rerun",
            "native_tolerance": 0.2 if native_regions is not None else (1.0 if name == "fram1000" else (0.2 if name == "island" else None)),
            "v1_holes": [row["interior_rings"] for row in python_regions],
            "native_holes": [row["interior_rings"] for row in (native_regions if native_regions is not None else raw)],
            "truth_regions": truth, "truth_authority": "historical_expectation" if truth else "unavailable",
            "attribution": tag}


def _run_python(tmp_path, name, source, count, area):
    source_bytes = source.read_bytes()
    copied = tmp_path / source.name
    shutil.copy2(source, copied)
    target = tmp_path / (name + "_python.WP")
    result = build_regions(copied, target)
    assert result["status"] == "success", result
    rows = _regions(target)
    historical = next(case for case in json.loads(BASELINE.read_text(encoding="utf-8"))["cases"] if case["case"] == name)
    expected = sorted(({key: region[key] for key in ("area", "interior_rings", "hole_areas")}
                       for region in historical["regions"]), key=lambda row: (-row["area"], row["hole_areas"]))
    _assert_regions(rows, expected)
    assert len(rows) == result["region_count"] == count
    assert sum(row["area"] for row in rows) == pytest.approx(area, rel=1e-12, abs=1e-6)
    if name == "rect3":
        _assert_regions(rows, _expected_regions(RAW_REGIONS[name]))
    elif name == "island":
        _assert_regions(rows, _expected_regions([(800, [100]), (100, [])]))
        assert rows != _expected_regions(TRUTH_REGIONS[name])
    else:
        assert len(rows) - len(TRUTH_REGIONS[name]) == 840
        assert sum(row["area"] for row in rows) - 225616 == 786240000
        assert len(rows) != len(RAW_REGIONS[name])
        hole_regions = [row for row in rows if row["interior_rings"]]
        _assert_regions(hole_regions, _expected_regions(TRUTH_REGIONS[name]))
        assert sum(row["interior_rings"] == 0 for row in rows) == 840
    assert copied.read_bytes() == source_bytes == source.read_bytes()
    return copied, rows, hashlib.sha256(source_bytes).hexdigest()


@pytest.mark.parametrize("name,source,count,area,tag", CASES, ids=[case[0] for case in CASES])
def test_v1_regions_offline(tmp_path, name, source, count, area, tag, record_property):
    copied, rows, digest = _run_python(tmp_path, name, source, count, area)
    historical = ROOT / "temp/probe-e9-e11/out" / ("E10_generic_" + ("fram" if name == "fram1000" else name) + "_before.wp")
    snapshot = tmp_path / "historical_raw_topo.WP"
    shutil.copy2(historical, snapshot)
    historical_regions = _regions(snapshot)
    _assert_regions(historical_regions, _expected_regions(RAW_REGIONS[name]))
    difference = _difference(name, rows, tag)
    difference["native_regions"] = historical_regions
    difference["native_authority"] = "historical_artifact_readback_not_native_rerun"
    difference["native_artifact_sha256"] = hashlib.sha256(snapshot.read_bytes()).hexdigest()
    difference["source_sha256"] = digest
    encoded = json.dumps(difference, ensure_ascii=True, sort_keys=True)
    record_property("dual_engine_difference", encoded)
    print("DUAL_ENGINE_DIFFERENCE=" + encoded)
    (tmp_path / "difference.json").write_text(encoded + "\n", encoding="utf-8")


@pytest.mark.parametrize("name,source,count,area,tag", CASES, ids=[case[0] for case in CASES])
def test_native_regions(tmp_path, native_bridge_service,
                                 name, source, count, area, tag, record_property):
    from mapgis_mcp.p1_region_build import build_regions_native

    copied, rows, digest = _run_python(tmp_path, name, source, count, area)
    target = tmp_path / (name + "_native.WP")
    result = build_regions_native(copied, target, workdir=tmp_path.parent / "nw")
    (tmp_path / "native-result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    if result["status"] != "success":
        print("NATIVE_RESULT=" + json.dumps(result, ensure_ascii=True, sort_keys=True))
    assert result["status"] == "success", result
    assert result["target_exists"] is True
    assert result["staging_residue"] == []
    assert result["source_sha256_before"] == result["source_sha256_after"] == digest
    native = _regions(target)
    assert native == _expected_regions(TRUTH_REGIONS.get(name, RAW_REGIONS[name]))
    assert result["region_count"] == len(native)
    difference = _difference(name, rows, tag, native)
    if name in TRUTH_REGIONS:
        reference = (Path("D:/GIS/mapgis67/sample/FRAM 1000.WP") if name == "fram1000"
                     else ROOT / "temp/baseline-round22/src/ring_with_island.WP")
        snapshot = tmp_path / "truth.WP"
        shutil.copy2(reference, snapshot)
        assert native == _regions(snapshot)
        with Reader(str(target), make_valid=False) as actual_reader, Reader(str(snapshot), make_valid=False) as truth_reader:
            actual_geometries = list(actual_reader.geom)
            truth_geometries = list(truth_reader.geom)
        assert len(actual_geometries) == len(truth_geometries)
        errors = [{"symmetric_difference_area": actual.symmetric_difference(truth).area,
                   "hausdorff_distance": actual.hausdorff_distance(truth)}
                  for actual, truth in zip(actual_geometries, truth_geometries)]
        assert all(error == {"symmetric_difference_area": 0.0, "hausdorff_distance": 0.0}
                   for error in errors)
        difference.update(truth_authority="genuine_artifact_readback", geometry_errors=errors,
                          truth_sha256=hashlib.sha256(snapshot.read_bytes()).hexdigest())
    encoded = json.dumps(difference, ensure_ascii=True, sort_keys=True)
    record_property("dual_engine_difference", encoded)
    print("DUAL_ENGINE_DIFFERENCE=" + encoded)
    (tmp_path / "difference.json").write_text(encoded + "\n", encoding="utf-8")
    assert hashlib.sha256(copied.read_bytes()).hexdigest() == digest
    assert hashlib.sha256(source.read_bytes()).hexdigest() == digest
    assert not list(tmp_path.rglob("*.tmp"))
    assert not list(tmp_path.rglob("*.tmp.wp"))
