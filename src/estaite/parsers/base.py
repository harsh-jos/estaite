"""Abstract base parser interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from estaite.models.ir import Building, ProjectMetadata, QAWarning


class BaseDrawingParser(ABC):
    """Contract implemented by DXF and IFC drawing parsers."""

    @abstractmethod
    def parse(
        self,
        file_path: Path,
        project_id: str,
        metadata: ProjectMetadata | None = None,
    ) -> tuple[Building, list[QAWarning]]:
        """Parse a drawing file into a Building IR and any parser-level QAWarnings."""
