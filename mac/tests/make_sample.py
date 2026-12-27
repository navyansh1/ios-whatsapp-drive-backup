"""Make a large made-up archive so the phone app can be built and speed-tested without real chats.

Usage: make_sample.py <archive folder> <package folder> [messages]
"""
import hashlib
import math
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wa_archive import Archive, Report  # noqa: E402
from wa_export import export  # noqa: E402

random.seed(7)
PEOPLE = ["Meera", "Arjun", "Riya", "Kabir", "Mom", "Dad", "Ishaan", "Tara", "Dev", "Nisha"]
GROUPS = ["College Friends", "Family", "Office", "Weekend Trip", "Badminton Club"]
LINES = ["Reached safely", "Let us finalise the date", "Can you send the itinerary again?", "Haha yes 😂",
         "Call me when you are free", "मैं घर पहुँच गया", "कल मिलते हैं, ठीक है?", "Sure, sending it now",
         "Look at this https://maps.google.com/?q=Jaipur", "Happy birthday! 🎉", "Meeting moved to 4 pm",
         "Did you book the train tickets?", "Khana kha liya?", "The invoice is attached", "Good morning",
         "This one is a longer message, because real chats have a few of those as well. It should wrap "
         "over several lines and still look right in the bubble."]


def picture(path: Path, n: int):
    w, h = random.choice([(1200, 900), (900, 1200), (1200, 1200), (1600, 900)])
    image = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(image)
    a, b = [tuple(random.randint(40, 230) for _ in range(3)) for _ in range(2)]
    for y in range(0, h, 6):
        t = y / h
        draw.rectangle([0, y, w, y + 6], fill=tuple(int(p + (q - p) * t) for p, q in zip(a, b)))
    for i in range(5):
        x, y, r = random.randint(0, w), random.randint(0, h), random.randint(60, 260)
        draw.ellipse([x - r, y - r, x + r, y + r], outline=(255, 255, 255), width=8)
    image.save(path, "JPEG", quality=82)


def main(folder: Path, out: Path, total: int):
    for target in (folder, out):
        if target.exists():
            shutil.rmtree(target)
    archive, report = Archive(folder), Report()
    db = archive.db
    files = {"image": [], "video": [], "audio": [], "document": []}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for n in range(150):
            picture(tmp / "p.jpg", n)
            files["image"].append(archive.store_file(tmp / "p.jpg", "jpg", "image/jpeg", report))
        jobs = []
        for n in range(4):
            jobs.append(("video", "mp4", "video/mp4", [
                "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=24:duration={4 + n}", "-f", "lavfi", "-i",
                f"sine=frequency={300 + n * 90}:duration={4 + n}", "-pix_fmt", "yuv420p", "-c:v", "libx264",
                "-c:a", "aac", "-movflags", "+faststart"]))
            jobs.append(("audio", "opus", "audio/ogg; codecs=opus", [
                "-f", "lavfi", "-i", f"sine=frequency={220 + n * 70}:duration={5 + n * 3}", "-c:a", "libopus",
                "-f", "ogg"]))
        for n, (kind, ext, mime, args) in enumerate(jobs):
            target = tmp / f"{n}.{ext}"
            subprocess.run(["ffmpeg", "-v", "error", "-y", *args, str(target)], check=True)
            files[kind].append(archive.store_file(target, ext, mime, report))
        pages = [Image.new("RGB", (800, 1100), c) for c in ("white", "#f3f6f4", "#e6f4f0")]
        for i, page in enumerate(pages):
            ImageDraw.Draw(page).text((80, 90), f"Weekend itinerary, page {i + 1}", fill="black", font_size=36)
        pages[0].save(tmp / "d.pdf", save_all=True, append_images=pages[1:])
        files["document"].append(archive.store_file(tmp / "d.pdf", "pdf", "application/pdf", report))

    db.execute("INSERT INTO runs VALUES(1, ?, ?, '')", (time.time(), time.time()))
    chats = [(f"9100000000{i:02d}@s.whatsapp.net", name, 0) for i, name in enumerate(PEOPLE)]
    chats += [(f"12036300000000{i:02d}@g.us", name, 1) for i, name in enumerate(GROUPS)]
    for i, (jid, name, group) in enumerate(chats):
        db.execute("INSERT INTO chats VALUES(?,?,?,0,?)", (jid, name, group, files["image"][i] if i % 3 else None))
    for jid, name, group in chats[:len(PEOPLE)]:
        db.execute("INSERT INTO people VALUES(?,?)", (jid, name))
    end, share = 1_798_300_000, [math.exp(-i / 4) for i in range(len(chats))]
    made = 0
    for (jid, name, group), weight in zip(chats, share):
        count = max(30, int(total * weight / sum(share)))
        ts, previous = end - count * 2600 - random.randint(0, 200000), ""
        for n in range(count):
            ts += random.choice([20, 45, 90, 400, 3000, 12000])
            kind = random.choices(["text", "image", "video", "audio", "document"], [86, 9, 1, 3, 1])[0]
            sha = random.choice(files[kind]) if kind != "text" else None
            missing = kind != "text" and random.random() < 0.03
            mid = hashlib.md5(f"{jid}{n}".encode()).hexdigest()[:20].upper()
            me = random.random() < 0.45
            row = db.execute("SELECT size FROM media WHERE sha = ?", (sha,)).fetchone() if sha else None
            db.execute(f"INSERT INTO messages VALUES({','.join('?' * 20)})", (
                jid, mid, int(me), ts, n, "" if me else (random.choice(chats[:10])[0] if group else jid), kind,
                random.choice(LINES) if kind == "text" else ("Beautiful view" if kind == "image" and n % 7 == 0 else ""),
                previous if random.random() < 0.06 else "", int(random.random() < 0.004), 0,
                0, None if missing else sha, "Weekend itinerary.pdf" if kind == "document" else "",
                row["size"] if row else 0, random.randint(4, 14) if kind in ("audio", "video") else 0,
                None, None, "", 1))
            previous, made = mid, made + 1
    db.commit()
    started = time.time()
    index = export(archive, out)
    media_out = out / "media"
    media_out.mkdir()
    for r in db.execute("SELECT sha, ext FROM media"):
        shutil.copyfile(archive.media_path(r["sha"], r["ext"]), media_out / f"{r['sha']}.{r['ext']}")
    print(f"{made} messages, package {index['database']['size'] / 1e6:.1f} MB compressed "
          f"({index['database']['unpacked'] / 1e6:.1f} MB unpacked), "
          f"{len(index['packs'])} thumbnail packs, export took {time.time() - started:.1f} s")
    archive.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 60000)
