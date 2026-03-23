"""
FantasyLabs (fantasylabs.com) — Premium DFS projections.
Covers NFL, MLB, and NHL.
Auth: Playwright-based login (React SPA with JS auth).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from models.enums import ProjectionSource, Sport
from scrapers.base import PlaywrightScraper


def _safe_float(val: Any) -> float:
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return 0.0


def _normalize(name: str) -> str:
    return " ".join(str(name).strip().split()).title()


class FantasyLabsScraper(PlaywrightScraper):
    """
    Scrapes DFS projections from FantasyLabs.
    Requires FANTASYLABS_USERNAME and FANTASYLABS_PASSWORD in .env.

    FantasyLabs uses a React frontend backed by a JSON API at
    https://www.fantasylabs.com/api/playermodel/*/
    After login we capture cookies and call the API directly.
    """

    LOGIN_URL = "https://www.fantasylabs.com/login"

    # FantasyLabs API endpoints (JSON, requires auth cookies)
    # Sport IDs: NFL=1, MLB=2, NHL=4
    SPORT_IDS = {Sport.NFL: 1, Sport.MLB: 2, Sport.NHL: 4}

    # DraftKings contest type IDs (for projection model selection)
    # 1=Classic NFL, 2=Classic MLB, 4=Classic NHL
    API_BASE = "https://www.fantasylabs.com/api/playermodel"

    def authenticate(self) -> None:
        """Log in via Playwright — handles JS auth flow."""
        self.login(
            login_url=self.LOGIN_URL,
            username_selector='input[name="email"], input[type="email"], #email',
            password_selector='input[name="password"], input[type="password"], #password',
            submit_selector='button[type="submit"], .login-btn, input[type="submit"]',
            success_check="",  # FantasyLabs redirects on success
        )

    def fetch_nfl(self) -> list[dict[str, Any]]:
        return self._fetch_sport(Sport.NFL)

    def fetch_mlb(self) -> list[dict[str, Any]]:
        return self._fetch_sport(Sport.MLB)

    def fetch_nhl(self) -> list[dict[str, Any]]:
        return self._fetch_sport(Sport.NHL)

    def _fetch_sport(self, sport: Sport) -> list[dict[str, Any]]:
        """Fetch projections via FantasyLabs JSON API."""
        sport_id = self.SPORT_IDS.get(sport, 1)
        # The player model API returns projections for current slate
        url = f"{self.API_BASE}/{sport_id}/"
        try:
            data = self.fetch_json(url)
        except Exception:
            # Fallback: try alternate API path
            url = f"https://www.fantasylabs.com/api/playermodel/{sport_id}/today/"
            data = self.fetch_json(url)

        return self._parse_player_model(data, sport)

    def _parse_player_model(self, data: Any, sport: Sport) -> list[dict[str, Any]]:
        """
        Parse FantasyLabs player model JSON response.
        The API returns a list of player objects with projection fields.
        """
        if isinstance(data, dict):
            # Common response shape: {"PlayerModels": [...]} or {"players": [...]}
            players = (
                data.get("PlayerModels")
                or data.get("players")
                or data.get("data")
                or []
            )
        elif isinstance(data, list):
            players = data
        else:
            return []

        rows = []
        for player in players:
            if not isinstance(player, dict):
                continue

            # FantasyLabs uses various key names depending on API version
            name = _normalize(
                player.get("Name")
                or player.get("PlayerName")
                or player.get("name", "")
            )
            team = player.get("Team") or player.get("team", "")
            position = (
                player.get("Position")
                or player.get("Pos")
                or player.get("position", "")
            ).upper()

            if not name:
                continue

            stats = self._extract_stats(player, sport, position)
            rows.append({
                "source": ProjectionSource.FANTASYLABS.value,
                "sport": sport.value,
                "position": self._normalize_position(position, sport),
                "player_name": name,
                "team": team,
                "week_or_period": "current",
                "stats": stats,
                "fetched_at": datetime.now(timezone.utc),
            })
        return rows

    def _normalize_position(self, pos: str, sport: Sport) -> str:
        if sport == Sport.NFL:
            return pos if pos in ("QB", "RB", "WR", "TE", "K", "DST", "DEF") else pos
        if sport == Sport.MLB:
            if pos in ("SP", "RP", "P"):
                return pos
            return "Hitter"
        if sport == Sport.NHL:
            return "Goalie" if pos in ("G", "GK") else "Skater"
        return pos

    def _extract_stats(self, player: dict, sport: Sport, position: str) -> dict[str, float]:
        g = lambda k: _safe_float(player.get(k, 0))

        if sport == Sport.NFL:
            if position == "QB":
                return {
                    "pass_att": g("PassingAttempts") or g("pass_att"),
                    "pass_cmp": g("PassingCompletions") or g("pass_cmp"),
                    "pass_yds": g("PassingYards") or g("pass_yds"),
                    "pass_tds": g("PassingTouchdowns") or g("pass_tds"),
                    "ints": g("Interceptions") or g("ints"),
                    "rush_yds": g("RushingYards") or g("rush_yds"),
                    "rush_tds": g("RushingTouchdowns") or g("rush_tds"),
                    "fpts": g("ProjectedPoints") or g("fpts") or g("Projection"),
                }
            if position == "RB":
                return {
                    "rush_att": g("RushingAttempts") or g("rush_att"),
                    "rush_yds": g("RushingYards") or g("rush_yds"),
                    "rush_tds": g("RushingTouchdowns") or g("rush_tds"),
                    "rec": g("Receptions") or g("rec"),
                    "rec_yds": g("ReceivingYards") or g("rec_yds"),
                    "rec_tds": g("ReceivingTouchdowns") or g("rec_tds"),
                    "fpts": g("ProjectedPoints") or g("fpts"),
                }
            return {
                "rec_tgt": g("Targets") or g("rec_tgt"),
                "rec": g("Receptions") or g("rec"),
                "rec_yds": g("ReceivingYards") or g("rec_yds"),
                "rec_tds": g("ReceivingTouchdowns") or g("rec_tds"),
                "fpts": g("ProjectedPoints") or g("fpts"),
            }

        if sport == Sport.MLB:
            if position in ("SP", "RP", "P"):
                return {
                    "ip": g("InningsPitched") or g("ip"),
                    "k": g("Strikeouts") or g("k"),
                    "w": g("Wins") or g("w"),
                    "er": g("EarnedRuns") or g("er"),
                    "bb": g("Walks") or g("bb"),
                    "era": g("ERA") or g("era"),
                    "whip": g("WHIP") or g("whip"),
                    "fpts": g("ProjectedPoints") or g("fpts"),
                }
            return {
                "ab": g("AtBats") or g("ab"),
                "r": g("Runs") or g("r"),
                "h": g("Hits") or g("h"),
                "hr": g("HomeRuns") or g("hr"),
                "rbi": g("RBI") or g("rbi"),
                "sb": g("StolenBases") or g("sb"),
                "avg": g("BattingAverage") or g("avg"),
                "fpts": g("ProjectedPoints") or g("fpts"),
            }

        if sport == Sport.NHL:
            if position == "Goalie":
                return {
                    "w": g("Wins") or g("w"),
                    "gaa": g("GoalsAgainstAverage") or g("gaa"),
                    "sv_pct": g("SavePercentage") or g("sv_pct"),
                    "so": g("Shutouts") or g("so"),
                    "fpts": g("ProjectedPoints") or g("fpts"),
                }
            return {
                "g": g("Goals") or g("g"),
                "a": g("Assists") or g("a"),
                "pts": g("Points") or g("pts"),
                "pim": g("PenaltyMinutes") or g("pim"),
                "sog": g("ShotsOnGoal") or g("sog"),
                "fpts": g("ProjectedPoints") or g("fpts"),
            }

        return {"fpts": _safe_float(player.get("ProjectedPoints", 0))}
