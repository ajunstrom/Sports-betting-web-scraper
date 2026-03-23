"""
DobberHockey (dobberhockey.com) — Premium NHL projections.
Best dedicated NHL fantasy data source (~$2/month).
Auth: WordPress form login.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from bs4 import BeautifulSoup

from models.enums import ProjectionSource, Sport
from scrapers.base import AuthenticatedScraper


def _safe_float(val: str) -> float:
    try:
        return float(re.sub(r"[^0-9.\-]", "", val.strip()))
    except (ValueError, AttributeError):
        return 0.0


def _normalize(name: str) -> str:
    return " ".join(name.strip().split()).title()


class DobberHockeyScraper(AuthenticatedScraper):
    """
    Scrapes NHL projections from DobberHockey.com.
    Requires DOBBERHOCKEY_USERNAME and DOBBERHOCKEY_PASSWORD in .env.
    """

    LOGIN_URL = "https://dobberhockey.com/wp-login.php"

    # Subscriber projection pages on DobberHockey
    # The Fantasy Hockey Guide has skater and goalie projections
    SKATER_PROJECTION_URL = "https://dobberhockey.com/hockey-projections/skater-projections/"
    GOALIE_PROJECTION_URL = "https://dobberhockey.com/hockey-projections/goalie-projections/"

    # Fallback: the rankings page is free but projections require subscription
    RANKINGS_URL = "https://dobberhockey.com/fantasy-hockey-rankings/"

    def authenticate(self) -> None:
        """Log in via WordPress form auth."""
        resp = self.post_form(self.LOGIN_URL, {
            "log": self.username,
            "pwd": self.password,
            "wp-submit": "Log In",
            "redirect_to": "https://dobberhockey.com/",
            "testcookie": "1",
        })
        resp.raise_for_status()

    def _is_authenticated(self) -> bool:
        return any("wordpress_logged_in" in name for name in self.client.cookies)

    def fetch_skaters(self) -> list[dict[str, Any]]:
        """Fetch NHL skater projections."""
        self.ensure_authenticated()
        soup = self.fetch_html(self.SKATER_PROJECTION_URL)
        return self._parse_table(soup, "Skater")

    def fetch_goalies(self) -> list[dict[str, Any]]:
        """Fetch NHL goalie projections."""
        self.ensure_authenticated()
        soup = self.fetch_html(self.GOALIE_PROJECTION_URL)
        return self._parse_table(soup, "Goalie")

    def _parse_table(self, soup: BeautifulSoup, position: str) -> list[dict[str, Any]]:
        """
        Parse DobberHockey projection table.
        Tables are standard HTML with column headers.
        """
        # Try to find the projection table
        table = (
            soup.find("table", class_=re.compile(r"proj|dobb|wp-block"))
            or soup.find("table", {"id": re.compile(r"proj|player")})
            or soup.find("table")
        )
        if not table:
            return []

        # Parse headers
        header_cells = table.find("tr")
        if not header_cells:
            return []
        headers = [th.get_text(strip=True).lower() for th in header_cells.find_all(["th", "td"])]

        rows = []
        tbody = table.find("tbody") or table
        for tr in tbody.find_all("tr")[1:]:
            cells = [td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
            if not cells or len(cells) < 3:
                continue

            # Detect name and team columns
            name_i = next((i for i, h in enumerate(headers) if "player" in h or "name" in h), 0)
            team_i = next((i for i, h in enumerate(headers) if "team" in h), -1)

            player_name = _normalize(cells[name_i] if name_i < len(cells) else cells[0])
            team = cells[team_i] if team_i >= 0 and team_i < len(cells) else ""

            if not player_name or player_name.lower() in ("player", "name", ""):
                continue

            stats = self._build_stats(position, cells, headers)
            rows.append({
                "source": ProjectionSource.DOBBERHOCKEY.value,
                "sport": Sport.NHL.value,
                "position": position,
                "player_name": player_name,
                "team": team,
                "week_or_period": "current",
                "stats": stats,
                "fetched_at": datetime.now(timezone.utc),
            })
        return rows

    def _build_stats(self, position: str, cells: list[str], headers: list[str]) -> dict[str, float]:
        def get(name: str, aliases: list[str] = []) -> float:
            for candidate in [name] + aliases:
                for i, h in enumerate(headers):
                    if candidate in h and i < len(cells):
                        return _safe_float(cells[i])
            return 0.0

        if position == "Goalie":
            return {
                "gs": get("gs", ["starts", "gp"]),
                "w": get("w", ["wins"]),
                "gaa": get("gaa", ["goals against avg"]),
                "sv_pct": get("sv%", ["sv_pct", "save%", "svpct"]),
                "so": get("so", ["shutout"]),
                "fpts": get("fpts", ["pts", "proj", "fantasy"]),
            }
        # Skater
        return {
            "g": get("g", ["goals"]),
            "a": get("a", ["assists"]),
            "pts": get("pts", ["points"]),
            "pim": get("pim", ["penalty"]),
            "sog": get("sog", ["shots", "sog"]),
            "bks": get("blk", ["bks", "blocks"]),
            "fpts": get("fpts", ["pts_f", "proj", "fantasy"]),
        }
