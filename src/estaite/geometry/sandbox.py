"""Safe, read-only Shapely geometry sandbox for deterministic on-demand spatial measurements.

Loads lossless 2D polygons from a project's `building.json` on disk so the LLM can run
arbitrary spatial checks (clearances, distances, wet-wall shaft proximity, facade ratios,
CGDCR rule audits) WITHOUT raw coordinates ever entering the LLM context window.
"""

from __future__ import annotations

import ast
import json
import math
import statistics
from pathlib import Path
from typing import Any

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points, unary_union

from estaite.geometry.metrics import xy_to_polygon
from estaite.models.ir import FloorPlate, ProjectIR

MAX_RESULT_BYTES = 16_384
MAX_RANGE_STEPS = 10_000

_FORBIDDEN_NAMES = frozenset({
    "__import__",
    "breakpoint",
    "compile",
    "delattr",
    "dir",
    "eval",
    "exec",
    "getattr",
    "globals",
    "hasattr",
    "input",
    "locals",
    "memoryview",
    "open",
    "setattr",
    "type",
    "vars",
})


class SandboxSecurityError(ValueError):
    """Raised when sandboxed geometry code violates read-only AST safety rules."""


def _validate_ast(code: str) -> ast.Module:
    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        raise SandboxSecurityError(f"Syntax error in geometry check: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.Delete)):
            raise SandboxSecurityError(f"Disallowed statement: {type(node).__name__}")
        if isinstance(node, (ast.AsyncFunctionDef, ast.Await, ast.AsyncFor, ast.AsyncWith, ast.With)):
            raise SandboxSecurityError(f"Disallowed construct: {type(node).__name__}")
        if isinstance(node, ast.While):
            raise SandboxSecurityError("`while` loops are disallowed in geometry sandbox; use bounded `for` loops.")
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            raise SandboxSecurityError(f"Access to private/dunder attribute '{node.attr}' is blocked.")
        if isinstance(node, ast.Name):
            if node.id in _FORBIDDEN_NAMES or (node.id.startswith("__") and node.id != "_"):
                raise SandboxSecurityError(f"Access to '{node.id}' is blocked.")
    return tree


def _safe_range(*args: int):
    r = range(*args)
    if len(r) > MAX_RANGE_STEPS:
        raise SandboxSecurityError(f"range() exceeds max allowed {MAX_RANGE_STEPS} iterations.")
    return r


def _to_geom(obj: Any):
    if isinstance(obj, dict) and "polygon" in obj:
        return obj["polygon"]
    return obj


def _json_safe(val: Any) -> Any:
    """Recursively serialize results cleanly while stripping raw Polygon objects."""
    if val is None or isinstance(val, (bool, int, float, str)):
        if isinstance(val, float):
            return round(val, 4)
        return val
    if isinstance(val, Polygon):
        return {"type": "Polygon", "area_sqm": round(float(val.area), 3), "perimeter_m": round(float(val.length), 3)}
    if isinstance(val, Point):
        return {"type": "Point", "x": round(float(val.x), 3), "y": round(float(val.y), 3)}
    if isinstance(val, LineString):
        return {"type": "LineString", "length_m": round(float(val.length), 3)}
    if isinstance(val, (list, tuple, set)):
        return [_json_safe(v) for v in val]
    if isinstance(val, dict):
        return {str(k): _json_safe(v) for k, v in val.items() if k != "polygon"}
    return str(val)


def _find_floorplate(compiled_dir: Path, floor_id: str | None = None, project_id: str | None = None) -> tuple[ProjectIR, FloorPlate]:
    """Locate ProjectIR + FloorPlate from compiled/<project_id>/building.json."""
    target_pid = project_id
    if not target_pid and floor_id and "::" in floor_id:
        target_pid = floor_id.split("::", 1)[0]

    candidates: list[Path] = []
    if target_pid:
        p = compiled_dir / target_pid / "building.json"
        if p.is_file():
            candidates.append(p)
    if not candidates:
        candidates = sorted(compiled_dir.glob("*/building.json"))

    for bpath in candidates:
        proj = ProjectIR.model_validate_json(bpath.read_text(encoding="utf-8"))
        for bldg in proj.buildings:
            for fp in bldg.floorplates:
                if floor_id and fp.floor_id == floor_id:
                    return proj, fp
        if target_pid and proj.project_id == target_pid and not floor_id:
            all_fps = [fp for b in proj.buildings for fp in b.floorplates]
            if all_fps:
                typical = next((fp for fp in all_fps if fp.is_typical), all_fps[0])
                return proj, typical

    raise FileNotFoundError(
        f"Floorplate not found for floor_id={floor_id!r}, project_id={project_id!r} in {compiled_dir}."
    )


def run_geometry_sandbox(
    compiled_dir: Path,
    code: str,
    floor_id: str | None = None,
    project_id: str | None = None,
) -> dict[str, Any]:
    """Execute read-only Shapely geometry code against a compiled floorplate's exact 2D polygons.

    The script must assign its output to `result` (or end with an expression). Raw polygon
    vertices are automatically stripped from serialized output to keep LLM context clean.
    """
    tree = _validate_ast(code)
    project, fp = _find_floorplate(compiled_dir, floor_id=floor_id, project_id=project_id)

    fp_poly = xy_to_polygon(fp.polygon_xy)
    floor_ctx = {
        "floor_id": fp.floor_id,
        "project_id": project.project_id,
        "project_name": project.name,
        "level_label": fp.level_label,
        "is_typical": fp.is_typical,
        "north_angle_deg": fp.north_angle_deg,
        "gross_area_sqm": fp.gross_area_sqm,
        "floor_efficiency_pct": fp.floor_efficiency_pct,
        "core_ratio_pct": fp.core_ratio_pct,
        "corridor_ratio_pct": fp.corridor_ratio_pct,
        "units_per_lift": fp.units_per_lift,
        "polygon": fp_poly,
    }

    core_ctx: list[dict[str, Any]] = []
    for c in fp.core_elements:
        core_ctx.append({
            "element_id": c.element_id,
            "element_type": c.element_type,
            "label": c.label,
            "area_sqm": c.area_sqm,
            "polygon": xy_to_polygon(c.polygon_xy),
        })

    units_ctx: list[dict[str, Any]] = []
    rooms_ctx: list[dict[str, Any]] = []
    adjacencies_ctx: list[dict[str, Any]] = []

    for u in fp.units:
        u_rooms: list[dict[str, Any]] = []
        for r in u.rooms:
            r_dict = {
                "unit_id": u.unit_id,
                "unit_label": u.label,
                "bhk": u.bhk,
                "room_id": r.room_id,
                "raw_label": r.raw_label,
                "role": r.role,
                "area_sqm": r.area_sqm,
                "area_sqft": r.area_sqft,
                "width_m": r.width_m,
                "length_m": r.length_m,
                "aspect_ratio": r.aspect_ratio,
                "vastu_quadrant": r.vastu_quadrant,
                "exterior_faces": list(r.exterior_faces),
                "has_west_exposure": r.has_west_exposure,
                "has_exterior_wall": r.has_exterior_wall,
                "polygon": xy_to_polygon(r.polygon_xy),
            }
            u_rooms.append(r_dict)
            rooms_ctx.append(r_dict)

        for a in u.adjacencies:
            adjacencies_ctx.append({
                "unit_id": u.unit_id,
                "unit_label": u.label,
                "from_room": a.from_room,
                "to_room": a.to_room,
                "edge_type": a.edge_type,
                "width_m": a.width_m,
            })

        units_ctx.append({
            "unit_id": u.unit_id,
            "label": u.label,
            "bhk": u.bhk,
            "is_corner_unit": u.is_corner_unit,
            "net_room_area_sqm": u.net_room_area_sqm,
            "unit_carpet_sqm": u.unit_carpet_sqm,
            "unit_carpet_sqft": u.unit_carpet_sqft,
            "balcony_area_sqm": u.balcony_area_sqm,
            "loading_pct": u.loading_pct,
            "entry_facing": u.entry_facing,
            "rera_delta_pct": u.rera_delta_pct,
            "polygon": xy_to_polygon(u.polygon_xy),
            "rooms": u_rooms,
        })

    # Pre-loaded deterministic spatial helper functions
    def distance_m(a: Any, b: Any) -> float:
        return round(float(_to_geom(a).distance(_to_geom(b))), 3)

    def centroid_distance_m(a: Any, b: Any) -> float:
        return round(float(_to_geom(a).centroid.distance(_to_geom(b).centroid)), 3)

    def overlap_area_sqm(a: Any, b: Any) -> float:
        return round(float(_to_geom(a).intersection(_to_geom(b)).area), 3)

    def perimeter_m(a: Any) -> float:
        return round(float(_to_geom(a).length), 3)

    def exterior_wall_length_m(a: Any, tol_m: float = 0.45) -> float:
        poly = _to_geom(a)
        if poly.is_empty or fp_poly.is_empty:
            return 0.0
        coords = list(poly.exterior.coords)
        total = 0.0
        fp_b = fp_poly.boundary
        for i in range(len(coords) - 1):
            seg = LineString([coords[i], coords[i + 1]])
            if fp_b.distance(seg.interpolate(0.5, normalized=True)) <= tol_m:
                total += seg.length
        return round(float(total), 3)

    def nearest(item: Any, candidates: list[Any]) -> dict[str, Any] | None:
        if not candidates:
            return None
        g = _to_geom(item)
        best = min(candidates, key=lambda c: g.distance(_to_geom(c)))
        d = round(float(g.distance(_to_geom(best))), 3)
        return {"match": _json_safe(best), "distance_m": d}

    def rooms_by_role(roles: str | list[str] | set[str]) -> list[dict[str, Any]]:
        rset = {roles} if isinstance(roles, str) else set(roles)
        return [r for r in rooms_ctx if r["role"] in rset]

    def core_by_type(types: str | list[str] | set[str]) -> list[dict[str, Any]]:
        tset = {types} if isinstance(types, str) else set(types)
        return [c for c in core_ctx if c["element_type"] in tset]

    safe_builtins = {
        "abs": abs,
        "all": all,
        "any": any,
        "bool": bool,
        "dict": dict,
        "enumerate": enumerate,
        "filter": filter,
        "float": float,
        "int": int,
        "len": len,
        "list": list,
        "map": map,
        "max": max,
        "min": min,
        "pow": pow,
        "range": _safe_range,
        "reversed": reversed,
        "round": round,
        "set": set,
        "sorted": sorted,
        "str": str,
        "sum": sum,
        "tuple": tuple,
        "zip": zip,
    }

    env: dict[str, Any] = {
        "__builtins__": safe_builtins,
        # Data
        "floor": floor_ctx,
        "units": units_ctx,
        "rooms": rooms_ctx,
        "core": core_ctx,
        "adjacencies": adjacencies_ctx,
        # Helpers
        "distance_m": distance_m,
        "centroid_distance_m": centroid_distance_m,
        "overlap_area_sqm": overlap_area_sqm,
        "perimeter_m": perimeter_m,
        "exterior_wall_length_m": exterior_wall_length_m,
        "nearest": nearest,
        "rooms_by_role": rooms_by_role,
        "core_by_type": core_by_type,
        # Pure math & shapely primitives
        "math": math,
        "median": statistics.median,
        "mean": statistics.mean,
        "Point": Point,
        "LineString": LineString,
        "Polygon": Polygon,
        "unary_union": unary_union,
        "nearest_points": nearest_points,
    }

    # Support single-expression scripts cleanly (auto-capture final Expr if `result` not assigned)
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        last_expr = tree.body[-1]
        tree.body[-1] = ast.Assign(
            targets=[ast.Name(id="result", ctx=ast.Store())],
            value=last_expr.value,
        )
        ast.fix_missing_locations(tree)

    compiled_code = compile(tree, "<estaite_geometry_sandbox>", "exec")
    exec(compiled_code, env, env)

    raw_result = env.get("result")
    safe_result = _json_safe(raw_result)
    encoded = json.dumps(safe_result)
    if len(encoded.encode("utf-8")) > MAX_RESULT_BYTES:
        raise ValueError(
            f"Geometry sandbox result exceeded {MAX_RESULT_BYTES} bytes. "
            "Aggregate or summarize measurements instead of returning large lists."
        )

    return {
        "project_id": project.project_id,
        "project_name": project.name,
        "floor_id": fp.floor_id,
        "level_label": fp.level_label,
        "result": safe_result,
        "verification": {
            "qa_status": project.qa_status,
            "warning_count": len(project.qa_warnings),
            "warnings": [
                {"severity": w.severity, "code": w.code, "message": w.message}
                for w in project.qa_warnings
                if w.floor_id in (None, fp.floor_id)
            ],
            "geometry_source": f"{project.project_id}/building.json (lossless 2D polygons)",
        },
    }
