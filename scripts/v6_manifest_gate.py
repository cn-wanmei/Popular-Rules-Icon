#!/usr/bin/env python3
"""Validate an immutable V6 Icon manifest against the Icon-authorized service set."""
from __future__ import annotations
import argparse, json, re
from pathlib import Path
from typing import Any
HASH_RE = re.compile(r"^[0-9a-f]{64}$")
STYLES = ("source_original", "glassmorphism", "soft_3d", "neo_skeuomorphism", "minimalist", "duotone_line", "mbe", "y2k")

def icon_ids(snapshot: dict[str, Any]) -> set[str]:
    raw = snapshot.get("icon_service_ids")
    if isinstance(raw, list):
        return {str(value) for value in raw}
    if isinstance(raw, dict):
        return {str(value) for value in raw}
    return set((snapshot.get("services") or {}).keys())

def audit(manifest: dict[str, Any], snapshot: dict[str, Any], release_id: str) -> dict[str, Any]:
    services = snapshot.get("services") or {}
    allowed = icon_ids(snapshot)
    problems: list[str] = []
    if not isinstance(services, dict) or not services:
        problems.append("snapshot has no canonical service identity map")
        services = {}
    invalid = sorted(allowed - set(services))
    if invalid:
        problems.append(f"Icon-authorized IDs are not canonical services: {invalid[:20]}")
    for sid in allowed:
        item = services.get(sid)
        if isinstance(item, dict) and item.get("icon_registry_required") is False:
            problems.append(f"{sid}: Icon authorization conflicts with identity contract")
    if manifest.get("release_id") != release_id:
        problems.append(f"release_id mismatch: expected {release_id!r}, got {manifest.get('release_id')!r}")
    entries = manifest.get("entries") or []
    ids = []
    for entry in entries:
        if not isinstance(entry, dict):
            problems.append("manifest contains a non-object entry")
            continue
        ids.append(str(entry.get("service_id") or ""))
    if len(ids) != len(set(ids)):
        problems.append("duplicate service_id in manifest")
    manifest_ids = set(ids)
    missing, orphan = sorted(allowed - manifest_ids), sorted(manifest_ids - allowed)
    bad_paths = bad_variants = 0
    expected_variants = {f"{style}:{size}:png" for style in STYLES for size in (128, 256)}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        variants = entry.get("variants") or {}
        if set(variants) != expected_variants:
            bad_variants += 1
            continue
        for meta in variants.values():
            if not isinstance(meta, dict):
                bad_variants += 1
                continue
            path, digest = meta.get("path", ""), meta.get("variant_hash", "")
            if not isinstance(path, str) or not path.startswith("/v/") or not path.endswith(".png"):
                bad_paths += 1
            if not isinstance(digest, str) or not HASH_RE.fullmatch(digest):
                bad_variants += 1
    return {
        "schema": "icon_v6_manifest_gate_report_v2",
        "release_id": manifest.get("release_id"), "entries": len(entries),
        "canonical_collection_services": len(services),
        "icon_registry_required_services": len(allowed),
        "canonical_present_in_release": len(set(services) & manifest_ids),
        "icon_services_present": len(allowed & manifest_ids),
        "missing_icon_services": len(missing), "orphan_entries": len(orphan),
        "bad_paths": bad_paths, "bad_variant_records": bad_variants,
        "missing_service_ids": missing, "orphan_service_ids": orphan,
        "contract_errors": problems,
        "status": "pass" if not (problems or missing or orphan or bad_paths or bad_variants) else "drift",
    }

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, default=Path("config/collection_identity_snapshot.json"))
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    report = audit(manifest, snapshot, args.release_id)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if args.strict and report["status"] != "pass" else 0

if __name__ == "__main__":
    raise SystemExit(main())
