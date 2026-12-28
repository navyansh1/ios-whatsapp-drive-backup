"""Copy the archive to Google Drive and give the phone app what it needs to read it.

Safe to stop and run again at any time: each file gets its Drive ID before it is sent, so a
repeated run can never create a second copy. A file only counts as safe once the checksum Drive
reports matches the one calculated on this Mac.
"""
import json
import subprocess
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

import requests

import drive_login
import keychain
import settings
from wa_archive import Archive
from wa_export import export
from wa_reader import Stored

API = "https://www.googleapis.com/drive/v3/files"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
FOLDER = "application/vnd.google-apps.folder"
FIELDS = "id,size,md5Checksum"
CHUNK = 8 * 1024 * 1024
WORKERS = 12
SMALL = 4 * 1024 * 1024             # sent in one request instead of two


class Drive:
    def __init__(self, get_token=drive_login.access_token, pause=time.sleep):
        self._get_token, self._pause = get_token, pause
        self._token, self._until, self._lock = "", 0.0, threading.Lock()
        self._local = threading.local()

    def _headers(self, extra=None) -> dict:
        with self._lock:
            if time.time() > self._until:
                self._token, self._until = self._get_token(), time.time() + 45 * 60
            return {"Authorization": f"Bearer {self._token}", **(extra or {})}

    def call(self, method: str, url: str, accept=(200, 201), headers=None, **more) -> requests.Response:
        if not hasattr(self._local, "session"):
            self._local.session = requests.Session()
        for attempt in range(7):
            try:
                answer = self._local.session.request(
                    method, url, headers=self._headers(headers), timeout=120, **more)
            except requests.RequestException:
                if attempt == 6:
                    raise
            else:
                if answer.status_code in accept:
                    return answer
                if answer.status_code == 401:
                    self._until = 0
                busy = answer.status_code == 403 and "ateLimitExceeded" in answer.text
                if not (busy or answer.status_code in (401, 429) or answer.status_code >= 500) or attempt == 6:
                    raise RuntimeError(f"Google Drive answered {answer.status_code}: {answer.text[:300]}")
            self._pause(min(60, 2 ** attempt))
        raise AssertionError("unreachable")

    def new_ids(self, count: int) -> list[str]:
        ids = []
        while len(ids) < count:
            step = min(1000, count - len(ids))
            ids += self.call("GET", f"{API}/generateIds", params={"count": step, "type": "files"}).json()["ids"]
        return ids

    def folder(self, name: str, parent: str = "") -> str:
        body = {"name": name, "mimeType": FOLDER, **({"parents": [parent]} if parent else {})}
        return self.call("POST", API, json=body, params={"fields": "id"}).json()["id"]

    def find(self, name: str, parent: str = "root") -> str:
        """The newest file or folder of that name that My Attic made there, or an empty string."""
        found = self.call("GET", API, params={"q": f"name = '{name}' and '{parent}' in parents and trashed = false",
                                              "orderBy": "modifiedTime desc", "pageSize": 1, "fields": "files(id)"}).json().get("files")
        return found[0]["id"] if found else ""

    def exists(self, file_id: str) -> bool:
        answer = self.call("GET", f"{API}/{file_id}", accept=(200, 404), params={"fields": "id,trashed"})
        return answer.status_code == 200 and not answer.json().get("trashed")

    def details(self, file_id: str) -> dict:
        return self.call("GET", f"{API}/{file_id}", params={"fields": FIELDS}).json()

    def send(self, path: Path | Stored, file_id: str, name: str, mime: str, parent: str) -> dict:
        """Upload a new file under an ID chosen beforehand. Returns what Drive now holds."""
        size = path.length if isinstance(path, Stored) else path.stat().st_size
        facts = {"id": file_id, "name": name, "parents": [parent]}
        if 0 < size <= SMALL:
            content = b"".join(path.chunks()) if isinstance(path, Stored) else path.read_bytes()
            edge = f"part-{file_id}"
            body = (f"--{edge}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(facts)}\r\n"
                    f"--{edge}\r\nContent-Type: {mime}\r\n\r\n").encode() + content + f"\r\n--{edge}--".encode()
            answer = self.call("POST", UPLOAD, accept=(200, 409), data=body,
                               params={"uploadType": "multipart", "fields": FIELDS},
                               headers={"Content-Type": f"multipart/related; boundary={edge}"})
            return self.details(file_id) if answer.status_code == 409 else answer.json()
        start = self.call("POST", UPLOAD, accept=(200, 409), params={"uploadType": "resumable", "fields": FIELDS},
                          headers={"X-Upload-Content-Type": mime, "X-Upload-Content-Length": str(size)},
                          json=facts)
        if start.status_code == 409:                 # an earlier run already finished this one
            return self.details(file_id)
        return self._send_content(start.headers["Location"], path, size, mime)

    def replace(self, path: Path, file_id: str, mime: str) -> dict:
        size = path.stat().st_size
        start = self.call("PATCH", f"{UPLOAD}/{file_id}", params={"uploadType": "resumable", "fields": FIELDS},
                          headers={"X-Upload-Content-Type": mime, "X-Upload-Content-Length": str(size)}, json={})
        return self._send_content(start.headers["Location"], path, size, mime)

    def _send_content(self, address: str, path: Path | Stored, size: int, mime: str) -> dict:
        if size == 0:
            return self.call("PUT", address, headers={"Content-Type": mime}, data=b"").json()
        position = 0
        base, file = (path.start, path.path) if isinstance(path, Stored) else (0, path)
        with open(file, "rb") as stream:
            while True:
                stream.seek(base + position)
                chunk = stream.read(min(CHUNK, size - position))
                answer = self.call("PUT", address, accept=(200, 201, 308), data=chunk, headers={
                    "Content-Type": mime, "Content-Range": f"bytes {position}-{position + len(chunk) - 1}/{size}"})
                if answer.status_code != 308:
                    return answer.json()
                kept = answer.headers.get("Range")   # Drive may keep less than was sent
                position = int(kept.rsplit("-", 1)[1]) + 1 if kept else 0


def folders(drive: Drive, archive: Archive | None = None) -> dict:
    known = settings.load().get("drive_folders")
    if known:
        return known
    # New on this Mac. The same Google account may have a backup from an earlier Mac, which is then continued.
    top = drive.find("WhatsApp Archive") or drive.folder("WhatsApp Archive")
    known = {"top": top, **{key: drive.find(name, top) or drive.folder(name, top) for key, name in (("media", "Media"), ("app", "Phone app data"))}}
    index = drive.find("index.json", known["app"])
    if archive:
        start_over_elsewhere(archive, drive)
    settings.save(drive_folders=known, drive_package={"index.json": index} if index else {})
    return known


def start_over_elsewhere(archive: Archive, drive: Drive) -> None:
    """A disk that was backed up to another Google account: nothing of it is in this Drive, so everything has to be sent again."""
    some = archive.db.execute("SELECT drive_id FROM media WHERE verified IS NOT NULL ORDER BY random() LIMIT 5").fetchall()
    if some and not any(drive.exists(row["drive_id"]) for row in some):
        archive.db.execute("UPDATE media SET drive_id = NULL, verified = NULL")
        archive.db.commit()


class Uploader:
    """Sends media in the background while the archive is still being filled.

    Only the worker threads talk to Drive, and only the calling thread writes to the archive.
    """
    ROUNDS = 5

    def __init__(self, archive: Archive, drive: Drive, parent: str):
        self.archive, self.drive, self.parent = archive, drive, parent
        self.pool = ThreadPoolExecutor(WORKERS)
        self.jobs: dict = {}
        self.ids: list[str] = []
        self.tries: dict[str, int] = {}
        self.failed: dict[str, str] = {}
        self.last_row = self.total = self.done = self.sent = 0

    def queue_new(self) -> None:
        """Send everything added to the archive since the last call that Drive has not confirmed."""
        db = self.archive.db
        self.archive.save()
        fresh = db.execute("SELECT rowid, sha FROM media WHERE drive_id IS NULL AND rowid > ?", (self.last_row,)).fetchall()
        if fresh:
            if len(self.ids) < len(fresh):
                self.ids += self.drive.new_ids(max(1000, len(fresh)))
            db.executemany("UPDATE media SET drive_id = ? WHERE sha = ?", [(self.ids.pop(), r["sha"]) for r in fresh])
            db.commit()                              # remembered before anything is sent
        rows = db.execute("""
            SELECT media.rowid AS at, media.*, max(messages.ts) AS ts, coalesce(chats.name, other.name) AS chat,
              loose.sha IS NOT NULL AND messages.media IS NULL AS leftover,
              media.sha IN (SELECT pdf FROM copies) AS copy FROM media
            LEFT JOIN messages ON messages.media = media.sha LEFT JOIN chats ON chats.jid = messages.chat
            LEFT JOIN loose ON loose.sha = media.sha LEFT JOIN chats other ON other.jid = loose.chat
            WHERE media.verified IS NULL AND media.rowid > ? GROUP BY media.rowid ORDER BY media.rowid""",
                          (self.last_row,)).fetchall()
        for row in rows:
            self.jobs[self.pool.submit(self._send, row)] = row
            self.last_row = row["at"]
            self.total += 1
        self.collect()

    def _send(self, row) -> bool:
        day = time.strftime("%Y-%m-%d", time.localtime(row["ts"])) if row["ts"] else "PDF copy" if row["copy"] else "Leftover" if row["leftover"] else "Profile photo"
        chat = "".join(c for c in (row["chat"] or "") if c.isalnum() or c in " -_").strip()[:40]
        name = " ".join(p for p in (day, chat, row["sha"][:8]) if p) + (f".{row['ext']}" if row["ext"] else "")
        held = self.drive.send(self.archive.stored(row), row["drive_id"], name,
                               (row["mime"] or "").split(";")[0] or "application/octet-stream", self.parent)
        return held.get("md5Checksum") == row["md5"] and int(held.get("size", -1)) == row["size"]

    def collect(self) -> None:
        """Record what has arrived. A file that failed goes to the back of the queue."""
        for job in [j for j in self.jobs if j.done()]:
            row = self.jobs.pop(job)
            try:
                if job.result():
                    self.archive.db.execute("UPDATE media SET verified = ? WHERE sha = ?", (time.time(), row["sha"]))
                    self.done, self.sent = self.done + 1, self.sent + row["size"]
                    continue
                self.failed[row["sha"]] = "the copy in Drive does not match"
            except Exception as error:
                self.tries[row["sha"]] = self.tries.get(row["sha"], 0) + 1
                if self.tries[row["sha"]] < self.ROUNDS:
                    self.jobs[self.pool.submit(self._send, row)] = row
                else:
                    self.failed[row["sha"]] = str(error)
        self.archive.db.commit()

    def finish(self, progress=lambda done, total, size: None) -> int:
        while self.jobs:
            wait(list(self.jobs), timeout=5, return_when=FIRST_COMPLETED)
            self.collect()
            progress(self.done, self.total, self.sent)
        self.pool.shutdown()
        if self.failed:
            raise RuntimeError(f"{len(self.failed)} files did not reach Drive correctly and are not marked safe "
                               f"({next(iter(self.failed.values()))})")
        return self.done

    def stop(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)


def upload_media(archive: Archive, drive: Drive, parent: str, progress=lambda done, total, size: None) -> int:
    uploader = Uploader(archive, drive, parent)
    uploader.queue_new()
    return uploader.finish(progress)


def upload_package(archive: Archive, drive: Drive, parent: str, out: Path, progress=lambda done, total: None) -> dict:
    """Send chats and thumbnails first and the index last, so phones never see a half-finished backup."""
    index = export(archive, out, progress)
    held = settings.load().get("drive_package", {})
    for entry in [index["database"], *index["packs"]]:
        if entry["file"] not in held:
            file_id = drive.new_ids(1)[0]
            answer = drive.send(out / entry["file"], file_id, entry["file"], "application/octet-stream", parent)
            if int(answer["size"]) != entry["size"]:
                raise RuntimeError(f"{entry['file']} did not arrive complete")
            held[entry["file"]] = file_id
            settings.save(drive_package=held)
        entry["id"] = held[entry["file"]]
    index["created"] = time.time()
    path = out / "index.json"
    path.write_text(json.dumps(index))
    if "index.json" in held:
        drive.replace(path, held["index.json"], "application/json")
    else:
        file_id = drive.new_ids(1)[0]
        drive.send(path, file_id, "index.json", "application/json", parent)
        held["index.json"] = file_id
        settings.save(drive_package=held)
    return index


def publish_key() -> None:
    """Store the Drive key where only the signed-in owner of the archive can read it."""
    saved = settings.load()
    project = saved["firebase_project"]
    if not project:                      # read in the iPhone app, which signs in to Google Drive by itself
        return
    client_id, secret = drive_login.app_client()
    record = {"owner": saved["drive_account"], "client_id": client_id, "client_secret": secret,
              "refresh_token": keychain.read(keychain.DRIVE_REFRESH_TOKEN),
              "index_id": saved["drive_package"]["index.json"]}
    owner = subprocess.run(["gcloud", "auth", "print-access-token"], text=True, capture_output=True, check=True)
    answer = requests.patch(
        f"https://firestore.googleapis.com/v1/projects/{project}/databases/(default)/documents/private/drive",
        headers={"Authorization": f"Bearer {owner.stdout.strip()}", "X-Goog-User-Project": project},
        json={"fields": {name: {"stringValue": value} for name, value in record.items()}}, timeout=30)
    if not answer.ok:
        raise RuntimeError(f"The phone app could not be given access ({answer.status_code}).")
