"""Automated QA validation and confidence engine."""

from __future__ import annotations

from statistics import median

from estaite.geometry.metrics import xy_to_polygon
from estaite.models.ir import ProjectIR, QAStatus, QAWarning

HABITABLE_ROLES = {"living", "dining", "living_dining", "master_bedroom", "bedroom", "kitchen"}


def evaluate_project_qa(project: ProjectIR) -> ProjectIR:
    """Run deterministic QA checks across all buildings/floorplates/units and set project.qa_status."""
    warnings: list[QAWarning] = list(project.qa_warnings)

    total_rooms = 0
    habitable_areas: list[float] = []

    for bldg in project.buildings:
        for fp in bldg.floorplates:
            for unit in fp.units:
                total_rooms += len(unit.rooms)

                # 1. RERA delta check
                if unit.rera_delta_pct is not None:
                    abs_delta = abs(unit.rera_delta_pct)
                    if abs_delta > 5.0:
                        warnings.append(
                            QAWarning(
                                severity="FAIL",
                                code="RERA_DELTA_FAIL",
                                floor_id=fp.floor_id,
                                entity_id=unit.unit_id,
                                message=(
                                    f"Unit '{unit.label}' carpet area ({unit.unit_carpet_sqm} m²) deviates "
                                    f"{unit.rera_delta_pct:+.2f}% from declared RERA ({unit.declared_rera_carpet_sqm} m²)."
                                ),
                            )
                        )
                    elif abs_delta > 1.0:
                        warnings.append(
                            QAWarning(
                                severity="WARN",
                                code="RERA_DELTA_WARN",
                                floor_id=fp.floor_id,
                                entity_id=unit.unit_id,
                                message=(
                                    f"Unit '{unit.label}' carpet area ({unit.unit_carpet_sqm} m²) deviates "
                                    f"{unit.rera_delta_pct:+.2f}% from declared RERA ({unit.declared_rera_carpet_sqm} m²)."
                                ),
                            )
                        )

                # 2. Overlapping room polygons within the same unit (>5% of smaller room)
                room_polys = [(r, xy_to_polygon(r.polygon_xy)) for r in unit.rooms if r.polygon_xy]
                for i in range(len(room_polys)):
                    ra, pa = room_polys[i]
                    if pa.is_empty or not pa.is_valid:
                        continue
                    for j in range(i + 1, len(room_polys)):
                        rb, pb = room_polys[j]
                        if pb.is_empty or not pb.is_valid:
                            continue
                        if pa.intersects(pb):
                            inter_area = pa.intersection(pb).area
                            smaller = min(pa.area, pb.area)
                            if smaller > 0 and (inter_area / smaller) > 0.05:
                                overlap_pct = round((inter_area / smaller) * 100.0, 1)
                                warnings.append(
                                    QAWarning(
                                        severity="FAIL",
                                        code="OVERLAPPING_ROOMS",
                                        floor_id=fp.floor_id,
                                        entity_id=unit.unit_id,
                                        message=(
                                            f"Rooms '{ra.raw_label or ra.room_id}' and '{rb.raw_label or rb.room_id}' "
                                            f"in unit '{unit.label}' overlap by {overlap_pct}% ({inter_area:.2f} m²)."
                                        ),
                                    )
                                )

                # 3. Aspect ratio check + collect habitable room areas for drawing-unit sanity check
                for room in unit.rooms:
                    if room.role in HABITABLE_ROLES:
                        if room.area_sqm > 0:
                            habitable_areas.append(room.area_sqm)
                        if room.aspect_ratio > 3.5:
                            warnings.append(
                                QAWarning(
                                    severity="WARN",
                                    code="SUSPECT_ASPECT_RATIO",
                                    floor_id=fp.floor_id,
                                    entity_id=room.room_id,
                                    message=(
                                        f"Habitable room '{room.raw_label or room.room_id}' in '{unit.label}' "
                                        f"has extreme aspect ratio {room.aspect_ratio:.2f} ({room.width_m}m x {room.length_m}m)."
                                    ),
                                )
                            )

    # 4. Zero rooms extracted
    if total_rooms == 0:
        has_missing_ifc = any(w.code == "MISSING_IFCSPACE" for w in warnings)
        if not has_missing_ifc:
            warnings.append(
                QAWarning(
                    severity="FAIL",
                    code="NO_ROOMS_EXTRACTED",
                    message="Zero valid room polygons were extracted from source drawings.",
                )
            )

    # 5. Suspect drawing units check (median habitable room area)
    if habitable_areas:
        med = median(habitable_areas)
        if med > 100.0 or med < 1.5:
            warnings.append(
                QAWarning(
                    severity="WARN",
                    code="SUSPECT_DRAWING_UNITS",
                    message=(
                        f"Median habitable room area is {med:.3f} m² (expected ~8–40 m²). "
                        "Verify DXF $INSUNITS or profile default_units (feet/mm mismatch)."
                    ),
                )
            )

    # Deduplicate exact warning tuples
    deduped: list[QAWarning] = []
    seen: set[tuple[str, str, str | None, str]] = set()
    for w in warnings:
        key = (w.severity, w.code, w.floor_id, w.message)
        if key not in seen:
            seen.add(key)
            deduped.append(w)

    project.qa_warnings = deduped
    project.qa_status = _compute_status(deduped)
    return project


def _compute_status(warnings: list[QAWarning]) -> QAStatus:
    if any(w.severity == "FAIL" for w in warnings):
        return "FAIL"
    if any(w.severity == "WARN" for w in warnings):
        return "WARN"
    return "PASS"
