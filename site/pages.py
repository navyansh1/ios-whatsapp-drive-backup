"""Writes the website's text pages, structured data, sitemap and robots.txt into site/dist.

index.html stays hand-made; the parts it shares with the other pages (common questions, structured data) are filled in here.
"""
import html
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "dist"
SITE = "https://myattic.navygeeks.in"
REPO = "https://github.com/navyansh1/ios-whatsapp-drive-backup"
TODAY = time.strftime("%Y-%m-%d")
GUIDE = "/backup-whatsapp-iphone-to-google-drive/"

# --- questions, worded the way people search for them ------------------------------------------------
FAQ = [
    ("Backing up", [
        ("Can I back up WhatsApp from iPhone to Google Drive?",
         "WhatsApp itself cannot do it: on an iPhone, its built-in backup goes to iCloud only. My Attic is a free Mac app that can. It reads WhatsApp from a normal local backup of your iPhone and saves your chats, photos, videos, voice notes and documents to your own Google Drive."),
        ("How do I back up WhatsApp on iPhone without iCloud?",
         f'Connect your iPhone to a Mac with a cable, open My Attic and press Back up now. It does not use iCloud at all, so it also works when your iCloud storage is full. The <a href="{GUIDE}">step-by-step guide</a> shows the setup.'),
        ("How long does a WhatsApp backup take?",
         "The first one is long, because everything is copied. On an iPhone 15 with 56 GB of data, copying took 38 minutes and uploading 34.5 GB took about 4 hours. The next backup took about 5 minutes on the phone, because only what is new is copied."),
        ("Does the backup start by itself?",
         "It can. Switch on automatic start, and a backup begins when your iPhone and your archive disk are both connected to the Mac. Apple still asks for your passcode on the iPhone each time."),
        ("Do I need to jailbreak my iPhone?",
         "No. My Attic uses Apple’s own local backup, the same kind Finder makes. It only reads from the iPhone and has no function that deletes or restores anything on it."),
        ("Does it work with WhatsApp Business, Windows or Android?",
         "Not at the moment. My Attic backs up the regular WhatsApp app from an iPhone, using a Mac with macOS 14 or later."),
    ]),
    ("Storage", [
        ("How do I free up WhatsApp storage on iPhone without losing photos?",
         "Back up first and wait until My Attic says every file was checked. Open a few old photos in the My Attic app to be sure. Then clear media in WhatsApp under Settings, Storage and data, Manage storage. The photos and videos stay in your Google Drive."),
        ("If I delete a photo in WhatsApp, does it disappear from my archive?",
         "No. The archive only grows. Photos, videos and messages you delete later stay in it."),
        ("In what format is my WhatsApp backup saved in Google Drive?",
         "Photos, videos, voice notes and documents are saved as ordinary files, such as JPG, MP4 and PDF, so you can open them directly in Google Drive. Your messages are saved as one compressed SQLite database, which the My Attic app opens and searches."),
        ("How much Google Drive space do I need?",
         "About as much as WhatsApp uses on your iPhone for media. The same photo forwarded to several chats is stored only once, so it is often less. You can see WhatsApp’s size under Settings, Storage and data."),
    ]),
    ("Reading and searching", [
        ("How can I read a WhatsApp backup without WhatsApp?",
         "Open My Attic in Safari on your iPhone and add it to your Home Screen. It shows your chats like a messenger, searches every message as you type, and works offline once the chats are downloaded."),
        ("Which files can I open in the WhatsApp chat viewer?",
         "Photos, videos, voice notes, PDF, Word, PowerPoint, Excel, CSV, text, code and ZIP files open inside the app. Anything else can be handed to another app."),
        ("Can I restore the backup into WhatsApp or move it to Android?",
         "No. My Attic is an archive for reading, searching and keeping. To move chats to a new phone, use WhatsApp’s own transfer or its iCloud backup."),
        ("Can I export a WhatsApp chat to PDF?",
         "Not yet. You can save or share any photo, video or document from a chat."),
    ]),
    ("Privacy and cost", [
        ("Is My Attic really free?",
         f'Yes. It is free and <a href="{REPO}">open source</a>, with no subscription and no ads. It uses free plans that need no payment card. You only need enough Google Drive space for your media.'),
        ("Is it safe? Who can see my chats?",
         'Only you. Your files go from your Mac straight to your own Google Drive, and the copy on your disk is encrypted. No My Attic server sits in between. More on the <a href="/privacy/">privacy page</a>.'),
        ("Does it ask for my WhatsApp login or verification code?",
         "Never. My Attic does not log in to WhatsApp. It reads the backup that your own iPhone makes."),
        ("Is My Attic an alternative to iMazing?",
         "For keeping and reading WhatsApp chats, yes, and it is free and open source. iMazing is a paid app that does much more with an iPhone, such as moving WhatsApp to a new one."),
    ]),
    ("About", [
        ("Who made My Attic?",
         'My Attic was made by Navyansh Kothari, also known as <a href="https://www.navygeeks.in/">NavyGeeks</a>.'),
        ("Is My Attic made by WhatsApp?",
         "No. It is an independent project and is not affiliated with WhatsApp, Meta, Apple or Google. Use it only for your own account and phone."),
    ]),
]
HOME_QUESTIONS = [0, 1, 6, 10, 14, 15]           # the ones shown on the front page
ALL = [pair for _, group in FAQ for pair in group]

DOWNLOAD = f"{REPO}/releases/latest/download/My-Attic-arm64.dmg"
STEPS = [
    ("Check what you need", "A Mac with macOS 14 or later, your iPhone with its cable, an external disk with room for your whole iPhone twice, and a Google account with enough free space."),
    ("Download My Attic", f'<a href="{DOWNLOAD}">Download the app</a> for Macs with Apple silicon, open the file and drag My Attic to Applications. It is not registered with Apple yet, so macOS stops it the first time: open System Settings, Privacy and Security, and choose Open Anyway.'),
    ("Install two free tools", "The setup uses Google’s own tools. Install Homebrew from brew.sh, then paste this into Terminal:", "brew install --cask gcloud-cli && brew install firebase-cli"),
    ("Press Set up My Attic", "It asks a few questions, creates an encrypted archive on your disk, connects your Google Drive and puts the reading app at your own free web address. You can stop at any time and start it again."),
    ("Back up WhatsApp", "Open My Attic, connect your iPhone and your disk, and press Back up now. Enter your passcode on the iPhone when it asks. Your chats can be read after a few minutes, while photos and videos are still uploading."),
    ("Read it on your iPhone", "Open your web address in Safari, tap Share, then Add to Home Screen. Sign in with the Google account that holds your files."),
    ("Free up space, if you want to", "When My Attic says every file was checked, clear large media in WhatsApp under Settings, Storage and data, Manage storage. Delete media only, not whole chats."),
]

PERSON = {"@type": "Person", "@id": "https://www.navygeeks.in/#person", "name": "Navyansh Kothari", "alternateName": "NavyGeeks", "url": "https://www.navygeeks.in/",
          "sameAs": ["https://www.linkedin.com/in/navyansh/", "https://www.youtube.com/@navygeeks", "https://github.com/navyansh1"]}
APP = {"@type": "SoftwareApplication", "@id": f"{SITE}/#app", "name": "My Attic", "alternateName": "My Attic WhatsApp Backup", "url": f"{SITE}/", "image": f"{SITE}/og.jpg",
       "applicationCategory": "UtilitiesApplication", "operatingSystem": "macOS 14 or later, iOS",
       "description": "Free, open-source app that backs up WhatsApp from an iPhone to your own Google Drive, and a fast app to read and search the archive offline.",
       "featureList": ["Back up WhatsApp from iPhone to Google Drive", "Works without iCloud", "Copies only what is new", "Search all chats offline", "Opens photos, videos, voice notes, PDF, Word, PowerPoint and Excel files"],
       "downloadUrl": f"{REPO}/releases/latest/download/My-Attic-arm64.dmg", "softwareVersion": (HERE.parent / "VERSION").read_text().strip(), "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}, "license": f"{REPO}/blob/main/LICENSE", "author": {"@id": PERSON["@id"]}, "creator": {"@id": PERSON["@id"]}}
VIDEO = {"@type": "VideoObject", "name": "WhatsApp backup with Google Drive on iPhones, in 29 seconds", "description": "My Attic backs up WhatsApp from an iPhone to Google Drive, and shows the chats, photos and documents in a fast app.", "thumbnailUrl": f"{SITE}/demo.webp", "contentUrl": f"{SITE}/demo.mp4", "uploadDate": "2026-12-27", "duration": "PT29S"}
WEBSITE = {"@type": "WebSite", "@id": f"{SITE}/#website", "name": "My Attic", "url": f"{SITE}/", "inLanguage": "en", "publisher": {"@id": PERSON["@id"]}}

plain = lambda text: html.unescape(re.sub(r"<[^>]+>", "", text))  # noqa: E731
data = lambda *parts: '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@graph": list(parts)}, ensure_ascii=False).replace("</", "<\\/") + "</script>"  # noqa: E731
questions = lambda pairs: {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": plain(a)}} for q, a in pairs]}  # noqa: E731
trail = lambda name, path: {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "My Attic", "item": f"{SITE}/"}, {"@type": "ListItem", "position": 2, "name": name, "item": SITE + path}]}  # noqa: E731
details = lambda pairs: '<div class="faq">' + "".join(f"<details><summary><h3>{q}</h3></summary><p>{a}</p></details>" for q, a in pairs) + "</div>"  # noqa: E731

HEADER = f'''<header><a class="brand" href="/"><img src="/app/icon-pool.png" width="60" height="60" alt="My Attic home"></a>
  <nav class="menu" aria-label="Main"><a href="{GUIDE}">Guide</a><a href="/faq/">FAQ</a><a class="glass" href="{REPO}">GitHub</a></nav></header>'''
FOOTER = f'''<footer>
  <nav aria-label="Footer"><a href="/">Home</a><a href="{GUIDE}">Backup guide</a><a href="/faq/">FAQ</a><a href="/app/" rel="nofollow">Open app</a><a href="/privacy/">Privacy</a><a href="{REPO}">GitHub</a></nav>
  <div class="made">
    <img src="/app/icon-pool.png" width="42" height="42" alt="">
    <div><b>Made by <a href="https://www.navygeeks.in/" rel="author">Navyansh Kothari</a></b><small>NavyGeeks · © 2026 My Attic</small></div>
    <div class="reach"><a class="glass" href="mailto:navygeeks@gmail.com">navygeeks@gmail.com</a><a class="glass" href="https://www.linkedin.com/in/navyansh/">LinkedIn</a><a class="glass" href="https://www.youtube.com/@navygeeks">YouTube</a></div>
  </div>
  <p class="note">Not affiliated with WhatsApp, Meta, Apple or Google.</p>
</footer>'''


def head(title: str, about: str, path: str, structured: str, index: bool = True) -> str:
    return f'''<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title}</title>
<meta name="description" content="{about}">
<meta name="author" content="Navyansh Kothari">
<meta name="robots" content="{'index, follow, max-image-preview:large, max-snippet:-1' if index else 'noindex'}">
{f'<link rel="canonical" href="{SITE}{path}">' if index else ''}
<meta property="og:type" content="website"><meta property="og:site_name" content="My Attic"><meta property="og:locale" content="en_US">
<meta property="og:title" content="{title}"><meta property="og:description" content="{about}"><meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{SITE}/og.jpg"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="My Attic: WhatsApp backup from iPhone to Google Drive">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{title}"><meta name="twitter:description" content="{about}"><meta name="twitter:image" content="{SITE}/og.jpg">
<meta name="theme-color" content="#f6faff">
<link rel="icon" href="/app/icon-192.png" type="image/png" sizes="192x192"><link rel="apple-touch-icon" href="/app/icon-pool.png">
<link rel="preload" href="/app/my-attic-display.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/site.css">
{structured}'''


def page(path: str, title: str, about: str, body: str, structured: str = "", index: bool = True) -> None:
    assert len(title) <= 62 and (not index or 70 <= len(about) <= 160), (path, len(title), len(about))
    place = OUT / (path.strip("/") + "/index.html" if path.endswith("/") else path.strip("/"))
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_text(f'<!doctype html>\n<html lang="en" data-theme="sky">\n<head>\n{head(title, about, path, structured, index)}\n</head>\n<body>\n<div class="sky" aria-hidden="true"></div>\n{HEADER}\n{body}\n{FOOTER}\n<script type="module" src="/flow.js"></script>\n</body>\n</html>\n')


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    # front page
    title = "WhatsApp Backup from iPhone to Google Drive | My Attic"
    about = "Back up WhatsApp from iPhone to Google Drive without iCloud. Free, open-source Mac app: save chats, photos and videos, free up storage, search offline."
    assert len(title) <= 62 and len(about) <= 160, (len(title), len(about))
    front = (HERE / "index.html").read_text()
    chosen = [ALL[i] for i in HOME_QUESTIONS]
    for mark, text in {"HEAD": head(title, about, "/", data(WEBSITE, APP, PERSON, VIDEO, questions(chosen))), "HEADER": HEADER, "FAQ": details(chosen), "FOOTER": FOOTER, "GUIDE": GUIDE}.items():
        assert f"<!--{mark}-->" in front, mark
        front = front.replace(f"<!--{mark}-->", text)
    (OUT / "index.html").write_text(front)

    page("/faq/", "WhatsApp Backup on iPhone: Questions Answered | My Attic", "How to back up WhatsApp from iPhone without iCloud, free up storage, read a backup without WhatsApp, what it costs and how private it is.",
         '<main class="words wide"><h1>Questions</h1><p class="lead">About backing up WhatsApp from an iPhone to Google Drive, reading the backup, and keeping it private.</p>'
         + "".join(f"<section><h2>{name}</h2>{details(group)}</section>" for name, group in FAQ)
         + f'<p class="more">Something else? <a href="mailto:navygeeks@gmail.com">Write to Navyansh</a> or <a href="{REPO}/issues">open an issue on GitHub</a>.</p></main>',
         data(questions(ALL), trail("FAQ", "/faq/"), PERSON))

    steps = "".join(f'<li id="step-{n}"><h3>{name}</h3><p>{text}</p>{f"<pre><code>{html.escape(rest[0])}</code></pre>" if rest else ""}</li>' for n, (name, text, *rest) in enumerate(STEPS, 1))
    page(GUIDE, "How to Back Up WhatsApp from iPhone to Google Drive (Free)", "Step-by-step guide to back up WhatsApp from iPhone to Google Drive without iCloud, using a Mac and the free, open-source app My Attic.",
         f'''<main class="words wide"><h1>Back up WhatsApp from iPhone to Google Drive</h1>
<p class="lead">On an iPhone, WhatsApp backs up to iCloud only. This guide shows how to save your chats, photos, videos, voice notes and documents to your own Google Drive instead, for free, with a Mac.</p>
<p class="by">By <a href="https://www.navygeeks.in/" rel="author">Navyansh Kothari</a> · Updated <time datetime="{TODAY}">{time.strftime("%-d %B %Y")}</time></p>
<h2>Step by step</h2><ol class="guide">{steps}</ol>
<p>The guided setup is new. If a step does not work, please <a href="{REPO}/issues">report it on GitHub</a>.</p>
<h2>My Attic or the iCloud backup?</h2>
<p>They do different jobs, and you can use both. The iCloud backup is for moving to a new iPhone. My Attic is for keeping, reading and searching.</p>
<div class="tablewrap"><table class="compare"><thead><tr><th scope="col"></th><th scope="col">My Attic</th><th scope="col">WhatsApp’s iCloud backup</th></tr></thead><tbody>
<tr><th scope="row">Saved in</th><td>Your Google Drive and your own disk</td><td>iCloud</td></tr>
<tr><th scope="row">Read it without WhatsApp</th><td>Yes, with search</td><td>No</td></tr>
<tr><th scope="row">Open photos and videos directly</th><td>Yes, in Google Drive</td><td>No</td></tr>
<tr><th scope="row">Keeps what you delete later</th><td>Yes</td><td>No, a new backup replaces the old one</td></tr>
<tr><th scope="row">Restore into WhatsApp</th><td>No</td><td>Yes</td></tr>
<tr><th scope="row">Needs a computer</th><td>Yes, a Mac</td><td>No</td></tr></tbody></table></div>
<h2>Common questions</h2>{details([ALL[2], ALL[6], ALL[8], ALL[12]])}<p class="more"><a href="/faq/">All questions</a></p></main>''',
         data({"@type": "TechArticle", "headline": "How to back up WhatsApp from iPhone to Google Drive", "datePublished": "2026-12-27", "dateModified": TODAY, "image": f"{SITE}/og.jpg", "mainEntityOfPage": SITE + GUIDE, "author": {"@id": PERSON["@id"]}, "publisher": {"@id": PERSON["@id"]}, "about": {"@id": f"{SITE}/#app"}},
              {"@type": "HowTo", "name": "How to back up WhatsApp from iPhone to Google Drive", "step": [{"@type": "HowToStep", "position": n, "name": s[0], "text": plain(" ".join(s[1:])), "url": f"{SITE}{GUIDE}#step-{n}"} for n, s in enumerate(STEPS, 1)]},
              APP, PERSON, trail("Backup guide", GUIDE)))

    page("/privacy/", "Privacy: Where Your WhatsApp Backup Lives | My Attic", "How My Attic handles your WhatsApp chats: they stay on your own devices and in your own Google Drive. No ads, no tracking, no server in between.",
         (HERE / "privacy.html").read_text(), data(trail("Privacy", "/privacy/"), PERSON))
    page("/404.html", "Page not found | My Attic", "", f'<main class="words"><h1>Not here</h1><p>This page does not exist. Try the <a href="/">front page</a>, the <a href="{GUIDE}">backup guide</a> or the <a href="/faq/">questions</a>.</p></main>', index=False)

    paths = ["/", GUIDE, "/faq/", "/privacy/"]
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"  <url><loc>{SITE}{p}</loc><lastmod>{TODAY}</lastmod></url>\n" for p in paths) + "</urlset>\n")
    (OUT / "robots.txt").write_text(f"# The app itself asks not to be listed through a header, so its icons and font can still be read here.\nUser-agent: *\nAllow: /\nDisallow: /__/\n\nSitemap: {SITE}/sitemap.xml\n")
    (OUT / "llms.txt").write_text(f"# My Attic\n\n> {APP['description']} Made by Navyansh Kothari (NavyGeeks).\n\n## Pages\n- [Front page]({SITE}/)\n- [How to back up WhatsApp from iPhone to Google Drive]({SITE}{GUIDE})\n- [Questions and answers]({SITE}/faq/)\n- [Privacy]({SITE}/privacy/)\n- [Source code]({REPO})\n\n## Questions\n" + "".join(f"\n### {q}\n{plain(a)}\n" for q, a in ALL))
    # Lets Bing and other search engines trust a "this page is new" message from publish.sh. The key is meant to be public.
    key = (HERE / "indexnow.txt").read_text().strip()
    (OUT / f"{key}.txt").write_text(key)
    print(f"Wrote {len(paths)} pages")


if __name__ == "__main__":
    main()
