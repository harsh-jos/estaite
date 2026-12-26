"""Deterministic North rotation, 8-quadrant Vastu, and cardinal sun-exposure calculations."""

from __future__ import annotations

import math

from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient

from estaite.models.ir import CardinalFace, VastuQuadrant

_EIGHT_SECTORS: list[tuple[float, float, VastuQuadrant]] = [
    (0.0, 22.5, "N"),
    (22.5, 67.5, "NE"),
    (67.5, 112.5, "E"),
    (112.5, 157.5, "SE"),
    (157.5, 202.5, "S"),
    (202.5, 247.5, "SW"),
    (247.5, 292.5, "W"),
    (292.5, 337.5, "NW"),
    (337.5, 360.01, "N"),
]


def compass_bearing_deg(dx: float, dy: float, north_angle_deg: float = 0.0) -> float:
    """Compute compass bearing (0=N, 90=E, 180=S, 270=W) for a 2D vector (dx, dy).

    `north_angle_deg` is degrees clockwise from +Y (0 means +Y is North; 90 means +X is North).
    """
    raw_deg = math.degrees(math.atan2(dx, dy)) % 360.0
    return (raw_deg - north_angle_deg) % 360.0


def bearing_to_quadrant(bearing_deg: float) -> VastuQuadrant:
    """Bucket a compass bearing [0, 360) into one of 8 equal 45-degree Vastu sectors."""
    b = bearing_deg % 360.0
    for lo, hi, label in _EIGHT_SECTORS:
        if lo <= b < hi:
            return label
    return "N"


def bearing_to_cardinal(bearing_deg: float) -> CardinalFace:
    """Bucket a compass bearing [0, 360) into 4 cardinal faces (N, E, S, W)."""
    b = bearing_deg % 360.0
    if b < 45.0 or b >= 315.0:
        return "N"
    if b < 135.0:
        return "E"
    if b < 225.0:
        return "S"
    return "W"


def compute_vastu_quadrant(
    room_poly: Polygon,
    unit_poly: Polygon,
    north_angle_deg: float = 0.0,
    center_ratio: float = 0.15,
) -> VastuQuadrant:
    """Compute a room's 8-quadrant Vastu zone relative to its parent unit's centroid."""
    if room_poly.is_empty or unit_poly.is_empty or unit_poly.area <= 0:
        return "UNKNOWN"

    u_c = unit_poly.centroid
    r_c = room_poly.centroid
    dx = r_c.x - u_c.x
    dy = r_c.y - u_c.y
    dist = math.hypot(dx, dy)
    unit_radius = math.sqrt(unit_poly.area / math.pi)
    if unit_radius > 0 and dist < center_ratio * unit_radius:
        return "CENTER"

    bearing = compass_bearing_deg(dx, dy, north_angle_deg=north_angle_deg)
    return bearing_to_quadrant(bearing)


def compute_exterior_faces(
    poly: Polygon,
    floorplate_poly: Polygon | None,
    north_angle_deg: float = 0.0,
    boundary_tol_m: float = 0.45,
    min_edge_length_m: float = 0.4,
) -> list[CardinalFace]:
    """Identify cardinal directions of exterior walls bordering the floorplate perimeter."""
    if poly.is_empty or floorplate_poly is None or floorplate_poly.is_empty:
        return []

    fp_boundary = floorplate_poly.boundary
    ccw = orient(poly, sign=1.0)
    coords = list(ccw.exterior.coords)
    faces: set[CardinalFace] = set()

    for i in range(len(coords) - 1):
        p1 = coords[i]
        p2 = coords[i + 1]
        seg = LineString([p1, p2])
        if seg.length < min_edge_length_m:
            continue
        mid = seg.interpolate(0.5, normalized=True)
        # Check midpoint and quarter points so an interior perpendicular wall touching perimeter doesn't trigger
        q1 = seg.interpolate(0.25, normalized=True)
        q3 = seg.interpolate(0.75, normalized=True)
        if (
            fp_boundary.distance(mid) <= boundary_tol_m
            and fp_boundary.distance(q1) <= boundary_tol_m
            and fp_boundary.distance(q3) <= boundary_tol_m
        ):
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            # Outward normal for a CCW polygon is (dy, -dx)
            nx, ny = dy, -dx
            bearing = compass_bearing_deg(nx, ny, north_angle_deg=north_angle_deg)
            faces.add(bearing_to_cardinal(bearing))

    order: list[CardinalFace] = ["N", "E", "S", "W"]
    return [f for f in order if f in faces]


def is_corner_from_faces(faces: list[CardinalFace] | set[CardinalFace]) -> bool:
    """Return True if exterior faces span at least two perpendicular cardinal directions."""
    fset = set(faces)
    has_ns = ("N" in fset) or ("S" in fset)
    has_ew = ("E" in fset) or ("W" in fset)
    return has_ns and has_ew


def compute_entry_facing(
    origin_point: Point,
    door_or_corridor_point: Point,
    north_angle_deg: float = 0.0,
) -> VastuQuadrant:
    """Compute entry facing direction (vector from unit interior outward toward main door/lobby)."""
    dx = door_or_corridor_point.x - origin_point.x
    dy = door_or_corridor_point.y - origin_point.y
    if math.hypot(dx, dy) < 1e-6:
        return "UNKNOWN"
    bearing = compass_bearing_deg(dx, dy, north_angle_deg=north_angle_deg)
    return bearing_to_quadrant(bearing)
