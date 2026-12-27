---
name: vastu-and-layout-review
description: Screen apartment layouts for Vastu 8-quadrant alignment, entry orientation, West-sun solar exposure, room-to-room adjacency topology, and qualitative layout review using `query_portfolio_sql`, `get_unit_context`, and `get_visual`. Use for Indian residential Vastu screening, solar/climate orientation audits, or detailed single-unit layout critiques.
---

# Vastu, Solar Exposure & Layout Review Playbook

Combine deterministic SQL orientation filters, pre-computed door/wall topology graphs, and visual floor-plate inspection.

## Workflow

1. **Check North Orientation Confidence First (`query_portfolio_sql`)**:
   Always inspect `floorplates.north_angle_deg` and check `qa_warnings` for `code = 'ASSUMED_NORTH_UP'`. Never present Vastu results as certified if North was assumed without explicitly noting it.

2. **Screen Units Deterministically (`query_portfolio_sql`)**:
   ```sql
   SELECT
     p.name AS project_name,
     u.unit_id, u.label, u.bhk,
     ROUND(u.unit_carpet_sqft, 0) AS carpet_sqft,
     u.loading_pct, u.entry_facing, u.is_corner_unit,
     f.north_angle_deg,
     (SELECT GROUP_CONCAT(r.vastu_quadrant) FROM rooms r WHERE r.unit_id = u.unit_id AND r.role = 'kitchen') AS kitchen_quads,
     (SELECT GROUP_CONCAT(r.vastu_quadrant) FROM rooms r WHERE r.unit_id = u.unit_id AND r.role = 'master_bedroom') AS mbed_quads,
     (SELECT COUNT(*) FROM rooms r WHERE r.unit_id = u.unit_id AND r.role IN ('bedroom','master_bedroom') AND r.has_west_exposure = 1) AS west_bedrooms
   FROM units u
   JOIN floorplates f ON u.floor_id = f.floor_id
   JOIN projects p ON u.project_id = p.project_id
   WHERE f.is_typical = 1 AND p.qa_status != 'FAIL'
   ORDER BY west_bedrooms ASC, u.loading_pct ASC
   ```

   Common Vastu & climate filters to compose into `WHERE`:
   - **Preferred entry:** `u.entry_facing IN ('N', 'NE', 'E')`
   - **Agni (SE) or Vayu (NW) kitchen:** `EXISTS (SELECT 1 FROM rooms r WHERE r.unit_id = u.unit_id AND r.role = 'kitchen' AND r.vastu_quadrant IN ('SE', 'NW'))`
   - **South-West master bedroom:** `EXISTS (SELECT 1 FROM rooms r WHERE r.unit_id = u.unit_id AND r.role = 'master_bedroom' AND r.vastu_quadrant = 'SW')`
   - **Zero hot West-facing bedrooms:** `u.bhk IS NOT NULL AND NOT EXISTS (SELECT 1 FROM rooms r WHERE r.unit_id = u.unit_id AND r.role IN ('bedroom', 'master_bedroom') AND r.has_west_exposure = 1)`

3. **Inspect Room Proportions & Circulation Topology (`get_unit_context`)**:
   - Review `rooms` for narrow/bowling-alley proportions (`aspect_ratio > 2.4`), natural light (`has_exterior_wall`), and exterior faces.
   - Review `adjacencies` / `topology_mermaid` for architectural flow:
     - Does the foyer buffer the living room from direct corridor sightlines?
     - Does the kitchen have direct access to a wash/utility yard?
     - Are toilets cleanly accessed without opening directly into the dining/kitchen zone?

4. **Visually Verify (`get_visual`)**:
   - Call `get_visual(floor_id=...)` to inspect the annotated floor plate render and North arrow before writing your layout critique.
