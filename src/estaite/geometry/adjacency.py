"""Typed room adjacency graph builder (door, opening, shared_wall) and entry door detection."""

from __future__ import annotations

from dataclasses import dataclass

from shapely.geometry import Point, Polygon
from shapely.geometry.base import BaseGeometry

from estaite.geometry.orientation import compute_entry_facing
from estaite.models.ir import Adjacency, EdgeType, VastuQuadrant


@dataclass
class DoorEntity:
    geometry: BaseGeometry
    width_m: float | None = None
    is_opening: bool = False


def build_unit_adjacencies(
    room_polys: dict[str, Polygon],
    doors: list[DoorEntity],
    corridor_polys: list[Polygon],
    unit_poly: Polygon | None = None,
    north_angle_deg: float = 0.0,
    wall_thickness_tol_m: float = 0.35,
    min_shared_wall_m: float = 0.6,
    opening_width_threshold_m: float = 1.2,
) -> tuple[list[Adjacency], VastuQuadrant]:
    """Compute typed room-to-room adjacencies and unit entry facing direction."""
    room_ids = list(room_polys.keys())
    half_tol = wall_thickness_tol_m / 2.0 + 0.02
    buffered = {rid: poly.buffer(half_tol) for rid, poly in room_polys.items() if not poly.is_empty}

    adjacencies: list[Adjacency] = []
    seen_pairs: set[tuple[str, str]] = set()
    interior_door_indices: set[int] = set()

    for i in range(len(room_ids)):
        for j in range(i + 1, len(room_ids)):
            ra, rb = room_ids[i], room_ids[j]
            if ra not in buffered or rb not in buffered:
                continue
            ba, bb = buffered[ra], buffered[rb]
            if not ba.intersects(bb):
                continue

            interface = ba.intersection(bb)
            if interface.is_empty:
                continue

            # Check if a door/opening intersects this interface zone
            matched_door: DoorEntity | None = None
            door_zone = interface.buffer(0.15)
            for d_idx, door in enumerate(doors):
                if door.geometry.intersects(door_zone):
                    matched_door = door
                    interior_door_indices.add(d_idx)
                    break

            pair_key = (ra, rb)
            if pair_key in seen_pairs:
                continue

            if matched_door is not None:
                width = matched_door.width_m
                if width is None:
                    # Estimate width from bounding box max dimension
                    minx, miny, maxx, maxy = matched_door.geometry.bounds
                    width = round(max(maxx - minx, maxy - miny), 2)
                edge_type: EdgeType = (
                    "opening"
                    if matched_door.is_opening or (width is not None and width > opening_width_threshold_m)
                    else "door"
                )
                adjacencies.append(
                    Adjacency(
                        from_room=ra,
                        to_room=rb,
                        edge_type=edge_type,
                        width_m=round(width, 2) if width else None,
                    )
                )
                seen_pairs.add(pair_key)
            else:
                # Shared wall check: estimate length of shared contact interface
                minx, miny, maxx, maxy = interface.bounds
                span = max(maxx - minx, maxy - miny)
                if span >= min_shared_wall_m:
                    adjacencies.append(
                        Adjacency(
                            from_room=ra,
                            to_room=rb,
                            edge_type="shared_wall",
                            width_m=None,
                        )
                    )
                    seen_pairs.add(pair_key)

    # Detect entry facing direction: look for a non-interior door connecting a unit room to a corridor/lobby
    entry_facing: VastuQuadrant = "UNKNOWN"
    corridor_bufs = [c.buffer(half_tol) for c in corridor_polys if not c.is_empty]

    if corridor_bufs:
        best_origin: Point | None = None
        best_target: Point | None = None
        # Prefer foyer/living rooms when checking entry doors
        ordered_rids = sorted(
            buffered.keys(),
            key=lambda rid: (0 if "foyer" in rid else (1 if "living" in rid else 2)),
        )
        for rid in ordered_rids:
            bpoly = buffered[rid]
            for cbuf in corridor_bufs:
                if not bpoly.intersects(cbuf):
                    continue
                iface = bpoly.intersection(cbuf)
                if iface.is_empty:
                    continue
                izone = iface.buffer(0.15)
                for d_idx, door in enumerate(doors):
                    if d_idx in interior_door_indices:
                        continue
                    if door.geometry.intersects(izone):
                        best_origin = room_polys[rid].centroid
                        best_target = iface.centroid
                        break
                if best_target is not None:
                    break
            if best_target is not None:
                break

        # Fallback: if no explicit door entity on corridor interface, use unit->corridor interface centroid
        if best_target is None and unit_poly is not None and not unit_poly.is_empty:
            ubuf = unit_poly.buffer(half_tol)
            for cbuf in corridor_bufs:
                if ubuf.intersects(cbuf):
                    iface = ubuf.intersection(cbuf)
                    if not iface.is_empty:
                        best_origin = unit_poly.centroid
                        best_target = iface.centroid
                        break

        if best_origin is not None and best_target is not None:
            entry_facing = compute_entry_facing(
                best_origin, best_target, north_angle_deg=north_angle_deg
            )

    return adjacencies, entry_facing
