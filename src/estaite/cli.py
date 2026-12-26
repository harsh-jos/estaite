"""Typer CLI entrypoint for estaite."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Optional

import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from estaite.compiler import ingest_portfolio, init_demo_portfolio
from estaite.mcp_server.server import run_mcp_server
from estaite.renderers.html_report import generate_static_html_report
from estaite.store.queries import PortfolioQueryEngine
from estaite.web.app import create_app

app = typer.Typer(
    name="estaite",
    help="Local-first Portfolio Spatial Compiler, Home UI & MCP Server for architectural CAD/BIM archives.",
    no_args_is_help=True,
)
console = Console()


@app.command("init-demo")
def cmd_init_demo(
    target: Path = typer.Argument(Path("./demo_portfolio"), help="Directory to populate with the demo portfolio."),
) -> None:
    """Bootstrap the built-in 5-project demo corpus (3 PreDCR residential DXFs + 2 real ArchiCAD IFC4 models)."""
    created = init_demo_portfolio(target)
    console.print(f"[bold green]Initialized demo portfolio[/bold green] at [cyan]{target.resolve()}[/cyan]:")
    for p in created:
        console.print(f"  • {p.name}")
    console.print(f"\nNext step: [bold]estaite ingest {target} --out ./compiled[/bold]")


@app.command("ingest")
def cmd_ingest(
    source: Path = typer.Argument(..., help="Portfolio folder or single project directory (.dxf / .ifc)."),
    out: Path = typer.Option(Path("./compiled"), "--out", "-o", help="Output directory for compiled IR, PNGs & SQLite."),
    profile: str = typer.Option("predcr_gujarat", "--profile", "-p", help="Default DXF layer profile name or YAML path."),
) -> None:
    """Compile one project or an entire portfolio directory into canonical JSON, QA PNGs, and portfolio.sqlite."""
    compiled = ingest_portfolio(source, out_dir=out, default_profile=profile)

    table = Table(title=f"Compiled Portfolio -> {out.resolve()}")
    table.add_column("Project ID", style="cyan")
    table.add_column("Name")
    table.add_column("Floors", justify="right")
    table.add_column("Units", justify="right")
    table.add_column("QA Status")
    table.add_column("Warnings", justify="right")

    for p in compiled:
        floors = sum(len(b.floorplates) for b in p.buildings)
        units = sum(len(fp.units) for b in p.buildings for fp in b.floorplates)
        color = {"PASS": "green", "WARN": "yellow", "FAIL": "red"}.get(p.qa_status, "white")
        table.add_row(
            p.project_id,
            p.name,
            str(floors),
            str(units),
            f"[{color}]{p.qa_status}[/{color}]",
            str(len(p.qa_warnings)),
        )
    console.print(table)


@app.command("qa")
def cmd_qa(
    compiled: Path = typer.Argument(Path("./compiled"), help="Path to compiled portfolio directory."),
    project: Optional[str] = typer.Option(None, "--project", help="Filter QA report to a single project_id."),
) -> None:
    """Print deterministic QA audit report (warnings, RERA deltas, and QA PNG paths)."""
    engine = PortfolioQueryEngine(compiled)
    audit = engine.get_qa_audit(project_id=project)
    if not audit:
        console.print("[yellow]No compiled projects found.[/yellow]")
        raise typer.Exit(code=1)

    for item in audit:
        color = {"PASS": "green", "WARN": "yellow", "FAIL": "red"}.get(item["qa_status"], "white")
        console.print(f"\n[bold]{item['name']}[/bold] ([cyan]{item['project_id']}[/cyan]) — [{color}]{item['qa_status']}[/{color}]")
        for fp in item["floorplates"]:
            console.print(f"  Floor: {fp['level_label']} | Eff: {fp['floor_efficiency_pct']}% | PNG: {fp['qa_image_path']}")
        if item["rera_deltas"]:
            for r in item["rera_deltas"]:
                console.print(
                    f"  RERA: {r['label']} -> computed {r['unit_carpet_sqm']} m² vs declared "
                    f"{r['declared_rera_carpet_sqm']} m² ({r['rera_delta_pct']:+.2f}%)"
                )
        if not item["warnings"]:
            console.print("  [green]✓ Zero QA warnings[/green]")
        else:
            for w in item["warnings"]:
                wcol = "red" if w["severity"] == "FAIL" else "yellow"
                console.print(f"  [{wcol}][{w['severity']}] {w['code']}[/{wcol}]: {w['message']}")


@app.command("query")
def cmd_query(
    compiled: Path = typer.Argument(Path("./compiled"), help="Path to compiled portfolio directory."),
    bhk: Optional[int] = typer.Option(None, "--bhk", help="Filter by BHK count."),
    min_sqft: Optional[float] = typer.Option(None, "--min-sqft", help="Minimum carpet area (sq ft)."),
    max_sqft: Optional[float] = typer.Option(None, "--max-sqft", help="Maximum carpet area (sq ft)."),
    max_loading: Optional[float] = typer.Option(None, "--max-loading", help="Maximum loading %."),
    entry: Optional[str] = typer.Option(None, "--entry", help="Comma-separated entry directions (e.g. N,E,NE)."),
    corner: bool = typer.Option(False, "--corner", help="Only corner units."),
    no_west_beds: bool = typer.Option(False, "--no-west-beds", help="Exclude units with West-facing bedrooms."),
    sort_by: Literal["loading_pct", "carpet_sqft", "floor_efficiency_pct"] = typer.Option(
        "loading_pct", "--sort-by", help="Ranking metric."
    ),
    limit: int = typer.Option(20, "--limit", help="Max results."),
) -> None:
    """Query and rank units across the compiled portfolio from the command line."""
    engine = PortfolioQueryEngine(compiled)
    entry_list = [e.strip() for e in entry.split(",") if e.strip()] if entry else None
    rows = engine.search_units(
        bhk=bhk,
        min_carpet_sqft=min_sqft,
        max_carpet_sqft=max_sqft,
        max_loading_pct=max_loading,
        entry_facing=entry_list,
        corner_only=corner,
        exclude_west_bedrooms=no_west_beds,
        sort_by=sort_by,
        limit=limit,
    )

    table = Table(title=f"Matching Units ({len(rows)})")
    table.add_column("Project", style="cyan")
    table.add_column("Unit")
    table.add_column("BHK", justify="right")
    table.add_column("Carpet (sf)", justify="right")
    table.add_column("Loading %", justify="right")
    table.add_column("Eff %", justify="right")
    table.add_column("Entry")
    table.add_column("Corner")
    table.add_column("QA")

    for r in rows:
        table.add_row(
            r["project_name"],
            r["label"],
            str(r["bhk"] or "—"),
            f"{r['unit_carpet_sqft']:.0f}",
            f"{r['loading_pct']:.1f}%" if r["loading_pct"] is not None else "—",
            f"{r['floor_efficiency_pct']:.1f}%" if r["floor_efficiency_pct"] is not None else "—",
            r["entry_facing"],
            "Yes" if r["is_corner_unit"] else "No",
            r["qa_status"],
        )
    console.print(table)


@app.command("report")
def cmd_report(
    compiled: Path = typer.Argument(Path("./compiled"), help="Path to compiled portfolio directory."),
    out: Path = typer.Option(Path("./compiled/report.html"), "--out", "-o", help="Output path for standalone report.html."),
) -> None:
    """Generate a self-contained static HTML visual comparison dashboard."""
    out_file = generate_static_html_report(compiled, out)
    console.print(f"[bold green]Generated static portfolio report:[/bold green] [cyan]{out_file.resolve()}[/cyan]")


@app.command("serve")
def cmd_serve(
    compiled: Path = typer.Argument(Path("./compiled"), help="Path to compiled portfolio directory."),
    transport: Literal["stdio", "streamable-http"] = typer.Option(
        "stdio", "--transport", "-t", help="MCP transport: stdio (default) or streamable-http."
    ),
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host for streamable-http."),
    port: int = typer.Option(8765, "--port", help="Bind port for streamable-http."),
) -> None:
    """Start the estaite MCP Server exposing 7 portfolio spatial intelligence tools."""
    run_mcp_server(compiled_dir=compiled, transport=transport, host=host, port=port)


@app.command("ui")
def cmd_ui(
    compiled: Path = typer.Argument(Path("./compiled"), help="Path to compiled portfolio directory."),
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host for the Platform Home UI."),
    port: int = typer.Option(8080, "--port", help="Bind port for the Platform Home UI."),
    profiles_dir: Optional[Path] = typer.Option(None, "--profiles-dir", help="Custom directory for YAML DXF profiles."),
) -> None:
    """Launch the local estaite Platform Home UI (setup, MCP config, ingestion, explorer, visual compare, QA)."""
    web_app = create_app(compiled_dir=compiled, profiles_dir=profiles_dir)
    console.print(
        f"[bold green]estaite Platform Home UI[/bold green] running at [cyan]http://{host}:{port}[/cyan]\n"
        f"Portfolio DB: [dim]{compiled.resolve() / 'portfolio.sqlite'}[/dim]"
    )
    uvicorn.run(web_app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    app()
