"""Global configuration, unit conversion constants, and path resolution."""

from __future__ import annotations

from pathlib import Path

SCHEMA_VERSION = "0.1.0"
SQM_TO_SQFT = 10.763910416709722
M_TO_FT = 3.280839895013123

# DXF $INSUNITS mapping to meters
DXF_INSUNITS_TO_METERS: dict[int, float] = {
    1: 0.0254,       # Inches
    2: 0.3048,       # Feet
    4: 0.001,        # Millimeters
    5: 0.01,         # Centimeters
    6: 1.0,          # Meters
}

UNIT_NAME_TO_METERS: dict[str, float] = {
    "m": 1.0,
    "meter": 1.0,
    "meters": 1.0,
    "mm": 0.001,
    "millimeter": 0.001,
    "millimeters": 0.001,
    "cm": 0.01,
    "centimeter": 0.01,
    "centimeters": 0.01,
    "ft": 0.3048,
    "foot": 0.3048,
    "feet": 0.3048,
    "in": 0.0254,
    "inch": 0.0254,
    "inches": 0.0254,
}


def repo_root() -> Path:
    """Resolve repository root (or package parent when installed)."""
    # src/estaite/config.py -> repo root is 3 levels up
    candidate = Path(__file__).resolve().parents[2]
    if (candidate / "profiles").exists():
        return candidate
    return Path.cwd()


def default_profiles_dir() -> Path:
    """Return directory containing built-in YAML layer profiles."""
    root = repo_root()
    if (root / "profiles").is_dir():
        return root / "profiles"
    return Path.cwd() / "profiles"


def default_examples_dir() -> Path:
    """Return directory containing built-in example/demo assets."""
    root = repo_root()
    if (root / "examples").is_dir():
        return root / "examples"
    return Path.cwd() / "examples"


def sqm_to_sqft(area_sqm: float) -> float:
    return round(area_sqm * SQM_TO_SQFT, 2)


def sqft_to_sqm(area_sqft: float) -> float:
    return area_sqft / SQM_TO_SQFT
