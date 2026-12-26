"""Sidecar metadata (project.yaml) and text document (.pdf, .md, .txt) parser."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import yaml

from estaite.models.ir import ProjectMetadata, SidecarDocument


def load_project_metadata(project_dir: Path) -> ProjectMetadata:
    """Load optional project.yaml / project.yml from a project directory."""
    for name in ("project.yaml", "project.yml"):
        meta_path = project_dir / name
        if meta_path.is_file():
            raw = yaml.safe_load(meta_path.read_text(encoding="utf-8")) or {}
            return ProjectMetadata.model_validate(raw)
    return ProjectMetadata()


def extract_sidecar_documents(project_dir: Path, metadata: ProjectMetadata | None = None) -> list[SidecarDocument]:
    """Extract searchable text chunks from project.yaml notes and optional PDF/MD/TXT sidecars.

    Hard rule: Sidecar PDFs are strictly indexed for text/table search (FTS5) and are NEVER
    used for geometric area calculation.
    """
    docs: list[SidecarDocument] = []

    if metadata and metadata.notes and metadata.notes.strip():
        docs.append(
            SidecarDocument(
                source_file="project.yaml",
                section="notes",
                content=metadata.notes.strip(),
            )
        )

    # Scan project root and docs/ subfolder for .pdf, .md, .txt
    search_dirs = [project_dir]
    docs_dir = project_dir / "docs"
    if docs_dir.is_dir():
        search_dirs.append(docs_dir)

    seen: set[Path] = set()
    for folder in search_dirs:
        for path in sorted(folder.iterdir()):
            if not path.is_file() or path in seen:
                continue
            seen.add(path)
            suffix = path.suffix.lower()
            rel_name = str(path.relative_to(project_dir))
            if suffix == ".pdf":
                docs.extend(_extract_pdf_pages(path, rel_name))
            elif suffix in (".md", ".txt"):
                text = path.read_text(encoding="utf-8", errors="ignore").strip()
                if text:
                    docs.append(
                        SidecarDocument(
                            source_file=rel_name,
                            section="document",
                            content=text,
                        )
                    )
    return docs


def _extract_pdf_pages(pdf_path: Path, rel_name: str) -> list[SidecarDocument]:
    chunks: list[SidecarDocument] = []
    try:
        with pymupdf.open(pdf_path) as doc:
            for page_idx, page in enumerate(doc, start=1):
                text = page.get_text("text").strip()
                if text:
                    chunks.append(
                        SidecarDocument(
                            source_file=rel_name,
                            section=f"page_{page_idx}",
                            content=text,
                        )
                    )
    except Exception as exc:  # pragma: no cover - defensive against corrupt PDFs
        chunks.append(
            SidecarDocument(
                source_file=rel_name,
                section="error",
                content=f"Failed to extract PDF text: {exc}",
            )
        )
    return chunks
