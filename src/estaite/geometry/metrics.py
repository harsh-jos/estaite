"""Deterministic geometry metrics: MRBB aspect ratios, RERA deltas, loading %, core/floor efficiency."""

from __future__ import annotations

import math

from shapely.geometry import Polygon
from shapely.ops import unary_union

from estaite.config import sqm_to_sqft
from estaite.geometry.orientation import (
    compute_exterior_faces,
    compute_vastu_quadrant,
    is_corner_from_faces,
)
from estaite.models.ir import CardinalFace, FloorPlate, Room, Unit

EXTERNAL_WALL_FACTOR = 0.065  # ~6.5% allowance for external wall thickness in BUA estimate


def polygon_to_xy(poly: Polygon) -> list[list[float]]:
    """Serialize a Shapely Polygon exterior ring to [[x, y], ...] rounded to 4 decimals."""
    if poly.is_empty:
        return []
    coords = list(poly.exterior.coords)
    # Drop duplicate closing vertex if desired, or keep clean ring
    if len(coords) > 1 and coords[0] == coords[-1]:
        coords = coords[:-1]
    return [[round(float(x), 4), round(float(y), 4)] for x, y in coords]


def xy_to_polygon(coords: list[list[float]]) -> Polygon:
    """Deserialize [[x, y], ...] into a Shapely Polygon."""
    if not coords or len(coords) < 3:
        return Polygon()
    return Polygon([(float(p[0]), float(p[1])) for p in coords])


def compute_mrbb_dimensions(poly: Polygon) -> tuple[float, float, float]:
    """Compute minimum rotated bounding box (width_m, length_m, aspect_ratio) with width <= length."""
    if poly.is_empty or poly.area <= 0:
        return 0.0, 0.0, 1.0

    mrbb = poly.minimum_rotated_rectangle
    if not isinstance(mrbb, Polygon) or mrbb.is_empty:
        minx, miny, maxx, maxy = poly.bounds
        a, b = sorted([maxx - minx, maxy - miny])
    else:
        pts = list(mrbb.exterior.coords)
        if len(pts) < 4:
            return 0.0, 0.0, 1.0
        e1 = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
        e2 = math.hypot(pts[2][0] - pts[1][0], pts[2][1] - pts[1][1])
        a, b = sorted([e1, e2])

    width_m = round(a, 3)
    length_m = round(b, 3)
    aspect_ratio = round(b / a, 2) if a > 1e-6 else 1.0
    return width_m, length_m, aspect_ratio


def enrich_room_metrics(
    room: Room,
    unit_poly: Polygon,
    floorplate_poly: Polygon | None,
    north_angle_deg: float = 0.0,
) -> Room:
    """Populate deterministic geometric, orientation, and sun-exposure fields on a Room."""
    poly = xy_to_polygon(room.polygon_xy)
    if not poly.is_empty:
        area_sqm = round(float(poly.area), 2)
        room.area_sqm = area_sqm
        room.area_sqft = sqm_to_sqft(area_sqm)
        w, l, ar = compute_mrbb_dimensions(poly)
        room.width_m = w
        room.length_m = l
        room.aspect_ratio = ar
        room.vastu_quadrant = compute_vastu_quadrant(poly, unit_poly, north_angle_deg=north_angle_deg)
        faces = compute_exterior_faces(poly, floorplate_poly, north_angle_deg=north_angle_deg)
        room.exterior_faces = faces
        room.has_exterior_wall = len(faces) > 0
        room.has_west_exposure = "W" in faces
    return room


def enrich_floorplate_metrics(
    fp: FloorPlate,
    declared_rera_by_unit: dict[str, float] | None = None,
) -> FloorPlate:
    """Compute all deterministic room, unit, and floorplate KPIs in place."""
    declared_map = declared_rera_by_unit or {}
    fp_poly = xy_to_polygon(fp.polygon_xy)

    # Recompute core element areas
    core_area = 0.0
    corridor_area = 0.0
    lifts = 0
    stairs = 0
    for el in fp.core_elements:
        el_poly = xy_to_polygon(el.polygon_xy)
        if not el_poly.is_empty and el.area_sqm <= 0:
            el.area_sqm = round(float(el_poly.area), 2)
        if el.element_type == "lobby_corridor":
            corridor_area += el.area_sqm
        elif el.element_type in ("lift", "staircase", "shaft"):
            core_area += el.area_sqm
        if el.element_type == "lift":
            lifts += 1
        elif el.element_type == "staircase":
            stairs += 1

    # First pass: enrich every unit's rooms & carpet/balcony totals
    total_unit_carpet = 0.0
    total_balcony = 0.0
    unit_polys: list[Polygon] = []

    for unit in fp.units:
        u_poly = xy_to_polygon(unit.polygon_xy)
        if u_poly.is_empty and unit.rooms:
            r_polys = [xy_to_polygon(r.polygon_xy) for r in unit.rooms if r.polygon_xy]
            r_polys = [p for p in r_polys if not p.is_empty]
            if r_polys:
                merged = unary_union(r_polys)
                u_poly = merged if isinstance(merged, Polygon) else merged.convex_hull
                unit.polygon_xy = polygon_to_xy(u_poly)
        if not u_poly.is_empty:
            unit_polys.append(u_poly)

        net_room_sum = 0.0
        balcony_sum = 0.0
        unit_ext_faces: set[CardinalFace] = set()

        for room in unit.rooms:
            enrich_room_metrics(
                room,
                unit_poly=u_poly,
                floorplate_poly=fp_poly if not fp_poly.is_empty else None,
                north_angle_deg=fp.north_angle_deg,
            )
            if room.role == "balcony":
                balcony_sum += room.area_sqm
            else:
                net_room_sum += room.area_sqm
            unit_ext_faces.update(room.exterior_faces)

        # Also check unit boundary itself against floorplate boundary
        if not u_poly.is_empty and not fp_poly.is_empty:
            unit_ext_faces.update(
                compute_exterior_faces(u_poly, fp_poly, north_angle_deg=fp.north_angle_deg)
            )

        unit.is_corner_unit = is_corner_from_faces(unit_ext_faces)
        unit.net_room_area_sqm = round(net_room_sum, 2)
        unit.balcony_area_sqm = round(balcony_sum, 2)

        # If unit_carpet_sqm wasn't explicitly set from a unit boundary polyline, fall back to net_room_sum
        if unit.unit_carpet_sqm <= 0:
            if not u_poly.is_empty and net_room_sum > 0:
                # If u_poly includes balconies, exclude balcony area from carpet
                poly_area = float(u_poly.area)
                if poly_area >= net_room_sum and (poly_area - net_room_sum) <= max(balcony_sum + net_room_sum * 0.15, 5.0):
                    # Check if balconies are inside u_poly
                    bal_inside = sum(
                        xy_to_polygon(r.polygon_xy).intersection(u_poly).area
                        for r in unit.rooms
                        if r.role == "balcony" and r.polygon_xy
                    )
                    unit.unit_carpet_sqm = round(max(net_room_sum, poly_area - bal_inside), 2)
                else:
                    unit.unit_carpet_sqm = round(net_room_sum, 2)
            else:
                unit.unit_carpet_sqm = round(net_room_sum, 2)

        unit.unit_carpet_sqft = sqm_to_sqft(unit.unit_carpet_sqm)

        # Declared RERA comparison (exact label or case-insensitive match)
        declared = declared_map.get(unit.label)
        if declared is None:
            for k, v in declared_map.items():
                if k.strip().lower() == unit.label.strip().lower():
                    declared = v
                    break
        if declared is not None and declared > 0:
            unit.declared_rera_carpet_sqm = round(float(declared), 2)
            unit.rera_delta_pct = round(((unit.unit_carpet_sqm - declared) / declared) * 100.0, 2)

        total_unit_carpet += unit.unit_carpet_sqm
        total_balcony += unit.balcony_area_sqm

    # Compute gross floorplate area
    if not fp_poly.is_empty:
        gross_area = round(float(fp_poly.area), 2)
    else:
        gross_area = round(total_unit_carpet + total_balcony + core_area + corridor_area, 2)

    fp.gross_area_sqm = gross_area
    fp.total_unit_carpet_sqm = round(total_unit_carpet, 2)
    fp.total_balcony_sqm = round(total_balcony, 2)
    fp.core_area_sqm = round(core_area, 2)
    fp.corridor_area_sqm = round(corridor_area, 2)
    fp.units_count = len(fp.units)
    fp.lifts_count = lifts
    fp.staircases_count = stairs
    fp.units_per_lift = round(fp.units_count / lifts, 2) if lifts > 0 else None

    if gross_area > 0:
        fp.core_ratio_pct = round((core_area / gross_area) * 100.0, 2)
        fp.corridor_ratio_pct = round((corridor_area / gross_area) * 100.0, 2)
        fp.floor_efficiency_pct = round((total_unit_carpet / gross_area) * 100.0, 2)

    # Second pass: BUA, SBUA, Loading % per unit
    common_area_total = core_area + corridor_area
    for unit in fp.units:
        unit.bua_est_sqm = round(unit.unit_carpet_sqm * (1.0 + EXTERNAL_WALL_FACTOR) + unit.balcony_area_sqm, 2)
        if total_unit_carpet > 0:
            common_share = common_area_total * (unit.unit_carpet_sqm / total_unit_carpet)
        else:
            common_share = 0.0
        unit.sbua_est_sqm = round(unit.bua_est_sqm + common_share, 2)
        if unit.unit_carpet_sqm > 0:
            unit.loading_pct = round(((unit.sbua_est_sqm - unit.unit_carpet_sqm) / unit.unit_carpet_sqm) * 100.0, 2)

    return fp
