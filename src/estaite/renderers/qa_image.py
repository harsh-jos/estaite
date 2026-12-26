"""Clean, high-contrast annotated floor-plate QA PNG renderer (matplotlib)."""

from __future__ import annotations

import math
from pathlib import Path

from estaite.models.ir import FloorPlate, QAWarning

ROLE_COLORS: dict[str, str] = {
    "living": "#F6E7CB",
    "dining": "#F2DFC1",
    "living_dining": "#F6E7CB",
    "master_bedroom": "#CFE2F3",
    "bedroom": "#DCEAF7",
    "kitchen": "#FCE5CD",
    "toilet": "#D0E8E6",
    "balcony": "#D9EAD3",
    "utility": "#E8E3F3",
    "foyer": "#EFE5DC",
    "pooja": "#FFF2CC",
    "study": "#E2E8F0",
    "store": "#E5E7EB",
    "passage": "#F1F5F9",
    "other": "#EDEDED",
}

CORE_COLORS: dict[str, str] = {
    "lift": "#475569",
    "staircase": "#64748B",
    "shaft": "#334155",
    "lobby_corridor": "#E2E8F0",
    "parking": "#CBD5E1",
}


def render_floorplate_qa_png(
    fp: FloorPlate,
    project_name: str,
    qa_status: str,
    warnings: list[QAWarning],
    output_path: Path,
) -> Path:
    """Render a crisp 1600px-wide annotated top-down floorplate PNG for human QA & vision LLMs."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.patches as mpatches
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon as MplPolygon

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Collect coordinate extents
    all_x: list[float] = []
    all_y: list[float] = []

    def _collect(pts: list[list[float]]) -> None:
        for x, y in pts:
            all_x.append(x)
            all_y.append(y)

    _collect(fp.polygon_xy)
    for c in fp.core_elements:
        _collect(c.polygon_xy)
    for u in fp.units:
        _collect(u.polygon_xy)
        for r in u.rooms:
            _collect(r.polygon_xy)

    if not all_x or not all_y:
        fig, ax = plt.subplots(figsize=(10, 6), dpi=160)
        ax.text(0.5, 0.5, f"{project_name}\nNo geometry extracted ({qa_status})", ha="center", va="center", fontsize=14)
        ax.axis("off")
        fig.savefig(output_path, bbox_inches="tight", facecolor="#FFFFFF")
        plt.close(fig)
        return output_path

    minx, maxx = min(all_x), max(all_x)
    miny, maxy = min(all_y), max(all_y)
    span_x = max(maxx - minx, 5.0)
    span_y = max(maxy - miny, 5.0)
    aspect = span_y / span_x

    fig_w = 11.5
    fig_h = max(6.2, min(11.0, fig_w * aspect * 0.86 + 1.6))
    fig = plt.figure(figsize=(fig_w, fig_h), dpi=140, facecolor="#FFFFFF")
    ax = fig.add_axes([0.04, 0.08, 0.76, 0.78])
    ax.set_facecolor("#F8FAFC")

    # Identify entity IDs with warnings so we can outline them in red dashed stroke
    flagged_ids = {w.entity_id for w in warnings if w.entity_id and w.severity in ("WARN", "FAIL")}

    # 1. Floorplate outer shell
    if len(fp.polygon_xy) >= 3:
        ax.add_patch(
            MplPolygon(
                fp.polygon_xy,
                closed=True,
                facecolor="#FFFFFF",
                edgecolor="#0F172A",
                linewidth=2.0,
                zorder=1,
            )
        )

    # 2. Core elements
    for c in fp.core_elements:
        if len(c.polygon_xy) < 3:
            continue
        fc = CORE_COLORS.get(c.element_type, "#CBD5E1")
        ec = "#1E293B" if c.element_type != "lobby_corridor" else "#94A3B8"
        ax.add_patch(
            MplPolygon(
                c.polygon_xy,
                closed=True,
                facecolor=fc,
                edgecolor=ec,
                linewidth=1.1,
                alpha=0.92,
                zorder=2,
            )
        )
        cx = sum(p[0] for p in c.polygon_xy) / len(c.polygon_xy)
        cy = sum(p[1] for p in c.polygon_xy) / len(c.polygon_xy)
        txt_col = "#FFFFFF" if c.element_type in ("lift", "staircase", "shaft") else "#334155"
        if c.area_sqm >= 3.0:
            short_core = c.label[:11].strip()
            ax.text(
                cx,
                cy,
                f"{short_core}\n{c.area_sqm:.1f}m²",
                ha="center",
                va="center",
                fontsize=5.8,
                fontweight="bold",
                color=txt_col,
                zorder=5,
            )

    # 3. Units and rooms
    for u in fp.units:
        is_u_flagged = u.unit_id in flagged_ids
        if len(u.polygon_xy) >= 3:
            ax.add_patch(
                MplPolygon(
                    u.polygon_xy,
                    closed=True,
                    facecolor="none",
                    edgecolor="#DC2626" if is_u_flagged else "#0F172A",
                    linewidth=2.2 if is_u_flagged else 1.8,
                    linestyle="--" if is_u_flagged else "-",
                    zorder=4,
                )
            )

        for r in u.rooms:
            if len(r.polygon_xy) < 3:
                continue
            is_r_flagged = r.room_id in flagged_ids or r.label_confidence == "low"
            fc = ROLE_COLORS.get(r.role, "#EDEDED")
            ax.add_patch(
                MplPolygon(
                    r.polygon_xy,
                    closed=True,
                    facecolor=fc,
                    edgecolor="#DC2626" if is_r_flagged else "#475569",
                    linewidth=1.6 if is_r_flagged else 0.9,
                    linestyle="--" if is_r_flagged else "-",
                    zorder=3,
                )
            )
            xs = [p[0] for p in r.polygon_xy]
            ys = [p[1] for p in r.polygon_xy]
            cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
            short_title = (r.raw_label or r.role.replace("_", " ").title())[:18]
            if r.area_sqm >= 7.5:
                lbl = f"{short_title}\n{r.area_sqft:.0f} sf ({r.area_sqm:.1f}m²)\n{r.width_m:.1f}×{r.length_m:.1f}m [{r.vastu_quadrant}]"
                fs = 5.8
            elif r.area_sqm >= 3.0:
                lbl = f"{short_title}\n{r.area_sqm:.1f}m²"
                fs = 5.2
            else:
                lbl = short_title[:10]
                fs = 4.6
            ax.text(
                cx,
                cy,
                lbl,
                ha="center",
                va="center",
                fontsize=fs,
                color="#0F172A",
                fontweight="normal",
                zorder=6,
            )

        # Unit badge at top-left of unit bounding box
        if len(u.polygon_xy) >= 3:
            ux = [p[0] for p in u.polygon_xy]
            uy = [p[1] for p in u.polygon_xy]
            badge_x = min(ux) + 0.35
            badge_y = max(uy) - 0.35
            ax.text(
                badge_x,
                badge_y,
                f"{u.label} • {u.unit_carpet_sqft:.0f} sf • Entry:{u.entry_facing}",
                ha="left",
                va="top",
                fontsize=6.5,
                fontweight="bold",
                color="#FFFFFF",
                bbox={"boxstyle": "round,pad=0.25", "facecolor": "#1E293B", "edgecolor": "none", "alpha": 0.9},
                zorder=7,
            )

    pad_x = span_x * 0.06
    pad_y = span_y * 0.08
    ax.set_xlim(minx - pad_x, maxx + pad_x)
    ax.set_ylim(miny - pad_y, maxy + pad_y)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_edgecolor("#CBD5E1")

    # 4. KPI Header Banner
    qa_colors = {"PASS": "#15803D", "WARN": "#B45309", "FAIL": "#B91C1C"}
    qa_col = qa_colors.get(qa_status, "#334155")
    fig.text(
        0.04,
        0.94,
        f"{project_name}  —  {fp.level_label}",
        fontsize=13,
        fontweight="bold",
        color="#0F172A",
    )
    upl = f"{fp.units_per_lift:.1f}" if fp.units_per_lift is not None else "—"
    fig.text(
        0.04,
        0.895,
        (
            f"Gross: {fp.gross_area_sqm:.1f} m²   |   Carpet: {fp.total_unit_carpet_sqm:.1f} m²   |   "
            f"Efficiency: {fp.floor_efficiency_pct:.1f}%   |   Core: {fp.core_ratio_pct:.1f}%   |   "
            f"Corridor: {fp.corridor_ratio_pct:.1f}%   |   Units: {fp.units_count}   |   Units/Lift: {upl}"
        ),
        fontsize=8.5,
        color="#334155",
    )
    fig.text(
        0.96,
        0.93,
        f"QA: {qa_status}",
        ha="right",
        fontsize=10,
        fontweight="bold",
        color="#FFFFFF",
        bbox={"boxstyle": "round,pad=0.35", "facecolor": qa_col, "edgecolor": "none"},
    )

    # 5. Scale bar (bottom left of plot)
    bar_m = 5.0 if span_x >= 18 else 2.0
    sb_x = minx
    sb_y = miny - pad_y * 0.55
    ax.plot([sb_x, sb_x + bar_m], [sb_y, sb_y], color="#0F172A", linewidth=2.5, zorder=8)
    ax.plot([sb_x, sb_x], [sb_y - 0.15, sb_y + 0.15], color="#0F172A", linewidth=1.5, zorder=8)
    ax.plot([sb_x + bar_m, sb_x + bar_m], [sb_y - 0.15, sb_y + 0.15], color="#0F172A", linewidth=1.5, zorder=8)
    ax.text(
        sb_x + bar_m / 2,
        sb_y - pad_y * 0.28,
        f"{bar_m:.0f} m ({bar_m * 3.28084:.1f} ft)",
        ha="center",
        va="top",
        fontsize=7,
        fontweight="bold",
        color="#0F172A",
    )

    # 6. Right-hand Legend & North Arrow Panel
    leg_ax = fig.add_axes([0.81, 0.08, 0.17, 0.78])
    leg_ax.axis("off")

    # North Arrow
    rad = math.radians(fp.north_angle_deg)
    nx, ny = math.sin(rad) * 0.11, math.cos(rad) * 0.075
    leg_ax.annotate(
        "",
        xy=(0.5 + nx, 0.90 + ny),
        xytext=(0.5 - nx * 0.5, 0.90 - ny * 0.5),
        xycoords="axes fraction",
        arrowprops={"arrowstyle": "-|>", "lw": 2.2, "color": "#0F172A"},
    )
    leg_ax.text(
        0.5,
        0.80,
        f"NORTH ({fp.north_angle_deg:.0f}°)",
        ha="center",
        va="center",
        fontsize=8,
        fontweight="bold",
        color="#0F172A",
        transform=leg_ax.transAxes,
    )

    legend_items = [
        ("Living / Dining", ROLE_COLORS["living"]),
        ("Master Bed", ROLE_COLORS["master_bedroom"]),
        ("Bedroom", ROLE_COLORS["bedroom"]),
        ("Kitchen", ROLE_COLORS["kitchen"]),
        ("Toilet / Bath", ROLE_COLORS["toilet"]),
        ("Balcony", ROLE_COLORS["balcony"]),
        ("Utility / Foyer", ROLE_COLORS["utility"]),
        ("Lift / Stair / Shaft", CORE_COLORS["lift"]),
        ("Lobby / Corridor", CORE_COLORS["lobby_corridor"]),
    ]
    patches = [mpatches.Patch(facecolor=col, edgecolor="#475569", label=name) for name, col in legend_items]
    leg_ax.legend(
        handles=patches,
        loc="center",
        bbox_to_anchor=(0.5, 0.45),
        frameon=True,
        facecolor="#F8FAFC",
        edgecolor="#CBD5E1",
        fontsize=7.2,
        title="Room Roles",
        title_fontsize=8,
    )

    warn_cnt = len([w for w in warnings if w.severity in ("WARN", "FAIL")])
    leg_ax.text(
        0.5,
        0.08,
        f"Warnings: {warn_cnt}\nRed dashed = flagged",
        ha="center",
        va="center",
        fontsize=7,
        color="#B91C1C" if warn_cnt else "#15803D",
        transform=leg_ax.transAxes,
    )

    fig.savefig(output_path, dpi=140, facecolor="#FFFFFF")
    plt.close(fig)
    return output_path
