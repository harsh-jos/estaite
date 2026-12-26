# `estaite` — Technical & Product Specification (v0.1 POC)

> **One-liner:** An open-source, local-first **Portfolio Spatial Compiler & MCP Server** (Python) that ingests a firm's historical architectural drawings (`.ifc` and structured `.dxf`), compiles them into a verified, queryable spatial knowledge base (Canonical JSON + SQLite + derived Markdown/Mermaid + annotated PNGs), and exposes portfolio-wide benchmarking and precedent retrieval to any AI client (Claude, ChatGPT, Cursor) via MCP—paired with a static visual comparison dashboard.

---

## 1. Vision, Problem Statement & Positioning

### 1.1 The Problem
Architecture firms and in-house planning/design teams at real estate developers sit on decades of dead institutional memory—dozens of completed residential towers, commercial buildings, floor plates, and RERA/specification tables trapped inside disconnected project folders.

When underwriting a new land parcel or starting a new tower, teams repeatedly waste days digging through NAS folders and spreadsheets to answer concrete portfolio questions:
- *"Across our last 15 residential towers, which 3BHK layouts between 1,200 and 1,500 sq ft carpet area achieved the lowest loading % and highest carpet efficiency?"*
- *"Compare the typical floor-plate core ratio, corridor waste, and lift-to-unit ratio of Tower A vs. Tower B."*
- *"Which of our past 2BHK units have North/East entry, South-East kitchens, and zero West-facing master bedrooms?"*

Raw CAD/BIM files (`.dwg`, `.dxf`, `.ifc`) cannot be fed directly into LLMs without blowing context limits and inducing severe spatial hallucinations. Meanwhile, standard text RAG fails because architectural truth lives in **2D/3D geometry, containment hierarchies, proportions, cardinal orientations, and area ratios**, not plain paragraphs.

### 1.2 Why `estaite` Exists (Landscape & White Space)
| Existing Category | Examples | Why It Leaves a Gap |
| :--- | :--- | :--- |
| **Enterprise AEC AI Knowledge Bases** | Trunk Tools (`Cortex`), Pirros, Groundbook AI, SWAPP AI | Closed-source, expensive enterprise SaaS locked into proprietary chat UIs. |
| **Real Estate Commerce / Ops OS** | Shivalik `R` (Real Estate OS) | Focused on brokerage/channel partners, CRM, territory demand, capital, and society management—not spatial/architectural geometry intelligence. |
| **Single-File CAD/BIM MCP Servers** | `ifcmcp`, `smartaec/ifcMCP`, `openbim-mcp`, `mcp-cad`, `revit-mcp` | Wrap **one** open file or **one** live CAD session at a time. No cross-project portfolio indexing, normalization, or benchmarking. |
| **Forward-Only Floorplan DSLs** | `ArchLang`, `floorplan-md`, `FloorPlan-DSL` | Compile text -> floor plan. None act as a **reverse compiler ("spatial decompiler")** turning existing CAD/BIM archives into normalized LLM-native representations. |

**`estaite`'s Wedge:**
1. **Portfolio-level, not single-file:** Compiles 10–100+ past projects into one normalized, SQL-queryable spatial knowledge base.
2. **Local-first & BYO-AI via MCP:** Teams keep their existing Claude / ChatGPT / Cursor subscriptions with zero cloud lock-in and full IP privacy.
3. **Deterministic geometry + visual verification:** Python/C geometry engines compute exact areas, aspect ratios, loading %, and orientations—LLMs reason over verified structured facts and inspect annotated PNGs, never guessing coordinates.
4. **Dual high-signal ingestion:** Supports global open BIM (`.ifc`) **and** structured `.dxf` with pluggable layer profiles—specifically unlocking India/Gujarat's standardized **PreDCR / AutoDCR** municipal submission drawings.

### 1.3 Target Personas & Usage Reality
- **Primary Open-Source & Technical Users:**
  - Mid-to-large residential & commercial **architecture firms** (who actually author and hold 30–100+ historical CAD/BIM projects).
  - **In-house Design, Planning, and BIM teams** at Tier-1/Tier-2 real estate developers.
  - **PropTech / AEC AI engineers** building spatial agents.
- **Secondary Consumers (Non-Technical Stakeholders):**
  - **Real estate developer principals, land-acquisition leads, and project heads** (e.g., Ahmedabad/Gujarat builders) who do *not* live in Git, YAML, or terminal MCP configs. They consume `estaite`'s output via the **generated static HTML visual comparison dashboard** or via an analyst/assistant running queries on their behalf.

---

## 2. Domain Context & Architectural Glossary

This section establishes unambiguous definitions so implementation logic and metric calculations remain domain-accurate.

### 2.1 Industry Roles & File Ownership
- **Developer (Builder):** Acquires land, finances, obtains regulatory approvals, markets/sells units. Optimizes for build cost, approval speed, and sellable area efficiency. Often outsources drafting to external architects.
- **Architect:** Designs spatial layouts, floor plates, cores, daylight/ventilation, and regulatory compliance. Authors the primary CAD/BIM files.
- **Structural Engineer (Civil):** Designs foundations, columns, beams, shear walls, and slabs.
- **MEP Engineer:** Routes Mechanical (HVAC), Electrical, and Plumbing/fire systems (including vertical shafts).
- **Contractor:** Executes physical construction from approved drawings.

### 2.2 File Formats
- **`.dwg`:** Proprietary Autodesk AutoCAD 2D vector drawing (lines, polylines, arcs, text on named layers). Dominant in Indian residential projects; contains no intrinsic semantic knowledge of "rooms" unless strict layer conventions are enforced. Users convert `.dwg` -> `.dxf` via AutoCAD or ODA File Converter.
- **`.dxf`:** Open, text-readable mirror of `.dwg`. Parsed in Python via `ezdxf`.
- **`.rvt`:** Proprietary Autodesk Revit BIM (Building Information Modeling) 3D object database.
- **`.ifc` (Industry Foundation Classes):** Open-standard BIM export format (STEP schema). Stores explicit typed objects (`IfcBuildingStorey`, `IfcSpace`, `IfcWall`, `IfcDoor`, `IfcStair`, `IfcTransportElement`). Parsed in Python via `ifcopenshell`.
- **`.pdf`:** Flattened visual printouts or marketing brochures. Strips CAD layers and reliable geometry scale. Used in `estaite` **strictly for optional text/table/spec extraction**, never for geometric area calculation.

### 2.3 Real Estate & High-Rise Economics
- **FSI / FAR (Floor Space Index / Floor Area Ratio):** Legal ratio of total permissible built floor area to plot area (`Total Buildable Area = Plot Area × FSI`).
- **Margins / Setbacks:** Mandatory open space around plot edges for fire-tender access, light, and ventilation.
- **Typical Floor Plate:** The repeating floor layout across most levels of a residential/commercial tower (e.g., Floors 2–20). Optimizing this single plate drives project profitability.
- **Core:** Non-sellable vertical circulation and service spine of a tower—elevators (`lift`), staircases (`staircase`), fire/lift lobbies (`lobby`), and vertical plumbing/electrical/ventilation ducts (`shaft`).
- **Wet-Wall Stacking:** Aligning toilets and kitchens vertically across floors around shared plumbing shafts.
- **RERA Carpet Area (India Legal Definition):** Net usable floor area of an apartment *excluding* external walls, service shafts, balconies, verandahs, and terraces, *but including* internal partition walls. Under RERA, developers must legally disclose and sell based on carpet area.
  - *Implementation rule:* Because CAD polygons may trace either inner room walls (net clear interior) or include internal partition footprints depending on drawing convention, `estaite` tracks `net_room_area_sum` (sum of detected interior room polygons), `unit_carpet_polygon_area` (if an explicit unit carpet boundary polyline exists, e.g., PreDCR `_UnitBUA`/`_Carpet`), and optional `declared_rera_carpet_area` from `project.yaml`—explicitly flagging deltas > 1%.
- **Built-Up Area (BUA):** Carpet area + external wall thickness + balconies/utility areas.
- **Super Built-Up Area (SBUA):** BUA + the unit's proportional share of common areas (core, corridors, lobbies).
- **Loading %:** Overhead added on top of carpet area:
  $$\text{Loading \%} = \frac{\text{SBUA} - \text{Carpet Area}}{\text{Carpet Area}} \times 100$$
- **Carpet Efficiency % (Floor Plate):**
  $$\text{Floor Plate Efficiency \%} = \frac{\sum \text{Unit Carpet Areas}}{\text{Gross Floor Plate Area}} \times 100$$
- **Core-to-Floor Ratio %:**
  $$\text{Core Ratio \%} = \frac{\text{Total Core Area (Lifts + Stairs + Shafts + Lobby)}}{\text{Gross Floor Plate Area}} \times 100$$
- **Orientation, Sun Exposure & Vastu:**
  - In hot-dry climates like Ahmedabad and Vastu-sensitive Indian residential markets, cardinal orientation is a primary buyer filter (e.g., avoiding harsh afternoon West sun in bedrooms; preferring North/East entry, South-East kitchen, South-West master bedroom, North-East living/pooja).
  - Computed deterministically from `north_angle_deg` and each room's centroid angle relative to its parent unit's centroid.

### 2.4 Gujarat / India Municipal Standard: CGDCR, PreDCR & AutoDCR
In Ahmedabad (AMC/AUDA) and across Gujarat (ODPS), as well as Maharashtra, MP, and Rajasthan, municipal building plan approvals use **AutoDCR** with the **PreDCR** AutoCAD plugin to verify compliance with **CGDCR** (Comprehensive General Development Control Regulations).

PreDCR forces architects to prepare drawings with:
- **Strictly closed polylines** (`LWPOLYLINE` with closed flag), validated for overlaps before submission.
- **Standardized, machine-readable layer names** (e.g., `_Plot`, `_Floor`, `_ResiFAR`, `_UnitBUA`, `_Room`, `_Balcony`, `_Staircase`, `_Lift`, `_Shaft` / `_Ventilation`, `_Passage` / `_Corridor`, `_Parking`, `_Door`).

Targeting **`.ifc` + PreDCR / structured `.dxf`** bypasses the intractable "messy arbitrary DXF" cliff while working directly on real-world Indian approval drawings and global BIM files.

---

## 3. Scope Boundaries (v0.1 POC)

### 3.1 Explicitly IN Scope
1. **Dual First-Class Parsers:**
   - **Structured `.dxf` parser** (`ezdxf` + `shapely`) driven by pluggable YAML layer profiles, shipping with a built-in **Gujarat/India PreDCR profile** (`profiles/predcr_gujarat.yaml`) and a customizable **generic CAD office profile** (`profiles/generic_cad.yaml`).
   - **`.ifc` parser** (`ifcopenshell` + `shapely`) for global open-BIM compatibility.
2. **Optional Project Metadata & Text Sidecars:**
   - `project.yaml` per project folder (city, developer, architect, year, typology, plot area, FSI, North angle override, declared RERA table values, lessons learned).
   - Optional `.pdf` / `.md` / `.txt` specs, brochures, or RERA disclosure tables parsed via `pymupdf` into full-text search (FTS5) **only**—never used for geometric area extraction.
3. **Canonical Spatial Intermediate Representation (IR):**
   - Strictly validated Pydantic v2 models serialized to `building.json` (with GeoJSON-compatible 2D polygons) and indexed into `portfolio.sqlite`.
4. **Deterministic Geometry, Spatial & QA Engine:**
   - Exact polygon areas (normalized to m² and sq ft), minimum rotated bounding boxes, room widths/lengths/aspect ratios, exterior-wall detection, typed room adjacencies (`door`, `opening`, `shared_wall`), North/Vastu 8-quadrant tagging, typical floor-plate efficiency/core/loading metrics, and automated QA warning flags.
5. **Derived Human- & LLM-Readable Views:**
   - `summary.md` (concise structured dossier per project/floor plate).
   - `topology.mmd` (derived Mermaid connectivity graph per unit—never primary storage).
   - `floor_<level>_qa.png` (annotated high-contrast top-down render for both human QA verification and multimodal LLM visual inspection).
6. **Portfolio MCP Server (`estaite serve`):**
   - 7 deterministic, portfolio-wide tools built with the official `mcp` Python SDK (`FastMCP`), returning structured data, derived dossiers, and annotated PNG images.
7. **Static HTML Comparison Dashboard (`estaite report`):**
   - Zero-build-step Jinja2-generated static HTML dashboard enabling side-by-side floor plate PNG comparison, sortable efficiency/core/loading tables, Vastu filtering, and QA warning drill-down.
8. **Built-In Demo Corpus (`examples/`):**
   - Public open-source `.ifc` buildings + reproducible, programmatically generated PreDCR-structured residential tower `.dxf` floor plates so anyone cloning the repo can run an end-to-end demo in under 60 seconds.

### 3.2 Explicitly OUT of Scope (Anti-Goals for v0.1)
- **No PDF/image-to-exact-geometry CV parsing** (raster/vector PDF floor plans are unreliable for legal carpet areas and will not be parsed into room polygons).
- **No arbitrary/messy `.dwg` polygon healing** (exploded blocks, huge wall gaps, unlabeled `Layer 0` soup). Drawings must either be `.ifc` or follow a configured DXF layer profile with closed polylines.
- **No generative layout adaptation or CAD authoring** (e.g., *"adapt this 2BHK to a narrower bay"*). `estaite` is strictly a **read, compile, verify, benchmark, and retrieve** intelligence layer.
- **No Rust rewrite in v0.1.** Python orchestrates C/C++ native engines (`ifcopenshell`, `shapely`/GEOS, `pymupdf`, `sqlite3`); rewriting in Rust before real client traction is premature optimization.
- **No cloud SaaS, user auth, multi-tenant database, or live Revit/AutoCAD desktop plugins.**

---

## 4. System Architecture & Repository Structure

### 4.1 Four-Stage Data Pipeline

```text
  [1. Raw Archive]            [2. Compiler & QA]               [3. Knowledge Base]           [4. Consumption Layer]
  projects/                   ┌────────────────────────┐       compiled/                     ┌─────────────────────┐
  ├── shanti_heights/         │  DXF Parser            │       ├── portfolio.sqlite          │  MCP Server         │
  │   ├── typical.dxf         │  (ezdxf + shapely +    │       │   (relational metrics +     │  (FastMCP stdio /   │
  │   ├── project.yaml        │   YAML layer profile)  │       │    FTS5 notes/specs)        │   optional HTTP)    │
  │   └── brochure.pdf (txt)  ├────────────────────────┤  IR   └── <project_id>/             │  -> Claude, Cursor, │
  ├── skyline_tower/          │  IFC Parser            │──────▶    ├── building.json (truth) │     ChatGPT         │
  │   ├── model.ifc           │  (ifcopenshell)        │       │   ├── summary.md (derived)  ├─────────────────────┤
  │   └── project.yaml        ├────────────────────────┤       │   ├── topology.mmd (derived)│  Static HTML Board  │
  └── profiles/               │  Geometry Metrics &    │       │   └── floor_*_qa.png        │  (Jinja2 report for │
      ├── predcr_gujarat.yaml │  QA Validation Engine  │       └─────────────────────────────┤   principals & QA)  │
      └── generic_cad.yaml    └────────────────────────┘                                     └─────────────────────┘
```

### 4.2 Repository Layout

```text
estaite/
├── pyproject.toml                  # uv / hatchling config, dependencies, CLI entrypoint `estaite`
├── README.md
├── profiles/
│   ├── predcr_gujarat.yaml         # Default AMC/AUDA/ODPS PreDCR layer mapping & unit rules
│   └── generic_cad.yaml            # Starter template for custom CAD office layer standards
├── examples/
│   ├── generate_demo_dxf.py        # Reproducible script creating 3 realistic PreDCR residential towers
│   ├── demo_portfolio/
│   │   ├── ambli_residency_3bhk/   # Synthetic PreDCR DXF (4x 3BHK typical plate + project.yaml)
│   │   ├── bopal_heights_2bhk/     # Synthetic PreDCR DXF (6x 2BHK compact core + project.yaml)
│   │   ├── sg_highway_4bhk/        # Synthetic PreDCR DXF (2x 4BHK luxury plate + project.yaml)
│   │   └── sample_ifc_building/    # Open-source IFC sample + project.yaml
├── src/
│   └── estaite/
│       ├── __init__.py
│       ├── cli.py                  # Typer CLI: ingest, qa, query, report, serve, init-demo
│       ├── config.py               # Paths, unit conversions, global defaults
│       ├── models/
│       │   ├── ir.py               # Canonical Pydantic v2 IR models (Project..Room..QAWarning)
│       │   └── profile.py          # Pydantic schema for DXF YAML layer profiles
│       ├── parsers/
│       │   ├── base.py             # Abstract Parser interface
│       │   ├── dxf_parser.py       # ezdxf + shapely structured DXF parser (PreDCR + generic)
│       │   ├── ifc_parser.py       # ifcopenshell IFC parser
│       │   ├── sidecar_parser.py   # project.yaml + pymupdf text/table extractor
│       │   └── room_classifier.py  # Regex + synonym room-role & BHK classifier
│       ├── geometry/
│       │   ├── metrics.py          # Area, MRBB aspect ratio, loading %, core ratio, exterior wall
│       │   ├── adjacency.py        # Door/opening/shared-wall graph builder
│       │   ├── orientation.py      # North rotation, 8-quadrant Vastu & sun exposure calculator
│       │   └── qa.py               # Extraction validation & confidence scoring engine
│       ├── renderers/
│       │   ├── qa_image.py         # Annotated floor_qa.png generator (matplotlib/Pillow)
│       │   ├── mermaid.py          # Derived topology.mmd generator
│       │   ├── markdown.py         # Derived summary.md dossier generator
│       │   └── html_report.py      # Jinja2 static portfolio comparison dashboard
│       ├── store/
│       │   ├── database.py         # SQLite schema creation, upsert, FTS5 indexing
│       │   └── queries.py          # Deterministic portfolio query & benchmark functions
│       └── mcp_server/
│           └── server.py           # FastMCP server exposing the 7 portfolio tools
└── tests/
    ├── test_geometry_metrics.py
    ├── test_orientation_vastu.py
    ├── test_dxf_parser.py
    ├── test_ifc_parser.py
    ├── test_qa_engine.py
    ├── test_store_queries.py
    └── test_mcp_tools.py
```

### 4.3 Python Tech Stack
- **Packaging & Environment:** `uv`, Python `>=3.11`
- **CLI & Validation:** `typer`, `rich`, `pydantic>=2.7`, `pyyaml`
- **BIM (`.ifc`) Parsing:** `ifcopenshell`
- **CAD (`.dxf`) & 2D Geometry:** `ezdxf`, `shapely>=2.0`, `numpy`
- **Optional Sidecar Text Extraction:** `pymupdf` (`fitz`)
- **Storage & Search:** Built-in `sqlite3` (relational tables + `FTS5` full-text index)
- **Visual Rendering:** `matplotlib` + `Pillow` (pure-Python install with zero system Cairo dependency headaches; outputs crisp high-DPI annotated PNGs)
- **MCP Server:** `mcp` (official Python SDK using `FastMCP`)
- **Static Dashboard:** `jinja2`
- **Testing:** `pytest`

---

## 5. Input Specification & Dual-Parser Design

### 5.1 Project Folder Convention
Each project in a developer/firm archive lives in a directory:
```text
my_portfolio/
└── project_slug/
    ├── project.yaml          # Optional but recommended metadata sidecar
    ├── typical_floor.dxf     # One or more .dxf and/or .ifc files
    ├── tower_a.ifc
    └── docs/                 # Optional: RERA PDFs, brochures, spec notes (text-indexed only)
        └── rera_spec.pdf
```

**`project.yaml` Schema (all fields optional; defaults inferred from folder/file):**
```yaml
project_id: ambli_residency_2024
name: "Ambli Residency"
city: "Ahmedabad"
micro_market: "Ambli-Bopal"
year: 2024
typology: "residential_highrise"     # residential_highrise | commercial | plotted | mixed_use
developer: "Example Developers"
architect: "Studio X"
plot_area_sqm: 4200.0
fsi_consumed: 2.7
floors_count: 14
north_angle_deg: 0.0                 # Degrees clockwise from +Y (0 = straight up is North)
dxf_profile: "predcr_gujarat"        # Profile name or path to custom YAML
declared_rera_carpet_by_unit:        # Optional ground-truth RERA areas (sqm) for QA delta checks
  "3BHK-A": 128.5
  "3BHK-B": 126.2
notes: |
  14-storey twin-core tower, 4 units per typical floor plate.
  2-level basement parking. Pre-cast AAC block internal partitions.
```

---

### 5.2 Parser A: Structured `.dxf` Parser (`ezdxf` + `shapely`)

#### Pluggable Layer Profile (`profiles/predcr_gujarat.yaml`)
The parser never hardcodes layer names; it reads a YAML profile mapping CAD layers to semantic roles:

```yaml
profile_name: "predcr_gujarat"
description: "Gujarat AMC/AUDA/ODPS PreDCR & AutoDCR standardized residential layer profile"
default_units: "meters"              # Fallback if DXF $INSUNITS is unset (mm|cm|m|ft|in)
snap_tolerance_m: 0.02               # Max endpoint gap (20mm) allowed when closing near-closed polylines
min_room_area_sqm: 1.0               # Ignore tiny sliver polygons below 1 sqm

layers:
  plot_boundary: ["_Plot", "PLOT"]
  floor_plate: ["_Floor", "_FloorInSection", "FLOOR_OUTLINE", "A-AREA-GROSS"]
  unit_boundary: ["_UnitBUA", "_ResiFAR", "_Carpet", "_Tenement", "UNIT_BOUNDARY"]
  room: ["_Room", "A-AREA-ROOM", "ROOM"]
  balcony: ["_Balcony", "_Terrace", "_Verandah", "BALCONY"]
  lift: ["_Lift", "_Elevator", "LIFT"]
  staircase: ["_Staircase", "_Stair", "STAIRCASE"]
  shaft: ["_Shaft", "_Ventilation", "_Duct", "_OTS", "SHAFT"]
  lobby_corridor: ["_Passage", "_Corridor", "_Lobby", "_CommonArea", "CORRIDOR"]
  parking: ["_Parking", "_CarParking", "PARKING"]
  door_or_opening: ["_Door", "_Opening", "A-DOOR", "DOOR"]
  room_text: ["_Room", "_RoomText", "_Text", "TEXT", "A-ANNO-TEXT"]
  north_block: ["NORTH", "NORTH_ARROW", "_North"]

text_matching:
  search_all_layers_for_labels: true # Match TEXT/MTEXT located spatially inside room polygons
  strip_dimensions_regex: "\\d+['\"]?\\s*[xX×]\\s*\\d+['\"]?"
```

#### Step-by-Step DXF Extraction Algorithm
1. **Unit Normalization:** Read DXF header `$INSUNITS` (fallback to `profile.default_units`). Convert all geometry coordinates deterministically into **meters** (`m`) internally; store both `sqm` and `sqft` (`1 sqm = 10.7639104 sqft`) in outputs.
2. **Polygon Extraction:**
   - Extract all `LWPOLYLINE` and 2D `POLYLINE` entities per mapped layer category.
   - If a polyline is explicitly closed (`is_closed == True`) OR its start/end points are within `snap_tolerance_m`, construct a `shapely.Polygon`.
   - If an entity on a polygon layer is open beyond `snap_tolerance_m`, **do not hallucinate closure**—emit a `QAWarning(severity="WARN", code="UNCLOSED_POLYLINE", layer=..., coords=...)`.
   - Validate geometry with `shapely.is_valid`; repair trivial self-touching rings via `shapely.make_valid` and log a `WARN` if repaired.
3. **Containment Hierarchy:**
   - Identify `FloorPlate` polygon(s). If no explicit `floor_plate` layer polygon exists, compute the unary union of `unit_boundary` + `core` + `lobby_corridor` polygons and emit a `WARN(code="INFERRED_FLOORPLATE")`.
   - Assign each `Unit` polygon (`unit_boundary`) to its containing `FloorPlate` (using `representative_point()` inside polygon, or >80% overlap ratio).
   - Assign each `Room` and `Balcony` polygon to its containing `Unit` (if no `unit_boundary` layer exists, group connected rooms via adjacency components and emit `WARN(code="INFERRED_UNITS")`).
   - Assign `Lift`, `Staircase`, `Shaft`, and `Lobby/Corridor` polygons to `FloorPlate.core_elements`.
4. **Room Label & Role Classification:**
   - Collect all `TEXT` and `MTEXT` entities (converting coordinates to meters).
   - Match text entities whose insertion/anchor point falls strictly inside a room polygon (handling multi-line MTEXT like `M. BEDROOM\n12'-0" x 14'-6"`).
   - Fallback: if a small room (e.g., `TOI`, `WC`, `DUCT`) has no interior text, check for nearest unmatched text within `0.5m` of its boundary and flag `label_confidence="medium"`; if still unlabeled, name it `Room_<idx>` and emit `WARN(code="UNLABELED_ROOM")`.
   - Normalize label into canonical `RoomRole` enum via deterministic regex/synonym table (`M.BED`, `MBR`, `MASTER BED` -> `master_bedroom`; `TOI`, `BATH`, `WC` -> `toilet`; `KIT`, `KITCHEN` -> `kitchen`; `LIV`, `HALL`, `DRAWING` -> `living`; `DIN` -> `dining`; `BAL`, `SITOUT`, `DECK` -> `balcony`; `WASH`, `UTILITY` -> `utility`; `FOYER`, `ENTRY` -> `foyer`; `STORE`, `POOJA` -> `utility_or_pooja`, etc.).
   - Infer unit BHK count from count of `bedroom` + `master_bedroom` rooms (or unit label regex like `3BHK`), flagging mismatch as a warning.
5. **Typed Adjacency Detection (`geometry/adjacency.py`):**
   - For every pair of rooms `(A, B)` within the same unit (and unit rooms touching `lobby_corridor`):
     - Buffer each polygon slightly (`wall_thickness_tol_m = 0.35m` to bridge standard 115–230mm brick/AAC partition walls).
     - If a `door_or_opening` entity (block insert, arc, or line on `door_or_opening` layer) intersects the interface zone between buffered `A` and `B`: classify edge as `door` (if swing arc/door block present, extract width) or `opening` (if wide cased opening > 1.2m).
     - Else if buffered `A` and `B` share a boundary segment >= `0.6m` long: classify edge as `shared_wall`.
   - Entry door detection: find `door` edge between a unit's interior room (usually `foyer` or `living`) and the external `lobby_corridor` to determine **`entry_facing`** direction!
6. **Orientation (`north_angle_deg`):**
   - Priority: (1) `project.yaml` explicit `north_angle_deg`, (2) rotation angle of a `north_block` insert in DXF, (3) default `0.0` (+Y is North) with `WARN(code="ASSUMED_NORTH_UP")`.

---

### 5.3 Parser B: `.ifc` Parser (`ifcopenshell` + `shapely`)

1. **Spatial Tree Traversal:**
   - Read `IfcProject -> IfcSite -> IfcBuilding -> IfcBuildingStorey`.
   - Read IFC length unit conversion factor via `ifcopenshell.util.unit.calculate_unit_scale(model)` to normalize everything to meters.
   - Read `TrueNorth` vector from `IfcGeometricRepresentationContext` to compute `north_angle_deg`.
2. **Storey & Typical Floor Plate Detection:**
   - Process each `IfcBuildingStorey` ordered by elevation.
   - Compute a structural fingerprint per storey (room count + total space area rounded to 1m²) to automatically identify repeating typical floor plates (`is_typical=True`, `typical_repeat_count=N`).
3. **Space / Room Polygon Extraction:**
   - Iterate `IfcSpace` elements attached to each storey via `IfcRelAggregates`.
   - Extract 2D footprint polygons via `IfcSpace` `FootPrint` representation or 2D XY projection of `ifcopenshell.geom` triangulated mesh (using `shapely.unary_union` of ground-plane triangles / convex/alpha footprint at floor Z-slice).
   - Extract `Name`, `LongName`, and `Qto_SpaceBaseQuantities` (`NetFloorArea`, `GrossFloorArea`). Cross-check computed polygon area vs. IFC quantity set and flag deltas > 2%.
   - *Graceful fallback:* If an IFC model contains zero `IfcSpace` entities (a common real-world export omission), emit `QAWarning(severity="FAIL", code="MISSING_IFCSPACE", message="IFC contains no IfcSpace objects; export from Revit/ArchiCAD with Room/Space volumes enabled")` rather than producing fake numbers.
4. **Unit Grouping (`IfcZone`):**
   - Group spaces into apartments/units via `IfcZone` (`IfcRelAssignsToGroup`).
   - If `IfcZone` is absent, group spaces into connected unit clusters via `IfcDoor` traversal (excluding public corridors/stairs/lifts) and emit `WARN(code="INFERRED_UNITS_FROM_DOORS")`.
5. **Core Elements & Adjacencies:**
   - Map `IfcStair` / `IfcStairFlight` -> `staircase`, `IfcTransportElement` (PredefinedType `ELEVATOR`) -> `lift`, spaces named corridor/lobby/hallway -> `lobby_corridor`, vertical duct/shaft spaces -> `shaft`.
   - Build **exact** `door` edges by traversing `IfcDoor -> IfcRelFillsElement -> IfcOpeningElement -> IfcRelVoidsElement -> IfcWall` and matching `IfcRelSpaceBoundary` on both sides of the wall (falling back to geometric proximity of `IfcDoor` bounding box to adjacent `IfcSpace` polygons). Extract exact door `OverallWidth`.

---

### 5.4 Sidecar Text Extractor (`pymupdf`)
- Scans `docs/*.pdf`, `*.md`, `*.txt` inside each project folder.
- Extracts page text and structured tables (e.g., RERA schedules, specification notes) using `pymupdf` (`page.get_text("text")`).
- Chunks by page/heading and indexes into SQLite `documents_fts` tied to `project_id`.
- **Hard Rule:** Sidecar PDFs are strictly metadata/context and are never passed to geometry area calculators.

---

## 6. Canonical Intermediate Representation (IR) & Database Schema

### 6.1 Canonical IR Hierarchy (`building.json`)

```json
{
  "schema_version": "0.1.0",
  "project_id": "ambli_residency_2024",
  "name": "Ambli Residency",
  "city": "Ahmedabad",
  "micro_market": "Ambli-Bopal",
  "year": 2024,
  "typology": "residential_highrise",
  "developer": "Example Developers",
  "architect": "Studio X",
  "plot_area_sqm": 4200.0,
  "fsi_consumed": 2.7,
  "source_files": ["typical.dxf"],
  "qa_status": "PASS",
  "qa_warnings": [],
  "buildings": [
    {
      "building_id": "ambli_residency_2024::tower_a",
      "name": "Tower A",
      "floors_count": 14,
      "north_angle_deg": 0.0,
      "floorplates": [
        {
          "floor_id": "ambli_residency_2024::tower_a::typical",
          "level_label": "Typical (L2-L14)",
          "is_typical": true,
          "repeat_count": 13,
          "gross_area_sqm": 680.4,
          "total_unit_carpet_sqm": 496.2,
          "total_balcony_sqm": 52.8,
          "core_area_sqm": 74.1,
          "corridor_area_sqm": 57.3,
          "core_ratio_pct": 10.89,
          "corridor_ratio_pct": 8.42,
          "floor_efficiency_pct": 72.93,
          "units_count": 4,
          "lifts_count": 2,
          "staircases_count": 2,
          "units_per_lift": 2.0,
          "polygon_xy": [[0.0, 0.0], [28.0, 0.0], [28.0, 24.3], [0.0, 24.3]],
          "core_elements": [
            {
              "element_id": "core_lift_1",
              "element_type": "lift",
              "label": "Lift 1",
              "area_sqm": 5.4,
              "polygon_xy": [[12.0, 10.0], [14.0, 10.0], [14.0, 12.7], [12.0, 12.7]]
            }
          ],
          "units": [
            {
              "unit_id": "ambli_residency_2024::tower_a::typical::3BHK-A",
              "label": "3BHK-A",
              "bhk": 3,
              "is_corner_unit": true,
              "net_room_area_sqm": 124.05,
              "unit_carpet_sqm": 128.1,
              "declared_rera_carpet_sqm": 128.5,
              "rera_delta_pct": -0.31,
              "balcony_area_sqm": 13.2,
              "bua_est_sqm": 149.8,
              "sbua_est_sqm": 182.6,
              "loading_pct": 42.54,
              "entry_facing": "E",
              "polygon_xy": [[0.0, 0.0], [12.0, 0.0], [12.0, 13.0], [0.0, 13.0]],
              "rooms": [
                {
                  "room_id": "r_living",
                  "raw_label": "LIVING / DINING",
                  "role": "living",
                  "area_sqm": 32.4,
                  "area_sqft": 348.75,
                  "width_m": 4.5,
                  "length_m": 7.2,
                  "aspect_ratio": 1.6,
                  "vastu_quadrant": "NE",
                  "exterior_faces": ["N", "E"],
                  "has_west_exposure": false,
                  "has_exterior_wall": true,
                  "label_confidence": "high",
                  "polygon_xy": [[6.0, 6.0], [12.0, 6.0], [12.0, 11.4], [6.0, 11.4]]
                }
              ],
              "adjacencies": [
                {
                  "from_room": "r_foyer",
                  "to_room": "r_living",
                  "edge_type": "opening",
                  "width_m": 1.8
                },
                {
                  "from_room": "r_living",
                  "to_room": "r_kitchen",
                  "edge_type": "door",
                  "width_m": 0.9
                }
              ]
            }
          ]
        }
      ]
    }
  ]
}
```

### 6.2 Exact Geometry & Orientation Math Rules
- **Room Dimensions & Aspect Ratio:** Compute `polygon.minimum_rotated_rectangle` (MRBB). Let edge lengths be $a \le b$; then `width_m = a`, `length_m = b`, `aspect_ratio = b / a`. This catches poorly proportioned "bowling alley" rooms (`aspect_ratio > 2.5`) that raw area hides.
- **Exterior Wall & Cardinal Sun Exposure:** Take the boundary of the `FloorPlate` polygon. For each exterior edge segment of a room within `0.45m` of the `FloorPlate` boundary, compute its outward normal vector rotated by `-north_angle_deg`, and bucket into cardinal directions (`N`, `E`, `S`, `W`). Set `has_west_exposure = "W" in exterior_faces`.
- **Vastu 8-Quadrant Calculation (`geometry/orientation.py`):**
  - Compute vector from `unit_polygon.centroid` to `room_polygon.centroid`, rotated by `-north_angle_deg`.
  - If distance from unit centroid is `< 15%` of unit radius -> `CENTER` (Brahmasthan).
  - Otherwise bucket bearing angle into 8 equal 45° sectors: `N` (`337.5°–22.5°`), `NE` (`22.5°–67.5°`), `E` (`67.5°–112.5°`), `SE` (`112.5°–157.5°`), `S` (`157.5°–202.5°`), `SW` (`202.5°–247.5°`), `W` (`247.5°–292.5°`), `NW` (`292.5°–337.5°`).
- **Corner Unit Detection:** A unit is `is_corner_unit = True` if its exterior wall segments span at least two roughly perpendicular cardinal faces (e.g., `N` + `E`, or `S` + `W`).

### 6.3 SQLite Portfolio Schema (`compiled/portfolio.sqlite`)

```sql
CREATE TABLE projects (
    project_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT,
    micro_market TEXT,
    year INTEGER,
    typology TEXT,
    developer TEXT,
    architect TEXT,
    plot_area_sqm REAL,
    fsi_consumed REAL,
    qa_status TEXT NOT NULL,          -- PASS | WARN | FAIL
    warning_count INTEGER DEFAULT 0,
    compiled_dir TEXT NOT NULL,
    ingested_at TEXT NOT NULL
);

CREATE TABLE floorplates (
    floor_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    building_name TEXT NOT NULL,
    level_label TEXT NOT NULL,
    is_typical INTEGER NOT NULL,
    repeat_count INTEGER DEFAULT 1,
    north_angle_deg REAL DEFAULT 0.0,
    gross_area_sqm REAL,
    total_unit_carpet_sqm REAL,
    total_balcony_sqm REAL,
    core_area_sqm REAL,
    corridor_area_sqm REAL,
    core_ratio_pct REAL,
    corridor_ratio_pct REAL,
    floor_efficiency_pct REAL,
    units_count INTEGER,
    lifts_count INTEGER,
    staircases_count INTEGER,
    units_per_lift REAL,
    qa_image_path TEXT
);

CREATE TABLE units (
    unit_id TEXT PRIMARY KEY,
    floor_id TEXT NOT NULL REFERENCES floorplates(floor_id) ON DELETE CASCADE,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    bhk INTEGER,
    is_corner_unit INTEGER,
    net_room_area_sqm REAL,
    unit_carpet_sqm REAL,
    unit_carpet_sqft REAL,
    declared_rera_carpet_sqm REAL,
    rera_delta_pct REAL,
    balcony_area_sqm REAL,
    bua_est_sqm REAL,
    sbua_est_sqm REAL,
    loading_pct REAL,
    entry_facing TEXT                 -- N | NE | E | SE | S | SW | W | NW | UNKNOWN
);

CREATE TABLE rooms (
    room_pk INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id TEXT NOT NULL REFERENCES units(unit_id) ON DELETE CASCADE,
    room_id TEXT NOT NULL,
    raw_label TEXT,
    role TEXT NOT NULL,
    area_sqm REAL,
    area_sqft REAL,
    width_m REAL,
    length_m REAL,
    aspect_ratio REAL,
    vastu_quadrant TEXT,
    exterior_faces TEXT,              -- JSON array e.g. '["N","E"]'
    has_west_exposure INTEGER,
    has_exterior_wall INTEGER,
    label_confidence TEXT
);

CREATE TABLE adjacencies (
    adj_pk INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id TEXT NOT NULL REFERENCES units(unit_id) ON DELETE CASCADE,
    from_room TEXT NOT NULL,
    to_room TEXT NOT NULL,
    edge_type TEXT NOT NULL,          -- door | opening | shared_wall
    width_m REAL
);

CREATE TABLE qa_warnings (
    warn_pk INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    floor_id TEXT,
    severity TEXT NOT NULL,           -- INFO | WARN | FAIL
    code TEXT NOT NULL,
    message TEXT NOT NULL
);

CREATE VIRTUAL TABLE documents_fts USING fts5(
    project_id UNINDEXED,
    source_file,
    section,
    content
);
```

---

## 7. Derived Artifacts & Visual QA Engine

Every compiled project folder (`compiled/<project_id>/`) contains:
1. **`building.json`** — The canonical, lossless spatial IR (source of truth).
2. **`summary.md`** — Concise human- and LLM-readable dossier containing:
   - Project header metadata & QA status badge.
   - Typical floor plate metrics table (gross area, efficiency %, core %, corridor %, lifts/unit).
   - Unit mix summary table (carpet sq m & sq ft, loading %, entry facing, corner flag, RERA delta).
   - List of any QA warnings.
3. **`topology.mmd`** — Derived Mermaid diagram per unit showing room connectivity, typed edges, and compact metrics:
   ```mermaid
   graph LR
     foyer["Foyer<br/>4.2 m² (E)"] == "opening 1.8m" ==> living["Living/Dining<br/>32.4 m² (NE)"]
     living -- "door 0.9m" --> kitchen["Kitchen<br/>10.8 m² (SE)"]
     kitchen -- "door 0.8m" --> utility["Wash/Utility<br/>3.6 m² (SE)"]
     living == "opening 2.4m" ==> bal["Balcony<br/>13.2 m² (N)"]
     living -- "door 0.9m" --> mbed["Master Bed<br/>18.5 m² (SW)"]
     mbed -- "door 0.75m" --> mtoi["M. Toilet<br/>4.8 m² (W)"]
   ```
   *(Mermaid is strictly a derived view; never parsed back as geometry truth.)*
4. **`floor_<level>_qa.png`** — High-resolution (1600px wide) annotated top-down PNG rendered cleanly via `matplotlib`:
   - Soft pastel fills by `RoomRole` (e.g., bedrooms blue-tint, living warm sand, kitchen amber, toilets teal, balconies mint, core dark slate gray, corridors light gray).
   - Crisp unit boundary outlines + room labels showing `Role`, `Area (sq ft / m²)`, and `W×L`.
   - Clear **North Arrow**, **Scale Bar (meters & feet)**, and a **Legend / KPI header bar** (Efficiency %, Core %, Units, QA Status).
   - Red dashed outlines / callout markers on any polygon with a `WARN`/`FAIL` QA flag.

### QA Engine Rules (`geometry/qa.py`)
Every ingestion run evaluates deterministic QA checks and sets `project.qa_status`:
- **`FAIL`** (blocks silent inclusion in benchmark rankings unless `--include-failed` is passed):
  - Zero valid room polygons extracted.
  - Missing `IfcSpace` in IFC file.
  - Overlapping room polygons within the same unit exceeding `5%` of the smaller room's area.
  - RERA delta > `5.0%` against `declared_rera_carpet_by_unit`.
- **`WARN`** (indexed, clearly flagged in MCP responses and HTML dashboard):
  - Any unclosed polyline skipped on a mapped polygon layer.
  - Unlabeled room polygons (`Room_X`).
  - RERA delta between `1.0%` and `5.0%`.
  - Assumed North (`north_angle_deg` not explicitly found in file or `project.yaml`).
  - Inferred floorplate or inferred unit boundaries.
  - Suspicious room proportions (`aspect_ratio > 3.5` for habitable rooms like bedrooms/living).
- **`PASS`**: Zero `FAIL` and zero `WARN` checks (or only `INFO` notices).

---

## 8. MCP Server Contract (`estaite serve`)

Built with `FastMCP` (`mcp` Python SDK), exposing **7 deterministic portfolio-level tools**. Default transport is `stdio` (plug-and-play with Claude Desktop, Cursor, Windsurf, Antigravity), with optional `--transport streamable-http --port 8765`.

### Tool 1: `list_projects`
- **Parameters:** `city: str | None`, `typology: str | None`, `qa_status: str | None`
- **Returns:** JSON list of indexed projects with `project_id`, `name`, `city`, `year`, `typology`, `floors_count`, `typical_efficiency_pct`, `unit_mix` (e.g., `{"3BHK": 4}`), `qa_status`, `warning_count`.

### Tool 2: `search_units`
- **Parameters:**
  - `bhk: int | None`
  - `min_carpet_sqft: float | None`, `max_carpet_sqft: float | None`
  - `max_loading_pct: float | None`
  - `entry_facing: list[str] | None` (e.g., `["N", "E", "NE"]`)
  - `corner_only: bool = False`
  - `require_room_vastu: dict[str, list[str]] | None` (e.g., `{"kitchen": ["SE", "NW"], "master_bedroom": ["SW"]}`)
  - `exclude_west_bedrooms: bool = False`
  - `sort_by: Literal["loading_pct", "carpet_sqft", "floor_efficiency_pct"] = "loading_pct"`
  - `limit: int = 20`
- **Returns:** Ranked list of matching units across the entire portfolio with exact SQL-computed metrics, project name, unit ID, and QA confidence flag.

### Tool 3: `benchmark_efficiency`
- **Parameters:** `group_by: Literal["project", "bhk", "city", "typology"] = "project"`, `include_warn: bool = True`
- **Returns:** Portfolio aggregate table: min/median/max `floor_efficiency_pct`, `core_ratio_pct`, `corridor_ratio_pct`, `loading_pct`, `units_per_lift`, plus top/bottom outlier projects.

### Tool 4: `compare_floorplates`
- **Parameters:** `project_ids: list[str]` (2 to 6 projects)
- **Returns:** Structured side-by-side comparison matrix across typical floor plates: gross area, total carpet area, efficiency %, core %, corridor %, lift/stair counts, units/floor, corner-unit %, unit mix, and QA warnings.

### Tool 5: `get_unit_dossier`
- **Parameters:** `unit_id: str`
- **Returns:** Complete unit package: unit KPIs, full room table (`role`, `area_sqm`, `area_sqft`, `width_m × length_m`, `aspect_ratio`, `vastu_quadrant`, `exterior_faces`, `has_west_exposure`), typed adjacency list, and derived `topology.mmd` Mermaid block.

### Tool 6: `get_floor_visual`
- **Parameters:** `floor_id: str`
- **Returns:** Native MCP `ImageContent` (`image/png`) of `floor_<level>_qa.png` alongside a short caption of floor metrics and QA warnings—enabling vision-capable LLMs (Claude, GPT-4o/5, Gemini) to visually inspect layout geometry alongside deterministic numbers.

### Tool 7: `search_notes`
- **Parameters:** `query: str`, `project_id: str | None`, `limit: int = 10`
- **Returns:** Ranked FTS5 excerpts from `project.yaml` notes and optional sidecar PDFs/specs with `project_id`, `source_file`, and snippet.

---

## 9. CLI Interface & Static HTML Portfolio Dashboard

### 9.1 CLI Commands (`estaite`)
```bash
# Bootstrap the built-in demo portfolio (3 synthetic PreDCR DXF towers + open IFC samples)
estaite init-demo ./demo_portfolio

# Ingest an entire portfolio directory (or single project) into compiled/ + portfolio.sqlite
estaite ingest ./demo_portfolio --out ./compiled --profile predcr_gujarat

# Print QA audit report for one or all projects (warnings, RERA deltas, paths to qa PNGs)
estaite qa ./compiled [--project ambli_residency_2024]

# Generate a self-contained static HTML visual comparison dashboard
estaite report ./compiled --out ./compiled/report.html

# Start the MCP server pointing at the compiled knowledge base
estaite serve ./compiled [--transport stdio|http]
```

### 9.2 Static HTML Comparison Dashboard (`report.html`)
Generated via Jinja2 with inline CSS/JS (zero Node/React build step, opens directly in any browser or can be emailed/shared internally with developer principals):
- **Portfolio Summary Header:** Total projects, typical floor plates, units indexed, average efficiency %, QA pass/warn/fail counts.
- **Interactive Filter & Sort Table:** Filter units by BHK, carpet sq ft range, max loading %, entry facing, and Vastu checks; sort by efficiency or core ratio.
- **Side-by-Side Floor Plate Visual Comparison:** Pick any 2–3 projects to inspect their `floor_qa.png` visuals and KPI deltas side by side.
- **QA Verification Drawer:** Inspect extraction warnings and RERA area deltas per project before trusting numbers in underwriting.

---

## 10. Demo Corpus, Validation & Testing Strategy

### 10.1 Built-In Demo Corpus (`examples/`)
So any developer or architect cloning `estaite` gets an immediate, verifiable demo without hunting for proprietary `.dwg` files:
1. **`examples/generate_demo_dxf.py`:** Programmatically generates 3 realistic, architecturally coherent PreDCR-layered residential high-rise typical floor plates using `ezdxf`:
   - **`ambli_residency_3bhk`**: 4× corner 3BHK units (~1,350–1,420 sq ft carpet), central twin-lift + dual-stair core, balanced North/East entries, ~73% efficiency.
   - **`bopal_heights_2bhk`**: 6× compact 2BHK units (~820–910 sq ft carpet), double-loaded corridor, higher corridor ratio, mixed East/West exposure, ~67% efficiency.
   - **`sg_highway_4bhk`**: 2× large luxury 4BHK floor-through units (~2,400 sq ft carpet), private foyer, high lift-to-unit ratio, Vastu-aligned SE kitchens & SW master suites, ~76% efficiency.
   - Because these are generated from exact coordinate specs, ground-truth areas, aspect ratios, adjacencies, and Vastu quadrants are known to 0.01% precision for automated testing.
2. **Public Open-Source `.ifc` Samples:** 2–3 small permissively licensed open-BIM `.ifc` building models (e.g., buildingSMART / IfcOpenShell sample residential/office models) with accompanying `project.yaml` files.

### 10.2 Automated Test Suite (`pytest`)
- **Geometry & Math Invariants:** Unit conversions (`mm`/`ft`/`m`), MRBB aspect ratio on rotated polygons, 8-quadrant Vastu calculations under arbitrary `north_angle_deg` rotations (0°, 45°, 90°, 180°, 235°), exterior face cardinal detection, RERA delta math.
- **DXF Parser Golden Tests:** Run parser over generated PreDCR DXFs; assert `<0.1%` area error, exact unit/room counts, exact typed adjacency edges (`door` vs `opening` vs `shared_wall`), and exact `entry_facing`.
- **IFC Parser Golden Tests:** Run parser over sample `.ifc` models; verify storey detection, space area extraction, door adjacency traversal, and graceful `FAIL` handling when `IfcSpace` is stripped.
- **QA Fault-Injection Tests:** Deliberately inject unclosed polylines, overlapping rooms, unlabeled polygons, and >5% RERA mismatches into test fixtures and verify exact `WARN`/`FAIL` codes.
- **MCP Tool Contract Tests:** Execute all 7 MCP tools programmatically against the compiled demo SQLite DB and verify deterministic outputs and valid PNG payload bytes from `get_floor_visual`.

### 10.3 Real-World Calibration Benchmark (Post-POC Gate)
Before expanding features or approaching clients:
- Obtain **3–5 actual completed project folders** from Ahmedabad/Gujarat architects or in-house developer planning teams (real PreDCR `.dxf` / converted `.dwg` files + their actual RERA carpet area sheets).
- Calibrate `profiles/predcr_gujarat.yaml` against real municipal layer quirks (nested blocks, MTEXT formatting, wall-thickness conventions).
- **Success bar:** Achieve **< 1.0% area error** against real RERA carpet area tables with zero manual geometry editing, and verify that all 7 MCP tools answer real underwriting/benchmarking questions accurately inside Claude Desktop / Cursor.

---

## 11. Known Edge Cases & Engineering Guardrails

1. **DXF Unit Ambiguity:** Many Indian AutoCAD files are drawn in **feet/inches** or **millimeters** while `$INSUNITS` is left at `0` (Unitless). Guardrail: sanity-check median room area—if a "Bedroom" computes to `140 m²` (likely feet² treated as m²) or `0.00014 m²` (mm treated as m), emit a high-severity `QAWarning(code="SUSPECT_DRAWING_UNITS")` immediately.
2. **RERA Internal Partition Wall Nuance:** PreDCR `_Room` polygons typically trace inner clear room boundaries (excluding internal 115mm partition walls), whereas legal RERA carpet area *includes* internal partition walls (typically +3% to +5% over net room sum). Guardrail: always store both `net_room_area_sqm` (sum of room polygons) and `unit_carpet_sqm` (from `_UnitBUA`/`_Carpet` outer-inner boundary when present), clearly documenting the basis in `summary.md` and MCP responses so nobody mistakes net clear area for legal RERA carpet area.
3. **Nested Blocks & XREFs in DXF:** Door swings and furniture often live inside `INSERT` block references. Guardrail: explode/virtual-entity inspect `INSERT` blocks on `door_or_opening` layers (`entity.virtual_entities()`) while ignoring furniture/annotation layers completely.
4. **Messy IFC Exports Without `IfcSpace`:** Many Revit exports omit `IfcSpace` unless explicitly configured. Guardrail: fail cleanly with an actionable export instruction rather than returning silent empty rows.
5. **Multimodal Image Legibility:** Cluttered architectural linework makes vision models hallucinate labels. Guardrail: `floor_qa.png` renders simplified clean filled polygons with large high-contrast sans-serif typography, never raw dense CAD hatching or dimension clutter.
