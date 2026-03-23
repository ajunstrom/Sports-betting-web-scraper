"""
FantasyPros scraper — free consensus expert projections.

NFL positions: QB, RB, WR, TE, K, DST
MLB: hitters, SP (starting pitchers), RP (relief pitchers)
NHL: skaters, goalies (rankings page used when projections unavailable)
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from bs4 import BeautifulSoup

from models.enums import ProjectionSource, Sport
from scrapers.base import BaseScraper


def _safe_float(value: str) -> float:
    """Convert a table cell string to float, returning 0.0 on failure."""
    try:
        return float(re.sub(r"[^0-9.\-]", "", value.strip()))
    except (ValueError, AttributeError):
        return 0.0


def _normalize_name(name: str) -> str:
    return " ".join(name.strip().split()).title()


class FantasyProsScraper(BaseScraper):
    """Scrapes FantasyPros projection / ranking tables."""

    BASE = "https://www.fantasypros.com"

    # NFL projection URLs by position
    NFL_URLS = {
        "QB":  "/nfl/projections/qb.php",
        "RB":  "/nfl/projections/rb.php",
        "WR":  "/nfl/projections/wr.php",
        "TE":  "/nfl/projections/te.php",
        "K":   "/nfl/projections/k.php",
        "DST": "/nfl/projections/dst.php",
    }

    # MLB projection URLs
    MLB_HITTERS_URL = "/mlb/projections/hitters.php"
    MLB_SP_URL      = "/mlb/projections/sp.php"
    MLB_RP_URL      = "/mlb/projections/rp.php"

    # NHL ranking URL (projections page varies by season)
    NHL_URL = "/nhl/rankings/overall.php"

    # ---- NFL ----

    def fetch_nfl(self, position: str) -> list[dict[str, Any]]:
        """
        Fetch NFL projections for a single position.
        Returns a list of dicts ready for storage/crud.upsert_projection().
        """
        position = position.upper()
        if position not in self.NFL_URLS:
            raise ValueError(f"Unknown NFL position: {position}")

        url = self.BASE + self.NFL_URLS[position]
        soup = self.fetch_html(url, params={"week": "draft"})
        return self._parse_nfl_table(soup, position)

    def _parse_nfl_table(self, soup: BeautifulSoup, position: str) -> list[dict[str, Any]]:
        table = soup.find("table", {"id": "data"})
        if not table:
            return []

        thead = table.find("thead")
        headers = [th.get_text(strip=True) for th in thead.find_all("th")] if thead else []

        rows = []
        for tr in table.find("tbody").find_all("tr"):
            cells = [td.get_text(strip=True) for td in tr.find_all("td")]
            if not cells:
                continue

            # First cell is "Player (Team)" or similar
            player_cell = tr.find("td")
            player_name = ""
            team = ""
            if player_cell:
                a_tag = player_cell.find("a")
                player_name = _normalize_name(a_tag.get_text() if a_tag else cells[0])
                small = player_cell.find("small")
                team = small.get_text(strip=True) if small else ""

            stats = self._map_nfl_stats(position, cells[1:], headers[1:])
            rows.append({
                "source": ProjectionSource.FANTASYPROS.value,
                "sport": Sport.NFL.value,
                "position": position,
                "player_name": player_name,
                "team": team,
                "week_or_period": "current",
                "stats": stats,
                "fetched_at": datetime.now(timezone.utc),
            })
        return rows

    def _map_nfl_stats(self, position: str, values: list[str], headers: list[str]) -> dict[str, float]:
        v = [_safe_float(c) for c in values]

        def get(idx: int) -> float:
            return v[idx] if idx < len(v) else 0.0

        if position == "QB":
            return {
                "pass_att": get(0), "pass_cmp": get(1), "pass_yds": get(2),
                "pass_tds": get(3), "ints": get(4), "rush_att": get(5),
                "rush_yds": get(6), "rush_tds": get(7), "fpts": get(8),
            }
        if position == "RB":
            return {
                "rush_att": get(0), "rush_yds": get(1), "rush_tds": get(2),
                "rec": get(3), "rec_yds": get(4), "rec_tds": get(5),
                "fumbles": get(6), "fpts": get(7),
            }
        if position in ("WR", "TE"):
            return {
                "rec_tgt": get(0), "rec": get(1), "rec_yds": get(2),
                "rec_tds": get(3), "rush_att": get(4), "rush_yds": get(5),
                "rush_tds": get(6), "fumbles": get(7), "fpts": get(8),
            }
        if position == "K":
            return {"fg": get(0), "fga": get(1), "xpt": get(2), "fpts": get(3)}
        if position == "DST":
            return {
                "sack": get(0), "int": get(1), "fr": get(2), "td": get(3),
                "pa": get(4), "yda": get(5), "fpts": get(6),
            }
        return {}

    # ---- MLB ----

    def fetch_mlb_hitters(self) -> list[dict[str, Any]]:
        soup = self.fetch_html(self.BASE + self.MLB_HITTERS_URL)
        return self._parse_mlb_table(soup, "Hitter")

    def fetch_mlb_pitchers(self, role: str = "SP") -> list[dict[str, Any]]:
        url = self.MLB_SP_URL if role == "SP" else self.MLB_RP_URL
        soup = self.fetch_html(self.BASE + url)
        return self._parse_mlb_table(soup, role)

    def _parse_mlb_table(self, soup: BeautifulSoup, position: str) -> list[dict[str, Any]]:
        table = soup.find("table", {"id": "data"})
        if not table:
            return []

        rows = []
        for tr in table.find("tbody").find_all("tr"):
            cells = [td.get_text(strip=True) for td in tr.find_all("td")]
            if not cells:
                continue

            player_cell = tr.find("td")
            a_tag = player_cell.find("a") if player_cell else None
            player_name = _normalize_name(a_tag.get_text() if a_tag else cells[0])
            small = player_cell.find("small") if player_cell else None
            team = small.get_text(strip=True) if small else ""

            v = [_safe_float(c) for c in cells[1:]]

            def get(i: int) -> float:
                return v[i] if i < len(v) else 0.0

            if position == "Hitter":
                stats = {
                    "ab": get(0), "r": get(1), "h": get(2), "hr": get(3),
                    "rbi": get(4), "sb": get(5), "avg": get(6),
                    "obp": get(7), "slg": get(8), "fpts": get(9),
                }
            else:  # SP or RP
                stats = {
                    "ip": get(0), "w": get(1), "er": get(2), "k": get(3),
                    "bb": get(4), "era": get(5), "whip": get(6), "fpts": get(7),
                }

            rows.append({
                "source": ProjectionSource.FANTASYPROS.value,
                "sport": Sport.MLB.value,
                "position": position,
                "player_name": player_name,
                "team": team,
                "week_or_period": "current",
                "stats": stats,
                "fetched_at": datetime.now(timezone.utc),
            })
        return rows

    # ---- NHL ----

    def fetch_nhl(self) -> list[dict[str, Any]]:
        """
        Fetch NHL overall rankings from FantasyPros.
        Returns ranking data mapped to skater stats with rank as 'fpts' proxy.
        """
        soup = self.fetch_html(self.BASE + self.NHL_URL)
        return self._parse_nhl_table(soup)

    def _parse_nhl_table(self, soup: BeautifulSoup) -> list[dict[str, Any]]:
        table = soup.find("table", {"id": "data"})
        if not table:
            return []

        rows = []
        for tr in table.find("tbody").find_all("tr"):
            cells = [td.get_text(strip=True) for td in tr.find_all("td")]
            if not cells:
                continue

            player_cell = tr.find("td")
            a_tag = player_cell.find("a") if player_cell else None
            player_name = _normalize_name(a_tag.get_text() if a_tag else cells[0])
            small = player_cell.find("small") if player_cell else None
            team_pos = small.get_text(strip=True) if small else ""
            # team_pos might be "TOR - C" — split on " - "
            parts = team_pos.split(" - ")
            team = parts[0] if parts else ""

            v = [_safe_float(c) for c in cells[1:]]

            def get(i: int) -> float:
                return v[i] if i < len(v) else 0.0

            stats = {
                "g": get(0), "a": get(1), "pts": get(2),
                "pim": get(3), "sog": get(4), "bks": get(5), "fpts": get(6),
            }

            rows.append({
                "source": ProjectionSource.FANTASYPROS.value,
                "sport": Sport.NHL.value,
                "position": "Skater",
                "player_name": player_name,
                "team": team,
                "week_or_period": "current",
                "stats": stats,
                "fetched_at": datetime.now(timezone.utc),
            })
        return rows
