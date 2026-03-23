"""
Unit tests for scrapers using static fixture HTML / JSON.
No network requests — all tests run offline.
"""
import json
import os
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> str:
    path = FIXTURES / name
    return path.read_text(encoding="utf-8")


def load_json_fixture(name: str) -> dict | list:
    path = FIXTURES / name
    return json.loads(path.read_text(encoding="utf-8"))


# ---- FantasyPros parser ----

class TestFantasyProsParser:
    """Tests against static fixture HTML from FantasyPros."""

    def test_nfl_qb_parsing(self):
        from bs4 import BeautifulSoup
        from scrapers.fantasy.fantasypros import FantasyProsScraper

        html = load_fixture("fantasypros_nfl_qb.html")
        soup = BeautifulSoup(html, "lxml")
        scraper = FantasyProsScraper.__new__(FantasyProsScraper)
        rows = scraper._parse_nfl_table(soup, "QB")

        assert len(rows) > 0
        first = rows[0]
        assert first["sport"] == "nfl"
        assert first["position"] == "QB"
        assert first["source"] == "fantasypros"
        assert "pass_yds" in first["stats"]
        assert "fpts" in first["stats"]
        assert first["player_name"]  # non-empty

    def test_nfl_rb_parsing(self):
        from bs4 import BeautifulSoup
        from scrapers.fantasy.fantasypros import FantasyProsScraper

        html = load_fixture("fantasypros_nfl_rb.html")
        soup = BeautifulSoup(html, "lxml")
        scraper = FantasyProsScraper.__new__(FantasyProsScraper)
        rows = scraper._parse_nfl_table(soup, "RB")

        assert len(rows) > 0
        assert rows[0]["stats"]["rush_att"] >= 0

    def test_mlb_hitter_parsing(self):
        from bs4 import BeautifulSoup
        from scrapers.fantasy.fantasypros import FantasyProsScraper

        html = load_fixture("fantasypros_mlb_hitters.html")
        soup = BeautifulSoup(html, "lxml")
        scraper = FantasyProsScraper.__new__(FantasyProsScraper)
        rows = scraper._parse_mlb_table(soup, "Hitter")

        assert len(rows) > 0
        assert rows[0]["sport"] == "mlb"
        assert "hr" in rows[0]["stats"]


# ---- The Odds API parser ----

class TestOddsAPIParser:
    """Tests against static fixture JSON from The Odds API."""

    def test_parse_game_odds(self):
        from models.enums import Sport
        from scrapers.odds.the_odds_api import OddsAPIClient

        data = load_json_fixture("odds_api_nfl.json")
        client = OddsAPIClient.__new__(OddsAPIClient)
        client.client = None  # not needed for parsing

        results = client._parse_odds_response(data, Sport.NFL)
        assert len(results) > 0

        first = results[0]
        assert "game" in first
        assert "lines" in first
        game = first["game"]
        assert game["sport"] == "nfl"
        assert game["home_team"]
        assert game["away_team"]
        assert len(first["lines"]) > 0

        line = first["lines"][0]
        assert "bookmaker" in line
        assert "price" in line
        assert isinstance(line["price"], int)


# ---- safe_float utility ----

class TestSafeFloat:
    def test_normal(self):
        from scrapers.fantasy.fantasypros import _safe_float
        assert _safe_float("123.4") == pytest.approx(123.4)

    def test_with_spaces(self):
        from scrapers.fantasy.fantasypros import _safe_float
        assert _safe_float(" 45.0 ") == pytest.approx(45.0)

    def test_empty(self):
        from scrapers.fantasy.fantasypros import _safe_float
        assert _safe_float("") == 0.0

    def test_dash(self):
        from scrapers.fantasy.fantasypros import _safe_float
        assert _safe_float("-") == 0.0
