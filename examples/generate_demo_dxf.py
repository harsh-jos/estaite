"""Reproducible generator for 3 realistic PreDCR-structured residential tower DXF floor plates.

Generates:
  1. ambli_residency_3bhk  — 4x corner 3BHK units (~1,390 sq ft carpet), twin-lift core, ~73% efficiency
  2. bopal_heights_2bhk    — 6x compact 2BHK units (~770-830 sq ft carpet), double-loaded corridor, ~68% efficiency
  3. sg_highway_4bhk       — 2x luxury 4BHK floor-through units (~2,350 sq ft carpet), private lobby, ~76% efficiency
"""

from __future__ import annotations

import math
from pathlib import Path

import ezdxf
import yaml


def _add_rect(msp, x0: float, y0: float, x1: float, y1: float, layer: str) -> None:
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})


def _add_label(msp, cx: float, cy: float, text: str, layer: str = "_RoomText", height: float = 0.35) -> None:
    msp.add_text(text, dxfattribs={"layer": layer, "height": height, "insert": (cx, cy)})


def _add_door(msp, x: float, y: float, width: float = 0.9, vertical: bool = False, layer: str = "_Door") -> None:
    """Add a door line/arc entity bridging two room boundaries."""
    if vertical:
        msp.add_line((x, y - width / 2), (x, y + width / 2), dxfattribs={"layer": layer})
        msp.add_arc((x, y - width / 2), radius=width, start_angle=0, end_angle=90, dxfattribs={"layer": layer})
    else:
        msp.add_line((x - width / 2, y), (x + width / 2, y), dxfattribs={"layer": layer})
        msp.add_arc((x - width / 2, y), radius=width, start_angle=0, end_angle=90, dxfattribs={"layer": layer})


def _add_opening(msp, x: float, y: float, width: float = 1.8, vertical: bool = False, layer: str = "_Opening") -> None:
    if vertical:
        msp.add_line((x, y - width / 2), (x, y + width / 2), dxfattribs={"layer": layer})
    else:
        msp.add_line((x - width / 2, y), (x + width / 2, y), dxfattribs={"layer": layer})


def _add_north_arrow(msp, x: float, y: float, north_angle_deg: float = 0.0) -> None:
    doc = msp.doc
    if "NORTH_ARROW" not in doc.blocks:
        blk = doc.blocks.new("NORTH_ARROW")
        blk.add_lwpolyline([(0, 0), (-0.4, -0.8), (0, 1.0), (0.4, -0.8)], close=True, dxfattribs={"layer": "_North"})
    # AutoCAD rotation is CCW, north_angle_deg is CW from +Y
    msp.add_blockref("NORTH_ARROW", (x, y), dxfattribs={"layer": "_North", "rotation": (-north_angle_deg) % 360.0})


def _new_predcr_doc():
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 6  # Meters
    for layer in (
        "_Plot", "_Floor", "_UnitBUA", "_Room", "_Balcony",
        "_Lift", "_Staircase", "_Shaft", "_Passage",
        "_Door", "_Opening", "_RoomText", "_North",
    ):
        doc.layers.add(layer)
    return doc


def _build_3bhk_unit(
    msp,
    ox: float,
    oy: float,
    mirror_x: bool,
    mirror_y: bool,
    unit_label: str,
    balcony_side: str,
) -> float:
    """Build an 11.0m x 11.6m (127.6 m² carpet) 3BHK corner unit in local coords [0..11] x [0..11.6]."""
    W, H = 11.0, 11.6
    # Inset rooms by 0.10m inside unit boundary for internal partition/wall realism
    # Partition gaps are 0.12m (well within wall_thickness_tol_m=0.35m)
    # Local coords:
    #   Entry on inner core edge (x=W, y=0..2.4 -> Foyer)
    #   Living/Dining: x=4.5..10.9, y=2.55..7.55 (6.4 x 5.0 = 32.0 m²)
    #   Kitchen:       x=7.2..10.9, y=0.10..2.42 (3.7 x 2.32) -- wait foyer is 0..2.4 on x=9..11
    # Let's lay out crisp non-overlapping grid:
    #   Row 0 (y=0.10..3.60, h=3.50):
    #     Master Bed: x=0.10..4.30 (4.20 x 3.50 = 14.70 m²)
    #     M. Toilet:  x=4.42..6.40 (1.98 x 3.50 = 6.93 m²)
    #     Kitchen:    x=6.52..9.30 (2.78 x 3.50 = 9.73 m²)
    #     Utility:    x=9.42..10.90 (1.48 x 2.10 = 3.11 m²) [y=0.10..2.20]
    #     Foyer:      x=9.42..10.90 (1.48 x 1.28? make Foyer wider!)
    # Better crisp architectural grid (11.0 x 11.6 = 127.6 m²):
    #   Bottom band (y=0.10..3.80, h=3.70):
    #     Master Bedroom: x=0.10..4.50 (4.40 x 3.70 = 16.28 m²)
    #     M. Toilet:      x=4.62..6.50 (1.88 x 2.60 = 4.89 m²) [y=0.10..2.70]
    #     Kitchen:        x=6.62..9.40 (2.78 x 3.70 = 10.29 m²)
    #     Wash Utility:   x=9.52..10.90 (1.38 x 2.20 = 3.04 m²) [y=0.10..2.30]
    #   Middle band (y=3.92..7.80, h=3.88):
    #     Bedroom 2:      x=0.10..4.00 (3.90 x 3.88 = 15.13 m²)
    #     C. Toilet:      x=4.12..6.10 (1.98 x 2.30 = 4.55 m²) [y=3.92..6.22]
    #     Living / Dining:x=4.12..9.00 (4.88 x 3.88) -> wait overlaps C. Toilet! Put Living on right!
    # Clean non-overlapping layout (inner x=0.10..10.90, y=0.10..11.50):
    #   Left Column (x=0.10..4.40, w=4.30):
    #     Master Bedroom: y=0.10..4.10 (4.30 x 4.00 = 17.20 m²)
    #     M. Toilet:      y=4.22..6.12 (2.60 x 1.90 = 4.94 m²) [x=0.10..2.70]
    #     C. Toilet:      y=4.22..6.12 (1.58 x 1.90 = 3.00 m²) [x=2.82..4.40]
    #     Bedroom 2:      y=6.24..9.60 (4.30 x 3.36 = 14.45 m²)
    #     Pooja:          y=9.72..11.50 (2.00 x 1.78 = 3.56 m²) [x=0.10..2.10]
    #     Store:          y=9.72..11.50 (2.18 x 1.78 = 3.88 m²) [x=2.22..4.40]
    #   Right Column (x=4.52..10.90, w=6.38):
    #     Bedroom 3:      x=4.52..8.30, y=7.60..11.50 (3.78 x 3.90 = 14.74 m²)
    #     Study:          x=8.42..10.90, y=7.60..11.50 (2.48 x 3.90 = 9.67 m²)
    #     Living / Dining:x=4.52..10.90, y=3.42..7.48 (6.38 x 4.06 = 25.90 m²)
    #     Kitchen:        x=4.52..7.90, y=0.10..3.30 (3.38 x 3.20 = 10.82 m²)
    #     Wash Utility:   x=8.02..9.30, y=0.10..3.30 (1.28 x 3.20 = 4.10 m²)
    #     Foyer:          x=9.42..10.90, y=0.10..3.30 (1.48 x 3.20 = 4.74 m²)
    # Total net rooms = 17.20+4.94+3.00+14.45+3.56+3.88+14.74+9.67+25.90+10.82+4.10+4.74 = 117.0 m²
    # Unit boundary = 11.0 x 11.6 = 127.6 m² (net + internal partitions/walls ~ 127.6 m² = 1373 sq ft!)

    def tx(x: float) -> float:
        return ox + (W - x if mirror_x else x)

    def ty(y: float) -> float:
        return oy + (H - y if mirror_y else y)

    def rect(x0: float, y0: float, x1: float, y1: float, layer: str, label: str | None = None) -> None:
        rx0, rx1 = sorted([tx(x0), tx(x1)])
        ry0, ry1 = sorted([ty(y0), ty(y1)])
        _add_rect(msp, rx0, ry0, rx1, ry1, layer)
        if label:
            _add_label(msp, (rx0 + rx1) / 2, (ry0 + ry1) / 2, label)

    def door(x: float, y: float, w: float = 0.9, vertical: bool = False, opening: bool = False) -> None:
        px, py = tx(x), ty(y)
        if opening:
            _add_opening(msp, px, py, width=w, vertical=vertical)
        else:
            _add_door(msp, px, py, width=w, vertical=vertical)

    # Unit boundary
    rect(0.0, 0.0, W, H, "_UnitBUA")
    # Place unit label in the thin partition gap / title spot (still inside UnitBUA)
    _add_label(msp, tx(7.5), ty(5.45), unit_label, layer="_RoomText", height=0.45)

    # Rooms
    rect(0.10, 0.10, 4.40, 4.10, "_Room", "M. BEDROOM")
    rect(0.10, 4.22, 2.70, 6.12, "_Room", "M. TOILET")
    rect(2.82, 4.22, 4.40, 6.12, "_Room", "C. TOILET")
    rect(0.10, 6.24, 4.40, 9.60, "_Room", "BEDROOM 2")
    rect(0.10, 9.72, 2.10, 11.50, "_Room", "POOJA")
    rect(2.22, 9.72, 4.40, 11.50, "_Room", "STORE")

    rect(4.52, 7.60, 8.30, 11.50, "_Room", "BEDROOM 3")
    rect(8.42, 7.60, 10.90, 11.50, "_Room", "STUDY")
    rect(4.52, 3.42, 10.90, 7.48, "_Room", "LIVING / DINING")
    rect(4.52, 0.10, 7.90, 3.30, "_Room", "KITCHEN")
    rect(8.02, 0.10, 9.30, 3.30, "_Room", "WASH UTILITY")
    rect(9.42, 0.10, 10.90, 3.30, "_Room", "FOYER")

    # Doors & openings
    door(10.95, 1.70, w=1.05, vertical=True)           # Main entry Foyer <-> Corridor
    door(10.10, 3.36, w=1.60, vertical=False, opening=True)  # Foyer <-> Living (wide opening)
    door(6.20, 3.36, w=0.90, vertical=False)           # Living <-> Kitchen
    door(7.96, 1.70, w=0.80, vertical=True)            # Kitchen <-> Wash Utility
    door(4.46, 3.80, w=0.90, vertical=True)            # Living <-> Master Bed
    door(1.40, 4.16, w=0.75, vertical=False)           # Master Bed <-> M. Toilet
    door(4.46, 5.15, w=0.75, vertical=True)            # Living <-> C. Toilet
    door(4.46, 6.85, w=0.90, vertical=True)            # Living <-> Bedroom 2
    door(6.40, 7.54, w=0.90, vertical=False)           # Living <-> Bedroom 3
    door(9.60, 7.54, w=0.90, vertical=False)           # Living <-> Study

    # Attached exterior balcony outside living/bedroom edge
    if balcony_side == "N":
        _add_rect(msp, ox + 4.5, oy + H + 0.05, ox + 10.5, oy + H + 2.05, "_Balcony")
        _add_label(msp, ox + 7.5, oy + H + 1.05, "BALCONY")
        _add_opening(msp, ox + 7.5, oy + H, width=2.2, vertical=False)
    elif balcony_side == "S":
        _add_rect(msp, ox + 4.5, oy - 2.05, ox + 10.5, oy - 0.05, "_Balcony")
        _add_label(msp, ox + 7.5, oy - 1.05, "BALCONY")
        _add_opening(msp, ox + 7.5, oy, width=2.2, vertical=False)
    elif balcony_side == "E":
        _add_rect(msp, ox + W + 0.05, oy + 3.5, ox + W + 2.05, oy + 8.5, "_Balcony")
        _add_label(msp, ox + W + 1.05, oy + 6.0, "BALCONY")
        _add_opening(msp, ox + W, oy + 6.0, width=2.2, vertical=True)
    elif balcony_side == "W":
        _add_rect(msp, ox - 2.05, oy + 3.5, ox - 0.05, oy + 8.5, "_Balcony")
        _add_label(msp, ox - 1.05, oy + 6.0, "BALCONY")
        _add_opening(msp, ox, oy + 6.0, width=2.2, vertical=True)

    return round(W * H, 2)


def generate_ambli_residency(out_dir: Path) -> Path:
    """Project 1: Ambli Residency — 4x corner 3BHK units, central twin-lift core."""
    proj = out_dir / "ambli_residency_3bhk"
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "docs").mkdir(exist_ok=True)

    doc = _new_predcr_doc()
    msp = doc.modelspace()

    # Gross floorplate: 28.0m x 24.4m = 683.2 m² (with balconies included in envelope)
    _add_rect(msp, 0.0, 0.0, 28.0, 24.4, "_Floor")
    _add_north_arrow(msp, 29.5, 22.5, north_angle_deg=0.0)

    # 4 corner 3BHK units positioned around central core (X: 11.2..16.8)
    # All 4 foyers cluster around the central lift lobby (Y: 8..16)
    # NW unit: x=0.2..11.2, y=12.6..24.2 (mirror_x=False, mirror_y=False -> Foyer at y=12.7..15.9 facing E!)
    c_nw = _build_3bhk_unit(msp, 0.2, 12.6, mirror_x=False, mirror_y=False, unit_label="3BHK-NW", balcony_side="W")
    # NE unit: x=16.8..27.8, y=12.6..24.2 (mirror_x=True, mirror_y=False -> Foyer at y=12.7..15.9 facing W!)
    c_ne = _build_3bhk_unit(msp, 16.8, 12.6, mirror_x=True, mirror_y=False, unit_label="3BHK-NE", balcony_side="E")
    # SW unit: x=0.2..11.2, y=0.2..11.8 (mirror_x=False, mirror_y=True -> Foyer at y=8.5..11.7 facing E!)
    c_sw = _build_3bhk_unit(msp, 0.2, 0.2, mirror_x=False, mirror_y=True, unit_label="3BHK-SW", balcony_side="W")
    # SE unit: x=16.8..27.8, y=0.2..11.8 (mirror_x=True, mirror_y=True -> Foyer at y=8.5..11.7 facing W!)
    c_se = _build_3bhk_unit(msp, 16.8, 0.2, mirror_x=True, mirror_y=True, unit_label="3BHK-SE", balcony_side="E")

    # Central core (X: 11.3..16.7, Y: 0.2..24.2)
    # Central lift lobby serving all 4 unit foyer entry doors cleanly
    _add_rect(msp, 11.3, 6.2, 16.7, 17.2, "_Passage")
    _add_label(msp, 14.0, 11.7, "LIFT LOBBY")

    # 2 Lifts
    _add_rect(msp, 11.5, 17.4, 13.8, 20.2, "_Lift")
    _add_label(msp, 12.65, 18.8, "LIFT 1")
    _add_rect(msp, 14.2, 17.4, 16.5, 20.2, "_Lift")
    _add_label(msp, 15.35, 18.8, "LIFT 2")

    # 2 Staircases (fire-compliant dual stair core)
    _add_rect(msp, 11.5, 20.4, 16.5, 24.0, "_Staircase")
    _add_label(msp, 14.0, 22.2, "STAIRCASE 1")
    _add_rect(msp, 11.5, 0.4, 16.5, 3.6, "_Staircase")
    _add_label(msp, 14.0, 2.0, "STAIRCASE 2")

    # 2 Wet/MEP Shafts
    _add_rect(msp, 11.5, 3.8, 13.8, 6.0, "_Shaft")
    _add_label(msp, 12.65, 4.9, "MEP SHAFT 1")
    _add_rect(msp, 14.2, 3.8, 16.5, 6.0, "_Shaft")
    _add_label(msp, 15.35, 4.9, "PLUMBING SHAFT 2")

    doc.saveas(str(proj / "typical_floor.dxf"))

    meta = {
        "project_id": "ambli_residency_2024",
        "name": "Ambli Residency",
        "city": "Ahmedabad",
        "micro_market": "Ambli-Bopal",
        "year": 2024,
        "typology": "residential_highrise",
        "developer": "Sabarmati Urban Infra",
        "architect": "Studio A+D Ahmedabad",
        "plot_area_sqm": 4200.0,
        "fsi_consumed": 2.7,
        "floors_count": 14,
        "north_angle_deg": 0.0,
        "dxf_profile": "predcr_gujarat",
        "declared_rera_carpet_by_unit": {
            "3BHK-NW": c_nw,
            "3BHK-NE": c_ne,
            "3BHK-SW": c_sw,
            "3BHK-SE": c_se,
        },
        "notes": (
            "14-storey twin-core 3BHK residential tower in Ambli-Bopal, Ahmedabad. "
            "4 corner apartments per floor with dual staircases, 2 high-speed Kone elevators, "
            "and 2-level basement parking. Pre-cast AAC block internal partitions (115mm)."
        ),
    }
    (proj / "project.yaml").write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf-8")
    (proj / "docs" / "rera_specification.txt").write_text(
        "RERA Registration: PR/GJ/AHMEDABAD/2024/00142\n"
        "Structure: RCC frame Seismic Zone III compliant with shear walls around lift core.\n"
        "Flooring: 800x800mm vitrified tiles in Living/Dining, laminated wooden flooring in Master Bedroom.\n"
        "Elevators: 2x Kone 13-passenger gearless elevators + 1 stretcher compliance.\n"
        "Waterproofing: Sunken slabs in all toilets with stacked wet-wall plumbing shafts.\n",
        encoding="utf-8",
    )
    return proj


def _build_2bhk_unit(
    msp,
    ox: float,
    oy: float,
    flip_y: bool,
    unit_label: str,
) -> float:
    """Build a compact 9.0m x 8.4m (75.6 m² carpet ≈ 814 sq ft) 2BHK unit."""
    W, H = 9.0, 8.4

    def ty(y: float) -> float:
        return oy + (H - y if flip_y else y)

    def rect(x0: float, y0: float, x1: float, y1: float, layer: str, label: str | None = None) -> None:
        ry0, ry1 = sorted([ty(y0), ty(y1)])
        _add_rect(msp, ox + x0, ry0, ox + x1, ry1, layer)
        if label:
            _add_label(msp, ox + (x0 + x1) / 2, (ry0 + ry1) / 2, label)

    def door(x: float, y: float, w: float = 0.9, vertical: bool = False, opening: bool = False) -> None:
        if opening:
            _add_opening(msp, ox + x, ty(y), width=w, vertical=vertical)
        else:
            _add_door(msp, ox + x, ty(y), width=w, vertical=vertical)

    rect(0.0, 0.0, W, H, "_UnitBUA")
    _add_label(msp, ox + 4.5, ty(2.1), unit_label, layer="_RoomText", height=0.40)

    # Bottom row (near corridor y=0): Foyer, Living/Dining, Kitchen
    rect(0.10, 0.10, 1.80, 2.20, "_Room", "FOYER")
    rect(1.92, 0.10, 6.20, 4.20, "_Room", "LIVING / DINING")
    rect(6.32, 0.10, 8.90, 3.20, "_Room", "KITCHEN")
    rect(6.32, 3.32, 8.90, 4.70, "_Room", "WASH UTILITY")

    # Top row (exterior wall y=H): Master Bedroom, M. Toilet, C. Toilet, Bedroom 2
    rect(0.10, 2.32, 1.80, 4.20, "_Room", "C. TOILET")
    rect(0.10, 4.32, 4.10, 8.30, "_Room", "M. BEDROOM")
    rect(4.22, 4.32, 5.70, 6.40, "_Room", "M. TOILET")
    rect(5.82, 4.82, 8.90, 8.30, "_Room", "BEDROOM 2")

    # Doors
    door(0.95, 0.05, w=1.0, vertical=False)              # Entry Foyer <-> Corridor
    door(1.86, 1.15, w=1.4, vertical=True, opening=True) # Foyer <-> Living
    door(6.26, 1.65, w=0.9, vertical=True)               # Living <-> Kitchen
    door(7.60, 3.26, w=0.8, vertical=False)              # Kitchen <-> Utility
    door(1.86, 3.25, w=0.75, vertical=True)              # Living <-> C. Toilet
    door(2.80, 4.26, w=0.9, vertical=False)              # Living <-> Master Bed
    door(4.16, 5.35, w=0.75, vertical=True)              # Master Bed <-> M. Toilet
    door(6.26, 5.60, w=0.9, vertical=True)               # Living <-> Bedroom 2

    # Exterior balcony on outer edge (y=H in local coords)
    if not flip_y:
        _add_rect(msp, ox + 1.5, oy + H + 0.05, ox + 5.5, oy + H + 1.45, "_Balcony")
        _add_label(msp, ox + 3.5, oy + H + 0.75, "BALCONY")
        _add_opening(msp, ox + 3.5, oy + H, width=1.8, vertical=False)
    else:
        _add_rect(msp, ox + 1.5, oy - 1.45, ox + 5.5, oy - 0.05, "_Balcony")
        _add_label(msp, ox + 3.5, oy - 0.75, "BALCONY")
        _add_opening(msp, ox + 3.5, oy, width=1.8, vertical=False)

    return round(W * H, 2)


def generate_bopal_heights(out_dir: Path) -> Path:
    """Project 2: Bopal Heights — 6x compact 2BHK double-loaded corridor plate (rotated 15° North)."""
    proj = out_dir / "bopal_heights_2bhk"
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "docs").mkdir(exist_ok=True)

    doc = _new_predcr_doc()
    msp = doc.modelspace()

    # Gross floorplate: 31.6m x 21.4m = 676.24 m²
    _add_rect(msp, 0.0, 0.0, 31.6, 21.4, "_Floor")
    _add_north_arrow(msp, 33.0, 19.5, north_angle_deg=15.0)

    # Double-loaded central corridor (X: 0.2..27.4, Y: 9.0..12.4 -> 3.4m wide)
    _add_rect(msp, 0.2, 9.0, 27.4, 12.4, "_Passage")
    _add_label(msp, 13.8, 10.7, "DOUBLE LOADED CORRIDOR")

    # End core block (X: 27.6..31.4, Y: 0.2..21.2)
    _add_rect(msp, 27.6, 12.6, 31.2, 16.0, "_Lift")
    _add_label(msp, 29.4, 14.3, "LIFT 1")
    _add_rect(msp, 27.6, 5.4, 31.2, 8.8, "_Staircase")
    _add_label(msp, 29.4, 7.1, "STAIRCASE 1")
    _add_rect(msp, 27.6, 9.0, 31.2, 12.4, "_Passage")
    _add_label(msp, 29.4, 10.7, "LIFT LOBBY")
    _add_rect(msp, 27.6, 16.2, 31.2, 18.8, "_Shaft")
    _add_label(msp, 29.4, 17.5, "SHAFT N")
    _add_rect(msp, 27.6, 2.6, 31.2, 5.2, "_Shaft")
    _add_label(msp, 29.4, 3.9, "SHAFT S")

    # 3 units on North side (y=12.5..20.9, flip_y=False -> entry faces South into corridor)
    # 3 units on South side (y=0.5..8.9, flip_y=True -> entry faces North into corridor)
    declared: dict[str, float] = {}
    for idx, x0 in enumerate([0.2, 9.3, 18.4], start=1):
        lbl_n = f"2BHK-N{idx}"
        declared[lbl_n] = _build_2bhk_unit(msp, x0, 12.5, flip_y=False, unit_label=lbl_n)
        lbl_s = f"2BHK-S{idx}"
        declared[lbl_s] = _build_2bhk_unit(msp, x0, 0.5, flip_y=True, unit_label=lbl_s)

    doc.saveas(str(proj / "typical_floor.dxf"))

    meta = {
        "project_id": "bopal_heights_2023",
        "name": "Bopal Heights",
        "city": "Ahmedabad",
        "micro_market": "South Bopal",
        "year": 2023,
        "typology": "residential_highrise",
        "developer": "Westgate Homes",
        "architect": "DesignAxis Associates",
        "plot_area_sqm": 3400.0,
        "fsi_consumed": 2.4,
        "floors_count": 12,
        "north_angle_deg": 15.0,
        "dxf_profile": "predcr_gujarat",
        "declared_rera_carpet_by_unit": declared,
        "notes": (
            "12-storey affordable 2BHK residential tower in South Bopal. "
            "Double-loaded corridor serving 6 units per floor with single lift + single fire stair core. "
            "Site rotated 15 degrees clockwise from true North."
        ),
    }
    (proj / "project.yaml").write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf-8")
    (proj / "docs" / "project_brief.txt").write_text(
        "Affordable 2BHK typology targeting first-time homebuyers in South Bopal.\n"
        "Lessons learned: 6 units per single lift causes peak morning waiting times; "
        "recommend 2 lifts for future 12+ storey projects.\n",
        encoding="utf-8",
    )
    return proj


def _build_4bhk_unit(msp, ox: float, oy: float, mirror_x: bool, unit_label: str) -> float:
    """Build a luxury 11.4m x 19.2m (218.88 m² carpet ≈ 2,356 sq ft) 4BHK floor-through unit."""
    W, H = 11.4, 19.2

    def tx(x: float) -> float:
        return ox + (W - x if mirror_x else x)

    def rect(x0: float, y0: float, x1: float, y1: float, layer: str, label: str | None = None) -> None:
        rx0, rx1 = sorted([tx(x0), tx(x1)])
        _add_rect(msp, rx0, oy + y0, rx1, oy + y1, layer)
        if label:
            _add_label(msp, (rx0 + rx1) / 2, oy + (y0 + y1) / 2, label)

    def door(x: float, y: float, w: float = 0.9, vertical: bool = False, opening: bool = False) -> None:
        if opening:
            _add_opening(msp, tx(x), oy + y, width=w, vertical=vertical)
        else:
            _add_door(msp, tx(x), oy + y, width=w, vertical=vertical)

    rect(0.0, 0.0, W, H, "_UnitBUA")
    _add_label(msp, tx(5.7), oy + 9.6, unit_label, layer="_RoomText", height=0.50)

    # Bottom band (y=0.10..5.20): Master Bedroom (SW on East wing / SE on West wing), M. Toilet, Kitchen (SE on East wing!), Utility
    rect(0.10, 0.10, 5.30, 5.20, "_Room", "M. BEDROOM")
    rect(5.42, 0.10, 7.60, 3.20, "_Room", "M. TOILET")
    rect(5.42, 3.32, 7.60, 5.20, "_Room", "STORE")
    rect(7.72, 0.10, 11.30, 3.80, "_Room", "KITCHEN")
    rect(7.72, 3.92, 11.30, 5.60, "_Room", "WASH UTILITY")

    # Middle band (y=5.32..13.50): Living/Dining, Private Foyer, Powder Toilet, Bedroom 2
    rect(0.10, 5.32, 2.30, 8.60, "_Room", "FOYER")
    rect(2.42, 5.32, 7.60, 13.50, "_Room", "LIVING / DINING")
    rect(0.10, 8.72, 2.30, 11.00, "_Room", "C. TOILET")
    rect(0.10, 11.12, 2.30, 13.50, "_Room", "POOJA")
    rect(7.72, 5.72, 11.30, 9.80, "_Room", "BEDROOM 2")
    rect(7.72, 9.92, 11.30, 13.50, "_Room", "DINING")

    # Top band (y=13.62..19.10): Bedroom 3, Toilet 3, Bedroom 4, Toilet 4
    rect(0.10, 13.62, 4.30, 19.10, "_Room", "BEDROOM 3")
    rect(4.42, 13.62, 6.20, 16.50, "_Room", "TOILET 3")
    rect(4.42, 16.62, 6.20, 19.10, "_Room", "TOILET 4")
    rect(6.32, 13.62, 11.30, 19.10, "_Room", "BEDROOM 4")

    # Doors (Note: Foyer is at x=0.10 -> inner core edge when mirror_x=False, so entry faces West/East!)
    door(0.05, 7.0, w=1.15, vertical=True)               # Entry Foyer <-> Core Lobby
    door(2.36, 7.0, w=1.80, vertical=True, opening=True) # Foyer <-> Living
    door(4.20, 5.26, w=0.95, vertical=False)             # Living <-> Master Bed
    door(5.36, 1.80, w=0.80, vertical=True)              # Master Bed <-> M. Toilet
    door(7.66, 2.20, w=0.95, vertical=True)              # Living/Corridor <-> Kitchen
    door(9.50, 3.86, w=0.80, vertical=False)             # Kitchen <-> Utility
    door(7.66, 7.80, w=0.90, vertical=True)              # Living <-> Bedroom 2
    door(7.66, 11.50, w=2.00, vertical=True, opening=True) # Living <-> Dining
    door(2.36, 9.80, w=0.75, vertical=True)              # Living <-> C. Toilet
    door(3.40, 13.56, w=0.90, vertical=False)            # Living <-> Bedroom 3
    door(4.36, 15.00, w=0.75, vertical=True)             # Bedroom 3 <-> Toilet 3
    door(7.20, 13.56, w=0.90, vertical=False)            # Living <-> Bedroom 4
    door(6.26, 17.80, w=0.75, vertical=True)             # Bedroom 4 <-> Toilet 4

    # Large north balcony attached to top edge
    _add_rect(msp, ox + 2.5, oy + H + 0.05, ox + 9.0, oy + H + 2.25, "_Balcony")
    _add_label(msp, ox + 5.75, oy + H + 1.15, "DECK BALCONY")
    _add_opening(msp, ox + 5.75, oy + H, width=2.8, vertical=False)

    return round(W * H, 2)


def generate_sg_highway_luxury(out_dir: Path) -> Path:
    """Project 3: SG Highway Sky Residences — 2x luxury 4BHK floor-through units, high efficiency."""
    proj = out_dir / "sg_highway_4bhk"
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "docs").mkdir(exist_ok=True)

    doc = _new_predcr_doc()
    msp = doc.modelspace()

    # Gross floorplate: 28.4m x 20.0m = 568.0 m²
    _add_rect(msp, 0.0, 0.0, 28.4, 20.0, "_Floor")
    _add_north_arrow(msp, 29.8, 18.5, north_angle_deg=0.0)

    # Central luxury core (X: 11.8..16.6, Y: 0.4..19.6)
    _add_rect(msp, 11.8, 5.8, 16.6, 13.2, "_Passage")
    _add_label(msp, 14.2, 9.5, "PRIVATE LIFT FOYER")

    _add_rect(msp, 12.0, 13.4, 14.1, 16.0, "_Lift")
    _add_label(msp, 13.05, 14.7, "LIFT 1")
    _add_rect(msp, 14.3, 13.4, 16.4, 16.0, "_Lift")
    _add_label(msp, 15.35, 14.7, "LIFT 2")

    _add_rect(msp, 12.0, 16.2, 16.4, 19.4, "_Staircase")
    _add_label(msp, 14.2, 17.8, "STAIRCASE 1")
    _add_rect(msp, 12.0, 0.6, 16.4, 3.6, "_Staircase")
    _add_label(msp, 14.2, 2.1, "STAIRCASE 2")

    _add_rect(msp, 12.0, 3.8, 16.4, 5.6, "_Shaft")
    _add_label(msp, 14.2, 4.7, "SERVICE SHAFT")

    # West wing (4BHK-W, mirror_x=True so Foyer is at x=11.6 touching lobby -> entry faces E!)
    c_w = _build_4bhk_unit(msp, 0.2, 0.4, mirror_x=True, unit_label="4BHK-W")
    # East wing (4BHK-E, mirror_x=False so Foyer is at x=16.8 touching lobby, Kitchen SE, M.Bed SW, zero West bedrooms!)
    c_e = _build_4bhk_unit(msp, 16.8, 0.4, mirror_x=False, unit_label="4BHK-E")

    doc.saveas(str(proj / "typical_floor.dxf"))

    meta = {
        "project_id": "sg_highway_sky_2025",
        "name": "SG Highway Sky Residences",
        "city": "Ahmedabad",
        "micro_market": "SG Highway",
        "year": 2025,
        "typology": "residential_highrise",
        "developer": "Vanguard Realty",
        "architect": "Atelier Gujarat",
        "plot_area_sqm": 5800.0,
        "fsi_consumed": 3.6,
        "floors_count": 22,
        "north_angle_deg": 0.0,
        "dxf_profile": "predcr_gujarat",
        "declared_rera_carpet_by_unit": {
            "4BHK-W": c_w,
            "4BHK-E": c_e,
        },
        "notes": (
            "22-storey ultra-luxury 4BHK floor-through tower on SG Highway. "
            "Only 2 residences per floor sharing 2 private high-speed elevators (1.0 units/lift), "
            "VRV air-conditioning, 3.35m floor-to-floor height, and Vastu-compliant East wing layout."
        ),
    }
    (proj / "project.yaml").write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf-8")
    (proj / "docs" / "spec_highlights.txt").write_text(
        "Luxury Spec Highlights:\n"
        "- Italian marble flooring across Living, Dining, and Foyer.\n"
        "- Double-glazed DGU facade minimizing solar heat gain on West elevations.\n"
        "- Dedicated service elevator and separate staff entry corridor.\n",
        encoding="utf-8",
    )
    return proj


def generate_all_demo_dxfs(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    return [
        generate_ambli_residency(out_dir),
        generate_bopal_heights(out_dir),
        generate_sg_highway_luxury(out_dir),
    ]


if __name__ == "__main__":
    target = Path(__file__).resolve().parent / "demo_portfolio"
    created = generate_all_demo_dxfs(target)
    for p in created:
        print(f"Generated {p}")
