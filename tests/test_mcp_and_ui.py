"""Contract & security tests for the 5 generalized MCP tools, 4 playbooks, Shapely sandbox, plugin bundle, and Astryx Home UI."""

from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path

from fastapi.testclient import TestClient

from estaite.compiler import ingest_portfolio, init_demo_portfolio
from estaite.mcp_server.server import build_mcp_server
from estaite.web.app import create_app


def _build_demo_compiled(tmp_path: Path) -> Path:
    demo_dir = tmp_path / "demo"
    compiled_dir = tmp_path / "compiled"
    init_demo_portfolio(demo_dir)
    ingest_portfolio(demo_dir, out_dir=compiled_dir)
    return compiled_dir


def test_mcp_server_5_general_tools_and_4_playbooks(tmp_path: Path) -> None:
    compiled_dir = _build_demo_compiled(tmp_path)
    mcp = build_mcp_server(compiled_dir)

    async def _exercise() -> None:
        # Verify 5 generalized tools
        tools = await mcp.list_tools()
        names = {t.name for t in tools}
        assert names == {
            "inspect_schema",
            "query_portfolio_sql",
            "run_geometry_check",
            "get_unit_context",
            "get_visual",
        }

        # Verify 4 built-in workflow playbooks (MCP prompts)
        prompts = await mcp.list_prompts()
        prompt_names = {p.name for p in prompts}
        assert prompt_names == {
            "underwriting_benchmark",
            "vastu_and_sun_audit",
            "spatial_compliance_check",
            "unit_deep_dive",
        }

        # 1. inspect_schema
        r_schema = await mcp.call_tool("inspect_schema", {})
        assert not r_schema.is_error
        schema_data = r_schema.structured_content
        assert len(schema_data["projects"]) == 5
        assert "units" in schema_data["tables"]
        assert "documents_fts" in schema_data["tables"]
        assert schema_data["verification"]["total_projects"] == 5

        # 2. query_portfolio_sql (batched SELECT + FTS5 search)
        r_sql = await mcp.call_tool(
            "query_portfolio_sql",
            {
                "queries": {
                    "top_3bhk": (
                        "SELECT u.unit_id, u.label, u.unit_carpet_sqft, u.loading_pct "
                        "FROM units u JOIN projects p ON u.project_id = p.project_id "
                        "WHERE u.bhk = 3 AND p.qa_status != 'FAIL' ORDER BY u.loading_pct ASC"
                    ),
                    "marble_notes": (
                        "SELECT project_id, source_file FROM documents_fts "
                        "WHERE documents_fts MATCH '\"Italian\" AND \"marble\"'"
                    ),
                }
            },
        )
        sql_res = r_sql.structured_content["results"]
        assert sql_res["top_3bhk"]["row_count"] == 4
        assert sql_res["marble_notes"]["row_count"] >= 1
        assert sql_res["marble_notes"]["rows"][0]["project_id"] == "sg_highway_sky_2025"

        # 2b. SQL read-only security guard rejects write/DDL attempts
        r_bad_sql = await mcp.call_tool(
            "query_portfolio_sql",
            {"sql": "DELETE FROM projects"},
        )
        assert "error" in r_bad_sql.structured_content

        # 3. run_geometry_check (wet-wall shaft distance + exterior daylight ratio)
        r_geom = await mcp.call_tool(
            "run_geometry_check",
            {
                "project_id": "ambli_residency_2024",
                "code": (
                    "shafts = core_by_type('shaft')\n"
                    "toilets = rooms_by_role('toilet')\n"
                    "result = {\n"
                    "  'shafts': len(shafts),\n"
                    "  'toilets': len(toilets),\n"
                    "  'max_shaft_dist_m': max(nearest(t, shafts)['distance_m'] for t in toilets),\n"
                    "  'u0_facade_m': exterior_wall_length_m(units[0]),\n"
                    "}"
                ),
            },
        )
        g_data = r_geom.structured_content
        assert "error" not in g_data
        assert g_data["result"]["shafts"] == 2
        assert g_data["result"]["toilets"] == 8
        assert g_data["result"]["max_shaft_dist_m"] > 0
        assert g_data["result"]["u0_facade_m"] > 10.0
        assert g_data["verification"]["qa_status"] == "PASS"

        # 3b. Sandbox security guard blocks imports & dunder access
        r_bad_geom = await mcp.call_tool(
            "run_geometry_check",
            {"project_id": "ambli_residency_2024", "code": "import os\nresult = os.getcwd()"},
        )
        assert "error" in r_bad_geom.structured_content

        r_dunder = await mcp.call_tool(
            "run_geometry_check",
            {"project_id": "ambli_residency_2024", "code": "result = ().__class__.__mro__"},
        )
        assert "error" in r_dunder.structured_content

        # 4. get_unit_context
        r_unit = await mcp.call_tool(
            "get_unit_context",
            {"project_id": "ambli_residency_2024", "unit_label": "3BHK-NW"},
        )
        u_data = r_unit.structured_content
        assert u_data["label"] == "3BHK-NW"
        assert "graph LR" in u_data["topology_mermaid"]
        assert "verification" in u_data

        # 5. get_visual -> verify native PNG bytes
        r_vis = await mcp.call_tool("get_visual", {"project_id": "ambli_residency_2024"})
        img_blocks = [b for b in r_vis.content if getattr(b, "type", None) == "image"]
        assert len(img_blocks) == 1
        raw_png = base64.b64decode(img_blocks[0].data)
        assert raw_png[:8] == b"\x89PNG\r\n\x1a\n"

    asyncio.run(_exercise())


def test_plugin_bundle_manifest_and_skills() -> None:
    plugin_root = Path(__file__).resolve().parents[1] / "plugin"
    manifest = json.loads((plugin_root / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "estaite"
    assert len(manifest["suggestedPrompts"]) == 3
    assert (plugin_root / manifest["logo"]).is_file()
    assert (plugin_root / "rules" / "AGENTS.md").is_file()
    assert (plugin_root / "mcp_config.json").is_file()
    for skill in ("portfolio-benchmarking", "spatial-geometry-audit", "vastu-and-layout-review"):
        assert (plugin_root / "skills" / skill / "SKILL.md").is_file()


def test_home_ui_api_and_html(tmp_path: Path) -> None:
    compiled_dir = _build_demo_compiled(tmp_path)
    app = create_app(compiled_dir=compiled_dir)
    client = TestClient(app)

    # Home UI HTML (Astryx React 19 SPA)
    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "estaite — Spatial Portfolio Platform" in r_home.text
    assert "/assets/" in r_home.text

    # Overview API
    r_ov = client.get("/api/overview")
    assert r_ov.status_code == 200
    ov = r_ov.json()
    assert ov["projects_count"] == 5
    assert ov["units_count"] > 10

    # MCP config API
    r_mcp = client.get("/api/mcp/config")
    assert r_mcp.status_code == 200
    assert len(r_mcp.json()["tools"]) == 5
    assert len(r_mcp.json()["playbooks"]) == 4

    # Profiles API
    r_prof = client.get("/api/profiles")
    assert r_prof.status_code == 200
    prof_names = {p["profile_name"] for p in r_prof.json()}
    assert "predcr_gujarat" in prof_names

    # Units & Dossier API
    r_units = client.get("/api/units?bhk=3&corner_only=true")
    assert r_units.status_code == 200
    units = r_units.json()
    assert len(units) == 4
    uid = units[0]["unit_id"]
    fid = units[0]["floor_id"]

    r_dos = client.get(f"/api/units/{uid}")
    assert r_dos.status_code == 200
    assert "topology_mermaid" in r_dos.json()

    # Floor QA PNG image endpoint
    r_img = client.get(f"/api/floors/{fid}/image")
    assert r_img.status_code == 200
    assert r_img.headers["content-type"] == "image/png"
    assert r_img.content[:8] == b"\x89PNG\r\n\x1a\n"

    # Static report export endpoint
    r_rep = client.get("/api/report/export")
    assert r_rep.status_code == 200
    assert "data:image/png;base64," in r_rep.text
