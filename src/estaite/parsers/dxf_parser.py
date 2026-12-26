"""Structured DXF parser (ezdxf + shapely) driven by pluggable YAML layer profiles."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import ezdxf
from ezdxf.entities import DXFEntity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.ops import unary_union
from shapely.validation import make_valid

from estaite.config import DXF_INSUNITS_TO_METERS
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
from estaite.models.profile import DXFProfile, load_profile
from estaite.parsers.base import BaseDrawingParser
from estaite.parsers.room_classifier import classify_room_role, clean_cad_text, infer_bhk

_UNIT_LABEL_HINT = re.compile(
    r"\b(\d+\s*BHK|UNIT[\s-]*\w+|FLAT[\s-]*\w+|APT[\s-]*\w+|TYPE[\s-]*[A-Z0-9]+)\b",
    re.IGNORECASE,
)


@dataclass
class _TextLabel:
    point: Point
    raw_text: str
    cleaned_text: str
    layer: str
    used: bool = False


class DXFParser(BaseDrawingParser):
    """Parse structured CAD `.dxf` files (e.g., Gujarat PreDCR or generic office CAD)."""

    def __init__(self, profile: DXFProfile | str | Path = "predcr_gujarat") -> None:
        if isinstance(profile, DXFProfile):
            self.profile = profile
        else:
            self.profile = load_profile(profile)

    def parse(
        self,
        file_path: Path,
        project_id: str,
        metadata: ProjectMetadata | None = None,
    ) -> tuple[Building, list[QAWarning]]:
        warnings: list[QAWarning] = []
        doc = ezdxf.readfile(str(file_path))
        msp = doc.modelspace()

        # 1. Unit normalization to meters
        insunits = int(doc.header.get("$INSUNITS", 0) or 0)
        if insunits in DXF_INSUNITS_TO_METERS:
            scale = DXF_INSUNITS_TO_METERS[insunits]
        else:
            scale = self.profile.default_unit_scale()

        # 2. Extract categorized polygons, doors, texts, and North angle
        polys_by_cat: dict[str, list[Polygon]] = {
            "plot_boundary": [],
            "floor_plate": [],
            "unit_boundary": [],
            "room": [],
            "balcony": [],
            "lift": [],
            "staircase": [],
            "shaft": [],
            "lobby_corridor": [],
            "parking": [],
        }
        doors: list[DoorEntity] = []
        texts: list[_TextLabel] = []
        detected_north: float | None = None

        for entity in msp:
            dxftype = entity.dxftype()
            layer = getattr(entity.dxf, "layer", "0")
            cats = self.profile.match_categories(layer)

            # North arrow block detection
            if dxftype == "INSERT":
                bname = str(getattr(entity.dxf, "name", "")).upper()
                if "north_block" in cats or bname in self.profile.layer_set("north_block") or "NORTH" in bname:
                    rot = float(getattr(entity.dxf, "rotation", 0.0) or 0.0)
                    # AutoCAD rotation is CCW; north_angle_deg is CW from +Y
                    detected_north = (-rot) % 360.0
                    continue

            # Text extraction
            if dxftype in ("TEXT", "MTEXT"):
                if self.profile.text_matching.search_all_layers_for_labels or "room_text" in cats:
                    tlabel = self._extract_text(entity, scale)
                    if tlabel is not None:
                        texts.append(tlabel)
                continue

            # Door / opening entities (including INSERT blocks)
            if "door_or_opening" in cats:
                extracted = self._extract_door_entities(entity, scale)
                doors.extend(extracted)
                continue

            # Polygon extraction
            if dxftype in ("LWPOLYLINE", "POLYLINE"):
                poly_cats = [c for c in cats if c in polys_by_cat]
                if not poly_cats:
                    continue
                poly = self._extract_polygon(entity, scale, layer, warnings)
                if poly is not None and poly.area >= 0.05:
                    for cat in poly_cats:
                        polys_by_cat[cat].append(poly)

        # Resolve North angle priority: metadata > north block > 0.0 (WARN)
        if metadata and metadata.north_angle_deg is not None:
            north_angle_deg = float(metadata.north_angle_deg) % 360.0
        elif detected_north is not None:
            north_angle_deg = detected_north
        else:
            north_angle_deg = 0.0
            warnings.append(
                QAWarning(
                    severity="WARN",
                    code="ASSUMED_NORTH_UP",
                    message=(
                        f"No north_angle_deg in project.yaml or north block in {file_path.name}; "
                        "assuming +Y is North (0°)."
                    ),
                )
            )

        # 3. Determine floorplate polygon(s)
        floorplate_polys = polys_by_cat["floor_plate"]
        if not floorplate_polys:
            all_parts = (
                polys_by_cat["unit_boundary"]
                + polys_by_cat["room"]
                + polys_by_cat["balcony"]
                + polys_by_cat["lift"]
                + polys_by_cat["staircase"]
                + polys_by_cat["shaft"]
                + polys_by_cat["lobby_corridor"]
            )
            if all_parts:
                merged = unary_union(all_parts)
                fp_poly = self._largest_polygon(merged)
                if fp_poly is not None:
                    floorplate_polys = [fp_poly]
                    warnings.append(
                        QAWarning(
                            severity="WARN",
                            code="INFERRED_FLOORPLATE",
                            message=(
                                f"No explicit floor_plate polygon in {file_path.name}; "
                                "inferred floorplate outline from union of units and core."
                            ),
                        )
                    )

        bldg_slug = file_path.stem.lower().replace(" ", "_")
        building_id = f"{project_id}::{bldg_slug}"
        floors_count = metadata.floors_count if (metadata and metadata.floors_count) else 1
        declared_rera = metadata.declared_rera_carpet_by_unit if metadata else {}

        floorplates: list[FloorPlate] = []
        for fp_idx, fp_poly in enumerate(floorplate_polys, start=1):
            level_label = (
                f"Typical (L2-L{floors_count})"
                if len(floorplate_polys) == 1 and floors_count > 1
                else (f"Floor {fp_idx}" if len(floorplate_polys) > 1 else "Typical")
            )
            floor_slug = "typical" if len(floorplate_polys) == 1 else f"floor_{fp_idx}"
            floor_id = f"{building_id}::{floor_slug}"

            fp = self._build_floorplate(
                floor_id=floor_id,
                level_label=level_label,
                fp_poly=fp_poly,
                polys_by_cat=polys_by_cat,
                doors=doors,
                texts=texts,
                north_angle_deg=north_angle_deg,
                repeat_count=max(1, floors_count - 1) if len(floorplate_polys) == 1 and floors_count > 1 else 1,
                is_typical=(fp_idx == 1),
                declared_rera=declared_rera,
                warnings=warnings,
            )
            floorplates.append(fp)

        building = Building(
            building_id=building_id,
            name=file_path.stem.replace("_", " ").title(),
            floors_count=floors_count,
            north_angle_deg=north_angle_deg,
            floorplates=floorplates,
        )
        return building, warnings

    def _build_floorplate(
        self,
        floor_id: str,
        level_label: str,
        fp_poly: Polygon,
        polys_by_cat: dict[str, list[Polygon]],
        doors: list[DoorEntity],
        texts: list[_TextLabel],
        north_angle_deg: float,
        repeat_count: int,
        is_typical: bool,
        declared_rera: dict[str, float],
        warnings: list[QAWarning],
    ) -> FloorPlate:
        fp_zone = fp_poly.buffer(1.0)

        def inside_fp(p: Polygon) -> bool:
            return fp_zone.contains(p.representative_point()) or (
                p.area > 0 and p.intersection(fp_zone).area / p.area > 0.5
            )

        # Core elements
        core_elements: list[CoreElement] = []
        corridor_polys: list[Polygon] = []
        core_cats: list[CoreElementType] = ["lift", "staircase", "shaft", "lobby_corridor", "parking"]
        for ctype in core_cats:
            for idx, poly in enumerate(polys_by_cat[ctype], start=1):
                if not inside_fp(poly):
                    continue
                label = self._match_text_inside(poly, texts) or f"{ctype.replace('_', ' ').title()} {idx}"
                core_elements.append(
                    CoreElement(
                        element_id=f"core_{ctype}_{idx}",
                        element_type=ctype,
                        label=label,
                        area_sqm=round(float(poly.area), 2),
                        polygon_xy=polygon_to_xy(poly),
                    )
                )
                if ctype == "lobby_corridor":
                    corridor_polys.append(poly)

        # Rooms and balconies belonging to this floorplate
        fp_rooms = [
            p for p in polys_by_cat["room"] if inside_fp(p) and p.area >= self.profile.min_room_area_sqm
        ]
        fp_balconies = [
            p for p in polys_by_cat["balcony"] if inside_fp(p) and p.area >= self.profile.min_room_area_sqm
        ]
        fp_units_polys = [p for p in polys_by_cat["unit_boundary"] if inside_fp(p)]

        units: list[Unit] = []
        if fp_units_polys:
            # Explicit unit boundaries exist
            assigned_rooms: dict[int, list[tuple[Polygon, bool]]] = {i: [] for i in range(len(fp_units_polys))}

            for rpoly in fp_rooms:
                uidx = self._find_containing_unit(rpoly, fp_units_polys)
                if uidx is not None:
                    assigned_rooms[uidx].append((rpoly, False))

            for bpoly in fp_balconies:
                uidx = self._find_containing_unit(bpoly, fp_units_polys, allow_nearby_m=0.8)
                if uidx is not None:
                    assigned_rooms[uidx].append((bpoly, True))

            for uidx, upoly in enumerate(fp_units_polys):
                unit_room_items = assigned_rooms[uidx]
                unit = self._assemble_unit(
                    floor_id=floor_id,
                    unit_index=uidx + 1,
                    upoly=upoly,
                    explicit_boundary=True,
                    room_items=unit_room_items,
                    doors=doors,
                    corridor_polys=corridor_polys,
                    texts=texts,
                    north_angle_deg=north_angle_deg,
                    warnings=warnings,
                )
                units.append(unit)
        else:
            # No explicit unit_boundary polygons -> infer units via connected room clusters
            all_room_items: list[tuple[Polygon, bool]] = [(p, False) for p in fp_rooms] + [
                (p, True) for p in fp_balconies
            ]
            if all_room_items:
                warnings.append(
                    QAWarning(
                        severity="WARN",
                        code="INFERRED_UNITS",
                        floor_id=floor_id,
                        message="No explicit unit_boundary layer polygons found; grouped rooms into inferred units by adjacency.",
                    )
                )
                clusters = self._cluster_rooms_into_units(all_room_items, self.profile.wall_thickness_tol_m)
                for uidx, cluster in enumerate(clusters, start=1):
                    merged = unary_union([p for p, _ in cluster])
                    upoly = self._largest_polygon(merged) or merged.convex_hull
                    unit = self._assemble_unit(
                        floor_id=floor_id,
                        unit_index=uidx,
                        upoly=upoly,
                        explicit_boundary=False,
                        room_items=cluster,
                        doors=doors,
                        corridor_polys=corridor_polys,
                        texts=texts,
                        north_angle_deg=north_angle_deg,
                        warnings=warnings,
                    )
                    units.append(unit)

        fp = FloorPlate(
            floor_id=floor_id,
            level_label=level_label,
            is_typical=is_typical,
            repeat_count=repeat_count,
            north_angle_deg=north_angle_deg,
            polygon_xy=polygon_to_xy(fp_poly),
            core_elements=core_elements,
            units=units,
        )
        return enrich_floorplate_metrics(fp, declared_rera_by_unit=declared_rera)

    def _assemble_unit(
        self,
        floor_id: str,
        unit_index: int,
        upoly: Polygon,
        explicit_boundary: bool,
        room_items: list[tuple[Polygon, bool]],
        doors: list[DoorEntity],
        corridor_polys: list[Polygon],
        texts: list[_TextLabel],
        north_angle_deg: float,
        warnings: list[QAWarning],
    ) -> Unit:
        # First identify unit label: prefer text inside upoly matching unit label pattern (e.g. 3BHK-A)
        unit_label = self._match_unit_label(upoly, room_items, texts) or f"Unit-{unit_index}"
        unit_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", unit_label).strip("_")
        unit_id = f"{floor_id}::{unit_slug}"

        rooms: list[Room] = []
        room_polys_map: dict[str, Polygon] = {}
        role_counts: dict[str, int] = {}

        for r_idx, (rpoly, is_balcony_layer) in enumerate(room_items, start=1):
            raw_label, confidence = self._match_room_label(rpoly, texts)
            if not raw_label:
                if is_balcony_layer:
                    raw_label = f"Balcony {r_idx}"
                    confidence = "medium"
                else:
                    raw_label = f"Room_{r_idx}"
                    confidence = "low"
                    warnings.append(
                        QAWarning(
                            severity="WARN",
                            code="UNLABELED_ROOM",
                            floor_id=floor_id,
                            entity_id=f"{unit_id}::room_{r_idx}",
                            message=f"Room polygon #{r_idx} in '{unit_label}' ({rpoly.area:.1f} m²) has no matching text label.",
                        )
                    )

            role = "balcony" if is_balcony_layer else classify_room_role(raw_label)
            role_counts[role] = role_counts.get(role, 0) + 1
            suffix = "" if role_counts[role] == 1 else f"_{role_counts[role]}"
            room_id = f"r_{role}{suffix}"

            rooms.append(
                Room(
                    room_id=room_id,
                    raw_label=raw_label,
                    role=role,
                    label_confidence=confidence,
                    polygon_xy=polygon_to_xy(rpoly),
                )
            )
            room_polys_map[room_id] = rpoly

        # Infer BHK
        bhk, label_bhk = infer_bhk(unit_label, [r.role for r in rooms])
        if label_bhk is not None and bhk is not None and label_bhk != bhk:
            warnings.append(
                QAWarning(
                    severity="WARN",
                    code="BHK_LABEL_MISMATCH",
                    floor_id=floor_id,
                    entity_id=unit_id,
                    message=f"Unit '{unit_label}' indicates {label_bhk}BHK in label, but {bhk} bedroom(s) were detected.",
                )
            )

        # Compute explicit unit carpet area if unit boundary polyline was provided
        explicit_carpet = 0.0
        if explicit_boundary and not upoly.is_empty:
            bal_inside = sum(
                rpoly.intersection(upoly).area for rpoly, is_bal in room_items if is_bal
            )
            explicit_carpet = round(max(0.0, float(upoly.area) - bal_inside), 2)

        # Adjacencies and entry facing
        adjacencies, entry_facing = build_unit_adjacencies(
            room_polys=room_polys_map,
            doors=doors,
            corridor_polys=corridor_polys,
            unit_poly=upoly,
            north_angle_deg=north_angle_deg,
            wall_thickness_tol_m=self.profile.wall_thickness_tol_m,
        )

        return Unit(
            unit_id=unit_id,
            label=unit_label,
            bhk=bhk,
            unit_carpet_sqm=explicit_carpet,
            entry_facing=entry_facing,
            polygon_xy=polygon_to_xy(upoly),
            rooms=rooms,
            adjacencies=adjacencies,
        )

    def _extract_polygon(
        self,
        entity: DXFEntity,
        scale: float,
        layer: str,
        warnings: list[QAWarning],
    ) -> Polygon | None:
        pts: list[tuple[float, float]] = []
        is_closed = False

        if entity.dxftype() == "LWPOLYLINE":
            is_closed = bool(entity.closed)
            has_bulge = any(abs(p[4]) > 1e-6 for p in entity.get_points("xyseb"))
            if has_bulge:
                pts = [(v.x * scale, v.y * scale) for v in entity.flattening(0.05)]
            else:
                pts = [(p[0] * scale, p[1] * scale) for p in entity.get_points("xy")]
        elif entity.dxftype() == "POLYLINE":
            is_closed = bool(entity.is_closed)
            pts = [(v.dxf.location.x * scale, v.dxf.location.y * scale) for v in entity.vertices]

        if len(pts) < 3:
            return None

        gap = math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1])
        if not is_closed and gap > self.profile.snap_tolerance_m:
            warnings.append(
                QAWarning(
                    severity="WARN",
                    code="UNCLOSED_POLYLINE",
                    message=(
                        f"Skipped unclosed polyline on layer '{layer}' (endpoint gap {gap:.3f}m > "
                        f"{self.profile.snap_tolerance_m}m) near ({pts[0][0]:.2f}, {pts[0][1]:.2f})."
                    ),
                )
            )
            return None

        poly = Polygon(pts)
        if not poly.is_valid:
            repaired = make_valid(poly)
            poly = self._largest_polygon(repaired)
            if poly is None or poly.is_empty:
                return None
            warnings.append(
                QAWarning(
                    severity="WARN",
                    code="REPAIRED_GEOMETRY",
                    message=f"Repaired self-intersecting polygon on layer '{layer}' ({poly.area:.2f} m²).",
                )
            )
        return poly

    def _extract_text(self, entity: DXFEntity, scale: float) -> _TextLabel | None:
        layer = getattr(entity.dxf, "layer", "0")
        if entity.dxftype() == "TEXT":
            raw = str(entity.dxf.text or "")
            # Prefer align_point when halign/valign is non-zero
            halign = int(getattr(entity.dxf, "halign", 0) or 0)
            valign = int(getattr(entity.dxf, "valign", 0) or 0)
            if (halign != 0 or valign != 0) and entity.dxf.hasattr("align_point"):
                loc = entity.dxf.align_point
            else:
                loc = entity.dxf.insert
        else:
            raw = str(entity.plain_text() if hasattr(entity, "plain_text") else entity.text)
            loc = entity.dxf.insert

        cleaned = clean_cad_text(raw, self.profile.text_matching.strip_dimensions_regex)
        if not cleaned:
            return None
        return _TextLabel(
            point=Point(float(loc.x) * scale, float(loc.y) * scale),
            raw_text=raw.strip(),
            cleaned_text=cleaned,
            layer=layer,
        )

    def _extract_door_entities(self, entity: DXFEntity, scale: float) -> list[DoorEntity]:
        dxftype = entity.dxftype()
        if dxftype == "INSERT":
            geoms = []
            for sub in entity.virtual_entities():
                geoms.extend(self._extract_door_entities(sub, scale))
            if not geoms:
                loc = entity.dxf.insert
                return [DoorEntity(geometry=Point(loc.x * scale, loc.y * scale), width_m=0.9)]
            merged = unary_union([g.geometry for g in geoms])
            widths = [g.width_m for g in geoms if g.width_m]
            w = max(widths) if widths else None
            return [DoorEntity(geometry=merged, width_m=w)]

        if dxftype == "LINE":
            s, e = entity.dxf.start, entity.dxf.end
            line = LineString([(s.x * scale, s.y * scale), (e.x * scale, e.y * scale)])
            return [DoorEntity(geometry=line, width_m=round(line.length, 2))]

        if dxftype == "ARC":
            c = entity.dxf.center
            r = float(entity.dxf.radius) * scale
            a1 = math.radians(float(entity.dxf.start_angle))
            a2 = math.radians(float(entity.dxf.end_angle))
            if a2 < a1:
                a2 += 2 * math.pi
            steps = max(8, int((a2 - a1) / (math.pi / 12)))
            pts = [
                (c.x * scale + r * math.cos(a1 + (a2 - a1) * k / steps),
                 c.y * scale + r * math.sin(a1 + (a2 - a1) * k / steps))
                for k in range(steps + 1)
            ]
            return [DoorEntity(geometry=LineString(pts), width_m=round(r, 2))]

        if dxftype == "LWPOLYLINE":
            pts = [(p[0] * scale, p[1] * scale) for p in entity.get_points("xy")]
            if len(pts) >= 2:
                ls = LineString(pts)
                minx, miny, maxx, maxy = ls.bounds
                span = max(maxx - minx, maxy - miny)
                return [DoorEntity(geometry=ls, width_m=round(span, 2))]

        return []

    def _match_text_inside(self, poly: Polygon, texts: list[_TextLabel]) -> str | None:
        found = [t for t in texts if not t.used and poly.contains(t.point)]
        if not found:
            return None
        for t in found:
            t.used = True
        return " / ".join(t.cleaned_text for t in found)

    def _match_unit_label(
        self,
        upoly: Polygon,
        room_items: list[tuple[Polygon, bool]],
        texts: list[_TextLabel],
    ) -> str | None:
        # Prefer text inside upoly that matches a unit label hint (3BHK-A, Unit 1, etc.)
        candidates = [t for t in texts if not t.used and upoly.contains(t.point)]
        for t in candidates:
            if _UNIT_LABEL_HINT.search(t.cleaned_text):
                t.used = True
                return t.cleaned_text

        # Second pass: text inside upoly but NOT inside any room polygon
        room_polys = [p for p, _ in room_items]
        for t in candidates:
            if not any(rp.contains(t.point) for rp in room_polys):
                t.used = True
                return t.cleaned_text
        return None

    def _match_room_label(
        self,
        rpoly: Polygon,
        texts: list[_TextLabel],
    ) -> tuple[str, str]:
        inside = [t for t in texts if not t.used and rpoly.contains(t.point)]
        if inside:
            for t in inside:
                t.used = True
            label = " ".join(t.cleaned_text for t in inside)
            return label, "high"

        # Fallback: nearest unmatched text within 0.5m of room boundary
        best_t: _TextLabel | None = None
        best_dist = 0.5
        for t in texts:
            if t.used:
                continue
            d = rpoly.distance(t.point)
            if d <= best_dist:
                best_dist = d
                best_t = t
        if best_t is not None:
            best_t.used = True
            return best_t.cleaned_text, "medium"
        return "", "low"

    @staticmethod
    def _find_containing_unit(
        poly: Polygon,
        unit_polys: list[Polygon],
        allow_nearby_m: float = 0.0,
    ) -> int | None:
        rep = poly.representative_point()
        for idx, upoly in enumerate(unit_polys):
            if upoly.contains(rep):
                return idx
        # Overlap ratio check
        best_idx = None
        best_ratio = 0.5
        for idx, upoly in enumerate(unit_polys):
            if poly.area > 0:
                ratio = poly.intersection(upoly).area / poly.area
                if ratio > best_ratio:
                    best_ratio = ratio
                    best_idx = idx
        if best_idx is not None:
            return best_idx

        if allow_nearby_m > 0:
            nearest_idx = None
            nearest_dist = allow_nearby_m
            for idx, upoly in enumerate(unit_polys):
                d = poly.distance(upoly)
                if d <= nearest_dist:
                    nearest_dist = d
                    nearest_idx = idx
            return nearest_idx
        return None

    @staticmethod
    def _cluster_rooms_into_units(
        room_items: list[tuple[Polygon, bool]],
        wall_tol_m: float,
    ) -> list[list[tuple[Polygon, bool]]]:
        n = len(room_items)
        bufs = [p.buffer(wall_tol_m / 2.0 + 0.05) for p, _ in room_items]
        visited = [False] * n
        clusters: list[list[tuple[Polygon, bool]]] = []

        for i in range(n):
            if visited[i]:
                continue
            stack = [i]
            visited[i] = True
            comp: list[tuple[Polygon, bool]] = []
            while stack:
                curr = stack.pop()
                comp.append(room_items[curr])
                for nxt in range(n):
                    if not visited[nxt] and bufs[curr].intersects(bufs[nxt]):
                        visited[nxt] = True
                        stack.append(nxt)
            clusters.append(comp)
        return clusters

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
