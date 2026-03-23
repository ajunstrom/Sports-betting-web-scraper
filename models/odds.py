from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


class Game(SQLModel, table=True):
    """Deduplicated game registry — one row per game from The Odds API."""

    __tablename__ = "games"

    id: str = Field(primary_key=True)   # The Odds API event id
    sport: str = Field(index=True)
    sport_key: str = Field(default="")  # e.g. "americanfootball_nfl"
    home_team: str
    away_team: str
    commence_time: datetime
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class OddsLine(SQLModel, table=True):
    """One game line — a single bookmaker's price for one market/label."""

    __tablename__ = "odds_lines"

    id: Optional[int] = Field(default=None, primary_key=True)
    game_id: str = Field(foreign_key="games.id", index=True)
    bookmaker: str = Field(index=True)    # e.g. "draftkings"
    market_type: str                      # MarketType value
    label: str                            # team name, "Over", "Under"
    price: int                            # American odds (e.g. -110)
    point: Optional[float] = None         # spread or total; NULL for h2h
    last_update: Optional[datetime] = None
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PlayerProp(SQLModel, table=True):
    """One player prop line — a bookmaker's price for a specific player stat."""

    __tablename__ = "player_props"

    id: Optional[int] = Field(default=None, primary_key=True)
    game_id: str = Field(foreign_key="games.id", index=True)
    bookmaker: str = Field(index=True)
    player_name: str = Field(index=True)
    prop_type: str    # e.g. "player_pass_yds", "player_hr", "player_points"
    label: str        # "Over" / "Under"
    price: int        # American odds
    point: Optional[float] = None   # the line (e.g. 249.5 passing yards)
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
