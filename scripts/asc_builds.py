#!/usr/bin/env python3
"""Inspect TestFlight builds, poll processing, set 'What to Test' notes, and attach builds to an App Store version.

Uses only Python stdlib + `openssl` CLI (no pip dependencies).
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import urllib.parse

from asc_update_metadata import api_request, make_jwt


def resolve_app_id(token: str, bundle_id: str) -> str:
    q = urllib.parse.urlencode({"filter[bundleId]": bundle_id})
    apps = api_request(token, "GET", f"/apps?{q}").get("data", [])
    if not apps:
        raise RuntimeError(f"No App Store Connect app found for bundleId '{bundle_id}'.")
    return apps[0]["id"]


def list_builds(token: str, app_id: str, limit: int = 10) -> list[dict]:
    q = urllib.parse.urlencode({"filter[app]": app_id, "sort": "-uploadedDate", "limit": limit})
    return api_request(token, "GET", f"/builds?{q}").get("data", [])


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage TestFlight & App Store builds via App Store Connect API.")
    parser.add_argument("--bundle-id", required=True)
    parser.add_argument("--key-id", default=os.environ.get("APP_STORE_CONNECT_API_KEY_ID"))
    parser.add_argument("--issuer-id", default=os.environ.get("APP_STORE_CONNECT_ISSUER_ID"))
    parser.add_argument("--key-path", required=False)
    parser.add_argument("--wait", action="store_true", help="Poll until latest (or --build-number) build finishes PROCESSING")
    parser.add_argument("--build-number", required=False, help="Specific CFBundleVersion / build number to wait for and act on (e.g. 3)")
    parser.add_argument("--poll-seconds", type=int, default=20)
    parser.add_argument("--timeout-seconds", type=int, default=900)
    parser.add_argument("--whats-new-beta", help="Set TestFlight 'What to Test' notes on the latest build (en-US)")
    parser.add_argument("--locale", default="en-US")
    parser.add_argument("--beta-group", help="Add latest VALID build to this TestFlight beta group name")
    parser.add_argument("--attach-to-version", action="store_true", help="Attach latest VALID build to PREPARE_FOR_SUBMISSION iOS version")
    args = parser.parse_args()

    if not args.key_id or not args.issuer_id:
        print("Error: --key-id and --issuer-id (or env vars) are required.", file=sys.stderr)
        return 2

    key_path = args.key_path or os.path.expanduser(f"~/.appstoreconnect/private_keys/AuthKey_{args.key_id}.p8")
    token = make_jwt(args.key_id, args.issuer_id, key_path)
    app_id = resolve_app_id(token, args.bundle_id)

    deadline = time.time() + args.timeout_seconds
    latest = None
    while True:
        builds = list_builds(token, app_id, limit=10)
        if args.build_number:
            target = next((b for b in builds if str(b["attributes"].get("version")) == str(args.build_number)), None)
        else:
            target = builds[0] if builds else None

        if not target:
            if not args.wait:
                if args.build_number:
                    print(f"Build {args.build_number} not found yet in App Store Connect.")
                else:
                    print("No builds found yet in App Store Connect.")
                return 0
            if time.time() >= deadline:
                print(f"Timed out waiting for build {args.build_number or 'upload'} to appear.", file=sys.stderr)
                return 1
            print(f"Waiting for build {args.build_number or 'upload'} to appear in App Store Connect...")
            time.sleep(args.poll_seconds)
            continue

        latest = target
        attrs = latest["attributes"]
        state = attrs.get("processingState", "UNKNOWN")
        ver = attrs.get("version", "?")
        print(f"Build: id={latest['id']} buildNumber={ver} state={state} uploaded={attrs.get('uploadedDate')}")

        if not args.wait or state != "PROCESSING":
            break
        if time.time() >= deadline:
            print("Timed out waiting for build processing.", file=sys.stderr)
            return 1
        time.sleep(args.poll_seconds)

    if args.whats_new_beta:
        locs = api_request(token, "GET", f"/builds/{latest['id']}/betaBuildLocalizations").get("data", [])
        loc = next((l for l in locs if l["attributes"].get("locale") == args.locale), None)
        if loc:
            api_request(
                token,
                "PATCH",
                f"/betaBuildLocalizations/{loc['id']}",
                {"data": {"type": "betaBuildLocalizations", "id": loc["id"], "attributes": {"whatsNew": args.whats_new_beta}}},
            )
        else:
            api_request(
                token,
                "POST",
                "/betaBuildLocalizations",
                {
                    "data": {
                        "type": "betaBuildLocalizations",
                        "attributes": {"locale": args.locale, "whatsNew": args.whats_new_beta},
                        "relationships": {"build": {"data": {"type": "builds", "id": latest["id"]}}},
                    }
                },
            )
        print(f"Updated TestFlight 'What to Test' ({args.locale}) on build {latest['attributes'].get('version')}.")

    if args.beta_group:
        groups = api_request(token, "GET", f"/apps/{app_id}/betaGroups").get("data", [])
        group = next((g for g in groups if g["attributes"].get("name", "").lower() == args.beta_group.lower()), None)
        if not group:
            names = [g["attributes"].get("name") for g in groups]
            print(f"Error: Beta group '{args.beta_group}' not found. Available: {names}", file=sys.stderr)
            return 1
        api_request(
            token,
            "POST",
            f"/betaGroups/{group['id']}/relationships/builds",
            {"data": [{"type": "builds", "id": latest["id"]}]},
        )
        print(f"Added build {latest['attributes'].get('version')} to TestFlight group '{group['attributes']['name']}'.")

    if args.attach_to_version:
        if latest["attributes"].get("processingState") != "VALID":
            print(f"Error: Latest build is {latest['attributes'].get('processingState')}, not VALID.", file=sys.stderr)
            return 1
        versions = api_request(
            token,
            "GET",
            f"/apps/{app_id}/appStoreVersions?filter[platform]=IOS&filter[appStoreState]=PREPARE_FOR_SUBMISSION",
        ).get("data", [])
        if not versions:
            print("Error: No PREPARE_FOR_SUBMISSION iOS App Store version found.", file=sys.stderr)
            return 1
        ver_id = versions[0]["id"]
        ver_str = versions[0]["attributes"].get("versionString")
        api_request(
            token,
            "PATCH",
            f"/appStoreVersions/{ver_id}/relationships/build",
            {"data": {"type": "builds", "id": latest["id"]}},
        )
        print(f"Attached build {latest['attributes'].get('version')} to App Store version {ver_str}.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
