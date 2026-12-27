---
name: portfolio-benchmarking
description: Benchmark historical residential and commercial floor plates across an entire compiled portfolio using read-only SQLite + FTS5 queries and annotated QA visuals. Use when asked to compare towers, rank carpet efficiency, core ratio, corridor waste, loading %, units per lift, unit mixes, or search project RERA/spec notes.
---

# Portfolio Benchmarking Playbook

Use `estaite`'s deterministic primitives to produce audit-grade real-estate and floor-plate benchmarks without mental arithmetic.

## Workflow

1. **Map the portfolio (`inspect_schema`)**:
   - Confirm indexed projects, their `qa_status`, and exact column names.
   - Note any `qa_status = 'FAIL'` projects so you exclude them from rankings (and disclose the exclusion).

2. **Run a batched SQL benchmark (`query_portfolio_sql`)**:
   Combine core portfolio queries in a single `queries={...}` batch call:

   ```sql
   -- floorplates: typical plate efficiency & core/corridor breakdown
   SELECT
     p.project_id, p.name, p.city, p.year, p.qa_status,
     f.level_label, f.gross_area_sqm, f.total_unit_carpet_sqm,
     f.floor_efficiency_pct, f.core_ratio_pct, f.corridor_ratio_pct,
     f.units_count, f.lifts_count, f.staircases_count, f.units_per_lift
   FROM floorplates f
   JOIN projects p ON f.project_id = p.project_id
   WHERE f.is_typical = 1 AND p.qa_status != 'FAIL'
   ORDER BY f.floor_efficiency_pct DESC
   ```

   ```sql
   -- bhk_summary: carpet & loading distribution by BHK
   SELECT
     u.bhk,
     COUNT(*) AS unit_count,
     ROUND(MIN(u.unit_carpet_sqft), 0) AS min_sqft,
     ROUND(AVG(u.unit_carpet_sqft), 0) AS avg_sqft,
     ROUND(MAX(u.unit_carpet_sqft), 0) AS max_sqft,
     ROUND(MIN(u.loading_pct), 1) AS min_load_pct,
     ROUND(AVG(u.loading_pct), 1) AS avg_load_pct,
     ROUND(MAX(u.loading_pct), 1) AS max_load_pct,
     ROUND(100.0 * SUM(u.is_corner_unit) / COUNT(*), 1) AS corner_pct
   FROM units u
   JOIN floorplates f ON u.floor_id = f.floor_id
   JOIN projects p ON u.project_id = p.project_id
   WHERE f.is_typical = 1 AND p.qa_status != 'FAIL' AND u.bhk IS NOT NULL
   GROUP BY u.bhk
   ORDER BY u.bhk
   ```

   ```sql
   -- warnings: surface RERA deltas and extraction caveats
   SELECT w.project_id, w.severity, w.code, w.message
   FROM qa_warnings w
   ORDER BY w.project_id, w.severity
   ```

3. **Search sidecar specs & lessons learned (`documents_fts`)** when relevant:
   ```sql
   SELECT d.project_id, p.name, d.source_file,
          snippet(documents_fts, 3, '[', ']', '...', 24) AS excerpt
   FROM documents_fts d
   JOIN projects p ON d.project_id = p.project_id
   WHERE documents_fts MATCH '"lift" OR "AAC" OR "basement" OR "RERA"'
   ORDER BY bm25(documents_fts)
   LIMIT 10
   ```

4. **Visually ground top & bottom performers (`get_visual`)**:
   - Call `get_visual(project_id=...)` on the highest- and lowest-efficiency towers so you explain *spatial causes* (e.g., double-loaded corridor waste vs. compact central core, private lift lobbies, corner wrap).

## Output Checklist
- Present a clean Markdown comparison table with exact units (`m²`, `sq ft`, `%`).
- Explicitly state any `WARN` flags, `rera_delta_pct`, or excluded `FAIL` projects.
- Separate deterministic measurements from architectural recommendations.
