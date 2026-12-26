"""End-to-end portfolio ingestion compiler and demo portfolio bootstrapper."""

from __future__ import annotations

import importlib.util
import re
import shutil
from pathlib import Path

import yaml

from estaite.config import default_examples_dir
from estaite.geometry.qa import evaluate_project_qa
from estaite.models.ir import Building, ProjectIR, QAWarning
from estaite.parsers.dxf_parser import DXFParser
from estaite.parsers.ifc_parser import IFCParser
from estaite.parsers.sidecar_parser import extract_sidecar_documents, load_project_metadata
from estaite.renderers.markdown import render_project_summary_md
from estaite.renderers.mermaid import render_project_mermaid
from estaite.renderers.qa_image import render_floorplate_qa_png
from estaite.store.database import PortfolioDatabase


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", text.strip().lower()).strip("_") or "project"


def _discover_project_dirs(source_path: Path) -> list[Path]:
    """Detect whether source_path is a single project dir or a portfolio of project subdirs."""
    source_path = Path(source_path)
    if not source_path.exists():
        raise FileNotFoundError(f"Source path not found: {source_path}")
    if source_path.is_file():
        return [source_path.parent]

    direct_drawings = [
        p for p in source_path.iterdir()
        if p.is_file() and p.suffix.lower() in (".dxf", ".ifc")
    ]
    if direct_drawings:
        return [source_path]

    project_dirs: list[Path] = []
    for sub in sorted(source_path.iterdir()):
        if not sub.is_dir() or sub.name.startswith("."):
            continue
        has_drawings = any(
            f.is_file() and f.suffix.lower() in (".dxf", ".ifc")
            for f in sub.iterdir()
        )
        if has_drawings or (sub / "project.yaml").is_file() or (sub / "project.yml").is_file():
            project_dirs.append(sub)
    return project_dirs


def compile_project(
    project_dir: Path,
    out_dir: Path,
    default_profile: str = "predcr_gujarat",
    db: PortfolioDatabase | None = None,
) -> ProjectIR:
    """Compile a single project directory into canonical JSON, derived artifacts, and SQLite."""
    project_dir = Path(project_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    meta = load_project_metadata(project_dir)
    project_id = meta.project_id or _slugify(project_dir.name)
    name = meta.name or project_dir.name.replace("_", " ").replace("-", " ").title()
    profile_name = meta.dxf_profile or default_profile

    dxf_files = sorted(p for p in project_dir.iterdir() if p.is_file() and p.suffix.lower() == ".dxf")
    ifc_files = sorted(p for p in project_dir.iterdir() if p.is_file() and p.suffix.lower() == ".ifc")

    buildings: list[Building] = []
    warnings: list[QAWarning] = []
    source_files: list[str] = []

    if dxf_files:
        dxf_parser = DXFParser(profile_name)
        for df in dxf_files:
            source_files.append(df.name)
            try:
                bldg, w = dxf_parser.parse(df, project_id=project_id, metadata=meta)
                buildings.append(bldg)
                warnings.extend(w)
            except Exception as exc:
                warnings.append(
                    QAWarning(
                        severity="FAIL",
                        code="DXF_PARSE_ERROR",
                        message=f"Failed to parse DXF '{df.name}': {exc}",
                    )
                )

    if ifc_files:
        ifc_parser = IFCParser()
        for inf in ifc_files:
            source_files.append(inf.name)
            try:
                bldg, w = ifc_parser.parse(inf, project_id=project_id, metadata=meta)
                buildings.append(bldg)
                warnings.extend(w)
            except Exception as exc:
                warnings.append(
                    QAWarning(
                        severity="FAIL",
                        code="IFC_PARSE_ERROR",
                        message=f"Failed to parse IFC '{inf.name}': {exc}",
                    )
                )

    sidecar_docs = extract_sidecar_documents(project_dir, metadata=meta)

    project = ProjectIR(
        project_id=project_id,
        name=name,
        city=meta.city,
        micro_market=meta.micro_market,
        year=meta.year,
        typology=meta.typology,
        developer=meta.developer,
        architect=meta.architect,
        plot_area_sqm=meta.plot_area_sqm,
        fsi_consumed=meta.fsi_consumed,
        floors_count=meta.floors_count or (max((b.floors_count for b in buildings), default=1)),
        north_angle_deg=meta.north_angle_deg,
        dxf_profile=profile_name if dxf_files else None,
        source_files=source_files,
        notes=meta.notes,
        declared_rera_carpet_by_unit=meta.declared_rera_carpet_by_unit,
        qa_warnings=warnings,
        buildings=buildings,
        sidecar_documents=sidecar_docs,
    )

    # Run automated QA engine
    evaluate_project_qa(project)

    # Write compiled project folder
    proj_out = out_dir / project_id
    proj_out.mkdir(parents=True, exist_ok=True)

    # Render annotated QA PNGs for every floorplate
    for bldg in project.buildings:
        for fp in bldg.floorplates:
            slug = _slugify(fp.floor_id.split("::")[-1])
            png_name = f"floor_{slug}_qa.png"
            png_path = proj_out / png_name
            fp_warns = [w for w in project.qa_warnings if w.floor_id in (None, fp.floor_id)]
            render_floorplate_qa_png(
                fp=fp,
                project_name=project.name,
                qa_status=project.qa_status,
                warnings=fp_warns,
                output_path=png_path,
            )
            fp.qa_image_path = str(png_path.resolve())

    # Canonical IR JSON (source of truth)
    (proj_out / "building.json").write_text(
        project.model_dump_json(indent=2),
        encoding="utf-8",
    )

    # Derived Markdown dossier & Mermaid topology
    (proj_out / "summary.md").write_text(render_project_summary_md(project), encoding="utf-8")
    (proj_out / "topology.mmd").write_text(render_project_mermaid(project), encoding="utf-8")

    # Upsert into portfolio.sqlite
    target_db = db or PortfolioDatabase(out_dir / "portfolio.sqlite")
    target_db.upsert_project(project, compiled_dir=proj_out)
    return project


def ingest_portfolio(
    source_path: Path,
    out_dir: Path,
    default_profile: str = "predcr_gujarat",
) -> list[ProjectIR]:
    """Compile a single project or an entire portfolio directory into out_dir."""
    project_dirs = _discover_project_dirs(source_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    db = PortfolioDatabase(out_dir / "portfolio.sqlite")

    compiled: list[ProjectIR] = []
    for pdir in project_dirs:
        compiled.append(
            compile_project(pdir, out_dir=out_dir, default_profile=default_profile, db=db)
        )
    return compiled


def init_demo_portfolio(target_dir: Path) -> list[Path]:
    """Bootstrap the built-in demo portfolio: 3 PreDCR residential DXF towers + 2 real open-BIM IFC buildings."""
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    examples_dir = default_examples_dir()
    gen_script = examples_dir / "generate_demo_dxf.py"
    if not gen_script.is_file():
        raise FileNotFoundError(f"Demo DXF generator not found at {gen_script}")

    spec = importlib.util.spec_from_file_location("generate_demo_dxf", gen_script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load {gen_script}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    created: list[Path] = list(mod.generate_all_demo_dxfs(target_dir))

    # Add real open-source IFC models if present in examples/real_ifc/
    real_ifc_dir = examples_dir / "real_ifc"
    fzk_src = real_ifc_dir / "AC20-FZK-Haus.ifc"
    if fzk_src.is_file():
        fzk_dir = target_dir / "fzk_haus_ifc"
        fzk_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fzk_src, fzk_dir / fzk_src.name)
        meta = {
            "project_id": "fzk_haus_ifc",
            "name": "FZK Haus (KIT Open-BIM IFC4)",
            "city": "Karlsruhe",
            "micro_market": "KIT Campus",
            "year": 2020,
            "typology": "plotted",
            "developer": "KIT / buildingSMART Open Sample",
            "architect": "ArchiCAD 20 Reference Model",
            "floors_count": 2,
            "notes": (
                "Real-world open-source ArchiCAD 20 IFC4 reference residential house (KIT FZK-Haus). "
                "Includes Ground Floor (Erdgeschoss) with 6 spaces and Attic Gallery (Dachgeschoss), "
                "TrueNorth rotated 50° clockwise, and Qto/BaseQuantities area verification."
            ),
        }
        (fzk_dir / "project.yaml").write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf-8")
        created.append(fzk_dir)

    smiley_src = real_ifc_dir / "AC-20-Smiley-West-10-Bldg.ifc"
    if smiley_src.is_file():
        sm_dir = target_dir / "smiley_west_apartments_ifc"
        sm_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(smiley_src, sm_dir / smiley_src.name)
        meta = {
            "project_id": "smiley_west_apartments_ifc",
            "name": "Smiley West Apartments (Real IFC4)",
            "city": "Karlsruhe",
            "micro_market": "Weststadt",
            "year": 2021,
            "typology": "residential_highrise",
            "developer": "IBPSA / buildingSMART Reference",
            "architect": "ArchiCAD 20 Multi-Unit Model",
            "floors_count": 4,
            "notes": (
                "Real-world multi-storey, multi-unit European apartment block exported in IFC4 (140 IfcSpace, 170 IfcDoor). "
                "Demonstrates automatic multi-wing gross area calculation, repeating residential levels, and door-based unit clustering."
            ),
        }
        (sm_dir / "project.yaml").write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf-8")
        created.append(sm_dir)

    return created
