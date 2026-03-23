"""
Tests for storage/crud.py — uses in-memory SQLite via conftest session fixture.
"""
from datetime import datetime, timezone

import pytest

from models.enums import ProjectionSource, Sport
from storage.crud import (
    get_games, get_odds_lines, get_projections,
    upsert_game, upsert_odds_line, upsert_projection,
)


class TestProjectionCRUD:
    def test_insert_and_retrieve(self, session):
        data = {
            "source": ProjectionSource.FANTASYPROS.value,
            "sport": Sport.NFL.value,
            "position": "QB",
            "player_name": "Patrick Mahomes",
            "team": "KC",
            "week_or_period": "current",
            "stats": {"pass_yds": 280.5, "pass_tds": 2.1, "fpts": 22.0},
        }
        upsert_projection(session, data)
        rows = get_projections(session, sport="nfl")
        assert any(r.player_name == "Patrick Mahomes" for r in rows)

    def test_upsert_updates_existing(self, session):
        base = {
            "source": ProjectionSource.ROTOWIRE.value,
            "sport": Sport.NFL.value,
            "position": "RB",
            "player_name": "Derrick Henry",
            "team": "TEN",
            "week_or_period": "current",
            "stats": {"rush_yds": 75.0, "fpts": 12.0},
        }
        upsert_projection(session, base)

        updated = {**base, "stats": {"rush_yds": 95.0, "fpts": 15.0}}
        upsert_projection(session, updated)

        rows = get_projections(session, sport="nfl", source=ProjectionSource.ROTOWIRE.value)
        henry_rows = [r for r in rows if r.player_name == "Derrick Henry"]
        assert len(henry_rows) == 1
        assert henry_rows[0].stats["rush_yds"] == pytest.approx(95.0)

    def test_filter_by_position(self, session):
        for name, pos, fpts in [("A", "QB", 25), ("B", "RB", 15), ("C", "WR", 12)]:
            upsert_projection(session, {
                "source": "fantasypros", "sport": "nfl",
                "position": pos, "player_name": name, "team": "X",
                "week_or_period": "current",
                "stats": {"fpts": fpts},
            })
        qbs = get_projections(session, sport="nfl", position="QB")
        assert all(r.position == "QB" for r in qbs)


class TestOddsCRUD:
    def _insert_game(self, session, game_id="g001", sport="nfl"):
        upsert_game(session, {
            "id": game_id,
            "sport": sport,
            "sport_key": "americanfootball_nfl",
            "home_team": "KC",
            "away_team": "BAL",
            "commence_time": datetime(2025, 9, 7, 20, 0, tzinfo=timezone.utc),
        })

    def test_insert_and_retrieve_game(self, session):
        self._insert_game(session, "game_test_1")
        games = get_games(session, sport="nfl")
        assert any(g.id == "game_test_1" for g in games)

    def test_insert_odds_line(self, session):
        self._insert_game(session, "game_odds_1")
        upsert_odds_line(session, {
            "game_id": "game_odds_1",
            "bookmaker": "draftkings",
            "market_type": "h2h",
            "label": "KC",
            "price": -150,
            "point": None,
        })
        lines = get_odds_lines(session, sport="nfl")
        assert any(l.bookmaker == "draftkings" and l.label == "KC" for l in lines)

    def test_upsert_odds_updates_price(self, session):
        self._insert_game(session, "game_odds_2")
        base = {
            "game_id": "game_odds_2",
            "bookmaker": "fanduel",
            "market_type": "spreads",
            "label": "BAL",
            "price": -110,
            "point": -3.5,
        }
        upsert_odds_line(session, base)
        upsert_odds_line(session, {**base, "price": -115})

        lines = get_odds_lines(session)
        fanduel_bal = [l for l in lines if l.bookmaker == "fanduel" and l.label == "BAL"]
        assert len(fanduel_bal) == 1
        assert fanduel_bal[0].price == -115
