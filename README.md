# iPhone WhatsApp archive on Google Drive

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
| `mac/wa_reader.py` | Mac | Reads chats and media from the backup, decrypting it if it has a password |
| `mac/wa_archive.py` | Mac | The permanent, add-only archive |
| `mac/wa_export.py` | Mac | Builds the database, search index and thumbnail packs for the phone |
| `mac/wa_upload.py` | Mac | Resumable, verified upload to Google Drive |
| `mac/app/` | Mac | The window with the button |
| `app/` | Phone | The web app (Preact, SQLite in the browser) |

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

- **The passcode cannot be skipped.** Apple asks for it on the phone at every computer backup.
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
