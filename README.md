# My Attic: iPhone WhatsApp backup to Google Drive

Back up WhatsApp from an iPhone to your own Google Drive, then read and search it in a fast web app that works like a messenger and opens offline.

- **One button on the Mac.** Connect the iPhone, press "Back up now", enter your passcode on the phone. Later runs add only what is new.
- **Nothing is ever removed.** Media you clear from the phone, and messages deleted later, stay in the archive.
- **Checked before it is called safe.** Every upload is compared with the checksum Google Drive reports.
- **Read-only on the iPhone.** The code contains no restore, delete or erase function.
- **No server and no running cost.** Your files are in your Drive. Firebase's free plan hosts the app and the sign-in.

> Not affiliated with or endorsed by WhatsApp, Meta, Apple or Google. Use it only for your own account and phone.

## How it works

```
iPhone ──USB──▶ encrypted disk image ──▶ Mac: read, de-duplicate, thumbnails ──▶ your Google Drive
                                                                                      │
                          web app on your phone: chats, search, media  ◀──────────────┘
```

| Part | Where | What it does |
|---|---|---|
| `mac/phone_backup.py` | Mac | Asks the iPhone for Apple's normal local backup, using [pymobiledevice3](https://github.com/doronz88/pymobiledevice3) |
| `mac/packed_backup.py`, `mac/packs.py` | Mac | Store the backup's many small files inside a few large ones, so spinning disks keep up |
| `mac/wa_reader.py` | Mac | Reads chats and media from the backup, decrypting it if it has a password |
| `mac/wa_archive.py` | Mac | The permanent, add-only archive |
| `mac/wa_export.py` | Mac | Builds the database, search index and thumbnail packs for the phone |
| `mac/wa_upload.py` | Mac | Resumable, verified upload to Google Drive |
| `mac/auto_start.sh` | Mac | Optional: starts a backup when the iPhone and the disk are both connected |
| `mac/app/` | Mac | The window with the button |
| `app/` | Phone | The web app (Preact, SQLite in the browser) |

## Why it is fast on an ordinary hard disk

An iPhone backup is well over fifty thousand mostly tiny files. A spinning disk has to move its head for each of them, and on the first real run that nearly stopped the backup:

| | Files stored one by one | Files packed together |
|---|---|---|
| Speed after the first 40% | about 1 MB/s and falling | 20 to 36 MB/s |
| Time for a 56 GB backup | about 12 hours at that pace | 38 minutes |

Same iPhone 15 (USB 2), same cable, same external hard disk, one run each. So this tool speaks Apple's normal backup protocol but appends every file to 2 GB packs and keeps the folder tree in memory. The phone cannot tell the difference: tests replay the same conversation against the ordinary receiver and require identical answers, and at the end the phone checks that every file it listed has arrived. The media archive is stored the same way.

Later backups are incremental, as with Finder: the phone sends only files that are new or changed.

## What you need

- A Mac with macOS 14 or later, and [Homebrew](https://brew.sh)
- An external disk with room for a full backup of your iPhone
- A Google account for the files, and a Firebase project on the free plan
- `brew install uv ffmpeg node google-cloud-sdk`, `npm install -g firebase-tools`, and Apple's command line tools

## Install

```bash
./install.sh
```

This puts the engine in `~/Library/Application Support/WA Backup` and the app in `~/Applications`.
First-time setup of the disk image, Firebase project and Drive sign-in is still done by hand. A guided setup is planned.

## Good to know

- **The passcode cannot be skipped.** Apple asks for it on the phone at every computer backup, also when the backup starts by itself.
- **The whole phone is backed up, only WhatsApp is read.** Apple offers no smaller backup. The rest stays encrypted on your disk, is never uploaded, and is what makes the next backup short.
- **Some iPhones require a backup password.** Phones with a management profile may refuse a backup without one. The app asks you to set it.
- **Only what is on the phone can be saved.** Media that was never downloaded, or already deleted, is shown as missing.
- **The Drive key is on your phone.** With no server, the web app keeps a long-lived key after you sign in. It opens only files this tool created. Revoke it at any time under your Google account's third-party connections.
- **Other people's messages are in your archive.** Look after it accordingly.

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

The second command makes 60,000 invented messages, so the app can be developed without real chats.

## Licence

GPL-3.0, the same as pymobiledevice3, which this project builds on.
