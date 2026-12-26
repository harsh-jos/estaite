"""Golden tests for the IFC parser on real open-source ArchiCAD IFC4 buildings + missing-IfcSpace negative test."""

from __future__ import annotations

from pathlib import Path

import ifcopenshell

from estaite.geometry.qa import evaluate_project_qa
from estaite.models.ir import ProjectIR
from estaite.parsers.ifc_parser import IFCParser

REAL_IFC_DIR = Path(__file__).resolve().parents[1] / "examples" / "real_ifc"


def test_real_ifc_fzk_haus() -> None:
    ifc_path = REAL_IFC_DIR / "AC20-FZK-Haus.ifc"
    assert ifc_path.is_file()

    bldg, warns = IFCParser().parse(ifc_path, "fzk_haus")
    assert bldg.name == "FZK-Haus"
    assert bldg.north_angle_deg == 50.0
    assert len(bldg.floorplates) == 2

    eg = next(fp for fp in bldg.floorplates if fp.level_label == "Erdgeschoss")
    assert eg.is_typical is True
    assert eg.units_count == 1
    rooms = eg.units[0].rooms
    assert len(rooms) == 6
    roles = {r.role for r in rooms}
    assert {"bedroom", "living", "kitchen", "toilet"}.issubset(roles)
    # Cross-check exact ArchiCAD Schlafzimmer area (22.0725 m²)
    bed = next(r for r in rooms if "schlaf" in r.raw_label.lower())
    assert abs(bed.area_sqm - 22.07) < 0.2
    assert any(a.edge_type == "door" for a in eg.units[0].adjacencies)


def test_real_ifc_smiley_west_multi_unit() -> None:
    ifc_path = REAL_IFC_DIR / "AC-20-Smiley-West-10-Bldg.ifc"
    assert ifc_path.is_file()

    bldg, _ = IFCParser().parse(ifc_path, "smiley_west")
    assert len(bldg.floorplates) == 4
    eg = next(fp for fp in bldg.floorplates if fp.level_label == "EG")
    assert 450.0 <= eg.gross_area_sqm <= 520.0
    assert 60.0 <= eg.floor_efficiency_pct <= 90.0
    assert eg.units_count >= 5


def test_ifc_missing_ifcspace_fails_cleanly(tmp_path: Path) -> None:
    """An IFC file with zero IfcSpace entities must emit FAIL + MISSING_IFCSPACE."""
    model = ifcopenshell.file(schema="IFC4")
    proj = model.create_entity("IfcProject", GlobalId=ifcopenshell.guid.new(), Name="EmptyProj")
    bldg = model.create_entity("IfcBuilding", GlobalId=ifcopenshell.guid.new(), Name="NoSpacesTower")
    model.create_entity(
        "IfcRelAggregates",
        GlobalId=ifcopenshell.guid.new(),
        RelatingObject=proj,
        RelatedObjects=[bldg],
    )
    out_ifc = tmp_path / "no_spaces.ifc"
    model.write(str(out_ifc))

    bldg_ir, warns = IFCParser().parse(out_ifc, "no_spaces")
    pir = ProjectIR(project_id="no_spaces", name="No Spaces", buildings=[bldg_ir], qa_warnings=warns)
    evaluate_project_qa(pir)

    assert pir.qa_status == "FAIL"
    assert any(w.code == "MISSING_IFCSPACE" and w.severity == "FAIL" for w in pir.qa_warnings)
