# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

"""Tests for swimsql.py: how SwimSQL ends."""

import pytest

import swimsql


def stop_with(exception):
    """Return a stand-in for main() that stops at once with the exception."""

    def fake_main():
        raise exception

    return fake_main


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
