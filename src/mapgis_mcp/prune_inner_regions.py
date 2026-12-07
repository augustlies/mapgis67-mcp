"""Read-only WP prune planner. No MapGIS DLL, COM, service or native probe.
The selector uses only the standard library; WP reading lazily uses the existing
installed pymapgis.Reader and its GIS dependencies.
Source: temp/tools/prune_inner_regions.py
Source SHA256: e9eb74db7432450d0ffcd3628b05e53392e59b7b87b7e79dd5b641bd287e31b7
Only the temp import path and reader provenance label are adapted.
"""
from pathlib import Path
import argparse
import json
import math
import sys



def cross(first, second, third):
    return ((second[0] - first[0]) * (third[1] - first[1])
            - (second[1] - first[1]) * (third[0] - first[0]))


def on_segment(point, first, second):
    return (cross(first, second, point) == 0
            and min(first[0], second[0]) <= point[0] <= max(first[0], second[0])
            and min(first[1], second[1]) <= point[1] <= max(first[1], second[1]))


def edges(ring):
    points = list(ring)
    if points and points[0] == points[-1]:
        points.pop()
    return list(zip(points, points[1:] + points[:1]))


def strictly_inside(point, ring):
    inside = False
    for first, second in edges(ring):
        if on_segment(point, first, second):
            return False
        if (first[1] > point[1]) != (second[1] > point[1]):
            intersection = first[0] + (point[1] - first[1]) * (second[0] - first[0]) / (second[1] - first[1])
            if intersection > point[0]:
                inside = not inside
    return inside


def segments_meet(first, second, third, fourth):
    signs = (cross(first, second, third), cross(first, second, fourth),
             cross(third, fourth, first), cross(third, fourth, second))
    if any((sign == 0 and on_segment(point, start, end)) for sign, point, start, end in (
        (signs[0], third, first, second), (signs[1], fourth, first, second),
        (signs[2], first, third, fourth), (signs[3], second, third, fourth))):
        return True
    return signs[0] * signs[1] < 0 and signs[2] * signs[3] < 0


def ring_contains(outer, inner):
    inner_edges = edges(inner)
    outer_edges = edges(outer)
    return (len(inner_edges) >= 3 and len(outer_edges) >= 3
            and all(strictly_inside(point, outer) for point, unused in inner_edges)
            and not any(segments_meet(first, second, third, fourth)
                        for first, second in inner_edges for third, fourth in outer_edges))


def _select_records(regions):
    identifiers = [region['native_id'] for region in regions]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError('duplicate native region ids')
    relations = []
    for inner in regions:
        if not inner['shells']:
            raise ValueError('empty exterior geometry')
        for outer in regions:
            if inner['native_id'] == outer['native_id']:
                continue
            if all(any(ring_contains(outer_ring, inner_ring) for outer_ring in outer['shells'])
                   for inner_ring in inner['shells']):
                relations.append(dict(inner=inner['native_id'], outer=outer['native_id']))
    removed = {relation['inner'] for relation in relations}
    return dict(method='strict full exterior containment; holes ignored; vertices and edge crossings checked',
                relations=relations, keep_ids=sorted(set(identifiers) - removed),
                delete_ids=sorted(removed, reverse=True))


def measure(path, *, allow_nested_hole=False):
    from pymapgis import Reader
    from shapely.geometry import Polygon
    with Reader(str(path), make_valid=False) as reader:
        geometries = list(reader.geom)
        identifiers = list(reader._polygon_active_ids)
        if len(geometries) != len(identifiers):
            raise ValueError('Reader active ids do not align with geometries')
        records = []
        for index, (native_id, geometry) in enumerate(zip(identifiers, geometries)):
            parts = [geometry] if geometry.geom_type == 'Polygon' else list(geometry.geoms)
            if not parts or any(part.geom_type != 'Polygon' for part in parts) or not geometry.is_valid:
                raise ValueError('unsupported or invalid polygon geometry')
            holes = [dict(area=Polygon(ring).area, bounds=list(ring.bounds),
                          ring=list(map(list, ring.coords)))
                     for part in parts for ring in part.interiors]
            records.append(dict(index=index, native_id=int(native_id), area=geometry.area,
                                bounds=list(geometry.bounds), hole_count=len(holes), holes=holes,
                                shells=[list(map(list, part.exterior.coords)) for part in parts]))
        return dict(status='measured', reader='installed pymapgis.Reader; make_valid=False',
                    region_count=len(records), total_area=sum(record['area'] for record in records),
                    hole_count=sum(record['hole_count'] for record in records), per_region=records,
                    selection=select_outermost(records, allow_nested_hole=allow_nested_hole))


def _validated_ring(ring):
    points = [tuple(point) for point in ring]
    if points and points[0] == points[-1]:
        points.pop()
    if len(points) < 3 or any(len(point) != 2 or not all(math.isfinite(value) for value in point) for point in points):
        raise ValueError('expected at least three finite XY vertices')
    ring_edges = edges(points)
    if any(first == second for first, second in ring_edges):
        raise ValueError('zero length edge')
    if sum(first[0] * second[1] - second[0] * first[1] for first, second in ring_edges) == 0:
        raise ValueError('zero area ring')
    for index, (first, second) in enumerate(ring_edges):
        previous = points[index - 1]
        if cross(previous, first, second) == 0 and (on_segment(second, previous, first) or on_segment(previous, first, second)):
            raise ValueError('adjacent edges overlap')
        for other_index in range(index + 1, len(ring_edges)):
            if other_index == index + 1 or (index == 0 and other_index == len(ring_edges) - 1):
                continue
            if segments_meet(first, second, *ring_edges[other_index]):
                raise ValueError('self intersecting ring')
    return points


def _nested_hole_cases(records, selection):
    cases = []
    for owner in records:
        if owner['native_id'] not in selection['delete_ids']:
            continue
        parents = [relation['outer'] for relation in selection['relations']
                   if relation['inner'] == owner['native_id']]
        for index, hole in enumerate(owner['holes']):
            for other in records:
                if other['native_id'] == owner['native_id']:
                    continue
                components = [component for component, shell in enumerate(other['shells'])
                              if ring_contains(hole, shell)]
                if components:
                    cases.append(dict(deleted_region_id=owner['native_id'],
                                      outer_region_ids=parents, contained_region_id=other['native_id'],
                                      contained_region_is_candidate=other['native_id'] in selection['delete_ids'],
                                      contained_components=components, hole_index=index,
                                      hole_bounds=[min(point[0] for point in hole), min(point[1] for point in hole),
                                                   max(point[0] for point in hole), max(point[1] for point in hole)],
                                      relation='candidate hole strictly contains region component'))
        if owner['missing_hole_rings']:
            cases.append(dict(deleted_region_id=owner['native_id'], outer_region_ids=parents,
                              contained_region_id=None, hole_bounds=None,
                              relation='hole coordinates unavailable; containment cannot be verified'))
    return cases


def select_outermost(regions, *, allow_nested_hole=False):
    """Return {keep_ids, delete_ids, relations} using strict exterior containment.

    A's every vertex must be strictly inside B, every A edge must be disjoint
    from every B edge, and A != B. Holes are ignored. Equal, overlapping,
    intersecting or merely touching polygons never qualify. Coordinates use
    exact comparisons, with no snapping or implicit tolerance. Valid simple,
    nondegenerate finite XY rings are required; invalid input raises ValueError.

    Input is a list of exterior vertex sequences (implicit IDs 1..N), or records
    with native_id and shells (one exterior per multipart component). Explicit
    native IDs are retained. All transitive pairs appear in relations, and
    delete_ids are descending. This function never performs deletion.
    Existing delete_ids/keep_ids/relations remain exterior candidates. Use
    actionable_delete_ids for guarded execution; it is empty on needs_review.
    Hole entries are rings or dicts containing ring. Missing coordinates on a
    candidate with declared holes also require review. allow_nested_hole=True
    explicitly authorizes the legacy candidate plan.
    """
    if type(allow_nested_hole) is not bool:
        raise ValueError('allow_nested_hole must be a boolean')
    records = []
    for index, region in enumerate(regions, 1):
        record = region if isinstance(region, dict) else dict(native_id=index, shells=[region])
        native_id = record['native_id']
        if type(native_id) is not int or native_id < 1:
            raise ValueError('native IDs must be positive integers')
        holes = record.get('holes', [])
        declared = record.get('hole_count', len(holes))
        if type(declared) is not int or declared < len(holes):
            raise ValueError('invalid hole_count')
        rings = [hole.get('ring') if isinstance(hole, dict) else hole for hole in holes]
        records.append(dict(native_id=native_id, shells=[_validated_ring(ring) for ring in record['shells']],
                            holes=[_validated_ring(ring) for ring in rings if ring is not None],
                            missing_hole_rings=declared > len([ring for ring in rings if ring is not None])))
    selection = _select_records(records)
    cases = _nested_hole_cases(records, selection)
    blocked = bool(cases) and not allow_nested_hole
    selection.update(status='needs_review' if blocked else 'ok', cases=cases,
                     allow_nested_hole=allow_nested_hole,
                     actionable_delete_ids=[] if blocked else list(selection['delete_ids']))
    return selection


def plan_prune(wp_path, *, allow_nested_hole=False):
    """Read WP without repair or writing; return actual active native IDs."""
    path = Path(wp_path)
    if path.suffix.lower() != '.wp':
        raise ValueError('expected .wp path')
    selection = measure(path, allow_nested_hole=allow_nested_hole)['selection']
    return dict(selection, wp_path=str(path.resolve()), candidate_delete_ids=selection['delete_ids'],
                delete_ids=selection['actionable_delete_ids'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wp', required=True)
    parser.add_argument('--allow-nested-hole', action='store_true',
                        help='Explicitly allow exterior pruning despite nested-hole review cases')
    arguments = parser.parse_args(argv)
    try:
        result = plan_prune(arguments.wp, allow_nested_hole=arguments.allow_nested_hole)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2 if result['status'] == 'needs_review' else 0
    except Exception as error:
        print(json.dumps(dict(error=type(error).__name__, message=str(error)), ensure_ascii=False))
        return 1


if __name__ == '__main__':
    sys.exit(main())
