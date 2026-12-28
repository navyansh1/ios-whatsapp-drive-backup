<h1 align="center">My Attic: WhatsApp backup using Google Drive</h1>

<p align="center">
  Back up WhatsApp from iPhone to Google Drive, without iCloud. Then search and read every chat, photo and document, even offline.<br>
  Free and open source, by <a href="https://www.navygeeks.in/">Navyansh Kothari</a>.
</p>

<p align="center">
  <a href="https://github.com/navyansh1/ios-whatsapp-drive-backup/releases/latest/download/My-Attic-arm64.dmg"><img src="docs/download.webp" width="330" alt="Download My Attic for Mac"></a>
</p>

<p align="center">
  <a href="https://myattic.navygeeks.in"><b>Website</b></a> ·
  <a href="#install">Install</a> ·
  <a href="https://myattic.navygeeks.in/backup-whatsapp-iphone-to-google-drive/">Step-by-step guide</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#questions">Questions</a> ·
  <a href="https://myattic.navygeeks.in/privacy/">Privacy</a>
</p>

<p align="center">
  <img src="https://img.shields.io/github/v/release/navyansh1/ios-whatsapp-drive-backup?color=2d66db" alt="Latest release">
  <img src="https://img.shields.io/badge/Mac-macOS%2014%2B%2C%20Apple%20silicon-2d66db" alt="macOS 14 or later, Apple silicon">
  <img src="https://img.shields.io/badge/licence-GPL--3.0-2d66db" alt="Licence: GPL-3.0">
  <img src="https://img.shields.io/github/stars/navyansh1/ios-whatsapp-drive-backup?color=2d66db" alt="GitHub stars">
</p>

<p align="center">
  <a href="https://myattic.navygeeks.in/demo.mp4"><img src="docs/demo.webp" width="100%" alt="Demo: back up WhatsApp from iPhone to Google Drive with one click on a Mac, then search chats, open photos, share files and read PDF, Word and PowerPoint documents on the iPhone"></a>
</p>

WhatsApp on iPhone backs up to iCloud only, and you cannot open that backup to read it. My Attic is a **WhatsApp backup app for iPhone and Mac** that copies your chats, photos, videos, voice notes and documents to **your own Google Drive**, and a **WhatsApp chat viewer** that opens them.

- **Free up WhatsApp storage on your iPhone.** Once a backup is checked, you can clear old media in WhatsApp. It stays in your backup.
- **WhatsApp backup without iCloud.** It also works when your iCloud storage is full.
- **Only what's new is copied.** The first backup is long. Later ones add new messages and files.
- **Nothing is ever removed.** Messages and media you delete later stay in the backup.
- **Checked before it is called safe.** Every upload is compared with the checksum Google Drive reports.
- **Read-only on the iPhone.** No jailbreak, and the code has no restore, delete or erase function.
- **No server in the middle.** Your files go from your Mac to your Drive. This project never receives them.
- **In your language.** English, Español, Português, Deutsch, Italiano, Français, Türkçe and हिन्दी, on the Mac, the iPhone and the [website](https://myattic.navygeeks.in).

> Not affiliated with or endorsed by WhatsApp, Meta, Apple or Google. Use it only for your own account and phone.

## On your phone

<p align="center"><img src="docs/phones.webp" width="100%" alt="WhatsApp backup viewer on iPhone: chat list, a chat with photos and reactions, and a media gallery with dates"></p>

- Search every chat at once, or inside one chat, in many languages including Hindi
- Media, documents, links and voice notes for each person or group, with date and time
- Photos and videos that swipe, pinch and close like in the Photos app
- Opens PDF, Word, PowerPoint, Excel, CSV, text, code, notebooks and ZIP files, with the first page as a preview
- See what takes up the space: chats by size, everything over 5 MB, sorted large to small
- Share any file, or copy its Google Drive link
- Replies, reactions, polls, calls and starred messages
- A native iPhone app with a Liquid Glass bar and Face ID lock, on its way to the App Store
- Chats work without internet
- Three moving themes: Blue sky, Clear water and Pastel, light and dark

The pictures show made-up chats.

## On your Mac

<p align="center"><img src="docs/mac.webp" width="100%" alt="My Attic for Mac: ready to back up, copying from the iPhone, and finished"></p>

Connect the iPhone and your disk, press **Back up now**, and enter your passcode on the phone. It can also start by itself when both are connected.

## Install

**You need** a Mac with Apple silicon and macOS 14 or later, your iPhone and its cable, an external disk with room for your whole iPhone twice, and a Google account with enough Drive space for your WhatsApp media.

1. **[Download My Attic](https://github.com/navyansh1/ios-whatsapp-drive-backup/releases/latest/download/My-Attic-arm64.dmg)**, open the file and drag the app to Applications.
2. **Open it.** The app is not registered with Apple yet, so macOS stops it the first time. Go to System Settings, Privacy & Security, and choose **Open Anyway**.
3. **Two steps:** sign in with Google and tick the Google Drive box, then choose your disk. No accounts to make, nothing else to install.
4. **Press Back up now**, and enter your passcode on the iPhone.
5. **On your iPhone**, open My Attic and sign in with the same Google account. The iPhone app is on its way to the App Store. Until it is there, your photos, videos and documents already open in Google Drive.

> This is an early version. If a step fails, please [open an issue](https://github.com/navyansh1/ios-whatsapp-drive-backup/issues).

<details><summary><b>Build it from source, with your own Google project</b> (also for Macs with an Intel chip)</summary>

```bash
brew install uv node && brew install --cask gcloud-cli && npm install -g firebase-tools
```

```bash
git clone https://github.com/navyansh1/ios-whatsapp-drive-backup.git my-attic && cd my-attic && ./setup.sh
```

This way uses a free Firebase project of your own for signing in, and puts the phone app at your own web address. `./setup.sh --dry-run` shows what the setup would do online without doing it. `tools/package.sh` makes the downloadable app.

The iPhone app is in `iphone/`: run `iphone/build-web.sh`, put your Google client for iPhone apps in `iphone/ios/Google.xcconfig`, and open `iphone/ios/MyAttic.xcodeproj` in Xcode.
</details>

## How it works

```
iPhone ──cable──▶ encrypted archive on your disk ──▶ your Google Drive ──▶ the app on your phone
                  read, de-duplicate, thumbnails       checked uploads      chats, search, media
```

1. The Mac asks the iPhone for Apple's normal local backup, using [pymobiledevice3](https://github.com/doronz88/pymobiledevice3).
2. It reads only WhatsApp from that backup and adds what is new to a permanent archive.
3. It makes PDF copies of Word and PowerPoint files, using the Mac's own preview, so the phone can open them.
4. It uploads media, thumbnails and a compact search database to your Drive.
5. The phone app reads them straight from your Drive, after you sign in to Google on the phone.

| Part | What it does |
|---|---|
| `mac/phone_backup.py` | Asks the iPhone for a backup |
| `mac/packed_backup.py`, `mac/packs.py` | Store many small files inside a few large ones |
| `mac/wa_reader.py` | Reads chats and media, decrypting the backup if it has a password |
| `mac/wa_archive.py` | The permanent, add-only archive |
| `mac/office.py`, `mac/papers.swift` | PDF copies of Office files, and pictures of first pages |
| `mac/wa_export.py` | Builds the database, search index and thumbnails for the phone |
| `mac/wa_upload.py` | Resumable, checked upload to Google Drive |
| `mac/setup.py` | The guided setup for your own Google project |
| `mac/app/` | The Mac app (SwiftUI, Metal) |
| `iphone/` | The iPhone app (Swift, SQLite, Liquid Glass, Face ID), which shows the screens in `app/` |
| `app/` | The screens and the web app (Preact, SQLite in the browser, [PhotoSwipe](https://photoswipe.com), [Media Chrome](https://www.media-chrome.org), [PDF.js](https://mozilla.github.io/pdf.js/), [SheetJS](https://sheetjs.com)) |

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

**Can I back up WhatsApp from iPhone to Google Drive?**
Not with WhatsApp itself, which only offers iCloud on an iPhone. My Attic does it with a Mac and a cable.

**In what format is the backup saved?**
Photos, videos, voice notes and documents are ordinary files you can open in Google Drive. Messages are one compressed SQLite database that the app reads.

**Can I restore it into WhatsApp, or move to Android?**
No. It is for reading, searching and keeping. To move to a new phone, use WhatsApp's own transfer.

**Is it an alternative to iMazing?**
For keeping and reading WhatsApp chats, yes. iMazing is a paid app that does much more with an iPhone.

**Does it work with the iCloud backup?**
It does not use iCloud at all. It reads the local backup your iPhone makes over the cable.

**Why does it copy my whole iPhone if I only want WhatsApp?**
Apple offers no smaller backup. The rest stays encrypted on your disk, is never uploaded, and lets later backups copy only what changed.

**Why does it ask for my passcode?**
Apple asks for it on the phone at every computer backup, also when the backup starts by itself. My Attic never sees it.

**What does it cost?**
Nothing. You only need enough Google Drive space for your media.

**My iPhone insists on a backup password.**
Phones with a work or school profile may do that. Set one in My Attic's settings. It is kept in your Mac's Keychain.

**Some media is shown as missing.**
Only what is on the phone can be saved. Media that was never downloaded, or was deleted before the first backup, is gone.

**What if I lose my phone?**
The phone app keeps a key that opens only the files My Attic made. Remove it at any time under your Google account's third-party connections.

**What about other people's messages?**
They are in your backup too, so keep it to yourself.

**Android?**
Backups are for iPhone only. 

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

The texts are in `app/src/words/table.tsv`, `mac/app/words.tsv` and `site/texts/`. A better word for your language is a very welcome pull request.

The second command makes 60,000 invented messages, so the app can be developed without real chats. Bug reports and pull requests are welcome. Please never attach real chats or backups.

If My Attic kept something you care about, a star helps other people find it.

## Licence

[GPL-3.0](LICENSE), the same as pymobiledevice3, which this project builds on. Made by [NavyGeeks](https://www.navygeeks.in/).
