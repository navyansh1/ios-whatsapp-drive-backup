"""The guided setup and the Drive sign-in, without touching any account."""
import base64
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import drive_login  # noqa: E402
import keychain  # noqa: E402
import settings  # noqa: E402


def answer(**extra):
    who = base64.urlsafe_b64encode(json.dumps({"email": "me@example.com"}).encode()).decode().rstrip("=")
    return {"id_token": f"a.{who}.c", "scope": "openid https://www.googleapis.com/auth/drive.file", "refresh_token": "key", **extra}


@pytest.fixture
def saved(monkeypatch, tmp_path):
    kept = {}
    monkeypatch.setattr(settings, "FOLDER", tmp_path)
    monkeypatch.setattr(settings, "FILE", tmp_path / "settings.json")
    settings.save(drive_account="me@example.com")
    monkeypatch.setattr(drive_login, "app_client", lambda: ("id", "secret"))
    monkeypatch.setattr(keychain, "save", kept.__setitem__)
    monkeypatch.setattr(keychain, "read", lambda item: kept.get(item, ""))
    return kept


def test_a_lasting_key_is_kept(saved, monkeypatch):
    monkeypatch.setattr(drive_login, "post", lambda *_: answer())
    assert drive_login.finish("code", "verifier") == ""
    assert saved[keychain.DRIVE_REFRESH_TOKEN] == "key"


def test_a_key_that_ends_after_a_week_is_refused(saved, monkeypatch):
    monkeypatch.setattr(drive_login, "post", lambda *_: answer(refresh_token_expires_in=604799))
    assert "Publish app" in drive_login.finish("code", "verifier")
    assert not saved


def test_another_google_account_is_refused(saved, monkeypatch):
    settings.save(drive_account="someone@example.com")
    monkeypatch.setattr(drive_login, "post", lambda *_: answer())
    assert "different Google account" in drive_login.finish("code", "verifier")
    assert not saved


def test_a_dry_run_changes_nothing(saved, monkeypatch, tmp_path, capsys):
    import setup
    settings.FILE.unlink()
    monkeypatch.setattr(setup, "DRY", True)
    monkeypatch.setattr(setup, "tools", lambda: None)
    monkeypatch.setattr(setup, "look", lambda *command: "me@example.com" if "account" in command else "")
    monkeypatch.setattr(setup.subprocess, "run", lambda *a, **k: pytest.fail("a dry run must not run anything"))
    assert setup.main() == 0
    assert not list(tmp_path.iterdir()) and not saved
    assert "All set." in capsys.readouterr().out
