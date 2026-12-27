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

from wa_archive import Archive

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
  w INTEGER, h INTEGER, pack INTEGER, pack_offset INTEGER, pack_length INTEGER);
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


def make_thumb(source: Path, target: Path, kind: str):
    """Write a small WebP next to the archive. Returns the original width and height, or None."""
    try:
        if kind in ("video", "gif"):
            frame = subprocess.run(
                ["ffmpeg", "-v", "error", "-i", str(source), "-frames:v", "1", "-f", "image2pipe",
                 "-vcodec", "mjpeg", "-"], capture_output=True, timeout=40)
            image = Image.open(io.BytesIO(frame.stdout))
        else:
            image = Image.open(source)
        image = ImageOps.exif_transpose(image)
        size = image.size
        image.thumbnail((THUMB_SIDE, THUMB_SIDE))
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".partial")
        image.save(partial, "WEBP", quality=68, method=4)
        partial.rename(target)
        return size
    except Exception:            # a damaged picture must not stop the whole export
        return None


def thumbnails(archive: Archive, progress) -> dict[str, tuple[Path, int, int]]:
    archive.db.execute("CREATE TABLE IF NOT EXISTS thumbs(sha TEXT PRIMARY KEY, w INTEGER, h INTEGER)")
    folder = archive.folder / "thumbs"
    done = {r["sha"]: (r["w"], r["h"]) for r in archive.db.execute("SELECT * FROM thumbs")}
    wanted = [(r["sha"], r["ext"], r["kind"]) for r in archive.db.execute(f"""
        SELECT media.sha, media.ext, min(messages.kind) AS kind FROM media
        JOIN messages ON messages.media = media.sha
        WHERE messages.kind IN ({','.join('?' * len(VISUAL))}) GROUP BY media.sha""", VISUAL)]
    wanted += [(r["sha"], r["ext"], "image") for r in archive.db.execute(
        "SELECT sha, ext FROM media WHERE sha IN (SELECT picture FROM chats WHERE picture IS NOT NULL)")]
    path_of = lambda sha: folder / sha[:2] / f"{sha}.webp"  # noqa: E731
    todo = [item for item in wanted if item[0] not in done]
    with ThreadPoolExecutor(4) as pool:
        sizes = pool.map(lambda i: make_thumb(archive.media_path(i[0], i[1]), path_of(i[0]), i[2]), todo)
        for count, (item, size) in enumerate(zip(todo, sizes), 1):
            done[item[0]] = size or (0, 0)
            archive.db.execute("INSERT OR REPLACE INTO thumbs VALUES(?,?,?)", (item[0], *done[item[0]]))
            if count % 200 == 0:
                archive.db.commit()
                progress(count, len(todo))
    archive.db.commit()
    return {sha: (path_of(sha), *done[sha]) for sha, _, _ in wanted if done[sha][0]}


def assign_packs(archive: Archive, thumbs: dict) -> None:
    """Give new thumbnails a place in a pack. Finished packs never change, so phones keep theirs."""
    db = archive.db
    db.execute("""CREATE TABLE IF NOT EXISTS packed(sha TEXT PRIMARY KEY, pack INTEGER, start INTEGER,
                  length INTEGER)""")
    folder = archive.folder / "packs"
    folder.mkdir(exist_ok=True)
    have = {r[0] for r in db.execute("SELECT sha FROM packed")}
    # Newest first, so the first packs hold what you are most likely to look at.
    order = [r[0] for r in db.execute(
        "SELECT media FROM messages WHERE media IS NOT NULL GROUP BY media ORDER BY max(ts) DESC")]
    order = [r[0] for r in db.execute("SELECT picture FROM chats WHERE picture IS NOT NULL")] + order
    pack = (db.execute("SELECT max(pack) FROM packed").fetchone()[0] or 0) + 1
    buffer, rows = bytearray(), []

    def flush():
        nonlocal pack, buffer, rows
        if rows:
            (folder / f"thumbs-{pack}.pack").write_bytes(buffer)
            db.executemany("INSERT INTO packed VALUES(?,?,?,?)", rows)
            db.commit()
            pack, buffer, rows = pack + 1, bytearray(), []

    for sha in dict.fromkeys(order):
        if sha in thumbs and sha not in have:
            data = thumbs[sha][0].read_bytes()
            rows.append((sha, pack, len(buffer), len(data)))
            buffer += data
            if len(buffer) >= PACK_BYTES:
                flush()
    flush()


def export(archive: Archive, out: Path, progress=lambda done, total: None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    thumbs = thumbnails(archive, progress)
    assign_packs(archive, thumbs)
    source = archive.db
    rev = source.execute("SELECT max(rev) FROM runs WHERE finished IS NOT NULL").fetchone()[0] or 0
    plain = out / "chats.building"
    plain.unlink(missing_ok=True)
    phone = sqlite3.connect(plain)
    phone.executescript(PHONE_SCHEMA)

    media_id = {}
    for r in source.execute("""SELECT m.*, p.pack, p.start, p.length FROM media m
                               LEFT JOIN packed p ON p.sha = m.sha ORDER BY m.rowid"""):
        media_id[r["sha"]] = len(media_id) + 1
        _, w, h = thumbs.get(r["sha"], (None, 0, 0))
        phone.execute("INSERT INTO media VALUES(?,?,?,?,?,?,?,?,?,?,?)", (
            media_id[r["sha"]], r["sha"], r["ext"], r["mime"], r["size"], r["drive_id"], w, h,
            r["pack"], r["start"], r["length"]))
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

    name = f"chats-{rev}.db.gz"
    with open(plain, "rb") as raw, open(out / name, "wb") as packed:
        with gzip.GzipFile(fileobj=packed, mode="wb", compresslevel=6, mtime=0) as stream:
            shutil.copyfileobj(raw, stream, 1 << 20)
    packs = []
    for r in source.execute("SELECT DISTINCT pack FROM packed ORDER BY pack"):
        pack_name = f"thumbs-{r[0]}.pack"
        shutil.copyfile(archive.folder / "packs" / pack_name, out / pack_name)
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
