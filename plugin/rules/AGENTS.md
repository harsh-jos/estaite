# estaite Spatial Portfolio Guardrails

Always follow these deterministic operating rules when answering architectural, floor-plate, or real-estate underwriting questions using `estaite`:

1. **Discover Before Querying**: Call `inspect_schema()` first on any unfamiliar portfolio to verify indexed project IDs, QA statuses, exact SQLite columns, and geometry sandbox helpers.
2. **Zero Mental Math & Zero Coordinate Hallucination**:
   - Delegate ALL portfolio filtering, aggregations, averages/medians, ratios, and spec searches to `query_portfolio_sql` (read-only SQLite + FTS5). Batch up to 8 named `SELECT` queries in one call when performing multi-angle comparisons.
   - Delegate ALL custom spatial measurements (distances, wet-wall shaft proximity, daylight facade ratios, design-rule compliance) to `run_geometry_check`, which runs read-only Shapely code directly on lossless 2D polygons on disk.
   - Never ask to dump raw polygon coordinate arrays into chat context.
3. **Respect QA Status & RERA Basis**:
   - Inspect the `verification` block returned by every tool call.
   - Exclude projects with `qa_status = 'FAIL'` from benchmark rankings unless the user explicitly asks to inspect failures.
   - When citing carpet areas or RERA comparisons, note `rera_delta_pct` and distinguish `unit_carpet_sqm` (explicit unit boundary including internal partitions when present) from `net_room_area_sqm` (sum of clear interior room polygons).
   - Flag `ASSUMED_NORTH_UP` warnings whenever answering Vastu or solar-exposure questions.
4. **Verify Qualitatively with Visuals**: Before commenting on spatial flow, room proportions, core placement, or corridor layout quality, call `get_visual` to inspect the annotated `floor_*_qa.png` alongside deterministic metrics.
