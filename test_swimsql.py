# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

"""Tests for swimsql.py: clearing the screen, and how SwimSQL ends."""

from datetime import datetime

import pytest

import swimsql


def stop_with(exception):
    """Return a stand-in for main() that stops at once with the exception."""

    def fake_main():
        raise exception

    return fake_main


@pytest.fixture(autouse=True)
def data_in_temporary_folder(tmp_path, monkeypatch):
    """Put the database, and so the error log, in the test's own folder."""
    monkeypatch.setattr(swimsql.db, "DB_PATH", tmp_path / "data" / "swimsql.db")


def press_enter(monkeypatch):
    """Make input() answer as if the user pressed Enter."""
    monkeypatch.setattr("builtins.input", lambda prompt="": "")


def crash(monkeypatch, message="test crash"):
    """Run SwimSQL with a main() that fails at once; return the exit code."""
    monkeypatch.setattr(swimsql, "main", stop_with(RuntimeError(message)))
    with pytest.raises(SystemExit) as exit_info:
        swimsql.run()
    return exit_info.value.code


# Leaving with a key press
@pytest.mark.parametrize("exception", [KeyboardInterrupt, EOFError])
def test_key_press_to_leave_says_goodbye(monkeypatch, capsys, exception):
    monkeypatch.setattr(swimsql, "main", stop_with(exception))
    swimsql.run()  # must not raise
    assert "Goodbye!" in capsys.readouterr().out


def test_exit_from_the_menu_is_not_caught(monkeypatch):
    # X in the menu ends SwimSQL with sys.exit(), which raises SystemExit
    monkeypatch.setattr(swimsql, "main", stop_with(SystemExit(0)))
    with pytest.raises(SystemExit):
        swimsql.run()


@pytest.mark.parametrize("exception", [KeyboardInterrupt, EOFError])
def test_key_press_to_leave_is_not_logged(monkeypatch, exception):
    monkeypatch.setattr(swimsql, "main", stop_with(exception))
    swimsql.run()
    assert not swimsql.error_log_path().exists()


# Crashing
def test_crash_is_logged_with_date_and_version(monkeypatch):
    press_enter(monkeypatch)
    crash(monkeypatch)
    log = swimsql.error_log_path().read_text(encoding="utf-8")
    today = datetime.now().strftime("%Y-%m-%d")
    assert f"=== {today}" in log
    assert f"SwimSQL {swimsql.VERSION}" in log
    assert "RuntimeError: test crash" in log  # the traceback's last line


def test_second_crash_is_added_to_the_log(monkeypatch):
    press_enter(monkeypatch)
    crash(monkeypatch, "first crash")
    crash(monkeypatch, "second crash")
    log = swimsql.error_log_path().read_text(encoding="utf-8")
    assert log.count("=== ") == 2
    assert "first crash" in log and "second crash" in log


def test_crash_message_shows_the_log_and_exits_with_1(monkeypatch, capsys):
    press_enter(monkeypatch)
    assert crash(monkeypatch) == 1
    out = capsys.readouterr().out
    assert "Your data is safe." in out
    assert str(swimsql.error_log_path()) in out


def test_crash_message_when_the_log_cannot_be_written(monkeypatch, capsys, tmp_path):
    # A file where the log's folder should be: the folder cannot be created
    (tmp_path / "data").write_text("not a folder")
    press_enter(monkeypatch)
    assert crash(monkeypatch) == 1
    assert "The details could not be saved." in capsys.readouterr().out


@pytest.mark.parametrize("system, command", [("nt", "cls"), ("posix", "clear")])
def test_clear_screen_uses_the_systems_command(monkeypatch, system, command):
    """Guards against using clear on Windows, where it does not exist."""
    commands = []
    monkeypatch.setattr(swimsql.os, "name", system)
    monkeypatch.setattr(swimsql.os, "system", commands.append)
    swimsql.clear_screen()
    assert commands == [command]
