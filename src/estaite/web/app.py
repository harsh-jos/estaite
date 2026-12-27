"""FastAPI local Platform Home UI server (`estaite ui`).

Serves as the control center and visual home of the estaite platform:
- Portfolio overview, project & unit explorer, benchmarking, visual side-by-side compare
- MCP Setup & Connect center (one-click configs for Claude Desktop, Cursor, Claude Code, HTTP)
- Workspace ingestion (upload .dxf/.ifc + sidecars, compile local folders, bootstrap demo corpus)
- DXF YAML Layer Profile viewer & editor
- QA audit & full-text sidecar notes search
- One-click standalone static HTML report export
"""

from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from estaite.compiler import compile_project, ingest_portfolio, init_demo_portfolio
from estaite.config import default_profiles_dir, repo_root
from estaite.mcp_server.server import generate_mcp_client_configs
from estaite.models.profile import DXFProfile, list_builtin_profiles, load_profile
from estaite.renderers.html_report import generate_static_html_report
from estaite.store.queries import PortfolioQueryEngine


class IngestFolderRequest(BaseModel):
    source_path: str
    profile: str = "predcr_gujarat"


class SaveProfileRequest(BaseModel):
    profile_name: str
    yaml_content: str


def create_app(
    compiled_dir: Path,
    profiles_dir: Path | None = None,
    uploads_dir: Path | None = None,
) -> FastAPI:
    compiled_path = Path(compiled_dir).resolve()
    compiled_path.mkdir(parents=True, exist_ok=True)
    prof_path = Path(profiles_dir).resolve() if profiles_dir else default_profiles_dir().resolve()
    prof_path.mkdir(parents=True, exist_ok=True)
    up_path = Path(uploads_dir).resolve() if uploads_dir else (compiled_path / "_uploads")

    engine = PortfolioQueryEngine(compiled_path)
    frontend_dist = repo_root() / "frontend" / "dist"

    app = FastAPI(title="estaite — Platform Home", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    assets_dir = frontend_dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    _PUBLIC_BRAND_FILES = {
        "favicon.ico": "image/x-icon",
        "favicon.png": "image/png",
        "logo-mark.png": "image/png",
        "logo-icon-tile.png": "image/png",
        "logo-full.png": "image/png",
    }

    @app.get("/{asset_name}")
    def public_brand_asset(asset_name: str) -> FileResponse:
        media = _PUBLIC_BRAND_FILES.get(asset_name)
        if not media:
            raise HTTPException(status_code=404, detail="Not found")
        target = frontend_dist / asset_name
        if not target.is_file():
            raise HTTPException(status_code=404, detail="Asset not built")
        return FileResponse(target, media_type=media)

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        index_html = frontend_dist / "index.html"
        if index_html.is_file():
            return HTMLResponse(index_html.read_text(encoding="utf-8"))
        return HTMLResponse(
            """<!doctype html><html lang="en"><body style="font-family:system-ui;padding:2rem;max-width:640px;margin:auto">
            <h2>estaite frontend is not built yet</h2>
            <p>Run <code>cd frontend && npm install && npm run build</code> and refresh this page,
            or run <code>cd frontend && npm run dev</code> on port 5173.</p>
            </body></html>""",
            status_code=200,
        )

    @app.get("/api/overview")
    def api_overview() -> dict[str, Any]:
        projects = engine.list_projects()
        benchmark = engine.benchmark_efficiency(group_by="project", include_warn=True)
        qa_counts = {"PASS": 0, "WARN": 0, "FAIL": 0}
        for p in projects:
            qa_counts[p["qa_status"]] = qa_counts.get(p["qa_status"], 0) + 1
        units = engine.search_units(limit=500, include_failed=True)
        return {
            "compiled_dir": str(compiled_path),
            "db_path": str(engine.db_path),
            "projects_count": len(projects),
            "units_count": len(units),
            "qa_counts": qa_counts,
            "portfolio_summary": benchmark["portfolio_summary"],
            "outliers": benchmark["outliers"],
            "projects": projects,
        }

    @app.get("/api/projects")
    def api_projects(
        city: str | None = None,
        typology: str | None = None,
        qa_status: str | None = None,
    ) -> list[dict[str, Any]]:
        return engine.list_projects(city=city, typology=typology, qa_status=qa_status)

    @app.get("/api/projects/{project_id}")
    def api_project_detail(project_id: str) -> dict[str, Any]:
        detail = engine.get_project_detail(project_id)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
        return detail

    @app.delete("/api/projects/{project_id}")
    def api_delete_project(project_id: str) -> dict[str, Any]:
        deleted = engine.db.delete_project(project_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
        proj_folder = compiled_path / project_id
        if proj_folder.is_dir() and proj_folder.parent == compiled_path:
            shutil.rmtree(proj_folder, ignore_errors=True)
        return {"deleted": True, "project_id": project_id}

    @app.get("/api/units")
    def api_units(
        bhk: int | None = None,
        min_carpet_sqft: float | None = None,
        max_carpet_sqft: float | None = None,
        max_loading_pct: float | None = None,
        entry_facing: str | None = None,
        corner_only: bool = False,
        kitchen_vastu: str | None = None,
        exclude_west_bedrooms: bool = False,
        include_failed: bool = True,
        sort_by: str = "loading_pct",
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        entry_list = [e.strip() for e in entry_facing.split(",") if e.strip()] if entry_facing else None
        vastu_req = {"kitchen": [kitchen_vastu.strip()]} if kitchen_vastu else None
        valid_sort = sort_by if sort_by in ("loading_pct", "carpet_sqft", "floor_efficiency_pct") else "loading_pct"
        return engine.search_units(
            bhk=bhk,
            min_carpet_sqft=min_carpet_sqft,
            max_carpet_sqft=max_carpet_sqft,
            max_loading_pct=max_loading_pct,
            entry_facing=entry_list,
            corner_only=corner_only,
            require_room_vastu=vastu_req,
            exclude_west_bedrooms=exclude_west_bedrooms,
            include_failed=include_failed,
            sort_by=valid_sort,  # type: ignore[arg-type]
            limit=limit,
        )

    @app.get("/api/units/{unit_id:path}")
    def api_unit_dossier(unit_id: str) -> dict[str, Any]:
        dossier = engine.get_unit_dossier(unit_id)
        if dossier is None:
            raise HTTPException(status_code=404, detail=f"Unit '{unit_id}' not found")
        return dossier

    @app.get("/api/benchmark")
    def api_benchmark(
        group_by: str = Query("project", pattern="^(project|bhk|city|typology)$"),
        include_warn: bool = True,
    ) -> dict[str, Any]:
        return engine.benchmark_efficiency(group_by=group_by, include_warn=include_warn)  # type: ignore[arg-type]

    @app.get("/api/compare")
    def api_compare(project_ids: str = Query(..., description="Comma-separated project IDs")) -> dict[str, Any]:
        ids = [p.strip() for p in project_ids.split(",") if p.strip()]
        if not ids:
            return {"compared_count": 0, "projects": []}
        return engine.compare_floorplates(ids[:6])

    @app.get("/api/qa")
    def api_qa(project_id: str | None = None) -> list[dict[str, Any]]:
        return engine.get_qa_audit(project_id=project_id)

    @app.get("/api/notes/search")
    def api_search_notes(q: str = "", project_id: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        return engine.search_notes(query=q, project_id=project_id, limit=limit)

    @app.get("/api/floors/{floor_id:path}/image")
    def api_floor_image(floor_id: str) -> FileResponse:
        info = engine.get_floor_visual_info(floor_id)
        if not info or not info.get("qa_image_path"):
            raise HTTPException(status_code=404, detail="Floor plate image not found")
        img_path = Path(info["qa_image_path"])
        if not img_path.is_file():
            raise HTTPException(status_code=404, detail="QA PNG missing on disk")
        return FileResponse(img_path, media_type="image/png")

    @app.get("/api/mcp/config")
    def api_mcp_config(http_port: int = 8765) -> dict[str, Any]:
        return generate_mcp_client_configs(compiled_path, http_port=http_port)

    @app.get("/api/profiles")
    def api_list_profiles() -> list[dict[str, Any]]:
        profiles: list[dict[str, Any]] = []
        for pfile in list_builtin_profiles(prof_path):
            raw = pfile.read_text(encoding="utf-8")
            parsed = load_profile(pfile)
            profiles.append(
                {
                    "profile_name": parsed.profile_name,
                    "filename": pfile.name,
                    "description": parsed.description,
                    "default_units": parsed.default_units,
                    "yaml_content": raw,
                }
            )
        return profiles

    @app.post("/api/profiles")
    def api_save_profile(req: SaveProfileRequest) -> dict[str, Any]:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", req.profile_name.strip()).strip("_")
        if not slug:
            raise HTTPException(status_code=400, detail="Invalid profile name")
        try:
            data = yaml.safe_load(req.yaml_content)
            validated = DXFProfile.model_validate(data)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid profile YAML: {exc}") from exc

        target = prof_path / f"{slug}.yaml"
        target.write_text(req.yaml_content, encoding="utf-8")
        return {"saved": True, "profile_name": validated.profile_name, "path": str(target)}

    @app.post("/api/ingest/folder")
    def api_ingest_folder(req: IngestFolderRequest) -> dict[str, Any]:
        src = Path(req.source_path).expanduser()
        if not src.exists():
            raise HTTPException(status_code=400, detail=f"Path does not exist: {src}")
        profile_arg = req.profile
        prof_candidate = prof_path / f"{req.profile}.yaml"
        if prof_candidate.is_file():
            profile_arg = str(prof_candidate)
        compiled = ingest_portfolio(src, out_dir=compiled_path, default_profile=profile_arg)
        return {
            "ingested_count": len(compiled),
            "projects": [
                {"project_id": p.project_id, "name": p.name, "qa_status": p.qa_status, "warnings": len(p.qa_warnings)}
                for p in compiled
            ],
        }

    @app.post("/api/ingest/demo")
    def api_ingest_demo() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="estaite_demo_") as td:
            demo_dir = Path(td)
            init_demo_portfolio(demo_dir)
            compiled = ingest_portfolio(demo_dir, out_dir=compiled_path, default_profile="predcr_gujarat")
        return {
            "ingested_count": len(compiled),
            "projects": [
                {"project_id": p.project_id, "name": p.name, "qa_status": p.qa_status, "warnings": len(p.qa_warnings)}
                for p in compiled
            ],
        }

    @app.post("/api/ingest/upload")
    async def api_ingest_upload(
        project_name: str = Form(...),
        city: str = Form(""),
        typology: str = Form("residential_highrise"),
        dxf_profile: str = Form("predcr_gujarat"),
        north_angle_deg: str = Form(""),
        notes: str = Form(""),
        files: list[UploadFile] = File(...),
    ) -> dict[str, Any]:
        slug = re.sub(r"[^a-z0-9_]+", "_", project_name.strip().lower()).strip("_") or "uploaded_project"
        proj_dir = up_path / slug
        if proj_dir.exists():
            shutil.rmtree(proj_dir)
        proj_dir.mkdir(parents=True, exist_ok=True)
        (proj_dir / "docs").mkdir(exist_ok=True)

        saved_files: list[str] = []
        has_yaml = False
        for uf in files:
            fname = Path(uf.filename or "upload.bin").name
            ext = Path(fname).suffix.lower()
            content = await uf.read()
            if fname.lower() in ("project.yaml", "project.yml"):
                (proj_dir / "project.yaml").write_bytes(content)
                has_yaml = True
            elif ext in (".dxf", ".ifc"):
                (proj_dir / fname).write_bytes(content)
            elif ext in (".pdf", ".txt", ".md"):
                (proj_dir / "docs" / fname).write_bytes(content)
            else:
                (proj_dir / fname).write_bytes(content)
            saved_files.append(fname)

        if not has_yaml:
            meta: dict[str, Any] = {
                "project_id": slug,
                "name": project_name.strip(),
                "city": city.strip() or None,
                "typology": typology.strip() or None,
                "dxf_profile": dxf_profile.strip() or "predcr_gujarat",
                "notes": notes.strip() or None,
            }
            if north_angle_deg.strip():
                try:
                    meta["north_angle_deg"] = float(north_angle_deg.strip())
                except ValueError:
                    pass
            (proj_dir / "project.yaml").write_text(
                yaml.safe_dump({k: v for k, v in meta.items() if v is not None}, sort_keys=False),
                encoding="utf-8",
            )

        prof_candidate = prof_path / f"{dxf_profile}.yaml"
        profile_arg = str(prof_candidate) if prof_candidate.is_file() else dxf_profile
        compiled = compile_project(proj_dir, out_dir=compiled_path, default_profile=profile_arg)
        return {
            "project_id": compiled.project_id,
            "name": compiled.name,
            "qa_status": compiled.qa_status,
            "warnings": len(compiled.qa_warnings),
            "files": saved_files,
        }

    @app.get("/api/report/export")
    def api_export_report() -> FileResponse:
        report_file = compiled_path / "report.html"
        generate_static_html_report(compiled_path, report_file)
        return FileResponse(report_file, media_type="text/html", filename="estaite_portfolio_report.html")

    return app
