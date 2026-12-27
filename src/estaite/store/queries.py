"""Deterministic portfolio query and benchmarking engine backed by SQLite + FTS5."""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any, Literal

from estaite.renderers.mermaid import render_unit_mermaid_from_rows
from estaite.store.database import PortfolioDatabase

_FORBIDDEN_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|PRAGMA|VACUUM|REINDEX)\b",
    re.IGNORECASE,
)


class PortfolioQueryEngine:
    """Read-only deterministic queries powering CLI, MCP Server, Static Report, and Home UI."""

    def __init__(self, compiled_dir: Path) -> None:
        self.compiled_dir = Path(compiled_dir)
        self.db_path = self.compiled_dir / "portfolio.sqlite"
        self.db = PortfolioDatabase(self.db_path)

    def list_projects(
        self,
        city: str | None = None,
        typology: str | None = None,
        qa_status: str | None = None,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM projects WHERE 1=1"
        params: list[Any] = []
        if city:
            sql += " AND LOWER(city) = LOWER(?)"
            params.append(city)
        if typology:
            sql += " AND LOWER(typology) = LOWER(?)"
            params.append(typology)
        if qa_status:
            sql += " AND UPPER(qa_status) = UPPER(?)"
            params.append(qa_status)
        sql += " ORDER BY year DESC, name ASC"

        with self.db.connect() as conn:
            proj_rows = conn.execute(sql, params).fetchall()
            results: list[dict[str, Any]] = []
            for p in proj_rows:
                pid = p["project_id"]
                typ_fp = conn.execute(
                    """
                    SELECT * FROM floorplates
                    WHERE project_id = ?
                    ORDER BY is_typical DESC, total_unit_carpet_sqm DESC
                    LIMIT 1
                    """,
                    (pid,),
                ).fetchone()

                unit_rows = conn.execute(
                    "SELECT bhk FROM units WHERE project_id = ?" + (" AND floor_id = ?" if typ_fp else ""),
                    (pid, typ_fp["floor_id"]) if typ_fp else (pid,),
                ).fetchall()
                mix_counter: Counter[str] = Counter()
                for u in unit_rows:
                    key = f"{u['bhk']}BHK" if u["bhk"] else "Other"
                    mix_counter[key] += 1

                results.append(
                    {
                        "project_id": pid,
                        "name": p["name"],
                        "city": p["city"],
                        "micro_market": p["micro_market"],
                        "year": p["year"],
                        "typology": p["typology"],
                        "developer": p["developer"],
                        "architect": p["architect"],
                        "floors_count": p["floors_count"],
                        "plot_area_sqm": p["plot_area_sqm"],
                        "fsi_consumed": p["fsi_consumed"],
                        "typical_floor_id": typ_fp["floor_id"] if typ_fp else None,
                        "typical_efficiency_pct": typ_fp["floor_efficiency_pct"] if typ_fp else None,
                        "typical_core_ratio_pct": typ_fp["core_ratio_pct"] if typ_fp else None,
                        "typical_corridor_ratio_pct": typ_fp["corridor_ratio_pct"] if typ_fp else None,
                        "typical_units_per_lift": typ_fp["units_per_lift"] if typ_fp else None,
                        "qa_image_path": typ_fp["qa_image_path"] if typ_fp else None,
                        "unit_mix": dict(sorted(mix_counter.items())),
                        "qa_status": p["qa_status"],
                        "warning_count": p["warning_count"],
                        "ingested_at": p["ingested_at"],
                    }
                )
        return results

    def search_units(
        self,
        bhk: int | None = None,
        min_carpet_sqft: float | None = None,
        max_carpet_sqft: float | None = None,
        max_loading_pct: float | None = None,
        entry_facing: list[str] | None = None,
        corner_only: bool = False,
        require_room_vastu: dict[str, list[str]] | None = None,
        exclude_west_bedrooms: bool = False,
        include_failed: bool = False,
        typical_only: bool = False,
        sort_by: Literal["loading_pct", "carpet_sqft", "floor_efficiency_pct"] = "loading_pct",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        sql = """
            SELECT
                u.*,
                f.level_label, f.is_typical, f.floor_efficiency_pct,
                f.core_ratio_pct, f.corridor_ratio_pct, f.qa_image_path,
                p.name AS project_name, p.city, p.micro_market, p.year,
                p.typology, p.qa_status
            FROM units u
            JOIN floorplates f ON u.floor_id = f.floor_id
            JOIN projects p ON u.project_id = p.project_id
            WHERE 1=1
        """
        params: list[Any] = []

        if not include_failed:
            sql += " AND p.qa_status != 'FAIL'"
        if typical_only:
            sql += " AND f.is_typical = 1"
        if bhk is not None:
            sql += " AND u.bhk = ?"
            params.append(bhk)
        if min_carpet_sqft is not None:
            sql += " AND u.unit_carpet_sqft >= ?"
            params.append(min_carpet_sqft)
        if max_carpet_sqft is not None:
            sql += " AND u.unit_carpet_sqft <= ?"
            params.append(max_carpet_sqft)
        if max_loading_pct is not None:
            sql += " AND (u.loading_pct IS NOT NULL AND u.loading_pct <= ?)"
            params.append(max_loading_pct)
        if entry_facing:
            norm_faces = [e.strip().upper() for e in entry_facing]
            placeholders = ",".join("?" for _ in norm_faces)
            sql += f" AND UPPER(u.entry_facing) IN ({placeholders})"
            params.extend(norm_faces)
        if corner_only:
            sql += " AND u.is_corner_unit = 1"

        order_clause = {
            "loading_pct": "COALESCE(u.loading_pct, 9999) ASC, u.unit_carpet_sqft DESC",
            "carpet_sqft": "u.unit_carpet_sqft DESC",
            "floor_efficiency_pct": "COALESCE(f.floor_efficiency_pct, 0) DESC, COALESCE(u.loading_pct, 9999) ASC",
        }.get(sort_by, "COALESCE(u.loading_pct, 9999) ASC")
        sql += f" ORDER BY {order_clause}"

        with self.db.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            filtered: list[dict[str, Any]] = []

            for row in rows:
                uid = row["unit_id"]
                room_rows = conn.execute("SELECT * FROM rooms WHERE unit_id = ?", (uid,)).fetchall()

                # Exclude units having any west-facing bedroom
                if exclude_west_bedrooms:
                    has_west_bed = any(
                        r["role"] in ("master_bedroom", "bedroom") and r["has_west_exposure"] == 1
                        for r in room_rows
                    )
                    if has_west_bed:
                        continue

                # Check required room Vastu quadrants
                if require_room_vastu:
                    vastu_ok = True
                    for req_role, allowed_quads in require_room_vastu.items():
                        norm_role = req_role.strip().lower()
                        norm_quads = {q.strip().upper() for q in allowed_quads}
                        matching_rooms = [r for r in room_rows if r["role"].lower() == norm_role]
                        if not matching_rooms or not any(
                            (r["vastu_quadrant"] or "").upper() in norm_quads for r in matching_rooms
                        ):
                            vastu_ok = False
                            break
                    if not vastu_ok:
                        continue

                vastu_summary = {
                    r["role"]: r["vastu_quadrant"]
                    for r in room_rows
                    if r["role"] in ("kitchen", "master_bedroom", "living", "living_dining", "pooja")
                }
                west_beds = sum(
                    1
                    for r in room_rows
                    if r["role"] in ("master_bedroom", "bedroom") and r["has_west_exposure"] == 1
                )

                filtered.append(
                    {
                        "unit_id": uid,
                        "project_id": row["project_id"],
                        "project_name": row["project_name"],
                        "city": row["city"],
                        "year": row["year"],
                        "floor_id": row["floor_id"],
                        "level_label": row["level_label"],
                        "label": row["label"],
                        "bhk": row["bhk"],
                        "is_corner_unit": bool(row["is_corner_unit"]),
                        "unit_carpet_sqm": row["unit_carpet_sqm"],
                        "unit_carpet_sqft": row["unit_carpet_sqft"],
                        "net_room_area_sqm": row["net_room_area_sqm"],
                        "balcony_area_sqm": row["balcony_area_sqm"],
                        "loading_pct": row["loading_pct"],
                        "floor_efficiency_pct": row["floor_efficiency_pct"],
                        "entry_facing": row["entry_facing"],
                        "rera_delta_pct": row["rera_delta_pct"],
                        "vastu_highlights": vastu_summary,
                        "west_facing_bedrooms": west_beds,
                        "qa_status": row["qa_status"],
                    }
                )
                if len(filtered) >= limit:
                    break
        return filtered

    def benchmark_efficiency(
        self,
        group_by: Literal["project", "bhk", "city", "typology"] = "project",
        include_warn: bool = True,
    ) -> dict[str, Any]:
        status_filter = "('PASS', 'WARN')" if include_warn else "('PASS')"
        with self.db.connect() as conn:
            fp_rows = conn.execute(
                f"""
                SELECT f.*, p.name AS project_name, p.city, p.typology, p.qa_status
                FROM floorplates f
                JOIN projects p ON f.project_id = p.project_id
                WHERE f.is_typical = 1 AND p.qa_status IN {status_filter}
                """
            ).fetchall()

            unit_rows = conn.execute(
                f"""
                SELECT u.*, f.floor_efficiency_pct, f.core_ratio_pct, f.corridor_ratio_pct,
                       f.units_per_lift, p.name AS project_name, p.city, p.typology, p.qa_status
                FROM units u
                JOIN floorplates f ON u.floor_id = f.floor_id
                JOIN projects p ON u.project_id = p.project_id
                WHERE f.is_typical = 1 AND p.qa_status IN {status_filter}
                """
            ).fetchall()

        def stats(vals: list[float]) -> dict[str, float | None]:
            clean = [v for v in vals if v is not None]
            if not clean:
                return {"min": None, "median": None, "max": None}
            return {
                "min": round(min(clean), 2),
                "median": round(float(median(clean)), 2),
                "max": round(max(clean), 2),
            }

        groups: list[dict[str, Any]] = []
        if group_by == "bhk":
            buckets: dict[str, list[Any]] = defaultdict(list)
            for u in unit_rows:
                key = f"{u['bhk']}BHK" if u["bhk"] else "Other"
                buckets[key].append(u)
            for key, items in sorted(buckets.items()):
                groups.append(
                    {
                        "group": key,
                        "unit_count": len(items),
                        "carpet_sqft": stats([r["unit_carpet_sqft"] for r in items]),
                        "loading_pct": stats([r["loading_pct"] for r in items]),
                        "floor_efficiency_pct": stats([r["floor_efficiency_pct"] for r in items]),
                        "core_ratio_pct": stats([r["core_ratio_pct"] for r in items]),
                    }
                )
        else:
            fp_buckets: dict[str, list[Any]] = defaultdict(list)
            u_buckets: dict[str, list[Any]] = defaultdict(list)
            for f in fp_rows:
                key = (
                    f["project_id"]
                    if group_by == "project"
                    else (f[group_by] or "Unspecified")
                )
                fp_buckets[key].append(f)
            for u in unit_rows:
                key = (
                    u["project_id"]
                    if group_by == "project"
                    else (u[group_by] or "Unspecified")
                )
                u_buckets[key].append(u)

            for key, fps in sorted(fp_buckets.items()):
                us = u_buckets.get(key, [])
                label = fps[0]["project_name"] if group_by == "project" else key
                groups.append(
                    {
                        "group": key,
                        "label": label,
                        "floorplate_count": len(fps),
                        "unit_count": len(us),
                        "floor_efficiency_pct": stats([r["floor_efficiency_pct"] for r in fps]),
                        "core_ratio_pct": stats([r["core_ratio_pct"] for r in fps]),
                        "corridor_ratio_pct": stats([r["corridor_ratio_pct"] for r in fps]),
                        "units_per_lift": stats([r["units_per_lift"] for r in fps]),
                        "loading_pct": stats([r["loading_pct"] for r in us]),
                    }
                )

        # Portfolio-wide outliers by floor_efficiency_pct
        ranked_fps = sorted(
            [dict(r) for r in fp_rows if r["floor_efficiency_pct"] is not None],
            key=lambda x: x["floor_efficiency_pct"],
            reverse=True,
        )
        outliers = {
            "highest_efficiency": (
                {
                    "project_id": ranked_fps[0]["project_id"],
                    "project_name": ranked_fps[0]["project_name"],
                    "floor_efficiency_pct": ranked_fps[0]["floor_efficiency_pct"],
                }
                if ranked_fps
                else None
            ),
            "lowest_efficiency": (
                {
                    "project_id": ranked_fps[-1]["project_id"],
                    "project_name": ranked_fps[-1]["project_name"],
                    "floor_efficiency_pct": ranked_fps[-1]["floor_efficiency_pct"],
                }
                if ranked_fps
                else None
            ),
        }

        return {
            "group_by": group_by,
            "include_warn": include_warn,
            "portfolio_summary": {
                "typical_floorplates": len(fp_rows),
                "typical_units": len(unit_rows),
                "floor_efficiency_pct": stats([r["floor_efficiency_pct"] for r in fp_rows]),
                "core_ratio_pct": stats([r["core_ratio_pct"] for r in fp_rows]),
                "corridor_ratio_pct": stats([r["corridor_ratio_pct"] for r in fp_rows]),
                "loading_pct": stats([r["loading_pct"] for r in unit_rows]),
            },
            "groups": groups,
            "outliers": outliers,
        }

    def compare_floorplates(self, project_ids: list[str]) -> dict[str, Any]:
        comparison: list[dict[str, Any]] = []
        with self.db.connect() as conn:
            for pid in project_ids:
                p = conn.execute("SELECT * FROM projects WHERE project_id = ?", (pid,)).fetchone()
                if not p:
                    comparison.append({"project_id": pid, "error": "Project not found"})
                    continue
                fp = conn.execute(
                    """
                    SELECT * FROM floorplates
                    WHERE project_id = ?
                    ORDER BY is_typical DESC, total_unit_carpet_sqm DESC
                    LIMIT 1
                    """,
                    (pid,),
                ).fetchone()
                warns = [
                    dict(w)
                    for w in conn.execute(
                        "SELECT severity, code, message FROM qa_warnings WHERE project_id = ?", (pid,)
                    ).fetchall()
                ]
                if not fp:
                    comparison.append(
                        {
                            "project_id": pid,
                            "name": p["name"],
                            "qa_status": p["qa_status"],
                            "qa_warnings": warns,
                            "error": "No floorplates extracted",
                        }
                    )
                    continue

                units = conn.execute(
                    "SELECT * FROM units WHERE floor_id = ?", (fp["floor_id"],)
                ).fetchall()
                mix = Counter(f"{u['bhk']}BHK" if u["bhk"] else "Other" for u in units)
                corner_cnt = sum(1 for u in units if u["is_corner_unit"] == 1)
                corner_pct = round((corner_cnt / len(units)) * 100.0, 1) if units else 0.0
                avg_loading = (
                    round(
                        sum(u["loading_pct"] for u in units if u["loading_pct"] is not None)
                        / max(1, sum(1 for u in units if u["loading_pct"] is not None)),
                        2,
                    )
                    if units
                    else None
                )

                comparison.append(
                    {
                        "project_id": pid,
                        "name": p["name"],
                        "city": p["city"],
                        "year": p["year"],
                        "floor_id": fp["floor_id"],
                        "level_label": fp["level_label"],
                        "gross_area_sqm": fp["gross_area_sqm"],
                        "total_unit_carpet_sqm": fp["total_unit_carpet_sqm"],
                        "total_balcony_sqm": fp["total_balcony_sqm"],
                        "core_area_sqm": fp["core_area_sqm"],
                        "corridor_area_sqm": fp["corridor_area_sqm"],
                        "floor_efficiency_pct": fp["floor_efficiency_pct"],
                        "core_ratio_pct": fp["core_ratio_pct"],
                        "corridor_ratio_pct": fp["corridor_ratio_pct"],
                        "units_count": fp["units_count"],
                        "lifts_count": fp["lifts_count"],
                        "staircases_count": fp["staircases_count"],
                        "units_per_lift": fp["units_per_lift"],
                        "avg_loading_pct": avg_loading,
                        "corner_unit_pct": corner_pct,
                        "unit_mix": dict(sorted(mix.items())),
                        "qa_image_path": fp["qa_image_path"],
                        "qa_status": p["qa_status"],
                        "qa_warnings": warns,
                    }
                )
        return {"compared_count": len(comparison), "projects": comparison}

    def get_unit_dossier(self, unit_id: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            u = conn.execute(
                """
                SELECT u.*, f.level_label, f.floor_efficiency_pct, f.north_angle_deg, f.qa_image_path,
                       p.name AS project_name, p.city, p.qa_status
                FROM units u
                JOIN floorplates f ON u.floor_id = f.floor_id
                JOIN projects p ON u.project_id = p.project_id
                WHERE u.unit_id = ?
                """,
                (unit_id,),
            ).fetchone()
            if not u:
                return None

            rooms = [
                {
                    **dict(r),
                    "exterior_faces": json.loads(r["exterior_faces"] or "[]"),
                    "has_west_exposure": bool(r["has_west_exposure"]),
                    "has_exterior_wall": bool(r["has_exterior_wall"]),
                }
                for r in conn.execute("SELECT * FROM rooms WHERE unit_id = ? ORDER BY area_sqm DESC", (unit_id,)).fetchall()
            ]
            adjs = [
                dict(a)
                for a in conn.execute("SELECT from_room, to_room, edge_type, width_m FROM adjacencies WHERE unit_id = ?", (unit_id,)).fetchall()
            ]
            warns = [
                dict(w)
                for w in conn.execute(
                    "SELECT severity, code, message FROM qa_warnings WHERE project_id = ?", (u["project_id"],)
                ).fetchall()
            ]

        mermaid = render_unit_mermaid_from_rows(rooms, adjs)
        return {
            "unit_id": u["unit_id"],
            "project_id": u["project_id"],
            "project_name": u["project_name"],
            "city": u["city"],
            "floor_id": u["floor_id"],
            "level_label": u["level_label"],
            "north_angle_deg": u["north_angle_deg"],
            "label": u["label"],
            "bhk": u["bhk"],
            "is_corner_unit": bool(u["is_corner_unit"]),
            "net_room_area_sqm": u["net_room_area_sqm"],
            "unit_carpet_sqm": u["unit_carpet_sqm"],
            "unit_carpet_sqft": u["unit_carpet_sqft"],
            "declared_rera_carpet_sqm": u["declared_rera_carpet_sqm"],
            "rera_delta_pct": u["rera_delta_pct"],
            "balcony_area_sqm": u["balcony_area_sqm"],
            "bua_est_sqm": u["bua_est_sqm"],
            "sbua_est_sqm": u["sbua_est_sqm"],
            "loading_pct": u["loading_pct"],
            "entry_facing": u["entry_facing"],
            "floor_efficiency_pct": u["floor_efficiency_pct"],
            "qa_image_path": u["qa_image_path"],
            "qa_status": u["qa_status"],
            "rooms": rooms,
            "adjacencies": adjs,
            "topology_mermaid": mermaid,
            "project_warnings": warns,
        }

    def get_floor_visual_info(self, floor_id: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            fp = conn.execute(
                """
                SELECT f.*, p.name AS project_name, p.qa_status
                FROM floorplates f
                JOIN projects p ON f.project_id = p.project_id
                WHERE f.floor_id = ?
                """,
                (floor_id,),
            ).fetchone()
            if not fp:
                return None
            warns = [
                dict(w)
                for w in conn.execute(
                    "SELECT severity, code, message FROM qa_warnings WHERE project_id = ? AND (floor_id IS NULL OR floor_id = ?)",
                    (fp["project_id"], floor_id),
                ).fetchall()
            ]
        return {
            **dict(fp),
            "warnings": warns,
        }

    def search_notes(
        self,
        query: str,
        project_id: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        if not query or not query.strip():
            return []
        # Sanitize FTS5 query safely
        tokens = [t.strip("\"'*()") for t in query.strip().split() if t.strip("\"'*()")]
        if not tokens:
            return []
        fts_query = " OR ".join(f'"{t}"' for t in tokens)

        sql = """
            SELECT
                d.project_id,
                p.name AS project_name,
                d.source_file,
                d.section,
                snippet(documents_fts, 3, '[', ']', '...', 24) AS snippet,
                bm25(documents_fts) AS rank
            FROM documents_fts d
            JOIN projects p ON d.project_id = p.project_id
            WHERE documents_fts MATCH ?
        """
        params: list[Any] = [fts_query]
        if project_id:
            sql += " AND d.project_id = ?"
            params.append(project_id)
        sql += " ORDER BY rank LIMIT ?"
        params.append(limit)

        with self.db.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def get_qa_audit(self, project_id: str | None = None) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            sql = "SELECT * FROM projects"
            params: list[Any] = []
            if project_id:
                sql += " WHERE project_id = ?"
                params.append(project_id)
            sql += " ORDER BY name ASC"
            projs = conn.execute(sql, params).fetchall()

            audit: list[dict[str, Any]] = []
            for p in projs:
                pid = p["project_id"]
                warns = [
                    dict(w)
                    for w in conn.execute(
                        "SELECT floor_id, severity, code, message FROM qa_warnings WHERE project_id = ?",
                        (pid,),
                    ).fetchall()
                ]
                floors = [
                    dict(f)
                    for f in conn.execute(
                        "SELECT floor_id, level_label, is_typical, floor_efficiency_pct, qa_image_path FROM floorplates WHERE project_id = ?",
                        (pid,),
                    ).fetchall()
                ]
                rera_deltas = [
                    dict(u)
                    for u in conn.execute(
                        """
                        SELECT unit_id, label, unit_carpet_sqm, declared_rera_carpet_sqm, rera_delta_pct
                        FROM units
                        WHERE project_id = ? AND declared_rera_carpet_sqm IS NOT NULL
                        """,
                        (pid,),
                    ).fetchall()
                ]
                audit.append(
                    {
                        "project_id": pid,
                        "name": p["name"],
                        "qa_status": p["qa_status"],
                        "warning_count": p["warning_count"],
                        "warnings": warns,
                        "floorplates": floors,
                        "rera_deltas": rera_deltas,
                    }
                )
        return audit

    def get_project_detail(self, project_id: str) -> dict[str, Any] | None:
        """Full project detail payload for the Home UI and reports."""
        with self.db.connect() as conn:
            p = conn.execute("SELECT * FROM projects WHERE project_id = ?", (project_id,)).fetchone()
            if not p:
                return None
            floors = [
                dict(f)
                for f in conn.execute(
                    "SELECT * FROM floorplates WHERE project_id = ? ORDER BY is_typical DESC, floor_id ASC",
                    (project_id,),
                ).fetchall()
            ]
            units = [
                dict(u)
                for u in conn.execute(
                    "SELECT * FROM units WHERE project_id = ? ORDER BY floor_id, label",
                    (project_id,),
                ).fetchall()
            ]
            warns = [
                dict(w)
                for w in conn.execute(
                    "SELECT * FROM qa_warnings WHERE project_id = ?", (project_id,)
                ).fetchall()
            ]
            docs = [
                dict(d)
                for d in conn.execute(
                    "SELECT source_file, section, content FROM documents_fts WHERE project_id = ?",
                    (project_id,),
                ).fetchall()
            ]
        return {
            **dict(p),
            "floorplates": floors,
            "units": units,
            "warnings": warns,
            "documents": docs,
        }

    def get_verification_envelope(self) -> dict[str, Any]:
        """Return portfolio-wide QA trust metadata attached to MCP tool responses."""
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT project_id, name, qa_status, warning_count FROM projects ORDER BY name"
            ).fetchall()
        failed = [dict(r) for r in rows if r["qa_status"] == "FAIL"]
        warned = [dict(r) for r in rows if r["qa_status"] == "WARN"]
        passed = [dict(r) for r in rows if r["qa_status"] == "PASS"]
        return {
            "total_projects": len(rows),
            "qa_counts": {"PASS": len(passed), "WARN": len(warned), "FAIL": len(failed)},
            "failed_projects": [p["project_id"] for p in failed],
            "warned_projects": [
                {"project_id": p["project_id"], "warning_count": p["warning_count"]} for p in warned
            ],
            "carpet_basis_note": (
                "unit_carpet_sqm reflects explicit CAD unit boundary polylines (including internal partitions) "
                "when present, or net_room_area_sqm otherwise. Always check qa_warnings and rera_delta_pct."
            ),
        }

    def inspect_schema(self) -> dict[str, Any]:
        """Return compact portfolio inventory, full SQLite schema, row counts, and geometry sandbox reference."""
        tables_info: dict[str, Any] = {}
        with self.db.connect() as conn:
            tbls = conn.execute(
                """
                SELECT name, type FROM sqlite_master
                WHERE type IN ('table', 'view')
                  AND name NOT LIKE 'sqlite_%'
                  AND name NOT LIKE 'documents_fts_%'
                ORDER BY name
                """
            ).fetchall()
            for t in tbls:
                tname = t["name"]
                cols = [
                    {"name": c["name"], "type": c["type"] or "TEXT"}
                    for c in conn.execute(f'PRAGMA table_info("{tname}")').fetchall()
                ]
                cnt = conn.execute(f'SELECT COUNT(*) FROM "{tname}"').fetchone()[0]
                tables_info[tname] = {"row_count": cnt, "columns": cols}

        projects = self.list_projects()
        return {
            "projects": projects,
            "tables": tables_info,
            "geometry_sandbox_context": {
                "variables": ["floor", "units", "rooms", "core", "adjacencies"],
                "helpers": [
                    "distance_m(a, b)",
                    "centroid_distance_m(a, b)",
                    "overlap_area_sqm(a, b)",
                    "perimeter_m(a)",
                    "exterior_wall_length_m(a, tol_m=0.45)",
                    "nearest(item, candidates)",
                    "rooms_by_role(role_or_list)",
                    "core_by_type(type_or_list)",
                    "math",
                    "mean",
                    "median",
                    "unary_union",
                ],
                "rule": "Assign your output to `result` (or end with an expression). Raw polygons stay on disk.",
            },
            "verification": self.get_verification_envelope(),
        }

    def query_sql_readonly(
        self,
        sql: str | None = None,
        queries: dict[str, str] | None = None,
        max_rows: int = 100,
    ) -> dict[str, Any]:
        """Execute one or a batch (up to 8) of strictly read-only SQLite SELECT/WITH queries."""
        capped_rows = max(1, min(int(max_rows), 500))
        batch: dict[str, str] = {}
        if queries:
            if len(queries) > 8:
                raise ValueError("Batch `queries` accepts at most 8 named SELECT statements per call.")
            batch.update(queries)
        if sql:
            batch["result"] = sql
        if not batch:
            raise ValueError("Provide either `sql` or `queries`.")

        # Validate read-only syntax before opening connection
        for label, stmt in batch.items():
            cleaned = stmt.strip().rstrip(";").strip()
            if ";" in cleaned:
                raise ValueError(f"Query '{label}' contains multiple statements; only single SELECT/WITH allowed.")
            if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
                raise ValueError(f"Query '{label}' must start with SELECT or WITH (read-only).")
            if _FORBIDDEN_SQL_RE.search(cleaned):
                raise ValueError(f"Query '{label}' contains a forbidden write/DDL keyword.")

        # Open database strictly read-only via SQLite URI
        ro_uri = f"file:{self.db_path.resolve()}?mode=ro"
        conn = sqlite3.connect(ro_uri, uri=True, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON;")

        results: dict[str, Any] = {}
        try:
            for label, stmt in batch.items():
                cleaned = stmt.strip().rstrip(";")
                cur = conn.execute(cleaned)
                rows = cur.fetchmany(capped_rows + 1)
                truncated = len(rows) > capped_rows
                if truncated:
                    rows = rows[:capped_rows]
                results[label] = {
                    "row_count": len(rows),
                    "truncated": truncated,
                    "columns": [d[0] for d in cur.description] if cur.description else [],
                    "rows": [dict(r) for r in rows],
                }
        finally:
            conn.close()

        return {
            "results": results,
            "verification": self.get_verification_envelope(),
        }
