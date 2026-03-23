from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from api.dependencies import get_db
from storage.crud import get_games, get_odds_lines, get_player_props

router = APIRouter()


@router.get("/games")
def list_games(
    sport: Optional[str] = Query(None, description="nfl | mlb | nhl"),
    session: Session = Depends(get_db),
):
    """List upcoming games."""
    games = get_games(session, sport=sport)
    return [
        {
            "id": g.id,
            "sport": g.sport,
            "home_team": g.home_team,
            "away_team": g.away_team,
            "commence_time": g.commence_time.isoformat(),
        }
        for g in games
    ]


@router.get("/odds")
def list_odds(
    sport: Optional[str] = Query(None, description="nfl | mlb | nhl"),
    market: Optional[str] = Query(None, description="h2h | spreads | totals"),
    bookmaker: Optional[str] = Query(None, description="e.g. draftkings, fanduel"),
    session: Session = Depends(get_db),
):
    """
    Return odds lines.
    Optionally filter by sport, market type, and/or bookmaker.
    """
    lines = get_odds_lines(session, sport=sport, market_type=market, bookmaker=bookmaker)
    return [
        {
            "id": line.id,
            "game_id": line.game_id,
            "bookmaker": line.bookmaker,
            "market_type": line.market_type,
            "label": line.label,
            "price": line.price,
            "point": line.point,
        }
        for line in lines
    ]


@router.get("/odds/props")
def list_props(
    player: Optional[str] = Query(None, description="Player name substring"),
    prop_type: Optional[str] = Query(None, description="e.g. player_pass_yds"),
    session: Session = Depends(get_db),
):
    """Return player props, optionally filtered by player name or prop type."""
    props = get_player_props(session, player_name=player, prop_type=prop_type)
    return [
        {
            "id": p.id,
            "game_id": p.game_id,
            "bookmaker": p.bookmaker,
            "player_name": p.player_name,
            "prop_type": p.prop_type,
            "label": p.label,
            "price": p.price,
            "point": p.point,
        }
        for p in props
    ]


@router.get("/odds/bookmakers")
def list_bookmakers(session: Session = Depends(get_db)):
    """List all bookmakers with data in the database."""
    from sqlmodel import select
    from models.odds import OddsLine
    stmt = select(OddsLine.bookmaker).distinct()
    results = session.exec(stmt).all()
    return sorted(results)
