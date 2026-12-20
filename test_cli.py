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
