"""Receive Apple's normal iPhone backup, but store its small files inside large ones.

The iPhone is asked for exactly the same backup as Finder makes. Only the way this Mac puts the
pieces on disk differs. The phone's own records (Manifest, Status, Info) stay ordinary files, and
at the end the phone itself checks that every file it lists has arrived.
"""
import re
import shutil
import sqlite3
import struct
import tempfile
import time
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path

from pymobiledevice3.exceptions import ConnectionTerminatedError
from pymobiledevice3.services.device_link import (
    CODE_ERROR_REMOTE, CODE_FORMAT, CODE_SUCCESS, SIZE_FORMAT, DeviceLink)
from pymobiledevice3.services.mobilebackup2 import Mobilebackup2Service

from packs import Packs, Place

PAYLOAD = re.compile(r"[0-9a-f]{40}")
BUCKET = re.compile(r"[0-9a-f]{2}")


def clean(path: str) -> str:
    parts = [p for p in path.split("/") if p not in ("", ".")]
    if ".." in parts:
        raise ValueError(f"The phone sent a path outside the backup: {path!r}")
    return "/".join(parts)


class Shelf:
    """The backup's folder tree, kept in memory. Moving or listing files never touches the disk."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.packs = Packs(self.root / "packs")
        self.index = self.root / "index.db"
        self.files: dict[str, tuple[Place, float]] = {}
        self.folders: dict[str, set[str]] = {}
        if self.index.is_file():
            with sqlite3.connect(f"file:{self.index}?mode=ro", uri=True) as db:
                for path, pack, start, length, when in db.execute("SELECT * FROM files"):
                    self.put(path, Place(pack, start, length), when)

    def put(self, path: str, place: Place, when: float) -> None:
        self.files[path] = (place, when)
        self.add_folder(path.rpartition("/")[0]).add(path.rpartition("/")[2])

    def add_folder(self, path: str) -> set[str]:
        if path in self.folders:
            return self.folders[path]
        self.folders[path] = set()
        if path:
            parent, _, name = path.rpartition("/")
            self.add_folder(parent).add(name)
        return self.folders[path]

    def remove(self, path: str) -> None:
        for name in list(self.folders.get(path, ())):
            self.remove(f"{path}/{name}")
        self.folders.pop(path, None)
        self.files.pop(path, None)
        parent, _, name = path.rpartition("/")
        self.folders.get(parent, set()).discard(name)

    def copy(self, source: str, target: str) -> None:
        if source in self.files:
            self.put(target, *self.files[source])
        elif source in self.folders:
            self.add_folder(target)
            for name in list(self.folders[source]):
                self.copy(f"{source}/{name}", f"{target}/{name}")

    def has(self, path: str) -> bool:
        return path in self.files or path in self.folders

    def save(self) -> None:
        """Written on the Mac's own disk first, then copied across in one go."""
        self.packs.flush()
        with tempfile.TemporaryDirectory() as folder:
            draft = Path(folder) / "index.db"
            db = sqlite3.connect(draft)
            db.execute("CREATE TABLE files(path TEXT PRIMARY KEY, pack INT, start INT, length INT, at REAL) WITHOUT ROWID")
            db.executemany("INSERT INTO files VALUES(?,?,?,?,?)",
                           ((path, p.pack, p.start, p.length, when) for path, (p, when) in sorted(self.files.items())))
            db.commit()
            db.close()
            shutil.copyfile(draft, self.index.with_suffix(".new"))
        self.index.with_suffix(".new").replace(self.index)


class PackedLink(DeviceLink):
    def __init__(self, service, root: Path, shelf: Shelf):
        super().__init__(service, root)
        self.shelf = shelf

    def real(self, path: str) -> Path:
        return self.root_path / path

    async def upload_files(self, _message) -> None:
        packs = self.shelf.packs
        while device_name := await self._prefixed_recv():
            path = clean(await self._prefixed_recv())
            (size,) = struct.unpack(SIZE_FORMAT, await self._recvall(struct.calcsize(SIZE_FORMAT)))
            (code,) = struct.unpack(CODE_FORMAT, await self._recvall(struct.calcsize(CODE_FORMAT)))
            size -= struct.calcsize(CODE_FORMAT)
            packed = PAYLOAD.fullmatch(path.rpartition("/")[2]) is not None
            if packed:
                packs.begin()
                size, code = await self._consume_file_transfer(size, code, packs)
            else:
                self.real(path).parent.mkdir(parents=True, exist_ok=True)
                with open(self.real(path), "wb") as out:
                    size, code = await self._consume_file_transfer(size, code, out)
            if code == CODE_ERROR_REMOTE:            # the phone could not read this one; it says so itself
                await self._recvall(size)
                continue
            if code != CODE_SUCCESS:
                raise OSError(f"The iPhone sent an unexpected answer ({code}) for {device_name}")
            if packed:
                self.shelf.put(path, packs.finish(), time.time())
        await self.status_response(0)

    async def create_directory(self, message) -> None:
        path = clean(message[1])
        self.shelf.add_folder(path)
        if not BUCKET.fullmatch(path.rpartition("/")[2]):
            self.real(path).mkdir(parents=True, exist_ok=True)
        await self.status_response(0)

    async def move_items(self, message) -> None:
        for source, target in message[1].items():
            source, target = clean(source), clean(target)
            if self.shelf.has(source):
                if source in self.shelf.files:
                    self.shelf.remove(target)
                self.shelf.copy(source, target)
                self.shelf.remove(source)
            if not PAYLOAD.fullmatch(source.rpartition("/")[2]) and self.real(source).exists():
                self.real(target).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(self.real(source), self.real(target))
        await self.status_response(0)

    async def copy_item(self, message) -> None:
        source, target = clean(message[1]), clean(message[2])
        self.shelf.copy(source, target)
        real = self.real(source)
        if real.is_dir():
            shutil.copytree(real, self.real(target), dirs_exist_ok=True)
        elif real.is_file():
            self.real(target).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(real, self.real(target))
        await self.status_response(0)

    async def remove_items(self, message) -> None:
        for path in map(clean, message[1]):
            if not path or path in ("packs", "index.db"):
                raise ValueError("The phone asked to remove the backup folder itself")
            self.shelf.remove(path)
            if not PAYLOAD.fullmatch(path.rpartition("/")[2]):
                real = self.real(path)
                if real.is_dir():
                    shutil.rmtree(real)
                else:
                    real.unlink(missing_ok=True)
        await self.status_response(0)

    async def contents_of_directory(self, message) -> None:
        path = clean(message[1])
        found = {}

        def entry(kind: str, size: int, when: float):
            return {"DLFileType": kind, "DLFileSize": size,
                    "DLFileModificationDate": datetime.fromtimestamp(when, timezone.utc).replace(tzinfo=None)}

        for name in self.shelf.folders.get(path, ()):
            held = self.shelf.files.get(f"{path}/{name}" if path else name)
            found[name] = entry("DLFileTypeRegular", held[0].length, held[1]) if held else entry(
                "DLFileTypeDirectory", 0, time.time())
        if not BUCKET.fullmatch(path.rpartition("/")[2]) and self.real(path).is_dir():
            for item in self.real(path).iterdir():
                facts = item.stat()
                found[item.name] = entry("DLFileTypeDirectory" if item.is_dir() else "DLFileTypeRegular",
                                         facts.st_size, facts.st_mtime)
        await self.status_response(0, status_dict=found)


class PackedBackupService(Mobilebackup2Service):
    @asynccontextmanager
    async def device_link(self, backup_directory, filter_callback=None, password=""):
        if filter_callback:
            raise ValueError("Packed backups are always complete")
        await self.connect()
        shelf = Shelf(backup_directory)
        link = PackedLink(self._service, Path(backup_directory), shelf)
        await link.version_exchange()
        await self.version_exchange(link)
        try:
            yield link
        finally:
            shelf.save()
            shelf.packs.close()
            with suppress(ConnectionTerminatedError):
                await link.disconnect()
