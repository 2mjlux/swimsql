# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

# SwimSQL test suite
# Run with: pytest test_db.py -v

import hashlib
import os
import pytest
import re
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
    if temp_path.exists():
        os.remove(temp_path)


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


def test_personal_bests_empty(test_db):
    countries = db.list_countries()
    country_id = countries[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    bests = db.get_personal_bests_metres(swimmer_id)
    assert len(bests) == 0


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
        leg_number=1, is_mixed_mf=0
    )
    results = db.list_performances_metres(swimmer_id)
    assert len(results) == 1
    assert results[0]["time_cs"] == 6345
    assert results[0]["leg_number"] == 1


def test_relay_entry_with_team_time_only_metres(test_db):
    """Guards against the metres add function losing the team time or members."""
    country_id = db.list_countries()[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    relay = [d for d in db.list_disciplines_metres() if d["is_relay"] == 1][0]
    db.add_performance_metres(
        swimmer_id, meet_id, relay["id"], None, "2026-01-01",
        is_mixed_mf=1, team_time_cs=12530, team_members="Bea, Carla, Dina"
    )
    results = db.list_performances_metres(swimmer_id)
    assert len(results) == 1
    assert results[0]["time_cs"] is None
    assert results[0]["team_time_cs"] == 12530
    assert results[0]["team_members"] == "Bea, Carla, Dina"
    assert results[0]["is_mixed_mf"] == 1
    assert results[0]["is_relay"] == 1


def test_relay_entry_with_team_time_only_yards(test_db):
    """Guards against the yards add function losing the team time or members."""
    country_id = db.list_countries()[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    relay = [d for d in db.list_disciplines_yards() if d["is_relay"] == 1][0]
    db.add_performance_yards(
        swimmer_id, meet_id, relay["id"], None, "2026-01-01",
        is_mixed_mf=1, team_time_cs=10345, team_members="Bea, Carla, Dina"
    )
    results = db.list_performances_yards(swimmer_id)
    assert len(results) == 1
    assert results[0]["time_cs"] is None
    assert results[0]["team_time_cs"] == 10345
    assert results[0]["team_members"] == "Bea, Carla, Dina"
    assert results[0]["is_mixed_mf"] == 1
    assert results[0]["is_relay"] == 1


def test_entry_without_any_time_refused_metres(test_db):
    """Guards against a new metres table missing the CHECK rule."""
    country_id = db.list_countries()[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    relay = [d for d in db.list_disciplines_metres() if d["is_relay"] == 1][0]
    with pytest.raises(sqlite3.IntegrityError):
        db.add_performance_metres(
            swimmer_id, meet_id, relay["id"], None, "2026-01-01"
        )
    assert db.list_performances_metres(swimmer_id) == []


def test_entry_without_any_time_refused_yards(test_db):
    """Guards against a new yards table missing the CHECK rule."""
    country_id = db.list_countries()[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Alice", None, "Smith", "2010-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    relay = [d for d in db.list_disciplines_yards() if d["is_relay"] == 1][0]
    with pytest.raises(sqlite3.IntegrityError):
        db.add_performance_yards(
            swimmer_id, meet_id, relay["id"], None, "2026-01-01"
        )
    assert db.list_performances_yards(swimmer_id) == []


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
        performance_id, other_meet_id, 6300, "2026-03-01", "PM", 700, "new notes",
        None, 0, None, None, "gold"
    )
    performance = db.list_performances_metres(swimmer_id)[0]
    assert performance["meet_id"] == other_meet_id
    assert performance["time_cs"] == 6300
    assert performance["date"] == "2026-03-01"
    assert performance["session"] == "PM"
    assert performance["points"] == 700
    assert performance["notes"] == "new notes"
    assert performance["medal"] == "gold"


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
        performance_id, other_meet_id, 6300, "2026-03-01", "AM", 500, "yards notes",
        None, 0, None, None, "bronze"
    )
    performance = db.list_performances_yards(swimmer_id)[0]
    assert performance["meet_id"] == other_meet_id
    assert performance["time_cs"] == 6300
    assert performance["date"] == "2026-03-01"
    assert performance["session"] == "AM"
    assert performance["points"] == 500
    assert performance["notes"] == "yards notes"
    assert performance["medal"] == "bronze"


def relay_entry_with_team_time_only(unit):
    """Add a swimmer, a meet and a team-time-only relay entry; return their ids."""
    country_id = db.list_countries()[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Test", None, "Swimmer", "2000-01-01", "F", club_id, country_id
    )
    meet_id = db.add_meet("First Meet", "2026-01-01", country_id)
    if unit == "metres":
        relay = [d for d in db.list_disciplines_metres() if d["is_relay"] == 1][0]
        add = db.add_performance_metres
    else:
        relay = [d for d in db.list_disciplines_yards() if d["is_relay"] == 1][0]
        add = db.add_performance_yards
    performance_id = add(
        swimmer_id, meet_id, relay["id"], None, "2026-01-01", team_time_cs=12530
    )
    return swimmer_id, meet_id, performance_id


def test_update_relay_fields_metres(test_db):
    """Guards against the metres update losing or ignoring a relay detail."""
    swimmer_id, meet_id, performance_id = relay_entry_with_team_time_only("metres")
    db.update_performance_metres(
        performance_id, meet_id, 3112, "2026-01-01", "PM", 412, "final",
        2, 1, 12400, "Bea, Carla, Dina", "silver"
    )
    performance = db.list_performances_metres(swimmer_id)[0]
    assert performance["time_cs"] == 3112
    assert performance["leg_number"] == 2
    assert performance["is_mixed_mf"] == 1
    assert performance["team_time_cs"] == 12400
    assert performance["team_members"] == "Bea, Carla, Dina"
    assert performance["medal"] == "silver"


def test_update_relay_fields_yards(test_db):
    """Guards against the yards update losing or ignoring a relay detail."""
    swimmer_id, meet_id, performance_id = relay_entry_with_team_time_only("yards")
    db.update_performance_yards(
        performance_id, meet_id, 2512, "2026-01-01", "AM", None, None,
        4, 0, 10345, "Ann, Ben", "gold"
    )
    performance = db.list_performances_yards(swimmer_id)[0]
    assert performance["time_cs"] == 2512
    assert performance["leg_number"] == 4
    assert performance["is_mixed_mf"] == 0
    assert performance["team_time_cs"] == 10345
    assert performance["team_members"] == "Ann, Ben"
    assert performance["medal"] == "gold"


def test_update_without_any_time_refused(test_db):
    """Guards against an update removing both times (the CHECK rule)."""
    swimmer_id, meet_id, performance_id = relay_entry_with_team_time_only("metres")
    with pytest.raises(sqlite3.IntegrityError):
        db.update_performance_metres(
            performance_id, meet_id, None, "2026-01-01", None, None, None,
            None, 0, None, None, None
        )
    assert db.list_performances_metres(swimmer_id)[0]["team_time_cs"] == 12530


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


# --- Trial limit tests ---

def make_swimmer_and_meet():
    """Add a club, a swimmer and a meet; return (swimmer_id, meet_id)."""
    country_id = db.list_countries()[0]["id"]
    club_id = db.add_club("Test Club", country_id)
    swimmer_id = db.add_swimmer(
        "Test", None, "Swimmer", "2000-01-01", "M", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-01-01", country_id)
    return swimmer_id, meet_id


def test_count_performances_empty(test_db):
    assert db.count_performances() == 0


def test_count_performances_metres_yards_and_relay(test_db):
    """Guards against counting one table only, or leaving out relay entries."""
    swimmer_id, meet_id = make_swimmer_and_meet()
    metres_id = individual_disciplines_metres()[0]["id"]
    yards_id = individual_disciplines_yards()[0]["id"]
    relay_id = [d for d in db.list_disciplines_metres() if d["is_relay"] == 1][0]["id"]
    db.add_performance_metres(swimmer_id, meet_id, metres_id, 6345, "2026-01-01")
    db.add_performance_yards(swimmer_id, meet_id, yards_id, 3000, "2026-01-01")
    db.add_performance_metres(
        swimmer_id, meet_id, relay_id, None, "2026-01-01", team_time_cs=24420
    )
    assert db.count_performances() == 3


def test_add_below_trial_limit(test_db, monkeypatch):
    monkeypatch.setattr(db, "TRIAL_LIMIT", 2)
    swimmer_id, meet_id = make_swimmer_and_meet()
    metres_id = individual_disciplines_metres()[0]["id"]
    db.add_performance_metres(swimmer_id, meet_id, metres_id, 6345, "2026-01-01")
    db.add_performance_metres(swimmer_id, meet_id, metres_id, 6300, "2026-01-02")
    assert db.count_performances() == 2


def test_add_refused_at_trial_limit(test_db, monkeypatch):
    """Guards against adding beyond the limit in either table without a licence."""
    monkeypatch.setattr(db, "TRIAL_LIMIT", 2)
    swimmer_id, meet_id = make_swimmer_and_meet()
    metres_id = individual_disciplines_metres()[0]["id"]
    yards_id = individual_disciplines_yards()[0]["id"]
    db.add_performance_metres(swimmer_id, meet_id, metres_id, 6345, "2026-01-01")
    db.add_performance_yards(swimmer_id, meet_id, yards_id, 3000, "2026-01-01")
    assert db.trial_limit_reached()
    with pytest.raises(db.TrialLimitError):
        db.add_performance_metres(swimmer_id, meet_id, metres_id, 6300, "2026-01-02")
    with pytest.raises(db.TrialLimitError):
        db.add_performance_yards(swimmer_id, meet_id, yards_id, 2900, "2026-01-02")
    assert db.count_performances() == 2


def test_add_beyond_trial_limit_with_licence(test_db, monkeypatch):
    """Guards against the limit applying when a licence was found."""
    monkeypatch.setattr(db, "TRIAL_LIMIT", 2)
    monkeypatch.setattr(db, "licensed", True)
    swimmer_id, meet_id = make_swimmer_and_meet()
    metres_id = individual_disciplines_metres()[0]["id"]
    yards_id = individual_disciplines_yards()[0]["id"]
    db.add_performance_metres(swimmer_id, meet_id, metres_id, 6345, "2026-01-01")
    db.add_performance_metres(swimmer_id, meet_id, metres_id, 6300, "2026-01-02")
    db.add_performance_yards(swimmer_id, meet_id, yards_id, 3000, "2026-01-03")
    assert not db.trial_limit_reached()
    assert db.count_performances() == 3


def test_edit_and_delete_at_trial_limit(test_db, monkeypatch):
    """Guards against the limit blocking anything other than adding."""
    monkeypatch.setattr(db, "TRIAL_LIMIT", 2)
    swimmer_id, meet_id = make_swimmer_and_meet()
    metres_id = individual_disciplines_metres()[0]["id"]
    first_id = db.add_performance_metres(
        swimmer_id, meet_id, metres_id, 6345, "2026-01-01"
    )
    second_id = db.add_performance_metres(
        swimmer_id, meet_id, metres_id, 6300, "2026-01-02"
    )
    db.update_performance_metres(
        first_id, meet_id, 6200, "2026-01-01", None, None, "edited",
        None, 0, None, None, None,
    )
    db.delete_performance_metres(second_id)
    results = db.list_performances_metres(swimmer_id)
    assert [(r["time_cs"], r["notes"]) for r in results] == [(6200, "edited")]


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


# --- Schema version ---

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


# --- Backup ---

@pytest.mark.parametrize(
    "kind", [db.USER_BACKUP, db.UPGRADE_BACKUP, db.RESTORE_BACKUP]
)
def test_backup_is_identical_copy_in_backups_folder(test_db, kind):
    original = db.DB_PATH.read_bytes()
    backup_path = db.backup_database(kind)
    assert backup_path.parent == db.BACKUP_FOLDER
    # date (8 digits), time (6 digits), the database's name, the kind
    pattern = rf"\d{{8}}_\d{{6}}_{re.escape(db.DB_PATH.stem)}_{kind}\.db"
    assert re.fullmatch(pattern, backup_path.name)
    assert backup_path.read_bytes() == original
    assert db.DB_PATH.read_bytes() == original


def test_backup_folder_is_created_when_missing():
    assert not db.BACKUP_FOLDER.exists()
    assert db.backup_folder() == db.BACKUP_FOLDER
    assert db.BACKUP_FOLDER.is_dir()


# --- Upgrade ---

# Restore
def make_backup_file(name, content=b""):
    """Create a file in the backups folder and return its path."""
    path = db.backup_folder() / name
    path.write_bytes(content)
    return path


def club_names(path=None):
    """Names of the clubs in the database, or in the database file at path."""
    if path is None:
        return [club["name"] for club in db.list_clubs()]
    conn = sqlite3.connect(path)
    try:
        return [row[0] for row in conn.execute("SELECT name FROM clubs ORDER BY name")]
    finally:
        conn.close()


def test_list_backups_without_a_folder_is_empty():
    assert db.list_backups() == []


def test_list_backups_newest_first():
    older = make_backup_file("20261201_090000_swimsql_upgrade_backup.db")
    newer = make_backup_file("20261218_164700_swimsql_user_backup.db")
    assert db.list_backups() == [newer, older]


def test_renamed_backups_are_listed_too():
    renamed = make_backup_file("my copy.db")
    original = make_backup_file("20261218_164700_swimsql_user_backup.db")
    assert renamed in db.list_backups()
    assert original in db.list_backups()


def test_list_backups_ignores_files_that_are_not_db():
    make_backup_file("notes.txt")
    assert db.list_backups() == []


def test_check_backup_accepts_a_swimsql_backup(test_db):
    db.check_backup(db.backup_database(db.USER_BACKUP))  # raises nothing


@pytest.mark.parametrize("content", [b"", b"hello, not a database"])
def test_check_backup_refuses_a_file_that_is_not_a_database(content):
    path = make_backup_file("other.db", content)
    with pytest.raises(db.NotASwimSQLDatabaseError):
        db.check_backup(path)


def test_check_backup_refuses_another_programs_database():
    path = db.backup_folder() / "other.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE notes(text TEXT)")
    conn.close()
    with pytest.raises(db.NotASwimSQLDatabaseError):
        db.check_backup(path)


def test_check_backup_refuses_a_newer_version(test_db):
    path = db.backup_database(db.USER_BACKUP)
    conn = sqlite3.connect(path)
    conn.execute(f"PRAGMA user_version = {db.SCHEMA_VERSION + 1}")
    conn.commit()
    conn.close()
    with pytest.raises(db.DatabaseTooNewError):
        db.check_backup(path)


def test_restore_brings_back_the_backup_and_keeps_a_safety_copy(test_db):
    country_id = db.list_countries()[0]["id"]
    db.add_club("Before Backup", country_id)
    backup = db.backup_database(db.USER_BACKUP)
    db.add_club("After Backup", country_id)
    safety_copy = db.restore_database(backup)
    assert club_names() == ["Before Backup"]
    assert safety_copy.name.endswith(f"_{db.RESTORE_BACKUP}.db")
    assert club_names(safety_copy) == ["After Backup", "Before Backup"]
    assert not db.DB_PATH.with_name(db.DB_PATH.name + ".restoring").exists()


def test_refused_restore_changes_nothing(test_db):
    before = db.DB_PATH.read_bytes()
    path = make_backup_file("other.db", b"hello, not a database")
    with pytest.raises(db.NotASwimSQLDatabaseError):
        db.restore_database(path)
    assert db.DB_PATH.read_bytes() == before
    assert db.list_backups() == [path]  # no safety copy was made


def test_failed_copy_leaves_the_database_unchanged(test_db, monkeypatch):
    country_id = db.list_countries()[0]["id"]
    backup = db.backup_database(db.USER_BACKUP)
    db.add_club("Current Club", country_id)
    before = db.DB_PATH.read_bytes()
    real_copy = db.shutil.copy

    def copy_until_the_disk_is_full(source, destination):
        """Copy normally, except into the temporary file: stop halfway there."""
        if not str(destination).endswith(".restoring"):
            return real_copy(source, destination)  # the safety copy still works
        half = Path(source).read_bytes()[:1000]
        Path(destination).write_bytes(half)
        raise OSError("No space left on device")

    monkeypatch.setattr(db.shutil, "copy", copy_until_the_disk_is_full)
    with pytest.raises(OSError):
        db.restore_database(backup)
    assert db.DB_PATH.read_bytes() == before  # the database is untouched
    assert not db.DB_PATH.with_name(db.DB_PATH.name + ".restoring").exists()


def test_restore_upgrades_an_older_backup_at_once(old_db):
    old_backup = make_backup_file(
        "20261201_090000_swimsql_user_backup.db", db.DB_PATH.read_bytes()
    )
    db.init_db()  # the current database is upgraded, as at startup
    db.restore_database(old_backup)
    assert db.get_schema_version(db.DB_PATH) == db.SCHEMA_VERSION
    assert club_names() == ["SC Test"]


def set_schema_version(version):
    """Stamp the test database with a schema version, bypassing db.py."""
    conn = sqlite3.connect(db.DB_PATH)
    conn.execute(f"PRAGMA user_version = {version}")
    conn.commit()
    conn.close()


# Performance tables as v1.1.0 created them (schema versions 0 and 1). Apart
# from these two tables and the discipline names (make_long_discipline_names()),
# nothing has changed since, so a current database with both put back is a
# faithful old database.
V1_PERFORMANCES_SQL = """
    CREATE TABLE performances_{unit}(
        id INTEGER PRIMARY KEY,
        swimmer_id INTEGER NOT NULL,
        meet_id INTEGER NOT NULL,
        discipline_{unit}_id INTEGER NOT NULL,
        time_cs INTEGER NOT NULL,
        date TEXT NOT NULL,
        session TEXT,
        is_relay_leg INTEGER NOT NULL DEFAULT 0,
        leg_number INTEGER,
        is_mixed_mf INTEGER NOT NULL DEFAULT 0,
        points INTEGER,
        notes TEXT,
        FOREIGN KEY(swimmer_id) REFERENCES swimmers(id),
        FOREIGN KEY(meet_id) REFERENCES meets(id),
        FOREIGN KEY(discipline_{unit}_id) REFERENCES disciplines_{unit}(id)
    )
"""


def make_v1_performance_tables():
    """Replace both performance tables with their v1.1.0 shape, empty."""
    conn = sqlite3.connect(db.DB_PATH)
    for unit in ("metres", "yards"):
        conn.execute(f"DROP TABLE performances_{unit}")
        conn.execute(V1_PERFORMANCES_SQL.format(unit=unit))
    conn.commit()
    conn.close()


def make_v3_performance_tables():
    """
    Replace both performance tables with their shape in versions 2 and 3,
    empty: the shape before the medal column.
    """
    conn = sqlite3.connect(db.DB_PATH)
    for unit in ("metres", "yards"):
        table = f"performances_{unit}"
        conn.execute(f"DROP TABLE {table}")
        conn.execute(db._PERFORMANCES_V2_SQL.format(table=table, unit=unit))
    conn.commit()
    conn.close()


def make_long_discipline_names():
    """
    Give the individual metres disciplines their names from before version 3,
    with the pool's full name, e.g. "100m Freestyle (Short Course 25 Metres)".
    """
    conn = sqlite3.connect(db.DB_PATH)
    conn.execute("""
        UPDATE disciplines_metres
        SET name = distance || 'm ' || stroke || ' ('
            || (SELECT name FROM pools WHERE pools.id = disciplines_metres.pool_id)
            || ')'
        WHERE is_relay = 0
    """)
    conn.commit()
    conn.close()


@pytest.fixture
def old_db(tmp_path, monkeypatch):
    """
    A database as v1.1.0 left it: tables, seeded data, one club, and schema
    version 0. It lives in its own temporary folder; its backups go to the
    test's own backups folder (see conftest.py).
    """
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "swimsql.db")
    db.init_db()
    germany = [c for c in db.list_countries() if c["name"] == "Germany"][0]
    db.add_club("SC Test", germany["id"])
    make_v1_performance_tables()
    make_long_discipline_names()
    set_schema_version(0)
    return tmp_path


def test_upgrade_steps_match_schema_version():
    assert len(db.UPGRADE_STEPS) == db.SCHEMA_VERSION


def test_new_database_gets_no_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "swimsql.db")
    backup_path = db.init_db()
    assert backup_path is None
    assert [f.name for f in tmp_path.iterdir()] == ["swimsql.db"]
    assert not db.BACKUP_FOLDER.exists()


def test_old_database_is_backed_up_and_upgraded(old_db):
    before = db.DB_PATH.read_bytes()
    backup_path = db.init_db()
    assert backup_path.parent == db.BACKUP_FOLDER
    assert backup_path.name.endswith(f"_{db.UPGRADE_BACKUP}.db")
    assert backup_path.read_bytes() == before
    assert db.get_schema_version(db.DB_PATH) == db.SCHEMA_VERSION
    assert [c["name"] for c in db.list_clubs()] == ["SC Test"]
    assert len(db.list_countries()) == 249


def test_current_database_gets_no_backup(old_db):
    db.init_db()
    backup_path = db.init_db()
    assert backup_path is None
    assert len(list(db.BACKUP_FOLDER.iterdir())) == 1  # from the first upgrade only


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


# --- Upgrade to version 2: relays as one entry ---

@pytest.fixture
def v1_db(tmp_path, monkeypatch):
    """
    A version 1 database with two swimmers and two meets, and the ids of two
    metres relays, a yards relay and an individual metres discipline.
    Performances are added with add_v1_performance(); by default for the first
    swimmer at the first meet.
    """
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "swimsql.db")
    db.init_db()
    country_id = db.list_countries()[0]["id"]
    club_id = db.add_club("SC Test", country_id)
    swimmer_id = db.add_swimmer(
        "Anna", None, "Test", "2012-03-04", "F", club_id, country_id
    )
    other_swimmer_id = db.add_swimmer(
        "Bea", None, "Test", "2012-05-06", "F", club_id, country_id
    )
    meet_id = db.add_meet("Test Meet", "2026-05-30", country_id)
    other_meet_id = db.add_meet("Other Meet", "2026-05-30", country_id)
    relays_metres = [d for d in db.list_disciplines_metres() if d["is_relay"] == 1]
    make_v1_performance_tables()
    make_long_discipline_names()
    set_schema_version(1)
    return {
        "swimmer": swimmer_id,
        "other_swimmer": other_swimmer_id,
        "meet": meet_id,
        "other_meet": other_meet_id,
        "relay_metres": relays_metres[0]["id"],
        "other_relay_metres": relays_metres[1]["id"],
        "relay_yards": [
            d for d in db.list_disciplines_yards() if d["is_relay"] == 1
        ][0]["id"],
        "individual_metres": individual_disciplines_metres()[0]["id"],
    }


def add_v1_performance(ids, unit, discipline, time_cs, is_relay_leg=0,
                       leg_number=None, is_mixed_mf=0, points=None, notes=None,
                       date="2026-05-30", session=None, swimmer="swimmer",
                       meet="meet"):
    """Insert a performance into a version 1 table, bypassing db.py."""
    conn = sqlite3.connect(db.DB_PATH)
    cursor = conn.execute(
        f"""INSERT INTO performances_{unit} (swimmer_id, meet_id,
        discipline_{unit}_id, time_cs, date, session, is_relay_leg, leg_number,
        is_mixed_mf, points, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (ids[swimmer], ids[meet], ids[discipline], time_cs, date, session,
         is_relay_leg, leg_number, is_mixed_mf, points, notes),
    )
    conn.commit()
    conn.close()
    return cursor.lastrowid


def read_performances(unit):
    """Return all rows of performances_<unit> as dictionaries, by id."""
    conn = sqlite3.connect(db.DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(f"SELECT * FROM performances_{unit} ORDER BY id")
    result = [dict(row) for row in rows]
    conn.close()
    return result


def test_upgrade_2_merges_relay_pair(v1_db):
    """A team result and its leg become one entry: team points win, notes are
    joined leg first, and the is_relay_leg column is gone."""
    add_v1_performance(v1_db, "metres", "relay_metres", 12530,
                       points=412, notes="club record")
    leg_id = add_v1_performance(v1_db, "metres", "relay_metres", 3112,
                                is_relay_leg=1, leg_number=2, is_mixed_mf=1,
                                points=398, notes="best split")
    db.init_db()
    rows = read_performances("metres")
    assert len(rows) == 1
    entry = rows[0]
    assert entry["id"] == leg_id
    assert entry["time_cs"] == 3112
    assert entry["leg_number"] == 2
    assert entry["is_mixed_mf"] == 1
    assert entry["team_time_cs"] == 12530
    assert entry["points"] == 412  # the team's points, as on the result sheet
    assert entry["notes"] == "best split / club record"
    assert "is_relay_leg" not in entry


def test_upgrade_2_merge_keeps_leg_points_and_single_note(v1_db):
    """Guards against losing the leg's points or note when the team result has
    none."""
    add_v1_performance(v1_db, "metres", "relay_metres", 12530)
    add_v1_performance(v1_db, "metres", "relay_metres", 3112, is_relay_leg=1,
                       leg_number=2, points=398, notes="best split")
    db.init_db()
    entry = read_performances("metres")[0]
    assert entry["points"] == 398
    assert entry["notes"] == "best split"


def test_upgrade_2_merges_relay_pair_yards(v1_db):
    """Guards against upgrading only the metres table."""
    add_v1_performance(v1_db, "yards", "relay_yards", 10345)
    add_v1_performance(v1_db, "yards", "relay_yards", 2512, is_relay_leg=1,
                       leg_number=4)
    db.init_db()
    rows = read_performances("yards")
    assert len(rows) == 1
    assert rows[0]["time_cs"] == 2512
    assert rows[0]["team_time_cs"] == 10345


def test_upgrade_2_unpaired_team_result_gets_team_time(v1_db):
    """Guards against a team result keeping its time in the leg-time column."""
    add_v1_performance(v1_db, "metres", "relay_metres", 12530, notes="final")
    db.init_db()
    rows = read_performances("metres")
    assert len(rows) == 1
    assert rows[0]["time_cs"] is None
    assert rows[0]["team_time_cs"] == 12530
    assert rows[0]["notes"] == "final"


def test_upgrade_2_unpaired_leg_keeps_leg_time(v1_db):
    """Guards against a leg on its own losing its leg time."""
    add_v1_performance(v1_db, "metres", "relay_metres", 3112, is_relay_leg=1,
                       leg_number=1)
    db.init_db()
    rows = read_performances("metres")
    assert len(rows) == 1
    assert rows[0]["time_cs"] == 3112
    assert rows[0]["team_time_cs"] is None


def test_upgrade_2_ambiguous_group_not_merged(v1_db):
    """Guards against merging when one team result has two legs."""
    add_v1_performance(v1_db, "metres", "relay_metres", 12530)
    add_v1_performance(v1_db, "metres", "relay_metres", 3112, is_relay_leg=1,
                       leg_number=1)
    add_v1_performance(v1_db, "metres", "relay_metres", 3150, is_relay_leg=1,
                       leg_number=3)
    db.init_db()
    rows = read_performances("metres")
    assert len(rows) == 3
    assert [r["time_cs"] for r in rows] == [None, 3112, 3150]
    assert [r["team_time_cs"] for r in rows] == [12530, None, None]


def assert_not_merged(rows):
    """A team result and a leg that must stay two entries, each unchanged."""
    assert len(rows) == 2
    assert [r["time_cs"] for r in rows] == [None, 3112]
    assert [r["team_time_cs"] for r in rows] == [12530, None]


# The merge groups relay entries by swimmer, meet, discipline, date and session.
# The next five tests (test_upgrade_2_different_...) each change exactly one of
# these values between a team result and a leg and check that nothing is
# merged; together they prove that the grouping uses every value. Keep all
# five: each one is the only test that notices if its value is dropped from the
# grouping.
# These are ordinary tests. Mutation testing (planting a mistake in a copy of
# db.py and checking that a test fails) is done by hand and is not part of
# this file.

def test_upgrade_2_different_session_not_merged(v1_db):
    """Guards against a grouping that ignores the session."""
    add_v1_performance(v1_db, "metres", "relay_metres", 12530, session="AM")
    add_v1_performance(v1_db, "metres", "relay_metres", 3112, is_relay_leg=1,
                       leg_number=1, session="PM")
    db.init_db()
    assert_not_merged(read_performances("metres"))


def test_upgrade_2_different_swimmer_not_merged(v1_db):
    """Guards against a grouping that ignores the swimmer."""
    add_v1_performance(v1_db, "metres", "relay_metres", 12530,
                       swimmer="other_swimmer")
    add_v1_performance(v1_db, "metres", "relay_metres", 3112, is_relay_leg=1,
                       leg_number=2)
    db.init_db()
    assert_not_merged(read_performances("metres"))


def test_upgrade_2_different_meet_not_merged(v1_db):
    """Guards against a grouping that ignores the meet."""
    add_v1_performance(v1_db, "metres", "relay_metres", 12530, meet="other_meet")
    add_v1_performance(v1_db, "metres", "relay_metres", 3112, is_relay_leg=1,
                       leg_number=2)
    db.init_db()
    assert_not_merged(read_performances("metres"))


def test_upgrade_2_different_discipline_not_merged(v1_db):
    """Guards against a grouping that ignores the discipline."""
    add_v1_performance(v1_db, "metres", "other_relay_metres", 12530)
    add_v1_performance(v1_db, "metres", "relay_metres", 3112, is_relay_leg=1,
                       leg_number=2)
    db.init_db()
    assert_not_merged(read_performances("metres"))


def test_upgrade_2_different_date_not_merged(v1_db):
    """Guards against a grouping that ignores the date."""
    add_v1_performance(v1_db, "metres", "relay_metres", 12530, date="2026-05-31")
    add_v1_performance(v1_db, "metres", "relay_metres", 3112, is_relay_leg=1,
                       leg_number=2)
    db.init_db()
    assert_not_merged(read_performances("metres"))


def test_upgrade_2_two_team_results_not_merged(v1_db):
    """Guards against merging when one leg has two team results."""
    add_v1_performance(v1_db, "metres", "relay_metres", 12530)
    add_v1_performance(v1_db, "metres", "relay_metres", 12601)
    add_v1_performance(v1_db, "metres", "relay_metres", 3112, is_relay_leg=1,
                       leg_number=2)
    db.init_db()
    rows = read_performances("metres")
    assert len(rows) == 3
    assert [r["time_cs"] for r in rows] == [None, None, 3112]
    assert [r["team_time_cs"] for r in rows] == [12530, 12601, None]


def test_upgrade_2_merged_pair_without_notes_has_no_notes(v1_db):
    """Guards against storing an empty text instead of no notes."""
    add_v1_performance(v1_db, "metres", "relay_metres", 12530)
    add_v1_performance(v1_db, "metres", "relay_metres", 3112, is_relay_leg=1,
                       leg_number=2)
    db.init_db()
    rows = read_performances("metres")
    assert len(rows) == 1
    assert rows[0]["notes"] is None


def test_upgrade_2_individual_swim_unchanged(v1_db):
    """Guards against the rebuild changing individual swims."""
    add_v1_performance(v1_db, "metres", "individual_metres", 6345, points=500)
    db.init_db()
    rows = read_performances("metres")
    assert rows[0]["time_cs"] == 6345
    assert rows[0]["team_time_cs"] is None
    assert rows[0]["points"] == 500


def test_upgraded_tables_match_new_tables(v1_db, tmp_path, monkeypatch):
    """Guards against upgraded and newly created tables having different columns."""
    db.init_db()
    conn = sqlite3.connect(db.DB_PATH)
    upgraded = {
        unit: conn.execute(f"PRAGMA table_info(performances_{unit})").fetchall()
        for unit in ("metres", "yards")
    }
    conn.close()
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "new.db")
    db.init_db()
    conn = sqlite3.connect(db.DB_PATH)
    for unit in ("metres", "yards"):
        new = conn.execute(f"PRAGMA table_info(performances_{unit})").fetchall()
        assert new == upgraded[unit]
    conn.close()


def test_upgraded_table_refuses_entry_without_any_time(v1_db):
    """Guards against the rebuilt table missing the CHECK rule."""
    db.init_db()
    with pytest.raises(sqlite3.IntegrityError):
        db.add_performance_metres(
            v1_db["swimmer"], v1_db["meet"], v1_db["relay_metres"], None,
            "2026-05-30"
        )
    assert read_performances("metres") == []


def test_failed_upgrade_2_leaves_old_tables(v1_db, monkeypatch):
    """Guards against a failure halfway through step 2 leaving a half-upgraded
    database: everything must be undone, version 1 kept."""
    add_v1_performance(v1_db, "metres", "relay_metres", 12530)
    add_v1_performance(v1_db, "metres", "relay_metres", 3112, is_relay_leg=1,
                       leg_number=2)

    def fail_on_yards(conn, unit):
        if unit == "yards":  # the metres table is already rebuilt by then
            raise RuntimeError("step failed")

    monkeypatch.setattr(db, "_merge_relay_pairs_v2", fail_on_yards)
    with pytest.raises(RuntimeError):
        db.init_db()
    assert db.get_schema_version(db.DB_PATH) == 1
    rows = read_performances("metres")
    assert [(r["time_cs"], r["is_relay_leg"]) for r in rows] == [
        (12530, 0),
        (3112, 1),
    ]
    assert "team_time_cs" not in rows[0]
    conn = sqlite3.connect(db.DB_PATH)
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master")]
    conn.close()
    assert "performances_metres_new" not in tables
    assert "performances_yards_new" not in tables


# --- Upgrade to version 3: pool length in discipline names ---

def test_new_database_names_show_pool_length(test_db):
    """Guards against seeding the pool's full name instead of its length."""
    names = [d["name"] for d in db.list_disciplines_metres()]
    assert "100m Freestyle (25m)" in names
    assert "100m Freestyle (50m)" in names
    assert "100m Freestyle (33m)" in names
    assert [n for n in names if "Course" in n] == []
    assert "4x100m Freestyle Relay" in names


def test_upgrade_3_gives_names_of_new_database(tmp_path, monkeypatch):
    """
    Guards against an upgrade that gives names other than a new database's:
    relay names changed as well (they must stay as they are), the pool's full
    name instead of its length, or new databases still seeded with the old names.
    """
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "swimsql.db")
    db.init_db()
    new_names = [(d["id"], d["name"]) for d in db.list_disciplines_metres()]
    make_long_discipline_names()
    make_v3_performance_tables()  # without the medal column from version 4
    set_schema_version(2)
    db.init_db()
    upgraded_names = [(d["id"], d["name"]) for d in db.list_disciplines_metres()]
    assert sorted(upgraded_names) == sorted(new_names)


# --- Medals ---

def add_with_medal(unit, medal):
    """
    Add an individual performance with the given medal, in metres or yards.
    Return the swimmer's id.
    """
    swimmer_id, meet_id = make_swimmer_and_meet()
    if unit == "metres":
        discipline_id = individual_disciplines_metres()[0]["id"]
        db.add_performance_metres(
            swimmer_id, meet_id, discipline_id, 6345, "2026-01-01", medal=medal
        )
    else:
        discipline_id = individual_disciplines_yards()[0]["id"]
        db.add_performance_yards(
            swimmer_id, meet_id, discipline_id, 5500, "2026-01-01", medal=medal
        )
    return swimmer_id


def list_both_ways(unit, swimmer_id):
    """Return one swimmer's performances and everyone's, in metres or yards."""
    if unit == "metres":
        return (
            db.list_performances_metres(swimmer_id),
            db.list_all_performances_metres(),
        )
    return db.list_performances_yards(swimmer_id), db.list_all_performances_yards()


@pytest.mark.parametrize("unit", ["metres", "yards"])
@pytest.mark.parametrize("medal", db.MEDALS)
def test_medal_is_stored_and_listed(test_db, unit, medal):
    """Guards against an add function or a listing leaving out the medal."""
    swimmer_id = add_with_medal(unit, medal)
    one_swimmer, everyone = list_both_ways(unit, swimmer_id)
    assert one_swimmer[0]["medal"] == medal
    assert everyone[0]["medal"] == medal


@pytest.mark.parametrize("unit", ["metres", "yards"])
def test_performance_without_medal_stores_none(test_db, unit):
    swimmer_id = add_with_medal(unit, None)
    one_swimmer, everyone = list_both_ways(unit, swimmer_id)
    assert one_swimmer[0]["medal"] is None
    assert everyone[0]["medal"] is None


@pytest.mark.parametrize("unit", ["metres", "yards"])
@pytest.mark.parametrize("medal", ["Gold", "4th", ""])
def test_other_medal_values_refused(test_db, unit, medal):
    """
    Guards against a table accepting a value that is not one of MEDALS, such as
    a capitalised name, or an empty text instead of None.
    """
    with pytest.raises(sqlite3.IntegrityError):
        add_with_medal(unit, medal)
    assert db.count_performances() == 0


def update_medal(unit, swimmer_id, medal):
    """Change only the medal of the swimmer's one performance."""
    one_swimmer, everyone = list_both_ways(unit, swimmer_id)
    p = one_swimmer[0]
    if unit == "metres":
        update = db.update_performance_metres
    else:
        update = db.update_performance_yards
    update(
        p["id"], p["meet_id"], p["time_cs"], p["date"], p["session"], p["points"],
        p["notes"], p["leg_number"], p["is_mixed_mf"], p["team_time_cs"],
        p["team_members"], medal,
    )


@pytest.mark.parametrize("unit", ["metres", "yards"])
def test_update_changes_and_removes_medal(test_db, unit):
    swimmer_id = add_with_medal(unit, "gold")
    update_medal(unit, swimmer_id, "silver")
    assert list_both_ways(unit, swimmer_id)[0][0]["medal"] == "silver"
    update_medal(unit, swimmer_id, None)
    assert list_both_ways(unit, swimmer_id)[0][0]["medal"] is None


@pytest.mark.parametrize("unit", ["metres", "yards"])
def test_update_refuses_other_medal_values(test_db, unit):
    """Guards against the CHECK rule applying only when adding."""
    swimmer_id = add_with_medal(unit, "gold")
    with pytest.raises(sqlite3.IntegrityError):
        update_medal(unit, swimmer_id, "Silver")
    assert list_both_ways(unit, swimmer_id)[0][0]["medal"] == "gold"


# --- Upgrade to version 4: medals ---

@pytest.fixture
def v3_db(tmp_path, monkeypatch):
    """
    A version 3 database with one performance in metres and one in yards,
    added bypassing db.py. Returns the swimmer's id.
    """
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "swimsql.db")
    db.init_db()
    swimmer_id, meet_id = make_swimmer_and_meet()
    metres_id = individual_disciplines_metres()[0]["id"]
    yards_id = individual_disciplines_yards()[0]["id"]
    make_v3_performance_tables()
    set_schema_version(3)
    conn = sqlite3.connect(db.DB_PATH)
    conn.execute(
        "INSERT INTO performances_metres (swimmer_id, meet_id, "
        "discipline_metres_id, time_cs, date) VALUES (?, ?, ?, ?, ?)",
        (swimmer_id, meet_id, metres_id, 6345, "2026-01-01"),
    )
    conn.execute(
        "INSERT INTO performances_yards (swimmer_id, meet_id, "
        "discipline_yards_id, time_cs, date) VALUES (?, ?, ?, ?, ?)",
        (swimmer_id, meet_id, yards_id, 5500, "2026-01-01"),
    )
    conn.commit()
    conn.close()
    return swimmer_id


def test_upgrade_4_keeps_performances_without_medal(v3_db):
    db.init_db()
    metres = db.list_performances_metres(v3_db)
    yards = db.list_performances_yards(v3_db)
    assert [(r["time_cs"], r["medal"]) for r in metres] == [(6345, None)]
    assert [(r["time_cs"], r["medal"]) for r in yards] == [(5500, None)]


@pytest.mark.parametrize("unit", ["metres", "yards"])
def test_upgraded_table_takes_medals_and_refuses_other_values(v3_db, unit):
    """Guards against the upgrade step adding the column without its CHECK rule."""
    db.init_db()
    swimmer_id = add_with_medal(unit, "gold")
    one_swimmer, everyone = list_both_ways(unit, swimmer_id)
    assert one_swimmer[0]["medal"] == "gold"
    with pytest.raises(sqlite3.IntegrityError):
        add_with_medal(unit, "Gold")
