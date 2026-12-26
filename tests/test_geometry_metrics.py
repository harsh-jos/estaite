"""Tests for geometry metrics, MRBB aspect ratio, unit conversions, and floorplate KPIs."""

from __future__ import annotations

import math

from shapely import affinity
from shapely.geometry import box

from estaite.config import sqft_to_sqm, sqm_to_sqft
from estaite.geometry.metrics import (
    compute_mrbb_dimensions,
    enrich_floorplate_metrics,
    polygon_to_xy,
)
from estaite.geometry.orientation import compute_exterior_faces, is_corner_from_faces
from estaite.models.ir import CoreElement, FloorPlate, Room, Unit


def test_unit_conversion_roundtrip() -> None:
    sqft = sqm_to_sqft(100.0)
    assert abs(sqft - 1076.39) < 0.02
    assert abs(sqft_to_sqm(sqft) - 100.0) < 0.01


def test_mrbb_axis_aligned_and_rotated() -> None:
    rect = box(0, 0, 3.0, 6.0)
    w, l, ar = compute_mrbb_dimensions(rect)
    assert w == 3.0 and l == 6.0 and ar == 2.0

    # Rotate 37 degrees — MRBB must recover identical dimensions!
    rot = affinity.rotate(rect, 37.0, origin="center")
    rw, rl, rar = compute_mrbb_dimensions(rot)
    assert math.isclose(rw, 3.0, abs_tol=1e-2)
    assert math.isclose(rl, 6.0, abs_tol=1e-2)
    assert math.isclose(rar, 2.0, abs_tol=1e-2)


def test_exterior_faces_and_corner_detection() -> None:
    fp = box(0, 0, 20, 20)
    nw_room = box(0.1, 14.0, 6.0, 19.9)
    faces = compute_exterior_faces(nw_room, fp, north_angle_deg=0.0)
    assert set(faces) == {"N", "W"}
    assert is_corner_from_faces(faces) is True

    interior_room = box(6.0, 6.0, 12.0, 12.0)
    assert compute_exterior_faces(interior_room, fp, north_angle_deg=0.0) == []


def test_floorplate_metrics_efficiency_loading_and_rera() -> None:
    fp_poly = box(0, 0, 20, 10)  # 200 m² gross
    u1_poly = box(0, 0, 10, 8)   # 80 m² unit carpet
    r1 = Room(room_id="r_living", raw_label="LIVING", role="living", polygon_xy=polygon_to_xy(box(0.1, 0.1, 9.9, 7.9)))
    bal = Room(room_id="r_bal", raw_label="BALCONY", role="balcony", polygon_xy=polygon_to_xy(box(0, 8, 5, 10)))

    u1 = Unit(
        unit_id="p::b::f::U1",
        label="2BHK-A",
        bhk=2,
        unit_carpet_sqm=80.0,
        polygon_xy=polygon_to_xy(u1_poly),
        rooms=[r1, bal],
    )
    lift = CoreElement(element_id="l1", element_type="lift", label="Lift 1", polygon_xy=polygon_to_xy(box(10, 0, 12, 3)))
    corr = CoreElement(element_id="c1", element_type="lobby_corridor", label="Lobby", polygon_xy=polygon_to_xy(box(12, 0, 16, 5)))

    fp = FloorPlate(
        floor_id="p::b::f",
        level_label="Typical",
        is_typical=True,
        polygon_xy=polygon_to_xy(fp_poly),
        core_elements=[lift, corr],
        units=[u1],
    )
    enrich_floorplate_metrics(fp, declared_rera_by_unit={"2BHK-A": 80.0})

    assert fp.gross_area_sqm == 200.0
    assert fp.total_unit_carpet_sqm == 80.0
    assert fp.floor_efficiency_pct == 40.0
    assert fp.core_area_sqm == 6.0
    assert fp.corridor_area_sqm == 20.0
    assert fp.core_ratio_pct == 3.0
    assert fp.corridor_ratio_pct == 10.0
    assert fp.lifts_count == 1
    assert fp.units_per_lift == 1.0
    assert u1.balcony_area_sqm == 10.0
    assert u1.rera_delta_pct == 0.0
    assert u1.loading_pct is not None and u1.loading_pct > 0
