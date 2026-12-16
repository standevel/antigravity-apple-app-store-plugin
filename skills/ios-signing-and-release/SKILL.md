---
name: ios-signing-and-release
description: Configure iOS Xcode code signing, ExportOptions.plist, Info.plist privacy usage descriptions, PrivacyInfo.xcprivacy Privacy Manifest, background modes, and App Store Review readiness checks for Flutter and native iOS apps.
---

# iOS Signing, Privacy Manifest & App Review Readiness

Use this skill before archiving or submitting an iOS build to catch common Xcode signing errors and Apple App Review rejections early.

## 1. Xcode Signing & `ExportOptions.plist`

For App Store / TestFlight distribution (`ios/ExportOptions.plist`):

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>method</key>
  <string>app-store-connect</string>
  <key>signingStyle</key>
  <string>automatic</string>
  <key>teamID</key>
  <string>YOUR_TEAM_ID</string>
  <key>uploadSymbols</key>
  <true/>
  <key>manageAppVersionAndBuildNumber</key>
  <false/>
</dict>
</plist>
```

Quick signing diagnostics:
```bash
# List installed signing identities
security find-identity -v -p codesigning

# Verify Xcode team, bundle ID, and deployment target
xcodebuild -workspace ios/Runner.xcworkspace -scheme Runner -showBuildSettings | grep -E "PRODUCT_BUNDLE_IDENTIFIER|DEVELOPMENT_TEAM|IPHONEOS_DEPLOYMENT_TARGET"
```

## 2. `Info.plist` Mandatory Keys Audit

Inspect `ios/Runner/Info.plist` for every capability the app uses:
- **Export Compliance**:
  ```xml
  <key>ITSAppUsesNonExemptEncryption</key>
  <false/>
  ```
- **Privacy Usage Descriptions** (must explain *why* in clear user-facing language; generic text like "Needed for app" gets rejected):
  - `NSMicrophoneUsageDescription` (if recording audio/sermons)
  - `NSCameraUsageDescription` / `NSPhotoLibraryUsageDescription` (if capturing/saving images)
  - `NSUserTrackingUsageDescription` (required if requesting ATT / IDFA for ads)
- **Background Modes (`UIBackgroundModes`)**: Only declare modes the app genuinely uses (e.g., `audio`, `remote-notification`). Unused background modes cause Guideline 2.5.4 rejection.

## 3. Apple Privacy Manifest (`PrivacyInfo.xcprivacy`)

Apple requires apps and third-party SDKs using "Required Reason APIs" (such as `UserDefaults`, file timestamps, disk space, system boot time) to declare reasons in `ios/Runner/PrivacyInfo.xcprivacy` (added to the Runner target in Xcode).

Common Required Reason categories:
- `NSPrivacyAccessedAPICategoryUserDefaults` → `CA92.1` (access info from same app)
- `NSPrivacyAccessedAPICategoryFileTimestamp` → `C617.1` (inside app container)
- `NSPrivacyAccessedAPICategoryDiskSpace` → `E174.1` (display or check before writing)
- `NSPrivacyAccessedAPICategorySystemBootTime` → `35F9.1` (measure elapsed time)

## 4. Top App Review Rejection Checks (Pre-Submission)

1. **Account Deletion (Guideline 5.1.1(v))**: If users can create an account in-app, they MUST be able to initiate account deletion in-app.
2. **Sign in with Apple (Guideline 4.8)**: If the app offers third-party sign-in (Google, Facebook, etc.), it MUST also offer Sign in with Apple with equivalent prominence.
3. **In-App Purchases (Guideline 3.1.1)**: Digital content/subscriptions unlocked inside the app must use Apple StoreKit IAP (no external Stripe/web checkout links inside the iOS binary unless eligible under region-specific entitlements).
4. **Restore Purchases Button**: Subscription paywalls must include a visible **Restore Purchases** button plus working **Privacy Policy** and **Terms of Use (EULA)** links.
5. **Tablet / iPad Layout (Guideline 2.4.1)**: If `UIDeviceFamily` includes iPad (`2`), verify the app renders cleanly at iPad sizes without clipped modals or broken navigation.
6. **No Placeholder / Beta Text**: Remove "Coming soon" buttons that do nothing, lorem ipsum, or test ad unit IDs before submission.
