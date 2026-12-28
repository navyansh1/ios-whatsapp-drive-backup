"""Adds the made-up sample chats in other languages to a folder made by make_sample.py.

Usage: translate_sample.py <package folder>
Photos and other files stay the same, so each language adds only its own small chat database and one travel plan.
"""
import csv
import gzip
import hashlib
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_sample import itinerary  # noqa: E402

def used(package: Path) -> list:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "x.db"
        path.write_bytes(gzip.decompress(package.read_bytes()))
        return sqlite3.connect(path).execute("SELECT sha FROM media").fetchall()


out = Path(sys.argv[1])
index = json.loads((out / "index.json").read_text())
packed = gzip.decompress((out / index["database"]["file"]).read_bytes())
head, *rows = csv.reader((Path(__file__).parent / "sample_words.tsv").open(encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE)
with tempfile.TemporaryDirectory() as folder:
    for column, language in enumerate(head[1:], 1):
        path = Path(folder) / f"{language}.db"
        path.write_bytes(packed)
        db = sqlite3.connect(path)
        for row in rows:
            old, new = row[0], row[column]
            for table, name in (("messages", "text"), ("messages", "media_name"), ("chats", "name"), ("chats", "last_text"), ("chats", "last_sender"), ("people", "name")):
                db.execute(f"UPDATE {table} SET {name} = ? WHERE {name} = ?", (new, old))
            quoted = [json.dumps(text)[1:-1] for text in (old, new)]
            db.execute("UPDATE messages SET extra = replace(extra, ?, ?) WHERE extra LIKE '%poll%'", (f'"{quoted[0]}"', f'"{quoted[1]}"'))
        # The travel plan is the one document with words in it.
        plan, known = Path(folder) / "plan.pdf", {row[0]: row[column] for row in rows}
        itinerary(plan, lambda text: known.get(text, text))
        sha = hashlib.sha256(plan.read_bytes()).hexdigest()
        (out / "media" / f"{sha}.pdf").write_bytes(plan.read_bytes())
        db.execute("UPDATE media SET sha = ?, size = ?, drive_id = ? WHERE id = (SELECT media FROM messages WHERE media_name = ? AND media IS NOT NULL LIMIT 1)",
                   (sha, plan.stat().st_size, f"{sha}.pdf", known["Weekend itinerary.pdf"]))
        db.execute("INSERT INTO search(search) VALUES('rebuild')")
        db.commit()
        db.execute("VACUUM")
        db.close()
        content = path.read_bytes()
        small = gzip.compress(content, 9, mtime=0)
        name = f"chats-{language}.db.gz"
        (out / name).write_bytes(small)
        facts = {**index["database"], "file": name, "size": len(small), "unpacked": len(content)}
        if "sha256" in facts:
            facts["sha256"] = hashlib.sha256(small).hexdigest()
        (out / f"index-{language}.json").write_text(json.dumps({**index, "database": facts}))
wanted = {row[0] for name in [index["database"]["file"], *(f"chats-{code}.db.gz" for code in head[1:])] for row in used(out / name)}
for old in (out / "media").glob("*.pdf"):            # travel plans of an earlier run
    if old.stem not in wanted:
        old.unlink()
print(f"Added {len(head) - 1} languages")
