# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

"""
Tests for cli.py. Only the parts with logic that can go wrong unnoticed are
tested here: decisions and side effects, such as which command opens a folder
or which file a backup creates. Menus, prompts and messages are checked by
running SwimSQL by hand.
"""

import subprocess

import pytest

import cli


# Opening a folder
@pytest.mark.parametrize(
    "platform, command", [("linux", "xdg-open"), ("darwin", "open")]
)
def test_open_folder_passes_the_path_as_one_argument(
    tmp_path, monkeypatch, platform, command
):
    folder = tmp_path / "SwimSQL Backups"
    calls = []
    monkeypatch.setattr(cli.sys, "platform", platform)
    monkeypatch.setattr(
        cli.subprocess, "run", lambda args, **kwargs: calls.append(args)
    )
    assert cli.open_folder(folder) is True
    assert calls == [[command, str(folder)]]  # the space stays inside one argument


def test_open_folder_on_windows_uses_startfile(tmp_path, monkeypatch):
    folder = tmp_path / "SwimSQL Backups"
    calls = []
    monkeypatch.setattr(cli.sys, "platform", "win32")
    # startfile exists only on Windows, so it is added here (raising=False)
    monkeypatch.setattr(cli.os, "startfile", calls.append, raising=False)
    assert cli.open_folder(folder) is True
    assert calls == [folder]


def test_open_folder_without_a_file_manager_returns_false(tmp_path, monkeypatch):
    def missing(args, **kwargs):
        raise FileNotFoundError(args[0])

    monkeypatch.setattr(cli.sys, "platform", "linux")
    monkeypatch.setattr(cli.subprocess, "run", missing)
    assert cli.open_folder(tmp_path) is False


def test_open_folder_returns_false_when_the_command_fails(tmp_path, monkeypatch):
    def fails(args, **kwargs):
        raise subprocess.CalledProcessError(4, args)

    monkeypatch.setattr(cli.sys, "platform", "linux")
    monkeypatch.setattr(cli.subprocess, "run", fails)
    assert cli.open_folder(tmp_path) is False


# Backing up from the menu
@pytest.fixture
def new_database(tmp_path, monkeypatch):
    """A new database in the test's temporary folder."""
    monkeypatch.setattr(cli.db, "DB_PATH", tmp_path / "swimsql.db")
    cli.db.init_db()


def test_back_up_now_saves_a_user_backup(new_database, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    cli.flow_back_up_now()
    backups = list(cli.db.BACKUP_FOLDER.iterdir())
    assert len(backups) == 1
    assert backups[0].name.endswith(f"_{cli.db.USER_BACKUP}.db")
    assert backups[0].read_bytes() == cli.db.DB_PATH.read_bytes()
    assert str(backups[0]) in capsys.readouterr().out


def test_back_up_now_opens_the_folder_on_yes(new_database, monkeypatch):
    opened = []
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    monkeypatch.setattr(cli, "open_folder", lambda folder: opened.append(folder))
    cli.flow_back_up_now()
    assert opened == [cli.db.BACKUP_FOLDER]


def test_unopened_folder_prints_its_path(monkeypatch, capsys):
    monkeypatch.setattr(cli, "open_folder", lambda folder: False)
    cli.show_backup_folder()
    assert cli.db.BACKUP_FOLDER.is_dir()  # created, e.g. on a new computer
    assert str(cli.db.BACKUP_FOLDER) in capsys.readouterr().out


# Restoring from the menu
def answers(monkeypatch, *replies):
    """Make input() return the given replies, one per question."""
    replies = iter(replies)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))


def club_names():
    return [club["name"] for club in cli.db.list_clubs()]


@pytest.fixture
def one_backup(new_database):
    """A backup with the club "Before Backup", then the club "After Backup"."""
    country_id = cli.db.list_countries()[0]["id"]
    cli.db.add_club("Before Backup", country_id)
    cli.db.backup_database(cli.db.USER_BACKUP)
    cli.db.add_club("After Backup", country_id)


def test_restore_without_backups_says_so(new_database, monkeypatch, capsys):
    answers(monkeypatch)  # no question may be asked
    cli.flow_restore_backup()
    assert "no backups" in capsys.readouterr().out


# The test runs twice, each time with one tuple as replies:
# ("0",): cancel in the list;
# ("1", "n"): choose backup 1, then answer "no" to "Restore this backup?".
@pytest.mark.parametrize("replies", [("0",), ("1", "n")])
def test_cancelled_restore_changes_nothing(one_backup, monkeypatch, replies):
    answers(monkeypatch, *replies)  # cancel in the list, or answer no
    cli.flow_restore_backup()
    assert club_names() == ["After Backup", "Before Backup"]


def test_confirmed_restore_brings_the_backup_back(one_backup, monkeypatch, capsys):
    answers(monkeypatch, "1", "y")
    cli.flow_restore_backup()
    assert club_names() == ["Before Backup"]
    [safety_copy] = [
        path for path in cli.db.list_backups() if "restore_backup" in path.name
    ]
    assert str(safety_copy) in capsys.readouterr().out


def test_refused_backup_shows_why(new_database, monkeypatch, capsys):
    (cli.db.backup_folder() / "other.db").write_bytes(b"hello, not a database")
    answers(monkeypatch, "1", "y")
    cli.flow_restore_backup()
    assert "not a SwimSQL database" in capsys.readouterr().out


# Medals when adding a performance
# Each tuple: the replies to "Medal won?" (and to the list), then the medal stored.
@pytest.mark.parametrize(
    "replies, medal",
    [
        (("n",), None),
        (("y", "1"), "gold"),
        (("y", "2"), "silver"),
        (("y", "3"), "bronze"),
        (("y", "0"), None),  # cancelled in the list: no medal
    ],
)
def test_prompt_medal_returns_the_value_to_store(monkeypatch, replies, medal):
    answers(monkeypatch, *replies)
    assert cli.prompt_medal(is_relay=False) == medal


@pytest.fixture
def swimmer_and_meet(new_database):
    """One swimmer, Anna Test, and one meet, Masters Open."""
    country_id = cli.db.list_countries()[0]["id"]
    club_id = cli.db.add_club("Test Club", country_id)
    cli.db.add_swimmer("Anna", None, "Test", "1970-03-04", "F", club_id, country_id)
    cli.db.add_meet("Masters Open", "2026-11-14", country_id)


@pytest.mark.parametrize("unit", ["Metres", "Yards"])
def test_added_performance_keeps_its_medal(swimmer_and_meet, monkeypatch, unit):
    """Guards against the add flow not passing the medal on, in either unit."""
    if unit == "Metres":
        disciplines = cli.db.list_disciplines_metres()
    else:
        disciplines = cli.db.list_disciplines_yards()
    individual = [d for d in disciplines if not d["is_relay"]][0]
    # skip the discipline menus: they are not what this test is about
    monkeypatch.setattr(cli, "select_discipline_metres", lambda: individual)
    monkeypatch.setattr(cli, "select_discipline_yards", lambda: individual)
    unit_choice = "1" if unit == "Metres" else "2"
    answers(
        monkeypatch,
        "anna",  # swimmer
        unit_choice,  # 1. Metres or 2. Yards
        "open",  # meet
        "",  # date: the meet's start date
        "n",  # no session
        "1:03.45",  # time
        "",  # no points
        "y",  # medal won
        "2",  # silver
        "",  # no notes
    )
    cli.flow_add_performance()
    if unit == "Metres":
        [performance] = cli.db.list_all_performances_metres()
    else:
        [performance] = cli.db.list_all_performances_yards()
    assert performance["medal"] == "silver"


# Medals when editing a performance
# Each tuple: the current medal, the replies, then the medal returned.
@pytest.mark.parametrize(
    "current, replies, medal",
    [
        ("gold", ("",), "gold"),  # Enter keeps the medal
        (None, ("",), None),  # Enter keeps no medal
        ("gold", ("none",), None),  # none removes it
        ("gold", ("SILVER",), "silver"),  # any case, stored in lowercase
        (None, ("Bronze",), "bronze"),
        ("gold", ("4th", "silver"), "silver"),  # refused, then asked again
    ],
)
def test_prompt_keep_medal_returns_the_value_to_store(
    monkeypatch, current, replies, medal
):
    answers(monkeypatch, *replies)
    assert cli.prompt_keep_medal(current) == medal


def test_prompt_keep_medal_names_what_was_typed(monkeypatch, capsys):
    answers(monkeypatch, "4TH", "")
    cli.prompt_keep_medal("gold")
    assert '"4TH" is not a medal.' in capsys.readouterr().out


@pytest.mark.parametrize("unit", ["Metres", "Yards"])
def test_edited_performance_gets_its_new_medal(swimmer_and_meet, monkeypatch, unit):
    """Guards against the edit flow not passing the new medal on, in either unit."""
    swimmer = cli.db.list_swimmers()[0]
    meet = cli.db.list_meets()[0]
    if unit == "Metres":
        individual = [d for d in cli.db.list_disciplines_metres() if not d["is_relay"]]
        cli.db.add_performance_metres(
            swimmer["id"], meet["id"], individual[0]["id"], 6345, "2026-11-14",
            medal="gold",
        )
    else:
        individual = [d for d in cli.db.list_disciplines_yards() if not d["is_relay"]]
        cli.db.add_performance_yards(
            swimmer["id"], meet["id"], individual[0]["id"], 5500, "2026-11-14",
            medal="gold",
        )
    unit_choice = "1" if unit == "Metres" else "2"
    answers(
        monkeypatch,
        "anna",  # swimmer
        unit_choice,  # 1. Metres or 2. Yards
        "2026",  # the swimmer's only performance
        "",  # keep the time
        "",  # keep the date
        "",  # keep no session
        "",  # keep no points
        "bronze",  # new medal
        "",  # keep no notes
        "",  # keep the meet
        "y",  # save
    )
    cli.flow_edit_performance()
    if unit == "Metres":
        [performance] = cli.db.list_all_performances_metres()
    else:
        [performance] = cli.db.list_all_performances_yards()
    assert performance["medal"] == "bronze"
    assert performance["time_cs"] == (6345 if unit == "Metres" else 5500)  # kept
