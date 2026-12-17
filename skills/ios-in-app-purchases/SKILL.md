---
name: ios-in-app-purchases
description: Configure iOS StoreKit 2 and Flutter in_app_purchase subscriptions, App Store Server Notifications V2 JWS webhooks, Sandbox testing, Guideline 3.1.2 paywall disclosures, and Restore Purchases compliance. Use when setting up iOS subscriptions, IAP server webhooks, or fixing App Review billing rejections.
---

# iOS In-App Purchases & Subscriptions

Use this skill when configuring, verifying, or troubleshooting **Apple StoreKit** subscriptions, one-time IAPs, and **App Store Server Notifications V2**.

## 1. Guideline 3.1.1 & 3.1.2 Paywall Compliance (Required for App Review)

Every iOS subscription paywall MUST include:
1. **Clear Pricing & Billing Period** (fetched dynamically from StoreKit `ProductDetails.price`, never hardcoded).
2. **Auto-Renewal Disclosure** directly visible on the paywall:
   > *"Payment will be charged to your Apple ID account at confirmation of purchase. Subscription automatically renews unless canceled at least 24 hours before the end of the current period. Manage or cancel anytime in Apple ID Account Settings."*
3. **Working Links** to both **Privacy Policy** and **Terms of Use (EULA)** directly on the paywall screen (and in App Store Connect App Description).
4. **Restore Purchases Button** clearly visible on the paywall (calls `InAppPurchase.instance.restorePurchases()` in Flutter or `AppStore.sync()` in StoreKit 2).
5. **No External Digital Checkout Links** inside the iOS binary (no Stripe/Paystack/Flutterwave web checkout for digital unlocks unless eligible under region-specific Apple entitlements).

## 2. Two-Layer Server Verification Architecture

Always implement BOTH layers so entitlements activate instantly AND stay accurate when renewals/refunds happen while the app is closed:

1. **Client-Triggered Receipt Verification (`POST /api/v1/billing/iap/verify`)**:
   - Authenticated (requires user JWT).
   - Called immediately after purchase or restore.
   - Verifies receipt/transaction with Apple and activates Pro entitlements immediately.
2. **App Store Server Notifications V2 (`POST /api/v1/billing/webhooks/apple`)**:
   - Anonymous HTTPS webhook configured in **App Store Connect → App Information → App Store Server Notifications** (both Production and Sandbox URLs).
   - Receives `{ "signedPayload": "<JWS>" }` from Apple.
   - Decode the JWS payload, validate `data.bundleId`, deduplicate by `notificationUUID`, decode nested `data.signedTransactionInfo`, and map lifecycle events:
     - `SUBSCRIBED`, `DID_RENEW`, `OFFER_REDEEMED`, `RENEWAL_EXTENDED` → `Active`, extend `CurrentPeriodEnd` from `expiresDate`.
     - `DID_CHANGE_RENEWAL_STATUS` (`AUTO_RENEW_DISABLED` / `AUTO_RENEW_ENABLED`) → toggle `AutoRenew`.
     - `DID_FAIL_TO_RENEW` → `PastDue` (keep access during `GRACE_PERIOD`).
     - `EXPIRED`, `GRACE_PERIOD_EXPIRED` → `Expired`, disable `AutoRenew`.
     - `REFUND`, `REVOKE` → `Cancelled` immediately.
     - `TEST` → return `200 OK` (required for Apple's Test Notification check).

## 3. Inspect Subscriptions via Plugin Script

List all configured Subscription Groups, product IDs, and one-time IAPs in App Store Connect:
```bash
python3 ~/.gemini/config/plugins/apple-app-store/scripts/asc_iap_sync.py \
  --bundle-id com.example.app \
  --key-id "$APP_STORE_CONNECT_API_KEY_ID" \
  --issuer-id "$APP_STORE_CONNECT_ISSUER_ID"
```

## 4. Sandbox Testing Checklist

1. Create a Sandbox Apple Account in **App Store Connect → Users and Access → Sandbox**.
2. On a physical iOS device, sign in under **Settings → Developer → Sandbox Apple Account** (do NOT sign out of your main iCloud account).
3. Test: initial purchase, renewal (accelerated in Sandbox: 1 month = 5 minutes), cancellation, restore on fresh install, and Test Notification delivery to your webhook.
