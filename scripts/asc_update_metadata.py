#!/usr/bin/env python3
"""Update iOS App Store Connect metadata (Subtitle, Description, Keywords, Promotional Text, What's New) via REST API.

Uses only Python stdlib + macOS/Linux `openssl` CLI (no pip dependencies required).
Never prints or logs private key contents.
"""

from __future__ import annotations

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
    parser.add_argument("--metadata-json", required=False, help="Path to single-locale JSON file with metadata fields")
    parser.add_argument("--locales-dir", required=False, help="Directory of <locale>.json files (e.g. en-US.json, es-MX.json) for multi-locale updates")
    parser.add_argument("--primary-category", required=False, help="Set App Store primary category ID (e.g. REFERENCE, PRODUCTIVITY, BOOKS)")
    parser.add_argument("--secondary-category", required=False, help="Set App Store secondary category ID (optional)")
    parser.add_argument(
        "--content-rights",
        choices=("DOES_NOT_USE_THIRD_PARTY_CONTENT", "USES_THIRD_PARTY_CONTENT"),
        required=False,
        help="Set contentRightsDeclaration on the app record",
    )
    parser.add_argument("--set-free-pricing", action="store_true", help="Configure Free ($0.00) pricing across all territories")
    args = parser.parse_args()

    has_app_level_updates = any([args.primary_category, args.secondary_category, args.content_rights, args.set_free_pricing])
    if not args.metadata_json and not args.locales_dir and not has_app_level_updates:
        print("Error: Provide --metadata-json, --locales-dir, or at least one app-level flag.", file=sys.stderr)
        return 2

    if not args.key_id or not args.issuer_id:
        print("Error: --key-id and --issuer-id (or env vars) are required.", file=sys.stderr)
        return 2

    key_path = args.key_path or os.path.expanduser(
        f"~/.appstoreconnect/private_keys/AuthKey_{args.key_id}.p8"
    )
    if not os.path.isfile(key_path):
        print(f"Error: API key file not found at {key_path}", file=sys.stderr)
        return 2

    locale_files: list[tuple[str, str]] = []
    if args.locales_dir:
        for fname in sorted(os.listdir(args.locales_dir)):
            if fname.endswith(".json"):
                locale_files.append((os.path.splitext(fname)[0], os.path.join(args.locales_dir, fname)))
        if not locale_files:
            print(f"Error: No <locale>.json files found in {args.locales_dir}", file=sys.stderr)
            return 2
    else:
        if args.metadata_json:
            locale_files.append((args.locale, args.metadata_json))

    token = make_jwt(args.key_id, args.issuer_id, key_path)

    # 1. Resolve App ID by bundleId
    q = urllib.parse.urlencode({"filter[bundleId]": args.bundle_id})
    apps = api_request(token, "GET", f"/apps?{q}").get("data", [])
    if not apps:
        print(f"Error: No App Store Connect app found for bundleId '{args.bundle_id}'.", file=sys.stderr)
        return 1
    app_id = apps[0]["id"]
    print(f"Found App ID: {app_id} ({apps[0]['attributes'].get('name')})")

    if args.primary_category or args.secondary_category:
        set_app_categories(token, app_id, args.primary_category, args.secondary_category)
    if args.content_rights:
        set_content_rights(token, app_id, args.content_rights)
    if args.set_free_pricing:
        set_free_pricing(token, app_id)

    for locale, meta_path in locale_files:
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        _apply_locale_metadata(token, app_id, locale, meta)

    return 0


def set_app_categories(token: str, app_id: str, primary: str | None, secondary: str | None = None) -> None:
    app_infos = api_request(token, "GET", f"/apps/{app_id}/appInfos").get("data", [])
    editable_info = next(
        (i for i in app_infos if i["attributes"].get("appStoreState") in ("PREPARE_FOR_SUBMISSION", "WAITING_FOR_REVIEW")),
        app_infos[0] if app_infos else None,
    )
    if not editable_info:
        raise RuntimeError("No AppInfo record found to set categories.")
    relationships: dict = {}
    if primary:
        relationships["primaryCategory"] = {"data": {"type": "appCategories", "id": primary.upper()}}
    if secondary:
        relationships["secondaryCategory"] = {"data": {"type": "appCategories", "id": secondary.upper()}}
    api_request(
        token,
        "PATCH",
        f"/appInfos/{editable_info['id']}",
        {"data": {"type": "appInfos", "id": editable_info["id"], "relationships": relationships}},
    )
    print(f"Updated app categories: primary={primary or 'unchanged'}, secondary={secondary or 'unchanged'}")


def set_content_rights(token: str, app_id: str, declaration: str) -> None:
    api_request(
        token,
        "PATCH",
        f"/apps/{app_id}",
        {"data": {"type": "apps", "id": app_id, "attributes": {"contentRightsDeclaration": declaration}}},
    )
    print(f"Updated contentRightsDeclaration={declaration}")


def set_free_pricing(token: str, app_id: str) -> None:
    pts = api_request(token, "GET", f"/apps/{app_id}/appPricePoints?filter[territory]=USA&limit=50").get("data", [])
    free_pt = next((p for p in pts if str(p.get("attributes", {}).get("customerPrice")) in ("0", "0.0", "0.00")), None)
    if not free_pt:
        raise RuntimeError("Could not locate Free ($0.00) price point for USA.")
    api_request(
        token,
        "POST",
        "/appPriceSchedules",
        {
            "data": {
                "type": "appPriceSchedules",
                "relationships": {
                    "app": {"data": {"type": "apps", "id": app_id}},
                    "baseTerritory": {"data": {"type": "territories", "id": "USA"}},
                    "manualPrices": {"data": [{"type": "appPrices", "id": "${price1}"}]},
                },
            },
            "included": [
                {
                    "type": "appPrices",
                    "id": "${price1}",
                    "attributes": {"startDate": None},
                    "relationships": {
                        "appPricePoint": {"data": {"type": "appPricePoints", "id": free_pt["id"]}},
                    },
                }
            ],
        },
    )
    print("Configured Free ($0.00) pricing across all territories.")


def _apply_locale_metadata(token: str, app_id: str, locale: str, meta: dict) -> None:
    # 2. Update App Info Localization (subtitle, name, privacyPolicyUrl)
    app_info_fields = {}
    for field in ("name", "subtitle", "privacyPolicyUrl"):
        if field in meta and meta[field] is not None:
            app_info_fields[field] = meta[field]

    if app_info_fields:
        app_infos = api_request(token, "GET", f"/apps/{app_id}/appInfos").get("data", [])
        editable_info = next(
            (i for i in app_infos if i["attributes"].get("appStoreState") in ("PREPARE_FOR_SUBMISSION", "WAITING_FOR_REVIEW")),
            app_infos[0] if app_infos else None,
        )
        if editable_info:
            info_id = editable_info["id"]
            locs = api_request(token, "GET", f"/appInfos/{info_id}/appInfoLocalizations").get("data", [])
            loc = next((l for l in locs if l["attributes"].get("locale") == locale), None)
            if loc:
                api_request(
                    token,
                    "PATCH",
                    f"/appInfoLocalizations/{loc['id']}",
                    {"data": {"type": "appInfoLocalizations", "id": loc["id"], "attributes": app_info_fields}},
                )
                print(f"Updated appInfoLocalization ({locale}): {', '.join(app_info_fields.keys())}")
            else:
                api_request(
                    token,
                    "POST",
                    "/appInfoLocalizations",
                    {
                        "data": {
                            "type": "appInfoLocalizations",
                            "attributes": {"locale": locale, **app_info_fields},
                            "relationships": {"appInfo": {"data": {"type": "appInfos", "id": info_id}}},
                        }
                    },
                )
                print(f"Created appInfoLocalization ({locale}): {', '.join(app_info_fields.keys())}")

    # 3. Update App Store Version Localization (description, keywords, promotionalText, whatsNew, supportUrl, marketingUrl)
    version_fields = {}
    for field in ("description", "keywords", "promotionalText", "whatsNew", "supportUrl", "marketingUrl"):
        if field in meta and meta[field] is not None:
            version_fields[field] = meta[field]

    if version_fields:
        versions = api_request(
            token,
            "GET",
            f"/apps/{app_id}/appStoreVersions?filter[platform]=IOS&filter[appStoreState]=PREPARE_FOR_SUBMISSION,WAITING_FOR_REVIEW",
        ).get("data", [])
        if not versions:
            versions = api_request(token, "GET", f"/apps/{app_id}/appStoreVersions?filter[platform]=IOS").get("data", [])
        if not versions:
            print("Warning: No iOS App Store Version found to update version localization.", file=sys.stderr)
        else:
            ver_id = versions[0]["id"]
            ver_str = versions[0]["attributes"].get("versionString")
            vlocs = api_request(token, "GET", f"/appStoreVersions/{ver_id}/appStoreVersionLocalizations").get("data", [])
            vloc = next((l for l in vlocs if l["attributes"].get("locale") == locale), None)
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
                    print(f"Updated appStoreVersionLocalization v{ver_str} ({locale}): {', '.join(version_fields.keys())}")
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
                        print(f"Updated appStoreVersionLocalization v{ver_str} ({locale}): {', '.join(trimmed.keys())} (skipped whatsNew on initial release)")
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
                            "attributes": {"locale": locale, **version_fields},
                            "relationships": {
                                "appStoreVersion": {"data": {"type": "appStoreVersions", "id": ver_id}}
                            },
                        }
                    },
                )
                print(f"Created appStoreVersionLocalization v{ver_str} ({locale}): {', '.join(version_fields.keys())}")


if __name__ == "__main__":
    raise SystemExit(main())
