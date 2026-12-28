# Building My Attic yourself

For programmers, and for Macs with an Intel chip. Everybody else can [download the app](../README.md#install): it needs no Terminal.

```bash
brew install uv node && brew install --cask gcloud-cli && npm install -g firebase-tools
```

```bash
git clone https://github.com/navyansh1/ios-whatsapp-drive-backup.git my-attic && cd my-attic && ./setup.sh
```

This way uses a free Firebase project of your own for signing in, and puts the phone app at your own web address. `./setup.sh --dry-run` shows what the setup would do online without doing it. `tools/package.sh` makes the downloadable app.

The iPhone app is in `iphone/`: run `iphone/build-web.sh`, put your Google client for iPhone apps in `iphone/ios/Google.xcconfig`, and open `iphone/ios/MyAttic.xcodeproj` in Xcode.
