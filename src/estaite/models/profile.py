"""Pydantic schema and loader for pluggable DXF YAML layer profiles."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from estaite.config import UNIT_NAME_TO_METERS, default_profiles_dir


class LayerMapping(BaseModel):
    plot_boundary: list[str] = Field(default_factory=list)
    floor_plate: list[str] = Field(default_factory=list)
    unit_boundary: list[str] = Field(default_factory=list)
    room: list[str] = Field(default_factory=list)
    balcony: list[str] = Field(default_factory=list)
    lift: list[str] = Field(default_factory=list)
    staircase: list[str] = Field(default_factory=list)
    shaft: list[str] = Field(default_factory=list)
    lobby_corridor: list[str] = Field(default_factory=list)
    parking: list[str] = Field(default_factory=list)
    door_or_opening: list[str] = Field(default_factory=list)
    room_text: list[str] = Field(default_factory=list)
    north_block: list[str] = Field(default_factory=list)


class TextMatchingConfig(BaseModel):
    search_all_layers_for_labels: bool = True
    strip_dimensions_regex: str = r"\d+['\"]?\s*[xX×]\s*\d+['\"]?"


class DXFProfile(BaseModel):
    profile_name: str
    description: str = ""
    default_units: str = "meters"
    snap_tolerance_m: float = 0.02
    min_room_area_sqm: float = 1.0
    wall_thickness_tol_m: float = 0.35
    layers: LayerMapping = Field(default_factory=LayerMapping)
    text_matching: TextMatchingConfig = Field(default_factory=TextMatchingConfig)

    def default_unit_scale(self) -> float:
        return UNIT_NAME_TO_METERS.get(self.default_units.strip().lower(), 1.0)

    def layer_set(self, category: str) -> set[str]:
        raw: list[str] = getattr(self.layers, category, [])
        return {name.strip().upper() for name in raw}

    def match_categories(self, layer_name: str) -> list[str]:
        """Return all semantic categories matching a CAD layer name (case-insensitive)."""
        norm = layer_name.strip().upper()
        matched: list[str] = []
        for field_name in LayerMapping.model_fields:
            if norm in self.layer_set(field_name):
                matched.append(field_name)
        return matched


def list_builtin_profiles(profiles_dir: Path | None = None) -> list[Path]:
    directory = profiles_dir or default_profiles_dir()
    if not directory.is_dir():
        return []
    return sorted(directory.glob("*.yaml")) + sorted(directory.glob("*.yml"))


def load_profile(name_or_path: str | Path = "predcr_gujarat", profiles_dir: Path | None = None) -> DXFProfile:
    """Load a DXFProfile from a built-in profile name or an explicit YAML file path."""
    candidate = Path(name_or_path)
    if candidate.is_file():
        data = yaml.safe_load(candidate.read_text(encoding="utf-8"))
        return DXFProfile.model_validate(data)

    directory = profiles_dir or default_profiles_dir()
    for ext in ("", ".yaml", ".yml"):
        path = directory / f"{name_or_path}{ext}"
        if path.is_file():
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            return DXFProfile.model_validate(data)

    raise FileNotFoundError(
        f"DXF profile '{name_or_path}' not found in {directory} or as a file path."
    )
