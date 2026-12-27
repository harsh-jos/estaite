# `estaite` Plugin Bundle

A self-contained agent plugin bundling:
- **`mcp_config.json`** — The 5-tool deterministic `estaite_spatial` MCP server (`inspect_schema`, `query_portfolio_sql`, `run_geometry_check`, `get_unit_context`, `get_visual`) plus 4 built-in MCP prompts/playbooks.
- **`rules/AGENTS.md`** — Always-on spatial verification guardrails (zero mental math, QA/RERA checks, visual grounding).
- **`skills/`** — Three operational playbooks:
  - `portfolio-benchmarking` — SQL + FTS5 underwriting and efficiency recipes.
  - `spatial-geometry-audit` — Sandboxed Shapely geometry checks (wet-wall shaft proximity, daylight facade ratios, CGDCR compliance).
  - `vastu-and-layout-review` — Vastu quadrant screening, West-sun checks, topology and visual review.

## Installing Locally (Antigravity)

Symlink or copy `plugin/` into `~/.gemini/config/plugins/estaite` (and point `mcp_config.json` at your compiled portfolio path, e.g. `/path/to/estaite/compiled`), then enable **estaite Spatial Intelligence** in Customizations / Plugins.
