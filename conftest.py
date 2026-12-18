# Copyright (c) 2026 Michael JJ Martin (https://github.com/2mjlux)
# Licensed under the PolyForm Strict License 1.0.0.
# See the LICENSE file or https://polyformproject.org/licenses/strict/1.0.0

# Shared test setup: pytest reads this file before running any test file.

import pytest

import db


@pytest.fixture(autouse=True)
def backups_in_temporary_folder(tmp_path, monkeypatch):
    """
    Give every test its own backups folder inside its temporary folder, so no
    test can ever write into a real backups folder, even one that forgets to
    redirect it. The name contains a space, like the real folder's, so the
    tests also cover paths with spaces.
    """
    monkeypatch.setattr(db, "BACKUP_FOLDER", tmp_path / "SwimSQL Backups")
