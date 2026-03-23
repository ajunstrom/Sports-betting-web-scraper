"""
RotoGrinders (rotogrinders.com) — Premium DFS projections.
Covers NFL, MLB, and NHL.
Auth: Playwright-based login (React SPA).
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


class RotoGrindersScraper(PlaywrightScraper):
    """
    Scrapes DFS projections from RotoGrinders.com.
    Requires ROTOGRINDERS_USERNAME and ROTOGRINDERS_PASSWORD in .env.

    RotoGrinders is a React SPA. After Playwright login we call their
    internal JSON API endpoints for projection data.
    """

    LOGIN_URL = "https://rotogrinders.com/login"

    # RotoGrinders API endpoints (JSON — requires authenticated session)
    # These are the standard DFS projection API paths.
    LINEUP_BUILDER_API = "https://rotogrinders.com/lineup-builder/{sport}/{slate}/players"

    # Sport slugs used in RotoGrinders URLs
    SPORT_SLUGS = {
        Sport.NFL: "nfl",
        Sport.MLB: "mlb",
        Sport.NHL: "nhl",
    }

    def authenticate(self) -> None:
        """Log in to RotoGrinders via Playwright."""
        self.login(
            login_url=self.LOGIN_URL,
            username_selector='input[name="username"], input[type="email"], #username, #email',
            password_selector='input[name="password"], input[type="password"], #password',
            submit_selector='button[type="submit"], .login-submit, input[type="submit"]',
            success_check="",
        )

    def fetch_nfl(self) -> list[dict[str, Any]]:
        return self._fetch_sport(Sport.NFL)

    def fetch_mlb(self) -> list[dict[str, Any]]:
        return self._fetch_sport(Sport.MLB)

    def fetch_nhl(self) -> list[dict[str, Any]]:
        return self._fetch_sport(Sport.NHL)

    def _fetch_sport(self, sport: Sport) -> list[dict[str, Any]]:
        """
        Fetch current-slate projections for a sport.
        Tries the JSON API first; if unavailable falls back to HTML scraping.
        """
        slug = self.SPORT_SLUGS.get(sport, sport.value)

        # Try RotoGrinders' player projection API (main DraftKings slate)
        api_url = f"https://rotogrinders.com/api/v2/lineups/{slug}/projections"
        try:
            data = self.fetch_json(api_url)
            return self._parse_api_response(data, sport)
        except Exception:
            pass

        # Fallback: try the lineup builder page and parse embedded data
        page_url = f"https://rotogrinders.com/lineup-builder/{slug}"
        try:
            from bs4 import BeautifulSoup
            import json
            soup = self.fetch_html(page_url)
            script = soup.find("script", string=re.compile(r"window\.__INITIAL_STATE__"))
            if script:
                match = re.search(r"window\.__INITIAL_STATE__\s*=\s*({.+?});", script.string, re.DOTALL)
                if match:
                    state = json.loads(match.group(1))
                    return self._parse_initial_state(state, sport)
        except Exception:
            pass

        return []

    def _parse_api_response(self, data: Any, sport: Sport) -> list[dict[str, Any]]:
        """Parse RotoGrinders JSON API projection response."""
        if isinstance(data, dict):
            players = (
                data.get("players")
                or data.get("data")
                or data.get("projections")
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

            name = _normalize(player.get("name") or player.get("playerName") or "")
            team = player.get("team") or player.get("teamAbbrev") or ""
            position = (player.get("position") or player.get("pos") or "").upper()
            fpts = _safe_float(player.get("projectedPoints") or player.get("fpts") or player.get("projection") or 0)

            if not name:
                continue

            stats = self._extract_stats(player, sport, position, fpts)
            rows.append({
                "source": ProjectionSource.ROTOGRINDERS.value,
                "sport": sport.value,
                "position": self._normalize_position(position, sport),
                "player_name": name,
                "team": team,
                "week_or_period": "current",
                "stats": stats,
                "fetched_at": datetime.now(timezone.utc),
            })
        return rows

    def _parse_initial_state(self, state: dict, sport: Sport) -> list[dict[str, Any]]:
        """Parse players embedded in window.__INITIAL_STATE__."""
        players = []
        # Navigate the state tree to find player data
        for key in ("players", "lineupPlayers", "projections"):
            if key in state:
                val = state[key]
                if isinstance(val, list):
                    players = val
                    break
                if isinstance(val, dict):
                    players = list(val.values())
                    break
        return self._parse_api_response(players, sport)

    def _normalize_position(self, pos: str, sport: Sport) -> str:
        if sport == Sport.NFL:
            return "DST" if pos in ("DEF", "D/ST") else pos
        if sport == Sport.MLB:
            return pos if pos in ("SP", "RP", "P") else "Hitter"
        if sport == Sport.NHL:
            return "Goalie" if pos in ("G", "GK", "GOALIE") else "Skater"
        return pos

    def _extract_stats(self, player: dict, sport: Sport, position: str, fpts: float) -> dict[str, float]:
        g = lambda k: _safe_float(player.get(k, 0))

        if sport == Sport.NFL:
            if position == "QB":
                return {
                    "pass_yds": g("passingYards") or g("pass_yds"),
                    "pass_tds": g("passingTDs") or g("pass_tds"),
                    "ints": g("interceptions") or g("ints"),
                    "rush_yds": g("rushingYards") or g("rush_yds"),
                    "rush_tds": g("rushingTDs") or g("rush_tds"),
                    "fpts": fpts,
                }
            if position == "RB":
                return {
                    "rush_att": g("rushingAttempts") or g("rush_att"),
                    "rush_yds": g("rushingYards") or g("rush_yds"),
                    "rush_tds": g("rushingTDs") or g("rush_tds"),
                    "rec": g("receptions") or g("rec"),
                    "rec_yds": g("receivingYards") or g("rec_yds"),
                    "rec_tds": g("receivingTDs") or g("rec_tds"),
                    "fpts": fpts,
                }
            return {
                "rec_tgt": g("targets") or g("rec_tgt"),
                "rec": g("receptions") or g("rec"),
                "rec_yds": g("receivingYards") or g("rec_yds"),
                "rec_tds": g("receivingTDs") or g("rec_tds"),
                "fpts": fpts,
            }

        if sport == Sport.MLB:
            if position in ("SP", "RP", "P"):
                return {
                    "ip": g("inningsPitched") or g("ip"),
                    "k": g("strikeouts") or g("k"),
                    "era": g("era"), "whip": g("whip"),
                    "fpts": fpts,
                }
            return {
                "hr": g("homeRuns") or g("hr"),
                "rbi": g("rbi"), "sb": g("stolenBases") or g("sb"),
                "avg": g("battingAverage") or g("avg"),
                "fpts": fpts,
            }

        if sport == Sport.NHL:
            if position == "Goalie":
                return {"w": g("wins") or g("w"), "gaa": g("gaa"),
                        "sv_pct": g("savePct") or g("sv_pct"), "fpts": fpts}
            return {
                "g": g("goals") or g("g"), "a": g("assists") or g("a"),
                "pts": g("points") or g("pts"), "sog": g("shotsOnGoal") or g("sog"),
                "fpts": fpts,
            }

        return {"fpts": fpts}
