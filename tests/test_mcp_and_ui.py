"""Contract tests for all 7 MCP tools and the FastAPI Platform Home UI."""

from __future__ import annotations

import asyncio
import base64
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


def test_mcp_server_all_7_tools(tmp_path: Path) -> None:
    compiled_dir = _build_demo_compiled(tmp_path)
    mcp = build_mcp_server(compiled_dir)

    async def _exercise() -> None:
        tools = await mcp.list_tools()
        names = {t.name for t in tools}
        expected = {
            "list_projects",
            "search_units",
            "benchmark_efficiency",
            "compare_floorplates",
            "get_unit_dossier",
            "get_floor_visual",
            "search_notes",
        }
        assert expected == names

        # 1. list_projects
        r1 = await mcp.call_tool("list_projects", {"city": "Ahmedabad"})
        assert not r1.is_error
        assert len(r1.structured_content["result"]) == 3

        # 2. search_units
        r2 = await mcp.call_tool("search_units", {"bhk": 3, "corner_only": True})
        units = r2.structured_content["result"]
        assert len(units) == 4
        unit_id = units[0]["unit_id"]
        floor_id = units[0]["floor_id"]

        # 3. benchmark_efficiency
        r3 = await mcp.call_tool("benchmark_efficiency", {"group_by": "bhk"})
        assert len(r3.structured_content["groups"]) >= 3

        # 4. compare_floorplates
        r4 = await mcp.call_tool(
            "compare_floorplates",
            {"project_ids": ["ambli_residency_2024", "bopal_heights_2023"]},
        )
        assert r4.structured_content["compared_count"] == 2

        # 5. get_unit_dossier
        r5 = await mcp.call_tool("get_unit_dossier", {"unit_id": unit_id})
        assert "graph LR" in r5.structured_content["topology_mermaid"]

        # 6. get_floor_visual -> verify real PNG bytes
        r6 = await mcp.call_tool("get_floor_visual", {"floor_id": floor_id})
        img_blocks = [b for b in r6.content if getattr(b, "type", None) == "image"]
        assert len(img_blocks) == 1
        raw_png = base64.b64decode(img_blocks[0].data)
        assert raw_png[:8] == b"\x89PNG\r\n\x1a\n"

        # 7. search_notes
        r7 = await mcp.call_tool("search_notes", {"query": "Italian marble"})
        assert len(r7.structured_content["result"]) >= 1
        assert r7.structured_content["result"][0]["project_id"] == "sg_highway_sky_2025"

    asyncio.run(_exercise())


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
    assert len(r_mcp.json()["tools"]) == 7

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
