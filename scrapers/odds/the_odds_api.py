"""
The Odds API v4 client.
Aggregates lines from 40+ sportsbooks for NFL, MLB, and NHL.
API docs: https://the-odds-api.com/liveapi/guides/v4/
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from models.enums import MarketType, Sport, SPORT_KEYS
from scrapers.base import BaseAPIClient


class OddsAPIClient(BaseAPIClient):
    """
    Client for The Odds API v4.
    Fetches game lines (moneylines, spreads, totals) and player props.
    """

    BASE_URL = "https://api.the-odds-api.com/v4"

    def __init__(self, api_key: str) -> None:
        super().__init__(base_url=self.BASE_URL, api_key=api_key, api_key_param="apiKey")
        self._remaining_requests: int | None = None

    # ---- Public API ----

    def fetch_sports(self) -> list[dict]:
        """List all available sports (useful for verifying API key)."""
        return self.get("sports")

    def fetch_odds(
        self,
        sport: Sport,
        markets: list[str] | None = None,
        regions: str = "us",
        odds_format: str = "american",
    ) -> list[dict[str, Any]]:
        """
        Fetch game lines for a sport.
        Returns a list of game dicts, each with bookmaker lines.

        Args:
            sport: Sport enum value
            markets: list of market keys, default ["h2h", "spreads", "totals"]
            regions: comma-separated bookmaker regions (us, uk, au, eu)
            odds_format: "american" or "decimal"
        """
        if markets is None:
            markets = ["h2h", "spreads", "totals"]

        sport_key = SPORT_KEYS.get(sport)
        if not sport_key:
            raise ValueError(f"Unknown sport: {sport}")

        params = {
            "regions": regions,
            "markets": ",".join(markets),
            "oddsFormat": odds_format,
        }
        data = self.get(f"sports/{sport_key}/odds", params=params)
        return self._parse_odds_response(data, sport)

    def fetch_player_props(
        self,
        sport: Sport,
        event_id: str,
        markets: list[str] | None = None,
        regions: str = "us",
        odds_format: str = "american",
    ) -> list[dict[str, Any]]:
        """
        Fetch player props for a specific game/event.

        Common prop markets by sport:
        NFL: player_pass_yds, player_rush_yds, player_receptions, player_pass_tds
        MLB: player_hits, player_home_runs, player_rbis, player_strikeouts
        NHL: player_points, player_goals, player_assists, player_shots_on_goal
        """
        if markets is None:
            markets = self._default_prop_markets(sport)

        sport_key = SPORT_KEYS.get(sport)
        if not sport_key:
            raise ValueError(f"Unknown sport: {sport}")

        params = {
            "regions": regions,
            "markets": ",".join(markets),
            "oddsFormat": odds_format,
        }
        data = self.get(f"sports/{sport_key}/events/{event_id}/odds", params=params)
        return self._parse_props_response(data, sport)

    def fetch_events(self, sport: Sport) -> list[dict[str, Any]]:
        """
        Fetch the list of upcoming events for a sport (no odds, low quota cost).
        Useful for getting event IDs before fetching props.
        """
        sport_key = SPORT_KEYS.get(sport)
        data = self.get(f"sports/{sport_key}/events")
        return data if isinstance(data, list) else []

    # ---- Parsers ----

    def _parse_odds_response(self, data: list, sport: Sport) -> list[dict[str, Any]]:
        """
        Transform The Odds API response into normalized dicts for DB storage.
        Returns a list with "game" and "lines" keys for each game.
        """
        if not isinstance(data, list):
            return []

        result = []
        now = datetime.now(timezone.utc)

        for event in data:
            game_id = event.get("id", "")
            sport_key = event.get("sport_key", "")
            home_team = event.get("home_team", "")
            away_team = event.get("away_team", "")
            commence_str = event.get("commence_time", "")

            try:
                commence_time = datetime.fromisoformat(commence_str.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                commence_time = now

            game_data = {
                "id": game_id,
                "sport": sport.value,
                "sport_key": sport_key,
                "home_team": home_team,
                "away_team": away_team,
                "commence_time": commence_time,
                "fetched_at": now,
            }

            lines = []
            for bookmaker in event.get("bookmakers", []):
                bk_key = bookmaker.get("key", "")
                bk_update = bookmaker.get("last_update", "")
                try:
                    last_update = datetime.fromisoformat(bk_update.replace("Z", "+00:00"))
                except (ValueError, AttributeError):
                    last_update = now

                for market in bookmaker.get("markets", []):
                    market_key = market.get("key", "")
                    for outcome in market.get("outcomes", []):
                        lines.append({
                            "game_id": game_id,
                            "bookmaker": bk_key,
                            "market_type": market_key,
                            "label": outcome.get("name", ""),
                            "price": int(outcome.get("price", 0)),
                            "point": outcome.get("point"),
                            "last_update": last_update,
                            "fetched_at": now,
                        })

            result.append({"game": game_data, "lines": lines})

        return result

    def _parse_props_response(self, data: dict, sport: Sport) -> list[dict[str, Any]]:
        """
        Parse player props response.
        The event-level endpoint returns a single event with bookmaker prop markets.
        """
        if not isinstance(data, dict):
            return []

        game_id = data.get("id", "")
        now = datetime.now(timezone.utc)
        props = []

        for bookmaker in data.get("bookmakers", []):
            bk_key = bookmaker.get("key", "")
            for market in bookmaker.get("markets", []):
                market_key = market.get("key", "")  # e.g. "player_pass_yds"
                for outcome in market.get("outcomes", []):
                    # Outcome: {"name": "Over", "description": "Patrick Mahomes", "price": -115, "point": 249.5}
                    props.append({
                        "game_id": game_id,
                        "bookmaker": bk_key,
                        "player_name": outcome.get("description", ""),
                        "prop_type": market_key,
                        "label": outcome.get("name", ""),
                        "price": int(outcome.get("price", 0)),
                        "point": outcome.get("point"),
                        "fetched_at": now,
                    })

        return props

    def _default_prop_markets(self, sport: Sport) -> list[str]:
        """Return default player prop markets for a sport."""
        if sport == Sport.NFL:
            return [
                "player_pass_yds", "player_pass_tds", "player_rush_yds",
                "player_receptions", "player_reception_yds",
            ]
        if sport == Sport.MLB:
            return [
                "player_hits", "player_home_runs", "player_rbis",
                "player_strikeouts", "player_total_bases",
            ]
        if sport == Sport.NHL:
            return [
                "player_points", "player_goals", "player_assists",
                "player_shots_on_goal",
            ]
        return []

    # ---- Quota tracking ----

    def get(self, endpoint: str, params: dict | None = None) -> Any:
        """Override to capture remaining-requests header."""
        result = super().get(endpoint, params)
        # The Odds API returns quota info in response headers —
        # httpx stores them in the last response (not exposed by base class).
        # For quota tracking, subclass further or inspect via httpx directly.
        return result
