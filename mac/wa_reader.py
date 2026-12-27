"""Read WhatsApp chats and media out of an iPhone backup folder.

Opens everything read-only. The databases are copied to a temporary folder first, so the
backup itself is never written to.
"""
import base64
import hashlib
import json
import plistlib
import re
import sqlite3
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Iterator, Optional

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.keywrap import aes_key_unwrap
from pyiosbackup.keybag import Keybag
from pyiosbackup.manifest_plist import ManifestPlist

DOMAIN = "AppDomainGroup-group.net.whatsapp.WhatsApp.shared"
APPLE_EPOCH = 978307200

# WhatsApp's own message type numbers, mapped to what the archive calls them.
KINDS = {0: "text", 1: "image", 2: "video", 3: "audio", 4: "contact", 5: "location", 6: "system",
         7: "text", 8: "document", 10: "system", 11: "gif", 14: "deleted", 15: "sticker",
         38: "image", 39: "video", 46: "poll", 59: "call"}
POLL_VOTE = 66
PREVIEWS = ("thumb", "mmsthumb", "videothumb", "favicon")
BY_EXTENSION = {"jpg": "image", "jpeg": "image", "png": "image", "heic": "image", "webp": "sticker",
                "mp4": "video", "mov": "video", "opus": "audio", "m4a": "audio", "mp3": "audio"}


def tidy(name: str) -> str:
    """WhatsApp wraps some names in invisible marks that set the writing direction."""
    return "".join(c for c in name if c not in "\u200e\u200f\u202a\u202b\u202c\u2066\u2067\u2068\u2069").strip()


def same_name(text: str, name: str) -> bool:
    """Is this text only the file's name again, with or without its ending?"""
    plain = lambda s: re.sub(r"[\W_]+", "", s or "").lower()  # noqa: E731
    return bool(plain(text)) and plain(text) in (plain(name), plain(name.rpartition(".")[0]))


def is_number(name: str) -> bool:
    return not any(c.isalpha() for c in name)


class WrongPassword(Exception):
    pass


@dataclass
class Stored:
    """One file inside the backup. Decrypts itself on the way out when the backup is protected."""
    path: Path
    key: Optional[bytes] = None
    start: int = 0                     # where it begins, when it sits inside a larger file
    length: Optional[int] = None

    def chunks(self) -> Iterator[bytes]:
        """The plain content, piece by piece."""
        cipher = Cipher(algorithms.AES(self.key), modes.CBC(bytes(16))).decryptor() if self.key else None
        remaining = self.length if self.length is not None else self.path.stat().st_size
        held = b""
        with open(self.path, "rb") as source:
            source.seek(self.start)
            while remaining:
                chunk = source.read(min(1 << 20, remaining))
                if not chunk:
                    raise OSError("A file in the backup is shorter than it should be")
                remaining -= len(chunk)
                if cipher:
                    chunk = held + cipher.update(chunk)
                    chunk, held = chunk[:-16], chunk[-16:]
                if chunk:
                    yield chunk
        if cipher:
            # The end of a protected file is marked by its padding. The size the phone lists is no use
            # for this: it compacts databases while sending them, so they are smaller than listed.
            pad = held[-1] if len(held) == 16 else 0
            if not 1 <= pad <= 16 or held[-pad:] != bytes([pad]) * pad:
                raise OSError("A file in the backup was cut off or damaged")
            if pad < 16:
                yield held[:-pad]

    def copy_to(self, target: Path) -> None:
        with open(target, "wb") as out:
            for chunk in self.chunks():
                out.write(chunk)


@dataclass
class Media:
    path: Optional[Stored]        # file inside the backup, None when the phone no longer has it
    name: str = ""                # original file name, for documents
    mime: str = ""
    size: int = 0
    duration: int = 0
    lat: Optional[float] = None
    lon: Optional[float] = None
    thumb: Optional[Stored] = None
    ext: str = ""


@dataclass
class Message:
    chat: str
    mid: str
    ts: float
    sort: float
    from_me: bool
    sender: str                   # JID, empty for own messages
    kind: str
    raw_type: int
    text: str = ""
    reply_to: str = ""
    starred: bool = False
    edited: bool = False
    media: Optional[Media] = None
    extra: dict = field(default_factory=dict)


@dataclass
class Chat:
    jid: str
    name: str
    group: bool
    archived: bool
    picture: Optional[Stored] = None


def protobuf_fields(data: bytes) -> list[tuple[int, object]]:
    """Decode one level of a protobuf message. Raises ValueError when it is not one."""
    fields, i = [], 0

    def varint():
        nonlocal i
        value = shift = 0
        while True:
            if i >= len(data) or shift > 63:
                raise ValueError("bad varint")
            byte = data[i]
            i += 1
            value |= (byte & 0x7F) << shift
            if not byte & 0x80:
                return value
            shift += 7

    while i < len(data):
        tag = varint()
        number, wire = tag >> 3, tag & 7
        if number == 0:
            raise ValueError("bad field")
        if wire == 0:
            fields.append((number, varint()))
            continue
        size = {1: 8, 5: 4}.get(wire) if wire != 2 else varint()
        if size is None or i + size > len(data):
            raise ValueError("bad field size")
        fields.append((number, data[i:i + size]))
        i += size
    return fields


def quoted_id(metadata: Optional[bytes]) -> str:
    """The ID of the message being replied to is field 5 of the media item's metadata."""
    if not metadata:
        return ""
    try:
        for number, value in protobuf_fields(bytes(metadata)):
            if number == 5 and isinstance(value, bytes):
                return value.decode("utf-8").strip()
    except (ValueError, UnicodeDecodeError):
        pass
    return ""


def first(fields: list, number: int, kind=bytes):
    return next((v for n, v in fields if n == number and isinstance(v, kind)), None)


def reactions_in(receipts: Optional[bytes]) -> list[tuple[str, str]]:
    """(emoji, who) for each reaction. An empty name means it was you."""
    found = []
    try:
        for number, value in protobuf_fields(bytes(receipts or b"")):
            if number != 7 or not isinstance(value, bytes):
                continue
            for inner, one in protobuf_fields(value):
                if inner == 1 and isinstance(one, bytes):
                    parts = protobuf_fields(one)
                    emoji = first(parts, 3)
                    if emoji:
                        found.append((emoji.decode("utf-8"), (first(parts, 2) or b"").decode("utf-8")))
    except (ValueError, UnicodeDecodeError):
        pass
    return found


def poll_in(receipts: Optional[bytes]) -> Optional[dict]:
    """The question, and each option with its number of votes."""
    try:
        poll = first(protobuf_fields(bytes(receipts or b"")), 8)
        fields = protobuf_fields(poll) if poll else []
        question = first(fields, 2)
        if not question:
            return None
        options = [[(first(protobuf_fields(v), 1) or b"").decode("utf-8"), 0]
                   for n, v in fields if n == 3 and isinstance(v, bytes)]
        for number, vote in fields:
            if number in (5, 6) and isinstance(vote, bytes):
                for picked in (v for n, v in protobuf_fields(vote) if n == 1 and isinstance(v, int)):
                    if 0 <= picked < len(options):
                        options[picked][1] += 1
        return {"q": question.decode("utf-8"), "options": options}
    except (ValueError, UnicodeDecodeError):
        return None


def call_in(metadata: Optional[bytes]) -> Optional[dict]:
    """Checked against the phone's own call log: video or not, how it ended (0 is answered), seconds."""
    try:
        outer = first(protobuf_fields(bytes(metadata or b"")), 87)
        facts = protobuf_fields(first(protobuf_fields(outer), 1) or b"") if outer else []
        if not facts:
            return None
        return {"video": first(facts, 1, int) == 1, "answered": (first(facts, 2, int) or 0) == 0,
                "seconds": first(facts, 3, int) or 0}
    except ValueError:
        return None


def is_edited(raw_type: int, info: Optional[str]) -> bool:
    """ZPUSHNAME holds base64 protobuf; field 7 marks an edited text message."""
    if raw_type != 0 or not info:
        return False
    try:
        return any(n == 7 and isinstance(v, bytes)
                   for n, v in protobuf_fields(base64.b64decode(info, validate=True)))
    except ValueError:
        return False


class WhatsAppBackup:
    def __init__(self, device_folder: Path, password: str = ""):
        self.folder = Path(device_folder)
        self._tmp = tempfile.TemporaryDirectory(prefix="wa-reader-")
        self._keys = self._unlock(password)
        self._packs, self._packed = self.folder.parent / "packs", {}
        index = self.folder.parent / "index.db"
        if index.is_file():
            with sqlite3.connect(f"file:{index}?mode=ro", uri=True) as places:
                prefix = self.folder.name + "/"
                self._packed = {path.rpartition("/")[2]: place for path, *place in places.execute(
                    "SELECT path, pack, start, length FROM files WHERE path >= ? AND path < ?",
                    (prefix, self.folder.name + "0")) if path.count("/") == 2}
        manifest = self._open_manifest()
        db = sqlite3.connect(manifest)
        self.files = {path: (file_id, details) for file_id, path, details in db.execute(
            "SELECT fileID, relativePath, file FROM Files WHERE domain = ? AND flags = 1", (DOMAIN,))}
        db.close()
        if "ChatStorage.sqlite" not in self.files:
            raise FileNotFoundError("This backup has no WhatsApp chat database in it.")
        self.db = self._database("ChatStorage.sqlite")
        self.names, self.aliases = self._contacts()
        self.unknown_types: dict[int, int] = {}

    def close(self):
        self.db.close()
        self._tmp.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    # --- files -------------------------------------------------------------------------------

    def _unlock(self, password: str) -> Optional[Keybag]:
        plist = self.folder / "Manifest.plist"
        if not plist.is_file():
            return None
        self._manifest_plist = ManifestPlist.from_path(plist)
        if not self._manifest_plist.is_encrypted:
            return None
        if not password:
            raise WrongPassword("This backup is protected and needs its password.")
        try:
            return Keybag.from_manifest(self._manifest_plist, password)
        except Exception as error:
            raise WrongPassword("The backup password is not right.") from error

    def _open_manifest(self) -> Path:
        target = Path(self._tmp.name) / "Manifest.db"
        content = (self.folder / "Manifest.db").read_bytes()
        if self._keys:
            content = self._keys.decrypt(content, self._manifest_plist.manifest_key)
        target.write_bytes(content)
        return target

    def path_of(self, relative: str) -> Optional[Stored]:
        file_id, details = self.files.get(relative, (None, None))
        if not file_id:
            return None
        if file_id in self._packed:
            pack, start, length = self._packed[file_id]
            stored = Stored(self._packs / f"pack-{pack:05d}.bin", start=start, length=length)
        else:
            stored = Stored(self.folder / file_id[:2] / file_id)
            if not stored.path.is_file():
                return None
        if not self._keys:
            return stored
        # Each protected file has its own key, wrapped by one of the backup's class keys.
        archive = plistlib.loads(details)
        objects = archive["$objects"]
        record = objects[archive["$top"]["root"].data]
        if "EncryptionKey" not in record:
            return stored
        wrapped = objects[record["EncryptionKey"].data]["NS.data"]
        key = aes_key_unwrap(self._keys.get_key(int.from_bytes(wrapped[:4], "little")), wrapped[4:])
        return replace(stored, key=key)

    def _database(self, name: str) -> Optional[sqlite3.Connection]:
        if not self.path_of(name):
            return None
        for suffix in ("", "-wal"):        # the newest messages can sit in the -wal file
            part = self.path_of(name + suffix)
            if part:
                part.copy_to(Path(self._tmp.name) / (name + suffix))
        db = sqlite3.connect(Path(self._tmp.name) / name)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _columns(db: sqlite3.Connection, table: str) -> set[str]:
        return {row[1] for row in db.execute(f"PRAGMA table_info({table})")}

    def _select(self, db, table: str, alias: str, wanted: list[str]) -> str:
        """Column list that tolerates WhatsApp versions without some of the columns."""
        have = self._columns(db, table)
        return ", ".join(f"{alias}.{c} AS {alias}_{c}" if c in have else f"NULL AS {alias}_{c}"
                         for c in wanted)

    # --- people ------------------------------------------------------------------------------

    def _contacts(self) -> tuple[dict[str, str], dict[str, str]]:
        names: dict[str, str] = {}
        aliases: dict[str, str] = {}       # @lid identity -> phone number identity
        if self._columns(self.db, "ZWAPROFILEPUSHNAME"):
            for jid, name in self.db.execute("SELECT ZJID, ZPUSHNAME FROM ZWAPROFILEPUSHNAME"):
                if jid and name:
                    names[jid] = "~" + name
        contacts = self._database("ContactsV2.sqlite")
        if contacts:
            have = self._columns(contacts, "ZWAADDRESSBOOKCONTACT")
            if {"ZWHATSAPPID", "ZFULLNAME"} <= have:
                lid = "ZLID" if "ZLID" in have else "NULL"
                for jid, name, other in contacts.execute(
                        f"SELECT ZWHATSAPPID, ZFULLNAME, {lid} FROM ZWAADDRESSBOOKCONTACT"):
                    if jid and other:
                        aliases[other] = jid
                    for key in (jid, other):
                        if key and name:
                            names[key] = name
            contacts.close()
        for jid, name in self.db.execute(
                "SELECT ZCONTACTJID, ZPARTNERNAME FROM ZWACHATSESSION WHERE ZPARTNERNAME IS NOT NULL"):
            saved = tidy(name)
            if jid and saved and not is_number(saved):
                names[jid] = saved                 # the name in your address book wins
            elif jid and saved:
                names.setdefault(jid, saved)
        # In many groups people appear under a hidden identity (@lid) instead of their number.
        # WhatsApp keeps the pairs, so a name known for one side can be used for the other.
        hidden = self._database("LID.sqlite")
        if hidden:
            for table, identity in (("ZWAZACCOUNT", "ZIDENTIFIER"), ("ZWAPHONENUMBERLIDPAIR", "ZLID")):
                if {identity, "ZPHONENUMBER"} <= self._columns(hidden, table):
                    for one, number in hidden.execute(
                            f"SELECT {identity}, ZPHONENUMBER FROM {table} WHERE ZPHONENUMBER IS NOT NULL"):
                        digits = str(number).partition("@")[0].lstrip("+")
                        aliases.setdefault(f"{str(one).partition('@')[0]}@lid", f"{digits}@s.whatsapp.net")
            hidden.close()
        for pair in aliases.items():
            known = [names[j] for j in pair if j in names and not is_number(names[j])]
            if known:
                best = next((n for n in known if not n.startswith("~")), known[0])
                for jid in pair:
                    names[jid] = best
        return names, aliases

    def name_of(self, jid: str) -> str:
        if not jid:
            return ""
        known = self.names.get(jid) or self.names.get(self.aliases.get(jid, ""))
        if known:
            return known
        user, _, server = self.aliases.get(jid, jid).partition("@")
        return f"+{user}" if server == "s.whatsapp.net" and user.isdigit() else user

    # --- chats and messages -------------------------------------------------------------------

    def chats(self) -> Iterator[Chat]:
        columns = self._select(self.db, "ZWACHATSESSION", "s",
                               ["ZCONTACTJID", "ZPARTNERNAME", "ZARCHIVED", "ZGROUPINFO"])
        pictures = self._pictures()
        for row in self.db.execute(f"SELECT {columns} FROM ZWACHATSESSION s"):
            jid = row["s_ZCONTACTJID"]
            if not jid or jid.endswith("@status"):
                continue
            title = tidy(row["s_ZPARTNERNAME"] or "")
            yield Chat(jid=jid, name=self.name_of(jid) if is_number(title) else title, group=jid.endswith("@g.us"),
                       archived=bool(row["s_ZARCHIVED"]), picture=pictures.get(jid.partition("@")[0]))

    def _pictures(self) -> dict[str, Stored]:
        """Profile photos are Media/Profile/<number>-<time>.jpg or .thumb; prefer newest full size."""
        best: dict[str, tuple] = {}
        for relative in self.files:
            if not relative.startswith("Media/Profile/"):
                continue
            stem, _, ext = relative.rsplit("/", 1)[1].rpartition(".")
            user, _, when = stem.rpartition("-")
            if user and ext in ("jpg", "thumb"):
                rank = (ext == "jpg", when)
                if user not in best or rank > best[user][0]:
                    best[user] = (rank, relative)
        found = {user: self.path_of(relative) for user, (_, relative) in best.items()}
        return {user: path for user, path in found.items() if path}

    def message_count(self) -> int:
        return self.db.execute("SELECT count(*) FROM ZWAMESSAGE").fetchone()[0]

    def messages(self) -> Iterator[Message]:
        message = self._select(self.db, "ZWAMESSAGE", "m", [
            "Z_PK", "ZISFROMME", "ZMESSAGETYPE", "ZSTARRED", "ZSORT", "ZMESSAGEDATE", "ZTEXT",
            "ZFROMJID", "ZSTANZAID", "ZPUSHNAME", "ZGROUPEVENTTYPE"])
        item = self._select(self.db, "ZWAMEDIAITEM", "i", [
            "Z_PK", "ZAUTHORNAME", "ZMEDIALOCALPATH", "ZXMPPTHUMBPATH", "ZFILESIZE", "ZMOVIEDURATION", "ZTITLE",
            "ZVCARDSTRING", "ZVCARDNAME", "ZLATITUDE", "ZLONGITUDE", "ZMETADATA"])
        info = "r.ZRECEIPTINFO" if "ZRECEIPTINFO" in self._columns(self.db, "ZWAMESSAGEINFO") else "NULL"
        info_join = "LEFT JOIN ZWAMESSAGEINFO r ON r.ZMESSAGE = m.Z_PK" if info != "NULL" else ""
        rows = self.db.execute(f"""
            SELECT s.ZCONTACTJID AS chat, g.ZMEMBERJID AS member, {info} AS receipts, {message}, {item}
            FROM ZWAMESSAGE m
            JOIN ZWACHATSESSION s ON s.Z_PK = m.ZCHATSESSION
            LEFT JOIN ZWAGROUPMEMBER g ON g.Z_PK = m.ZGROUPMEMBER
            LEFT JOIN ZWAMEDIAITEM i ON i.ZMESSAGE = m.Z_PK
            {info_join}
            GROUP BY m.Z_PK
            ORDER BY m.ZCHATSESSION, m.ZSORT, m.Z_PK""")
        for row in rows:
            built = self._message(row)
            if built:
                yield built

    def _message(self, row) -> Optional[Message]:
        chat, raw_type = row["chat"], row["m_ZMESSAGETYPE"] or 0
        if not chat or chat.endswith("@status") or raw_type == POLL_VOTE:
            return None
        kind = KINDS.get(raw_type)
        if kind is None:
            self.unknown_types[raw_type] = self.unknown_types.get(raw_type, 0) + 1
            kind = "other"
        from_me = bool(row["m_ZISFROMME"])
        ts = (row["m_ZMESSAGEDATE"] or -APPLE_EPOCH) + APPLE_EPOCH
        text = row["m_ZTEXT"] or ""
        # Rows without WhatsApp's own ID (some system notices) get a stable one from their content.
        mid = row["m_ZSTANZAID"] or "local-" + hashlib.sha1(
            f"{chat}|{ts:.3f}|{raw_type}|{text}".encode()).hexdigest()[:20]
        sender = "" if from_me else (row["member"] or (row["m_ZFROMJID"] if not chat.endswith("@g.us") else "") or "")
        media = self._media(row, kind) if row["i_Z_PK"] is not None else None
        extra = {}
        if kind == "system":
            extra["event"] = row["m_ZGROUPEVENTTYPE"] or 0
        reactions = reactions_in(row["receipts"])
        if reactions:
            extra["reactions"] = [[emoji, self.name_of(who) if who else "You"] for emoji, who in reactions]
        if kind == "poll":
            extra["poll"] = poll_in(row["receipts"])
            text = text or (extra["poll"] or {}).get("q", "")
        if kind == "call":
            extra["call"] = call_in(row["i_ZMETADATA"])
        if kind == "contact" and row["i_ZVCARDSTRING"]:
            extra["vcard"] = row["i_ZVCARDSTRING"]
            text = text or row["i_ZVCARDNAME"] or ""
        if kind in ("image", "video", "gif") and not text:
            text = row["i_ZTITLE"] or ""   # caption
        if kind == "document" and media:
            # WhatsApp repeats the file's name as the text. What the sender wrote is in the title.
            text = next((t for t in (text, row["i_ZTITLE"]) if t and not same_name(t, media.name)), "")
        if kind == "other":
            # Newer message types we have no name for: go by what they carry.
            extra["type"] = raw_type
            kind = BY_EXTENSION.get(media.ext, "document") if media and media.path else "text" if text else "other"
            if media and not media.path:
                media = None
        return Message(
            chat=chat, mid=mid, ts=ts, sort=row["m_ZSORT"] or 0, from_me=from_me, sender=sender,
            kind=kind, raw_type=raw_type, text=text, reply_to=quoted_id(row["i_ZMETADATA"]),
            starred=bool(row["m_ZSTARRED"]), edited=is_edited(raw_type, row["m_ZPUSHNAME"]),
            media=media, extra=extra)

    def loose_files(self) -> Iterator[tuple[str, str, Stored]]:
        """Media in WhatsApp's folders that no message points to: (chat, extension, file)."""
        used = {"Message/" + local.lstrip("/") for (local,) in self.db.execute(
            "SELECT ZMEDIALOCALPATH FROM ZWAMEDIAITEM WHERE ZMEDIALOCALPATH IS NOT NULL")}
        for relative in self.files:
            ext = Path(relative).suffix.lstrip(".").lower()
            if relative.startswith("Message/Media/") and relative not in used and ext not in PREVIEWS:
                stored = self.path_of(relative)
                if stored:
                    yield relative.split("/")[2], ext, stored

    def _media(self, row, kind: str) -> Optional[Media]:
        local = row["i_ZMEDIALOCALPATH"] or ""
        if kind == "location":
            return Media(path=None, lat=row["i_ZLATITUDE"], lon=row["i_ZLONGITUDE"])
        if kind in ("text", "system", "deleted", "contact", "poll", "call") and not local:
            return None

        def find(relative: str) -> Optional[Stored]:
            relative = relative.lstrip("/")
            return self.path_of("Message/" + relative) or self.path_of(relative) if relative else None

        mime = row["i_ZVCARDSTRING"] or ""
        ext = Path(local).suffix.lstrip(".").lower()
        title = row["i_ZTITLE"] or ""
        return Media(
            path=find(local), thumb=find(row["i_ZXMPPTHUMBPATH"] or ""), ext=ext,
            name=(row["i_ZAUTHORNAME"] or title or row["m_ZTEXT"] or "").strip() if kind == "document" else "", mime=mime if "/" in mime and len(mime) < 120 else "",
            size=row["i_ZFILESIZE"] or 0, duration=int(row["i_ZMOVIEDURATION"] or 0))


def find_device_folder(backups: Path) -> Path:
    folders = [p for p in Path(backups).iterdir() if (p / "Manifest.db").is_file()]
    if len(folders) != 1:
        raise FileNotFoundError(f"Expected one finished iPhone backup in {backups}, found {len(folders)}.")
    return folders[0]


if __name__ == "__main__":
    import sys
    import keychain
    with WhatsAppBackup(find_device_folder(Path(sys.argv[1])), keychain.read(keychain.IPHONE_PASSWORD)) as backup:
        kinds, with_file, without_file = {}, 0, 0
        for m in backup.messages():
            kinds[m.kind] = kinds.get(m.kind, 0) + 1
            if m.media and m.kind != "location":
                with_file += m.media.path is not None
                without_file += m.media.path is None
        print(json.dumps({"chats": sum(1 for _ in backup.chats()), "rows": backup.message_count(),
                          "kinds": kinds, "media_present": with_file, "media_missing": without_file,
                          "unknown_types": backup.unknown_types}, indent=1))
