"""
Establish the Run (establishtherun.com) — Premium NFL projections.
Focus: RB/WR analysis, DFS weekly projections.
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


class EstablishTheRunScraper(AuthenticatedScraper):
    """
    Scrapes NFL projections from Establish the Run.
    Requires ETR_USERNAME and ETR_PASSWORD in .env.
    """

    LOGIN_URL = "https://establishtherun.com/wp-login.php"

    # Projection pages — these are subscriber-only member content pages.
    # URLs below are the standard ETR projection paths; verify after subscribing.
    PROJECTION_URLS = {
        "QB":  "https://establishtherun.com/nfl-dfs-projections/?position=QB",
        "RB":  "https://establishtherun.com/nfl-dfs-projections/?position=RB",
        "WR":  "https://establishtherun.com/nfl-dfs-projections/?position=WR",
        "TE":  "https://establishtherun.com/nfl-dfs-projections/?position=TE",
        "DST": "https://establishtherun.com/nfl-dfs-projections/?position=DST",
        "K":   "https://establishtherun.com/nfl-dfs-projections/?position=K",
    }

    def authenticate(self) -> None:
        """Log in via WordPress form auth."""
        resp = self.post_form(self.LOGIN_URL, {
            "log": self.username,
            "pwd": self.password,
            "wp-submit": "Log In",
            "redirect_to": "https://establishtherun.com/",
            "testcookie": "1",
        })
        resp.raise_for_status()

    def _is_authenticated(self) -> bool:
        # WordPress sets a cookie like "wordpress_logged_in_*"
        return any("wordpress_logged_in" in name for name in self.client.cookies)

    def fetch_nfl(self, position: str = "RB") -> list[dict[str, Any]]:
        """
        Fetch NFL DFS projections for a given position.
        Authenticates first if needed.
        """
        self.ensure_authenticated()
        position = position.upper()
        url = self.PROJECTION_URLS.get(position, self.PROJECTION_URLS["RB"])
        soup = self.fetch_html(url)
        return self._parse_projection_table(soup, position)

    def _parse_projection_table(self, soup: BeautifulSoup, position: str) -> list[dict[str, Any]]:
        """
        Parse ETR's projection table.
        ETR renders projections in HTML tables with class 'wp-block-table' or similar.
        Column order varies; we detect by header names.
        """
        # Try multiple table selectors
        table = (
            soup.find("table", class_=re.compile(r"projection|etr|wp-block"))
            or soup.find("table")
        )
        if not table:
            return []

        headers_row = table.find("tr")
        if not headers_row:
            return []
        headers = [th.get_text(strip=True).lower() for th in headers_row.find_all(["th", "td"])]

        def col(name: str, aliases: list[str] = []) -> int:
            """Find column index by header name."""
            for candidate in [name] + aliases:
                for i, h in enumerate(headers):
                    if candidate in h:
                        return i
            return -1

        name_col   = col("player", ["name"])
        team_col   = col("team")
        fpts_col   = col("fpts", ["pts", "proj", "fantasy"])

        rows = []
        for tr in table.find_all("tr")[1:]:
            cells = [td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
            if not cells or len(cells) < 2:
                continue

            player_name = _normalize(cells[name_col] if name_col >= 0 else cells[0])
            team = cells[team_col] if team_col >= 0 and team_col < len(cells) else ""
            fpts = _safe_float(cells[fpts_col]) if fpts_col >= 0 and fpts_col < len(cells) else 0.0

            if not player_name or player_name.lower() in ("player", "name", ""):
                continue

            stats = self._build_stats(position, cells, headers, fpts)
            rows.append({
                "source": ProjectionSource.ETR.value,
                "sport": Sport.NFL.value,
                "position": position,
                "player_name": player_name,
                "team": team,
                "week_or_period": "current",
                "stats": stats,
                "fetched_at": datetime.now(timezone.utc),
            })
        return rows

    def _build_stats(self, position: str, cells: list[str], headers: list[str],
                     fpts: float) -> dict[str, float]:
        """Build a stats dict from cells using header-based column detection."""
        def get_col(name: str, aliases: list[str] = []) -> float:
            for candidate in [name] + aliases:
                for i, h in enumerate(headers):
                    if candidate in h and i < len(cells):
                        return _safe_float(cells[i])
            return 0.0

        if position == "QB":
            return {
                "pass_att": get_col("att", ["pass_att"]),
                "pass_cmp": get_col("cmp", ["comp"]),
                "pass_yds": get_col("pass_yd", ["pyds", "p_yds"]),
                "pass_tds": get_col("pass_td", ["ptd"]),
                "ints": get_col("int"),
                "rush_yds": get_col("rush_yd", ["ryds"]),
                "rush_tds": get_col("rush_td", ["rtd"]),
                "fpts": fpts,
            }
        if position == "RB":
            return {
                "rush_att": get_col("att", ["carries", "rush_att"]),
                "rush_yds": get_col("rush_yd", ["ryds"]),
                "rush_tds": get_col("rush_td", ["rtd"]),
                "rec": get_col("rec", ["catches"]),
                "rec_yds": get_col("rec_yd", ["recyds"]),
                "rec_tds": get_col("rec_td"),
                "fpts": fpts,
            }
        if position in ("WR", "TE"):
            return {
                "rec_tgt": get_col("tgt", ["target"]),
                "rec": get_col("rec", ["catches"]),
                "rec_yds": get_col("rec_yd", ["recyds"]),
                "rec_tds": get_col("rec_td"),
                "fpts": fpts,
            }
        return {"fpts": fpts}
