"""Keep many small files inside a few large ones.

A phone backup has well over a hundred thousand small files. A spinning disk needs a moment for
each one, which can turn a one-hour backup into a day. Written one after another into large
files, the same content goes as fast as the disk can write.
"""
from dataclasses import dataclass
from pathlib import Path

PACK_LIMIT = 2 << 30
BUFFER = 8 << 20


@dataclass(frozen=True)
class Place:
    pack: int
    start: int
    length: int


class Packs:
    def __init__(self, folder: Path, limit: int = PACK_LIMIT):
        self.folder, self.limit = Path(folder), limit
        self.folder.mkdir(parents=True, exist_ok=True)
        self._number = max((int(p.stem[5:]) for p in self.folder.glob("pack-*.bin")), default=1)
        self._file = None
        self._start = 0

    def path(self, pack: int) -> Path:
        return self.folder / f"pack-{pack:05d}.bin"

    def begin(self) -> None:
        if self._file and self._file.tell() >= self.limit:
            self.close()
            self._number += 1
        if not self._file:
            self._file = open(self.path(self._number), "ab", buffering=BUFFER)
            if self._file.tell() >= self.limit:
                return self.begin()
        self._start = self._file.tell()

    def write(self, chunk: bytes) -> None:
        self._file.write(chunk)

    def finish(self) -> Place:
        return Place(self._number, self._start, self._file.tell() - self._start)

    def add(self, content: bytes) -> Place:
        self.begin()
        self.write(content)
        return self.finish()

    def flush(self) -> None:
        if self._file:
            self._file.flush()

    def close(self) -> None:
        if self._file:
            self._file.close()
            self._file = None
