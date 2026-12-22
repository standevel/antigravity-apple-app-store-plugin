# Apple App Store Plugin for Antigravity

A battle-tested, end-to-end Antigravity plugin for auditing, auto-fixing, building, signing, optimizing, and publishing iOS and Flutter apps to **TestFlight** and the **Apple App Store**—with zero-dependency App Store Connect REST API scripts.

## Included Skills (4)

- **`app-store-connect-publishing`** — Archive IPAs (`flutter build ipa` / `xcodebuild`, including the no-device `CODE_SIGNING_ALLOWED=NO` + `-exportArchive` flow), upload via `xcrun altool` or Fastlane, poll TestFlight processing, attach builds, sync multi-locale metadata & screenshots, and submit for App Review.
- **`ios-aso`** — Optimize Apple App Store metadata within exact character limits (Title 30, Subtitle 30, Keywords 100, Promotional Text 170, Description 4000, What's New 4000), keyword deduplication, cross-localization, and iPhone/iPad screenshot dimensions.
- **`ios-signing-and-release`** — Configure Xcode signing (`ExportOptions.plist`), Keychain diagnostics, `Info.plist` export compliance & privacy strings, `PrivacyInfo.xcprivacy`, and pre-submission App Review checks.
- **`ios-in-app-purchases`** — StoreKit 2 / Flutter `in_app_purchase` setup, Sandbox testing, App Store Server Notifications V2 JWS webhooks, Guideline 3.1.2 paywall disclosures, and Restore Purchases compliance.

## Included Custom Subagent (1)

- **`app-review-auditor`** — Scans your iOS/Flutter project for Apple App Review blockers (export compliance, deployment targets, `ExportOptions.plist`, `PrivacyInfo.xcprivacy`, test ad keys, Guideline 4.8 Sign in with Apple, Guideline 5.1.1(v) Account Deletion, Guideline 3.1.2 paywalls) and **automatically fixes deterministic issues** before running remote App Store Connect pre-flight checks.

## Bundled Scripts (7 — Zero Pip Dependencies)

All App Store Connect scripts use Python 3 stdlib + `openssl` for ES256 JWT signing:

- **`scripts/asc_builds.py`** — Poll TestFlight build processing (`PROCESSING → VALID`, including targeting a specific `--build-number`), set "What to Test" beta notes, add to beta groups, and attach the valid build to your App Store version.
- **`scripts/asc_submit_review.py`** — Check live review status (`--status`), pre-flight check an App Store version (attached `VALID` build, copyright, description, keywords, Support URL, Privacy Policy URL, screenshots, category, content rights), configure first-release category/rights/Free pricing, and submit for App Review with `--submit`.
- **`scripts/asc_update_metadata.py`** — Update single-locale (`--metadata-json`) or multi-locale (`--locales-dir`) App Store metadata in both `PREPARE_FOR_SUBMISSION` and `WAITING_FOR_REVIEW` states, plus `--primary-category`, `--secondary-category`, `--content-rights`, and `--set-free-pricing` (automatically skips `whatsNew` on initial `1.0` releases).
- **`scripts/asc_upload_screenshots.py`** — Upload iPhone (`APP_IPHONE_67`) & iPad (`APP_IPAD_PRO_3GEN_129`) screenshot sets via Apple's 3-step reserve → chunked `PUT` → MD5 commit flow.
- **`scripts/frame_screenshots.py`** — Batch-convert raw screenshots to exact `1320×2868` (iPhone 6.9") or `2064×2752` (iPad 13") RGB PNGs via macOS `sips`.
- **`scripts/asc_iap_sync.py`** — Inspect App Store Connect Subscription Groups and one-time In-App Purchases.
- **`scripts/asc_reviews.py`** — Fetch live App Store customer reviews and publish developer responses.

## Prerequisites (macOS)

- Xcode Command Line Tools (`xcodebuild`, `xcrun altool`, `sips`)
- Python 3 + `openssl` (pre-installed on macOS)
- An Apple Developer Program membership and an App Store Connect API Key (`.p8`) stored outside version control at `~/.appstoreconnect/private_keys/AuthKey_<KEY_ID>.p8`

## Installation

Via Antigravity CLI:
```bash
agy plugin install https://github.com/standevel/antigravity-apple-app-store-plugin
```

Or clone directly into your Antigravity plugins directory:
```bash
git clone https://github.com/standevel/antigravity-apple-app-store-plugin.git ~/.gemini/config/plugins/apple-app-store
```

## License

MIT — see [LICENSE](./LICENSE).
