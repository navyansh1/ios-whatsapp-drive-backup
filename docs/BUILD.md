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

## The iPhone app in the App Store

- `iphone/eas.json` builds and uploads it with [EAS](https://docs.expo.dev/build/introduction/): `eas build --platform ios --profile production`, then `eas submit`. The app is plain Swift; nothing of Expo is inside.
- `iphone/store/` makes the texts and pictures of the store page.

## Fixes for the iPhone screens

Small corrections can reach people without a new version. See the comments in `iphone/ios/MyAttic/Updates.swift`.

```bash
iphone/build-web.sh && mac/.venv/bin/python tools/update-screens.py && site/publish.sh
```

- Only for fixes to screens that Apple has reviewed.
- When `Bridge.swift` changes, raise `Updates.shell` and send a new version to the App Store.
- **Publishing your own copy of the app?** Run `tools/update-screens.py key` and put the key it prints, and your own web address, into `Updates.swift`. Otherwise your app would wait for our updates.
