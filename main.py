"""
Sports Aggregator — main entrypoint.

Starts:
  1. APScheduler background thread (auto-fetches odds + projections on interval)
  2. Uvicorn serving the FastAPI app (REST API + PWA frontend)

Usage:
    python main.py                    # start server with scheduler (default)
    python main.py --no-scheduler     # start server only (no auto-fetching)

Manual one-shot commands (don't start server):
    python main.py fetch-odds
    python main.py fetch-projections
    python main.py export
"""
from __future__ import annotations

import os
import signal
import sys

import click
import uvicorn
from rich.console import Console

from config import get_settings
from storage.database import init_db

console = Console()


@click.group(invoke_without_command=True)
@click.pass_context
@click.option("--no-scheduler", is_flag=True, default=False,
              help="Start the web server without the background scheduler")
def cli(ctx, no_scheduler: bool):
    """Sports Aggregator — fantasy projections & betting odds."""
    if ctx.invoked_subcommand is None:
        # Default: start the full server
        start_server(no_scheduler=no_scheduler)


@cli.command("fetch-odds")
def cmd_fetch_odds():
    """One-shot: fetch betting odds and store in DB."""
    init_db()
    from scheduler.jobs import run_odds_job
    run_odds_job()
    console.print("[bold green]Done.[/bold green]")


@cli.command("fetch-projections")
def cmd_fetch_projections():
    """One-shot: fetch all projections and store in DB."""
    init_db()
    from scheduler.jobs import run_projections_job
    run_projections_job()
    console.print("[bold green]Done.[/bold green]")


@cli.command("export")
@click.option("--output", "-o", default=None, help="Output file path (default: exports/sports_data_*.xlsx)")
def cmd_export(output: str | None):
    """One-shot: export current DB data to an Excel file."""
    init_db()
    from export.excel_exporter import ExcelExporter
    from sqlmodel import Session
    from storage.database import get_engine
    with Session(get_engine()) as session:
        exporter = ExcelExporter(session)
        path = exporter.export(output_path=output)
    console.print(f"[bold green]✓ Exported to: {path}[/bold green]")


def start_server(no_scheduler: bool = False) -> None:
    """Start Uvicorn + optional APScheduler."""
    settings = get_settings()

    # Ensure DB tables exist
    init_db()
    console.print("[bold green]✓ Database initialized[/bold green]")

    # Ensure export directory exists
    os.makedirs(settings.export_dir, exist_ok=True)

    # Start scheduler in background
    scheduler = None
    if not no_scheduler:
        from scheduler.jobs import start_scheduler
        scheduler = start_scheduler()

    # Print startup info
    console.print(f"\n[bold]Sports Aggregator[/bold]")
    console.print(f"  Server:  http://{settings.api_host}:{settings.api_port}")
    console.print(f"  API:     http://{settings.api_host}:{settings.api_port}/api/docs")
    console.print(f"  DB:      {settings.database_url}")
    console.print(f"  Exports: {settings.export_dir}")
    enabled = ", ".join(s.upper() for s in settings.enabled_sports)
    console.print(f"  Sports:  {enabled}")
    if settings.has_odds_api:
        console.print(f"  Odds:    [green]✓ The Odds API configured[/green]")
    else:
        console.print(f"  Odds:    [yellow]⚠ THE_ODDS_API_KEY not set — odds disabled[/yellow]")

    premium = []
    if settings.has_etr:          premium.append("ETR")
    if settings.has_four_for_four: premium.append("4for4")
    if settings.has_fantasylabs:   premium.append("FantasyLabs")
    if settings.has_dobberhockey:  premium.append("DobberHockey")
    if settings.has_rotogrinders:  premium.append("RotoGrinders")
    console.print(f"  Premium: {', '.join(premium) if premium else '[dim]none configured[/dim]'}")
    console.print()

    def _shutdown(sig, frame):
        console.print("\n[yellow]Shutting down...[/yellow]")
        if scheduler and scheduler.running:
            scheduler.shutdown(wait=False)
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    # Import app here to avoid circular imports at module level
    from api.app import create_app
    app = create_app()

    uvicorn.run(
        app,
        host=settings.api_host,
        port=settings.api_port,
        log_level="warning",  # suppress verbose uvicorn logs; use rich for our logs
        access_log=False,
    )


if __name__ == "__main__":
    cli()
