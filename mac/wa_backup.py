"""One command for the whole job: open the disk, back up the iPhone, add what is new, upload it.

  wa_backup.py run            do everything
  wa_backup.py run --no-phone skip the iPhone and finish an earlier run (merge and upload)
  wa_backup.py disk FOLDER    use the archive in this folder; --create makes a new encrypted one there
  wa_backup.py password       set the iPhone's backup password, read from standard input
  add --json                  print one JSON event per line, for the Mac app

Nothing on the iPhone is ever changed or deleted by "run".
"""
import argparse
import asyncio
import fcntl
import json
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import keychain
import office
import phone_backup
import settings
from wa_archive import Archive
from wa_reader import WhatsAppBackup, WrongPassword, find_device_folder


class Problem(Exception):
    """Something the person can fix. The code lets the Mac app offer the right button."""

    def __init__(self, text: str, code: str = ""):
        super().__init__(text)
        self.code = code


class Events:
    def __init__(self, as_json: bool):
        self.as_json, self._last = as_json, 0.0

    def send(self, step: str, text: str, percent: float | None = None, **more):
        now = time.monotonic()
        if percent is not None and 0 < percent < 100 and now - self._last < 0.4:
            return
        self._last = now
        if self.as_json:
            print(json.dumps({"step": step, "text": text, "percent": percent, **more}), flush=True)
        else:
            print(f"{time.strftime('%H:%M:%S')} {text}" + (f" {percent:.0f}%" if percent is not None else ""), flush=True)


def open_archive() -> Path:
    config = settings.load()
    volume = Path(config["archive_volume"])
    if not volume.is_dir():
        image = Path(config["disk_image"])
        if not config["disk_image"]:
            raise Problem("No archive disk has been set up yet.", "setup")
        if not image.exists():
            raise Problem("Connect the hard disk that holds your archive, then try again.", "disk")
        password = keychain.read(config["keychain_item"])
        done = subprocess.run(["hdiutil", "attach", "-stdinpass", "-nobrowse", str(image)],
                              input=password, text=True, capture_output=True)
        if done.returncode or not volume.is_dir():
            raise Problem("The archive disk could not be opened. Unplug the hard disk, connect it again and retry.", "disk")
    return volume


def only_one():
    """Two backups at once would write to the same files. The lock ends with the program."""
    settings.FOLDER.mkdir(parents=True, exist_ok=True)
    lock = open(settings.FOLDER / "running.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise Problem("A backup is already running on this Mac.") from None
    return lock


IMAGE = "WhatsApp-Archive.sparsebundle"


def use_disk(folder: Path, create: bool) -> str:
    """Point the tool at another archive. The old one is closed and left exactly as it is."""
    config = settings.load()
    image = folder if folder.suffix == ".sparsebundle" else folder / IMAGE
    if not image.exists() and not create:
        raise Problem("There is no archive here yet.", "create")
    password = keychain.read(config["keychain_item"])
    if not image.exists():
        free = shutil.disk_usage(folder).free
        if free < phone_backup.MIN_FREE_GB * 1e9:
            raise Problem(f"This place has only {human(free)} free. An archive needs at least {phone_backup.MIN_FREE_GB} GB.")
        if not password:
            password = secrets.token_urlsafe(30)
            keychain.save(config["keychain_item"], password)
        done = subprocess.run(["hdiutil", "create", "-size", f"{int(free * 0.9 / 1e9)}g", "-type", "SPARSEBUNDLE", "-fs", "APFS",
                               "-encryption", "AES-256", "-volname", "WA Archive", "-stdinpass", str(image)],
                              input=password, text=True, capture_output=True)
        if done.returncode:
            raise Problem("The archive could not be created here. Is the disk write-protected?")
    volume = Path(config["archive_volume"])
    if volume.is_dir() and Path(config["disk_image"] or "/") != image:
        if subprocess.run(["hdiutil", "detach", str(volume)], capture_output=True).returncode:
            raise Problem("The current archive is still in use. Close anything that is using it and try again.")
    settings.save(disk_image=str(image))
    try:
        open_archive()
    except Problem:
        settings.save(disk_image=config["disk_image"])     # it did not open, so nothing changes
        raise
    return str(image)


def human(size: int) -> str:
    return f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{size / 1e6:.0f} MB"


def report(archive: Archive) -> dict:
    """What is safely stored, counted from checksums Drive confirmed."""
    one = lambda sql: archive.db.execute(sql).fetchone()  # noqa: E731
    files, size = one("SELECT count(*), coalesce(sum(size), 0) FROM media WHERE verified IS NOT NULL")
    waiting = one("SELECT count(*) FROM media WHERE verified IS NULL")[0]
    return {"messages": one("SELECT count(*) FROM messages")[0], "chats": one("SELECT count(*) FROM chats")[0],
            "files": files, "size": size, "waiting": waiting,
            "never_on_phone": one("""SELECT count(*) FROM messages WHERE media IS NULL
                AND kind IN ('image', 'video', 'gif', 'audio', 'document', 'sticker')""")[0]}


def run(events: Events, use_phone: bool) -> None:
    import wa_upload
    events.send("disk", "Opening the archive disk")
    volume = open_archive()

    if use_phone:
        try:
            asyncio.run(phone_backup.back_up(volume, lambda text, percent=None, **more:
                                             events.send("phone", text, percent, **more)))
        except phone_backup.PhoneProblem as error:
            raise Problem(str(error), error.code) from error

    if not keychain.read(keychain.DRIVE_REFRESH_TOKEN):
        raise Problem("Google Drive is not connected yet.", "drive")
    events.send("read", "Reading chats", 0)
    archive = Archive(volume / "archive")
    uploader = None
    try:
        drive = wa_upload.Drive()
        places = wa_upload.folders(drive)
        uploader = wa_upload.Uploader(archive, drive, places["media"])
        with WhatsAppBackup(find_device_folder(volume / phone_backup.FOLDER), keychain.read(keychain.IPHONE_PASSWORD)) as backup:
            added = archive.merge(backup, on_save=uploader.queue_new, progress=lambda done, total: events.send(
                "read", f"Adding messages and media ({uploader.done:,} files already uploaded)", 100 * done / max(1, total)))
        office.make_copies(archive, added, lambda done, total: events.send(
            "read", f"Preparing documents for your phone, {done:,} of {total:,}", 100 * done / max(1, total)))
        uploader.queue_new()
        events.send("read", f"{added.new_messages:,} new messages, {added.new_files:,} new files ({human(added.new_bytes)})", 100)

        # The chats go first, so they can be read on the phone while the media is still on its way.
        events.send("upload", "Preparing chats for your phone")
        with tempfile.TemporaryDirectory() as out:
            wa_upload.upload_package(archive, drive, places["app"], Path(out), lambda done, total: events.send(
                "upload", f"Making small previews, {done:,} of {total:,}", 100 * done / max(1, total)))
        wa_upload.publish_key()
        events.send("upload", "Your chats can be opened on your phone now. Media is still uploading.", chats_ready=True)
        uploader.finish(lambda done, total, size: events.send(
            "upload", f"Uploading {done:,} of {total:,} files ({human(size)})", 100 * done / max(1, total)))
        final = report(archive)
        (settings.FOLDER / "last-success").touch()
        events.send("done", f"Done. {final['messages']:,} messages and {final['files']:,} files ({human(final['size'])}) "
                            f"are in Google Drive and checked.", 100, report=final)
    finally:
        if uploader:
            uploader.stop()
        archive.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Back up WhatsApp from an iPhone to Google Drive.")
    parser.add_argument("action", choices=["run", "password", "disk", "google"])
    parser.add_argument("folder", nargs="?")
    parser.add_argument("--create", action="store_true")
    parser.add_argument("--no-phone", action="store_true")
    parser.add_argument("--json", action="store_true")
    options = parser.parse_args()
    events = Events(options.json)
    try:
        if options.action == "password":
            asyncio.run(phone_backup.set_password(sys.stdin.readline().rstrip("\n")))
            events.send("password", "The backup password is set.")
        elif options.action == "google":
            import drive_login
            try:
                trouble = drive_login.finish_in_app(json.loads(sys.stdin.readline()))
            except (OSError, KeyError, ValueError):
                trouble = "Google Drive could not be connected. Please try again."
            if trouble:
                raise Problem(trouble, "google")
            events.send("settings", "Google Drive is connected.")
        elif options.action == "disk":
            lock = only_one()  # noqa: F841
            events.send("disk", "Opening the archive")
            events.send("settings", use_disk(Path(options.folder or ""), options.create))
        else:
            lock = only_one()  # noqa: F841  held until the program ends
            run(events, not options.no_phone)
        return 0
    except (Problem, phone_backup.PhoneProblem) as error:
        events.send("problem", str(error), code=error.code)
    except WrongPassword as error:
        events.send("problem", str(error), code="password")
    except KeyboardInterrupt:
        events.send("problem", "Stopped. Run it again to continue where it left off.")
    except Exception as error:
        events.send("problem", f"Something went wrong: {error}. Nothing was lost. Run it again to continue.",
                    detail=type(error).__name__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
