"""Derived Markdown dossier generator (summary.md)."""

from __future__ import annotations

from estaite.models.ir import ProjectIR


def render_project_summary_md(project: ProjectIR) -> str:
    """Generate a concise human- and LLM-readable project dossier."""
    badge = {"PASS": "✅ PASS", "WARN": "⚠️ WARN", "FAIL": "❌ FAIL"}.get(project.qa_status, project.qa_status)
    lines: list[str] = [
        f"# {project.name} (`{project.project_id}`)",
        "",
        f"**QA Status:** {badge} ({len(project.qa_warnings)} warnings)  ",
        f"**Location:** {project.micro_market or '—'}, {project.city or '—'} | "
        f"**Year:** {project.year or '—'} | **Typology:** {project.typology or '—'}  ",
        f"**Developer:** {project.developer or '—'} | **Architect:** {project.architect or '—'}  ",
        f"**Plot Area:** {project.plot_area_sqm or '—'} m² | **FSI:** {project.fsi_consumed or '—'} | "
        f"**Sources:** {', '.join(project.source_files) or '—'}",
        "",
    ]

    if project.notes:
        lines.extend(["## Notes", "", project.notes.strip(), ""])

    lines.extend([
        "## Floor Plates",
        "",
        "| Building | Level | Typical | Gross (m²) | Unit Carpet (m²) | Efficiency % | Core % | Corridor % | Units | Lifts | Units/Lift |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for bldg in project.buildings:
        for fp in bldg.floorplates:
            upl = f"{fp.units_per_lift:.2f}" if fp.units_per_lift is not None else "—"
            typ = f"Yes (×{fp.repeat_count})" if fp.is_typical else "No"
            lines.append(
                f"| {bldg.name} | {fp.level_label} | {typ} | {fp.gross_area_sqm:.1f} | "
                f"{fp.total_unit_carpet_sqm:.1f} | {fp.floor_efficiency_pct:.2f}% | "
                f"{fp.core_ratio_pct:.2f}% | {fp.corridor_ratio_pct:.2f}% | "
                f"{fp.units_count} | {fp.lifts_count} | {upl} |"
            )

    lines.extend([
        "",
        "## Unit Mix & Carpet Basis",
        "",
        "> **Basis note:** `Net Rooms` sums clear interior room polygons (excluding balconies); "
        "`Carpet` reflects explicit `_UnitBUA`/`_Carpet` boundaries (including internal partitions) when present, "
        "or net room area otherwise.",
        "",
        "| Floor | Unit | BHK | Net Rooms (m²) | Carpet (m²) | Carpet (sq ft) | Balcony (m²) | Loading % | Entry | Corner | RERA Delta |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | ---: |",
    ])
    for bldg in project.buildings:
        for fp in bldg.floorplates:
            for u in fp.units:
                bhk_s = str(u.bhk) if u.bhk else "—"
                load_s = f"{u.loading_pct:.1f}%" if u.loading_pct is not None else "—"
                rera_s = f"{u.rera_delta_pct:+.2f}%" if u.rera_delta_pct is not None else "—"
                lines.append(
                    f"| {fp.level_label} | {u.label} | {bhk_s} | {u.net_room_area_sqm:.1f} | "
                    f"{u.unit_carpet_sqm:.1f} | {u.unit_carpet_sqft:.0f} | {u.balcony_area_sqm:.1f} | "
                    f"{load_s} | {u.entry_facing} | {'Yes' if u.is_corner_unit else 'No'} | {rera_s} |"
                )

    lines.extend(["", "## QA Audit Findings", ""])
    if not project.qa_warnings:
        lines.append("- Zero QA warnings. Geometry, labels, and declared RERA areas verified cleanly.")
    else:
        for w in project.qa_warnings:
            lines.append(f"- **[{w.severity}] `{w.code}`**: {w.message}")

    lines.append("")
    return "\n".join(lines)
