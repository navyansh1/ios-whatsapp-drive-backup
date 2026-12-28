"""Writes the website, in eight languages, into site/dist: pages, structured data, sitemap and robots.txt.

The texts are in texts/<language>.txt, the layout of the front page in home.html. The full list of English questions is below.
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
# A " • " starts the next bullet point.
FAQ = [
    ("Backing up", [
        ("Can I back up WhatsApp from iPhone to Google Drive?", "Yes, with My Attic, a free Mac app • On an iPhone, WhatsApp itself only backs up to iCloud • It saves chats, photos, videos, voice notes and documents"),
        ("How do I back up WhatsApp on iPhone without iCloud?", f'Connect your iPhone to a Mac with a cable • Open My Attic and press Back up now • It works even when iCloud is full • See the <a href="{GUIDE}">guide</a>'),
        ("How long does a WhatsApp backup take?", "First time: a few hours, because everything is copied • Later: a few minutes, only what is new • Example, iPhone 15 with 56 GB: 38 minutes to copy and 4 hours to upload"),
        ("Does the backup start by itself?", "Yes, if you switch on automatic start • It begins when your iPhone and backup disk are connected to the Mac • Apple still asks for your passcode each time"),
        ("Do I need to jailbreak my iPhone?", "No • My Attic uses Apple’s own local backup, the kind Finder makes • It only reads, and never deletes anything on the iPhone"),
        ("Does it work with WhatsApp Business, Windows or Android?", "Reading: yes, in the browser of any phone or computer, also Android and Windows • Making the backup: you need an iPhone and a Mac with macOS 14 or later • WhatsApp Business: not yet"),
    ]),
    ("Storage", [
        ("How do I free up WhatsApp storage on iPhone without losing photos?", "Back up, and wait until My Attic says all files were checked • Open a few old photos in My Attic to be sure • In WhatsApp: Settings, Storage and data, Manage storage • Clear photos and videos, not whole chats"),
        ("If I delete a photo in WhatsApp, does it disappear from my backup?", "No • The backup only grows • What you delete later stays in it"),
        ("In what format is my WhatsApp backup saved in Google Drive?", "Photos, videos and documents: normal files, such as JPG, MP4 and PDF • They open directly in Google Drive • Messages: one database file (SQLite) that My Attic opens and searches"),
        ("How much Google Drive space do I need?", "About as much as WhatsApp’s media uses on your iPhone • Often less: a photo sent to several chats is saved once • See the size in WhatsApp: Settings, Storage and data"),
    ]),
    ("Reading and searching", [
        ("How can I read a WhatsApp backup without WhatsApp?", "Open My Attic on your iPhone • Your chats look like in a messenger • Search every message as you type • Messages open without internet too"),
        ("Which files can I open in the WhatsApp chat viewer?", "Photos, videos and voice notes • PDF, Word, PowerPoint, Excel and CSV • Text, code and ZIP • Anything else opens in another app"),
        ("Can I restore the backup into WhatsApp or move it to Android?", "No, My Attic is for reading, searching and keeping • For a new phone, use WhatsApp’s own transfer or its iCloud backup"),
        ("Can I export a WhatsApp chat to PDF?", "Not yet • You can save or share any photo, video or document"),
    ]),
    ("Privacy and cost", [
        ("Is My Attic really free?", f'Yes: no subscription, no ads, <a href="{REPO}">open source</a> • You only need enough space in Google Drive'),
        ("Is it safe? Who can see my chats?", 'Only you • Files go from your Mac straight to your Google Drive • The copy on your disk is encrypted • No server of ours sits in between • More on the <a href="/privacy/">privacy page</a>'),
        ("Does it ask for my WhatsApp login or verification code?", "Never • It does not log in to WhatsApp • It reads the backup that your own iPhone makes"),
        ("Is My Attic an alternative to iMazing?", "Yes, for keeping and reading WhatsApp chats • My Attic is free and open source • iMazing is paid and does more, such as moving WhatsApp to a new iPhone"),
    ]),
    ("About", [
        ("Who made My Attic?", 'Navyansh Kothari, also known as <a href="https://www.navygeeks.in/">NavyGeeks</a>'),
        ("Is My Attic made by WhatsApp?", "No, it is independent • Not affiliated with WhatsApp, Meta, Apple or Google • Use it only for your own account and phone"),
    ]),
]
HOME_QUESTIONS = [0, 1, 6, 10, 14, 15]           # the ones shown on the front page
ALL = [pair for _, group in FAQ for pair in group]

DOWNLOAD = f"{REPO}/releases/latest/download/My-Attic-arm64.dmg"
APP_STORE = ""                   # the address in the App Store, once the iPhone app is there

# --- languages ---------------------------------------------------------------------------------------
# English lives at /, every other language in a folder of its own. Search engines learn from hreflang that they belong together.
LANGUAGES = {"en": ("English", "en", "en_US"), "es": ("Español", "es", "es_ES"), "pt": ("Português", "pt-BR", "pt_BR"), "de": ("Deutsch", "de", "de_DE"),
             "it": ("Italiano", "it", "it_IT"), "fr": ("Français", "fr", "fr_FR"), "tr": ("Türkçe", "tr", "tr_TR"), "hi": ("हिन्दी", "hi", "hi_IN")}
TEXTS = {code: dict(line.split(": ", 1) for line in (HERE / "texts" / f"{code}.txt").read_text(encoding="utf-8").split("\n") if line) for code in LANGUAGES}
PICKED = [0, 1, 2, 6, 8, 10, 12, 14, 15]          # the questions that are translated, in the order qa1, qa2 …
MONTHS = {"en": "{d} {m} {y}", "es": "{d} de {m} de {y}", "pt": "{d} de {m} de {y}", "de": "{d}. {m} {y}", "it": "{d} {m} {y}", "fr": "{d} {m} {y}", "tr": "{d} {m} {y}", "hi": "{d} {m} {y}"}
MONTH = {"en": "January February March April May June July August September October November December", "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
         "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro", "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember",
         "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre", "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
         "tr": "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık", "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर"}


def address(kind: str, code: str) -> str:
    """Where a page is, such as /es/faq/."""
    if kind == "guide":
        return f"/{TEXTS[code]['g.slug']}/"
    return ("/" if code == "en" else f"/{code}/") + {"home": "", "faq": "faq/", "privacy": "privacy/", "support": "support/"}[kind]


def say(code: str, key: str) -> str:
    text = TEXTS[code][key]
    for name, value in {"DOWNLOAD": DOWNLOAD, "ISSUES": f"{REPO}/issues", "REPO": REPO, "GUIDE": address("guide", code), "PRIVACY": address("privacy", code), "WEB": "/app/"}.items():
        text = text.replace(f'href="{name}"', f'href="{value}"')
    return text


parts = lambda code, key: say(code, key).split("|")  # noqa: E731


def asked(code: str) -> list:
    """All questions of a language, in order; English has more of them."""
    return ALL if code == "en" else [parts(code, f"qa{n}") for n in range(1, len(PICKED) + 1)]


def some(code: str, which: list) -> list:
    return [ALL[i] for i in which] if code == "en" else [asked(code)[PICKED.index(i)] for i in which]


PERSON = {"@type": "Person", "@id": "https://www.navygeeks.in/#person", "name": "Navyansh Kothari", "alternateName": "NavyGeeks", "url": "https://www.navygeeks.in/",
          "sameAs": ["https://www.linkedin.com/in/navyansh/", "https://www.youtube.com/@navygeeks", "https://github.com/navyansh1"]}
APP = {"@type": "SoftwareApplication", "@id": f"{SITE}/#app", "name": "My Attic", "alternateName": "My Attic WhatsApp Backup", "url": f"{SITE}/", "image": f"{SITE}/og.jpg",
       "applicationCategory": "UtilitiesApplication", "operatingSystem": "macOS 14 or later, iOS",
       "description": "Free, open-source app that backs up WhatsApp from an iPhone to your own Google Drive, and a fast app to read and search the backup.",
       "featureList": ["Back up WhatsApp from iPhone to Google Drive", "Works without iCloud", "Copies only what is new", "Search all chats", "Opens photos, videos, voice notes, PDF, Word, PowerPoint and Excel files"],
       "downloadUrl": f"{REPO}/releases/latest/download/My-Attic-arm64.dmg", "softwareVersion": (HERE.parent / "VERSION").read_text().strip(), "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}, "license": f"{REPO}/blob/main/LICENSE", "author": {"@id": PERSON["@id"]}, "creator": {"@id": PERSON["@id"]}}
VIDEO = {"@type": "VideoObject", "name": "WhatsApp backup using Google Drive, in 29 seconds", "description": "My Attic backs up WhatsApp from an iPhone to Google Drive, and shows the chats, photos and documents in a fast app.", "thumbnailUrl": f"{SITE}/demo.webp", "contentUrl": f"{SITE}/demo.mp4", "uploadDate": "2026-12-27", "duration": "PT29S"}
WEBSITE = {"@type": "WebSite", "@id": f"{SITE}/#website", "name": "My Attic", "url": f"{SITE}/", "inLanguage": [facts[1] for facts in LANGUAGES.values()], "publisher": {"@id": PERSON["@id"]}}

plain = lambda text: html.unescape(re.sub(r"<[^>]+>", "", text)).replace(" • ", ". ")  # noqa: E731


def bullets(text: str, kind: str = "dots") -> str:
    """Short points instead of a paragraph."""
    points = text.split(" • ")
    return f"<ul class=\"{kind}\">{''.join(f'<li>{point}</li>' for point in points)}</ul>" if len(points) > 1 else f"<p>{text}</p>"


def sentences(text: str) -> str:
    """The privacy policy is one text for the website and both apps. Here each of its sentences becomes a point."""
    return " • ".join(part.strip().rstrip(".।") for part in re.split(r"(?<=[^\d][.।])\s+(?=[^a-zğışçöü\d])", text) if part.strip())


data = lambda *parts: '<script type="application/ld+json">' + json.dumps({"@context": "https://schema.org", "@graph": list(parts)}, ensure_ascii=False).replace("</", "<\\/") + "</script>"  # noqa: E731
questions = lambda pairs: {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": plain(a)}} for q, a in pairs]}  # noqa: E731
trail = lambda name, path: {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "My Attic", "item": f"{SITE}/"}, {"@type": "ListItem", "position": 2, "name": name, "item": SITE + path}]}  # noqa: E731
details = lambda pairs: '<div class="faq">' + "".join(f"<details><summary><h3>{q}</h3></summary>{bullets(a)}</details>" for q, a in pairs) + "</div>"  # noqa: E731

def picker(kind: str, code: str) -> str:
    links = "".join(f'<a href="{address(kind, other)}" hreflang="{facts[1]}" lang="{facts[1]}"{" aria-current=page" if other == code else ""}>{facts[0]}</a>' for other, facts in LANGUAGES.items())
    return f'<details class="tongues"><summary class="glass" aria-label="{LANGUAGES[code][0]}"><svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM3 12h18M12 3c5 5.500 5 12.500 0 18M12 3c-5 5.500-5 12.500 0 18"/></svg></summary><div>{links}</div></details>'


def header(kind: str, code: str) -> str:
    guide, faq = parts(code, "menu")
    return f'''<header><a class="brand" href="{address("home", code)}"><img src="/app/icon-pool.png" width="60" height="60" alt="My Attic"></a>
  <nav class="menu" aria-label="{parts(code, "nav")[0]}"><a href="{address("guide", code)}">{guide}</a><a href="{address("faq", code)}">{faq}</a><a class="glass" href="/app/">{parts(code, "nav")[3]}</a><a class="glass" href="{REPO}">GitHub</a>{picker(kind, code)}</nav></header>'''


def footer(kind: str, code: str) -> str:
    """Small on purpose. The languages are in the menu at the top of every page."""
    home, guide, faq, app, support, privacy = parts(code, "nav")
    return f'''<footer>
  <nav aria-label="{home}"><a href="/app/">{app}</a><a href="{address("guide", code)}">{guide}</a><a href="{address("faq", code)}">{faq}</a><a href="{address("support", code)}">{support}</a><a href="{address("privacy", code)}">{privacy}</a><a href="{REPO}">GitHub</a></nav>
  <p class="made"><b>{say(code, "made")} <a href="https://www.navygeeks.in/" rel="author">NavyGeeks</a></b><span>Navyansh Kothari</span></p>
  <p class="note">{say(code, "note")}</p>
</footer>'''


def head(title: str, about: str, kind: str, code: str, structured: str, index: bool = True) -> str:
    path = address(kind, code) if index else "/404.html"
    picture = f"{SITE}/og.jpg" if code == "en" else f"{SITE}/og-{code}.jpg"
    others = "".join(f'<link rel="alternate" hreflang="{facts[1]}" href="{SITE}{address(kind, other)}">' for other, facts in LANGUAGES.items()) + f'<link rel="alternate" hreflang="x-default" href="{SITE}{address(kind, "en")}">'
    title, about = html.escape(title), html.escape(about)
    return f'''<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title}</title>
<meta name="description" content="{about}">
<meta name="author" content="Navyansh Kothari">
<meta name="robots" content="{'index, follow, max-image-preview:large, max-snippet:-1' if index else 'noindex'}">
{f'<link rel="canonical" href="{SITE}{path}">{others}' if index else ''}
<meta property="og:type" content="website"><meta property="og:site_name" content="My Attic"><meta property="og:locale" content="{LANGUAGES[code][2]}">
<meta property="og:title" content="{title}"><meta property="og:description" content="{about}"><meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{picture}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="My Attic: {html.escape(" ".join(parts(code, "h1")))}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{title}"><meta name="twitter:description" content="{about}"><meta name="twitter:image" content="{picture}">
<meta name="theme-color" content="#f6faff">
<link rel="icon" href="/app/icon-192.png" type="image/png" sizes="192x192"><link rel="apple-touch-icon" href="/app/icon-pool.png">
<link rel="preload" href="/app/my-attic-display.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/site.css">
{structured}'''


def save(kind: str, code: str, title: str, about: str, body: str, structured: str = "", index: bool = True, scripts: str = "") -> None:
    assert len(title) <= 62 and (not index or 70 <= len(about) <= 160), (code, kind, len(title), len(about))
    path = address(kind, code) if index else "/404.html"
    place = OUT / (path.strip("/") + "/index.html" if path.endswith("/") else path.strip("/")) if path != "/" else OUT / "index.html"
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_text(f'<!doctype html>\n<html lang="{LANGUAGES[code][1]}" data-theme="sky">\n<head>\n{head(title, about, kind, code, structured, index)}\n</head>\n<body>\n<div class="sky" aria-hidden="true"></div>\n{header(kind, code)}\n{body}\n{footer(kind, code)}\n{scripts}<script type="module" src="/flow.js"></script>\n</body>\n</html>\n', encoding="utf-8")


def home(code: str) -> None:
    chosen, front = some(code, HOME_QUESTIONS), (HERE / "home.html").read_text(encoding="utf-8")
    themes, alts, shots = parts(code, "themes"), parts(code, "alts"), "/shots/" if code == "en" else f"/shots/{code}/"
    body = {"H1": " <br>".join(parts(code, "h1")), "LEAD": say(code, "lead"), "DOWNLOAD": f'<a class="solid" href="{DOWNLOAD}">{say(code, "download")}</a>',
            "SECOND": (f'<a class="glass" href="{APP_STORE}">App Store</a>' if APP_STORE else "") + f'<a class="glass" href="/app/">{say(code, "signin")}</a>',
            "WEBH": parts(code, "web")[0], "WEBP": bullets(parts(code, "web")[1], "ticks"), "KEEPH": parts(code, "keep")[0], "KEEPP": bullets(parts(code, "keep")[1]), "OPEN": f'<a class="solid" href="/app/">{say(code, "open")}</a>',
            "THEMES": "".join(f'<button data-theme="{name}" aria-pressed="{"true" if name == "sky" else "false"}">{label}</button>' for name, label in zip(("sky", "water", "cloud"), themes)),
            "DEMO": html.escape(say(code, "demo")), "ALT1": html.escape(alts[0]), "ALT2": html.escape(alts[1]), "ALT3": html.escape(alts[2]), "SHOTS": shots,
            "FACTS": "".join(f"<div><h2>{name}</h2>{bullets(text)}</div>" for name, text in (parts(code, f"f{n}") for n in (1, 2, 3))),
            "FREEH": say(code, "free"), "TICKS": "".join(f"<li>{tick}</li>" for tick in parts(code, "ticks")),
            "GUIDE": address("guide", code), "SEE": say(code, "see"), "QUESTIONS": say(code, "questions"), "FAQ": details(chosen), "FAQPAGE": address("faq", code), "ALLQ": say(code, "allq")}
    for mark, text in body.items():
        assert f"<!--{mark}-->" in front, mark
        front = front.replace(f"<!--{mark}-->", text)
    app = {**APP, "description": say(code, "about")} if code != "en" else APP
    save("home", code, say(code, "title"), say(code, "about"), front, data(*([WEBSITE] if code == "en" else []), app, PERSON, VIDEO, questions(chosen)), scripts='<script src="/site.js" defer></script>\n')


def faq(code: str) -> None:
    groups = "".join(f"<section><h2>{name}</h2>{details(group)}</section>" for name, group in FAQ) if code == "en" else details(asked(code))
    save("faq", code, say(code, "q.title"), say(code, "q.about"), f'<main class="words wide"><h1>{say(code, "q.h1")}</h1>{groups}<p class="more">{say(code, "q.more")}</p></main>',
         data(questions(asked(code)), trail(say(code, "q.h1"), address("faq", code)), PERSON))


# Dragging the app into the Applications folder, drawn, because the first step has no window of its own.
INSTALL = '''<span class="install" aria-hidden="true"><img src="/app/icon-pool.png" width="86" height="86" alt=""><svg viewBox="0 0 40 24" width="40" height="24"><path d="M3 12h32M26 4l9 8-9 8"/></svg><svg class="folder" viewBox="0 0 96 80" width="92" height="77"><path d="M6 14a8 8 0 0 1 8-8h20l9 10h39a8 8 0 0 1 8 8v42a8 8 0 0 1-8 8H14a8 8 0 0 1-8-8Z"/><path d="M36 58 48 34l12 24M40 51h16"/></svg></span>'''


def guide(code: str) -> None:
    now, where = time.localtime(), address("guide", code)
    day = MONTHS[code].format(d=now.tm_mday, m=MONTH[code].split()[now.tm_mon - 1], y=now.tm_year)
    steps = [parts(code, f"s{n}") for n in range(1, 6)]
    if not APP_STORE:
        steps[3][1] += " • " + say(code, "soon").rstrip(".।")
    by, updated = parts(code, "g.by")
    need, things = parts(code, "g.need")
    compare, versus = parts(code, "g.cmp")
    rows = "".join(f'<tr><th scope="row">{a}</th><td>{b}</td><td>{c}</td></tr>' for a, b, c in (parts(code, f"c{n}") for n in (2, 4, 5, 6)))
    window = lambda name, title: f'<img src="/guide/{code}-{name}.webp" width="460" height="620" loading="lazy" alt="{html.escape(plain(title))}">'  # noqa: E731
    shots = [INSTALL, window("setup", steps[1][0]), window("ready", steps[2][0]),
             f'<img class="tall" src="/shots/{"" if code == "en" else code + "/"}sky-chat.webp" width="393" height="852" loading="lazy" alt="{html.escape(parts(code, "alts")[0])}">', window("done", steps[4][0])]
    save("guide", code, say(code, "g.title"), say(code, "g.about"),
         f'''<main class="words wide"><h1>{say(code, "g.h1")}</h1>
<p class="lead">{say(code, "g.lead")}</p>
<p class="by">{by} <a href="https://www.navygeeks.in/" rel="author">Navyansh Kothari</a> · {updated} <time datetime="{TODAY}">{day}</time></p>
<section class="need"><h2>{need}</h2>{bullets(things, "ticks")}</section>
<ol class="steps">{"".join(f'<li id="step-{n}"><figure>{shots[n - 1]}</figure><div><h2>{name}</h2>{bullets(text)}</div></li>' for n, (name, text) in enumerate(steps, 1))}</ol>
<h2>{compare}</h2>
{bullets(versus)}
<div class="tablewrap"><table class="compare"><thead><tr><th scope="col"></th><th scope="col">My Attic</th><th scope="col">{say(code, "g.icloud")}</th></tr></thead><tbody>{rows}</tbody></table></div>
<h2>{say(code, "g.common")}</h2>{details(some(code, [2, 6, 8, 12]))}<p class="more"><a href="{address("faq", code)}">{say(code, "allq")}</a></p></main>''',
         data({"@type": "TechArticle", "headline": say(code, "g.h1"), "inLanguage": LANGUAGES[code][1], "datePublished": "2026-12-27", "dateModified": TODAY, "image": f"{SITE}/og.jpg", "mainEntityOfPage": SITE + where, "author": {"@id": PERSON["@id"]}, "publisher": {"@id": PERSON["@id"]}, "about": {"@id": f"{SITE}/#app"}},
              {"@type": "HowTo", "name": say(code, "g.h1"), "step": [{"@type": "HowToStep", "position": n, "name": name, "text": plain(text), "url": f"{SITE}{where}#step-{n}"} for n, (name, text) in enumerate(steps, 1)]},
              APP, PERSON, trail(parts(code, "menu")[0], where)))


def words(kind: str, code: str) -> None:
    """The privacy and support pages: a heading, and short sections."""
    k = kind[0] if kind == "privacy" else "u"
    sections = "".join(f"<h2>{name}</h2>{bullets(sentences(text) if k == 'p' else text)}" for name, text in (parts(code, f"{k}{n}") for n in range(1, 20) if f"{k}{n}" in TEXTS[code]))
    lead = bullets(sentences(say(code, f"{k}.lead"))) if f"{k}.lead" in TEXTS[code] else ""
    save(kind, code, say(code, f"{k}.title"), say(code, f"{k}.about"), f'<main class="words"><h1>{say(code, f"{k}.h1")}</h1>{lead}{sections}</main>', data(trail(say(code, f"{k}.h1"), address(kind, code)), PERSON))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    kinds = ("home", "guide", "faq", "privacy", "support")
    for code in LANGUAGES:
        home(code), guide(code), faq(code), words("privacy", code), words("support", code)
    name, text = parts("en", "404")
    save("home", "en", "Page not found | My Attic", "", f'<main class="words"><h1>{name}</h1><p>{text} <a href="/">My Attic</a></p></main>', index=False)

    alternates = lambda kind: "".join(f'<xhtml:link rel="alternate" hreflang="{facts[1]}" href="{SITE}{address(kind, other)}"/>' for other, facts in LANGUAGES.items())  # noqa: E731
    urls = [(address(kind, code), alternates(kind)) for kind in kinds for code in LANGUAGES]
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "".join(f"  <url><loc>{SITE}{p}</loc><lastmod>{TODAY}</lastmod>{links}</url>\n" for p, links in urls) + "</urlset>\n")
    (OUT / "robots.txt").write_text(f"# The app itself asks not to be listed through a header, so its icons and font can still be read here.\nUser-agent: *\nAllow: /\nDisallow: /__/\n\nSitemap: {SITE}/sitemap.xml\n")
    (OUT / "llms.txt").write_text(f"# My Attic\n\n> {APP['description']} Made by Navyansh Kothari (NavyGeeks).\n\n## Pages\n- [Front page]({SITE}/)\n- [How to back up WhatsApp from iPhone to Google Drive]({SITE}{GUIDE})\n- [Questions and answers]({SITE}/faq/)\n- [Help]({SITE}/support/)\n- [Privacy]({SITE}/privacy/)\n- [Source code]({REPO})\n\n## Questions\n" + "".join(f"\n### {q}\n{plain(a)}\n" for q, a in ALL))
    # Lets Bing and other search engines trust a "this page is new" message from publish.sh. The key is meant to be public.
    key = (HERE / "indexnow.txt").read_text().strip()
    (OUT / f"{key}.txt").write_text(key)
    print(f"Wrote {len(urls)} pages in {len(LANGUAGES)} languages")


if __name__ == "__main__":
    main()
