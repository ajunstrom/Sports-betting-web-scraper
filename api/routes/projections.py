from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from api.dependencies import get_db
from storage.crud import get_projections

router = APIRouter()


@router.get("/projections")
def list_projections(
    sport: Optional[str] = Query(None, description="nfl | mlb | nhl"),
    source: Optional[str] = Query(None, description="e.g. fantasypros, rotowire, etr"),
    position: Optional[str] = Query(None, description="QB | RB | Hitter | Skater | etc."),
    limit: int = Query(500, le=2000),
    session: Session = Depends(get_db),
):
    """
    Return fantasy projections from the database.
    Filterable by sport, source, and position.
    """
    rows = get_projections(session, sport=sport, source=source, position=position, limit=limit)
    return [
        {
            "id": r.id,
            "source": r.source,
            "sport": r.sport,
            "position": r.position,
            "player_name": r.player_name,
            "team": r.team,
            "week_or_period": r.week_or_period,
            "stats": r.stats,
            "fetched_at": r.fetched_at.isoformat() if r.fetched_at else None,
        }
        for r in rows
    ]


@router.get("/projections/sources")
def list_sources(session: Session = Depends(get_db)):
    """List all projection sources currently in the database."""
    from sqlmodel import select
    from models.projections import Projection
    stmt = select(Projection.source, Projection.sport).distinct()
    results = session.exec(stmt).all()
    return [{"source": r[0], "sport": r[1]} for r in results]
