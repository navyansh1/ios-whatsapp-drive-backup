"""Personal settings, kept outside the project so the code can be shared safely.

Stored in ~/Library/Application Support/WA Backup/settings.json
"""
import json
import os
from pathlib import Path

FOLDER = Path(os.environ.get("WA_SUPPORT") or Path.home() / "Library" / "Application Support" / "WA Backup")
FILE = FOLDER / "settings.json"
DEFAULTS = {
    "disk_image": "",                       # encrypted disk image that holds the archive
    "archive_volume": "/Volumes/WA Archive",  # where that image appears once opened
    "keychain_item": "WA Backup disk image",
    "drive_account": "",
    "firebase_project": "",
}


def load() -> dict:
    saved = json.loads(FILE.read_text()) if FILE.is_file() else {}
    return {**DEFAULTS, **saved}


def save(**changes) -> dict:
    values = {**load(), **changes}
    FOLDER.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(values, indent=2))
    return values
