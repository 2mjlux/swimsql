# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

# Tests for export.py: each export is written to a file, read back, and checked
# column by column.

import pytest
from odf import teletype
from odf.opendocument import load
from odf.table import Table, TableCell, TableRow
from openpyxl import load_workbook

import db
import export


@pytest.fixture
def medal_database(tmp_path, monkeypatch):
    """
    A database with two performances in metres, one with a gold medal and one
    without, and one performance in yards with a bronze medal.
    """
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "swimsql.db")
    db.init_db()
    country_id = db.list_countries()[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Anna", None, "Test", "1970-03-04", "F", club_id, country_id
    )
    meet_id = db.add_meet("Masters Open", "2026-11-14", country_id)
    metres = [d for d in db.list_disciplines_metres() if not d["is_relay"]][0]
    yards = [d for d in db.list_disciplines_yards() if not d["is_relay"]][0]
    db.add_performance_metres(
        swimmer_id, meet_id, metres["id"], 6345, "2026-11-14", medal="gold"
    )
    db.add_performance_metres(swimmer_id, meet_id, metres["id"], 6400, "2026-11-15")
    db.add_performance_yards(
        swimmer_id, meet_id, yards["id"], 5500, "2026-11-14", medal="bronze"
    )


def read_ods(path):
    """Return the sheets of an ODS file: {name: rows, each a list of texts}."""
    sheets = {}
    for table in load(path).spreadsheet.getElementsByType(Table):
        sheets[table.getAttribute("name")] = [
            [teletype.extractText(cell) for cell in row.getElementsByType(TableCell)]
            for row in table.getElementsByType(TableRow)
        ]
    return sheets


def read_xlsx(path):
    """
    Return the sheets of an XLSX file: {name: rows, each a list of texts}. An
    empty cell reads back as None, so it is turned into an empty text, as in ODS.
    """
    workbook = load_workbook(path)
    return {
        sheet.title: [
            ["" if value is None else str(value) for value in row]
            for row in sheet.iter_rows(values_only=True)
        ]
        for sheet in workbook.worksheets
    }


@pytest.mark.parametrize("file_format", ["ods", "xlsx"])
def test_performance_sheets_show_the_medal(medal_database, tmp_path, file_format):
    """
    Guards against a performance sheet without its Medal column, or with the
    medal under the wrong header, in either file format.
    """
    path = tmp_path / f"export.{file_format}"
    if file_format == "ods":
        export.export_ods(path)
        sheets = read_ods(path)
    else:
        export.export_xlsx(path)
        sheets = read_xlsx(path)
    for name, medals in [
        ("Performances Metres", {"Gold", ""}),
        ("Performances Yards", {"Bronze"}),
    ]:
        header, *rows = sheets[name]
        assert all(len(row) == len(header) for row in rows)
        assert header.index("Medal") == header.index("Team Time") + 1
        column = header.index("Medal")
        assert {row[column] for row in rows} == medals
