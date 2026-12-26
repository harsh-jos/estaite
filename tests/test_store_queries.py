"""Tests for SQLite + FTS5 portfolio store, query engine, and static HTML dashboard."""

from __future__ import annotations

from pathlib import Path

from estaite.compiler import ingest_portfolio, init_demo_portfolio
from estaite.renderers.html_report import generate_static_html_report
from estaite.store.queries import PortfolioQueryEngine


def test_full_portfolio_ingest_queries_and_html_report(tmp_path: Path) -> None:
    demo_dir = tmp_path / "demo"
    compiled_dir = tmp_path / "compiled"

    init_demo_portfolio(demo_dir)
    compiled = ingest_portfolio(demo_dir, out_dir=compiled_dir)
    assert len(compiled) == 5  # 3 PreDCR DXF + 2 Real IFC4

    # Verify derived files on disk for every project
    for p in compiled:
        pdir = compiled_dir / p.project_id
        assert (pdir / "building.json").is_file()
        assert (pdir / "summary.md").is_file()
        assert (pdir / "topology.mmd").is_file()
        assert any(pdir.glob("floor_*_qa.png"))

    engine = PortfolioQueryEngine(compiled_dir)

    # list_projects
    all_projs = engine.list_projects()
    assert len(all_projs) == 5
    ahm_projs = engine.list_projects(city="Ahmedabad")
    assert len(ahm_projs) == 3

    # search_units: 3BHK between 1200 and 1500 sq ft
    units_3bhk = engine.search_units(bhk=3, min_carpet_sqft=1200, max_carpet_sqft=1500)
    assert len(units_3bhk) == 4
    assert all(u["project_id"] == "ambli_residency_2024" for u in units_3bhk)

    # search_units: exclude_west_bedrooms on 4BHK
    no_west_4bhk = engine.search_units(bhk=4, exclude_west_bedrooms=True)
    assert len(no_west_4bhk) == 1
    assert no_west_4bhk[0]["label"] == "4BHK-E"

    # benchmark_efficiency
    bench = engine.benchmark_efficiency(group_by="project")
    assert bench["portfolio_summary"]["typical_floorplates"] == 5
    assert bench["outliers"]["highest_efficiency"] is not None

    # compare_floorplates
    cmp_res = engine.compare_floorplates(["ambli_residency_2024", "bopal_heights_2023", "sg_highway_sky_2025"])
    assert cmp_res["compared_count"] == 3

    # get_unit_dossier
    uid = units_3bhk[0]["unit_id"]
    dossier = engine.get_unit_dossier(uid)
    assert dossier is not None
    assert len(dossier["rooms"]) >= 12
    assert "graph LR" in dossier["topology_mermaid"]

    # search_notes (FTS5)
    hits = engine.search_notes("Kone")
    assert len(hits) >= 1
    assert hits[0]["project_id"] == "ambli_residency_2024"

    # Static HTML report
    report_path = compiled_dir / "report.html"
    generate_static_html_report(compiled_dir, report_path)
    html = report_path.read_text(encoding="utf-8")
    assert "estaite — Portfolio Spatial Comparison Report" in html
    assert "data:image/png;base64," in html
    assert "Ambli Residency" in html
