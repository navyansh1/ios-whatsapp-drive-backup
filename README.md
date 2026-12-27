<p align="center">
  <img src="docs/hero.webp" width="100%" alt="My Attic: back up WhatsApp from iPhone to Google Drive. The phone app beside the Mac app.">
</p>

<h1 align="center">My Attic</h1>

<p align="center">
  <b>WhatsApp backup from iPhone to your own Google Drive.</b><br>
  One button on the Mac. A fast app on your phone to read and search everything, even offline.
</p>

<p align="center">
  <a href="https://myattic.navygeeks.in"><b>Website</b></a> ·
  <a href="#set-it-up">Set it up</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#questions">Questions</a> ·
  <a href="https://myattic.navygeeks.in/privacy/">Privacy</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/licence-GPL--3.0-2d66db" alt="Licence: GPL-3.0">
  <img src="https://img.shields.io/badge/Mac-macOS%2014%2B-2d66db" alt="macOS 14 or later">
  <img src="https://img.shields.io/badge/running%20cost-free%20plans-2d66db" alt="Runs on free plans">
  <img src="https://img.shields.io/github/stars/navyansh1/ios-whatsapp-drive-backup?color=2d66db" alt="GitHub stars">
</p>

WhatsApp on iPhone backs up to iCloud, and you cannot open that backup to read it. My Attic copies your chats, photos, videos, voice notes and documents to **your own Google Drive**, and gives you an app that opens them.

- **Free up your iPhone.** Once a backup is checked, you can clear old media in WhatsApp. It stays in your attic.
- **Only what's new is copied.** The first backup is long. Later ones add new messages and files.
- **Nothing is ever removed.** Messages and media you delete later stay in the archive.
- **Checked before it is called safe.** Every upload is compared with the checksum Google Drive reports.
- **Read-only on the iPhone.** The code has no restore, delete or erase function.
- **No server in the middle.** Your files go from your Mac to your Drive. This project never receives them.

> Not affiliated with or endorsed by WhatsApp, Meta, Apple or Google. Use it only for your own account and phone.

## On your phone

<p align="center"><img src="docs/phones.webp" width="100%" alt="WhatsApp archive viewer on iPhone: chat list, a chat with photos and reactions, and a media gallery with dates"></p>

- Search every chat at once, or inside one chat, in many languages including Hindi
- Media, documents, links and voice notes for each person or group, with date and time
- Photos and videos that swipe, pinch and close like in the Photos app
- Opens PDF, Word, PowerPoint, Excel, CSV, text, code, notebooks and ZIP files, with the first page as a preview
- Replies, reactions, polls, calls and starred messages
- Opens full-screen from the Home Screen, and chats work without internet
- Three moving themes: Blue sky, Clear water and Iridescent, light and dark

The pictures show made-up chats.

## On your Mac

<p align="center"><img src="docs/mac.webp" width="100%" alt="My Attic for Mac: ready to back up, copying from the iPhone, and finished"></p>

Connect the iPhone and your disk, press **Back up now**, and enter your passcode on the phone. It can also start by itself when both are connected.

## Set it up

**You need**

- A Mac with macOS 14 or later, and an iPhone with a cable
- An external disk with room for your whole iPhone, twice
- A Google account with enough Drive space for your WhatsApp media
- [Homebrew](https://brew.sh), and Apple's command line tools (`xcode-select --install`)

**1. Install the free tools**

```bash
brew install uv ffmpeg node && brew install --cask gcloud-cli && npm install -g firebase-tools
```

**2. Get My Attic**

```bash
git clone https://github.com/navyansh1/ios-whatsapp-drive-backup.git my-attic && cd my-attic
```

**3. Run the guided setup**

```bash
./setup.sh
```

It installs the Mac app, then goes through six steps: tools, your Google sign-in, a free Firebase project of your own, the encrypted archive on your disk, Google Drive, and the phone app at your own web address. Finished steps are skipped, so you can stop and run it again. To see what it would do without creating anything online, use `./setup.sh --dry-run`.

> The guided setup is new, and a complete run on a brand-new Google account has not been tested yet. If a step fails, please [open an issue](https://github.com/navyansh1/ios-whatsapp-drive-backup/issues).

## How it works

```
iPhone ──cable──▶ encrypted archive on your disk ──▶ your Google Drive ──▶ the app on your phone
                  read, de-duplicate, thumbnails       checked uploads      chats, search, media
```

1. The Mac asks the iPhone for Apple's normal local backup, using [pymobiledevice3](https://github.com/doronz88/pymobiledevice3).
2. It reads only WhatsApp from that backup and adds what is new to a permanent archive.
3. It makes PDF copies of Word and PowerPoint files, using the Mac's own preview, so the phone can open them.
4. It uploads media, thumbnails and a compact search database to your Drive.
5. The phone app reads them straight from your Drive. Firebase's free plan holds the app itself and the sign-in.

| Part | What it does |
|---|---|
| `mac/phone_backup.py` | Asks the iPhone for a backup |
| `mac/packed_backup.py`, `mac/packs.py` | Store many small files inside a few large ones |
| `mac/wa_reader.py` | Reads chats and media, decrypting the backup if it has a password |
| `mac/wa_archive.py` | The permanent, add-only archive |
| `mac/office.py`, `mac/papers.swift` | PDF copies of Office files, and pictures of first pages |
| `mac/wa_export.py` | Builds the database, search index and thumbnails for the phone |
| `mac/wa_upload.py` | Resumable, checked upload to Google Drive |
| `mac/setup.py` | The guided setup |
| `mac/app/` | The Mac app (SwiftUI) |
| `app/` | The phone app (Preact, SQLite in the browser, [PhotoSwipe](https://photoswipe.com), [Media Chrome](https://www.media-chrome.org), [PDF.js](https://mozilla.github.io/pdf.js/), [SheetJS](https://sheetjs.com)) |

### Why it is fast on an ordinary hard disk

An iPhone backup is well over fifty thousand mostly tiny files. A spinning disk has to move its head for each of them, and on the first real run that nearly stopped the backup:

| | Files stored one by one | Files packed together |
|---|---|---|
| Speed after the first 40% | about 1 MB/s and falling | 20 to 36 MB/s |
| Time for a 56 GB backup | about 12 hours at that pace | 38 minutes |

Same iPhone 15 (USB 2), same cable, same external hard disk, one run each. My Attic speaks Apple's normal backup protocol but appends every file to 2 GB packs and keeps the folder tree in memory. Tests replay the same conversation against the ordinary receiver and require identical answers.

### Is anything missing?

One full archive was compared with what a separate open-source WhatsApp exporter read from the same backup. Both found the same chats and the same message IDs.

## Questions

**Does it work with the iCloud backup?**
It does not use iCloud at all. It reads the local backup your iPhone makes over the cable.

**Why does it copy my whole iPhone if I only want WhatsApp?**
Apple offers no smaller backup. The rest stays encrypted on your disk, is never uploaded, and lets later backups copy only what changed.

**Why does it ask for my passcode?**
Apple asks for it on the phone at every computer backup, also when the backup starts by itself. My Attic never sees it.

**What does it cost?**
Firebase's free plan needs no payment card, and there is no other server. You only need enough Google Drive space for your media.

**My iPhone insists on a backup password.**
Phones with a work or school profile may do that. Set one in My Attic's settings. It is kept in your Mac's Keychain.

**Some media is shown as missing.**
Only what is on the phone can be saved. Media that was never downloaded, or was deleted before the first backup, is gone.

**What if I lose my phone?**
The phone app keeps a key that opens only the files My Attic made. Remove it at any time under your Google account's third-party connections.

**What about other people's messages?**
They are in your archive too. Look after it accordingly.

**Android?**
Backups are for iPhone only. The reading app is a web app, so it may open on Android, but it is only tested with Safari's engine.

## Development

```bash
mac/.venv/bin/python -m pytest mac/tests
```

```bash
mac/.venv/bin/python mac/tests/make_sample.py /tmp/sample-archive app/public/sample 60000
```

```bash
npm --prefix app run dev
```

The second command makes 60,000 invented messages, so the app can be developed without real chats. Bug reports and pull requests are welcome. Please never attach real chats or backups.

If My Attic kept something you care about, a star helps other people find it.

## Licence

[GPL-3.0](LICENSE), the same as pymobiledevice3, which this project builds on. Made by [NavyGeeks](https://www.navygeeks.in/).
