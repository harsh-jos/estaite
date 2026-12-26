"""Derived Mermaid connectivity graph generator (topology.mmd)."""

from __future__ import annotations

from typing import Any

from estaite.models.ir import ProjectIR, Unit


def render_unit_mermaid(unit: Unit) -> str:
    """Render a single Unit's room connectivity graph as a Mermaid flowchart."""
    rooms = [
        {
            "room_id": r.room_id,
            "raw_label": r.raw_label,
            "role": r.role,
            "area_sqm": r.area_sqm,
            "vastu_quadrant": r.vastu_quadrant,
        }
        for r in unit.rooms
    ]
    adjs = [
        {
            "from_room": a.from_room,
            "to_room": a.to_room,
            "edge_type": a.edge_type,
            "width_m": a.width_m,
        }
        for a in unit.adjacencies
    ]
    return render_unit_mermaid_from_rows(rooms, adjs)


def render_unit_mermaid_from_rows(
    rooms: list[dict[str, Any]],
    adjacencies: list[dict[str, Any]],
) -> str:
    """Render a Mermaid graph from room and adjacency row dicts."""
    lines = ["graph LR"]
    room_map = {r["room_id"]: r for r in rooms}

    for r in rooms:
        rid = r["room_id"]
        title = (r.get("raw_label") or r.get("role") or rid).replace('"', "'")
        area = r.get("area_sqm", 0.0)
        quad = r.get("vastu_quadrant") or "?"
        lines.append(f'  {rid}["{title}<br/>{area:.1f} m² ({quad})"]')

    # Show doors and openings prominently; include shared_wall only for rooms with no door edges
    connected_by_door: set[str] = set()
    for a in adjacencies:
        if a["edge_type"] in ("door", "opening"):
            connected_by_door.add(a["from_room"])
            connected_by_door.add(a["to_room"])

    for a in adjacencies:
        src, dst, etype = a["from_room"], a["to_room"], a["edge_type"]
        if src not in room_map or dst not in room_map:
            continue
        w = a.get("width_m")
        w_str = f" {w:.2f}m" if w else ""
        if etype == "opening":
            lines.append(f'  {src} == "opening{w_str}" ==> {dst}')
        elif etype == "door":
            lines.append(f'  {src} -- "door{w_str}" --> {dst}')
        elif src not in connected_by_door or dst not in connected_by_door:
            lines.append(f'  {src} -. "wall" .- {dst}')

    return "\n".join(lines)


def render_project_mermaid(project: ProjectIR) -> str:
    """Render all typical/first floorplate units into a combined topology.mmd document."""
    blocks: list[str] = [f"%% Derived room topology graphs for {project.name} ({project.project_id})"]
    for bldg in project.buildings:
        for fp in bldg.floorplates:
            if not fp.is_typical and len(bldg.floorplates) > 1:
                continue
            for unit in fp.units:
                blocks.append(f"\n%% === {bldg.name} / {fp.level_label} / {unit.label} ===")
                blocks.append(render_unit_mermaid(unit))
    return "\n".join(blocks) + "\n"
