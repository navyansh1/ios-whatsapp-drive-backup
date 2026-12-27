"""The permanent archive: one SQLite file plus media stored by content fingerprint.

Add-only. Merging a newer backup can add messages, fill in media and mark edits, but it never
removes a message or a file, even when the phone no longer has it.
"""
import hashlib
import json
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from wa_reader import Stored, WhatsAppBackup

SCHEMA = """
CREATE TABLE IF NOT EXISTS chats(
  jid TEXT PRIMARY KEY, name TEXT, is_group INTEGER, archived INTEGER, picture TEXT);
CREATE TABLE IF NOT EXISTS people(jid TEXT PRIMARY KEY, name TEXT);
CREATE TABLE IF NOT EXISTS media(
  sha TEXT PRIMARY KEY, ext TEXT, mime TEXT, size INTEGER, md5 TEXT, added REAL,
  drive_id TEXT, verified REAL);
CREATE TABLE IF NOT EXISTS messages(
  chat TEXT, mid TEXT, from_me INTEGER, ts REAL, sort REAL, sender TEXT, kind TEXT, text TEXT,
  reply_to TEXT, starred INTEGER, edited INTEGER, revoked INTEGER DEFAULT 0,
  media TEXT, media_name TEXT, media_size INTEGER, duration INTEGER, lat REAL, lon REAL,
  extra TEXT, rev INTEGER, PRIMARY KEY(chat, mid, from_me));
CREATE INDEX IF NOT EXISTS messages_order ON messages(chat, ts, sort);
CREATE INDEX IF NOT EXISTS messages_media ON messages(media);
CREATE INDEX IF NOT EXISTS messages_rev ON messages(rev);
CREATE TABLE IF NOT EXISTS runs(rev INTEGER PRIMARY KEY, started REAL, finished REAL, report TEXT);
"""


@dataclass
class Report:
    seen: int = 0
    new_messages: int = 0
    changed_messages: int = 0
    new_files: int = 0
    new_bytes: int = 0
    media_missing_on_phone: int = 0


class Archive:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.media_folder = self.folder / "media"
        self.media_folder.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.folder / "archive.db")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def media_path(self, sha: str, ext: str) -> Path:
        return self.media_folder / sha[:2] / (f"{sha}.{ext}" if ext else sha)

    def store_file(self, source: Stored | Path, ext: str, mime: str, report: Report) -> str:
        """Copy a file in under its fingerprint. The same content is only ever stored once."""
        sha, md5 = hashlib.sha256(), hashlib.md5()

        def watch(chunk):
            sha.update(chunk)
            md5.update(chunk)

        partial = self.media_folder / "incoming.partial"
        size = (source if isinstance(source, Stored) else Stored(source)).copy_to(partial, watch)
        digest = sha.hexdigest()
        if self.db.execute("SELECT 1 FROM media WHERE sha = ?", (digest,)).fetchone():
            partial.unlink()
            return digest
        target = self.media_path(digest, ext)
        target.parent.mkdir(exist_ok=True)
        if partial.stat().st_size != size:
            raise OSError("The disk did not keep the whole file. Is it full?")
        os.replace(partial, target)      # a file under its final name is always complete
        self.db.execute("INSERT INTO media(sha, ext, mime, size, md5, added) VALUES(?,?,?,?,?,?)",
                        (digest, ext, mime, size, md5.hexdigest(), time.time()))
        report.new_files += 1
        report.new_bytes += size
        return digest

    def merge(self, backup: WhatsAppBackup, progress=lambda done, total: None) -> Report:
        report = Report()
        rev = (self.db.execute("SELECT max(rev) FROM runs").fetchone()[0] or 0) + 1
        self.db.execute("INSERT INTO runs(rev, started) VALUES(?, ?)", (rev, time.time()))
        for chat in backup.chats():
            picture = self.store_file(chat.picture, "jpg", "image/jpeg", report) if chat.picture else None
            self.db.execute("""
                INSERT INTO chats VALUES(?,?,?,?,?) ON CONFLICT(jid) DO UPDATE SET
                  name = CASE WHEN excluded.name <> '' THEN excluded.name ELSE name END,
                  archived = excluded.archived, picture = coalesce(excluded.picture, picture)""",
                            (chat.jid, chat.name, chat.group, chat.archived, picture))
        total, senders = backup.message_count(), set()
        for message in backup.messages():
            report.seen += 1
            senders.add(message.sender)
            self._merge_message(message, rev, report)
            if report.seen % 2000 == 0:
                self.db.commit()
                progress(report.seen, total)
        for jid in senders - {""}:
            self.db.execute("INSERT INTO people VALUES(?,?) ON CONFLICT(jid) DO UPDATE SET name = excluded.name",
                            (jid, backup.name_of(jid)))
        self.db.execute("UPDATE runs SET finished = ?, report = ? WHERE rev = ?",
                        (time.time(), json.dumps(report.__dict__), rev))
        self.db.commit()
        progress(total, total)
        return report

    def _merge_message(self, m, rev: int, report: Report):
        key = (m.chat, m.mid, int(m.from_me))
        old = self.db.execute(
            "SELECT * FROM messages WHERE chat = ? AND mid = ? AND from_me = ?", key).fetchone()
        sha = old["media"] if old else None
        if m.media and m.media.path and not sha:
            sha = self.store_file(m.media.path, m.media.ext, m.media.mime, report)
        elif m.media and not m.media.path and not sha and m.kind != "location":
            report.media_missing_on_phone += 1

        if old is None:
            media = m.media
            self.db.execute(f"INSERT INTO messages VALUES({','.join('?' * 20)})", (
                *key, m.ts, m.sort, m.sender, m.kind, m.text, m.reply_to, int(m.starred), int(m.edited),
                int(m.kind == "deleted"), sha, media.name if media else "", media.size if media else 0,
                media.duration if media else 0, media.lat if media else None, media.lon if media else None,
                json.dumps(m.extra) if m.extra else "", rev))
            report.new_messages += 1
            return

        updates = {}
        if sha != old["media"]:
            updates["media"] = sha
        if m.kind == "deleted" and old["kind"] != "deleted":
            updates["revoked"] = 1           # deleted for everyone later: keep what we archived
        elif m.kind != "deleted":
            if m.text and m.text != old["text"]:
                updates["text"] = m.text
            if int(m.edited) != old["edited"] and m.edited:
                updates["edited"] = 1
            if int(m.starred) != old["starred"]:
                updates["starred"] = int(m.starred)
        if old["revoked"] and updates.get("revoked"):
            del updates["revoked"]
        if updates:
            updates["rev"] = rev
            columns = ", ".join(f"{name} = ?" for name in updates)
            self.db.execute(f"UPDATE messages SET {columns} WHERE chat = ? AND mid = ? AND from_me = ?",
                            (*updates.values(), *key))
            report.changed_messages += 1
