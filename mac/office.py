"""PDF copies of Word and PowerPoint files, so a phone can open them, and small pictures of first pages.

Browsers cannot show these files well. The Mac can: its own preview is turned into a PDF once per file,
kept in the archive beside the original, and opened by the same viewer as every other PDF.
"""
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from wa_reader import Stored

HELPER = Path(__file__).resolve().parent / "papers"       # built from papers.swift by install.sh
OFFICE = ("doc", "docx", "docm", "dot", "dotx", "odt", "pages",
          "ppt", "pptx", "pptm", "pps", "ppsx", "pot", "potx", "odp", "key")
DRAWN = ("pdf", "jpg", "jpeg", "png", "heic", "heif", "gif", "webp", "tif", "tiff", "bmp")


def to_pdf(source: Stored, ext: str) -> bytes | None:
    """The document as a PDF, or None when the Mac cannot show it."""
    with tempfile.TemporaryDirectory(prefix="wa-office-") as folder:
        place = Path(folder)
        try:
            source.copy_to(place / f"file.{ext}")
            subprocess.run(["qlmanage", "-p", "-o", folder, str(place / f"file.{ext}")], capture_output=True, timeout=60)
            preview = next(place.glob("*.qlpreview"), None)
            if not preview:
                return None
            ready = preview / "Preview.pdf"
            if not ready.is_file():
                ready = place / "made.pdf"
                if not (preview / "Preview.html").is_file() or subprocess.run(
                        [HELPER, "pdf", preview, ready], capture_output=True, timeout=90).returncode:
                    return None
            content = ready.read_bytes()
        except (OSError, subprocess.TimeoutExpired):
            return None
    return content if content.startswith(b"%PDF") else None


def make_copies(archive, report, progress=lambda done, total: None, convert=to_pdf) -> int:
    """Make the copies that are missing. A file that cannot be shown is remembered and not tried again."""
    if convert is to_pdf and not HELPER.is_file():
        return 0
    archive.save()                       # the originals must be on the disk before they are read back
    marks, made = ",".join("?" * len(OFFICE)), 0
    todo = archive.db.execute(f"""SELECT DISTINCT media.* FROM media JOIN messages ON messages.media = media.sha
        WHERE lower(media.ext) IN ({marks}) AND media.sha NOT IN (SELECT sha FROM copies)""", OFFICE).fetchall()
    with ThreadPoolExecutor(4) as pool, tempfile.TemporaryDirectory(prefix="wa-copies-") as folder:
        copies = pool.map(lambda row: convert(archive.stored(row), row["ext"].lower()), todo)
        for count, (row, content) in enumerate(zip(todo, copies), 1):
            sha = ""
            if content:
                place = Path(folder) / "copy.pdf"
                place.write_bytes(content)
                sha, made = archive.store_file(place, "pdf", "application/pdf", report), made + 1
            archive.db.execute("INSERT OR REPLACE INTO copies VALUES(?, ?)", (row["sha"], sha))
            if count % 20 == 0 or count == len(todo):
                archive.save()
                progress(count, len(todo))
    return made


def first_page(source: Stored, ext: str) -> tuple[bytes, int, int] | None:
    """A JPEG of a PDF's first page or of a picture, with the original's width and height."""
    if not HELPER.is_file():
        return None
    with tempfile.TemporaryDirectory(prefix="wa-page-") as folder:
        place, out = Path(folder) / f"file.{ext}", Path(folder) / "page.jpg"
        source.copy_to(place)
        done = subprocess.run([HELPER, "thumb"], input=f"{place}\t{out}\n", text=True, capture_output=True, timeout=40)
        size = done.stdout.split()
        return (out.read_bytes(), int(size[0]), int(size[1])) if len(size) == 2 and out.is_file() else None
