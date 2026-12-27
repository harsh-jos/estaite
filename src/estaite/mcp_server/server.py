"""Generalized Portfolio Spatial MCP Server: 5 deterministic primitives + 4 workflow playbooks.

Design philosophy:
- Fewer, more general, high-leverage tools (`inspect_schema`, `query_portfolio_sql`,
  `run_geometry_check`, `get_visual`, `get_unit_context`) instead of brittle single-purpose endpoints.
- Zero raw polygon coordinates ever enter the LLM context window: SQL queries pre-computed facts
  in SQLite + FTS5, while `run_geometry_check` executes sandboxed Shapely code directly against
  lossless 2D polygons on disk (`building.json`) and returns only summarized measurements.
- Every tool response attaches a deterministic `verification` trust envelope (QA status, warnings,
  and carpet-area basis) so host AI models cannot silently ignore QA caveats.
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from typing import Any, Literal

import mcp.types as mcp_types
from mcp.server.mcpserver import MCPServer

from estaite.geometry.sandbox import SandboxSecurityError, run_geometry_sandbox
from estaite.store.queries import PortfolioQueryEngine


def build_mcp_server(compiled_dir: Path) -> MCPServer:
    """Create and configure the generalized estaite MCPServer bound to a compiled portfolio."""
    compiled_path = Path(compiled_dir).resolve()
    engine = PortfolioQueryEngine(compiled_path)

    mcp = MCPServer(
        name="estaite",
        version="0.1.0",
        instructions=(
            "Portfolio Spatial Compiler MCP Server. Operates over verified, deterministically "
            "compiled CAD/BIM projects (.dxf and .ifc) stored locally in SQLite + lossless 2D polygons.\n\n"
            "CORE OPERATING RULES:\n"
            "1. Start unfamiliar sessions with `inspect_schema()` to discover indexed projects, QA status, "
            "exact SQLite columns, and geometry sandbox helpers.\n"
            "2. NEVER perform mental math or guess spatial metrics: run read-only SQL via "
            "`query_portfolio_sql` (for cross-project filtering, ratios, aggregations, FTS5 notes) or "
            "run Shapely measurements via `run_geometry_check` (for distances, clearances, facade ratios, "
            "wet-wall proximity, or design-rule compliance against exact 2D polygons on disk).\n"
            "3. Always check `verification` / `qa_status` / `rera_delta_pct` before presenting conclusions; "
            "exclude `qa_status = 'FAIL'` projects from benchmarks unless the user explicitly asks.\n"
            "4. Before commenting on qualitative layout quality, flow, or circulation, inspect the actual "
            "annotated floor plan with `get_visual`."
        ),
    )

    # ------------------------------------------------------------------
    # 5 Generalized Deterministic Tools
    # ------------------------------------------------------------------

    @mcp.tool()
    def inspect_schema() -> dict[str, Any]:
        """Discover the indexed portfolio, SQLite tables/columns, FTS5 index, and geometry sandbox API.

        Call this FIRST when starting a new spatial analysis task. Returns:
        - `projects`: compact catalog of every compiled building (project_id, name, city, year,
          typology, typical_floor_id, typical_efficiency_pct, unit_mix, qa_status, warning_count).
        - `tables`: exact SQLite schema & row counts for `projects`, `floorplates`, `units`,
          `rooms`, `adjacencies`, `qa_warnings`, and `documents_fts`.
        - `geometry_sandbox_context`: variables & helper functions available inside `run_geometry_check`.
        - `verification`: portfolio-wide QA trust summary.
        """
        return engine.inspect_schema()

    @mcp.tool()
    def query_portfolio_sql(
        sql: str | None = None,
        queries: dict[str, str] | None = None,
        max_rows: int = 100,
    ) -> dict[str, Any]:
        """Run one or a batch (up to 8) of strictly read-only SQLite SELECT/WITH queries over the entire portfolio.

        Use this tool for ALL structured filtering, ranking, benchmarking, aggregations, cross-project
        comparisons, Vastu/sun-exposure screening, and full-text notes search (`documents_fts`).
        Opened strictly read-only (`mode=ro`, `PRAGMA query_only=ON`). Never do mental arithmetic.

        Common SQL recipes:
        - Exclude failed QA projects: `WHERE p.qa_status != 'FAIL'`
        - Filter typical floorplates: `WHERE f.is_typical = 1`
        - Vastu / no West bedrooms:
          `NOT EXISTS (SELECT 1 FROM rooms r WHERE r.unit_id = u.unit_id AND r.role IN ('bedroom','master_bedroom') AND r.has_west_exposure = 1)`
        - Required kitchen quadrant:
          `EXISTS (SELECT 1 FROM rooms r WHERE r.unit_id = u.unit_id AND r.role = 'kitchen' AND r.vastu_quadrant IN ('SE','NW'))`
        - Full-text search across notes & PDFs:
          `SELECT d.project_id, p.name, d.source_file, snippet(documents_fts, 3, '[', ']', '...', 20) AS hit FROM documents_fts d JOIN projects p ON d.project_id = p.project_id WHERE documents_fts MATCH '"Kone" OR "AAC"' ORDER BY bm25(documents_fts) LIMIT 10`
        - Batch multiple independent checks in ONE turn via `queries={"ranking": "SELECT ...", "warnings": "SELECT ..."}`.
        """
        try:
            return engine.query_sql_readonly(sql=sql, queries=queries, max_rows=max_rows)
        except Exception as exc:
            return {
                "error": str(exc),
                "hint": "Call inspect_schema() to check exact table and column names. Only read-only SELECT/WITH statements are allowed.",
                "verification": engine.get_verification_envelope(),
            }

    @mcp.tool()
    def run_geometry_check(
        code: str,
        floor_id: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """Execute a short, read-only Python/Shapely spatial measurement script against a floor plate's exact 2D polygons on disk.

        Use this for ad-hoc geometric questions that pre-computed SQL columns do not answer—such as:
        - Exact distance from toilets/kitchens to nearest plumbing shaft (wet-wall stacking audit)
        - Walking / Euclidean distance from lift lobby to every apartment entry
        - Exterior daylight facade perimeter ratio per unit or floorplate
        - Custom CGDCR / developer design-rule compliance checks across all rooms on a floor

        Raw coordinates NEVER enter your context window; polygons stay inside the sandbox and only
        your summarized `result` (numbers/dicts/lists, max 16 KB) is returned.

        Pass either `floor_id` (exact floor plate) or `project_id` (automatically picks its typical floor plate).

        Pre-injected variables in sandbox:
        - `floor`: dict (`floor_id`, `level_label`, `gross_area_sqm`, `north_angle_deg`, `polygon`)
        - `units`: list of unit dicts (`unit_id`, `label`, `bhk`, `unit_carpet_sqm`, `entry_facing`, `is_corner_unit`, `polygon`, `rooms`)
        - `rooms`: flat list of room dicts (`unit_label`, `room_id`, `raw_label`, `role`, `area_sqm`, `width_m`, `length_m`, `aspect_ratio`, `vastu_quadrant`, `exterior_faces`, `has_west_exposure`, `polygon`)
        - `core`: list of core dicts (`element_id`, `element_type` in lift/staircase/shaft/lobby_corridor, `label`, `area_sqm`, `polygon`)
        - `adjacencies`: list of `{unit_label, from_room, to_room, edge_type, width_m}`

        Pre-injected helpers (no imports allowed or needed):
        - `distance_m(a, b)`, `centroid_distance_m(a, b)`, `overlap_area_sqm(a, b)`
        - `perimeter_m(a)`, `exterior_wall_length_m(a, tol_m=0.45)`, `nearest(item, candidates)`
        - `rooms_by_role(role_or_list)`, `core_by_type(type_or_list)`
        - `math`, `mean`, `median`, `Point`, `LineString`, `Polygon`, `unary_union`, `nearest_points`

        Example `code`:
            shafts = core_by_type("shaft")
            toilets = rooms_by_role("toilet")
            result = [
                {"unit": t["unit_label"], "room": t["raw_label"], "nearest_shaft_m": nearest(t, shafts)["distance_m"]}
                for t in toilets
            ]
        """
        try:
            return run_geometry_sandbox(
                compiled_dir=compiled_path,
                code=code,
                floor_id=floor_id,
                project_id=project_id,
            )
        except (SandboxSecurityError, FileNotFoundError, ValueError) as exc:
            return {
                "error": str(exc),
                "hint": "Use only pre-injected variables (`floor`, `units`, `rooms`, `core`, `adjacencies`) and helpers; no imports, while loops, or dunder attributes.",
                "verification": engine.get_verification_envelope(),
            }
        except Exception as exc:
            return {
                "error": f"Geometry script execution error: {exc}",
                "verification": engine.get_verification_envelope(),
            }

    @mcp.tool()
    def get_unit_context(
        unit_id: str | None = None,
        project_id: str | None = None,
        unit_label: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve a compact, complete dossier for one apartment unit: room table, typed adjacencies, Mermaid topology, and QA flags.

        Pass either `unit_id` directly, or (`project_id` + `unit_label`, e.g. `project_id="ambli_residency_2024"`, `unit_label="3BHK-NW"`).
        Follow up with `get_visual(floor_id=...)` if you need to comment on overall spatial layout or proportions visually.
        """
        resolved_id = unit_id
        if not resolved_id and project_id and unit_label:
            with engine.db.connect() as conn:
                row = conn.execute(
                    "SELECT unit_id FROM units WHERE project_id = ? AND LOWER(label) = LOWER(?) LIMIT 1",
                    (project_id, unit_label),
                ).fetchone()
                if row:
                    resolved_id = row["unit_id"]
        if not resolved_id:
            return {
                "error": "Unit not found. Pass `unit_id` or both `project_id` and `unit_label`.",
                "verification": engine.get_verification_envelope(),
            }
        dossier = engine.get_unit_dossier(resolved_id)
        if dossier is None:
            return {
                "error": f"Unit '{resolved_id}' not found.",
                "verification": engine.get_verification_envelope(),
            }
        return {
            **dossier,
            "verification": engine.get_verification_envelope(),
        }

    @mcp.tool()
    def get_visual(
        floor_id: str | None = None,
        project_id: str | None = None,
    ) -> list[mcp_types.TextContent | mcp_types.ImageContent]:
        """Return the annotated QA floor plate PNG image + deterministic KPI caption for visual verification.

        Pass either `floor_id` or `project_id` (which automatically resolves that project's typical floor plate).
        Always call this before making qualitative spatial claims about layout flow, core placement,
        or room proportions so your reasoning is grounded visually alongside deterministic metrics.
        """
        resolved_floor = floor_id
        if not resolved_floor and project_id:
            with engine.db.connect() as conn:
                row = conn.execute(
                    """
                    SELECT floor_id FROM floorplates
                    WHERE project_id = ?
                    ORDER BY is_typical DESC, total_unit_carpet_sqm DESC
                    LIMIT 1
                    """,
                    (project_id,),
                ).fetchone()
                if row:
                    resolved_floor = row["floor_id"]

        info = engine.get_floor_visual_info(resolved_floor) if resolved_floor else None
        if info is None:
            return [
                mcp_types.TextContent(
                    type="text",
                    text=f"Floor plate not found for floor_id={floor_id!r}, project_id={project_id!r}. Call inspect_schema() to list valid IDs.",
                )
            ]

        caption = (
            f"{info['project_name']} — {info['level_label']} ({info['floor_id']})\n"
            f"QA: {info['qa_status']} | Gross: {info['gross_area_sqm']} m² | "
            f"Unit Carpet: {info['total_unit_carpet_sqm']} m² | "
            f"Efficiency: {info['floor_efficiency_pct']}% | Core: {info['core_ratio_pct']}% | "
            f"Corridor: {info['corridor_ratio_pct']}% | Units: {info['units_count']} | "
            f"Lifts: {info['lifts_count']} | Units/Lift: {info['units_per_lift']} | "
            f"Warnings: {len(info['warnings'])}"
        )
        if info["warnings"]:
            warn_lines = "\n".join(
                f"- [{w['severity']}] {w['code']}: {w['message']}" for w in info["warnings"]
            )
            caption += f"\nQA Warnings:\n{warn_lines}"

        blocks: list[mcp_types.TextContent | mcp_types.ImageContent] = [
            mcp_types.TextContent(type="text", text=caption)
        ]
        img_path_str = info.get("qa_image_path")
        if img_path_str and Path(img_path_str).is_file():
            b64 = base64.b64encode(Path(img_path_str).read_bytes()).decode("ascii")
            blocks.append(mcp_types.ImageContent(type="image", data=b64, mime_type="image/png"))
        else:
            blocks.append(mcp_types.TextContent(type="text", text="QA PNG image file not found on disk."))
        return blocks

    # ------------------------------------------------------------------
    # 4 Built-In Workflow Playbooks (MCP Prompts)
    # ------------------------------------------------------------------

    @mcp.prompt()
    def underwriting_benchmark(
        city: str = "",
        bhk: str = "",
        goal: str = "Compare typical floor plate efficiency, core/corridor waste, loading %, and lift density across the portfolio",
    ) -> str:
        """Step-by-step underwriting & floor-plate benchmarking playbook."""
        scope = ", ".join(filter(None, [f"city={city}" if city else "", f"bhk={bhk}" if bhk else ""])) or "entire portfolio"
        return (
            f"Run a deterministic underwriting benchmark for ({scope}). Goal: {goal}\n\n"
            "Follow this exact 4-step verification workflow:\n"
            "1. Call `inspect_schema()` to see all indexed projects, QA statuses, and exact SQLite columns.\n"
            "2. Call `query_portfolio_sql` with a batch `queries` dict computing:\n"
            "   - `floorplates`: typical floorplate gross area, efficiency %, core %, corridor %, units/lift (exclude `qa_status = 'FAIL'`).\n"
            "   - `unit_mix`: per-project BHK counts, median carpet sq ft, avg loading %, corner unit %, and RERA delta.\n"
            "   - `warnings`: all rows from `qa_warnings` for the compared projects.\n"
            "3. Call `get_visual(project_id=...)` on the top and bottom efficiency projects so you can explain *why* one plate outperforms the other visually (e.g., double-loaded corridor vs. compact central core).\n"
            "4. Present a crisp markdown comparison table citing exact SQL numbers, flag any WARN/RERA caveats transparently, and state concrete design takeaways."
        )

    @mcp.prompt()
    def vastu_and_sun_audit(
        bhk: str = "",
        preferred_entry: str = "N,NE,E",
        require_se_kitchen: bool = True,
        exclude_west_bedrooms: bool = True,
    ) -> str:
        """Deterministic Vastu quadrant & West-sun exposure screening playbook."""
        return (
            f"Screen portfolio units (bhk={bhk or 'any'}) for orientation & Vastu fit:\n"
            f"- Preferred entry facing: {preferred_entry}\n"
            f"- Prefer SE/NW kitchen: {require_se_kitchen}\n"
            f"- Exclude West-facing bedrooms: {exclude_west_bedrooms}\n\n"
            "Workflow:\n"
            "1. Call `inspect_schema()` to confirm available units and North angles.\n"
            "2. Call `query_portfolio_sql` joining `units`, `floorplates`, `projects`, and `rooms` to rank matching units deterministically (never inspect raw coordinates or guess quadrants). Also query `qa_warnings` for `ASSUMED_NORTH_UP` so you flag any project whose North orientation was assumed rather than declared.\n"
            "3. For the top 1–2 matching units, call `get_unit_context` to inspect room-by-room Vastu quadrants, exterior faces, and adjacency topology, and call `get_visual` to verify visually.\n"
            "4. Report exact unit matches, near-misses with trade-offs, and any `ASSUMED_NORTH_UP` warnings."
        )

    @mcp.prompt()
    def spatial_compliance_check(
        project_id: str,
        rules_summary: str = "min bedroom width >= 3.0m, kitchen >= 5.5 sqm, habitable aspect ratio <= 2.8, toilets within 3.5m of a plumbing shaft, floor efficiency >= 70%",
    ) -> str:
        """Sandboxed Shapely geometric & design-rule compliance audit playbook."""
        return (
            f"Audit project `{project_id}` against these spatial & design rules: {rules_summary}\n\n"
            "Workflow:\n"
            "1. Call `inspect_schema()` to confirm the project's typical `floor_id` and QA status.\n"
            "2. Call `run_geometry_check(project_id=..., code=...)` to evaluate every rule deterministically directly against the lossless 2D Shapely polygons (e.g., `rooms_by_role`, `core_by_type('shaft')`, `nearest`, `exterior_wall_length_m`, `distance_m`) and return a structured Pass/Fail scorecard with exact measured values vs. thresholds.\n"
            "3. Call `get_visual(project_id=...)` to visually cross-check any failing or borderline rooms.\n"
            "4. Summarize every rule as PASS / FAIL with exact measured dimensions, affected room labels, and actionable architectural recommendations."
        )

    @mcp.prompt()
    def unit_deep_dive(project_id: str, unit_label: str) -> str:
        """Complete single-unit architectural critique & precedent dossier playbook."""
        return (
            f"Produce a complete architectural precedent dossier for `{unit_label}` in `{project_id}`.\n\n"
            "Workflow:\n"
            "1. Call `get_unit_context(project_id=..., unit_label=...)` for room dimensions, aspect ratios, Vastu quadrants, exterior faces, RERA delta, and Mermaid topology.\n"
            "2. Call `query_portfolio_sql` to fetch peer benchmarks (median carpet sq ft & loading % for the same BHK across the portfolio) plus any relevant specs from `documents_fts`.\n"
            "3. Call `run_geometry_check` to measure exterior daylight wall length (`exterior_wall_length_m`) and nearest wet-shaft / lift-lobby distance for this unit.\n"
            "4. Call `get_visual(project_id=...)` to inspect the floor plan visually.\n"
            "5. Deliver a structured dossier: KPIs vs. portfolio median, room proportions & aspect ratio flags, circulation/topology critique, Vastu & sun exposure, and spec notes."
        )

    return mcp


def generate_mcp_client_configs(compiled_dir: Path, http_port: int = 8765) -> dict[str, Any]:
    """Generate ready-to-copy MCP configuration snippets, tool catalog, playbooks, and plugin metadata."""
    compiled_abs = str(Path(compiled_dir).resolve())
    exe_path = str(Path(sys.executable).parent / "estaite")
    if not Path(exe_path).exists():
        exe_path = "estaite"

    stdio_entry = {
        "command": exe_path,
        "args": ["serve", compiled_abs],
    }

    claude_desktop = {"mcpServers": {"estaite": stdio_entry}}
    cursor_config = {"mcpServers": {"estaite": stdio_entry}}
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
            {
                "name": "inspect_schema",
                "purpose": "Discover all indexed projects, QA status, SQLite tables/columns, and geometry sandbox helpers in one call.",
            },
            {
                "name": "query_portfolio_sql",
                "purpose": "Execute single or batched read-only SQLite SELECT/WITH queries (filtering, benchmarks, ratios, Vastu, FTS5 notes) with automatic QA trust metadata.",
            },
            {
                "name": "run_geometry_check",
                "purpose": "Run sandboxed read-only Shapely measurements on lossless 2D polygons on disk (distances, shaft proximity, facade ratios, CGDCR checks) without raw coordinates in context.",
            },
            {
                "name": "get_unit_context",
                "purpose": "Retrieve one unit's full room breakdown, typed door/wall adjacencies, Mermaid topology, and RERA delta.",
            },
            {
                "name": "get_visual",
                "purpose": "Return the annotated QA floor plate PNG image + deterministic KPI caption for multimodal visual verification.",
            },
        ],
        "playbooks": [
            {
                "name": "underwriting_benchmark",
                "purpose": "Compare typical floor plate efficiency, core/corridor waste, loading %, and lift density with visual checks.",
            },
            {
                "name": "vastu_and_sun_audit",
                "purpose": "Screen units by entry facing, SE/NW kitchen, West-bedroom exclusion, and North-angle confidence.",
            },
            {
                "name": "spatial_compliance_check",
                "purpose": "Audit a project's exact 2D polygons against custom CGDCR or developer brief rules in the Shapely sandbox.",
            },
            {
                "name": "unit_deep_dive",
                "purpose": "Generate a full precedent dossier comparing one apartment against portfolio medians, topology, and daylight.",
            },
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
