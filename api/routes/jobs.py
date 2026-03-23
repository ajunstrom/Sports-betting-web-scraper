"""
Job trigger endpoints — called from the mobile PWA "Run Scraper" button.
Jobs run in the background thread pool, not blocking the HTTP response.
"""
from __future__ import annotations

import threading

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from config import get_settings
from scheduler.jobs import run_odds_job, run_projections_job, run_export_job, get_job_status

router = APIRouter()


@router.post("/jobs/run")
def trigger_job(type: str = "all"):
    """
    Manually trigger a scrape job.
    type: "odds" | "projections" | "all"
    """
    valid_types = ("odds", "projections", "all")
    if type not in valid_types:
        raise HTTPException(status_code=400, detail=f"type must be one of {valid_types}")

    def _run():
        if type in ("odds", "all"):
            run_odds_job()
        if type in ("projections", "all"):
            run_projections_job()
        run_export_job()

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()

    return {"message": f"Job '{type}' started in background", "status": "running"}


@router.get("/jobs/status")
def job_status():
    """Return the latest job run times and status."""
    return get_job_status()


@router.get("/export")
def download_export():
    """
    Return the most recent Excel export file for download.
    If none exists, trigger an export first.
    """
    import glob
    import os

    settings = get_settings()
    export_dir = settings.export_dir
    os.makedirs(export_dir, exist_ok=True)

    files = sorted(glob.glob(os.path.join(export_dir, "sports_data_*.xlsx")), reverse=True)

    if not files:
        # Generate one now (synchronously so the download is ready immediately)
        from export.excel_exporter import ExcelExporter
        from sqlmodel import Session
        from storage.database import get_engine
        with Session(get_engine()) as session:
            exporter = ExcelExporter(session)
            path = exporter.export()
        files = [path]

    return FileResponse(
        path=files[0],
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=os.path.basename(files[0]),
    )
