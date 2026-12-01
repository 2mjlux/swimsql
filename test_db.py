# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

# SwimSQL test suite
# Run with: pytest test_db.py -v

import hashlib
import pytest
import sqlite3
import tempfile
from pathlib import Path
import db


@pytest.fixture
def test_db(monkeypatch):
    """
    Create a temporary database for testing.
    Overrides DB_PATH so tests never touch the real database.
    Automatically deleted after each test.
    """
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        temp_path = Path(f.name)
    monkeypatch.setattr(db, "DB_PATH", temp_path)
    db.init_db()
    yield
    temp_path.unlink(missing_ok=True)


# --- Helpers to select individual (non-relay) disciplines ---

def individual_disciplines_metres():
    """
    Return only non-relay metres disciplines.
    Personal bests exclude relays, so tests must pick individual events.
    """
    return [d for d in db.list_disciplines_metres() if d["is_relay"] == 0]


def individual_disciplines_yards():
    """
    Return only non-relay yards disciplines.
    """
    return [d for d in db.list_disciplines_yards() if d["is_relay"] == 0]


# --- Time helper tests (no database needed) ---

def test_cs_to_time_seconds_only():
    assert db.cs_to_time(2874) == "28.74"


def test_cs_to_time_with_minutes():
    assert db.cs_to_time(6345) == "1:03.45"


def test_cs_to_time_zero():
    assert db.cs_to_time(0) == "00.00"


def test_cs_to_time_none():
    assert db.cs_to_time(None) == ""


def test_time_to_cs_seconds_only():
    assert db.time_to_cs("28.74") == 2874


def test_time_to_cs_with_minutes():
    assert db.time_to_cs("1:03.45") == 6345


def test_time_to_cs_invalid_format():
    with pytest.raises(ValueError):
        db.time_to_cs("abc")


def test_time_to_cs_invalid_centiseconds():
    with pytest.raises(ValueError):
        db.time_to_cs("28.7")


def test_time_to_cs_none():
    with pytest.raises(ValueError, match="Time cannot be None"):
        db.time_to_cs(None)


# --- Seeding tests ---

def test_pools_metres_seeded(test_db):
    pools = db.list_pools_metres()
    assert len(pools) == 3


def test_countries_seeded(test_db):
    countries = db.list_countries()
    assert len(countries) == 249


def test_countries_seeded_with_iso_code(test_db):
    countries = db.list_countries()
    germany = [c for c in countries if c["name"] == "Germany"]
    assert len(germany) == 1
    assert germany[0]["code"] == "DEU"


def test_disciplines_metres_seeded(test_db):
    disciplines = db.list_disciplines_metres()
    assert len(disciplines) > 0


def test_disciplines_yards_seeded(test_db):
    disciplines = db.list_disciplines_yards()
    assert len(disciplines) > 0


# --- CRUD tests ---

def test_add_and_list_meet(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    assert meet_id is not None
    meets = db.list_meets()
    assert len(meets) == 1
    assert meets[0]["name"] == "Test Meet"


def test_add_and_list_club(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    assert club_id is not None
    clubs = db.list_clubs()
    assert len(clubs) == 1
    assert clubs[0]["name"] == "Test Club"


def test_add_and_list_swimmer(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    assert swimmer_id is not None
    swimmers = db.list_swimmers()
    assert len(swimmers) == 1
    assert "Alice" in swimmers[0]["name"]


# --- Personal bests tests ---

def test_personal_best_returns_fastest(test_db):
    # set up prerequisites
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = individual_disciplines_metres()
    discipline_id = disciplines[0]["id"]
    # add two performances — second is faster
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id, 6345, "2026-01-01"
    )
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id, 6000, "2026-02-01"
    )
    # verify personal best is the faster time
    bests = db.get_personal_bests_metres(swimmer_id)
    assert len(bests) == 1
    assert bests[0]["best_cs"] == 6000


def test_relays_excluded_from_personal_bests_metres(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_metres()
    relay = [d for d in disciplines if d["is_relay"] == 1][0]
    individual = [d for d in disciplines if d["is_relay"] == 0][0]
    # a relay team result and an individual performance
    db.add_performance_metres(
        swimmer_id, meet_id, relay["id"], 15466, "2026-01-01"
    )
    db.add_performance_metres(
        swimmer_id, meet_id, individual["id"], 6345, "2026-01-01"
    )
    # only the individual discipline appears in personal bests
    bests = db.get_personal_bests_metres(swimmer_id)
    assert len(bests) == 1
    assert bests[0]["best_cs"] == 6345


def test_relays_excluded_from_personal_bests_yards(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_yards()
    relay = [d for d in disciplines if d["is_relay"] == 1][0]
    individual = [d for d in disciplines if d["is_relay"] == 0][0]
    # a relay team result and an individual performance
    db.add_performance_yards(
        swimmer_id, meet_id, relay["id"], 14200, "2026-01-01"
    )
    db.add_performance_yards(
        swimmer_id, meet_id, individual["id"], 5500, "2026-01-01"
    )
    # only the individual discipline appears in personal bests
    bests = db.get_personal_bests_yards(swimmer_id)
    assert len(bests) == 1
    assert bests[0]["best_cs"] == 5500


def test_relays_excluded_from_all_personal_bests_metres(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_metres()
    relay = [d for d in disciplines if d["is_relay"] == 1][0]
    individual = [d for d in disciplines if d["is_relay"] == 0][0]
    db.add_performance_metres(
        swimmer_id, meet_id, relay["id"], 15466, "2026-01-01"
    )
    db.add_performance_metres(
        swimmer_id, meet_id, individual["id"], 6345, "2026-01-01"
    )
    bests = db.get_all_personal_bests_metres()
    assert len(bests) == 1
    assert bests[0]["best_cs"] == 6345


def test_relays_excluded_from_all_personal_bests_yards(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_yards()
    relay = [d for d in disciplines if d["is_relay"] == 1][0]
    individual = [d for d in disciplines if d["is_relay"] == 0][0]
    db.add_performance_yards(
        swimmer_id, meet_id, relay["id"], 14200, "2026-01-01"
    )
    db.add_performance_yards(
        swimmer_id, meet_id, individual["id"], 5500, "2026-01-01"
    )
    bests = db.get_all_personal_bests_yards()
    assert len(bests) == 1
    assert bests[0]["best_cs"] == 5500


# --- Points tests ---

def test_add_performance_with_points(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_metres()
    discipline_id = disciplines[0]["id"]
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id, 6345, "2026-01-01",
        points=542
    )
    results = db.list_performances_metres(swimmer_id)
    assert len(results) == 1
    assert results[0]["points"] == 542


# --- Yards performance tests ---

def test_add_and_list_performance_yards(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_yards()
    discipline_id = disciplines[0]["id"]
    db.add_performance_yards(
        swimmer_id, meet_id, discipline_id, 5500, "2026-01-01",
        points=450
    )
    results = db.list_performances_yards(swimmer_id)
    assert len(results) == 1
    assert results[0]["time_cs"] == 5500
    assert results[0]["points"] == 450


def test_personal_best_yards_returns_fastest(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = individual_disciplines_yards()
    discipline_id = disciplines[0]["id"]
    db.add_performance_yards(
        swimmer_id, meet_id, discipline_id, 5500, "2026-01-01"
    )
    db.add_performance_yards(
        swimmer_id, meet_id, discipline_id, 5200, "2026-02-01"
    )
    bests = db.get_personal_bests_yards(swimmer_id)
    assert len(bests) == 1
    assert bests[0]["best_cs"] == 5200


# --- Relay fields tests ---

def test_add_performance_with_relay_fields(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_metres()
    discipline_id = disciplines[0]["id"]
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id, 6345, "2026-01-01",
        is_relay_leg=1, leg_number=1, is_mixed_mf=0
    )
    results = db.list_performances_metres(swimmer_id)
    assert len(results) == 1
    assert results[0]["time_cs"] == 6345


# --- get_performance_by_time tests ---

def test_get_performance_by_time_metres(test_db):
    countries = db.list_countries()
    country_id = countries[1]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_metres()
    discipline_id = disciplines[2]["id"]
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id, 6345, "2026-01-01",
        session="AM", notes="Test note"
    )
    results = db.get_performance_by_time_metres(
        swimmer_id, discipline_id, 6345
    )
    assert len(results) == 1
    assert results[0]["session"] == "AM"
    assert results[0]["notes"] == "Test note"


def test_personal_bests_empty(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    bests = db.get_personal_bests_metres(swimmer_id)
    assert len(bests) == 0


# --- Swimmer name tests ---

def test_swimmer_with_middle_name(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    db.add_swimmer(
        "Alice", "Marie", "Smith", "2010-01-01", "F", club_id, country_id
    )
    swimmers = db.list_swimmers()
    assert swimmers[0]["name"] == "Alice Marie Smith"


def test_swimmer_without_middle_name(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    swimmers = db.list_swimmers()
    assert swimmers[0]["name"] == "Alice Smith"


# --- Data integrity tests ---

def test_add_swimmer_invalid_club(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    with pytest.raises(Exception):
        db.add_swimmer(
            "Alice", None, "Smith", "2010-01-01", "F", 999, country_id
        )


def test_add_performance_invalid_swimmer(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_metres()
    discipline_id = disciplines[0]["id"]
    with pytest.raises(Exception):
        db.add_performance_metres(
            999, meet_id, discipline_id, 6345, "2026-01-01"
        )


# --- Year filter test ---

def test_list_performances_year_filter(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Andrew", None, "Smith", "2009-01-02", "M", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_metres()
    discipline_id = disciplines[0]["id"]
    # add two performances in different years
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id, 6345, "2025-01-01"
    )
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id, 6200, "2026-01-01"
    )
    # filter by 2026 — should return only one result
    results = db.list_performances_metres(swimmer_id, year=2026)
    assert len(results) == 1
    assert results[0]["date"] == "2026-01-01"


# --- Points tests ---

def test_performance_without_points_stores_none(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_metres()
    discipline_id = disciplines[0]["id"]
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id, 6345, "2026-01-01"
    )
    results = db.list_performances_metres(swimmer_id)
    assert len(results) == 1
    assert results[0]["points"] is None


# --- get_performance_by_time_yards test ---

def test_get_performance_by_time_yards(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_yards()
    discipline_id = disciplines[0]["id"]
    db.add_performance_yards(
        swimmer_id, meet_id, discipline_id, 5500, "2026-01-01",
        session="PM", notes="Test note yards"
    )
    results = db.get_performance_by_time_yards(
        swimmer_id, discipline_id, 5500
    )
    assert len(results) == 1
    assert results[0]["session"] == "PM"
    assert results[0]["notes"] == "Test note yards"


# --- list_all_performances tests ---

def test_list_all_performances_metres(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_metres()
    discipline_id = disciplines[0]["id"]
    # add two performances
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id, 6345, "2026-01-01"
    )
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id, 6200, "2026-02-01"
    )
    results = db.list_all_performances_metres()
    assert len(results) == 2
    # most recent first
    assert results[0]["date"] == "2026-02-01"
    assert results[1]["date"] == "2026-01-01"


def test_list_all_performances_yards(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_yards()
    discipline_id = disciplines[0]["id"]
    # add two performances
    db.add_performance_yards(
        swimmer_id, meet_id, discipline_id, 5500, "2026-01-01"
    )
    db.add_performance_yards(
        swimmer_id, meet_id, discipline_id, 5200, "2026-02-01"
    )
    results = db.list_all_performances_yards()
    assert len(results) == 2
    # most recent first
    assert results[0]["date"] == "2026-02-01"
    assert results[1]["date"] == "2026-01-01"


# --- Filter tests ---

def test_list_performances_metres_discipline_filter(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_metres()
    discipline_id_1 = disciplines[0]["id"]
    discipline_id_2 = disciplines[1]["id"]
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id_1, 6345, "2026-01-01"
    )
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id_2, 5000, "2026-01-01"
    )
    results = db.list_performances_metres(
        swimmer_id, discipline_metres_id=discipline_id_1
    )
    assert len(results) == 1
    assert results[0]["time_cs"] == 6345


def test_list_performances_yards_discipline_filter(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_yards()
    discipline_id_1 = disciplines[0]["id"]
    discipline_id_2 = disciplines[1]["id"]
    db.add_performance_yards(
        swimmer_id, meet_id, discipline_id_1, 5500, "2026-01-01"
    )
    db.add_performance_yards(
        swimmer_id, meet_id, discipline_id_2, 4800, "2026-01-01"
    )
    results = db.list_performances_yards(
        swimmer_id, discipline_yards_id=discipline_id_2
    )
    assert len(results) == 1
    assert results[0]["time_cs"] == 4800


def test_get_all_personal_bests_metres(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    # two different meets
    meet_id_1 = db.add_meet("Meet One", "2026-01-01", country_id)
    meet_id_2 = db.add_meet("Meet Two", "2026-02-01", country_id)
    disciplines = individual_disciplines_metres()
    discipline_id = disciplines[0]["id"]
    # slower time at first meet
    db.add_performance_metres(
        swimmer_id, meet_id_1, discipline_id, 6345, "2026-01-01"
    )
    # faster time at second meet
    db.add_performance_metres(
        swimmer_id, meet_id_2, discipline_id, 6200, "2026-02-01"
    )
    bests = db.get_all_personal_bests_metres()
    assert len(bests) == 1
    assert bests[0]["best_cs"] == 6200


def test_get_all_personal_bests_yards(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    # two different meets
    meet_id_1 = db.add_meet("Meet One", "2026-01-01", country_id)
    meet_id_2 = db.add_meet("Meet Two", "2026-02-01", country_id)
    disciplines = individual_disciplines_yards()
    discipline_id = disciplines[0]["id"]
    # faster time at first meet
    db.add_performance_yards(
        swimmer_id, meet_id_1, discipline_id, 5200, "2026-01-01"
    )
    # slower time at second meet
    db.add_performance_yards(
        swimmer_id, meet_id_2, discipline_id, 5500, "2026-02-01"
    )
    bests = db.get_all_personal_bests_yards()
    assert len(bests) == 1
    assert bests[0]["best_cs"] == 5200


def test_personal_best_duplicate_time(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id_1 = db.add_meet("Meet One", "2026-01-01", country_id)
    meet_id_2 = db.add_meet("Meet Two", "2026-02-01", country_id)
    disciplines = individual_disciplines_metres()
    discipline_id = disciplines[0]["id"]
    # same time at two different meets
    db.add_performance_metres(
        swimmer_id, meet_id_1, discipline_id, 6200, "2026-01-01"
    )
    db.add_performance_metres(
        swimmer_id, meet_id_2, discipline_id, 6200, "2026-02-01"
    )
    # personal best returns one entry
    bests = db.get_personal_bests_metres(swimmer_id)
    assert len(bests) == 1
    assert bests[0]["best_cs"] == 6200
    # get_performance_by_time returns both occurrences
    performances = db.get_performance_by_time_metres(
        swimmer_id, discipline_id, 6200
    )
    assert len(performances) == 2


def test_list_performances_yards_year_filter(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = db.list_disciplines_yards()
    discipline_id = disciplines[0]["id"]
    db.add_performance_yards(
        swimmer_id, meet_id, discipline_id, 5500, "2025-01-01"
    )
    db.add_performance_yards(
        swimmer_id, meet_id, discipline_id, 5200, "2026-01-01"
    )
    results = db.list_performances_yards(swimmer_id, year=2026)
    assert len(results) == 1
    assert results[0]["date"] == "2026-01-01"


def test_get_personal_bests_metres_discipline_filter(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = individual_disciplines_metres()
    discipline_id_1 = disciplines[0]["id"]
    discipline_id_2 = disciplines[1]["id"]
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id_1, 6345, "2026-01-01"
    )
    db.add_performance_metres(
        swimmer_id, meet_id, discipline_id_2, 5000, "2026-01-01"
    )
    bests = db.get_personal_bests_metres(
        swimmer_id, discipline_metres_id=discipline_id_1
    )
    assert len(bests) == 1
    assert bests[0]["best_cs"] == 6345


def test_get_personal_bests_yards_discipline_filter(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = individual_disciplines_yards()
    discipline_id_1 = disciplines[0]["id"]
    discipline_id_2 = disciplines[1]["id"]
    db.add_performance_yards(
        swimmer_id, meet_id, discipline_id_1, 5500, "2026-01-01"
    )
    db.add_performance_yards(
        swimmer_id, meet_id, discipline_id_2, 4800, "2026-01-01"
    )
    bests = db.get_personal_bests_yards(
        swimmer_id, discipline_yards_id=discipline_id_2
    )
    assert len(bests) == 1
    assert bests[0]["best_cs"] == 4800


def test_get_personal_bests_metres_pool_filter(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    # separate meet for each pool
    meet_id_1 = db.add_meet("SCM Meet", "2026-01-01", country_id)
    meet_id_2 = db.add_meet("LCM Meet", "2026-02-01", country_id)
    pools = db.list_pools_metres()
    pool_id_1 = pools[0]["id"]  # Short Course 25 Metres
    pool_id_2 = pools[1]["id"]  # Long Course 50 Metres
    disciplines = individual_disciplines_metres()
    disc_pool_1 = [d for d in disciplines if d["pool_id"] == pool_id_1][0]
    disc_pool_2 = [d for d in disciplines if d["pool_id"] == pool_id_2][0]
    db.add_performance_metres(
        swimmer_id, meet_id_1, disc_pool_1["id"], 6345, "2026-01-01"
    )
    db.add_performance_metres(
        swimmer_id, meet_id_2, disc_pool_2["id"], 6200, "2026-02-01"
    )
    # filter by pool 1 only
    bests = db.get_personal_bests_metres(swimmer_id, pool_id=pool_id_1)
    assert len(bests) == 1
    assert bests[0]["best_cs"] == 6345


# --- Update functions ---

def test_update_club(test_db):
    countries = db.list_countries()
    club_id = db.add_club("Old Name", countries[0]["id"])
    db.update_club(club_id, "New Name", countries[1]["id"])
    club = db.list_clubs()[0]
    assert club["id"] == club_id
    assert club["name"] == "New Name"
    assert club["country_id"] == countries[1]["id"]


def test_update_swimmer(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    other_club_id = db.add_club("Other Club", country_id)
    swimmer_id = db.add_swimmer(
        "Old", None, "Name", "2000-01-01", "M", club_id, country_id
    )
    db.update_swimmer(
        swimmer_id,
        "New",
        "Middle",
        "Surname",
        "1999-12-31",
        "F",
        other_club_id,
        countries[1]["id"],
    )
    swimmer = db.list_swimmers()[0]
    assert swimmer["first_name"] == "New"
    assert swimmer["middle_name"] == "Middle"
    assert swimmer["last_name"] == "Surname"
    assert swimmer["date_of_birth"] == "1999-12-31"
    assert swimmer["gender"] == "F"
    assert swimmer["club_id"] == other_club_id
    assert swimmer["country_id"] == countries[1]["id"]
    assert swimmer["name"] == "New Middle Surname"


def test_update_meet(test_db):
    countries = db.list_countries()
    meet_id = db.add_meet("Old Meet", "2026-01-01", countries[0]["id"])
    db.update_meet(
        meet_id,
        "New Meet",
        "2026-02-01",
        countries[1]["id"],
        "2026-02-03",
        "Barcelona",
        "updated notes",
    )
    meet = db.list_meets()[0]
    assert meet["name"] == "New Meet"
    assert meet["date_start"] == "2026-02-01"
    assert meet["date_end"] == "2026-02-03"
    assert meet["location"] == "Barcelona"
    assert meet["notes"] == "updated notes"
    assert meet["country_id"] == countries[1]["id"]


def test_update_performance_metres(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Test", None, "Swimmer", "2000-01-01", "M", club_id, country_id
    )
    meet_id = db.add_meet("First Meet", "2026-01-01", country_id)
    other_meet_id = db.add_meet("Second Meet", "2026-03-01", country_id)
    discipline_id = individual_disciplines_metres()[0]["id"]
    performance_id = db.add_performance_metres(
        swimmer_id, meet_id, discipline_id, 6345, "2026-01-01"
    )
    db.update_performance_metres(
        performance_id, other_meet_id, 6300, "2026-03-01", "PM", 700, "new notes"
    )
    performance = db.list_performances_metres(swimmer_id)[0]
    assert performance["meet_id"] == other_meet_id
    assert performance["time_cs"] == 6300
    assert performance["date"] == "2026-03-01"
    assert performance["session"] == "PM"
    assert performance["points"] == 700
    assert performance["notes"] == "new notes"


def test_update_performance_yards(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Test", None, "Swimmer", "2000-01-01", "M", club_id, country_id
    )
    meet_id = db.add_meet("First Meet", "2026-01-01", country_id)
    other_meet_id = db.add_meet("Second Meet", "2026-03-01", country_id)
    discipline_id = individual_disciplines_yards()[0]["id"]
    performance_id = db.add_performance_yards(
        swimmer_id, meet_id, discipline_id, 6345, "2026-01-01"
    )
    db.update_performance_yards(
        performance_id, other_meet_id, 6300, "2026-03-01", "AM", 500, "yards notes"
    )
    performance = db.list_performances_yards(swimmer_id)[0]
    assert performance["meet_id"] == other_meet_id
    assert performance["time_cs"] == 6300
    assert performance["date"] == "2026-03-01"
    assert performance["session"] == "AM"
    assert performance["points"] == 500
    assert performance["notes"] == "yards notes"


# --- Delete functions ---

def test_delete_club(test_db):
    countries = db.list_countries()
    club_id = db.add_club("Test Club", countries[0]["id"])
    assert len(db.list_clubs()) == 1
    db.delete_club(club_id)
    assert db.list_clubs() == []


def test_delete_swimmer(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Test", None, "Swimmer", "2000-01-01", "M", club_id, country_id
    )
    assert len(db.list_swimmers()) == 1
    db.delete_swimmer(swimmer_id)
    assert db.list_swimmers() == []


def test_delete_meet(test_db):
    countries = db.list_countries()
    meet_id = db.add_meet("Test Meet", "2026-01-01", countries[0]["id"])
    assert len(db.list_meets()) == 1
    db.delete_meet(meet_id)
    assert db.list_meets() == []


def test_delete_performance_metres(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Test", None, "Swimmer", "2000-01-01", "M", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = individual_disciplines_metres()
    first_id = db.add_performance_metres(
        swimmer_id, meet_id, disciplines[0]["id"], 6345, "2026-01-01"
    )
    db.add_performance_metres(
        swimmer_id, meet_id, disciplines[1]["id"], 3000, "2026-01-02"
    )
    assert len(db.list_performances_metres(swimmer_id)) == 2
    db.delete_performance_metres(first_id)
    remaining = db.list_performances_metres(swimmer_id)
    assert len(remaining) == 1
    assert remaining[0]["id"] != first_id


def test_delete_performance_yards(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Test", None, "Swimmer", "2000-01-01", "M", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    disciplines = individual_disciplines_yards()
    first_id = db.add_performance_yards(
        swimmer_id, meet_id, disciplines[0]["id"], 6345, "2026-01-01"
    )
    db.add_performance_yards(
        swimmer_id, meet_id, disciplines[1]["id"], 3000, "2026-01-02"
    )
    assert len(db.list_performances_yards(swimmer_id)) == 2
    db.delete_performance_yards(first_id)
    remaining = db.list_performances_yards(swimmer_id)
    assert len(remaining) == 1
    assert remaining[0]["id"] != first_id


# --- Delete guards ---

def test_delete_club_with_swimmers_raises(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    db.add_swimmer("Test", None, "Swimmer", "2000-01-01", "M", club_id, country_id)
    with pytest.raises(ValueError):
        db.delete_club(club_id)
    assert len(db.list_clubs()) == 1


def test_delete_swimmer_with_performances_raises(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Test", None, "Swimmer", "2000-01-01", "M", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    discipline_id = individual_disciplines_metres()[0]["id"]
    db.add_performance_metres(swimmer_id, meet_id, discipline_id, 6345, "2026-01-01")
    with pytest.raises(ValueError):
        db.delete_swimmer(swimmer_id)
    assert len(db.list_swimmers()) == 1


def test_delete_meet_with_performances_raises(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Test", None, "Swimmer", "2000-01-01", "M", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    discipline_id = individual_disciplines_metres()[0]["id"]
    db.add_performance_metres(swimmer_id, meet_id, discipline_id, 6345, "2026-01-01")
    with pytest.raises(ValueError):
        db.delete_meet(meet_id)
    assert len(db.list_meets()) == 1


# --- Count helpers ---

def test_count_swimmers_for_club(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    empty_club_id = db.add_club("Empty Club", country_id)
    assert db.count_swimmers_for_club(club_id) == 0
    db.add_swimmer("One", None, "Swimmer", "2000-01-01", "M", club_id, country_id)
    db.add_swimmer("Two", None, "Swimmer", "2001-01-01", "F", club_id, country_id)
    assert db.count_swimmers_for_club(club_id) == 2
    assert db.count_swimmers_for_club(empty_club_id) == 0


def test_count_performances_for_swimmer(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Test", None, "Swimmer", "2000-01-01", "M", club_id, country_id
    )
    other_id = db.add_swimmer(
        "Other", None, "Swimmer", "2001-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    metres_id = individual_disciplines_metres()[0]["id"]
    yards_id = individual_disciplines_yards()[0]["id"]
    assert db.count_performances_for_swimmer(swimmer_id) == 0
    db.add_performance_metres(swimmer_id, meet_id, metres_id, 6345, "2026-01-01")
    db.add_performance_yards(swimmer_id, meet_id, yards_id, 3000, "2026-01-02")
    assert db.count_performances_for_swimmer(swimmer_id) == 2
    assert db.count_performances_for_swimmer(other_id) == 0


def test_count_performances_for_meet(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Test", None, "Swimmer", "2000-01-01", "M", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    other_meet_id = db.add_meet("Other Meet", "2026-02-01", country_id)
    metres_id = individual_disciplines_metres()[0]["id"]
    yards_id = individual_disciplines_yards()[0]["id"]
    assert db.count_performances_for_meet(meet_id) == 0
    db.add_performance_metres(swimmer_id, meet_id, metres_id, 6345, "2026-01-01")
    db.add_performance_yards(swimmer_id, meet_id, yards_id, 3000, "2026-01-02")
    assert db.count_performances_for_meet(meet_id) == 2
    assert db.count_performances_for_meet(other_meet_id) == 0


# --- Database Initialisation ---

def test_init_db_is_idempotent(test_db):
    pools = len(db.list_pools_metres())
    countries = len(db.list_countries())
    metres = len(db.list_disciplines_metres())
    yards = len(db.list_disciplines_yards())
    db.init_db()
    assert len(db.list_pools_metres()) == pools
    assert len(db.list_countries()) == countries
    assert len(db.list_disciplines_metres()) == metres
    assert len(db.list_disciplines_yards()) == yards


# --- Schema version (#3) ---

def test_new_database_has_current_schema_version(test_db):
    assert db.get_schema_version(db.DB_PATH) == db.SCHEMA_VERSION


def test_missing_database_has_schema_version_zero(tmp_path):
    assert db.get_schema_version(tmp_path / "missing.db") == 0


def test_newer_database_is_refused_unchanged(test_db):
    # Stamp the database as one version newer than this code knows.
    conn = sqlite3.connect(db.DB_PATH)
    conn.execute(f"PRAGMA user_version = {db.SCHEMA_VERSION + 1}")
    conn.commit()
    conn.close()
    before = hashlib.sha256(db.DB_PATH.read_bytes()).hexdigest()
    with pytest.raises(db.DatabaseTooNewError):
        db.init_db()
    after = hashlib.sha256(db.DB_PATH.read_bytes()).hexdigest()
    assert after == before


# --- Backup (#3, #16) ---

def test_backup_is_identical_copy_in_chosen_folder(test_db, tmp_path):
    original = db.DB_PATH.read_bytes()
    backup_path = db.backup_database(tmp_path)
    assert backup_path.parent == tmp_path
    assert backup_path.name.endswith(f"_{db.DB_PATH.stem}_backup.db")
    assert backup_path.read_bytes() == original
    assert db.DB_PATH.read_bytes() == original


# --- Upgrade (#3) ---

def set_schema_version(version):
    """Stamp the test database with a schema version, bypassing db.py."""
    conn = sqlite3.connect(db.DB_PATH)
    conn.execute(f"PRAGMA user_version = {version}")
    conn.commit()
    conn.close()


@pytest.fixture
def old_db(tmp_path, monkeypatch):
    """
    A database as v1.1.0 left it: tables, seeded data, one club, and schema
    version 0. It lives in its own temporary folder, so backups made next to
    it are easy to find.
    """
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "swimsql.db")
    db.init_db()
    germany = [c for c in db.list_countries() if c["name"] == "Germany"][0]
    db.add_club("SC Test", germany["id"])
    set_schema_version(0)
    return tmp_path


def test_upgrade_steps_match_schema_version():
    assert len(db.UPGRADE_STEPS) == db.SCHEMA_VERSION


def test_new_database_gets_no_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "swimsql.db")
    backup_path = db.init_db()
    assert backup_path is None
    assert [f.name for f in tmp_path.iterdir()] == ["swimsql.db"]


def test_old_database_is_backed_up_and_upgraded(old_db):
    before = db.DB_PATH.read_bytes()
    backup_path = db.init_db()
    assert backup_path.parent == old_db
    assert backup_path.read_bytes() == before
    assert db.get_schema_version(db.DB_PATH) == db.SCHEMA_VERSION
    assert [c["name"] for c in db.list_clubs()] == ["SC Test"]
    assert len(db.list_countries()) == 249


def test_current_database_gets_no_backup(old_db):
    db.init_db()
    backup_path = db.init_db()
    assert backup_path is None
    assert len(list(old_db.iterdir())) == 2  # the database and one backup


def test_upgrade_runs_only_missing_steps_in_order(old_db, monkeypatch):
    calls = []
    steps = [lambda conn, n=n: calls.append(n) for n in (1, 2, 3)]
    monkeypatch.setattr(db, "UPGRADE_STEPS", steps)
    monkeypatch.setattr(db, "SCHEMA_VERSION", 3)
    set_schema_version(1)
    db.init_db()
    assert calls == [2, 3]
    assert db.get_schema_version(db.DB_PATH) == 3


def test_failed_upgrade_step_is_undone(old_db, monkeypatch):
    def good_step(conn):
        conn.execute("CREATE TABLE kept(id INTEGER)")

    def bad_step(conn):
        conn.execute("CREATE TABLE undone(id INTEGER)")
        conn.execute("DELETE FROM clubs")
        raise RuntimeError("step failed")

    monkeypatch.setattr(db, "UPGRADE_STEPS", [good_step, bad_step])
    monkeypatch.setattr(db, "SCHEMA_VERSION", 2)
    with pytest.raises(RuntimeError):
        db.init_db()
    conn = sqlite3.connect(db.DB_PATH)
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master")]
    conn.close()
    assert db.get_schema_version(db.DB_PATH) == 1
    assert "kept" in tables
    assert "undone" not in tables
    assert [c["name"] for c in db.list_clubs()] == ["SC Test"]
