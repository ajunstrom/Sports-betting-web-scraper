"""
APScheduler job definitions.
Jobs run in a background thread alongside the FastAPI server.
"""
from __future__ import annotations

import traceback
from datetime import datetime, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from rich.console import Console

from config import get_settings
from storage.database import get_engine, init_db
from sqlmodel import Session

console = Console()

# Track last run times for health endpoint
_last_odds_run: datetime | None = None
_last_projections_run: datetime | None = None
_last_export_run: datetime | None = None
_job_status: dict[str, str] = {}  # "odds" -> "ok" | "error: ..."


def run_odds_job() -> None:
    """Fetch odds from The Odds API and store in DB."""
    global _last_odds_run, _job_status
    settings = get_settings()

    if not settings.has_odds_api:
        console.print("[yellow]Odds job skipped — THE_ODDS_API_KEY not configured[/yellow]")
        return

    console.print("[bold cyan]▶ Running odds fetch job...[/bold cyan]")
    try:
        from scrapers.odds.the_odds_api import OddsAPIClient
        from storage.crud import upsert_game, upsert_odds_line

        client = OddsAPIClient(settings.the_odds_api_key)
        with Session(get_engine()) as session:
            for sport_name in settings.enabled_sports:
                from models.enums import Sport
                sport = Sport(sport_name)
                console.print(f"  Fetching odds: {sport.value.upper()}")
                results = client.fetch_odds(sport)
                for item in results:
                    upsert_game(session, item["game"])
                    for line in item["lines"]:
                        upsert_odds_line(session, line)
                console.print(f"  [green]✓ {sport.value.upper()} odds: {len(results)} games[/green]")

        _last_odds_run = datetime.now(timezone.utc)
        _job_status["odds"] = "ok"
        console.print("[bold green]✓ Odds job complete[/bold green]")
    except Exception as e:
        _job_status["odds"] = f"error: {e}"
        console.print(f"[bold red]✗ Odds job failed: {e}[/bold red]")
        console.print(traceback.format_exc())


def run_projections_job() -> None:
    """Fetch fantasy projections from all configured sources and store in DB."""
    global _last_projections_run, _job_status
    settings = get_settings()
    console.print("[bold cyan]▶ Running projections fetch job...[/bold cyan]")

    all_rows = []
    errors = []

    try:
        # ---- Free sources ----
        _run_source("FantasyPros", _fetch_fantasypros, all_rows, errors, settings)
        _run_source("Rotowire", _fetch_rotowire, all_rows, errors, settings)

        # ---- Premium sources ----
        if settings.has_etr:
            _run_source("Establish the Run", _fetch_etr, all_rows, errors, settings)
        if settings.has_four_for_four:
            _run_source("4for4", _fetch_four_for_four, all_rows, errors, settings)
        if settings.has_fantasylabs:
            _run_source("FantasyLabs", _fetch_fantasylabs, all_rows, errors, settings)
        if settings.has_dobberhockey:
            _run_source("DobberHockey", _fetch_dobberhockey, all_rows, errors, settings)
        if settings.has_rotogrinders:
            _run_source("RotoGrinders", _fetch_rotogrinders, all_rows, errors, settings)

        # ---- Store all rows ----
        if all_rows:
            from storage.crud import upsert_projection
            with Session(get_engine()) as session:
                for row in all_rows:
                    upsert_projection(session, row)
            console.print(f"[bold green]✓ Stored {len(all_rows)} projection rows[/bold green]")

        _last_projections_run = datetime.now(timezone.utc)
        _job_status["projections"] = "ok" if not errors else f"partial ({len(errors)} errors)"

    except Exception as e:
        _job_status["projections"] = f"error: {e}"
        console.print(f"[bold red]✗ Projections job failed: {e}[/bold red]")
        console.print(traceback.format_exc())


def run_export_job() -> None:
    """Export current DB data to Excel."""
    global _last_export_run, _job_status
    try:
        from export.excel_exporter import ExcelExporter
        with Session(get_engine()) as session:
            exporter = ExcelExporter(session)
            path = exporter.export()
        _last_export_run = datetime.now(timezone.utc)
        _job_status["export"] = "ok"
        console.print(f"[green]✓ Excel exported: {path}[/green]")
    except Exception as e:
        _job_status["export"] = f"error: {e}"
        console.print(f"[red]✗ Export failed: {e}[/red]")


# ---- Source-specific fetchers ----

def _run_source(name: str, fn, all_rows: list, errors: list, settings) -> None:
    try:
        rows = fn(settings)
        all_rows.extend(rows)
        console.print(f"  [green]✓ {name}: {len(rows)} rows[/green]")
    except Exception as e:
        errors.append((name, str(e)))
        console.print(f"  [red]✗ {name} failed: {e}[/red]")


def _fetch_fantasypros(settings) -> list:
    from scrapers.fantasy.fantasypros import FantasyProsScraper
    rows = []
    with FantasyProsScraper() as scraper:
        if "nfl" in settings.enabled_sports:
            for pos in ("QB", "RB", "WR", "TE", "K", "DST"):
                rows.extend(scraper.fetch_nfl(pos))
        if "mlb" in settings.enabled_sports:
            rows.extend(scraper.fetch_mlb_hitters())
            rows.extend(scraper.fetch_mlb_pitchers("SP"))
            rows.extend(scraper.fetch_mlb_pitchers("RP"))
        if "nhl" in settings.enabled_sports:
            rows.extend(scraper.fetch_nhl())
    return rows


def _fetch_rotowire(settings) -> list:
    from scrapers.fantasy.rotowire import RotowireScraper
    rows = []
    with RotowireScraper() as scraper:
        if "nfl" in settings.enabled_sports:
            rows.extend(scraper.fetch_nfl())
        if "mlb" in settings.enabled_sports:
            rows.extend(scraper.fetch_mlb_hitters())
            rows.extend(scraper.fetch_mlb_pitchers())
        if "nhl" in settings.enabled_sports:
            rows.extend(scraper.fetch_nhl())
    return rows


def _fetch_etr(settings) -> list:
    from scrapers.fantasy.establish_the_run import EstablishTheRunScraper
    rows = []
    with EstablishTheRunScraper(settings.etr_username, settings.etr_password) as scraper:
        for pos in ("QB", "RB", "WR", "TE", "DST"):
            rows.extend(scraper.fetch_nfl(pos))
    return rows


def _fetch_four_for_four(settings) -> list:
    from scrapers.fantasy.four_for_four import FourForFourScraper
    with FourForFourScraper(settings.four_for_four_username, settings.four_for_four_password) as scraper:
        return scraper.fetch_nfl()


def _fetch_fantasylabs(settings) -> list:
    from scrapers.fantasy.fantasylabs import FantasyLabsScraper
    rows = []
    scraper = FantasyLabsScraper(settings.fantasylabs_username, settings.fantasylabs_password)
    try:
        scraper.authenticate()
        if "nfl" in settings.enabled_sports:
            rows.extend(scraper.fetch_nfl())
        if "mlb" in settings.enabled_sports:
            rows.extend(scraper.fetch_mlb())
        if "nhl" in settings.enabled_sports:
            rows.extend(scraper.fetch_nhl())
    finally:
        scraper.close()
    return rows


def _fetch_dobberhockey(settings) -> list:
    from scrapers.fantasy.dobber_hockey import DobberHockeyScraper
    rows = []
    with DobberHockeyScraper(settings.dobberhockey_username, settings.dobberhockey_password) as scraper:
        rows.extend(scraper.fetch_skaters())
        rows.extend(scraper.fetch_goalies())
    return rows


def _fetch_rotogrinders(settings) -> list:
    from scrapers.fantasy.rotogrinders import RotoGrindersScraper
    rows = []
    scraper = RotoGrindersScraper(settings.rotogrinders_username, settings.rotogrinders_password)
    try:
        scraper.authenticate()
        if "nfl" in settings.enabled_sports:
            rows.extend(scraper.fetch_nfl())
        if "mlb" in settings.enabled_sports:
            rows.extend(scraper.fetch_mlb())
        if "nhl" in settings.enabled_sports:
            rows.extend(scraper.fetch_nhl())
    finally:
        scraper.close()
    return rows


# ---- Scheduler setup ----

_scheduler: BackgroundScheduler | None = None


def start_scheduler() -> BackgroundScheduler:
    """Initialize and start the APScheduler background scheduler."""
    global _scheduler
    if _scheduler and _scheduler.running:
        return _scheduler

    settings = get_settings()
    init_db()

    _scheduler = BackgroundScheduler(timezone="UTC")

    # Odds: every N minutes
    _scheduler.add_job(
        run_odds_job,
        "interval",
        minutes=settings.odds_refresh_interval,
        id="odds_refresh",
        name="Fetch odds",
        next_run_time=datetime.now(timezone.utc),  # run immediately on start
    )

    # Projections: every N minutes
    _scheduler.add_job(
        run_projections_job,
        "interval",
        minutes=settings.projections_refresh_interval,
        id="projections_refresh",
        name="Fetch projections",
        next_run_time=datetime.now(timezone.utc),  # run immediately on start
    )

    # Export: after every odds refresh (same interval, offset by 5 min)
    _scheduler.add_job(
        run_export_job,
        "interval",
        minutes=settings.odds_refresh_interval,
        id="export_excel",
        name="Export Excel",
    )

    _scheduler.start()
    console.print(
        f"[bold green]Scheduler started — "
        f"odds every {settings.odds_refresh_interval}m, "
        f"projections every {settings.projections_refresh_interval}m[/bold green]"
    )
    return _scheduler


def get_job_status() -> dict:
    """Return status dict for health/status API endpoint."""
    return {
        "last_odds_run": _last_odds_run.isoformat() if _last_odds_run else None,
        "last_projections_run": _last_projections_run.isoformat() if _last_projections_run else None,
        "last_export_run": _last_export_run.isoformat() if _last_export_run else None,
        "statuses": _job_status,
    }
