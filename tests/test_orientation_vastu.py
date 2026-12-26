"""Tests for 8-quadrant Vastu calculations and arbitrary North angle rotations."""

from __future__ import annotations

import pytest
from shapely.geometry import Point, box

from estaite.geometry.orientation import (
    compass_bearing_deg,
    compute_entry_facing,
    compute_vastu_quadrant,
)


@pytest.mark.parametrize(
    ("north_deg", "dx", "dy", "expected_bearing"),
    [
        (0.0, 0.0, 1.0, 0.0),      # +Y is N
        (0.0, 1.0, 0.0, 90.0),     # +X is E
        (0.0, 0.0, -1.0, 180.0),   # -Y is S
        (0.0, -1.0, 0.0, 270.0),   # -X is W
        (90.0, 1.0, 0.0, 0.0),     # North rotated 90° CW (+X is N)
        (90.0, 0.0, -1.0, 90.0),   # -Y is E
        (180.0, 0.0, -1.0, 0.0),   # -Y is N
        (45.0, 1.0, 1.0, 0.0),     # +X,+Y is N
        (235.0, 0.0, 1.0, 125.0),  # +Y is SE (125°) when North is 235°
    ],
)
def test_compass_bearing_rotations(north_deg: float, dx: float, dy: float, expected_bearing: float) -> None:
    actual = compass_bearing_deg(dx, dy, north_angle_deg=north_deg)
    assert abs(actual - expected_bearing) < 0.01


def test_vastu_eight_quadrants_and_center() -> None:
    unit = box(0, 0, 10, 10)  # centroid (5, 5)
    assert compute_vastu_quadrant(box(4.5, 4.5, 5.5, 5.5), unit, 0.0) == "CENTER"
    assert compute_vastu_quadrant(box(4, 8, 6, 10), unit, 0.0) == "N"
    assert compute_vastu_quadrant(box(8, 8, 10, 10), unit, 0.0) == "NE"
    assert compute_vastu_quadrant(box(8, 4, 10, 6), unit, 0.0) == "E"
    assert compute_vastu_quadrant(box(8, 0, 10, 2), unit, 0.0) == "SE"
    assert compute_vastu_quadrant(box(4, 0, 6, 2), unit, 0.0) == "S"
    assert compute_vastu_quadrant(box(0, 0, 2, 2), unit, 0.0) == "SW"
    assert compute_vastu_quadrant(box(0, 4, 2, 6), unit, 0.0) == "W"
    assert compute_vastu_quadrant(box(0, 8, 2, 10), unit, 0.0) == "NW"

    # Under 90° CW North rotation (+X is North):
    # Room at (8, 4..6) (+X from center) becomes N!
    assert compute_vastu_quadrant(box(8, 4, 10, 6), unit, 90.0) == "N"
    # Room at (8, 0..2) (+X, -Y) becomes NE!
    assert compute_vastu_quadrant(box(8, 0, 10, 2), unit, 90.0) == "NE"


def test_entry_facing() -> None:
    assert compute_entry_facing(Point(5, 5), Point(10, 5), north_angle_deg=0.0) == "E"
    assert compute_entry_facing(Point(5, 5), Point(10, 5), north_angle_deg=90.0) == "N"
    assert compute_entry_facing(Point(5, 5), Point(5, 10), north_angle_deg=180.0) == "S"
