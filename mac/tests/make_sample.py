"""Make a large made-up archive so the phone app can be built and speed-tested without real chats.

Usage: make_sample.py <archive folder> <package folder> [messages] [folder with your own .jpg pictures]
"""
import hashlib
import json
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
import office  # noqa: E402
from wa_export import export  # noqa: E402

random.seed(7)
PEOPLE = ["Diva", "Navy", "Sofia", "Noah", "Mom", "Dad", "Lucas", "Chloe", "Oliver", "Mia"]
GROUPS = ["College Friends", "Family", "Office", "Weekend Trip", "Tennis Club"]
LINES = ["Reached safely", "Let us finalise the date", "Can you send the itinerary again?", "Haha yes 😂",
         "Call me when you are free", "मैं घर पहुँच गया", "कल मिलते हैं, ठीक है?", "Sure, sending it now",
         "Look at this https://maps.google.com/?q=Lisbon", "Happy birthday! 🎉", "Meeting moved to 4 pm",
         "Did you book the train tickets?", "Night train or morning train?", "The train was full, but we made it 😄", "I left my umbrella on the train", "Best coffee is at the train station",
         "Have you had lunch?", "The invoice is attached", "Good morning",
         "Here is the plan: train at 6:10, breakfast at the station, then we walk along the coast until lunch. "
         "Bring a jacket, it gets windy in the evening."]


# How the newest messages in some chats read: (minutes ago, who, text or "photo"/"voice"). "me" is you.
ENDINGS = {
    "Diva": [(64, "Diva", "Found this while cleaning up my phone!"), (63, "Diva", "photo"), (58, "me", "No way. Our first trip 😄"),
             (57, "me", "I thought this one was gone"), (52, "Diva", "Me too. Save it somewhere safe"), (50, "me", "Already in my attic"), (6, "Diva", "Perfect ❤️")],
    "Weekend Trip": [(140, "Noah", "Train is at 6:10, platform 4"), (131, "Chloe", "Window seat is mine"), (38, "Noah", "photo")],
    "Mom": [(190, "Mom", "Did you get home?"), (186, "me", "Just walked in"), (185, "Mom", "Eat something ❤️")],
    "Navy": [(420, "me", "Send me the song from last night"), (415, "Navy", "voice")],
    "College Friends": [(1500, "Sofia", "Same place, same time?"), (1494, "me", "Always"), (1490, "Mia", "I'm in!")],
    "Dad": [(1700, "Dad", "Call me when you are free")],
    "Sofia": [(2900, "me", "Happy birthday! 🎉"), (2890, "Sofia", "Thank you!! See you at 8")],
    "Tennis Club": [(3100, "Oliver", "Court booked for Sunday 7 am")],
}


DAYS = ["Friday", "Saturday", "Sunday"]
PLAN = [[("6:10", "Train from platform 4"), ("9:30", "Breakfast at the station"), ("11:00", "Walk along the coast"), ("19:30", "Dinner by the harbour")],
        [("8:00", "Boat to the island"), ("13:00", "Lunch at the market"), ("16:00", "Swim"), ("21:00", "Music on the beach")],
        [("9:00", "Slow breakfast"), ("12:00", "Lighthouse"), ("17:45", "Train home")]]
REACTIONS = {"Already in my attic": [["❤️", "Diva"]], "I'm in!": [["👍", "You"], ["👍", "Sofia"], ["🎉", "Noah"]], "photo": [["😍", "You"]]}
SPECIAL = {
    "College Friends": [(1520, "poll", "Where do we meet?", {"poll": {"q": "Where do we meet?", "options": [["The usual café", 5], ["Beach", 3], ["My place", 1]]}})],
    "Mom": [(200, "call", "", {"call": {"video": True, "answered": True, "seconds": 754}}), (240, "call", "", {"call": {"video": False, "answered": False, "seconds": 0}})],
}


def itinerary(path: Path, say):
    """A travel plan of three pages, for the document viewer."""
    pages = [{"day": say(day), "plan": [[hour, say(plan)] for hour, plan in plans]} for day, plans in zip(DAYS, PLAN)]
    subprocess.run(["swift", str(Path(__file__).with_name("plan.swift")), str(path), json.dumps(pages)], check=True)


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


def main(folder: Path, out: Path, total: int, own: list[Path], papers: list[Path]):
    for target in (folder, out):
        if target.exists():
            shutil.rmtree(target)
    archive, report = Archive(folder), Report()
    db = archive.db
    files = {"image": [], "video": [], "audio": [], "document": []}
    extra_files = [(p.name, archive.store_file(p, p.suffix.lstrip(".").lower(), "", report)) for p in papers]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for n in range(len(own) or 150):
            if not own:
                picture(tmp / "p.jpg", n)
            files["image"].append(archive.store_file(own[n] if own else tmp / "p.jpg", "jpg", "image/jpeg", report))
        jobs = []
        for n in range(4):
            moving = ["-loop", "1", "-t", str(4 + n), "-i", str(own[n]), "-vf", "scale=960:-2,crop=640:360:x='t*40':y=60"] if own else [
                "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=24:duration={4 + n}"]
            tail = moving[6:]
            jobs.append(("video", "mp4", "video/mp4", [*moving[:6], "-f", "lavfi", "-i",
                f"sine=frequency={300 + n * 90}:duration={4 + n}", *(tail if own else []), "-pix_fmt", "yuv420p", "-c:v", "libx264",
                "-c:a", "aac", "-movflags", "+faststart"]))
            jobs.append(("audio", "opus", "audio/ogg; codecs=opus", [
                "-f", "lavfi", "-i", f"sine=frequency={220 + n * 70}:duration={5 + n * 3}", "-c:a", "libopus",
                "-f", "ogg"]))
        for n, (kind, ext, mime, args) in enumerate(jobs):
            target = tmp / f"{n}.{ext}"
            subprocess.run(["ffmpeg", "-v", "error", "-y", *args, str(target)], check=True)
            files[kind].append(archive.store_file(target, ext, mime, report))
        itinerary(tmp / "d.pdf", lambda text: text)
        files["document"].append(archive.store_file(tmp / "d.pdf", "pdf", "application/pdf", report))

    db.execute("INSERT INTO runs VALUES(1, ?, ?, '')", (time.time(), time.time()))
    chats = [(f"9100000000{i:02d}@s.whatsapp.net", name, 0) for i, name in enumerate(PEOPLE)]
    chats += [(f"12036300000000{i:02d}@g.us", name, 1) for i, name in enumerate(GROUPS)]
    for i, (jid, name, group) in enumerate(chats):
        db.execute("INSERT INTO chats VALUES(?,?,?,0,?)", (jid, name, group, files["image"][i] if i % 3 else None))
    for jid, name, group in chats[:len(PEOPLE)]:
        db.execute("INSERT INTO people VALUES(?,?)", (jid, name))
    now = time.time()
    end, share = now - 4 * 86400, [math.exp(-i / 4) for i in range(len(chats))]
    made = 0
    for (jid, name, group), weight in zip(chats, share):
        count = max(30, int(total * weight / sum(share)))
        ts, previous = end - count * 2600 - random.randint(0, 200000), ""
        for n in range(count):
            ts = min(ts + random.choice([20, 45, 90, 400, 3000, 12000]), end - (count - n) * 9)
            kind = random.choices(["text", "image", "video", "audio", "document"], [86, 9, 1, 3, 1])[0]
            sha = random.choice(files[kind]) if kind != "text" else None
            missing = kind != "text" and random.random() < 0.03 and n < count - 400
            mid = hashlib.md5(f"{jid}{n}".encode()).hexdigest()[:20].upper()
            me = random.random() < 0.45
            row = db.execute("SELECT size FROM media WHERE sha = ?", (sha,)).fetchone() if sha else None
            db.execute(f"INSERT INTO messages VALUES({','.join('?' * 20)})", (
                jid, mid, int(me), ts, n, "" if me else (random.choice(chats[:10])[0] if group else jid), kind,
                random.choice([line for line in LINES if line.isascii()] if n > count - 40 else LINES) if kind == "text" else ("Beautiful view" if kind == "image" and n % 7 == 0 else ""),
                previous if random.random() < 0.06 else "", int(random.random() < 0.004), 0,
                0, None if missing else sha, "Weekend itinerary.pdf" if kind == "document" else "",
                row["size"] if row else 0, random.randint(4, 14) if kind in ("audio", "video") else 0,
                None, None, "", 1))
            previous, made = mid, made + 1
        for minutes, who, line in ENDINGS.get(name, []):
            kind = {"photo": "image", "voice": "audio"}.get(line, "text")
            sha = files["image"][len(name) % len(files["image"])] if kind == "image" else files["audio"][2] if kind == "audio" else None
            db.execute(f"INSERT INTO messages VALUES({','.join('?' * 20)})", (
                jid, f"END{name}{minutes}", int(who == "me"), now - minutes * 60, 10**9 - minutes, "" if who == "me" else next(j for j, n, _ in chats if n == who),
                kind, line if kind == "text" else "", "", 0, 0, 0, sha, "", 1 if sha else 0, 42 if kind == "audio" else 0, None, None,
                json.dumps({"reactions": REACTIONS[line]}) if line in REACTIONS else "", 1))
            made += 1
        for minutes, kind, text, extra in SPECIAL.get(name, []):
            db.execute(f"INSERT INTO messages VALUES({','.join('?' * 20)})", (
                jid, f"SP{name}{minutes}", 0, now - minutes * 60, 10**9 - minutes, jid if not group else chats[7][0], kind, text,
                "", 0, 0, 0, None, "", 0, 0, None, None, json.dumps(extra), 1))
            made += 1
    # One of every file type, newest in the second chat, to try the viewers with.
    for n, (name, sha) in enumerate(extra_files):
        size = db.execute("SELECT size FROM media WHERE sha = ?", (sha,)).fetchone()[0]
        db.execute(f"INSERT INTO messages VALUES({','.join('?' * 20)})", (
            chats[1][0], f"DOC{n}", n % 2, now - 5 * 86400 - n * 700, 10**8 + n, "" if n % 2 else chats[1][0], "document", "",
            "", 0, 0, 0, sha, name, size, 0, None, None, "", 1))
        made += 1
    db.commit()
    office.make_copies(archive, report)
    db.execute("UPDATE media SET drive_id = sha || '.' || ext")       # stands in for the name of a file in Drive
    db.commit()
    started = time.time()
    index = export(archive, out)
    media_out = out / "media"
    media_out.mkdir()
    for r in db.execute("SELECT sha, ext FROM media"):
        archive.media(r["sha"]).copy_to(media_out / f"{r['sha']}.{r['ext']}")
    print(f"{made} messages, package {index['database']['size'] / 1e6:.1f} MB compressed "
          f"({index['database']['unpacked'] / 1e6:.1f} MB unpacked), "
          f"{len(index['packs'])} thumbnail packs, export took {time.time() - started:.1f} s")
    archive.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 60000,
         sorted(Path(sys.argv[4]).glob("*.jpg")) if len(sys.argv) > 4 else [],
         sorted(p for p in Path(sys.argv[5]).iterdir() if p.is_file() and p.name[0] != ".") if len(sys.argv) > 5 else [])
