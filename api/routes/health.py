from fastapi import APIRouter
from scheduler.jobs import get_job_status

router = APIRouter()


@router.get("/health")
def health():
    """Service health and last-run status for the mobile dashboard."""
    status = get_job_status()
    return {
        "status": "ok",
        "last_odds_run": status["last_odds_run"],
        "last_projections_run": status["last_projections_run"],
        "last_export_run": status["last_export_run"],
        "job_statuses": status["statuses"],
    }
