"""Tests for the Drive upload, against a small stand-in for Google Drive."""
import hashlib
import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wa_upload  # noqa: E402
from wa_archive import Archive, Report  # noqa: E402


class FakeDrive(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.files, self.sessions, self.fail_next, self.next_id, self.damage = {}, {}, [], 0, False
        self.lock = threading.Lock()
        self.creations = 0
        self.folders, self.only_known = {}, False      # name -> id of folders that exist already


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def reply(self, status, body=None, headers=None):
        data = json.dumps(body or {}).encode()
        self.send_response(status)
        for name, value in {"Content-Length": str(len(data)), **(headers or {})}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def handle_any(self):
        drive, body = self.server, self.rfile.read(int(self.headers.get("Content-Length") or 0))
        with drive.lock:
            if drive.fail_next:
                return self.reply(drive.fail_next.pop())
            if "generateIds" in self.path:
                count = int(re.search(r"count=(\d+)", self.path)[1])
                drive.next_id += count
                return self.reply(200, {"ids": [f"id{drive.next_id - i}" for i in range(count)]})
            if self.path.startswith("/session/"):
                file_id = self.path.rsplit("/", 1)[1]
                session = drive.sessions[file_id]
                span = re.match(r"bytes (\d+)-(\d+)/(\d+)", self.headers["Content-Range"] or "")
                session["data"] = session["data"][:int(span[1])] + body
                if len(session["data"]) < int(span[3]):
                    return self.reply(308, headers={"Range": f"bytes=0-{len(session['data']) - 1}"})
                if drive.damage:
                    session["data"] = session["data"][:-1] + b"?"
                drive.files[file_id] = session["data"]
                return self.reply(200, self.facts(file_id))
            if "uploadType=multipart" in self.path:
                edge = re.search(r"boundary=(\S+)", self.headers["Content-Type"])[1].encode()
                _, facts, content, end = body.split(b"--" + edge)
                wanted = json.loads(facts.split(b"\r\n\r\n", 1)[1])["id"]
                if wanted in drive.files:
                    return self.reply(409)
                drive.creations += 1
                content = content.split(b"\r\n\r\n", 1)[1][:-2]
                drive.files[wanted] = content[:-1] + b"?" if drive.damage else content
                return self.reply(200, self.facts(wanted))
            if self.path.startswith("/upload"):
                wanted = json.loads(body or b"{}").get("id") or self.path.split("?")[0].rsplit("/", 1)[1]
                if self.command == "POST" and wanted in drive.files:
                    return self.reply(409)
                drive.creations += self.command == "POST"
                drive.sessions[wanted] = {"data": b""}
                return self.reply(200, headers={"Location": f"http://127.0.0.1:{drive.server_port}/session/{wanted}"})
            if self.command == "GET" and self.path.startswith("/files?"):
                name = re.search(r"name\+%3D\+%27(.+?)%27", self.path)[1].replace("+", " ")
                return self.reply(200, {"files": [{"id": drive.folders[name]}] if name in drive.folders else []})
            if self.command == "POST" and self.path.startswith("/files"):
                drive.creations += 1
                return self.reply(200, {"id": f"new{drive.creations}"})
            wanted = self.path.split("?")[0].rsplit("/", 1)[1]
            return self.reply(404) if drive.only_known and wanted not in drive.files else self.reply(200, self.facts(wanted))

    do_GET = do_POST = do_PUT = do_PATCH = handle_any

    def facts(self, file_id):
        data = self.server.files.get(file_id, b"")
        return {"id": file_id, "size": str(len(data)), "md5Checksum": hashlib.md5(data).hexdigest()}


@pytest.fixture
def server(monkeypatch):
    fake = FakeDrive()
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{fake.server_port}"
    monkeypatch.setattr(wa_upload, "API", f"{base}/files")
    monkeypatch.setattr(wa_upload, "UPLOAD", f"{base}/upload")
    monkeypatch.setattr(wa_upload, "CHUNK", 1000)
    monkeypatch.setattr(wa_upload, "SMALL", 1000)        # so both ways of sending are used
    yield fake
    fake.shutdown()


@pytest.fixture
def drive(server):
    return wa_upload.Drive(get_token=lambda: "test", pause=lambda seconds: None)


@pytest.fixture
def archive(tmp_path):
    made = Archive(tmp_path / "archive")
    for name, content in {"a": b"small", "b": b"b" * 3500, "c": b"c" * 1000}.items():
        (tmp_path / name).write_bytes(content)
        made.store_file(tmp_path / name, "bin", "", Report())
    made.db.commit()
    yield made
    made.close()


def verified(archive):
    return archive.db.execute("SELECT count(*) FROM media WHERE verified IS NOT NULL").fetchone()[0]


def test_uploads_everything_and_checks_it(archive, drive, server):
    assert wa_upload.upload_media(archive, drive, "folder") == 3
    assert verified(archive) == 3
    assert sorted(map(len, server.files.values())) == [5, 1000, 3500]


def test_running_again_sends_nothing(archive, drive, server):
    wa_upload.upload_media(archive, drive, "folder")
    before = server.creations
    assert wa_upload.upload_media(archive, drive, "folder") == 0
    assert server.creations == before


def test_no_second_copy_when_the_result_was_lost(archive, drive, server):
    wa_upload.upload_media(archive, drive, "folder")
    archive.db.execute("UPDATE media SET verified = NULL")      # as if the Mac lost power right after
    wa_upload.upload_media(archive, drive, "folder")
    assert len(server.files) == 3 and verified(archive) == 3


def test_temporary_errors_are_retried(archive, drive, server):
    server.fail_next = [503, 429, 500]
    wa_upload.upload_media(archive, drive, "folder")
    assert verified(archive) == 3


def test_damaged_upload_is_never_marked_safe(archive, drive, server):
    server.damage = True
    with pytest.raises(RuntimeError, match="not marked safe"):
        wa_upload.upload_media(archive, drive, "folder")
    assert verified(archive) == 0


def test_uploads_while_the_archive_is_still_filling(archive, drive, server, tmp_path):
    uploader = wa_upload.Uploader(archive, drive, "folder")
    uploader.queue_new()
    for number in range(40):
        (tmp_path / "more").write_bytes(b"%d" % number * 700)
        archive.store_file(tmp_path / "more", "bin", "", Report())
        if number % 9 == 0:
            uploader.queue_new()
    uploader.queue_new()
    assert uploader.finish() == 43
    assert verified(archive) == 43 and len(server.files) == 43 and server.creations == 43


def test_file_that_keeps_failing_is_reported_but_the_rest_arrive(archive, drive, server, monkeypatch):
    send = drive.send
    monkeypatch.setattr(drive, "send", lambda source, *rest: (_ for _ in ()).throw(OSError("offline"))
                        if source.length == 3500 else send(source, *rest))
    with pytest.raises(RuntimeError, match="1 files .*offline"):
        wa_upload.upload_media(archive, drive, "folder")
    assert verified(archive) == 2


@pytest.fixture
def fresh_mac(tmp_path, monkeypatch):
    monkeypatch.setattr(wa_upload.settings, "FOLDER", tmp_path / "support")
    monkeypatch.setattr(wa_upload.settings, "FILE", tmp_path / "support" / "settings.json")


def test_a_new_mac_continues_in_the_same_drive_folders(archive, drive, server, fresh_mac):
    server.folders = {"WhatsApp Archive": "top", "Media": "media", "Phone app data": "app", "index.json": "index"}
    wa_upload.upload_media(archive, drive, "media")
    server.only_known = True
    before = server.creations
    assert wa_upload.folders(drive, archive) == {"top": "top", "media": "media", "app": "app"}
    assert server.creations == before and verified(archive) == 3
    assert wa_upload.settings.load()["drive_package"] == {"index.json": "index"}


def test_another_google_account_gets_everything_again(archive, drive, server, fresh_mac):
    wa_upload.upload_media(archive, drive, "media")
    server.files.clear()                             # the other account sees none of these files
    server.only_known = True
    places = wa_upload.folders(drive, archive)
    assert len(set(places.values())) == 3 and verified(archive) == 0
    server.only_known = False
    assert wa_upload.upload_media(archive, drive, places["media"]) == 3 and verified(archive) == 3
