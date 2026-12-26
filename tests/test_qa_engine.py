"""Fault-injection tests for the QA validation engine."""

from __future__ import annotations

from pathlib import Path

import ezdxf

from estaite.geometry.qa import evaluate_project_qa
from estaite.models.ir import ProjectIR, ProjectMetadata
from estaite.parsers.dxf_parser import DXFParser


def test_qa_fault_injection_unclosed_unlabeled_and_overlap(tmp_path: Path) -> None:
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()

    msp.add_lwpolyline([(0, 0), (12, 0), (12, 10), (0, 10)], close=True, dxfattribs={"layer": "_Floor"})
    msp.add_lwpolyline([(0, 0), (12, 0), (12, 10), (0, 10)], close=True, dxfattribs={"layer": "_UnitBUA"})

    # 1. Two heavily overlapping rooms (>5% overlap -> FAIL OVERLAPPING_ROOMS)
    msp.add_lwpolyline([(0.5, 0.5), (6.0, 0.5), (6.0, 5.0), (0.5, 5.0)], close=True, dxfattribs={"layer": "_Room"})
    msp.add_lwpolyline([(4.0, 0.5), (9.0, 0.5), (9.0, 5.0), (4.0, 5.0)], close=True, dxfattribs={"layer": "_Room"})
    msp.add_text("LIVING", dxfattribs={"layer": "_RoomText", "insert": (2.0, 2.5)})
    # Second room deliberately left UNLABELED -> WARN UNLABELED_ROOM

    # 2. Extreme skinny habitable room (aspect ratio > 3.5 -> WARN SUSPECT_ASPECT_RATIO)
    msp.add_lwpolyline([(0.5, 6.0), (11.5, 6.0), (11.5, 8.0), (0.5, 8.0)], close=True, dxfattribs={"layer": "_Room"})
    msp.add_text("BEDROOM", dxfattribs={"layer": "_RoomText", "insert": (6.0, 7.0)})

    # 3. Unclosed polyline on _Room layer (gap = 2.0m > 0.02m -> WARN UNCLOSED_POLYLINE)
    msp.add_lwpolyline([(1, 8.5), (4, 8.5), (4, 9.8), (1, 9.8)], close=False, dxfattribs={"layer": "_Room"})

    dxf_path = tmp_path / "faulty.dxf"
    doc.saveas(str(dxf_path))

    meta = ProjectMetadata(declared_rera_carpet_by_unit={"Unit-1": 100.0})  # computed 120m² -> +20% RERA FAIL
    bldg, warns = DXFParser("predcr_gujarat").parse(dxf_path, "faulty", metadata=meta)
    pir = ProjectIR(project_id="faulty", name="Faulty Tower", buildings=[bldg], qa_warnings=warns)
    evaluate_project_qa(pir)

    codes = {w.code for w in pir.qa_warnings}
    assert pir.qa_status == "FAIL"
    assert "OVERLAPPING_ROOMS" in codes
    assert "UNLABELED_ROOM" in codes
    assert "UNCLOSED_POLYLINE" in codes
    assert "SUSPECT_ASPECT_RATIO" in codes
    assert "RERA_DELTA_FAIL" in codes
    assert "ASSUMED_NORTH_UP" in codes


def test_qa_suspect_drawing_units(tmp_path: Path) -> None:
    """Rooms drawn in feet but declared unitless/meters produce >100 m² bedrooms -> SUSPECT_DRAWING_UNITS."""
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 0  # Unitless -> falls back to meters
    msp = doc.modelspace()

    # 14ft x 12ft bedroom treated as 14m x 12m = 168 m²!
    msp.add_lwpolyline([(0, 0), (14, 0), (14, 12), (0, 12)], close=True, dxfattribs={"layer": "_Floor"})
    msp.add_lwpolyline([(0, 0), (14, 0), (14, 12), (0, 12)], close=True, dxfattribs={"layer": "_UnitBUA"})
    msp.add_lwpolyline([(0.1, 0.1), (13.9, 0.1), (13.9, 11.9), (0.1, 11.9)], close=True, dxfattribs={"layer": "_Room"})
    msp.add_text("M. BEDROOM", dxfattribs={"layer": "_RoomText", "insert": (7, 6)})

    dxf_path = tmp_path / "units_bug.dxf"
    doc.saveas(str(dxf_path))

    bldg, warns = DXFParser("predcr_gujarat").parse(dxf_path, "units_bug")
    pir = ProjectIR(project_id="units_bug", name="Units Bug", buildings=[bldg], qa_warnings=warns)
    evaluate_project_qa(pir)

    assert any(w.code == "SUSPECT_DRAWING_UNITS" for w in pir.qa_warnings)
