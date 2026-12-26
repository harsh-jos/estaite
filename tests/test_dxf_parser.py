"""Golden tests for the structured DXF parser (PreDCR Gujarat + INSERT doors)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import ezdxf

from estaite.geometry.qa import evaluate_project_qa
from estaite.models.ir import ProjectIR
from estaite.parsers.dxf_parser import DXFParser
from estaite.parsers.sidecar_parser import load_project_metadata


def _load_demo_gen():
    script = Path(__file__).resolve().parents[1] / "examples" / "generate_demo_dxf.py"
    spec = importlib.util.spec_from_file_location("generate_demo_dxf", script)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_predcr_demo_towers_golden(tmp_path: Path) -> None:
    gen = _load_demo_gen()
    dirs = gen.generate_all_demo_dxfs(tmp_path)
    parser = DXFParser("predcr_gujarat")

    results = {}
    for d in dirs:
        meta = load_project_metadata(d)
        bldg, warns = parser.parse(d / "typical_floor.dxf", meta.project_id or d.name, meta)
        pir = ProjectIR(project_id=meta.project_id or d.name, name=meta.name or d.name, buildings=[bldg], qa_warnings=warns)
        evaluate_project_qa(pir)
        results[pir.project_id] = pir

    # 1. Ambli Residency (4x corner 3BHK, 0% RERA delta, PASS)
    ambli = results["ambli_residency_2024"]
    assert ambli.qa_status == "PASS"
    fp = ambli.buildings[0].floorplates[0]
    assert fp.units_count == 4
    assert fp.lifts_count == 2
    assert fp.staircases_count == 2
    assert 70.0 <= fp.floor_efficiency_pct <= 78.0
    for u in fp.units:
        assert u.bhk == 3
        assert u.is_corner_unit is True
        assert abs(u.unit_carpet_sqm - 127.6) < 0.1
        assert u.rera_delta_pct == 0.0
        edge_types = {a.edge_type for a in u.adjacencies}
        assert "door" in edge_types
        assert "opening" in edge_types
    entries = {u.label: u.entry_facing for u in fp.units}
    assert entries["3BHK-NW"] == "E"
    assert entries["3BHK-SW"] == "E"
    assert entries["3BHK-NE"] == "W"
    assert entries["3BHK-SE"] == "W"

    # 2. Bopal Heights (6x compact 2BHK, rotated 15° North, double-loaded corridor)
    bopal = results["bopal_heights_2023"]
    assert bopal.qa_status == "PASS"
    fp2 = bopal.buildings[0].floorplates[0]
    assert fp2.units_count == 6
    assert fp2.lifts_count == 1
    assert fp2.north_angle_deg == 15.0
    assert fp2.corridor_ratio_pct > fp.corridor_ratio_pct
    assert all(u.bhk == 2 for u in fp2.units)

    # 3. SG Highway Luxury (2x 4BHK, high efficiency, 1.0 units/lift)
    sg = results["sg_highway_sky_2025"]
    assert sg.qa_status == "PASS"
    fp3 = sg.buildings[0].floorplates[0]
    assert fp3.units_count == 2
    assert fp3.units_per_lift == 1.0
    assert fp3.floor_efficiency_pct > fp2.floor_efficiency_pct
    east_unit = next(u for u in fp3.units if u.label == "4BHK-E")
    assert east_unit.bhk == 4
    assert not any(r.has_west_exposure for r in east_unit.rooms if r.role in ("master_bedroom", "bedroom"))


def test_dxf_insert_door_block_explosion(tmp_path: Path) -> None:
    """Verify INSERT block references on _Door layer are exploded via virtual_entities()."""
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()

    blk = doc.blocks.new("DOOR_900")
    blk.add_line((0, 0), (0, 0.9), dxfattribs={"layer": "_Door"})
    blk.add_arc((0, 0), radius=0.9, start_angle=0, end_angle=90, dxfattribs={"layer": "_Door"})

    msp.add_lwpolyline([(0, 0), (10, 0), (10, 6), (0, 6)], close=True, dxfattribs={"layer": "_Floor"})
    msp.add_lwpolyline([(0, 0), (10, 0), (10, 6), (0, 6)], close=True, dxfattribs={"layer": "_UnitBUA"})
    msp.add_lwpolyline([(0.1, 0.1), (4.9, 0.1), (4.9, 5.9), (0.1, 5.9)], close=True, dxfattribs={"layer": "_Room"})
    msp.add_lwpolyline([(5.1, 0.1), (9.9, 0.1), (9.9, 5.9), (5.1, 5.9)], close=True, dxfattribs={"layer": "_Room"})
    msp.add_text("LIVING", dxfattribs={"layer": "_RoomText", "insert": (2.5, 3.0)})
    msp.add_text("BEDROOM", dxfattribs={"layer": "_RoomText", "insert": (7.5, 3.0)})
    msp.add_blockref("DOOR_900", (5.0, 2.5), dxfattribs={"layer": "_Door"})

    dxf_path = tmp_path / "insert_door.dxf"
    doc.saveas(str(dxf_path))

    bldg, _ = DXFParser("predcr_gujarat").parse(dxf_path, "ins_test")
    unit = bldg.floorplates[0].units[0]
    assert any(a.edge_type == "door" for a in unit.adjacencies)
