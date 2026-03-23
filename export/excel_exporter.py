"""
Excel exporter — generates a .xlsx workbook with per-sport projection
and odds sheets from the SQLite database.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlmodel import Session

from config import get_settings
from models.enums import Sport
from models.projections import POSITION_STAT_KEYS
from storage.crud import get_games, get_odds_lines, get_player_props, get_projections


# ---- Style constants ----
HEADER_FILL  = PatternFill("solid", fgColor="1F4E79")   # dark blue
HEADER_FONT  = Font(bold=True, color="FFFFFF", size=10)
ROW_FILL_ODD = PatternFill("solid", fgColor="EBF3FB")   # light blue
ROW_FILL_EVN = PatternFill("solid", fgColor="FFFFFF")
FREEZE_ROW   = "A2"


class ExcelExporter:
    """Generate a formatted .xlsx workbook from current DB data."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.settings = get_settings()

    def export(self, output_path: str | None = None) -> str:
        """
        Build and save the workbook.
        Returns the path of the saved file.
        """
        if output_path is None:
            ts = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M")
            os.makedirs(self.settings.export_dir, exist_ok=True)
            output_path = os.path.join(self.settings.export_dir, f"sports_data_{ts}.xlsx")

        wb = Workbook()
        wb.remove(wb.active)  # remove default empty sheet

        # ---- Projection sheets ----
        for sport in (Sport.NFL, Sport.MLB, Sport.NHL):
            if sport.value in self.settings.enabled_sports:
                self._write_projections_sheet(wb, sport)

        # ---- Odds sheets ----
        for sport in (Sport.NFL, Sport.MLB, Sport.NHL):
            if sport.value in self.settings.enabled_sports:
                self._write_odds_sheet(wb, sport)

        # ---- Player props sheet ----
        self._write_props_sheet(wb)

        wb.save(output_path)
        return output_path

    # ---- Projection sheet ----

    def _write_projections_sheet(self, wb: Workbook, sport: Sport) -> None:
        ws = wb.create_sheet(title=f"{sport.value.upper()} Projections")

        rows = get_projections(self.session, sport=sport.value, limit=2000)
        if not rows:
            ws.append(["No projection data available yet."])
            return

        # Determine all stat keys present in this sport's data
        stat_keys = self._get_stat_keys_for_sport(sport, rows)

        headers = ["Player", "Team", "Position", "Source", "Period"] + stat_keys
        self._write_header_row(ws, headers)

        for i, row in enumerate(rows, start=2):
            stats = row.stats or {}
            values = [
                row.player_name,
                row.team,
                row.position,
                row.source,
                row.week_or_period,
            ] + [stats.get(k, "") for k in stat_keys]
            ws.append(values)
            fill = ROW_FILL_ODD if i % 2 == 0 else ROW_FILL_EVN
            for cell in ws[i]:
                cell.fill = fill
                cell.alignment = Alignment(vertical="center")

        self._auto_width(ws)
        ws.freeze_panes = FREEZE_ROW

    def _get_stat_keys_for_sport(self, sport: Sport, rows: list) -> list[str]:
        """Collect all stat keys present across all rows for this sport."""
        if sport == Sport.NFL:
            # Return union of all position stat keys for NFL
            keys: list[str] = []
            for pos_keys in [
                POSITION_STAT_KEYS.get("QB", []),
                POSITION_STAT_KEYS.get("RB", []),
                POSITION_STAT_KEYS.get("WR", []),
                POSITION_STAT_KEYS.get("TE", []),
                POSITION_STAT_KEYS.get("K", []),
                POSITION_STAT_KEYS.get("DST", []),
            ]:
                for k in pos_keys:
                    if k not in keys:
                        keys.append(k)
            return keys
        if sport == Sport.MLB:
            keys = []
            for pos_keys in [
                POSITION_STAT_KEYS.get("Hitter", []),
                POSITION_STAT_KEYS.get("SP", []),
                POSITION_STAT_KEYS.get("RP", []),
            ]:
                for k in pos_keys:
                    if k not in keys:
                        keys.append(k)
            return keys
        if sport == Sport.NHL:
            keys = []
            for pos_keys in [
                POSITION_STAT_KEYS.get("Skater", []),
                POSITION_STAT_KEYS.get("Goalie", []),
            ]:
                for k in pos_keys:
                    if k not in keys:
                        keys.append(k)
            return keys
        # Generic: collect all keys from rows
        seen: set[str] = set()
        result = []
        for row in rows:
            for k in (row.stats or {}):
                if k not in seen:
                    seen.add(k)
                    result.append(k)
        return result

    # ---- Odds sheet ----

    def _write_odds_sheet(self, wb: Workbook, sport: Sport) -> None:
        ws = wb.create_sheet(title=f"{sport.value.upper()} Odds")

        games = {g.id: g for g in get_games(self.session, sport=sport.value)}
        lines = get_odds_lines(self.session, sport=sport.value)

        if not lines:
            ws.append(["No odds data available yet."])
            return

        headers = [
            "Away Team", "Home Team", "Game Time (UTC)",
            "Bookmaker", "Market", "Label", "Price (American)", "Point (Spread/Total)",
        ]
        self._write_header_row(ws, headers)

        for i, line in enumerate(lines, start=2):
            game = games.get(line.game_id)
            away = game.away_team if game else ""
            home = game.home_team if game else ""
            gtime = game.commence_time.strftime("%Y-%m-%d %H:%M") if game else ""
            ws.append([
                away, home, gtime,
                line.bookmaker, line.market_type, line.label,
                line.price,
                line.point if line.point is not None else "",
            ])
            fill = ROW_FILL_ODD if i % 2 == 0 else ROW_FILL_EVN
            for cell in ws[i]:
                cell.fill = fill
                cell.alignment = Alignment(vertical="center")

        self._auto_width(ws)
        ws.freeze_panes = FREEZE_ROW

    # ---- Player props sheet ----

    def _write_props_sheet(self, wb: Workbook) -> None:
        ws = wb.create_sheet(title="Player Props")
        props = get_player_props(self.session)

        if not props:
            ws.append(["No player prop data available yet."])
            return

        headers = ["Player", "Prop Type", "Label", "Price (American)", "Line", "Bookmaker", "Game ID"]
        self._write_header_row(ws, headers)

        for i, prop in enumerate(props, start=2):
            ws.append([
                prop.player_name,
                prop.prop_type,
                prop.label,
                prop.price,
                prop.point if prop.point is not None else "",
                prop.bookmaker,
                prop.game_id,
            ])
            fill = ROW_FILL_ODD if i % 2 == 0 else ROW_FILL_EVN
            for cell in ws[i]:
                cell.fill = fill
                cell.alignment = Alignment(vertical="center")

        self._auto_width(ws)
        ws.freeze_panes = FREEZE_ROW

    # ---- Helpers ----

    def _write_header_row(self, ws, headers: list[str]) -> None:
        ws.append(headers)
        for cell in ws[1]:
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    def _auto_width(self, ws) -> None:
        """Set column widths based on content."""
        for col_cells in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col_cells[0].column)
            for cell in col_cells:
                try:
                    if cell.value:
                        max_len = max(max_len, len(str(cell.value)))
                except Exception:
                    pass
            ws.column_dimensions[col_letter].width = min(max(max_len + 2, 10), 35)
