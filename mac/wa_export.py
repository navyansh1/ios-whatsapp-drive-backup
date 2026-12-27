"""Build the package the phone app downloads from the archive.

  index.json          what is in the package and which revision it is
  chats-<rev>.db.gz   every chat as a ready-made SQLite database with a search index
  thumbs-<n>.pack     many small thumbnails joined together, so the phone fetches few files

The search index is built here on the Mac, so the phone has nothing to compute on first open.
"""
import gzip
import hashlib
import io
import json
import re
import shutil
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageOps

import office
from wa_archive import Archive
from wa_reader import Stored

THUMB_SIDE = 320
PACK_BYTES = 6_000_000
LINK = re.compile(r"https?://[^\s<>\"]+")
VISUAL = ("image", "video", "gif", "sticker")

PHONE_SCHEMA = """
PRAGMA page_size = 8192;
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE chats(id INTEGER PRIMARY KEY, jid TEXT UNIQUE, name TEXT, is_group INTEGER, archived INTEGER,
  picture INTEGER, last_ts REAL, last_text TEXT, last_kind TEXT, last_from_me INTEGER, last_sender TEXT,
  total INTEGER, first_ts REAL);
CREATE TABLE people(id INTEGER PRIMARY KEY, jid TEXT UNIQUE, name TEXT);
CREATE TABLE media(id INTEGER PRIMARY KEY, sha TEXT UNIQUE, ext TEXT, mime TEXT, size INTEGER, drive_id TEXT,
  w INTEGER, h INTEGER, pack INTEGER, pack_offset INTEGER, pack_length INTEGER, copy INTEGER);
CREATE TABLE messages(id INTEGER PRIMARY KEY, chat INTEGER, pos INTEGER, ts REAL, from_me INTEGER,
  sender INTEGER, kind TEXT, text TEXT, reply INTEGER, starred INTEGER, edited INTEGER, revoked INTEGER,
  media INTEGER, media_name TEXT, media_size INTEGER, duration INTEGER, lat REAL, lon REAL, extra TEXT,
  tab TEXT);
"""
PHONE_INDEXES = """
CREATE UNIQUE INDEX messages_pos ON messages(chat, pos);
CREATE INDEX messages_tab ON messages(chat, tab, ts) WHERE tab IS NOT NULL;
CREATE INDEX messages_all_tab ON messages(tab, ts) WHERE tab IS NOT NULL;
CREATE INDEX messages_starred ON messages(ts) WHERE starred = 1;
"""
# Mn and Mc are the vowel signs in Hindi and similar scripts. Without them words would be split apart.
SEARCH = """
CREATE VIRTUAL TABLE search USING fts5(text, media_name, content='messages', content_rowid='id',
  prefix='2 3', tokenize="unicode61 remove_diacritics 2 categories 'L* N* Co Mn Mc'");
INSERT INTO search(search) VALUES('rebuild');
INSERT INTO search(search) VALUES('optimize');
"""


def tab_of(kind: str, text: str, has_media: bool):
    """Which tab of the contact page an item belongs in."""
    if kind in ("image", "video", "gif"):
        return "media"
    if kind == "document":
        return "docs"
    if kind == "audio":
        return "audio"
    if kind == "text" and LINK.search(text or ""):
        return "links"
    return None


def make_thumb(source: Stored, kind: str, ext: str = ""):
    """A small WebP and the original's width and height, or None when it cannot be read."""
    try:
        if ext in office.DRAWN and (kind == "document" or ext in ("heic", "heif")):
            page, *size = office.first_page(source, ext)
            source, kind = None, "page"
        elif kind in ("video", "gif", "document"):      # a document here is a video that was sent as a file
            made = office.first_page(source, ext if ext in ("mp4", "mov", "m4v", "3gp") else "mp4")
            if made:
                page, *size = made
                source, kind = None, "page"
            else:
                kind = "video"
        if kind in ("video", "gif"):
            inside = f"subfile,,start,{source.start},end,{source.start + source.length},,:{source.path}"
            frame = subprocess.run(
                ["ffmpeg", "-v", "error", "-i", inside, "-frames:v", "1", "-f", "image2pipe",
                 "-vcodec", "mjpeg", "-"], capture_output=True, timeout=40)
            image = Image.open(io.BytesIO(frame.stdout))
        else:
            image = Image.open(io.BytesIO(page if kind == "page" else b"".join(source.chunks())))
        image = ImageOps.exif_transpose(image)
        size = size if kind == "page" else image.size
        image.thumbnail((THUMB_SIDE, THUMB_SIDE))
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
        out = io.BytesIO()
        image.save(out, "WEBP", quality=68, method=3)
        return out.getvalue(), *size
    except Exception:            # a damaged picture must not stop the whole export
        return None


def thumbnails(archive: Archive, progress) -> dict:
    """Make missing thumbnails and join them into packs. Finished packs never change, so phones keep theirs."""
    db = archive.db
    db.execute("""CREATE TABLE IF NOT EXISTS thumbs(sha TEXT PRIMARY KEY, w INTEGER, h INTEGER,
                  pack INTEGER, start INTEGER, length INTEGER)""")
    folder = archive.folder / "packs"
    folder.mkdir(exist_ok=True)
    marks = ",".join("?" * len(VISUAL))
    # Newest first, so the first packs hold what you are most likely to look at.
    todo = db.execute(f"""
        SELECT media.sha, media.pack, media.start, media.size, 'image' AS kind, lower(media.ext) AS ext, 9e12 AS at FROM media
          WHERE sha IN (SELECT picture FROM chats) AND sha NOT IN (SELECT sha FROM thumbs)
        UNION ALL SELECT media.sha, media.pack, media.start, media.size, min(messages.kind), lower(media.ext), max(messages.ts)
          FROM media JOIN messages ON messages.media = media.sha WHERE messages.kind IN ({marks})
          AND media.sha NOT IN (SELECT sha FROM thumbs) GROUP BY media.sha
        ORDER BY at DESC""", VISUAL).fetchall()
    # Documents show their first page. For Word and PowerPoint that is the first page of the PDF copy.
    looks = (*office.DRAWN, "mp4", "mov", "m4v")
    todo += db.execute(f"""
        SELECT file.sha, page.pack, page.start, page.size, 'document' AS kind, lower(page.ext) AS ext, max(messages.ts) AS at
          FROM messages JOIN media file ON file.sha = messages.media LEFT JOIN copies ON copies.sha = file.sha
          JOIN media page ON page.sha = CASE WHEN copies.pdf <> '' THEN copies.pdf ELSE file.sha END
          WHERE messages.kind = 'document' AND lower(page.ext) IN ({",".join("?" * len(looks))})
          AND file.sha NOT IN (SELECT sha FROM thumbs) GROUP BY file.sha ORDER BY at DESC""", looks).fetchall()
    pack = (db.execute("SELECT max(pack) FROM thumbs").fetchone()[0] or 0) + 1
    buffer, rows = bytearray(), {}

    def flush():
        nonlocal pack, buffer, rows
        if buffer:
            (folder / f"thumbs-{pack}.pack").write_bytes(buffer)
            pack += 1
        db.executemany("INSERT OR REPLACE INTO thumbs VALUES(?,?,?,?,?,?)", rows.values())
        db.commit()
        buffer, rows = bytearray(), {}

    with ThreadPoolExecutor(3) as pool:
        for count, (row, made) in enumerate(zip(todo, pool.map(
                lambda r: make_thumb(archive.stored(r), r["kind"], r["ext"] or ""), todo)), 1):
            if row["sha"] in rows:
                continue
            if made:
                data, w, h = made
                rows[row["sha"]] = (row["sha"], w, h, pack, len(buffer), len(data))
                buffer += data
            else:
                rows[row["sha"]] = (row["sha"], 0, 0, None, None, None)
            if len(buffer) >= PACK_BYTES:
                flush()
            if count % 50 == 0:
                progress(count, len(todo))
    flush()
    return {r["sha"]: r for r in db.execute("SELECT * FROM thumbs")}


def export(archive: Archive, out: Path, progress=lambda done, total: None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    archive.save()
    thumbs = thumbnails(archive, progress)
    source = archive.db
    rev = source.execute("SELECT max(rev) FROM runs WHERE finished IS NOT NULL").fetchone()[0] or 0
    plain = out / "chats.building"
    plain.unlink(missing_ok=True)
    phone = sqlite3.connect(plain)
    phone.executescript(PHONE_SCHEMA)

    media_id = {}
    for r in source.execute("SELECT * FROM media ORDER BY rowid"):
        media_id[r["sha"]] = len(media_id) + 1
        small = thumbs.get(r["sha"]) or dict.fromkeys(("w", "h", "pack", "start", "length"))
        phone.execute("INSERT INTO media VALUES(?,?,?,?,?,?,?,?,?,?,?,NULL)", (
            media_id[r["sha"]], r["sha"], r["ext"], r["mime"], r["size"], r["drive_id"],
            small["w"], small["h"], small["pack"], small["start"], small["length"]))
    phone.executemany("UPDATE media SET copy = ? WHERE id = ?", [
        (media_id[r["pdf"]], media_id[r["sha"]]) for r in source.execute("SELECT * FROM copies WHERE pdf <> ''")])
    people = {}
    for r in source.execute("SELECT * FROM people ORDER BY rowid"):
        people[r["jid"]] = len(people) + 1
        phone.execute("INSERT INTO people VALUES(?,?,?)", (people[r["jid"]], r["jid"], r["name"]))

    names = {r["jid"]: r["name"] for r in source.execute("SELECT * FROM people")}
    next_id = 0
    for chat_id, chat in enumerate(source.execute("SELECT * FROM chats ORDER BY rowid").fetchall(), 1):
        rows = source.execute(
            "SELECT * FROM messages WHERE chat = ? ORDER BY ts, sort, mid", (chat["jid"],)).fetchall()
        if not rows:
            continue
        ids = {r["mid"]: next_id + i for i, r in enumerate(rows, 1)}
        batch = []
        for pos, r in enumerate(rows):
            next_id += 1
            batch.append((next_id, chat_id, pos, r["ts"], r["from_me"], people.get(r["sender"]), r["kind"],
                          r["text"], ids.get(r["reply_to"]), r["starred"], r["edited"], r["revoked"],
                          media_id.get(r["media"]), r["media_name"] or None, r["media_size"], r["duration"],
                          r["lat"], r["lon"], r["extra"] or None, tab_of(r["kind"], r["text"], bool(r["media"]))))
        phone.executemany(f"INSERT INTO messages VALUES({','.join('?' * 20)})", batch)
        last = next((r for r in reversed(rows) if r["kind"] != "system"), rows[-1])
        phone.execute("INSERT INTO chats VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            chat_id, chat["jid"], chat["name"], chat["is_group"], chat["archived"],
            media_id.get(chat["picture"]), last["ts"], (last["text"] or last["media_name"] or "")[:160],
            last["kind"], last["from_me"], names.get(last["sender"], ""), len(rows), rows[0]["ts"]))
    phone.executescript(PHONE_INDEXES + SEARCH)
    phone.execute("INSERT INTO meta VALUES('rev', ?)", (str(rev),))
    phone.commit()
    phone.execute("ANALYZE")
    phone.commit()
    phone.execute("VACUUM")
    phone.close()

    name = f"chats-{archive.id}{rev}.db.gz"
    with open(plain, "rb") as raw, open(out / name, "wb") as packed:
        with gzip.GzipFile(fileobj=packed, mode="wb", compresslevel=6, mtime=0) as stream:
            shutil.copyfileobj(raw, stream, 1 << 20)
    packs = []
    for r in source.execute("SELECT DISTINCT pack FROM thumbs WHERE pack IS NOT NULL ORDER BY pack"):
        pack_name = f"thumbs-{archive.id}{r[0]}.pack"
        shutil.copyfile(archive.folder / "packs" / f"thumbs-{r[0]}.pack", out / pack_name)
        packs.append({"pack": r[0], "file": pack_name, "size": (out / pack_name).stat().st_size})
    index = {"format": 1, "rev": rev, "messages": next_id,
             "database": {"file": name, "size": (out / name).stat().st_size, "unpacked": plain.stat().st_size,
                          "sha256": hashlib.sha256((out / name).read_bytes()).hexdigest()},
             "packs": packs}
    plain.unlink()
    (out / "index.json").write_text(json.dumps(index))
    return index


if __name__ == "__main__":
    import sys
    archive = Archive(Path(sys.argv[1]))
    print(json.dumps(export(archive, Path(sys.argv[2])), indent=1))
