"""
Rotowire scraper — free weekly/daily projections.

NFL: weekly projections
MLB: daily projections (hitters + pitchers)
NHL: daily projections (skaters + goalies)
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from bs4 import BeautifulSoup

from models.enums import ProjectionSource, Sport
from scrapers.base import BaseScraper


def _safe_float(val: str) -> float:
    try:
        return float(re.sub(r"[^0-9.\-]", "", val.strip()))
    except (ValueError, AttributeError):
        return 0.0


def _normalize(name: str) -> str:
    return " ".join(name.strip().split()).title()


class RotowireScraper(BaseScraper):
    """Scrapes Rotowire projection tables."""

    BASE = "https://www.rotowire.com"

    NFL_URL  = "/football/weekly-projections.php"
    MLB_HITTER_URL = "/baseball/daily-projections.php"
    MLB_PITCH_URL  = "/baseball/daily-pitcher-projections.php"
    NHL_URL  = "/hockey/daily-projections.php"

    # ---- NFL ----

    def fetch_nfl(self) -> list[dict[str, Any]]:
        soup = self.fetch_html(self.BASE + self.NFL_URL)
        return self._parse_nfl(soup)

    def _parse_nfl(self, soup: BeautifulSoup) -> list[dict[str, Any]]:
        rows = []
        # Rotowire weekly projections uses a table with class "rwb-table"
        table = soup.find("table", class_=re.compile(r"rwb-table|projection"))
        if not table:
            # fallback: find the first wide table
            table = soup.find("table")
        if not table:
            return []

        headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]

        for tr in table.find("tbody").find_all("tr") if table.find("tbody") else table.find_all("tr")[1:]:
            cells = tr.find_all("td")
            if len(cells) < 3:
                continue
            data = {headers[i]: cells[i].get_text(strip=True) for i in range(min(len(headers), len(cells)))}

            player_name = _normalize(data.get("player", data.get("name", "")))
            team = data.get("team", "")
            position = data.get("pos", data.get("position", "")).upper()
            if not player_name or position not in ("QB", "RB", "WR", "TE", "K", "DST", "DEF"):
                continue
            if position == "DEF":
                position = "DST"

            stats = self._build_nfl_stats(position, data)
            rows.append({
                "source": ProjectionSource.ROTOWIRE.value,
                "sport": Sport.NFL.value,
                "position": position,
                "player_name": player_name,
                "team": team,
                "week_or_period": "current",
                "stats": stats,
                "fetched_at": datetime.now(timezone.utc),
            })
        return rows

    def _build_nfl_stats(self, position: str, data: dict) -> dict[str, float]:
        g = lambda k: _safe_float(data.get(k, "0"))
        if position == "QB":
            return {
                "pass_att": g("att"), "pass_cmp": g("cmp"), "pass_yds": g("yds"),
                "pass_tds": g("tds"), "ints": g("int"),
                "rush_att": g("rush_att") or g("r_att"),
                "rush_yds": g("rush_yds") or g("r_yds"),
                "rush_tds": g("rush_tds") or g("r_tds"),
                "fpts": g("fpts") or g("pts"),
            }
        if position == "RB":
            return {
                "rush_att": g("att") or g("r_att"), "rush_yds": g("yds") or g("r_yds"),
                "rush_tds": g("tds") or g("r_tds"),
                "rec": g("rec"), "rec_yds": g("rec_yds") or g("r_yds_r"),
                "rec_tds": g("rec_tds") or g("tds_r"),
                "fumbles": g("fum"), "fpts": g("fpts") or g("pts"),
            }
        if position in ("WR", "TE"):
            return {
                "rec_tgt": g("tgt"), "rec": g("rec"), "rec_yds": g("yds"),
                "rec_tds": g("tds"), "rush_att": g("r_att"),
                "rush_yds": g("r_yds"), "rush_tds": g("r_tds"),
                "fumbles": g("fum"), "fpts": g("fpts") or g("pts"),
            }
        if position == "K":
            return {"fg": g("fg"), "fga": g("fga"), "xpt": g("xpt"), "fpts": g("fpts") or g("pts")}
        if position == "DST":
            return {
                "sack": g("sk") or g("sack"), "int": g("int"), "fr": g("fr"),
                "td": g("td"), "pa": g("pa"), "yda": g("ya") or g("yda"),
                "fpts": g("fpts") or g("pts"),
            }
        return {}

    # ---- MLB ----

    def fetch_mlb_hitters(self) -> list[dict[str, Any]]:
        soup = self.fetch_html(self.BASE + self.MLB_HITTER_URL)
        return self._parse_mlb(soup, "Hitter")

    def fetch_mlb_pitchers(self) -> list[dict[str, Any]]:
        soup = self.fetch_html(self.BASE + self.MLB_PITCH_URL)
        return self._parse_mlb(soup, "SP")

    def _parse_mlb(self, soup: BeautifulSoup, default_pos: str) -> list[dict[str, Any]]:
        rows = []
        table = soup.find("table", class_=re.compile(r"rwb-table|projection|lineup"))
        if not table:
            table = soup.find("table")
        if not table:
            return []

        headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]

        for tr in table.find("tbody").find_all("tr") if table.find("tbody") else table.find_all("tr")[1:]:
            cells = tr.find_all("td")
            if len(cells) < 3:
                continue
            data = {headers[i]: cells[i].get_text(strip=True) for i in range(min(len(headers), len(cells)))}

            player_name = _normalize(data.get("player", data.get("name", data.get("batter", ""))))
            team = data.get("team", "")
            position = data.get("pos", default_pos)
            if not player_name:
                continue

            g = lambda k: _safe_float(data.get(k, "0"))
            if default_pos == "Hitter":
                stats = {
                    "ab": g("ab"), "r": g("r"), "h": g("h"), "hr": g("hr"),
                    "rbi": g("rbi"), "sb": g("sb"), "avg": g("avg"),
                    "obp": g("obp"), "slg": g("slg"), "fpts": g("fpts") or g("pts"),
                }
            else:
                stats = {
                    "ip": g("ip"), "w": g("w"), "er": g("er"), "k": g("k") or g("so"),
                    "bb": g("bb"), "era": g("era"), "whip": g("whip"),
                    "fpts": g("fpts") or g("pts"),
                }
            rows.append({
                "source": ProjectionSource.ROTOWIRE.value,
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
        soup = self.fetch_html(self.BASE + self.NHL_URL)
        return self._parse_nhl(soup)

    def _parse_nhl(self, soup: BeautifulSoup) -> list[dict[str, Any]]:
        rows = []
        table = soup.find("table", class_=re.compile(r"rwb-table|projection"))
        if not table:
            table = soup.find("table")
        if not table:
            return []

        headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]

        for tr in table.find("tbody").find_all("tr") if table.find("tbody") else table.find_all("tr")[1:]:
            cells = tr.find_all("td")
            if len(cells) < 3:
                continue
            data = {headers[i]: cells[i].get_text(strip=True) for i in range(min(len(headers), len(cells)))}

            player_name = _normalize(data.get("player", data.get("name", "")))
            team = data.get("team", "")
            position = data.get("pos", data.get("position", "Skater"))
            is_goalie = position.upper() in ("G", "GOALIE", "GK")
            position = "Goalie" if is_goalie else "Skater"
            if not player_name:
                continue

            g = lambda k: _safe_float(data.get(k, "0"))
            if is_goalie:
                stats = {
                    "gs": g("gs") or g("starts"), "w": g("w"), "gaa": g("gaa"),
                    "sv_pct": g("sv%") or g("svpct"), "so": g("so"),
                    "fpts": g("fpts") or g("pts"),
                }
            else:
                stats = {
                    "g": g("g") or g("goals"), "a": g("a") or g("assists"),
                    "pts": g("pts") or g("points"), "pim": g("pim"),
                    "sog": g("sog") or g("shots"), "bks": g("blk") or g("bks"),
                    "fpts": g("fpts") or g("pts"),
                }
            rows.append({
                "source": ProjectionSource.ROTOWIRE.value,
                "sport": Sport.NHL.value,
                "position": position,
                "player_name": player_name,
                "team": team,
                "week_or_period": "current",
                "stats": stats,
                "fetched_at": datetime.now(timezone.utc),
            })
        return rows
