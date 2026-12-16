#!/usr/bin/env python3
"""Update iOS App Store Connect metadata (Subtitle, Description, Keywords, Promotional Text, What's New) via REST API.

Uses only Python stdlib + macOS/Linux `openssl` CLI (no pip dependencies required).
Never prints or logs private key contents.
"""

import argparse
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


API_BASE = "https://api.appstoreconnect.apple.com/v1"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def der_to_raw_rs(der: bytes, size: int = 32) -> bytes:
    """Convert ASN.1 DER ECDSA signature to raw 64-byte R||S for ES256 JWT."""
    if der[0] != 0x30:
        raise ValueError("Invalid DER signature")
    idx = 2
    if der[1] & 0x80:
        idx += der[1] & 0x7F
    if der[idx] != 0x02:
        raise ValueError("Invalid DER integer for R")
    r_len = der[idx + 1]
    r_start = idx + 2
    r = der[r_start : r_start + r_len].lstrip(b"\x00").rjust(size, b"\x00")
    idx = r_start + r_len
    if der[idx] != 0x02:
        raise ValueError("Invalid DER integer for S")
    s_len = der[idx + 1]
    s_start = idx + 2
    s = der[s_start : s_start + s_len].lstrip(b"\x00").rjust(size, b"\x00")
    return r + s


def make_jwt(key_id: str, issuer_id: str, key_path: str) -> str:
    now = int(time.time())
    header = {"alg": "ES256", "kid": key_id, "typ": "JWT"}
    payload = {
        "iss": issuer_id,
        "iat": now,
        "exp": now + 900,
        "aud": "appstoreconnect-v1",
    }
    signing_input = (
        f"{b64url(json.dumps(header, separators=(',', ':')).encode())}."
        f"{b64url(json.dumps(payload, separators=(',', ':')).encode())}"
    ).encode("ascii")

    proc = subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", key_path],
        input=signing_input,
        capture_output=True,
        check=True,
    )
    sig = der_to_raw_rs(proc.stdout, 32)
    return f"{signing_input.decode('ascii')}.{b64url(sig)}"


def api_request(token: str, method: str, path: str, body: dict | None = None) -> dict:
    url = f"{API_BASE}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {err.code} on {method} {path}: {detail}") from err


def main() -> int:
    parser = argparse.ArgumentParser(description="Update App Store Connect iOS metadata.")
    parser.add_argument("--bundle-id", required=True, help="App bundle identifier (e.g. com.flourishbible.app)")
    parser.add_argument("--key-id", default=os.environ.get("APP_STORE_CONNECT_API_KEY_ID"), required=False)
    parser.add_argument("--issuer-id", default=os.environ.get("APP_STORE_CONNECT_ISSUER_ID"), required=False)
    parser.add_argument("--key-path", required=False, help="Path to AuthKey_<ID>.p8")
    parser.add_argument("--locale", default="en-US", help="App Store locale (default: en-US)")
    parser.add_argument("--metadata-json", required=True, help="Path to JSON file with metadata fields")
    args = parser.parse_args()

    if not args.key_id or not args.issuer_id:
        print("Error: --key-id and --issuer-id (or env vars) are required.", file=sys.stderr)
        return 2

    key_path = args.key_path or os.path.expanduser(
        f"~/.appstoreconnect/private_keys/AuthKey_{args.key_id}.p8"
    )
    if not os.path.isfile(key_path):
        print(f"Error: API key file not found at {key_path}", file=sys.stderr)
        return 2

    with open(args.metadata_json, "r", encoding="utf-8") as f:
        meta = json.load(f)

    token = make_jwt(args.key_id, args.issuer_id, key_path)

    # 1. Resolve App ID by bundleId
    q = urllib.parse.urlencode({"filter[bundleId]": args.bundle_id})
    apps = api_request(token, "GET", f"/apps?{q}").get("data", [])
    if not apps:
        print(f"Error: No App Store Connect app found for bundleId '{args.bundle_id}'.", file=sys.stderr)
        return 1
    app_id = apps[0]["id"]
    print(f"Found App ID: {app_id} ({apps[0]['attributes'].get('name')})")

    # 2. Update App Info Localization (subtitle, name, privacyPolicyUrl)
    app_info_fields = {}
    for field in ("name", "subtitle", "privacyPolicyUrl"):
        if field in meta and meta[field] is not None:
            app_info_fields[field] = meta[field]

    if app_info_fields:
        app_infos = api_request(token, "GET", f"/apps/{app_id}/appInfos").get("data", [])
        # Pick the editable appInfo (PREPARE_FOR_SUBMISSION or first available)
        editable_info = next(
            (i for i in app_infos if i["attributes"].get("appStoreState") == "PREPARE_FOR_SUBMISSION"),
            app_infos[0] if app_infos else None,
        )
        if editable_info:
            info_id = editable_info["id"]
            locs = api_request(token, "GET", f"/appInfos/{info_id}/appInfoLocalizations").get("data", [])
            loc = next((l for l in locs if l["attributes"].get("locale") == args.locale), None)
            if loc:
                api_request(
                    token,
                    "PATCH",
                    f"/appInfoLocalizations/{loc['id']}",
                    {"data": {"type": "appInfoLocalizations", "id": loc["id"], "attributes": app_info_fields}},
                )
                print(f"Updated appInfoLocalization ({args.locale}): {', '.join(app_info_fields.keys())}")
            else:
                api_request(
                    token,
                    "POST",
                    "/appInfoLocalizations",
                    {
                        "data": {
                            "type": "appInfoLocalizations",
                            "attributes": {"locale": args.locale, **app_info_fields},
                            "relationships": {"appInfo": {"data": {"type": "appInfos", "id": info_id}}},
                        }
                    },
                )
                print(f"Created appInfoLocalization ({args.locale}): {', '.join(app_info_fields.keys())}")

    # 3. Update App Store Version Localization (description, keywords, promotionalText, whatsNew, supportUrl, marketingUrl)
    version_fields = {}
    for field in ("description", "keywords", "promotionalText", "whatsNew", "supportUrl", "marketingUrl"):
        if field in meta and meta[field] is not None:
            version_fields[field] = meta[field]

    if version_fields:
        versions = api_request(
            token,
            "GET",
            f"/apps/{app_id}/appStoreVersions?filter[platform]=IOS&filter[appStoreState]=PREPARE_FOR_SUBMISSION",
        ).get("data", [])
        if not versions:
            versions = api_request(token, "GET", f"/apps/{app_id}/appStoreVersions?filter[platform]=IOS").get("data", [])
        if not versions:
            print("Warning: No iOS App Store Version found to update version localization.", file=sys.stderr)
        else:
            ver_id = versions[0]["id"]
            ver_str = versions[0]["attributes"].get("versionString")
            vlocs = api_request(token, "GET", f"/appStoreVersions/{ver_id}/appStoreVersionLocalizations").get("data", [])
            vloc = next((l for l in vlocs if l["attributes"].get("locale") == args.locale), None)
            if vloc:
                try:
                    api_request(
                        token,
                        "PATCH",
                        f"/appStoreVersionLocalizations/{vloc['id']}",
                        {
                            "data": {
                                "type": "appStoreVersionLocalizations",
                                "id": vloc["id"],
                                "attributes": version_fields,
                            }
                        },
                    )
                    print(f"Updated appStoreVersionLocalization v{ver_str} ({args.locale}): {', '.join(version_fields.keys())}")
                except RuntimeError as err:
                    if "whatsNew" in str(err) and "whatsNew" in version_fields:
                        trimmed = {k: v for k, v in version_fields.items() if k != "whatsNew"}
                        api_request(
                            token,
                            "PATCH",
                            f"/appStoreVersionLocalizations/{vloc['id']}",
                            {
                                "data": {
                                    "type": "appStoreVersionLocalizations",
                                    "id": vloc["id"],
                                    "attributes": trimmed,
                                }
                            },
                        )
                        print(f"Updated appStoreVersionLocalization v{ver_str} ({args.locale}): {', '.join(trimmed.keys())} (skipped whatsNew on initial release)")
                    else:
                        raise
            else:
                api_request(
                    token,
                    "POST",
                    "/appStoreVersionLocalizations",
                    {
                        "data": {
                            "type": "appStoreVersionLocalizations",
                            "attributes": {"locale": args.locale, **version_fields},
                            "relationships": {
                                "appStoreVersion": {"data": {"type": "appStoreVersions", "id": ver_id}}
                            },
                        }
                    },
                )
                print(f"Created appStoreVersionLocalization v{ver_str} ({args.locale}): {', '.join(version_fields.keys())}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
