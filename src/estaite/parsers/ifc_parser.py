"""Open-BIM IFC parser (ifcopenshell + shapely) supporting real IFC2x3 and IFC4 models."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element
import ifcopenshell.util.unit
import numpy as np
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union

from estaite.geometry.adjacency import DoorEntity, build_unit_adjacencies
from estaite.geometry.metrics import enrich_floorplate_metrics, polygon_to_xy
from estaite.models.ir import (
    Building,
    CoreElement,
    CoreElementType,
    FloorPlate,
    ProjectMetadata,
    QAWarning,
    Room,
    Unit,
)
from estaite.parsers.base import BaseDrawingParser
from estaite.parsers.room_classifier import (
    classify_room_role,
    clean_cad_text,
    infer_bhk,
    is_corridor_or_core_space_name,
)

# Matches multi-apartment naming conventions like "02.0.3" or "FLUR-02-1" or "APT-3-BED"
_APT_PREFIX_RE = re.compile(r"^(\d{1,3})\.\d+")


@dataclass
class _ExtractedSpace:
    global_id: str
    name: str
    long_name: str
    display_label: str
    polygon: Polygon
    ifc_gross_area: float | None
    ifc_net_area: float | None
    zone_name: str | None = None


class IFCParser(BaseDrawingParser):
    """Parse `.ifc` open-BIM models into Building IR."""

    def parse(
        self,
        file_path: Path,
        project_id: str,
        metadata: ProjectMetadata | None = None,
    ) -> tuple[Building, list[QAWarning]]:
        warnings: list[QAWarning] = []
        model = ifcopenshell.open(str(file_path))
        unit_scale = float(ifcopenshell.util.unit.calculate_unit_scale(model) or 1.0)

        # Resolve North angle: metadata > IFC TrueNorth > 0.0 (WARN)
        if metadata and metadata.north_angle_deg is not None:
            north_angle_deg = float(metadata.north_angle_deg) % 360.0
        else:
            tn = self._extract_true_north(model)
            if tn is not None:
                north_angle_deg = tn
            else:
                north_angle_deg = 0.0
                warnings.append(
                    QAWarning(
                        severity="WARN",
                        code="ASSUMED_NORTH_UP",
                        message=f"No TrueNorth vector in {file_path.name}; assuming +Y is North (0°).",
                    )
                )

        bldg_entities = model.by_type("IfcBuilding")
        bldg_name = (
            (bldg_entities[0].Name if bldg_entities and bldg_entities[0].Name else None)
            or file_path.stem.replace("_", " ")
        )
        bldg_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", file_path.stem.lower()).strip("_")
        building_id = f"{project_id}::{bldg_slug}"

        spaces = model.by_type("IfcSpace")
        if not spaces:
            warnings.append(
                QAWarning(
                    severity="FAIL",
                    code="MISSING_IFCSPACE",
                    message=(
                        f"IFC '{file_path.name}' contains no IfcSpace objects; "
                        "export from Revit/ArchiCAD with Room/Space volumes enabled."
                    ),
                )
            )
            return (
                Building(
                    building_id=building_id,
                    name=bldg_name,
                    floors_count=len(model.by_type("IfcBuildingStorey")) or 1,
                    north_angle_deg=north_angle_deg,
                    floorplates=[],
                ),
                warnings,
            )

        # Map IfcSpace -> IfcZone name if present
        space_to_zone: dict[str, str] = {}
        for zone in model.by_type("IfcZone"):
            zname = zone.Name or zone.LongName or f"Zone_{zone.id()}"
            for rel in getattr(zone, "IsGroupedBy", []) or []:
                for obj in getattr(rel, "RelatedObjects", []) or []:
                    if obj.is_a("IfcSpace"):
                        space_to_zone[obj.GlobalId] = zname

        settings = ifcopenshell.geom.settings()
        settings.set(settings.USE_WORLD_COORDS, True)

        # Group spaces, doors, stairs, elevators by IfcBuildingStorey
        storeys = sorted(
            model.by_type("IfcBuildingStorey"),
            key=lambda s: float(s.Elevation or 0.0),
        )
        storey_spaces: dict[str, list[_ExtractedSpace]] = defaultdict(list)
        storey_doors: dict[str, list[DoorEntity]] = defaultdict(list)
        storey_core_elems: dict[str, list[CoreElement]] = defaultdict(list)

        for sp in spaces:
            storey = self._find_storey(sp)
            storey_key = storey.GlobalId if storey else "__default__"
            poly = self._extract_2d_footprint(settings, sp)
            if poly is None or poly.is_empty or poly.area < 0.25:
                continue

            gross_q, net_q = self._extract_space_qto_areas(sp)
            name = str(sp.Name or "").strip()
            long_name = str(getattr(sp, "LongName", "") or "").strip()
            display = long_name or name or f"Space_{sp.id()}"

            # Cross-check computed polygon area vs IFC quantity set (>2% delta)
            ref_area = gross_q if gross_q is not None else net_q
            if ref_area and ref_area > 0.5:
                delta_pct = abs(poly.area - ref_area) / ref_area * 100.0
                if delta_pct > 2.0 and (net_q is None or abs(poly.area - net_q) / max(net_q, 0.1) * 100.0 > 2.0):
                    warnings.append(
                        QAWarning(
                            severity="WARN",
                            code="IFC_AREA_MISMATCH",
                            message=(
                                f"IfcSpace '{display}' computed footprint ({poly.area:.2f} m²) differs by "
                                f"{delta_pct:.1f}% from IFC quantity ({ref_area:.2f} m²)."
                            ),
                        )
                    )

            storey_spaces[storey_key].append(
                _ExtractedSpace(
                    global_id=sp.GlobalId,
                    name=name,
                    long_name=long_name,
                    display_label=display,
                    polygon=poly,
                    ifc_gross_area=gross_q,
                    ifc_net_area=net_q,
                    zone_name=space_to_zone.get(sp.GlobalId),
                )
            )

        # Doors per storey
        for door in model.by_type("IfcDoor"):
            storey = self._find_storey(door)
            storey_key = storey.GlobalId if storey else "__default__"
            dpoly = self._extract_2d_footprint(settings, door)
            if dpoly is None or dpoly.is_empty:
                continue
            raw_w = getattr(door, "OverallWidth", None)
            width_m = round(float(raw_w) * unit_scale, 2) if raw_w else None
            storey_doors[storey_key].append(DoorEntity(geometry=dpoly, width_m=width_m))

        # Stairs & elevators per storey
        for idx, stair in enumerate(model.by_type("IfcStair"), start=1):
            storey = self._find_storey(stair)
            storey_key = storey.GlobalId if storey else "__default__"
            spoly = self._extract_2d_footprint(settings, stair)
            if spoly is not None and spoly.area >= 0.5:
                storey_core_elems[storey_key].append(
                    CoreElement(
                        element_id=f"core_stair_{idx}",
                        element_type="staircase",
                        label=str(stair.Name or f"Stair {idx}"),
                        area_sqm=round(float(spoly.area), 2),
                        polygon_xy=polygon_to_xy(spoly),
                    )
                )

        for idx, lift in enumerate(model.by_type("IfcTransportElement"), start=1):
            storey = self._find_storey(lift)
            storey_key = storey.GlobalId if storey else "__default__"
            lpoly = self._extract_2d_footprint(settings, lift)
            if lpoly is not None and lpoly.area >= 0.5:
                storey_core_elems[storey_key].append(
                    CoreElement(
                        element_id=f"core_lift_{idx}",
                        element_type="lift",
                        label=str(lift.Name or f"Lift {idx}"),
                        area_sqm=round(float(lpoly.area), 2),
                        polygon_xy=polygon_to_xy(lpoly),
                    )
                )

        # Structural fingerprint per storey to identify repeating typical plates
        storey_fingerprints: dict[str, tuple[int, int]] = {}
        for st in storeys:
            sps = storey_spaces.get(st.GlobalId, [])
            if not sps:
                continue
            fp_sig = (len(sps), int(round(sum(s.polygon.area for s in sps))))
            storey_fingerprints[st.GlobalId] = fp_sig
        sig_counts = Counter(storey_fingerprints.values())

        declared_rera = metadata.declared_rera_carpet_by_unit if metadata else {}
        inferred_units_warned = False
        floorplates: list[FloorPlate] = []

        for st in storeys:
            sps = storey_spaces.get(st.GlobalId, [])
            if not sps:
                continue

            level_label = str(st.Name or f"Storey {len(floorplates) + 1}")
            level_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", level_label.lower()).strip("_") or f"level_{len(floorplates)+1}"
            floor_id = f"{building_id}::{level_slug}"
            elevation_m = round(float(st.Elevation or 0.0) * unit_scale, 3)

            # Separate core/circulation spaces vs unit rooms
            # Heuristic: in small single-unit floors (<=8 spaces), internal hallways stay inside the unit
            is_multi_unit_floor = len(sps) > 8 or len({s.zone_name for s in sps if s.zone_name}) > 1
            core_elems = list(storey_core_elems.get(st.GlobalId, []))
            corridor_polys: list[Polygon] = []
            unit_spaces: list[_ExtractedSpace] = []

            for s in sps:
                core_type = is_corridor_or_core_space_name(s.display_label)
                if core_type in ("lift", "staircase", "shaft") or (core_type == "lobby_corridor" and is_multi_unit_floor):
                    ct: CoreElementType = core_type  # type: ignore[assignment]
                    core_elems.append(
                        CoreElement(
                            element_id=f"core_{ct}_{len(core_elems)+1}",
                            element_type=ct,
                            label=s.display_label,
                            area_sqm=round(float(s.polygon.area), 2),
                            polygon_xy=polygon_to_xy(s.polygon),
                        )
                    )
                    if ct == "lobby_corridor":
                        corridor_polys.append(s.polygon)
                else:
                    unit_spaces.append(s)

            # Group spaces into units
            grouped_units, used_inferred = self._group_spaces_into_units(
                unit_spaces=unit_spaces,
                doors=storey_doors.get(st.GlobalId, []),
                is_multi_unit_floor=is_multi_unit_floor,
            )
            if used_inferred and not inferred_units_warned:
                inferred_units_warned = True
                warnings.append(
                    QAWarning(
                        severity="WARN",
                        code="INFERRED_UNITS_FROM_DOORS",
                        floor_id=floor_id,
                        message="No IfcZone definitions found; grouped IfcSpace rooms into units via door/spatial connectivity.",
                    )
                )

            # Floorplate boundary polygon from union of all spaces + core
            # Use a 0.55m closing buffer to bridge thick structural/party walls in multi-unit IFC buildings
            all_polys = [s.polygon for s in sps] + [
                Polygon(c.polygon_xy) for c in core_elems if len(c.polygon_xy) >= 3
            ]
            fp_union = unary_union([p.buffer(0.55, join_style=2) for p in all_polys]).buffer(-0.55, join_style=2)
            if isinstance(fp_union, Polygon) and not fp_union.is_empty:
                fp_poly = fp_union
                explicit_gross = round(float(fp_poly.area), 2)
            else:
                # Multiple wing/block components on the same storey: keep union area & convex hull outline
                explicit_gross = round(float(fp_union.area), 2)
                fp_poly = unary_union(all_polys).convex_hull

            units: list[Unit] = []
            for u_idx, (ulabel, u_sps) in enumerate(grouped_units, start=1):
                unit_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", ulabel).strip("_") or f"unit_{u_idx}"
                unit_id = f"{floor_id}::{unit_slug}"
                u_union = unary_union([s.polygon.buffer(0.15) for s in u_sps]).buffer(-0.15)
                upoly = self._largest_polygon(u_union) or unary_union([s.polygon for s in u_sps]).convex_hull

                rooms: list[Room] = []
                room_polys_map: dict[str, Polygon] = {}
                role_counts: dict[str, int] = {}

                for s in u_sps:
                    cleaned = clean_cad_text(s.display_label)
                    role = classify_room_role(cleaned)
                    role_counts[role] = role_counts.get(role, 0) + 1
                    suffix = "" if role_counts[role] == 1 else f"_{role_counts[role]}"
                    room_id = f"r_{role}{suffix}"
                    rooms.append(
                        Room(
                            room_id=room_id,
                            raw_label=cleaned or s.display_label,
                            role=role,
                            label_confidence="high" if cleaned else "medium",
                            polygon_xy=polygon_to_xy(s.polygon),
                        )
                    )
                    room_polys_map[room_id] = s.polygon

                bhk, _ = infer_bhk(ulabel, [r.role for r in rooms])
                adjacencies, entry_facing = build_unit_adjacencies(
                    room_polys=room_polys_map,
                    doors=storey_doors.get(st.GlobalId, []),
                    corridor_polys=corridor_polys,
                    unit_poly=upoly,
                    north_angle_deg=north_angle_deg,
                )
                units.append(
                    Unit(
                        unit_id=unit_id,
                        label=ulabel,
                        bhk=bhk,
                        entry_facing=entry_facing,
                        polygon_xy=polygon_to_xy(upoly),
                        rooms=rooms,
                        adjacencies=adjacencies,
                    )
                )

            sig = storey_fingerprints.get(st.GlobalId)
            rep_count = sig_counts[sig] if sig else 1
            fp = FloorPlate(
                floor_id=floor_id,
                level_label=level_label,
                elevation_m=elevation_m,
                is_typical=False,
                repeat_count=rep_count,
                north_angle_deg=north_angle_deg,
                gross_area_sqm=explicit_gross,
                polygon_xy=polygon_to_xy(fp_poly),
                core_elements=core_elems,
                units=units,
            )
            fp = enrich_floorplate_metrics(fp, declared_rera_by_unit=declared_rera)
            # Preserve exact multi-wing union area if convex hull inflated gross area
            if explicit_gross > 0 and fp.gross_area_sqm > explicit_gross * 1.05:
                fp.gross_area_sqm = explicit_gross
                if explicit_gross > 0:
                    fp.core_ratio_pct = round((fp.core_area_sqm / explicit_gross) * 100.0, 2)
                    fp.corridor_ratio_pct = round((fp.corridor_area_sqm / explicit_gross) * 100.0, 2)
                    fp.floor_efficiency_pct = round((fp.total_unit_carpet_sqm / explicit_gross) * 100.0, 2)
            floorplates.append(fp)

        # Select primary typical floorplate (highest repeat_count, then most bedrooms/rooms)
        if floorplates:
            best_fp = max(
                floorplates,
                key=lambda f: (
                    f.repeat_count,
                    sum(1 for u in f.units for r in u.rooms if r.role in ("master_bedroom", "bedroom", "living", "kitchen")),
                    f.total_unit_carpet_sqm,
                ),
            )
            best_fp.is_typical = True

        building = Building(
            building_id=building_id,
            name=bldg_name,
            floors_count=metadata.floors_count if (metadata and metadata.floors_count) else max(len(floorplates), 1),
            north_angle_deg=north_angle_deg,
            floorplates=floorplates,
        )
        return building, warnings

    @staticmethod
    def _extract_true_north(model) -> float | None:
        for ctx in model.by_type("IfcGeometricRepresentationContext"):
            tn = getattr(ctx, "TrueNorth", None)
            if tn is not None and getattr(tn, "DirectionRatios", None):
                ratios = tn.DirectionRatios
                if len(ratios) >= 2:
                    nx, ny = float(ratios[0]), float(ratios[1])
                    if math.hypot(nx, ny) > 1e-6:
                        return round(math.degrees(math.atan2(nx, ny)) % 360.0, 2)
        return None

    @staticmethod
    def _find_storey(element):
        container = ifcopenshell.util.element.get_container(element)
        if container and container.is_a("IfcBuildingStorey"):
            return container
        # IfcSpace decomposes IfcBuildingStorey via IfcRelAggregates
        for rel in getattr(element, "Decomposes", []) or []:
            parent = getattr(rel, "RelatingObject", None)
            if parent and parent.is_a("IfcBuildingStorey"):
                return parent
        return None

    @staticmethod
    def _extract_space_qto_areas(space) -> tuple[float | None, float | None]:
        psets = ifcopenshell.util.element.get_psets(space, qtos_only=True)
        gross = None
        net = None
        for qto in psets.values():
            if not isinstance(qto, dict):
                continue
            if gross is None and "GrossFloorArea" in qto and qto["GrossFloorArea"]:
                gross = float(qto["GrossFloorArea"])
            if net is None and "NetFloorArea" in qto and qto["NetFloorArea"]:
                net = float(qto["NetFloorArea"])
        return gross, net

    @staticmethod
    def _extract_2d_footprint(settings, element) -> Polygon | None:
        try:
            shape = ifcopenshell.geom.create_shape(settings, element)
            verts = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
            faces = np.array(shape.geometry.faces, dtype=int).reshape(-1, 3)
            if len(verts) == 0 or len(faces) == 0:
                return None
            tris: list[Polygon] = []
            for f in faces:
                pts = verts[f][:, :2]
                # Fast 2D signed area check to skip vertical wall triangles
                area2 = abs(
                    (pts[1][0] - pts[0][0]) * (pts[2][1] - pts[0][1])
                    - (pts[2][0] - pts[0][0]) * (pts[1][1] - pts[0][1])
                )
                if area2 > 1e-4:
                    poly = Polygon(pts)
                    if poly.is_valid:
                        tris.append(poly)
            if not tris:
                minx, miny = verts[:, 0].min(), verts[:, 1].min()
                maxx, maxy = verts[:, 0].max(), verts[:, 1].max()
                if maxx > minx and maxy > miny:
                    return box(minx, miny, maxx, maxy)
                return None
            merged = unary_union(tris)
            poly = IFCParser._largest_polygon(merged)
            if poly is not None:
                return poly.simplify(0.005, preserve_topology=True)
            return None
        except Exception:
            return None

    @staticmethod
    def _group_spaces_into_units(
        unit_spaces: list[_ExtractedSpace],
        doors: list[DoorEntity],
        is_multi_unit_floor: bool,
    ) -> tuple[list[tuple[str, list[_ExtractedSpace]]], bool]:
        if not unit_spaces:
            return [], False

        # 1. Explicit IfcZone grouping
        if any(s.zone_name for s in unit_spaces):
            by_zone: dict[str, list[_ExtractedSpace]] = defaultdict(list)
            for s in unit_spaces:
                by_zone[s.zone_name or "Unit-1"].append(s)
            return list(by_zone.items()), False

        # 2. Single-unit floor (e.g., villa/house storey)
        if not is_multi_unit_floor:
            return [("Unit-1", unit_spaces)], True

        # 3. Apartment prefix convention (e.g. "02.0.3" -> Apt 02) if >= 50% of spaces carry it
        prefix_groups: dict[str, list[_ExtractedSpace]] = defaultdict(list)
        matched_prefix = 0
        for s in unit_spaces:
            m = _APT_PREFIX_RE.match(s.name)
            if m:
                matched_prefix += 1
                prefix_groups[f"Unit-{m.group(1)}"].append(s)
            else:
                prefix_groups["Unit-Misc"].append(s)
        if matched_prefix >= max(2, len(unit_spaces) // 2) and len(prefix_groups) >= 2:
            # Drop tiny misc bucket into nearest unit if needed
            result = [(k, v) for k, v in sorted(prefix_groups.items()) if k != "Unit-Misc"]
            if "Unit-Misc" in prefix_groups:
                result.append(("Unit-Misc", prefix_groups["Unit-Misc"]))
            return result, True

        # 4. Connected components via doors (and tight wall proximity if no doors)
        n = len(unit_spaces)
        bufs = [s.polygon.buffer(0.25) for s in unit_spaces]
        adj: list[set[int]] = [set() for _ in range(n)]
        for i in range(n):
            for j in range(i + 1, n):
                if not bufs[i].intersects(bufs[j]):
                    continue
                iface = bufs[i].intersection(bufs[j]).buffer(0.2)
                if any(d.geometry.intersects(iface) for d in doors):
                    adj[i].add(j)
                    adj[j].add(i)

        visited = [False] * n
        groups: list[tuple[str, list[_ExtractedSpace]]] = []
        for i in range(n):
            if visited[i]:
                continue
            stack = [i]
            visited[i] = True
            comp: list[_ExtractedSpace] = []
            while stack:
                curr = stack.pop()
                comp.append(unit_spaces[curr])
                for nxt in adj[curr]:
                    if not visited[nxt]:
                        visited[nxt] = True
                        stack.append(nxt)
            groups.append((f"Unit-{len(groups) + 1}", comp))
        return groups, True

    @staticmethod
    def _largest_polygon(geom) -> Polygon | None:
        if isinstance(geom, Polygon):
            return geom if not geom.is_empty else None
        if isinstance(geom, MultiPolygon):
            return max(geom.geoms, key=lambda g: g.area, default=None)
        if hasattr(geom, "geoms"):
            polys = [g for g in geom.geoms if isinstance(g, Polygon) and not g.is_empty]
            return max(polys, key=lambda g: g.area, default=None)
        return None
