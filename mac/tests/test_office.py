"""Document names, PDF copies and first pages."""
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import office  # noqa: E402
from test_archive import FRIEND, archive, phone, row, run  # noqa: E402,F401
from wa_archive import Report  # noqa: E402
from wa_export import export  # noqa: E402
from wa_reader import Stored  # noqa: E402

PDF = b"%PDF-1.4 made by the test"


def add_documents(phone):
    phone.add_file("Message/Media/a/one.docx", b"a letter")
    phone.add_file("Message/Media/a/two.pptx", b"slides")
    phone.message(FRIEND, "D1", "Rental agreement", kind=8, at=100, media="Media/a/one.docx", author="Rental agreement.docx")
    phone.message(FRIEND, "D2", "Trip_plan.pptx", kind=8, at=110, media="Media/a/two.pptx", author="Trip_plan.pptx", title="Look at page 3")


def test_documents_have_their_real_name_and_caption(phone, archive):  # noqa: F811
    add_documents(phone)
    run(phone, archive)
    assert [(row(archive, m)["media_name"], row(archive, m)["text"]) for m in ("D1", "D2")] == [
        ("Rental agreement.docx", ""), ("Trip_plan.pptx", "Look at page 3")]


def test_names_are_filled_in_for_older_archives(phone, archive):  # noqa: F811
    add_documents(phone)
    run(phone, archive)
    archive.db.execute("UPDATE messages SET media_name = '', text = 'Rental agreement' WHERE mid = 'D1'")
    archive.db.execute("UPDATE messages SET media_name = '', text = 'My own words' WHERE mid = 'D2'")
    assert run(phone, archive).changed_messages == 2
    assert (row(archive, "D1")["media_name"], row(archive, "D1")["text"]) == ("Rental agreement.docx", "")
    assert (row(archive, "D2")["media_name"], row(archive, "D2")["text"]) == ("Trip_plan.pptx", "Look at page 3")


def test_copies_are_made_once_and_reach_the_phone(phone, archive, tmp_path):  # noqa: F811
    add_documents(phone)
    run(phone, archive)
    asked = []

    def convert(source, ext):
        asked.append(ext)
        return PDF if ext == "docx" else None          # the slides cannot be shown

    assert office.make_copies(archive, Report(), convert=convert) == 1
    assert office.make_copies(archive, Report(), convert=convert) == 0
    assert sorted(asked) == ["docx", "pptx"]
    archive.db.execute("UPDATE media SET drive_id = 'drive-' || ext")
    index = export(archive, tmp_path / "out")
    subprocess.run(["gunzip", "-k", str(tmp_path / "out" / index["database"]["file"])], check=True)
    db = sqlite3.connect(next((tmp_path / "out").glob("*.db")))
    found = dict(db.execute("SELECT m.media_name, k.drive_id FROM messages m JOIN media f ON f.id = m.media LEFT JOIN media k ON k.id = f.copy WHERE m.kind = 'document'"))
    assert found == {"Rental agreement.docx": "drive-pdf", "Trip_plan.pptx": None}


@pytest.mark.skipif(not office.HELPER.is_file() or not shutil.which("textutil"), reason="needs the helper built by install.sh")
def test_a_real_word_file_becomes_a_pdf(tmp_path):
    (tmp_path / "a.html").write_text("<h1>Hello</h1>" + "<p>The garden is tidy.</p>" * 200)
    subprocess.run(["textutil", "-convert", "docx", str(tmp_path / "a.html"), "-output", str(tmp_path / "a.docx")], check=True)
    pdf = office.to_pdf(Stored(tmp_path / "a.docx"), "docx")
    assert pdf and pdf.startswith(b"%PDF")
    (tmp_path / "a.pdf").write_bytes(pdf)
    picture, w, h = office.first_page(Stored(tmp_path / "a.pdf"), "pdf")
    assert picture[:2] == b"\xff\xd8" and h > w > 100
