#!/usr/bin/env python3
"""Pre-flight check an iOS App Store version and optionally submit it for App Review.

Defaults to --dry-run so developers can verify every required field before submitting.
Pass --submit to actually submit the version for App Review.
"""

import argparse
import os
import sys
import urllib.parse

from asc_update_metadata import api_request, make_jwt


def main() -> int:
    parser = argparse.ArgumentParser(description="Pre-flight check and submit iOS app for App Review.")
    parser.add_argument("--bundle-id", required=True)
    parser.add_argument("--key-id", default=os.environ.get("APP_STORE_CONNECT_API_KEY_ID"))
    parser.add_argument("--issuer-id", default=os.environ.get("APP_STORE_CONNECT_ISSUER_ID"))
    parser.add_argument("--key-path", required=False)
    parser.add_argument("--locale", default="en-US")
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
    app_name = apps[0]["attributes"].get("name")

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

    # 4. App Info Localization (privacyPolicyUrl, subtitle)
    infos = api_request(token, "GET", f"/apps/{app_id}/appInfos").get("data", [])
    if infos:
        ilocs = api_request(token, "GET", f"/appInfos/{infos[0]['id']}/appInfoLocalizations").get("data", [])
        iloc = next((l for l in ilocs if l["attributes"].get("locale") == args.locale), ilocs[0] if ilocs else None)
        if iloc and iloc["attributes"].get("privacyPolicyUrl"):
            passed.append("Privacy Policy URL present")
        else:
            issues.append("Missing Privacy Policy URL in App Info")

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

    # Submit via modern Review Submissions API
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
