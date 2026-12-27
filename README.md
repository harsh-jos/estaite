<p align="center">
  <img src="assets/brand/logo-full.png" alt="estaite — AI Real Estate Plugin" width="360" />
</p>

> **Local-first Portfolio Spatial Compiler, Home UI & MCP Server** (Python) that ingests historical architectural drawings (`.dxf` + `.ifc`), compiles them into a verified spatial knowledge base (`building.json` + `portfolio.sqlite` + `summary.md` + `topology.mmd` + annotated `floor_*_qa.png`), provides a **local Platform Home UI** for setup/management/visual comparison, and exposes **5 generalized deterministic spatial tools + 4 playbooks** to Claude, Cursor, and ChatGPT via **MCP**.

---

## Product Showcase Demo (1m 38s)

[![Watch the estaite 98-second showcase demo](assets/demo/estaite-showcase-poster.png)](https://github.com/harsh-jos/estaite/raw/main/assets/demo/estaite-showcase.mp4)

> Download or view directly: [`assets/demo/estaite-showcase.mp4`](assets/demo/estaite-showcase.mp4) (7.9 MB · 720p H.264 + Microsoft Neural TTS narration).

---

## Quickstart (Under 60 Seconds)

```bash
# 1. Install Python dependencies (Python >= 3.11 + uv)
uv sync --extra dev

# 2. Build the Astryx React 19 Platform Home UI (Node >= 20)
cd frontend && npm install && npm run build && cd ..

# 3. Bootstrap the 5-project demo corpus (3 PreDCR residential DXF towers + 2 real ArchiCAD IFC4 buildings)
uv run estaite init-demo ./demo_portfolio

# 4. Compile the entire portfolio into Canonical JSON, SQLite + FTS5, Markdown, Mermaid, and QA PNGs
uv run estaite ingest ./demo_portfolio --out ./compiled --profile predcr_gujarat

# 5. Launch the Platform Home UI (Astryx light-mode workspace served by FastAPI)
uv run estaite ui ./compiled --port 8080
```

Open **http://127.0.0.1:8080** in your browser to explore the portfolio, inspect annotated floor plates, customize DXF layer profiles, and copy your ready-to-use MCP config for Claude Desktop, Cursor, or Claude Code.

---

## CLI Commands

```bash
# Bootstrap built-in demo corpus (3 PreDCR residential DXF towers + 2 real IFC4 models)
estaite init-demo ./demo_portfolio

# Ingest a single project folder or an entire portfolio directory
estaite ingest ./demo_portfolio --out ./compiled --profile predcr_gujarat

# Print deterministic QA audit report (warnings, RERA deltas, QA PNG paths)
estaite qa ./compiled [--project ambli_residency_2024]

# Query & rank units directly from the terminal
estaite query ./compiled --bhk 3 --min-sqft 1200 --max-sqft 1500 --corner

# Generate a self-contained, offline-ready static HTML comparison dashboard
estaite report ./compiled --out ./compiled/report.html

# Start the local Platform Home UI
estaite ui ./compiled --port 8080

# Start the MCP server (default: stdio; optional: streamable-http)
estaite serve ./compiled
estaite serve ./compiled --transport streamable-http --port 8765
```

---

## Architecture & Pipeline

```text
Raw Archive (.dxf / .ifc / project.yaml / docs/*.pdf)
   │
   ▼
Compiler & Deterministic QA Engine
   ├── Structured DXF Parser (ezdxf + shapely + pluggable YAML layer profiles)
   ├── Open-BIM IFC Parser (ifcopenshell + shapely — tested on real IFC4 models)
   ├── Sidecar Text Extractor (pymupdf -> FTS5 only; never used for geometry)
   └── Geometry / Orientation / Adjacency / QA Engine
   │
   ▼
Compiled Knowledge Base (compiled/)
   ├── portfolio.sqlite          # Relational spatial metrics + FTS5 notes search
   └── <project_id>/
       ├── building.json         # Canonical Pydantic v2 Spatial IR (source of truth)
       ├── summary.md            # Human & LLM-readable project dossier
       ├── topology.mmd          # Derived Mermaid room connectivity graph
       └── floor_*_qa.png        # High-contrast annotated QA floor plate visual
   │
   ▼
Consumption Layer
   ├── Platform Home UI (`estaite ui`)     — Setup, MCP configs, upload/ingest, profiles, explorer, compare
   ├── MCP Server (`estaite serve`)        — 7 deterministic tools for daily AI workflows
   └── Static HTML Report (`estaite report`) — Zero-dependency shareable dashboard
```

---

## Generalized MCP Server & Plugin Bundle (`estaite serve` + `plugin/`)

Rather than brittle single-purpose tools, `estaite` exposes **5 general, composable deterministic primitives** + **4 built-in MCP workflow playbooks (`@mcp.prompt`)** + a **packaged agent plugin (`plugin/`)** containing always-on QA guardrails (`rules/AGENTS.md`) and 3 operational skills (`portfolio-benchmarking`, `spatial-geometry-audit`, `vastu-and-layout-review`). Raw CAD coordinates stay on disk and never bloat the LLM context window.

| Tool | Role |
| :--- | :--- |
| `inspect_schema` | Discover indexed projects, QA statuses, exact SQLite tables/columns, FTS5 index, and Shapely sandbox helpers in one call. |
| `query_portfolio_sql` | Run single or batched (up to 8) strictly read-only SQLite `SELECT`/`WITH` queries (filtering, efficiency benchmarks, Vastu screening, FTS5 spec search) with automatic QA trust metadata. |
| `run_geometry_check` | Execute sandboxed read-only Python/Shapely spatial checks directly against lossless 2D polygons on disk (wet-wall shaft proximity, lift-to-unit distances, exterior daylight facade ratio, CGDCR rule compliance). |
| `get_unit_context` | Retrieve one unit's complete room breakdown, typed adjacencies, derived Mermaid topology, and RERA delta. |
| `get_visual` | Return native MCP `ImageContent` (`image/png`) of the annotated QA floor plate alongside a deterministic KPI caption. |

**Built-in MCP Playbooks:** `underwriting_benchmark`, `vastu_and_sun_audit`, `spatial_compliance_check`, `unit_deep_dive`.

---

## Built-In DXF Profiles & Real IFC Samples

- **`profiles/predcr_gujarat.yaml`**: Gujarat AMC/AUDA/ODPS PreDCR & AutoDCR standardized residential layer profile (`_Floor`, `_UnitBUA`, `_Room`, `_Balcony`, `_Lift`, `_Staircase`, `_Shaft`, `_Passage`, `_Door`).
- **`profiles/generic_cad.yaml`**: Starter AIA / ISO 13567 office layer standard (editable directly in the Home UI).
- **`examples/real_ifc/`**: Real open-source ArchiCAD 20 IFC4 sample buildings (`AC20-FZK-Haus.ifc` and `AC-20-Smiley-West-10-Bldg.ifc`) included for real-world BIM validation.

---

## Running Tests

```bash
uv run pytest -v
```
