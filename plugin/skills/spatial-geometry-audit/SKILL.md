---
name: spatial-geometry-audit
description: Run deterministic 2D Shapely geometric measurements and design-rule compliance audits directly on lossless compiled floor-plate polygons via `run_geometry_check`, without loading raw coordinates into context. Use for clearance checks, wet-wall plumbing shaft proximity, lift-to-unit distances, daylight facade perimeter ratios, room aspect ratios, and CGDCR or developer brief compliance scorecards.
---

# Spatial Geometry Audit Playbook

Use `run_geometry_check` whenever a question requires geometric measurement beyond pre-computed SQL columns. All polygons stay inside the read-only Shapely sandbox; only compact measurement summaries return to context.

## Sandbox API Quick Reference
- **Variables:** `floor`, `units`, `rooms`, `core`, `adjacencies`
- **Helpers:** `distance_m(a, b)`, `centroid_distance_m(a, b)`, `overlap_area_sqm(a, b)`, `perimeter_m(a)`, `exterior_wall_length_m(a, tol_m=0.45)`, `nearest(item, candidates)`, `rooms_by_role(roles)`, `core_by_type(types)`, `math`, `mean`, `median`, `Point`, `LineString`, `Polygon`, `unary_union`, `nearest_points`
- **Constraints:** Read-only AST (no `import`, no `while`, no dunder attributes, max 16 KB output). Always assign `result = ...`.

## Proven Recipes

### 1. Wet-Wall Stacking (Toilet & Kitchen Proximity to Plumbing Shafts)
```python
shafts = core_by_type("shaft")
wet_rooms = rooms_by_role(["toilet", "kitchen"])
result = {
    "shaft_count": len(shafts),
    "wet_rooms": [
        {
            "unit": r["unit_label"],
            "room": r["raw_label"],
            "role": r["role"],
            "nearest_shaft_m": nearest(r, shafts)["distance_m"] if shafts else None,
        }
        for r in wet_rooms
    ],
}
```

### 2. Daylight Exterior Facade Ratio per Unit
```python
result = []
for u in units:
    perim = perimeter_m(u)
    ext = exterior_wall_length_m(u)
    result.append({
        "unit": u["label"],
        "perimeter_m": perim,
        "exterior_facade_m": ext,
        "daylight_ratio_pct": round((ext / perim) * 100.0, 1) if perim > 0 else 0.0,
        "is_corner": u["is_corner_unit"],
    })
```

### 3. Lift-to-Unit Access Distance
```python
lifts = core_by_type("lift")
result = [
    {
        "unit": u["label"],
        "nearest_lift_m": nearest(u, lifts)["distance_m"] if lifts else None,
        "centroid_to_lift_m": min(centroid_distance_m(u, l) for l in lifts) if lifts else None,
    }
    for u in units
]
```

### 4. Declarative Design-Rule / CGDCR Compliance Scorecard
```python
bedrooms = rooms_by_role(["master_bedroom", "bedroom"])
kitchens = rooms_by_role("kitchen")
habitable = rooms_by_role(["living", "dining", "living_dining", "master_bedroom", "bedroom", "kitchen"])

checks = [
    {
        "rule": "Bedroom min clear width >= 3.0m",
        "pass": all(r["width_m"] >= 3.0 for r in bedrooms),
        "violations": [{"unit": r["unit_label"], "room": r["raw_label"], "width_m": r["width_m"]} for r in bedrooms if r["width_m"] < 3.0],
    },
    {
        "rule": "Kitchen area >= 5.5 sqm",
        "pass": all(r["area_sqm"] >= 5.5 for r in kitchens),
        "violations": [{"unit": r["unit_label"], "room": r["raw_label"], "area_sqm": r["area_sqm"]} for r in kitchens if r["area_sqm"] < 5.5],
    },
    {
        "rule": "Habitable room aspect ratio <= 2.8",
        "pass": all(r["aspect_ratio"] <= 2.8 for r in habitable),
        "violations": [{"unit": r["unit_label"], "room": r["raw_label"], "aspect_ratio": r["aspect_ratio"]} for r in habitable if r["aspect_ratio"] > 2.8],
    },
    {
        "rule": "Typical floor efficiency >= 70%",
        "pass": floor["floor_efficiency_pct"] >= 70.0,
        "measured_pct": floor["floor_efficiency_pct"],
    },
]
result = {"floor_id": floor["floor_id"], "passed": sum(c["pass"] for c in checks), "total": len(checks), "checks": checks}
```

## Verification Step
After identifying any failing room or high-distance outlier, call `get_visual(project_id=...)` to verify the physical geometry visually before making design recommendations.
