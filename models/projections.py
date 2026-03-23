from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlmodel import Field, SQLModel, Column, JSON


class Projection(SQLModel, table=True):
    """One player projection row from one source for one scoring period."""

    __tablename__ = "projections"

    id: Optional[int] = Field(default=None, primary_key=True)
    source: str = Field(index=True)          # ProjectionSource value
    sport: str = Field(index=True)           # Sport value
    position: str = Field(index=True)        # QB / RB / Hitter / Skater / etc.
    player_name: str = Field(index=True)
    team: str = Field(default="")
    week_or_period: str = Field(default="current")  # "week_1", "2025-04-15", "season"
    stats: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---- Pydantic input schemas (for validation before DB insert) ----

class ProjectionBase:
    """Mixin that validates a stats dict shape before DB insert."""
    player_name: str
    team: str
    position: str
    stats: dict[str, Any]

    @classmethod
    def _require(cls, stats: dict, *keys: str) -> None:
        missing = [k for k in keys if k not in stats]
        if missing:
            raise ValueError(f"Missing stat keys: {missing}")


# ---- Stat dict shape references (used by parsers + exporters) ----

NFL_QB_STATS = ["pass_att", "pass_cmp", "pass_yds", "pass_tds", "ints",
                "rush_att", "rush_yds", "rush_tds", "fpts"]
NFL_RB_STATS = ["rush_att", "rush_yds", "rush_tds", "rec", "rec_yds", "rec_tds",
                "fumbles", "fpts"]
NFL_WR_TE_STATS = ["rec_tgt", "rec", "rec_yds", "rec_tds", "rush_att", "rush_yds",
                   "rush_tds", "fumbles", "fpts"]
NFL_K_STATS = ["fg", "fga", "xpt", "fpts"]
NFL_DST_STATS = ["sack", "int", "fr", "td", "pa", "yda", "fpts"]

MLB_HITTER_STATS = ["ab", "r", "h", "hr", "rbi", "sb", "avg", "obp", "slg", "fpts"]
MLB_SP_STATS = ["ip", "w", "er", "k", "bb", "era", "whip", "fpts"]
MLB_RP_STATS = ["ip", "sv", "er", "k", "bb", "era", "whip", "fpts"]

NHL_SKATER_STATS = ["g", "a", "pts", "pim", "sog", "bks", "fpts"]
NHL_GOALIE_STATS = ["gs", "w", "gaa", "sv_pct", "so", "fpts"]

# Map position string → expected stat keys
POSITION_STAT_KEYS: dict[str, list[str]] = {
    "QB": NFL_QB_STATS,
    "RB": NFL_RB_STATS,
    "WR": NFL_WR_TE_STATS,
    "TE": NFL_WR_TE_STATS,
    "K": NFL_K_STATS,
    "DST": NFL_DST_STATS,
    "Hitter": MLB_HITTER_STATS,
    "SP": MLB_SP_STATS,
    "RP": MLB_RP_STATS,
    "Skater": NHL_SKATER_STATS,
    "Goalie": NHL_GOALIE_STATS,
}
