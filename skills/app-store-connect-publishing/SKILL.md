---
name: app-store-connect-publishing
description: Build, validate, and upload iOS and Flutter IPAs to TestFlight and the Apple App Store using flutter build ipa, xcodebuild, xcrun altool, App Store Connect API keys (.p8), and Fastlane (pilot/deliver). Use when releasing an iOS app, uploading a TestFlight build, checking App Store Connect processing, or automating iOS CI/CD publishing.
---

# App Store Connect & TestFlight Publishing

Use this skill to archive, validate, and upload iOS builds (Flutter or native Xcode) to **TestFlight** and **App Store Connect**.

## 1. Authentication (App Store Connect API Key — Recommended)

Prefer App Store Connect API Keys (`.p8`) over Apple ID passwords + app-specific passwords because API keys work non-interactively and do not trigger 2FA prompts.

1. In App Store Connect → **Users and Access → Integrations → App Store Connect API**, generate a key:
   - **App Manager** role is sufficient for `xcrun altool --validate-app` and `--upload-app`.
   - **Admin** role is required if `xcodebuild -exportArchive` needs to create/use **cloud-managed distribution certificates** headlessly (otherwise sign in to Xcode → Settings → Accounts once and create a local **Apple Distribution** certificate).
2. Save the key file at `~/.appstoreconnect/private_keys/AuthKey_<KEY_ID>.p8` with `chmod 600`.
3. Never commit `.p8` keys, Issuer IDs, or passwords to git. Export them via environment variables when running upload commands:
   - `APP_STORE_CONNECT_API_KEY_ID` (e.g., `ABC123DEF4`)
   - `APP_STORE_CONNECT_ISSUER_ID` (UUID from App Store Connect)

## 2. Build & Archive the IPA

### Flutter projects
Verify `version: <name>+<build>` in `pubspec.yaml` (every upload to the same version must increment `+<build>`).

```bash
flutter clean
flutter pub get
flutter build ipa --release \
  --export-options-plist=ios/ExportOptions.plist
```

Or without a custom plist (uses Xcode automatic signing):
```bash
flutter build ipa --release
```

### Troubleshooting: No Registered Devices on Team
If `flutter build ipa` or `xcodebuild archive` fails with `Your team has no devices from which to generate a provisioning profile`, archive unsigned and let `-exportArchive` sign with an **App Store Distribution** profile (which requires zero registered devices):

```bash
flutter build ios --release --no-codesign
xcodebuild -workspace ios/Runner.xcworkspace \
  -scheme Runner \
  -configuration Release \
  -destination generic/platform=iOS \
  -archivePath build/ios/archive/Runner.xcarchive \
  CODE_SIGNING_ALLOWED=NO \
  archive
xcodebuild -exportArchive \
  -archivePath build/ios/archive/Runner.xcarchive \
  -exportOptionsPlist ios/ExportOptions.plist \
  -exportPath build/ios/ipa \
  -allowProvisioningUpdates
```

> Ensure the explicit Bundle ID is registered in **developer.apple.com/account/resources/identifiers** and the app record exists in **App Store Connect → Apps** before running `-exportArchive` and `altool --upload-app`.

The resulting archive and IPA are written to:
- `build/ios/archive/Runner.xcarchive`
- `build/ios/ipa/<AppName>.ipa`

### Native Xcode projects
```bash
xcodebuild -workspace ios/Runner.xcworkspace \
  -scheme Runner \
  -configuration Release \
  -archivePath build/ios/archive/Runner.xcarchive \
  archive

xcodebuild -exportArchive \
  -archivePath build/ios/archive/Runner.xcarchive \
  -exportOptionsPlist ios/ExportOptions.plist \
  -exportPath build/ios/ipa
```

## 3. Validate Before Uploading

Catch missing icons, privacy strings, or signing mismatches before waiting on upload:

```bash
xcrun altool --validate-app \
  --type ios \
  --file build/ios/ipa/*.ipa \
  --apiKey "$APP_STORE_CONNECT_API_KEY_ID" \
  --apiIssuer "$APP_STORE_CONNECT_ISSUER_ID"
```

## 4. Upload to TestFlight / App Store Connect

### Option A: `xcrun altool` (Zero extra dependencies on macOS)
```bash
xcrun altool --upload-app \
  --type ios \
  --file build/ios/ipa/*.ipa \
  --apiKey "$APP_STORE_CONNECT_API_KEY_ID" \
  --apiIssuer "$APP_STORE_CONNECT_ISSUER_ID"
```

### Option B: Fastlane (`pilot` for TestFlight, `deliver` for App Store)
If `fastlane` is installed (`fastlane --version`), use an API key JSON or env vars:
```bash
# Upload to TestFlight and distribute to internal/external testers
fastlane pilot upload \
  --ipa build/ios/ipa/*.ipa \
  --api_key_path fastlane/asc_api_key.json \
  --skip_waiting_for_build_processing true

# Upload metadata, screenshots, and submit for App Review
fastlane deliver \
  --ipa build/ios/ipa/*.ipa \
  --api_key_path fastlane/asc_api_key.json \
  --submit_for_review false
```

## 5. Update App Store Metadata via REST API (No Fastlane Required)

This plugin bundles `scripts/asc_update_metadata.py` (stdlib Python + `openssl` ES256 JWT) to update App Store Connect metadata directly from a JSON file (`name`, `subtitle`, `privacyPolicyUrl`, `description`, `keywords`, `promotionalText`, `whatsNew`, `supportUrl`, `marketingUrl`):

```bash
python3 ~/.gemini/config/plugins/apple-app-store/scripts/asc_update_metadata.py \
  --bundle-id com.example.app \
  --key-id "$APP_STORE_CONNECT_API_KEY_ID" \
  --issuer-id "$APP_STORE_CONNECT_ISSUER_ID" \
  --locale en-US \
  --metadata-json store_assets/ios/metadata_en_us.json
```

> Note: On an app's first release (`1.0`), Apple rejects `whatsNew` (`HTTP 409 STATE_ERROR`); the script detects this and automatically retries without `whatsNew`.

### Upload Screenshots via REST API
This plugin also bundles `scripts/frame_screenshots.py` (exact `1320x2868` iPhone 6.9" and `2064x2752` iPad 13" RGB PNG sizing) and `scripts/asc_upload_screenshots.py` to upload screenshot sets (`APP_IPHONE_67`, `APP_IPAD_PRO_3GEN_129`):

```bash
python3 ~/.gemini/config/plugins/apple-app-store/scripts/frame_screenshots.py \
  --input-dir raw_screenshots/iphone --output-dir store_assets/ios/iphone_6_9 --preset iphone_6_9

python3 ~/.gemini/config/plugins/apple-app-store/scripts/asc_upload_screenshots.py \
  --bundle-id com.example.app \
  --key-id "$APP_STORE_CONNECT_API_KEY_ID" \
  --issuer-id "$APP_STORE_CONNECT_ISSUER_ID" \
  --locale en-US \
  --display-type APP_IPHONE_67 \
  --dir store_assets/ios/iphone_6_9 \
  --replace
```

### Multi-Locale Metadata Updates
Pass `--locales-dir store_assets/ios/locales` (containing `en-US.json`, `en-GB.json`, `es-MX.json`, etc.) to `asc_update_metadata.py` to update multiple App Store locales in one run.

## 6. Poll TestFlight Processing, Attach Build & Submit for App Review

1. **Poll build processing (optionally targeting a specific `--build-number`), set TestFlight "What to Test" notes, add to beta group, and attach to App Store version**:
   ```bash
   python3 ~/.gemini/config/plugins/apple-app-store/scripts/asc_builds.py \
     --bundle-id com.example.app \
     --key-id "$APP_STORE_CONNECT_API_KEY_ID" \
     --issuer-id "$APP_STORE_CONNECT_ISSUER_ID" \
     --wait \
     --build-number 3 \
     --whats-new-beta "Bug fixes and performance improvements." \
     --attach-to-version
   ```
2. **Pre-flight readiness check (dry-run by default), first-release account setup, live status check, & submit for App Review**:
   ```bash
   # Check live App Store version & review submission status anytime
   python3 ~/.gemini/config/plugins/apple-app-store/scripts/asc_submit_review.py \
     --bundle-id com.example.app \
     --key-id "$APP_STORE_CONNECT_API_KEY_ID" \
     --issuer-id "$APP_STORE_CONNECT_ISSUER_ID" \
     --status

   # Dry-run pre-flight check (also supports --primary-category, --secondary-category, --content-rights, --set-free-pricing)
   python3 ~/.gemini/config/plugins/apple-app-store/scripts/asc_submit_review.py \
     --bundle-id com.example.app \
     --key-id "$APP_STORE_CONNECT_API_KEY_ID" \
     --issuer-id "$APP_STORE_CONNECT_ISSUER_ID"

   # Submit to Apple App Review once all checks pass
   python3 ~/.gemini/config/plugins/apple-app-store/scripts/asc_submit_review.py \
     --bundle-id com.example.app \
     --key-id "$APP_STORE_CONNECT_API_KEY_ID" \
     --issuer-id "$APP_STORE_CONNECT_ISSUER_ID" \
     --submit
   ```
3. **Read & reply to App Store customer reviews**:
   ```bash
   python3 ~/.gemini/config/plugins/apple-app-store/scripts/asc_reviews.py \
     --bundle-id com.example.app \
     --key-id "$APP_STORE_CONNECT_API_KEY_ID" \
     --issuer-id "$APP_STORE_CONNECT_ISSUER_ID"
   ```

## 7. Post-Upload Checklist
- **Processing**: New builds typically take 5–20 minutes to finish processing in App Store Connect → **TestFlight**.
- **Export Compliance**: Set `ITSAppUsesNonExemptEncryption` to `false` in `ios/Runner/Info.plist` if the app only uses standard HTTPS/OS encryption, so TestFlight builds become available immediately without manual compliance clicks.
- **What to Test**: Add concise TestFlight release notes for external beta testers.
- **App Review Submission**: Select the processed build under the iOS version in App Store Connect, confirm Demo Account credentials if login is required, and submit for review.
