#!/usr/bin/env python3
"""Fetch App Store customer reviews and optionally publish developer responses.

Uses only Python stdlib + `openssl` CLI (no pip dependencies).
"""

import argparse
import os
import sys
import urllib.parse

from asc_update_metadata import api_request, make_jwt


def main() -> int:
    parser = argparse.ArgumentParser(description="Read and reply to App Store customer reviews.")
    parser.add_argument("--bundle-id", required=True)
    parser.add_argument("--key-id", default=os.environ.get("APP_STORE_CONNECT_API_KEY_ID"))
    parser.add_argument("--issuer-id", default=os.environ.get("APP_STORE_CONNECT_ISSUER_ID"))
    parser.add_argument("--key-path", required=False)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--reply-review-id", help="Customer review ID to reply to")
    parser.add_argument("--reply-body", help="Developer response text")
    args = parser.parse_args()

    if not args.key_id or not args.issuer_id:
        print("Error: --key-id and --issuer-id (or env vars) are required.", file=sys.stderr)
        return 2

    key_path = args.key_path or os.path.expanduser(f"~/.appstoreconnect/private_keys/AuthKey_{args.key_id}.p8")
    token = make_jwt(args.key_id, args.issuer_id, key_path)

    if args.reply_review_id:
        if not args.reply_body:
            print("Error: --reply-body is required with --reply-review-id.", file=sys.stderr)
            return 2
        resp = api_request(
            token,
            "POST",
            "/customerReviewResponses",
            {
                "data": {
                    "type": "customerReviewResponses",
                    "attributes": {"responseBody": args.reply_body},
                    "relationships": {"review": {"data": {"type": "customerReviews", "id": args.reply_review_id}}},
                }
            },
        )
        print(f"Published response {resp['data']['id']} to review {args.reply_review_id}.")
        return 0

    q = urllib.parse.urlencode({"filter[bundleId]": args.bundle_id})
    apps = api_request(token, "GET", f"/apps?{q}").get("data", [])
    if not apps:
        print(f"Error: App '{args.bundle_id}' not found.", file=sys.stderr)
        return 1
    app_id = apps[0]["id"]

    reviews = api_request(token, "GET", f"/apps/{app_id}/customerReviews?sort=-createdDate&limit={args.limit}").get("data", [])
    if not reviews:
        print("No customer reviews found yet.")
        return 0

    for r in reviews:
        a = r["attributes"]
        print(f"[{a.get('rating')}★] ({r['id']}) {a.get('title', '')} — by {a.get('reviewerNickname', 'Anonymous')} ({a.get('territory')})")
        print(f"  {a.get('body', '').strip()}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
