from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlmodel import Session, select

from models.projections import Projection
from models.odds import Game, OddsLine, PlayerProp


# ---- Projections ----

def upsert_projection(session: Session, data: dict[str, Any]) -> Projection:
    """Insert or update a projection row (matched on source + sport + player_name + week_or_period)."""
    statement = select(Projection).where(
        Projection.source == data["source"],
        Projection.sport == data["sport"],
        Projection.player_name == data["player_name"],
        Projection.week_or_period == data.get("week_or_period", "current"),
    )
    existing = session.exec(statement).first()

    if existing:
        for key, value in data.items():
            setattr(existing, key, value)
        existing.fetched_at = datetime.now(timezone.utc)
        session.add(existing)
    else:
        proj = Projection(**data)
        session.add(proj)

    session.commit()
    return existing or proj


def get_projections(
    session: Session,
    sport: Optional[str] = None,
    source: Optional[str] = None,
    position: Optional[str] = None,
    limit: int = 500,
) -> list[Projection]:
    stmt = select(Projection)
    if sport:
        stmt = stmt.where(Projection.sport == sport)
    if source:
        stmt = stmt.where(Projection.source == source)
    if position:
        stmt = stmt.where(Projection.position == position)
    stmt = stmt.order_by(Projection.player_name).limit(limit)
    return list(session.exec(stmt).all())


# ---- Games ----

def upsert_game(session: Session, data: dict[str, Any]) -> Game:
    existing = session.get(Game, data["id"])
    if existing:
        for key, value in data.items():
            setattr(existing, key, value)
        existing.fetched_at = datetime.now(timezone.utc)
        session.add(existing)
    else:
        game = Game(**data)
        session.add(game)
    session.commit()
    return existing or Game(**data)


def get_games(
    session: Session,
    sport: Optional[str] = None,
) -> list[Game]:
    stmt = select(Game)
    if sport:
        stmt = stmt.where(Game.sport == sport)
    stmt = stmt.order_by(Game.commence_time)
    return list(session.exec(stmt).all())


# ---- Odds Lines ----

def upsert_odds_line(session: Session, data: dict[str, Any]) -> OddsLine:
    stmt = select(OddsLine).where(
        OddsLine.game_id == data["game_id"],
        OddsLine.bookmaker == data["bookmaker"],
        OddsLine.market_type == data["market_type"],
        OddsLine.label == data["label"],
    )
    existing = session.exec(stmt).first()
    if existing:
        for key, value in data.items():
            setattr(existing, key, value)
        existing.fetched_at = datetime.now(timezone.utc)
        session.add(existing)
    else:
        line = OddsLine(**data)
        session.add(line)
    session.commit()
    return existing or OddsLine(**data)


def get_odds_lines(
    session: Session,
    sport: Optional[str] = None,
    market_type: Optional[str] = None,
    bookmaker: Optional[str] = None,
) -> list[OddsLine]:
    stmt = (
        select(OddsLine, Game)
        .join(Game, OddsLine.game_id == Game.id)
    )
    if sport:
        stmt = stmt.where(Game.sport == sport)
    if market_type:
        stmt = stmt.where(OddsLine.market_type == market_type)
    if bookmaker:
        stmt = stmt.where(OddsLine.bookmaker == bookmaker)
    rows = session.exec(stmt).all()
    return [row[0] for row in rows]


# ---- Player Props ----

def upsert_player_prop(session: Session, data: dict[str, Any]) -> PlayerProp:
    stmt = select(PlayerProp).where(
        PlayerProp.game_id == data["game_id"],
        PlayerProp.bookmaker == data["bookmaker"],
        PlayerProp.player_name == data["player_name"],
        PlayerProp.prop_type == data["prop_type"],
        PlayerProp.label == data["label"],
    )
    existing = session.exec(stmt).first()
    if existing:
        for key, value in data.items():
            setattr(existing, key, value)
        existing.fetched_at = datetime.now(timezone.utc)
        session.add(existing)
    else:
        prop = PlayerProp(**data)
        session.add(prop)
    session.commit()
    return existing or PlayerProp(**data)


def get_player_props(
    session: Session,
    game_id: Optional[str] = None,
    player_name: Optional[str] = None,
    prop_type: Optional[str] = None,
) -> list[PlayerProp]:
    stmt = select(PlayerProp)
    if game_id:
        stmt = stmt.where(PlayerProp.game_id == game_id)
    if player_name:
        stmt = stmt.where(PlayerProp.player_name == player_name)
    if prop_type:
        stmt = stmt.where(PlayerProp.prop_type == prop_type)
    return list(session.exec(stmt).all())
