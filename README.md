# Apple App Store Plugin for Antigravity

A battle-tested Antigravity plugin for building, signing, optimizing, and publishing iOS and Flutter apps to **TestFlight** and the **Apple App Store**—including zero-dependency App Store Connect REST API scripts for updating live metadata and uploading screenshots.

## Included Skills

- **`app-store-connect-publishing`** — Archive IPAs (`flutter build ipa` / `xcodebuild`, including the no-device `CODE_SIGNING_ALLOWED=NO` + `-exportArchive` workflow), authenticate with App Store Connect API keys (`.p8`), validate and upload builds via `xcrun altool` or Fastlane (`pilot`/`deliver`), update live metadata, and upload screenshots.
- **`ios-aso`** — Optimize Apple App Store metadata within exact character limits (Title 30, Subtitle 30, Keywords 100, Promotional Text 170, Description 4000, What's New 4000), keyword deduplication, cross-localization, and iPhone/iPad screenshot dimensions.
- **`ios-signing-and-release`** — Configure Xcode code signing (`ExportOptions.plist`), Keychain diagnostics, `Info.plist` export compliance & privacy usage strings, Apple Privacy Manifest (`PrivacyInfo.xcprivacy`), background modes, and pre-submission App Review readiness checks.

## Bundled Scripts (Zero Dependencies)

Both scripts use Python 3 stdlib + `openssl` for ES256 JWT signing (no `pip install` required):

- **`scripts/asc_update_metadata.py`** — Update App Name, Subtitle, Privacy Policy URL, Description, Keywords, Promotional Text, What's New, Support URL, and Marketing URL directly in App Store Connect (automatically skips `whatsNew` on initial `1.0` releases).
- **`scripts/asc_upload_screenshots.py`** — Upload iPhone (`APP_IPHONE_67`) and iPad (`APP_IPAD_PRO_3GEN_129`) screenshot sets using Apple's 3-step reservation, chunked `PUT`, and MD5 commit API.

## Prerequisites (macOS)

- Xcode Command Line Tools (`xcodebuild`, `xcrun altool`)
- Python 3 + `openssl` (pre-installed on macOS)
- An Apple Developer Program membership and an App Store Connect API Key (`.p8`) stored outside version control at `~/.appstoreconnect/private_keys/AuthKey_<KEY_ID>.p8`
- Optional: Flutter SDK (for Flutter iOS apps) and Fastlane (`pilot` / `deliver`)

## Installation

```bash
agy plugin install https://github.com/standevel/antigravity-apple-app-store-plugin
```

## License

MIT — see [LICENSE](./LICENSE).
