#!/usr/bin/env python3
"""Pre-flight check an iOS App Store version and optionally submit it for App Review.

Defaults to --dry-run so developers can verify every required field before submitting.
Pass --submit to actually submit the version for App Review.
"""

from __future__ import annotations

import argparse
import os
import sys
import urllib.parse

from asc_update_metadata import (
    api_request,
    make_jwt,
    set_app_categories,
    set_content_rights,
    set_free_pricing,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Pre-flight check and submit iOS app for App Review.")
    parser.add_argument("--bundle-id", required=True)
    parser.add_argument("--key-id", default=os.environ.get("APP_STORE_CONNECT_API_KEY_ID"))
    parser.add_argument("--issuer-id", default=os.environ.get("APP_STORE_CONNECT_ISSUER_ID"))
    parser.add_argument("--key-path", required=False)
    parser.add_argument("--locale", default="en-US")
    parser.add_argument("--status", action="store_true", help="Show live iOS version state and recent App Review submissions")
    parser.add_argument("--primary-category", required=False, help="Set primary App Store category ID before pre-flight (e.g. REFERENCE)")
    parser.add_argument("--secondary-category", required=False, help="Set secondary App Store category ID before pre-flight (e.g. BOOKS)")
    parser.add_argument(
        "--content-rights",
        choices=("DOES_NOT_USE_THIRD_PARTY_CONTENT", "USES_THIRD_PARTY_CONTENT"),
        required=False,
        help="Set contentRightsDeclaration before pre-flight",
    )
    parser.add_argument("--set-free-pricing", action="store_true", help="Set Free ($0.00) pricing across all territories before pre-flight")
    parser.add_argument("--submit", action="store_true", help="Actually submit for App Review (omit for dry-run pre-flight)")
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
    app_attrs = apps[0]["attributes"]
    app_name = app_attrs.get("name")

    if args.status:
        print(f"=== App Store Status: {app_name} ({app_id}) ===")
        vers = api_request(token, "GET", f"/apps/{app_id}/appStoreVersions?filter[platform]=IOS").get("data", [])
        for v in vers[:5]:
            va = v["attributes"]
            print(f"  Version {va.get('versionString')}: {va.get('appStoreState')} (created {va.get('createdDate')})")
        subs = api_request(token, "GET", f"/apps/{app_id}/reviewSubmissions").get("data", [])
        for s in subs[:5]:
            sa = s["attributes"]
            print(f"  Submission {s['id']}: {sa.get('state')} (submitted {sa.get('submittedDate')})")
        return 0

    if args.primary_category or args.secondary_category:
        set_app_categories(token, app_id, args.primary_category, args.secondary_category)
    if args.content_rights:
        set_content_rights(token, app_id, args.content_rights)
        app_attrs["contentRightsDeclaration"] = args.content_rights
    if args.set_free_pricing:
        set_free_pricing(token, app_id)

    versions = api_request(
        token,
        "GET",
        f"/apps/{app_id}/appStoreVersions?filter[platform]=IOS&filter[appStoreState]=PREPARE_FOR_SUBMISSION",
    ).get("data", [])
    if not versions:
        print("Error: No editable (PREPARE_FOR_SUBMISSION) iOS App Store version found.", file=sys.stderr)
        return 1

    version = versions[0]
    ver_id = version["id"]
    ver_str = version["attributes"].get("versionString")
    copyright_str = version["attributes"].get("copyright")

    issues: list[str] = []
    passed: list[str] = []

    # 1. Build attached?
    build_resp = api_request(token, "GET", f"/appStoreVersions/{ver_id}/build").get("data")
    if build_resp:
        b_attrs = build_resp.get("attributes", {})
        if b_attrs.get("processingState") == "VALID":
            passed.append(f"Build attached: {b_attrs.get('version')} (VALID)")
        else:
            issues.append(f"Attached build {b_attrs.get('version')} is {b_attrs.get('processingState')} (must be VALID)")
    else:
        issues.append("No build attached to App Store version (run asc_builds.py --attach-to-version)")

    # 2. Copyright
    if copyright_str:
        passed.append(f"Copyright: {copyright_str}")
    else:
        issues.append("Missing copyright string on App Store version")

    # 3. Version Localization (description, keywords, supportUrl, screenshots)
    vlocs = api_request(token, "GET", f"/appStoreVersions/{ver_id}/appStoreVersionLocalizations").get("data", [])
    vloc = next((l for l in vlocs if l["attributes"].get("locale") == args.locale), vlocs[0] if vlocs else None)
    if not vloc:
        issues.append(f"Missing App Store version localization for {args.locale}")
    else:
        va = vloc["attributes"]
        for field, label in (("description", "Description"), ("keywords", "Keywords"), ("supportUrl", "Support URL")):
            if va.get(field):
                passed.append(f"{label} ({args.locale}) present")
            else:
                issues.append(f"Missing {label} ({args.locale})")

        sets = api_request(token, "GET", f"/appStoreVersionLocalizations/{vloc['id']}/appScreenshotSets").get("data", [])
        total_shots = 0
        for s in sets:
            shots = api_request(token, "GET", f"/appScreenshotSets/{s['id']}/appScreenshots").get("data", [])
            total_shots += len(shots)
            passed.append(f"Screenshot set {s['attributes'].get('screenshotDisplayType')}: {len(shots)} image(s)")
        if total_shots == 0:
            issues.append("No screenshots uploaded (run asc_upload_screenshots.py)")

    # 4. App Info Localization (privacyPolicyUrl) + Primary Category + Content Rights
    infos = api_request(token, "GET", f"/apps/{app_id}/appInfos?include=primaryCategory").get("data", [])
    if infos:
        info = next(
            (i for i in infos if i["attributes"].get("appStoreState") == "PREPARE_FOR_SUBMISSION"),
            infos[0],
        )
        ilocs = api_request(token, "GET", f"/appInfos/{info['id']}/appInfoLocalizations").get("data", [])
        iloc = next((l for l in ilocs if l["attributes"].get("locale") == args.locale), ilocs[0] if ilocs else None)
        if iloc and iloc["attributes"].get("privacyPolicyUrl"):
            passed.append("Privacy Policy URL present")
        else:
            issues.append("Missing Privacy Policy URL in App Info")
        primary_cat = (info.get("relationships", {}).get("primaryCategory", {}).get("data") or {}).get("id")
        if primary_cat:
            passed.append(f"Primary Category: {primary_cat}")
        else:
            issues.append("Missing primaryCategory on App Info (pass --primary-category <ID>)")

    if app_attrs.get("contentRightsDeclaration"):
        passed.append(f"Content Rights: {app_attrs.get('contentRightsDeclaration')}")
    else:
        issues.append("Missing contentRightsDeclaration (pass --content-rights DOES_NOT_USE_THIRD_PARTY_CONTENT)")

    print(f"=== App Store Review Pre-Flight: {app_name} v{ver_str} ===")
    for item in passed:
        print(f"  [PASS] {item}")
    for item in issues:
        print(f"  [FAIL] {item}")

    if issues:
        print(f"\nFound {len(issues)} blocker(s). Fix them before submitting for review.")
        return 1

    if not args.submit:
        print("\nPre-flight PASSED! Re-run with --submit to send this version to App Review.")
        return 0

    # Submit via modern Review Submissions API (reuse an existing READY_FOR_REVIEW draft if present)
    existing_subs = api_request(
        token,
        "GET",
        f"/apps/{app_id}/reviewSubmissions?filter[platform]=IOS&filter[state]=READY_FOR_REVIEW",
    ).get("data", [])
    if existing_subs:
        sub_id = existing_subs[0]["id"]
    else:
        sub = api_request(
            token,
            "POST",
            "/reviewSubmissions",
            {
                "data": {
                    "type": "reviewSubmissions",
                    "attributes": {"platform": "IOS"},
                    "relationships": {"app": {"data": {"type": "apps", "id": app_id}}},
                }
            },
        )
        sub_id = sub["data"]["id"]
    existing_items = api_request(token, "GET", f"/reviewSubmissions/{sub_id}/items").get("data", [])
    already_linked = any(
        (it.get("relationships", {}).get("appStoreVersion", {}).get("data") or {}).get("id") == ver_id
        for it in existing_items
    )
    if not already_linked:
        api_request(
            token,
            "POST",
            "/reviewSubmissionItems",
            {
                "data": {
                    "type": "reviewSubmissionItems",
                    "relationships": {
                        "reviewSubmission": {"data": {"type": "reviewSubmissions", "id": sub_id}},
                        "appStoreVersion": {"data": {"type": "appStoreVersions", "id": ver_id}},
                    },
                }
            },
        )
    api_request(
        token,
        "PATCH",
        f"/reviewSubmissions/{sub_id}",
        {"data": {"type": "reviewSubmissions", "id": sub_id, "attributes": {"submitted": True}}},
    )
    print(f"\nSUBMITTED for App Review! reviewSubmissionId={sub_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
