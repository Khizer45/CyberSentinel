"""Operator CLI: idempotent administrator bootstrap used by the container entrypoint."""

from __future__ import annotations

import argparse
import io
from typing import Any

import pytest

from app import cli
from app.core.config import Settings
from app.core.errors import UnprocessableError
from app.db.session import Database
from app.repositories import users as user_repo


def _args(**overrides: Any) -> argparse.Namespace:
    values = {"email": "Owner@Example.org", "display_name": "Owner", "password_stdin": True, "if_missing": True}
    values.update(overrides)
    return argparse.Namespace(**values)


def test_create_admin_if_missing_is_idempotent(monkeypatch: pytest.MonkeyPatch, settings: Settings, database: Database) -> None:
    monkeypatch.setattr(cli, "_database", lambda _settings: database)
    monkeypatch.setattr("sys.stdin", io.StringIO("Correct-horse-42-battery\n"))
    assert cli.cmd_create_admin(_args(), settings) == 0
    with database.session() as session:
        assert user_repo.get_by_email(session, "owner@example.org") is not None

    # Second start: the account exists, so no password is read or validated.
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert cli.cmd_create_admin(_args(), settings) == 0
    # Without --if-missing an existing account is an error.
    monkeypatch.setattr("sys.stdin", io.StringIO("Correct-horse-42-battery\n"))
    assert cli.cmd_create_admin(_args(if_missing=False), settings) == 1


def test_create_admin_rejects_weak_password(monkeypatch: pytest.MonkeyPatch, settings: Settings, database: Database) -> None:
    monkeypatch.setattr(cli, "_database", lambda _settings: database)
    monkeypatch.setattr("sys.stdin", io.StringIO("short\n"))
    with pytest.raises(UnprocessableError):
        cli.cmd_create_admin(_args(), settings)
