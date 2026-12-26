"""Canonical Intermediate Representation (IR) Pydantic v2 models for estaite."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from estaite.config import SCHEMA_VERSION

RoomRole = Literal[
    "living",
    "dining",
    "living_dining",
    "kitchen",
    "master_bedroom",
    "bedroom",
    "toilet",
    "balcony",
    "utility",
    "foyer",
    "pooja",
    "study",
    "store",
    "passage",
    "other",
]

EdgeType = Literal["door", "opening", "shared_wall"]
QAStatus = Literal["PASS", "WARN", "FAIL"]
QASeverity = Literal["INFO", "WARN", "FAIL"]
CoreElementType = Literal["lift", "staircase", "shaft", "lobby_corridor", "parking"]
VastuQuadrant = Literal["N", "NE", "E", "SE", "S", "SW", "W", "NW", "CENTER", "UNKNOWN"]
CardinalFace = Literal["N", "E", "S", "W"]
LabelConfidence = Literal["high", "medium", "low"]


class QAWarning(BaseModel):
    severity: QASeverity
    code: str
    message: str
    floor_id: str | None = None
    entity_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class Adjacency(BaseModel):
    from_room: str
    to_room: str
    edge_type: EdgeType
    width_m: float | None = None


class Room(BaseModel):
    room_id: str
    raw_label: str = ""
    role: RoomRole = "other"
    area_sqm: float = 0.0
    area_sqft: float = 0.0
    width_m: float = 0.0
    length_m: float = 0.0
    aspect_ratio: float = 1.0
    vastu_quadrant: VastuQuadrant = "UNKNOWN"
    exterior_faces: list[CardinalFace] = Field(default_factory=list)
    has_west_exposure: bool = False
    has_exterior_wall: bool = False
    label_confidence: LabelConfidence = "high"
    polygon_xy: list[list[float]] = Field(default_factory=list)


class Unit(BaseModel):
    unit_id: str
    label: str
    bhk: int | None = None
    is_corner_unit: bool = False
    net_room_area_sqm: float = 0.0
    unit_carpet_sqm: float = 0.0
    unit_carpet_sqft: float = 0.0
    declared_rera_carpet_sqm: float | None = None
    rera_delta_pct: float | None = None
    balcony_area_sqm: float = 0.0
    bua_est_sqm: float = 0.0
    sbua_est_sqm: float = 0.0
    loading_pct: float | None = None
    entry_facing: VastuQuadrant = "UNKNOWN"
    polygon_xy: list[list[float]] = Field(default_factory=list)
    rooms: list[Room] = Field(default_factory=list)
    adjacencies: list[Adjacency] = Field(default_factory=list)


class CoreElement(BaseModel):
    element_id: str
    element_type: CoreElementType
    label: str = ""
    area_sqm: float = 0.0
    polygon_xy: list[list[float]] = Field(default_factory=list)


class FloorPlate(BaseModel):
    floor_id: str
    level_label: str
    elevation_m: float | None = None
    is_typical: bool = False
    repeat_count: int = 1
    north_angle_deg: float = 0.0
    gross_area_sqm: float = 0.0
    total_unit_carpet_sqm: float = 0.0
    total_balcony_sqm: float = 0.0
    core_area_sqm: float = 0.0
    corridor_area_sqm: float = 0.0
    core_ratio_pct: float = 0.0
    corridor_ratio_pct: float = 0.0
    floor_efficiency_pct: float = 0.0
    units_count: int = 0
    lifts_count: int = 0
    staircases_count: int = 0
    units_per_lift: float | None = None
    polygon_xy: list[list[float]] = Field(default_factory=list)
    core_elements: list[CoreElement] = Field(default_factory=list)
    units: list[Unit] = Field(default_factory=list)
    qa_image_path: str | None = None


class Building(BaseModel):
    building_id: str
    name: str
    floors_count: int = 1
    north_angle_deg: float = 0.0
    floorplates: list[FloorPlate] = Field(default_factory=list)


class SidecarDocument(BaseModel):
    source_file: str
    section: str = "body"
    content: str


class ProjectMetadata(BaseModel):
    """Schema for optional project.yaml sidecar."""

    project_id: str | None = None
    name: str | None = None
    city: str | None = None
    micro_market: str | None = None
    year: int | None = None
    typology: str | None = None
    developer: str | None = None
    architect: str | None = None
    plot_area_sqm: float | None = None
    fsi_consumed: float | None = None
    floors_count: int | None = None
    north_angle_deg: float | None = None
    dxf_profile: str | None = None
    declared_rera_carpet_by_unit: dict[str, float] = Field(default_factory=dict)
    notes: str | None = None


class ProjectIR(BaseModel):
    """Canonical project-level spatial intermediate representation (building.json)."""

    schema_version: str = SCHEMA_VERSION
    project_id: str
    name: str
    city: str | None = None
    micro_market: str | None = None
    year: int | None = None
    typology: str | None = None
    developer: str | None = None
    architect: str | None = None
    plot_area_sqm: float | None = None
    fsi_consumed: float | None = None
    floors_count: int | None = None
    north_angle_deg: float | None = None
    dxf_profile: str | None = None
    source_files: list[str] = Field(default_factory=list)
    notes: str | None = None
    declared_rera_carpet_by_unit: dict[str, float] = Field(default_factory=dict)
    qa_status: QAStatus = "PASS"
    qa_warnings: list[QAWarning] = Field(default_factory=list)
    buildings: list[Building] = Field(default_factory=list)
    sidecar_documents: list[SidecarDocument] = Field(default_factory=list)
