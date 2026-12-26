"""Portfolio MCP Server exposing 7 deterministic spatial benchmarking & precedent tools."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from typing import Any, Literal

import mcp.types as mcp_types
from mcp.server.mcpserver import MCPServer

from estaite.store.queries import PortfolioQueryEngine


def build_mcp_server(compiled_dir: Path) -> MCPServer:
    """Create and configure an MCPServer bound to a compiled portfolio directory."""
    compiled_path = Path(compiled_dir).resolve()
    engine = PortfolioQueryEngine(compiled_path)

    mcp = MCPServer(
        name="estaite",
        instructions=(
            "Portfolio Spatial Intelligence MCP Server. Query verified architectural CAD/BIM metrics "
            "(carpet areas, loading %, core ratios, Vastu quadrants, room adjacencies, and QA floor-plate PNGs) "
            "compiled from historical .dxf and .ifc projects."
        ),
    )

    @mcp.tool()
    def list_projects(
        city: str | None = None,
        typology: str | None = None,
        qa_status: str | None = None,
    ) -> list[dict[str, Any]]:
        """List indexed architectural projects in the portfolio with typical efficiency, unit mix, and QA status."""
        return engine.list_projects(city=city, typology=typology, qa_status=qa_status)

    @mcp.tool()
    def search_units(
        bhk: int | None = None,
        min_carpet_sqft: float | None = None,
        max_carpet_sqft: float | None = None,
        max_loading_pct: float | None = None,
        entry_facing: list[str] | None = None,
        corner_only: bool = False,
        require_room_vastu: dict[str, list[str]] | None = None,
        exclude_west_bedrooms: bool = False,
        sort_by: Literal["loading_pct", "carpet_sqft", "floor_efficiency_pct"] = "loading_pct",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Search and rank apartment units across the entire portfolio by BHK, carpet sq ft, loading %, Vastu quadrants, entry facing, and West-sun exposure."""
        return engine.search_units(
            bhk=bhk,
            min_carpet_sqft=min_carpet_sqft,
            max_carpet_sqft=max_carpet_sqft,
            max_loading_pct=max_loading_pct,
            entry_facing=entry_facing,
            corner_only=corner_only,
            require_room_vastu=require_room_vastu,
            exclude_west_bedrooms=exclude_west_bedrooms,
            sort_by=sort_by,
            limit=limit,
        )

    @mcp.tool()
    def benchmark_efficiency(
        group_by: Literal["project", "bhk", "city", "typology"] = "project",
        include_warn: bool = True,
    ) -> dict[str, Any]:
        """Compute portfolio aggregate min/median/max floor efficiency %, core %, corridor %, loading %, units/lift, and top/bottom outliers."""
        return engine.benchmark_efficiency(group_by=group_by, include_warn=include_warn)

    @mcp.tool()
    def compare_floorplates(project_ids: list[str]) -> dict[str, Any]:
        """Compare 2 to 6 projects side-by-side across typical floor plate areas, efficiency %, core/corridor ratios, lifts, corner %, unit mix, and QA warnings."""
        if len(project_ids) < 2 or len(project_ids) > 6:
            return {
                "error": "Provide between 2 and 6 project_ids to compare.",
                "received": len(project_ids),
            }
        return engine.compare_floorplates(project_ids=project_ids)

    @mcp.tool()
    def get_unit_dossier(unit_id: str) -> dict[str, Any]:
        """Retrieve complete room-by-room metrics (width x length, aspect ratio, Vastu quadrant, exterior faces), typed adjacencies, and Mermaid topology for a unit."""
        dossier = engine.get_unit_dossier(unit_id=unit_id)
        if dossier is None:
            return {"error": f"Unit '{unit_id}' not found."}
        return dossier

    @mcp.tool()
    def get_floor_visual(floor_id: str) -> list[mcp_types.TextContent | mcp_types.ImageContent]:
        """Return the annotated QA floor plate PNG image alongside a deterministic KPI caption and QA warnings for visual inspection."""
        info = engine.get_floor_visual_info(floor_id=floor_id)
        if info is None:
            return [mcp_types.TextContent(type="text", text=f"Floor plate '{floor_id}' not found.")]

        caption = (
            f"{info['project_name']} — {info['level_label']} ({info['floor_id']})\n"
            f"QA: {info['qa_status']} | Gross: {info['gross_area_sqm']} m² | "
            f"Unit Carpet: {info['total_unit_carpet_sqm']} m² | "
            f"Efficiency: {info['floor_efficiency_pct']}% | Core: {info['core_ratio_pct']}% | "
            f"Corridor: {info['corridor_ratio_pct']}% | Units: {info['units_count']} | "
            f"Lifts: {info['lifts_count']} | Warnings: {len(info['warnings'])}"
        )
        if info["warnings"]:
            warn_lines = "\n".join(f"- [{w['severity']}] {w['code']}: {w['message']}" for w in info["warnings"])
            caption += f"\nQA Warnings:\n{warn_lines}"

        blocks: list[mcp_types.TextContent | mcp_types.ImageContent] = [
            mcp_types.TextContent(type="text", text=caption)
        ]

        img_path_str = info.get("qa_image_path")
        if img_path_str and Path(img_path_str).is_file():
            b64 = base64.b64encode(Path(img_path_str).read_bytes()).decode("ascii")
            blocks.append(
                mcp_types.ImageContent(
                    type="image",
                    data=b64,
                    mime_type="image/png",
                )
            )
        else:
            blocks.append(
                mcp_types.TextContent(type="text", text="QA PNG image file not found on disk.")
            )
        return blocks

    @mcp.tool()
    def search_notes(
        query: str,
        project_id: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Full-text search (FTS5) across project.yaml notes and extracted sidecar PDF/spec/brochure documents."""
        return engine.search_notes(query=query, project_id=project_id, limit=limit)

    return mcp


def generate_mcp_client_configs(compiled_dir: Path, http_port: int = 8765) -> dict[str, Any]:
    """Generate ready-to-copy MCP configuration snippets for Claude Desktop, Cursor, Claude Code, and HTTP."""
    compiled_abs = str(Path(compiled_dir).resolve())
    exe_path = str(Path(sys.executable).parent / "estaite")
    if not Path(exe_path).exists():
        exe_path = "estaite"

    stdio_entry = {
        "command": exe_path,
        "args": ["serve", compiled_abs],
    }

    claude_desktop = {
        "mcpServers": {
            "estaite": stdio_entry,
        }
    }
    cursor_config = {
        "mcpServers": {
            "estaite": stdio_entry,
        }
    }
    claude_code_cmd = f'claude mcp add estaite -- "{exe_path}" serve "{compiled_abs}"'
    http_serve_cmd = f'"{exe_path}" serve "{compiled_abs}" --transport streamable-http --port {http_port}'
    http_url = f"http://127.0.0.1:{http_port}/mcp"

    return {
        "compiled_dir": compiled_abs,
        "executable": exe_path,
        "claude_desktop_json": json.dumps(claude_desktop, indent=2),
        "cursor_json": json.dumps(cursor_config, indent=2),
        "claude_code_cmd": claude_code_cmd,
        "http_serve_cmd": http_serve_cmd,
        "http_url": http_url,
        "tools": [
            {"name": "list_projects", "purpose": "List all indexed projects, unit mixes, efficiency %, and QA status."},
            {"name": "search_units", "purpose": "Filter & rank units by BHK, carpet sq ft, loading %, entry facing, Vastu quadrants, and West sun."},
            {"name": "benchmark_efficiency", "purpose": "Aggregate min/median/max efficiency, core, corridor, and loading % across portfolio."},
            {"name": "compare_floorplates", "purpose": "Side-by-side matrix comparing 2–6 typical floor plates and QA flags."},
            {"name": "get_unit_dossier", "purpose": "Room-by-room dimensions, aspect ratios, Vastu, adjacencies, and Mermaid topology."},
            {"name": "get_floor_visual", "purpose": "Native PNG image of annotated QA floor plate + deterministic caption for vision LLMs."},
            {"name": "search_notes", "purpose": "FTS5 full-text search across project.yaml notes, RERA tables, and spec PDFs."},
        ],
    }


def run_mcp_server(
    compiled_dir: Path,
    transport: Literal["stdio", "streamable-http"] = "stdio",
    host: str = "127.0.0.1",
    port: int = 8765,
) -> None:
    """Start the estaite MCP server over stdio (default) or streamable-http."""
    server = build_mcp_server(compiled_dir)
    if transport == "streamable-http":
        server.settings.host = host
        server.settings.port = port
        server.run(transport="streamable-http")
    else:
        server.run(transport="stdio")
