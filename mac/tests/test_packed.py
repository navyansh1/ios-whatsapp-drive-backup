"""The packed receiver must answer the phone exactly like the ordinary one."""
import asyncio
import hashlib
import os
import random
import shutil
import struct
import sys
from pathlib import Path

import pytest
from pymobiledevice3.services.device_link import (
    CODE_ERROR_REMOTE, CODE_FILE_DATA, CODE_FORMAT, CODE_SUCCESS, SIZE_FORMAT, DeviceLink)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from packed_backup import PackedLink, Shelf  # noqa: E402
from packs import Packs  # noqa: E402
from test_archive import FRIEND, FakePhone, protect, row, archive, phone  # noqa: E402, F401
from wa_archive import Archive, Report  # noqa: E402
from wa_reader import WhatsAppBackup, find_device_folder  # noqa: E402

UDID = "FAKE-UDID"


class FakeService:
    """Plays the phone's side of the conversation."""

    def __init__(self):
        self.incoming, self.answers = b"", []

    async def recvall(self, size):
        data, self.incoming = self.incoming[:size], self.incoming[size:]
        assert len(data) == size
        return data

    async def sendall(self, data):
        self.answers.append(data)

    async def send_plist(self, message):
        self.answers.append(message)

    def sends(self, files, broken=()):
        text = lambda s: struct.pack(SIZE_FORMAT, len(s.encode())) + s.encode()  # noqa: E731
        frame = lambda code, data=b"": struct.pack(SIZE_FORMAT, len(data) + struct.calcsize(CODE_FORMAT)) + struct.pack(CODE_FORMAT, code) + data  # noqa: E731
        for name, content in files.items():
            self.incoming += text("/on/phone/" + name) + text(name)
            for i in range(0, len(content), 5000):
                self.incoming += frame(CODE_FILE_DATA, content[i:i + 5000])
            self.incoming += frame(CODE_ERROR_REMOTE, b"no") if name in broken else frame(CODE_SUCCESS)
        self.incoming += struct.pack(SIZE_FORMAT, 0)


def name(n, folder=UDID):
    digest = hashlib.sha1(str(n).encode()).hexdigest()
    return f"{folder}/{digest[:2]}/{digest}"


async def play(link, service, seen):
    """A first backup followed by an incremental one, in the order an iPhone does it."""
    rng = random.Random(3)
    snapshot = f"{UDID}/Snapshot"

    async def upload(files, broken=()):
        for path in files:
            await link.create_directory(["", path.rpartition("/")[0]])
        service.sends(files, broken)
        await link.upload_files([])

    async def look(*paths):
        for path in paths:
            service.answers.clear()
            await link.contents_of_directory(["", path])
            listing = service.answers[-1][3]
            seen.append((path, sorted((k, v["DLFileType"], v["DLFileSize"] if v["DLFileType"].endswith("Regular") else 0)
                                      for k, v in listing.items() if k not in ("packs", "index.db"))))

    first = {name(n, snapshot): rng.randbytes(rng.choice([0, 10, 4000, 12000])) for n in range(60)}
    await link.create_directory(["", snapshot])
    await upload(first | {f"{snapshot}/Manifest.db": b"one", f"{UDID}/Status.plist": b"s"})
    await look(UDID, snapshot, name(0, snapshot).rpartition("/")[0])
    await link.move_items(["", {name(n, snapshot): name(n) for n in range(60)} | {f"{snapshot}/Manifest.db": f"{UDID}/Manifest.db"}])
    await link.remove_items(["", [snapshot]])
    await look(UDID, *{name(n).rpartition("/")[0] for n in range(60)})
    # The second time: some files change, some are new, some are gone, one cannot be read.
    changed = {name(n, snapshot): b"changed" * n for n in range(5, 15)} | {name(99, snapshot): b"new"}
    await link.create_directory(["", snapshot])
    await upload(changed)
    await link.move_items(["", {path: path.replace("/Snapshot", "") for path in changed}])
    await link.remove_items(["", [name(20), name(21), name(777)]])
    await link.copy_item(["", name(30), name(1000)])
    await look(UDID, *{name(n).rpartition("/")[0] for n in [*range(60), 99, 1000]})


def test_same_answers_as_the_ordinary_receiver(tmp_path):
    results = []
    for kind in ("ordinary", "packed"):
        root, service, seen = tmp_path / kind, FakeService(), []
        (root / UDID).mkdir(parents=True)
        shelf = Shelf(root)
        link = DeviceLink(service, root) if kind == "ordinary" else PackedLink(service, root, shelf)
        asyncio.run(play(link, service, seen))
        if kind == "ordinary":
            held = {p.relative_to(root).as_posix(): p.read_bytes() for p in (root / UDID).rglob("*") if p.is_file()}
        else:
            shelf.save()
            again = Shelf(root)                     # what a later run would find on disk
            assert again.files.keys() == shelf.files.keys()
            held = {p.relative_to(root).as_posix(): p.read_bytes() for p in (root / UDID).rglob("*") if p.is_file()}
            for path, (place, _) in again.files.items():
                held[path] = again.packs.path(place.pack).read_bytes()[place.start:place.start + place.length]
        results.append((sorted(seen), held))
    assert results[0] == results[1]
    assert len(results[0][1]) > 55


def test_unreadable_file_on_the_phone_is_skipped(tmp_path):
    service, shelf = FakeService(), Shelf(tmp_path)
    link = PackedLink(service, tmp_path, shelf)
    # An error frame carries its message, so it is built by hand here.
    service.sends({name(1): b"fine", name(2): b""}, broken=[name(2)])
    asyncio.run(link.upload_files([]))
    assert list(shelf.files) == [name(1)]
    assert service.incoming == b""


@pytest.mark.parametrize("path", ["../outside", f"{UDID}/../../x"])
def test_paths_cannot_leave_the_backup(tmp_path, path):
    link = PackedLink(FakeService(), tmp_path, Shelf(tmp_path))
    with pytest.raises(ValueError):
        asyncio.run(link.create_directory(["", path]))


@pytest.mark.parametrize("password", ["", "correct horse"])
def test_whatsapp_is_read_from_a_packed_backup(phone, archive, password):  # noqa: F811
    folder = find_device_folder(phone.write())
    if password:
        protect(folder, password)
    shelf = Shelf(folder.parent)
    for bucket in [p for p in folder.iterdir() if p.is_dir()]:
        for file in bucket.iterdir():
            shelf.put(f"{folder.name}/{bucket.name}/{file.name}", shelf.packs.add(file.read_bytes()), 0)
        shutil.rmtree(bucket)
    shelf.save()
    with WhatsAppBackup(folder, password) as backup:
        report = archive.merge(backup)
    assert (report.new_messages, report.new_files, report.media_missing_on_phone) == (6, 2, 0)
    assert b"".join(archive.media(row(archive, "G2")["media"]).chunks()) == b"voice note"


def test_large_files_and_full_packs(tmp_path):
    made = Archive(tmp_path / "archive")
    made.packs = Packs(tmp_path / "archive" / "media", limit=1_000_000)
    contents = [os.urandom(size) for size in (70 << 20, 5, 900_000, 200_000, 64 << 20)]
    shas = []
    for content in contents + contents[:1]:              # the large one arrives twice
        (tmp_path / "file").write_bytes(content)
        shas.append(made.store_file(tmp_path / "file", "bin", "", Report()))
    made.save()
    assert shas[0] == shas[-1]
    for sha, content in zip(shas, contents):
        assert b"".join(made.media(sha).chunks()) == content
    made.close()
