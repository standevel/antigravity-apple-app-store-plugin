#!/usr/bin/env python3
"""Inspect In-App Purchases and Auto-Renewable Subscription Groups via App Store Connect API.

Uses only Python stdlib + `openssl` CLI (no pip dependencies).
"""

import argparse
import os
import sys
import urllib.parse

from asc_update_metadata import api_request, make_jwt


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect App Store Connect IAPs and Subscription Groups.")
    parser.add_argument("--bundle-id", required=True)
    parser.add_argument("--key-id", default=os.environ.get("APP_STORE_CONNECT_API_KEY_ID"))
    parser.add_argument("--issuer-id", default=os.environ.get("APP_STORE_CONNECT_ISSUER_ID"))
    parser.add_argument("--key-path", required=False)
    args = parser.parse_args()

    if not args.key_id or not args.issuer_id:
        print("Error: --key-id and --issuer-id (or env vars) are required.", file=sys.stderr)
        return 2

    key_path = args.key_path or os.path.expanduser(f"~/.appstoreconnect/private_keys/AuthKey_{args.key_id}.p8")
    token = make_jwt(args.key_id, args.issuer_id, key_path)

    q = urllib.parse.urlencode({"filter[bundleId]": args.bundle_id})
    apps = api_request(token, "GET", f"/apps?{q}").get("data", [])
    if not apps:
        print(f"Error: App '{args.bundle_id}' not found.", file=sys.stderr)
        return 1
    app_id = apps[0]["id"]
    print(f"App: {apps[0]['attributes'].get('name')} ({app_id})\n")

    groups = api_request(token, "GET", f"/apps/{app_id}/subscriptionGroups").get("data", [])
    print(f"Subscription Groups ({len(groups)}):")
    for g in groups:
        print(f"  - {g['attributes'].get('referenceName')} (id={g['id']})")
        subs = api_request(token, "GET", f"/subscriptionGroups/{g['id']}/subscriptions").get("data", [])
        for s in subs:
            sa = s["attributes"]
            print(f"      • {sa.get('productId')} | {sa.get('name')} | {sa.get('subscriptionPeriod')} | state={sa.get('state')}")

    iaps = api_request(token, "GET", f"/apps/{app_id}/inAppPurchasesV2").get("data", [])
    print(f"\nOne-Time In-App Purchases ({len(iaps)}):")
    for p in iaps:
        pa = p["attributes"]
        print(f"  - {pa.get('productId')} | {pa.get('name')} | {pa.get('inAppPurchaseType')} | state={pa.get('state')}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
