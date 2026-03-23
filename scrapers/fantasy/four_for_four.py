"""
4for4 (4for4.com) — Premium NFL projections.
Known for accuracy-ranked consensus projections.
Auth: HTTP POST form login with email/password.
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


class FourForFourScraper(AuthenticatedScraper):
    """
    Scrapes NFL projections from 4for4.com.
    Requires FOUR_FOR_FOUR_USERNAME and FOUR_FOR_FOUR_PASSWORD in .env.
    """

    LOGIN_URL = "https://www.4for4.com/user/login"

    # Projection page — requires active subscription
    # Week parameter (e.g. ?week=1) or blank for current week
    PROJECTIONS_URL = "https://www.4for4.com/projections"

    def authenticate(self) -> None:
        """Log in via 4for4's form endpoint."""
        # 4for4 uses a Drupal-style login form
        resp = self.post_form(self.LOGIN_URL, {
            "name": self.username,
            "pass": self.password,
            "form_id": "user_login_form",
            "op": "Log in",
        })
        resp.raise_for_status()

    def _is_authenticated(self) -> bool:
        # 4for4 sets session cookies on successful login
        return any("SESS" in name or "sess" in name.lower()
                   for name in self.client.cookies)

    def fetch_nfl(self, week: int | None = None) -> list[dict[str, Any]]:
        """
        Fetch NFL projections for the current (or specified) week.
        Returns all positions in a single table scrape.
        """
        self.ensure_authenticated()
        params = {"week": str(week)} if week else {}
        soup = self.fetch_html(self.PROJECTIONS_URL, params=params)
        return self._parse_projections(soup)

    def _parse_projections(self, soup: BeautifulSoup) -> list[dict[str, Any]]:
        """
        4for4 renders projections in a wide table.
        Columns include: Player, Team, Pos, and then stat columns by position.
        """
        table = (
            soup.find("table", {"id": re.compile(r"proj")})
            or soup.find("table", class_=re.compile(r"proj|ranking"))
            or soup.find("table")
        )
        if not table:
            return []

        headers_row = table.find("tr")
        if not headers_row:
            return []
        headers = [th.get_text(strip=True).lower() for th in headers_row.find_all(["th", "td"])]

        def col_idx(name: str, aliases: list[str] = []) -> int:
            for candidate in [name] + aliases:
                for i, h in enumerate(headers):
                    if candidate in h:
                        return i
            return -1

        rows = []
        for tr in table.find_all("tr")[1:]:
            cells = [td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
            if not cells or len(cells) < 3:
                continue

            name_i = col_idx("player", ["name"])
            team_i = col_idx("team")
            pos_i  = col_idx("pos", ["position"])
            fpts_i = col_idx("fpts", ["pts", "fantasy", "proj"])

            player_name = _normalize(cells[name_i] if name_i >= 0 else cells[0])
            team = cells[team_i] if team_i >= 0 and team_i < len(cells) else ""
            position = (cells[pos_i].upper() if pos_i >= 0 and pos_i < len(cells) else "").strip()
            fpts = _safe_float(cells[fpts_i]) if fpts_i >= 0 and fpts_i < len(cells) else 0.0

            if not player_name or player_name.lower() in ("player", "name", ""):
                continue
            if position not in ("QB", "RB", "WR", "TE", "K", "DST", "DEF"):
                continue
            if position == "DEF":
                position = "DST"

            stats = self._build_stats(position, cells, headers, fpts)
            rows.append({
                "source": ProjectionSource.FOUR_FOR_FOUR.value,
                "sport": Sport.NFL.value,
                "position": position,
                "player_name": player_name,
                "team": team,
                "week_or_period": "current",
                "stats": stats,
                "fetched_at": datetime.now(timezone.utc),
            })
        return rows

    def _build_stats(self, position: str, cells: list[str],
                     headers: list[str], fpts: float) -> dict[str, float]:
        def get(name: str, aliases: list[str] = []) -> float:
            for candidate in [name] + aliases:
                for i, h in enumerate(headers):
                    if candidate in h and i < len(cells):
                        return _safe_float(cells[i])
            return 0.0

        if position == "QB":
            return {
                "pass_att": get("att", ["pass_att"]),
                "pass_cmp": get("cmp", ["comp"]),
                "pass_yds": get("pass_yd", ["p_yds", "pyds"]),
                "pass_tds": get("pass_td", ["ptd"]),
                "ints": get("int"),
                "rush_yds": get("rush_yd", ["ryds"]),
                "rush_tds": get("rush_td", ["rtd"]),
                "fpts": fpts,
            }
        if position == "RB":
            return {
                "rush_att": get("att", ["carries"]),
                "rush_yds": get("rush_yd", ["ryds"]),
                "rush_tds": get("rush_td", ["rtd"]),
                "rec": get("rec"), "rec_yds": get("rec_yd", ["recyds"]),
                "rec_tds": get("rec_td"), "fpts": fpts,
            }
        if position in ("WR", "TE"):
            return {
                "rec_tgt": get("tgt", ["target"]),
                "rec": get("rec"), "rec_yds": get("rec_yd"),
                "rec_tds": get("rec_td"), "fpts": fpts,
            }
        return {"fpts": fpts}
