#!/usr/bin/env python3
"""Upload iPhone and iPad screenshots to App Store Connect via REST API.

Uses only Python stdlib + `openssl` CLI (no pip dependencies).
Supports Apple's 3-step screenshot reservation, chunked PUT upload, and MD5 commit.
"""

import argparse
import glob
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

from asc_update_metadata import API_BASE, api_request, make_jwt


def upload_bytes(url: str, headers: dict, payload: bytes) -> None:
    req = urllib.request.Request(url, data=payload, method="PUT", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            resp.read()
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"PUT upload failed HTTP {err.code}: {detail}") from err


def get_or_create_screenshot_set(token: str, vloc_id: str, display_type: str) -> str:
    sets = api_request(
        token,
        "GET",
        f"/appStoreVersionLocalizations/{vloc_id}/appScreenshotSets",
    ).get("data", [])
    existing = next(
        (s for s in sets if s["attributes"].get("screenshotDisplayType") == display_type),
        None,
    )
    if existing:
        return existing["id"]

    created = api_request(
        token,
        "POST",
        "/appScreenshotSets",
        {
            "data": {
                "type": "appScreenshotSets",
                "attributes": {"screenshotDisplayType": display_type},
                "relationships": {
                    "appStoreVersionLocalization": {
                        "data": {"type": "appStoreVersionLocalizations", "id": vloc_id}
                    }
                },
            }
        },
    )
    return created["data"]["id"]


def upload_screenshot(token: str, set_id: str, file_path: str) -> None:
    with open(file_path, "rb") as f:
        data = f.read()
    file_size = len(data)
    file_name = os.path.basename(file_path)
    md5_hex = hashlib.md5(data).hexdigest()

    # 1. Reserve screenshot slot
    reservation = api_request(
        token,
        "POST",
        "/appScreenshots",
        {
            "data": {
                "type": "appScreenshots",
                "attributes": {"fileSize": file_size, "fileName": file_name},
                "relationships": {
                    "appScreenshotSet": {
                        "data": {"type": "appScreenshotSets", "id": set_id}
                    }
                },
            }
        },
    )
    shot_id = reservation["data"]["id"]
    upload_ops = reservation["data"]["attributes"].get("uploadOperations", [])

    # 2. Upload each chunk
    for op in upload_ops:
        offset = op["offset"]
        length = op["length"]
        chunk = data[offset : offset + length]
        hdrs = {h["name"]: h["value"] for h in op.get("requestHeaders", [])}
        upload_bytes(op["url"], hdrs, chunk)

    # 3. Commit upload with MD5 checksum
    api_request(
        token,
        "PATCH",
        f"/appScreenshots/{shot_id}",
        {
            "data": {
                "type": "appScreenshots",
                "id": shot_id,
                "attributes": {
                    "uploaded": True,
                    "sourceFileChecksum": md5_hex,
                },
            }
        },
    )
    print(f"Uploaded {file_name} ({file_size} bytes) -> {shot_id}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload screenshots to App Store Connect.")
    parser.add_argument("--bundle-id", required=True)
    parser.add_argument("--key-id", default=os.environ.get("APP_STORE_CONNECT_API_KEY_ID"))
    parser.add_argument("--issuer-id", default=os.environ.get("APP_STORE_CONNECT_ISSUER_ID"))
    parser.add_argument("--key-path", required=False)
    parser.add_argument("--locale", default="en-US")
    parser.add_argument(
        "--display-type",
        required=True,
        help="Apple screenshotDisplayType (e.g. APP_IPHONE_67, APP_IPAD_PRO_3GEN_129)",
    )
    parser.add_argument("--dir", required=True, help="Directory of PNG/JPG screenshots")
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Delete existing screenshots in this display type set before uploading",
    )
    args = parser.parse_args()

    if not args.key_id or not args.issuer_id:
        print("Error: --key-id and --issuer-id are required.", file=sys.stderr)
        return 2

    key_path = args.key_path or os.path.expanduser(
        f"~/.appstoreconnect/private_keys/AuthKey_{args.key_id}.p8"
    )
    files = sorted(
        p
        for ext in ("*.png", "*.jpg", "*.jpeg")
        for p in glob.glob(os.path.join(args.dir, ext))
    )
    if not files:
        print(f"Error: No image files found in {args.dir}", file=sys.stderr)
        return 2

    token = make_jwt(args.key_id, args.issuer_id, key_path)

    q = urllib.parse.urlencode({"filter[bundleId]": args.bundle_id})
    apps = api_request(token, "GET", f"/apps?{q}").get("data", [])
    if not apps:
        print(f"Error: App not found for bundleId '{args.bundle_id}'.", file=sys.stderr)
        return 1
    app_id = apps[0]["id"]

    versions = api_request(
        token,
        "GET",
        f"/apps/{app_id}/appStoreVersions?filter[platform]=IOS&filter[appStoreState]=PREPARE_FOR_SUBMISSION",
    ).get("data", [])
    if not versions:
        versions = api_request(token, "GET", f"/apps/{app_id}/appStoreVersions?filter[platform]=IOS").get("data", [])
    if not versions:
        print("Error: No editable iOS App Store Version found.", file=sys.stderr)
        return 1
    ver_id = versions[0]["id"]

    vlocs = api_request(
        token, "GET", f"/appStoreVersions/{ver_id}/appStoreVersionLocalizations"
    ).get("data", [])
    vloc = next((l for l in vlocs if l["attributes"].get("locale") == args.locale), None)
    if not vloc:
        print(f"Error: Localization '{args.locale}' not found.", file=sys.stderr)
        return 1

    set_id = get_or_create_screenshot_set(token, vloc["id"], args.display_type)
    print(f"Using screenshotSet {set_id} ({args.display_type})")

    if args.replace:
        existing = api_request(
            token, "GET", f"/appScreenshotSets/{set_id}/appScreenshots"
        ).get("data", [])
        for shot in existing:
            api_request(token, "DELETE", f"/appScreenshots/{shot['id']}")
            print(f"Deleted previous screenshot {shot['id']}")

    for path in files:
        upload_screenshot(token, set_id, path)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
