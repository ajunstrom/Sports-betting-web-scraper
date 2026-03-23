"""
Tests for the Excel exporter — verifies sheet names, headers, and row counts.
"""
import os
import tempfile
from datetime import datetime, timezone

import pytest

from storage.crud import upsert_game, upsert_odds_line, upsert_projection


@pytest.fixture
def populated_session(session):
    """Session with a few sample rows for each sport."""
    # NFL projection
    for name, pos, fpts in [("Josh Allen", "QB", 28.5), ("Tyreek Hill", "WR", 20.1)]:
        upsert_projection(session, {
            "source": "fantasypros", "sport": "nfl",
            "position": pos, "player_name": name, "team": "BUF",
            "week_or_period": "current",
            "stats": {"pass_yds": 300 if pos == "QB" else 0, "fpts": fpts},
        })

    # MLB projection
    upsert_projection(session, {
        "source": "rotowire", "sport": "mlb",
        "position": "Hitter", "player_name": "Aaron Judge", "team": "NYY",
        "week_or_period": "current",
        "stats": {"hr": 0.5, "rbi": 1.2, "fpts": 8.0},
    })

    # NHL projection
    upsert_projection(session, {
        "source": "fantasypros", "sport": "nhl",
        "position": "Skater", "player_name": "Connor McDavid", "team": "EDM",
        "week_or_period": "current",
        "stats": {"g": 0.6, "a": 0.9, "pts": 1.5, "fpts": 6.5},
    })

    # Game + odds line
    upsert_game(session, {
        "id": "test_export_game",
        "sport": "nfl",
        "sport_key": "americanfootball_nfl",
        "home_team": "KC",
        "away_team": "BUF",
        "commence_time": datetime(2025, 9, 7, 20, 0, tzinfo=timezone.utc),
    })
    upsert_odds_line(session, {
        "game_id": "test_export_game",
        "bookmaker": "draftkings",
        "market_type": "h2h",
        "label": "KC",
        "price": -150,
        "point": None,
    })

    return session


class TestExcelExporter:
    def test_export_creates_file(self, populated_session, tmp_path):
        from export.excel_exporter import ExcelExporter
        exporter = ExcelExporter(populated_session)
        path = exporter.export(output_path=str(tmp_path / "test_export.xlsx"))
        assert os.path.exists(path)
        assert path.endswith(".xlsx")

    def test_sheet_names(self, populated_session, tmp_path):
        from openpyxl import load_workbook
        from export.excel_exporter import ExcelExporter
        exporter = ExcelExporter(populated_session)
        path = exporter.export(output_path=str(tmp_path / "sheets_test.xlsx"))
        wb = load_workbook(path)
        sheet_names = wb.sheetnames
        assert "NFL Projections" in sheet_names
        assert "MLB Projections" in sheet_names
        assert "NHL Projections" in sheet_names
        assert "NFL Odds" in sheet_names
        assert "Player Props" in sheet_names

    def test_nfl_projections_sheet_has_data(self, populated_session, tmp_path):
        from openpyxl import load_workbook
        from export.excel_exporter import ExcelExporter
        exporter = ExcelExporter(populated_session)
        path = exporter.export(output_path=str(tmp_path / "data_test.xlsx"))
        wb = load_workbook(path)
        ws = wb["NFL Projections"]
        # Header row + at least 2 data rows
        rows = list(ws.iter_rows(values_only=True))
        assert len(rows) >= 3

    def test_header_row_is_bold(self, populated_session, tmp_path):
        from openpyxl import load_workbook
        from export.excel_exporter import ExcelExporter
        exporter = ExcelExporter(populated_session)
        path = exporter.export(output_path=str(tmp_path / "bold_test.xlsx"))
        wb = load_workbook(path)
        ws = wb["NFL Projections"]
        first_cell = ws["A1"]
        assert first_cell.font.bold

    def test_empty_db_still_creates_file(self, session, tmp_path):
        from export.excel_exporter import ExcelExporter
        exporter = ExcelExporter(session)
        path = exporter.export(output_path=str(tmp_path / "empty_test.xlsx"))
        assert os.path.exists(path)
