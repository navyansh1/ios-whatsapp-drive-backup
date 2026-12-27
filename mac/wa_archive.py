"""The permanent archive: one SQLite file plus media, stored once per content fingerprint.

Add-only. Merging a newer backup can add messages, fill in media and mark edits, but it never
removes a message or a file, even when the phone no longer has it.
"""
import hashlib
import json
import secrets
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from packs import Packs, Place
from wa_reader import Stored, WhatsAppBackup, same_name

SCHEMA = """
CREATE TABLE IF NOT EXISTS chats(
  jid TEXT PRIMARY KEY, name TEXT, is_group INTEGER, archived INTEGER, picture TEXT);
CREATE TABLE IF NOT EXISTS people(jid TEXT PRIMARY KEY, name TEXT);
CREATE TABLE IF NOT EXISTS media(
  sha TEXT PRIMARY KEY, ext TEXT, mime TEXT, size INTEGER, md5 TEXT, added REAL,
  drive_id TEXT, verified REAL, pack INTEGER, start INTEGER);
CREATE TABLE IF NOT EXISTS messages(
  chat TEXT, mid TEXT, from_me INTEGER, ts REAL, sort REAL, sender TEXT, kind TEXT, text TEXT,
  reply_to TEXT, starred INTEGER, edited INTEGER, revoked INTEGER DEFAULT 0,
  media TEXT, media_name TEXT, media_size INTEGER, duration INTEGER, lat REAL, lon REAL,
  extra TEXT, rev INTEGER, PRIMARY KEY(chat, mid, from_me));
CREATE INDEX IF NOT EXISTS messages_order ON messages(chat, ts, sort);
CREATE INDEX IF NOT EXISTS messages_media ON messages(media);
CREATE INDEX IF NOT EXISTS messages_rev ON messages(rev);
CREATE TABLE IF NOT EXISTS loose(sha TEXT PRIMARY KEY, chat TEXT);
CREATE TABLE IF NOT EXISTS copies(sha TEXT PRIMARY KEY, pdf TEXT);
CREATE TABLE IF NOT EXISTS about(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS runs(rev INTEGER PRIMARY KEY, started REAL, finished REAL, report TEXT);
"""

HOLD_CHUNKS = 64                 # files up to 64 MB are held in memory until we know they are new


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
        self.packs = Packs(self.folder / "media")
        self.db = sqlite3.connect(self.folder / "archive.db")
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.execute("PRAGMA cache_size = -64000")
        self.db.executescript(SCHEMA)
        # A name of its own, so files made from two different archives can never be mistaken for each other.
        # Archives from before this was added keep an empty one, because their files are already named.
        old = self.db.execute("SELECT 1 FROM runs LIMIT 1").fetchone()
        self.db.execute("INSERT OR IGNORE INTO about VALUES('id', ?)", ("" if old else secrets.token_hex(3) + "-",))
        self.db.commit()
        self.id: str = self.db.execute("SELECT value FROM about WHERE key = 'id'").fetchone()[0]

    def close(self):
        self.save()
        self.packs.close()
        self.db.close()

    def save(self):
        self.packs.flush()               # content first, so the records never point at nothing
        self.db.commit()

    def media(self, sha: str) -> Stored:
        row = self.db.execute("SELECT pack, start, size FROM media WHERE sha = ?", (sha,)).fetchone()
        return self.stored(row)

    def stored(self, row) -> Stored:
        return Stored(self.packs.path(row["pack"]), start=row["start"], length=row["size"])

    def store_file(self, source: Stored | Path, ext: str, mime: str, report: Report) -> str:
        """Copy a file in under its fingerprint. The same content is only ever stored once."""
        sha, md5, held, place = hashlib.sha256(), hashlib.md5(), [], None
        for chunk in (source if isinstance(source, Stored) else Stored(source)).chunks():
            sha.update(chunk)
            md5.update(chunk)
            held.append(chunk)
            if len(held) == HOLD_CHUNKS or place:        # large: write it out as it comes
                if not place:
                    self.packs.begin()
                    place = True
                for piece in held:
                    self.packs.write(piece)
                held = []
        digest = sha.hexdigest()
        if self.db.execute("SELECT 1 FROM media WHERE sha = ?", (digest,)).fetchone():
            return digest
        where: Place = self.packs.finish() if place else self.packs.add(b"".join(held))
        self.db.execute("""INSERT INTO media(sha, ext, mime, size, md5, added, pack, start)
                           VALUES(?,?,?,?,?,?,?,?)""",
                        (digest, ext, mime, where.length, md5.hexdigest(), time.time(), where.pack, where.start))
        report.new_files += 1
        report.new_bytes += where.length
        return digest

    def merge(self, backup: WhatsAppBackup, progress=lambda done, total: None, on_save=lambda: None) -> Report:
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
                self.save()
                on_save()
                progress(report.seen, total)
        # Files no message shows any more, such as leftovers of deleted messages. Kept, because all is kept.
        for count, (chat, ext, stored) in enumerate(backup.loose_files(), 1):
            sha = self.store_file(stored, ext, "", report)
            self.db.execute("INSERT OR IGNORE INTO loose VALUES(?, ?)", (sha, chat))
            if count % 500 == 0:
                self.save()
                on_save()
        for jid in senders - {""}:
            self.db.execute("INSERT INTO people VALUES(?,?) ON CONFLICT(jid) DO UPDATE SET name = excluded.name",
                            (jid, backup.name_of(jid)))
        self.db.execute("UPDATE runs SET finished = ?, report = ? WHERE rev = ?",
                        (time.time(), json.dumps(report.__dict__), rev))
        self.save()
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
            name = m.media.name if m.media else ""
            if name and name != old["media_name"]:
                updates["media_name"] = name
            if name and not m.text and same_name(old["text"], name):
                updates["text"] = ""             # earlier versions kept a file's name as if it were a caption
            if old["kind"] == "other" and m.kind != "other":
                updates["kind"] = m.kind         # a newer version of this tool knows the type
            if int(m.edited) != old["edited"] and m.edited:
                updates["edited"] = 1
            extra = json.dumps(m.extra) if m.extra else ""
            if extra and extra != (old["extra"] or ""):
                updates["extra"] = extra         # reactions and votes keep changing for a while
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
