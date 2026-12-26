"""Deterministic room-role and BHK classification from architectural labels (English + German/European IFC + Indian CAD abbreviations)."""

from __future__ import annotations

import re

from estaite.models.ir import RoomRole

# Ordered from most specific to most general
_ROLE_PATTERNS: list[tuple[RoomRole, re.Pattern[str]]] = [
    (
        "master_bedroom",
        re.compile(
            r"\b(m\.?\s*bed(?:room)?|master\s*bed(?:room)?|mbr|m\.?\s*b\.?\s*r\.?|primary\s*bed(?:room)?|eltern|hauptschlafzimmer)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "bedroom",
        re.compile(
            r"\b(bed(?:room)?|c\.?\s*bed|g\.?\s*bed|k\.?\s*bed|guest\s*bed|kids?\s*bed|children'?s?\s*room|schlaf(?:en|zimmer)|kinderzimmer|g[aä]stezimmer)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "living_dining",
        re.compile(
            r"\b(living\s*[/&+,-]\s*dining|living\s+dining|drawing\s*[/&+,-]\s*dining|wohn(?:en)?\s*[/&+,-]\s*ess(?:en)?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "living",
        re.compile(
            r"\b(liv(?:ing)?(?:\s*room)?|drawing(?:\s*room)?|hall|lounge|family\s*room|sit\s*room|wohn(?:en|zimmer)|galerie)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "dining",
        re.compile(r"\b(din(?:ing)?(?:\s*room)?|ess(?:en|zimmer))\b", re.IGNORECASE),
    ),
    (
        "kitchen",
        re.compile(r"\b(kit(?:chen)?|pantry|k[uü]che|kochnische)\b", re.IGNORECASE),
    ),
    (
        "toilet",
        re.compile(
            r"\b(m\.?\s*toi(?:let)?|c\.?\s*toi(?:let)?|toi(?:let)?|bath(?:room)?|w\.?\s*c\.?|powder(?:\s*room)?|washroom|restroom|lavatory|bad(?:ezimmer)?|dusche|wc)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "balcony",
        re.compile(
            r"\b(bal(?:cony)?|sit[\s-]*out|verandah?|terrace|deck|loggia|balkon|terrasse)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "utility",
        re.compile(
            r"\b(wash(?:\s*yard|\s*area)?|util(?:ity)?|laundry|dry\s*balcony|service\s*yard|hauswirtschaft|hwr|abstell)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "foyer",
        re.compile(
            r"\b(foyer|entry|entrance|vestibule|mud\s*room|windfang|diele|eingang)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "pooja",
        re.compile(r"\b(pooja|puja|mandir|prayer(?:\s*room)?)\b", re.IGNORECASE),
    ),
    (
        "study",
        re.compile(
            r"\b(study|home\s*office|office|work\s*room|den|arbeitszimmer|b[uü]ro|buero)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "store",
        re.compile(r"\b(store|storage|closet|wardrobe|walk[\s-]*in|dress(?:ing)?|lager|kammer|technik|keller(?:raum)?)\b", re.IGNORECASE),
    ),
    (
        "passage",
        re.compile(r"\b(passage|corridor|hallway|gallery|flur|gang)\b", re.IGNORECASE),
    ),
]

_BHK_REGEX = re.compile(r"\b(\d+)\s*BHK\b", re.IGNORECASE)
_MTEXT_CODE_REGEX = re.compile(r"\\[A-Za-z][^;]*;|[{}]")


def clean_cad_text(raw: str, strip_dimensions_regex: str | None = None) -> str:
    """Clean AutoCAD MTEXT formatting codes and optional inline dimension suffixes."""
    text = raw.replace("\\P", " ").replace("\\n", " ").replace("\n", " ")
    text = _MTEXT_CODE_REGEX.sub(" ", text)
    if strip_dimensions_regex:
        text = re.sub(strip_dimensions_regex, " ", text)
    # Remove leftover bare dimension lines like 12'-0" x 14'-6" or 3.5m x 4.2m
    text = re.sub(r"\b\d+(?:\.\d+)?\s*(?:'|\"|ft|m|mm)?\s*[xX×]\s*\d+(?:\.\d+)?\s*(?:'|\"|ft|m|mm)?\b", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def classify_room_role(label: str) -> RoomRole:
    """Classify a room label into a canonical RoomRole enum."""
    cleaned = clean_cad_text(label)
    if not cleaned:
        return "other"
    for role, pattern in _ROLE_PATTERNS:
        if pattern.search(cleaned):
            return role
    return "other"


def is_corridor_or_core_space_name(label: str) -> str | None:
    """Detect if an IFC space label represents a public core/circulation element."""
    cleaned = clean_cad_text(label).lower()
    if any(k in cleaned for k in ("lift", "elevator", "aufzug", "fahrstuhl")):
        return "lift"
    if any(k in cleaned for k in ("stair", "treppe", "treppenhaus")):
        return "staircase"
    if any(k in cleaned for k in ("shaft", "duct", "schacht", "ots", "riser", "void")):
        return "shaft"
    if any(k in cleaned for k in ("lobby", "common corridor", "public corridor", "lift lobby", "foyer common", "vorraum", "flur", "treppenraum")):
        return "lobby_corridor"
    return None


def infer_bhk(unit_label: str, room_roles: list[RoomRole]) -> tuple[int | None, int | None]:
    """Return (inferred_bhk, label_bhk_if_present).

    Counts `master_bedroom` + `bedroom` rooms; if none found, falls back to explicit BHK in unit label.
    """
    bedroom_count = sum(1 for r in room_roles if r in ("master_bedroom", "bedroom"))
    m = _BHK_REGEX.search(unit_label or "")
    label_bhk = int(m.group(1)) if m else None
    if bedroom_count > 0:
        return bedroom_count, label_bhk
    return label_bhk, label_bhk
