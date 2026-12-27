"""The sign-in that starts in the Mac app's window, without contacting Google."""
import base64
import csv
import json
import re
import sys
from pathlib import Path

import pytest

MAC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MAC))
import drive_login  # noqa: E402
import keychain  # noqa: E402
import settings  # noqa: E402

START = {"client": "1-app", "code": "c", "verifier": "v", "redirect": "app:/signed-in"}


@pytest.fixture
def place(tmp_path, monkeypatch):
    kept, sent = {}, []
    monkeypatch.setattr(settings, "FOLDER", tmp_path)
    monkeypatch.setattr(settings, "FILE", tmp_path / "settings.json")
    monkeypatch.setattr(keychain, "read", lambda item: kept.get(item, ""))
    monkeypatch.setattr(keychain, "save", kept.__setitem__)
    who = base64.urlsafe_b64encode(json.dumps({"email": "a@example.com"}).encode()).decode().rstrip("=")
    answer = {"scope": "openid https://www.googleapis.com/auth/drive.file", "refresh_token": "r", "access_token": "t", "id_token": f"x.{who}.y"}
    monkeypatch.setattr(drive_login, "post", lambda url, form: sent.append(form) or answer)
    return kept, sent, answer


def test_sign_in_is_kept_and_needs_no_secret(place):
    kept, sent, _ = place
    assert drive_login.finish_in_app(START) == ""
    assert settings.load()["drive_account"] == "a@example.com" and kept[keychain.DRIVE_REFRESH_TOKEN] == "r"
    assert drive_login.access_token() == "t"
    assert sent[-1]["client_id"] == "1-app" and "client_secret" not in sent[-1]


def test_the_drive_box_has_to_be_ticked(place):
    kept, _, answer = place
    answer["scope"] = "openid email"
    assert "tick" in drive_login.finish_in_app(START) and not kept and not settings.load()["drive_account"]


def test_another_account_starts_with_new_folders(place):
    drive_login.finish_in_app(START)
    settings.save(drive_folders={"top": "1"}, drive_package={"index.json": "2"})
    drive_login.finish_in_app(START)
    assert settings.load()["drive_folders"] == {"top": "1"}
    settings.save(drive_account="b@example.com")
    drive_login.finish_in_app(START)
    assert not settings.load()["drive_folders"] and settings.load()["drive_package"] == {}


def test_every_message_has_a_translation():
    """Whatever the engine can say to the person must be in the app's table, in every language."""
    rows = list(csv.reader((MAC / "app" / "words.tsv").open(encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE))
    assert {len(row) for row in rows} == {8} and all(all(row) for row in rows)
    for row in rows:
        assert {tuple(sorted(re.findall(r"\{\d\}", text))) for text in row} == {tuple(sorted(re.findall(r"\{\d\}", row[0])))}, row[0]
    known = [re.sub(r"\\\{\d\\\}", ".+", re.escape(row[0])) for row in rows]
    said, inside = set(), {"Google Drive is connected.", "The backup password is set.", "There is no archive here yet."}       # the app acts on these, and does not show them
    for name in ("wa_backup.py", "phone_backup.py"):
        for text in re.findall(r"""(?:Problem|send|notify)\(\s*(?:"[a-z]+",\s*)?f?"([A-Z{][^"]+)\"""", (MAC / name).read_text()):
            said.add(re.sub(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", "7", text))
    missing = [text for text in said - inside if not text.startswith("Done.") and not any(re.fullmatch(pattern, text) for pattern in known)]
    assert len(said) > 20 and not missing, missing
