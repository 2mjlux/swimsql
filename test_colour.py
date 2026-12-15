# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

import io

import pytest

import colour


class FakeTerminal:
    """A stand-in for standard output that says it is a terminal."""

    def isatty(self):
        return True


# Painting
@pytest.mark.parametrize(
    "paint, code",
    [(colour.green, "32"), (colour.yellow, "33"), (colour.red, "31")],
)
def test_colour_on_wraps_text_in_codes(monkeypatch, paint, code):
    monkeypatch.setattr(colour, "enabled", True)
    assert paint("Selected") == f"\033[{code}mSelected\033[0m"


@pytest.mark.parametrize("paint", [colour.green, colour.yellow, colour.red])
def test_colour_off_returns_text_unchanged(monkeypatch, paint):
    monkeypatch.setattr(colour, "enabled", False)
    assert paint("Selected") == "Selected"


# Deciding whether to colour
def test_colour_wanted_on_a_terminal():
    assert colour.colour_wanted(FakeTerminal(), {}) is True


def test_no_colour_when_output_is_not_a_terminal():
    assert colour.colour_wanted(io.StringIO(), {}) is False


def test_no_colour_when_no_color_is_set():
    assert colour.colour_wanted(FakeTerminal(), {"NO_COLOR": "1"}) is False


def test_empty_no_color_is_ignored():
    assert colour.colour_wanted(FakeTerminal(), {"NO_COLOR": ""}) is True


def test_init_follows_colour_wanted(monkeypatch):
    monkeypatch.setattr(colour, "enabled", False)
    monkeypatch.setattr(colour.os, "name", "posix")
    monkeypatch.setattr(colour, "colour_wanted", lambda: True)
    colour.init()
    assert colour.enabled is True


def test_init_on_windows_stays_off_if_the_console_refuses(monkeypatch):
    monkeypatch.setattr(colour, "enabled", False)
    monkeypatch.setattr(colour.os, "name", "nt")
    monkeypatch.setattr(colour, "colour_wanted", lambda: True)
    monkeypatch.setattr(colour, "_enable_windows_colour", lambda: False)
    colour.init()
    assert colour.enabled is False
