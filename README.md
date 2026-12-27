<p align="center">
  <img src="assets/brand/logo-full.png" alt="estaite — AI Real Estate Plugin" width="380" />
</p>

<p align="center">
  <strong>Local-first Portfolio Spatial Compiler, Astryx Home UI &amp; Deterministic MCP Server for architectural CAD &amp; BIM archives</strong>
</p>

<p align="center">
  <a href="https://github.com/harsh-jos/estaite/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-141B2E.svg" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-295FE1.svg" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/MCP-2.x%20(5%20Tools%20%2B%204%20Playbooks)-0F766E.svg" alt="MCP Server" />
  <img src="https://img.shields.io/badge/UI-React%2019%20%2B%20Astryx-141B2E.svg" alt="Astryx UI" />
  <img src="https://img.shields.io/badge/formats-.dxf%20%2B%20.ifc-295FE1.svg" alt="DXF + IFC4" />
</p>

<p align="center">
  <a href="#product-showcase-demo">Demo Video</a> ·
  <a href="#why-estaite">Why estaite?</a> ·
  <a href="#quickstart-under-60-seconds">Quickstart</a> ·
  <a href="#visual-tour">Visual Tour</a> ·
  <a href="#mcp-server--agent-plugin">MCP &amp; Plugin</a> ·
  <a href="#cli-reference">CLI</a>
</p>

---

## Product Showcase Demo

> Click the thumbnail below to watch the **1m 38s narrated walkthrough** (or [download the 7.9 MB MP4 directly](https://github.com/harsh-jos/estaite/releases/download/v0.1.0/estaite-showcase.mp4)).

<p align="center">
  <a href="https://github.com/harsh-jos/estaite/blob/main/assets/demo/estaite-showcase.mp4">
    <img src="assets/demo/estaite-showcase-thumb.png" alt="Watch the estaite 98-second product showcase demo" width="840" />
  </a>
</p>

---

## Why `estaite`?

Architecture firms and real-estate developers hold decades of completed buildings inside disconnected `.dxf` and `.ifc` folders. Feeding raw CAD/BIM drawings into LLMs breaks immediately: millions of polyline vertices overflow context windows, and vision models routinely hallucinate carpet areas, loading %, and rotated-North Vastu orientation.

**`estaite` flips the model:** deterministic Python/C geometry engines (`ezdxf`, `ifcopenshell`, `shapely`) compile an entire portfolio into verified numbers, topology graphs, and clean visual plates **locally on your machine**—so AI assistants reason over exact facts without ever ingesting raw coordinates.

| Problem with Raw CAD/BIM + LLMs | How `estaite` Solves It |
| :--- | :--- |
| **Single-file wrappers** can't benchmark across 20+ historical towers | **Portfolio-level SQLite + FTS5** indexes every floor plate, unit, room, and spec sheet in one local DB |
| **Hallucinated areas & mental math** on RERA carpet, core %, and loading % | **Deterministic read-only SQL + Shapely sandbox** computes every metric & spatial check mathematically |
| **Context overflow** from raw vertex arrays | **Zero raw coordinates in LLM context** — polygons stay on disk in `building.json`; tools return compact facts, Mermaid graphs & clean PNGs |
| **Cloud lock-in & IP risk** on proprietary developer drawings | **100% local-first & BYO-AI** — connect Claude Desktop, Cursor, Claude Code, or Antigravity via MCP |

---

## Visual Tour

### Platform Home UI (Light-Mode Astryx + React 19)
A clean local home to ingest `.dxf` / `.ifc` drawings, edit YAML CAD layer profiles, inspect floor plates, filter & sort units, compare towers side by side, and copy 1-click MCP configs.

<p align="center">
  <img src="assets/demo/ui-home.png" alt="estaite Astryx Platform Home UI" width="820" />
</p>

### Deterministic QA Floor Plate Renders (`.dxf` PreDCR & Real `.ifc` IFC4)
Every compiled floor generates a high-contrast annotated PNG (with North arrow, scale bar, room areas, MRBB `W × L`, Vastu quadrants, and QA status badge) used by both human reviewers and vision LLMs via `get_visual`.

<table>
  <tr>
    <td width="50%" align="center">
      <strong>Gujarat PreDCR <code>.dxf</code> (4× 3BHK Tower)</strong><br/>
      <sub><code>QA: PASS</code> · 74.7% Efficiency · 0.00% RERA Delta</sub><br/><br/>
      <img src="assets/demo/qa-ambli-3bhk.png" alt="Ambli Residency 3BHK QA floor plate" />
    </td>
    <td width="50%" align="center">
      <strong>Real ArchiCAD Open-BIM <code>.ifc</code> (IFC4)</strong><br/>
      <sub>KIT FZK-Haus · TrueNorth 50° · Qto Verified</sub><br/><br/>
      <img src="assets/demo/qa-fzk-ifc4.png" alt="Real IFC4 FZK Haus QA floor plate" />
    </td>
  </tr>
</table>

---

## Quickstart (Under 60 Seconds)

**Prerequisites:** Python `>= 3.11`, [`uv`](https://docs.astral.sh/uv/), and Node.js `>= 20` (for the Astryx UI).

```bash
# 1. Clone and install Python dependencies
git clone https://github.com/harsh-jos/estaite.git
cd estaite
uv sync --extra dev

# 2. Build the light-mode Astryx Platform Home UI
cd frontend && npm install && npm run build && cd ..

# 3. Bootstrap the 5-project demo corpus (3 PreDCR DXF towers + 2 real ArchiCAD IFC4 buildings)
uv run estaite init-demo ./demo_portfolio

# 4. Compile into Canonical JSON, SQLite + FTS5, Markdown, Mermaid, and QA PNGs
uv run estaite ingest ./demo_portfolio --out ./compiled --profile predcr_gujarat

# 5. Launch the Platform Home UI
uv run estaite ui ./compiled --port 8080
```

Open **http://127.0.0.1:8080** to explore the portfolio, inspect floor plates, and grab your ready-to-copy MCP configuration from **MCP Setup**.

---

## Architecture

```text
Raw Archive (.dxf / .ifc / project.yaml / docs/*.pdf)
   │
   ▼
Spatial Compiler & Deterministic QA Engine (Python)
   ├── Structured DXF Parser  (ezdxf + shapely + pluggable YAML layer profiles)
   ├── Open-BIM IFC Parser    (ifcopenshell + shapely — tested on real IFC4 models)
   ├── Sidecar Text Indexer   (pymupdf -> FTS5 search only; never geometry)
   └── Geometry, Orientation, Adjacency & QA Engine (MRBB, Vastu 8-quadrant, RERA delta)
   │
   ▼
Compiled Knowledge Base (compiled/)
   ├── portfolio.sqlite              # Relational metrics + FTS5 notes search
   └── <project_id>/
       ├── building.json             # Canonical Pydantic v2 Spatial IR (lossless 2D polygons)
       ├── summary.md                # Human & LLM-readable project dossier
       ├── topology.mmd              # Derived Mermaid room connectivity graph
       └── floor_*_qa.png            # Annotated high-contrast QA floor plate visual
   │
   ▼
Consumption Layer
   ├── Platform Home UI (`estaite ui`)     — Astryx React 19 workspace (setup, ingest, compare, QA)
   ├── MCP Server (`estaite serve`)        — 5 generalized deterministic tools + 4 playbooks
   ├── Agent Plugin (`plugin/`)            — Bundled manifest, rules/AGENTS.md & 3 playbook skills
   └── Static Report (`estaite report`)    — Zero-dependency offline shareable HTML dashboard
```

---

## MCP Server & Agent Plugin

Rather than brittle single-purpose endpoints, `estaite` exposes **5 generalized, composable deterministic primitives**, **4 built-in MCP prompts (playbooks)**, and a **packaged agent plugin** ([`plugin/`](plugin/)) with always-on QA guardrails and 3 skills.

### 5 Generalized MCP Tools (`estaite serve`)

| Tool | What it does |
| :--- | :--- |
| **`inspect_schema`** | 1-call discovery: indexed projects, QA statuses, exact SQLite + FTS5 schema, and Shapely sandbox helpers. |
| **`query_portfolio_sql`** | Run single or batched (up to 8) strictly read-only SQLite `SELECT`/`WITH` queries (`mode=ro`, `PRAGMA query_only=ON`) for filtering, benchmarks, Vastu screening, and FTS5 spec search—with an automatic QA trust envelope. |
| **`run_geometry_check`** | Execute AST-validated, read-only Python/Shapely spatial checks directly on lossless 2D polygons in `building.json` (wet-wall shaft proximity, lift-to-door distances, daylight facade ratios, CGDCR compliance)—**zero raw coordinates enter LLM context**. |
| **`get_unit_context`** | Retrieve one unit's complete room breakdown (`W × L`, aspect ratio, Vastu, exterior faces), typed door/wall adjacencies, Mermaid topology, and RERA delta. |
| **`get_visual`** | Return native MCP `ImageContent` (`image/png`) of the annotated QA floor plate alongside a deterministic KPI caption. |

### 4 Built-In MCP Playbooks (`@mcp.prompt`)
- `underwriting_benchmark` — Portfolio efficiency, core/corridor waste, loading %, and visual inspection
- `vastu_and_sun_audit` — Entry facing, SE/NW kitchen, West-bedroom exclusion, and North-angle confidence
- `spatial_compliance_check` — Sandboxed Shapely CGDCR / developer brief rule scorecard
- `unit_deep_dive` — Full single-unit architectural precedent dossier vs. portfolio medians

### Packaged Agent Plugin ([`plugin/`](plugin/))
Includes [`plugin.json`](plugin/plugin.json), [`mcp_config.json`](plugin/mcp_config.json), always-on guardrails ([`rules/AGENTS.md`](plugin/rules/AGENTS.md)), and 3 operational skills:
- [`portfolio-benchmarking`](plugin/skills/portfolio-benchmarking/SKILL.md)
- [`spatial-geometry-audit`](plugin/skills/spatial-geometry-audit/SKILL.md)
- [`vastu-and-layout-review`](plugin/skills/vastu-and-layout-review/SKILL.md)

---

## CLI Reference

```bash
# Bootstrap built-in 5-project demo corpus (3 PreDCR DXF towers + 2 real IFC4 models)
estaite init-demo ./demo_portfolio

# Compile a single project or an entire portfolio directory
estaite ingest ./demo_portfolio --out ./compiled --profile predcr_gujarat

# Print deterministic QA audit report (warnings, RERA deltas, PNG paths)
estaite qa ./compiled [--project ambli_residency_2024]

# Query & rank units directly from the terminal
estaite query ./compiled --bhk 3 --min-sqft 1200 --max-sqft 1500 --corner

# Export a self-contained offline static HTML comparison dashboard
estaite report ./compiled --out ./compiled/report.html

# Launch the local Astryx Platform Home UI
estaite ui ./compiled --port 8080

# Start the MCP server (default: stdio; optional: streamable-http)
estaite serve ./compiled
estaite serve ./compiled --transport streamable-http --port 8765
```

---

## Built-In DXF Profiles & Real IFC4 Samples

- **[`profiles/predcr_gujarat.yaml`](profiles/predcr_gujarat.yaml)** — Gujarat AMC/AUDA/ODPS PreDCR & AutoDCR standardized residential layers (`_Floor`, `_UnitBUA`, `_Room`, `_Balcony`, `_Lift`, `_Staircase`, `_Shaft`, `_Passage`, `_Door`).
- **[`profiles/generic_cad.yaml`](profiles/generic_cad.yaml)** — Starter AIA / ISO 13567 office layer profile (editable directly in the Home UI).
- **[`examples/real_ifc/`](examples/real_ifc/)** — Real open-source ArchiCAD 20 IFC4 models (`AC20-FZK-Haus.ifc` and `AC-20-Smiley-West-10-Bldg.ifc`) used for real-world BIM validation and automated golden tests.

---

## Testing

```bash
uv run pytest -v
```

26 automated tests covering geometry & MRBB invariants, 8-quadrant Vastu under arbitrary North rotations, PreDCR DXF + `INSERT` block parsing, real ArchiCAD IFC4 parsing + missing-`IfcSpace` handling, QA fault injection, SQLite/FTS5 read-only guards, Shapely sandbox security, all 5 MCP tools + 4 playbooks, plugin manifest integrity, and FastAPI/Astryx UI routes.

---

## License

MIT — see [LICENSE](LICENSE).
