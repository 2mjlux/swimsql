# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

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
