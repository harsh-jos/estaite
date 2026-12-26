"""SQLite relational + FTS5 portfolio knowledge base store."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from estaite.models.ir import ProjectIR

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS projects (
    project_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT,
    micro_market TEXT,
    year INTEGER,
    typology TEXT,
    developer TEXT,
    architect TEXT,
    plot_area_sqm REAL,
    fsi_consumed REAL,
    floors_count INTEGER,
    qa_status TEXT NOT NULL,
    warning_count INTEGER DEFAULT 0,
    compiled_dir TEXT NOT NULL,
    ingested_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS floorplates (
    floor_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    building_name TEXT NOT NULL,
    level_label TEXT NOT NULL,
    is_typical INTEGER NOT NULL,
    repeat_count INTEGER DEFAULT 1,
    north_angle_deg REAL DEFAULT 0.0,
    gross_area_sqm REAL,
    total_unit_carpet_sqm REAL,
    total_balcony_sqm REAL,
    core_area_sqm REAL,
    corridor_area_sqm REAL,
    core_ratio_pct REAL,
    corridor_ratio_pct REAL,
    floor_efficiency_pct REAL,
    units_count INTEGER,
    lifts_count INTEGER,
    staircases_count INTEGER,
    units_per_lift REAL,
    qa_image_path TEXT
);

CREATE TABLE IF NOT EXISTS units (
    unit_id TEXT PRIMARY KEY,
    floor_id TEXT NOT NULL REFERENCES floorplates(floor_id) ON DELETE CASCADE,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    bhk INTEGER,
    is_corner_unit INTEGER,
    net_room_area_sqm REAL,
    unit_carpet_sqm REAL,
    unit_carpet_sqft REAL,
    declared_rera_carpet_sqm REAL,
    rera_delta_pct REAL,
    balcony_area_sqm REAL,
    bua_est_sqm REAL,
    sbua_est_sqm REAL,
    loading_pct REAL,
    entry_facing TEXT
);

CREATE TABLE IF NOT EXISTS rooms (
    room_pk INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id TEXT NOT NULL REFERENCES units(unit_id) ON DELETE CASCADE,
    room_id TEXT NOT NULL,
    raw_label TEXT,
    role TEXT NOT NULL,
    area_sqm REAL,
    area_sqft REAL,
    width_m REAL,
    length_m REAL,
    aspect_ratio REAL,
    vastu_quadrant TEXT,
    exterior_faces TEXT,
    has_west_exposure INTEGER,
    has_exterior_wall INTEGER,
    label_confidence TEXT
);

CREATE TABLE IF NOT EXISTS adjacencies (
    adj_pk INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id TEXT NOT NULL REFERENCES units(unit_id) ON DELETE CASCADE,
    from_room TEXT NOT NULL,
    to_room TEXT NOT NULL,
    edge_type TEXT NOT NULL,
    width_m REAL
);

CREATE TABLE IF NOT EXISTS qa_warnings (
    warn_pk INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    floor_id TEXT,
    severity TEXT NOT NULL,
    code TEXT NOT NULL,
    message TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
    project_id UNINDEXED,
    source_file,
    section,
    content
);

CREATE INDEX IF NOT EXISTS idx_floorplates_project ON floorplates(project_id);
CREATE INDEX IF NOT EXISTS idx_units_project ON units(project_id);
CREATE INDEX IF NOT EXISTS idx_units_bhk ON units(bhk);
CREATE INDEX IF NOT EXISTS idx_rooms_unit ON rooms(unit_id);
CREATE INDEX IF NOT EXISTS idx_rooms_role ON rooms(role);
CREATE INDEX IF NOT EXISTS idx_qa_project ON qa_warnings(project_id);
"""


class PortfolioDatabase:
    """Wrapper around `compiled/portfolio.sqlite`."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def upsert_project(self, project: ProjectIR, compiled_dir: Path) -> None:
        """Atomically replace a project and all its child floorplates/units/rooms/notes."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.connect() as conn:
            # Remove prior data for this project (CASCADE handles relational children; clear FTS explicitly)
            conn.execute("DELETE FROM documents_fts WHERE project_id = ?", (project.project_id,))
            conn.execute("DELETE FROM projects WHERE project_id = ?", (project.project_id,))

            floors_count = project.floors_count
            if floors_count is None and project.buildings:
                floors_count = max(b.floors_count for b in project.buildings)

            conn.execute(
                """
                INSERT INTO projects (
                    project_id, name, city, micro_market, year, typology,
                    developer, architect, plot_area_sqm, fsi_consumed, floors_count,
                    qa_status, warning_count, compiled_dir, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project.project_id,
                    project.name,
                    project.city,
                    project.micro_market,
                    project.year,
                    project.typology,
                    project.developer,
                    project.architect,
                    project.plot_area_sqm,
                    project.fsi_consumed,
                    floors_count,
                    project.qa_status,
                    len(project.qa_warnings),
                    str(compiled_dir.resolve()),
                    now_iso,
                ),
            )

            for bldg in project.buildings:
                for fp in bldg.floorplates:
                    conn.execute(
                        """
                        INSERT INTO floorplates (
                            floor_id, project_id, building_name, level_label, is_typical,
                            repeat_count, north_angle_deg, gross_area_sqm, total_unit_carpet_sqm,
                            total_balcony_sqm, core_area_sqm, corridor_area_sqm,
                            core_ratio_pct, corridor_ratio_pct, floor_efficiency_pct,
                            units_count, lifts_count, staircases_count, units_per_lift, qa_image_path
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            fp.floor_id,
                            project.project_id,
                            bldg.name,
                            fp.level_label,
                            1 if fp.is_typical else 0,
                            fp.repeat_count,
                            fp.north_angle_deg,
                            fp.gross_area_sqm,
                            fp.total_unit_carpet_sqm,
                            fp.total_balcony_sqm,
                            fp.core_area_sqm,
                            fp.corridor_area_sqm,
                            fp.core_ratio_pct,
                            fp.corridor_ratio_pct,
                            fp.floor_efficiency_pct,
                            fp.units_count,
                            fp.lifts_count,
                            fp.staircases_count,
                            fp.units_per_lift,
                            fp.qa_image_path,
                        ),
                    )

                    for unit in fp.units:
                        conn.execute(
                            """
                            INSERT INTO units (
                                unit_id, floor_id, project_id, label, bhk, is_corner_unit,
                                net_room_area_sqm, unit_carpet_sqm, unit_carpet_sqft,
                                declared_rera_carpet_sqm, rera_delta_pct, balcony_area_sqm,
                                bua_est_sqm, sbua_est_sqm, loading_pct, entry_facing
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                unit.unit_id,
                                fp.floor_id,
                                project.project_id,
                                unit.label,
                                unit.bhk,
                                1 if unit.is_corner_unit else 0,
                                unit.net_room_area_sqm,
                                unit.unit_carpet_sqm,
                                unit.unit_carpet_sqft,
                                unit.declared_rera_carpet_sqm,
                                unit.rera_delta_pct,
                                unit.balcony_area_sqm,
                                unit.bua_est_sqm,
                                unit.sbua_est_sqm,
                                unit.loading_pct,
                                unit.entry_facing,
                            ),
                        )

                        for room in unit.rooms:
                            conn.execute(
                                """
                                INSERT INTO rooms (
                                    unit_id, room_id, raw_label, role, area_sqm, area_sqft,
                                    width_m, length_m, aspect_ratio, vastu_quadrant,
                                    exterior_faces, has_west_exposure, has_exterior_wall, label_confidence
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    unit.unit_id,
                                    room.room_id,
                                    room.raw_label,
                                    room.role,
                                    room.area_sqm,
                                    room.area_sqft,
                                    room.width_m,
                                    room.length_m,
                                    room.aspect_ratio,
                                    room.vastu_quadrant,
                                    json.dumps(room.exterior_faces),
                                    1 if room.has_west_exposure else 0,
                                    1 if room.has_exterior_wall else 0,
                                    room.label_confidence,
                                ),
                            )

                        for adj in unit.adjacencies:
                            conn.execute(
                                """
                                INSERT INTO adjacencies (unit_id, from_room, to_room, edge_type, width_m)
                                VALUES (?, ?, ?, ?, ?)
                                """,
                                (
                                    unit.unit_id,
                                    adj.from_room,
                                    adj.to_room,
                                    adj.edge_type,
                                    adj.width_m,
                                ),
                            )

            for warn in project.qa_warnings:
                conn.execute(
                    """
                    INSERT INTO qa_warnings (project_id, floor_id, severity, code, message)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (project.project_id, warn.floor_id, warn.severity, warn.code, warn.message),
                )

            for doc in project.sidecar_documents:
                conn.execute(
                    """
                    INSERT INTO documents_fts (project_id, source_file, section, content)
                    VALUES (?, ?, ?, ?)
                    """,
                    (project.project_id, doc.source_file, doc.section, doc.content),
                )

    def delete_project(self, project_id: str) -> bool:
        with self.connect() as conn:
            conn.execute("DELETE FROM documents_fts WHERE project_id = ?", (project_id,))
            cur = conn.execute("DELETE FROM projects WHERE project_id = ?", (project_id,))
            return cur.rowcount > 0
