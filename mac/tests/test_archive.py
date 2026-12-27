"""Tests for the reader and the add-only archive, using a made-up iPhone backup."""
import hashlib
import os
import plistlib
import sqlite3
import struct
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.keywrap import aes_key_wrap

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wa_archive import Archive  # noqa: E402
from wa_reader import (  # noqa: E402
    APPLE_EPOCH, DOMAIN, WhatsAppBackup, WrongPassword, call_in, find_device_folder, poll_in, quoted_id, reactions_in)

FRIEND = "911111111111@s.whatsapp.net"
GROUP = "120363000000000001@g.us"
T0 = 1_790_000_000


class FakePhone:
    """A tiny iPhone backup folder that can be changed between runs."""

    def __init__(self, root: Path):
        self.folder = root / "FAKE-UDID"
        self.folder.mkdir(parents=True)
        self.files = {}
        self.rows = []
        self.pk = 0

    def add_file(self, relative: str, content: bytes):
        self.files[relative] = content

    def message(self, chat, mid, text=None, kind=0, me=0, at=0, member=None, media=None, title=None,
                reply=None, starred=0, seconds=0, author=None):
        self.pk += 1
        self.rows.append(dict(pk=self.pk, chat=chat, mid=mid, text=text, kind=kind, me=me, at=T0 + at,
                              member=member, media=media, title=title, reply=reply, starred=starred,
                              seconds=seconds, author=author))

    def write(self) -> Path:
        for old in self.folder.rglob("*"):
            if old.is_file():
                old.unlink()
        database = self.folder / "build.sqlite"
        db = sqlite3.connect(database)
        db.executescript("""
            CREATE TABLE ZWACHATSESSION(Z_PK INTEGER PRIMARY KEY, ZCONTACTJID, ZPARTNERNAME, ZARCHIVED, ZGROUPINFO);
            CREATE TABLE ZWAGROUPMEMBER(Z_PK INTEGER PRIMARY KEY, ZMEMBERJID);
            CREATE TABLE ZWAPROFILEPUSHNAME(ZJID, ZPUSHNAME);
            CREATE TABLE ZWAMESSAGE(Z_PK INTEGER PRIMARY KEY, ZISFROMME, ZMESSAGETYPE, ZSTARRED, ZSORT,
              ZMESSAGEDATE, ZTEXT, ZFROMJID, ZSTANZAID, ZPUSHNAME, ZCHATSESSION, ZGROUPMEMBER);
            CREATE TABLE ZWAMEDIAITEM(Z_PK INTEGER PRIMARY KEY, ZMESSAGE, ZMEDIALOCALPATH, ZTITLE, ZAUTHORNAME, ZMETADATA,
              ZVCARDSTRING, ZFILESIZE, ZMOVIEDURATION);
            CREATE TABLE ZWAMESSAGEINFO(ZMESSAGE, ZRECEIPTINFO);""")
        db.executemany("INSERT INTO ZWACHATSESSION VALUES(?,?,?,?,?)",
                       [(1, FRIEND, "Asha", 0, None), (2, GROUP, "Trip", 0, 1)])
        db.execute("INSERT INTO ZWAGROUPMEMBER VALUES(1, ?)", (FRIEND,))
        for r in self.rows:
            db.execute("INSERT INTO ZWAMESSAGE VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (
                r["pk"], r["me"], r["kind"], r["starred"], r["pk"], r["at"] - APPLE_EPOCH, r["text"],
                None if r["me"] else r["chat"], r["mid"], None, 1 if r["chat"] == FRIEND else 2, r["member"]))
            if r["media"] or r["reply"]:
                quoted = b"\x2a" + bytes([len(r["reply"])]) + r["reply"].encode() if r["reply"] else None
                db.execute("INSERT INTO ZWAMEDIAITEM VALUES(NULL,?,?,?,?,?,?,?,?)",
                           (r["pk"], r["media"], r["title"], r["author"], quoted, None, 0, r["seconds"]))
        db.commit()
        db.close()
        files = {**self.files, "ChatStorage.sqlite": database.read_bytes()}
        database.unlink()
        manifest = sqlite3.connect(self.folder / "Manifest.db")
        manifest.execute("CREATE TABLE Files(fileID TEXT PRIMARY KEY, domain, relativePath, flags, file)")
        for relative, content in files.items():
            file_id = hashlib.sha1(f"{DOMAIN}-{relative}".encode()).hexdigest()
            (self.folder / file_id[:2]).mkdir(exist_ok=True)
            (self.folder / file_id[:2] / file_id).write_bytes(content)
            manifest.execute("INSERT INTO Files VALUES(?,?,?,1,NULL)", (file_id, DOMAIN, relative))
        manifest.commit()
        manifest.close()
        return self.folder.parent


@pytest.fixture
def phone(tmp_path):
    p = FakePhone(tmp_path / "backup")
    p.add_file("Message/Media/a/photo.jpg", b"same photo")
    p.add_file("Message/Media/b/forwarded.jpg", b"same photo")
    p.add_file("Message/Media/a/voice.opus", b"voice note")
    p.message(FRIEND, "A1", "Hello")
    p.message(FRIEND, "A2", "Hi back", me=1, at=5, reply="A1", starred=1)
    p.message(FRIEND, "A3", kind=1, at=10, media="Media/a/photo.jpg", title="Sunset")
    p.message(GROUP, "G1", kind=1, at=20, member=1, media="Media/b/forwarded.jpg")
    p.message(GROUP, "G2", kind=3, at=30, member=1, media="Media/a/voice.opus", seconds=12)
    p.message(GROUP, None, "admin_add", kind=6, at=40)
    return p


@pytest.fixture
def archive(tmp_path):
    a = Archive(tmp_path / "archive")
    yield a
    a.close()


def run(phone, archive):
    with WhatsAppBackup(find_device_folder(phone.write())) as backup:
        return archive.merge(backup)


def row(archive, mid):
    return archive.db.execute("SELECT * FROM messages WHERE mid = ?", (mid,)).fetchone()


def test_reads_messages_media_and_replies(phone, archive):
    report = run(phone, archive)
    assert report.new_messages == 6
    assert row(archive, "A2")["reply_to"] == "A1" and row(archive, "A2")["starred"] == 1
    assert row(archive, "A3")["text"] == "Sunset" and row(archive, "A3")["ts"] == T0 + 10
    assert row(archive, "G1")["sender"] == FRIEND
    assert row(archive, "G2")["duration"] == 12
    assert {r["name"] for r in archive.db.execute("SELECT name FROM chats")} == {"Asha", "Trip"}


def test_same_file_is_stored_once(phone, archive):
    report = run(phone, archive)
    assert report.new_files == 2
    assert row(archive, "A3")["media"] == row(archive, "G1")["media"]


def test_second_run_adds_nothing(phone, archive):
    run(phone, archive)
    again = run(phone, archive)
    assert (again.new_messages, again.changed_messages, again.new_files) == (0, 0, 0)


def test_only_new_things_are_added(phone, archive):
    run(phone, archive)
    phone.message(FRIEND, "A4", "New one", at=100)
    assert run(phone, archive).new_messages == 1


def test_media_deleted_on_phone_stays_in_archive(phone, archive):
    run(phone, archive)
    sha = row(archive, "A3")["media"]
    phone.files.clear()                       # user cleared WhatsApp media on the phone
    again = run(phone, archive)
    assert again.changed_messages == 0
    assert row(archive, "A3")["media"] == sha
    assert b"".join(archive.media(sha).chunks()) == b"same photo"


def test_chat_deleted_on_phone_stays_in_archive(phone, archive):
    run(phone, archive)
    phone.rows = [r for r in phone.rows if r["chat"] != FRIEND]
    run(phone, archive)
    assert row(archive, "A1")["text"] == "Hello"


def test_message_deleted_for_everyone_keeps_its_text(phone, archive):
    run(phone, archive)
    phone.rows[0].update(kind=14, text=None)
    assert run(phone, archive).changed_messages == 1
    assert row(archive, "A1")["text"] == "Hello" and row(archive, "A1")["revoked"] == 1
    assert run(phone, archive).changed_messages == 0


def test_media_downloaded_later_is_filled_in(phone, archive):
    content = phone.files.pop("Message/Media/a/voice.opus")
    assert run(phone, archive).media_missing_on_phone == 1
    phone.add_file("Message/Media/a/voice.opus", content)
    report = run(phone, archive)
    assert (report.new_files, report.changed_messages) == (1, 1)


def test_bad_metadata_is_ignored():
    assert quoted_id(b"\xff\xff\xff") == "" and quoted_id(None) == ""


def protect(folder: Path, password: str, listed_extra: int = 0, cut: int = 0):
    """Encrypt a fake backup the way an iPhone does."""
    def seal(key, data):
        padded = data + bytes([16 - len(data) % 16]) * (16 - len(data) % 16)
        box = Cipher(algorithms.AES(key), modes.CBC(bytes(16))).encryptor()
        return box.update(padded) + box.finalize()

    def tag(name, value):
        value = struct.pack(">I", value) if isinstance(value, int) else value
        return name + struct.pack(">I", len(value)) + value

    salt, salt2, class_key = os.urandom(20), os.urandom(20), os.urandom(32)
    inner = hashlib.pbkdf2_hmac("sha256", password.encode(), salt2, 50, 32)
    master = hashlib.pbkdf2_hmac("sha1", inner, salt, 60, 32)
    keybag = b"".join([tag(b"VERS", 5), tag(b"TYPE", 1), tag(b"UUID", os.urandom(16)), tag(b"WRAP", 1),
                       tag(b"SALT", salt), tag(b"ITER", 60), tag(b"DPIC", 50), tag(b"DPSL", salt2),
                       tag(b"UUID", os.urandom(16)), tag(b"CLAS", 3), tag(b"WRAP", 2), tag(b"KTYP", 0),
                       tag(b"WPKY", aes_key_wrap(master, class_key))])
    manifest = folder / "Manifest.db"
    db = sqlite3.connect(manifest)
    for (file_id,) in db.execute("SELECT fileID FROM Files").fetchall():
        path, key = folder / file_id[:2] / file_id, os.urandom(32)
        plain = path.read_bytes()
        path.write_bytes(seal(key, plain)[:-cut or None])
        details = {"$version": 100000, "$archiver": "NSKeyedArchiver", "$top": {"root": plistlib.UID(1)},
                   "$objects": ["$null", {"Size": len(plain) + listed_extra, "EncryptionKey": plistlib.UID(2)},
                                {"NS.data": struct.pack("<I", 3) + aes_key_wrap(class_key, key)}]}
        db.execute("UPDATE Files SET file = ? WHERE fileID = ?",
                   (plistlib.dumps(details, fmt=plistlib.FMT_BINARY), file_id))
    db.commit()
    db.close()
    key = os.urandom(32)
    manifest.write_bytes(seal(key, manifest.read_bytes()))
    (folder / "Manifest.plist").write_bytes(plistlib.dumps({
        "IsEncrypted": True, "Version": "10.0", "BackupKeyBag": keybag, "Lockdown": {"ProductVersion": "26.5.2"},
        "ManifestKey": struct.pack("<I", 3) + aes_key_wrap(class_key, key)}))


def test_protected_backup_gives_the_same_archive(phone, archive):
    phone.add_file("Message/Media/a/photo.jpg", b"x" * 3_000_000)      # longer than one read
    folder = find_device_folder(phone.write())
    protect(folder, "correct horse")
    with WhatsAppBackup(folder, "correct horse") as backup:
        report = archive.merge(backup)
    assert (report.new_messages, report.new_files) == (6, 3)
    sha = row(archive, "A3")["media"]
    assert b"".join(archive.media(sha).chunks()) == b"x" * 3_000_000


@pytest.mark.parametrize("password", ["", "wrong password"])
def test_protected_backup_needs_the_right_password(phone, password):
    folder = find_device_folder(phone.write())
    protect(folder, "correct horse")
    with pytest.raises(WrongPassword):
        WhatsAppBackup(folder, password)


def test_databases_smaller_than_the_phone_listed(phone, archive):
    folder = find_device_folder(phone.write())
    protect(folder, "correct horse", listed_extra=70_000)       # iOS compacts them while sending
    with WhatsAppBackup(folder, "correct horse") as backup:
        assert archive.merge(backup).new_messages == 6


def test_cut_off_file_is_noticed(phone):
    folder = find_device_folder(phone.write())
    protect(folder, "correct horse", cut=16)
    with pytest.raises(OSError, match="cut off"):
        WhatsAppBackup(folder, "correct horse")


@pytest.mark.parametrize("saved, shown", [("Asha", "Asha"), ("\u202a+91 11111 11111\u202c", "~Asha at work")])
def test_unsaved_people_show_their_profile_name(phone, saved, shown):
    folder = find_device_folder(phone.write())
    with WhatsAppBackup(folder) as backup:
        backup.db.execute("INSERT INTO ZWAPROFILEPUSHNAME VALUES(?, 'Asha at work')", (FRIEND,))
        backup.db.execute("UPDATE ZWACHATSESSION SET ZPARTNERNAME = ? WHERE ZCONTACTJID = ?", (saved, FRIEND))
        backup.names, backup.aliases = backup._contacts()
        assert next(c for c in backup.chats() if c.jid == FRIEND).name == shown


def test_hidden_identities_get_the_name_behind_them(phone, tmp_path):
    made = tmp_path / "lid.sqlite"
    db = sqlite3.connect(made)
    db.execute("CREATE TABLE ZWAZACCOUNT(ZIDENTIFIER, ZPHONENUMBER)")
    db.execute("INSERT INTO ZWAZACCOUNT VALUES('555', ?)", (FRIEND.partition("@")[0],))
    db.commit()
    db.close()
    phone.add_file("LID.sqlite", made.read_bytes())
    with WhatsAppBackup(find_device_folder(phone.write())) as backup:
        assert backup.name_of("555@lid") == "Asha"
        assert backup.name_of("777@lid") == "777"


def test_unknown_types_are_shown_by_what_they_carry(phone, archive):
    phone.message(FRIEND, "N1", kind=42, at=200, media="Media/a/photo.jpg")
    phone.message(FRIEND, "N2", "Your order is ready", kind=32, at=210)
    phone.message(FRIEND, "N3", kind=71, at=220)
    run(phone, archive)
    assert [row(archive, m)["kind"] for m in ("N1", "N2", "N3")] == ["image", "text", "other"]


def pb(*fields) -> bytes:
    """Encode (number, value) pairs the way WhatsApp does."""
    def varint(n):
        out = b""
        while n > 127:
            out, n = out + bytes([n & 127 | 128]), n >> 7
        return out + bytes([n])

    def one(n, v):
        if isinstance(v, int):
            return varint(n << 3) + varint(v)
        v = v.encode() if isinstance(v, str) else v
        return varint(n << 3 | 2) + varint(len(v)) + v
    return b"".join(one(n, v) for n, v in fields)


def test_reactions_polls_and_calls():
    one = pb((1, "ID1"), (2, FRIEND), (3, "\u2764\ufe0f"), (4, 1_790_000_000_000))
    mine = pb((1, "ID2"), (3, "\U0001f602"))
    assert reactions_in(pb((2, "x"), (7, pb((1, one), (1, mine))))) == [("\u2764\ufe0f", FRIEND), ("\U0001f602", "")]
    poll = pb((2, "Where?"), (3, pb((1, "Beach"), (2, b""))), (3, pb((1, "Hills"), (2, b""))),
              (5, pb((1, 1), (4, "a@lid"))), (5, pb((1, 0), (1, 1), (4, "b@lid"))), (6, pb((1, 1))))
    assert poll_in(pb((8, poll))) == {"q": "Where?", "options": [["Beach", 1], ["Hills", 3]]}
    call = pb((87, pb((1, pb((1, 1), (2, 0), (3, 3684))), (2, 0))))
    assert call_in(call) == {"video": True, "answered": True, "seconds": 3684}
    for broken in (None, b"", b"\xff\xff", b"\x08"):
        assert reactions_in(broken) == [] and poll_in(broken) is None and call_in(broken) is None


def test_files_without_a_message_are_kept_too(phone, archive):
    phone.add_file(f"Message/Media/{FRIEND}/x/leftover.jpg", b"from a deleted message")
    phone.add_file(f"Message/Media/{FRIEND}/x/tiny.thumb", b"preview")
    report = run(phone, archive)
    assert report.new_files == 3
    assert [tuple(r) for r in archive.db.execute("SELECT m.ext, l.chat FROM loose l JOIN media m USING(sha)")] == [("jpg", FRIEND)]
    assert run(phone, archive).new_files == 0


def test_new_reactions_are_added_later(phone, archive):
    run(phone, archive)
    with WhatsAppBackup(find_device_folder(phone.folder.parent)) as backup:
        backup.db.execute("INSERT INTO ZWAMESSAGEINFO SELECT Z_PK, ? FROM ZWAMESSAGE WHERE ZSTANZAID = 'A1'",
                          (pb((7, pb((1, pb((1, "R"), (2, FRIEND), (3, "\U0001f44d")))))),))
        assert archive.merge(backup).changed_messages == 1
    assert row(archive, "A1")["extra"] and "Asha" in row(archive, "A1")["extra"]
