#!/usr/bin/env python3
"""Sync Icon's pinned snapshot from Collection's canonical service identity contract.

Canonical identities are sourced from config/service_identity/canonical_services.json.
The rule index is retained only as a separately pinned projection; it is never used
to create, remove, or reclassify canonical services.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

API_COMMIT = (
    "https://api.github.com/repos/cn-wanmei/Popular-Rules-Collection/commits/main"
)
RAW_TMPL = (
    "https://raw.githubusercontent.com/cn-wanmei/Popular-Rules-Collection/"
    "{ref}/{path}"
)
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")


def http_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "icon-canonical-identity-sync",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def read_exact_file(ref: str, path: str) -> bytes:
    if not COMMIT_RE.fullmatch(ref):
        raise SystemExit(f"invalid immutable Collection ref: {ref!r}")
    url = RAW_TMPL.format(ref=ref, path=path)
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "icon-canonical-identity-sync"},
    )
    with urllib.request.urlopen(req, timeout=60) as response:
        return response.read()


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def git_blob_sha1(raw: bytes) -> str:
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def validate_contract(contract: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if contract.get("schema") != "collection_service_identity_contract_v1":
        errors.append("unexpected Collection identity contract schema")
    if contract.get("version") != 1:
        errors.append("unsupported Collection identity contract version")

    services = contract.get("services")
    aliases = contract.get("aliases")
    aggregates = contract.get("aggregates")
    review = contract.get("review_required")
    views = contract.get("build_report_service_views")
    if not all(isinstance(value, dict) for value in (services, aliases, aggregates, review, views)):
        return errors + ["identity contract classification maps must all be objects"]

    icon_services = {
        service_id: item
        for service_id, item in services.items()
        if isinstance(item, dict) and item.get("icon_registry_required") is True
    }
    classified = set(services) | set(aliases) | set(aggregates) | set(review)
    if len(classified) != len(services) + len(aliases) + len(aggregates) + len(review):
        errors.append("identity contract classification buckets overlap")
    if classified != set(views):
        errors.append("identity contract does not partition every Build Report service view")

    counts = contract.get("counts") or {}
    expected = {
        "build_report_service_views": len(views),
        "canonical_services": len(services),
        "icon_registry_required_services": len(icon_services),
        "new_alias_ids": len(aliases),
        "new_aggregate_ids": len(aggregates),
        "new_review_required_ids": len(review),
    }
    for key, actual in expected.items():
        if counts.get(key) != actual:
            errors.append(
                f"identity contract count mismatch for {key}: "
                f"contract={counts.get(key)!r}, actual={actual}"
            )

    for service_id, item in services.items():
        if not isinstance(item, dict):
            errors.append(f"{service_id}: canonical service record is not an object")
            continue
        if item.get("identity_class") != "service" or item.get("canonical") is not True:
            errors.append(f"{service_id}: invalid canonical service classification")
        if not item.get("display_name") or not item.get("provider"):
            errors.append(f"{service_id}: canonical service must have display_name and provider")
        if item.get("identity_status") == "declared_candidate" and item.get("icon_registry_required") is not False:
            errors.append(f"{service_id}: declared candidate must remain Icon-deferred")
        if item.get("identity_status") == "established_legacy" and item.get("icon_registry_required") is not True:
            errors.append(f"{service_id}: established legacy service must remain Icon-required")

    return errors


def pinned_source(
    source: dict[str, Any],
    *,
    expected_path: str,
    verify_blob: bool = True,
) -> dict[str, Any]:
    ref = str(source.get("ref") or "").strip().lower()
    path = str(source.get("path") or "").strip()
    if path != expected_path:
        raise SystemExit(f"unexpected Collection source path: expected {expected_path!r}, got {path!r}")
    raw = read_exact_file(ref, path)
    blob_sha = git_blob_sha1(raw)
    expected_blob = str(source.get("blob_sha1") or "").strip().lower()
    if verify_blob and expected_blob and blob_sha != expected_blob:
        raise SystemExit(
            f"pinned {path} Git blob SHA-1 mismatch at {ref}: "
            f"contract={expected_blob}, actual={blob_sha}"
        )
    return {
        "repository": str(source.get("repository") or "cn-wanmei/Popular-Rules-Collection"),
        "ref": ref,
        "path": path,
        "git_blob_sha1": blob_sha,
        "file_sha256": sha256(raw),
        "file_sha": sha256(raw),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--commit-sha",
        default=None,
        help="Exact Collection commit containing canonical_services.json; default resolves main HEAD",
    )
    ap.add_argument("--out", type=Path, default=Path("config/collection_identity_snapshot.json"))
    args = ap.parse_args()

    commit_sha = (args.commit_sha or "").strip().lower()
    if not commit_sha:
        meta = http_json(API_COMMIT)
        commit_sha = str(meta.get("sha") or "").strip().lower()
    if not COMMIT_RE.fullmatch(commit_sha):
        raise SystemExit(f"could not resolve immutable Collection SHA: {commit_sha!r}")

    contract_path = "config/service_identity/canonical_services.json"
    contract_raw = read_exact_file(commit_sha, contract_path)
    try:
        contract = json.loads(contract_raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SystemExit(f"could not parse canonical service identity contract: {exc}") from exc

    errors = validate_contract(contract)
    if errors:
        raise SystemExit("Collection identity contract is invalid:\n- " + "\n- ".join(errors))

    sources = contract.get("sources") or {}
    legacy_spec = sources.get("legacy_identity_baseline") or {}
    published_baseline = pinned_source(
        legacy_spec,
        expected_path="rule/_index.yaml",
    )
    # Pin the current rule-directory projection at the exact same immutable
    # Collection commit as the canonical contract. Do not use the contract's
    # original evidence-time projection pin after Collection main advances.
    projection_raw = read_exact_file(commit_sha, "rule/_index.yaml")
    projection_blob_sha1 = git_blob_sha1(projection_raw)
    projection_sha256 = sha256(projection_raw)
    current_projection = {
        "repository": "cn-wanmei/Popular-Rules-Collection",
        "ref": commit_sha,
        "path": "rule/_index.yaml",
        "git_blob_sha1": projection_blob_sha1,
        "file_sha256": projection_sha256,
        "file_sha": projection_sha256,
        "direct_service_count": (contract.get("counts") or {}).get("current_index_direct_services"),
        "legacy_services_not_in_current_index": (contract.get("counts") or {}).get("legacy_services_not_in_current_index"),
        "meaning": "current rule-directory projection only; not a service-retirement authority",
    }

    canonical_services = contract["services"]
    icon_services = {
        service_id: item
        for service_id, item in canonical_services.items()
        if item.get("icon_registry_required") is True
    }
    counts = contract.get("counts") or {}
    expected_canonical = counts.get("canonical_services")
    expected_icon = counts.get("icon_registry_required_services")
    if len(canonical_services) != expected_canonical or len(icon_services) != expected_icon:
        raise SystemExit(
            "service population disagrees with the pinned contract: "
            f"canonical={len(canonical_services)} (expected {expected_canonical}), "
            f"icon_registry_required={len(icon_services)} (expected {expected_icon})"
        )

    previous: dict[str, Any] = {}
    if args.out.is_file():
        try:
            previous = json.loads(args.out.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = {}

    contract_sha = sha256(contract_raw)
    payload = {
        "schema": "collection_icon_identity_snapshot_v1",
        "version": int(previous.get("version") or 1) + 1,
        "source": {
            "repository": "cn-wanmei/Popular-Rules-Collection",
            "ref": commit_sha,
            "path": contract_path,
            "git_blob_sha1": git_blob_sha1(contract_raw),
            "file_sha256": contract_sha,
            "file_sha": contract_sha,
            "selection": {
                "canonical_identity_contract": True,
                "include_identity_class": "service",
            },
        },
        "identity_contract": {
            "schema": contract.get("schema"),
            "version": contract.get("version"),
            "status": contract.get("status"),
            "authority": contract.get("authority"),
            "source_snapshot": contract.get("source_snapshot"),
            "counts": counts,
        },
        "canonical_service_count": len(canonical_services),
        "icon_registry_service_count": len(icon_services),
        "service_count": len(icon_services),
        "canonical_services": canonical_services,
        "services": icon_services,
        "aliases": contract["aliases"],
        "aggregates": contract["aggregates"],
        "review_required": contract["review_required"],
        "build_report_service_views": contract["build_report_service_views"],
        "published_identity_baseline": {
            **published_baseline,
            "service_count": counts.get("legacy_canonical_services"),
            "meaning": "immutable historical identity baseline for existing Icon production/rollback releases",
        },
        "current_rule_projection": {
            **current_projection,
            "direct_service_count": counts.get("current_index_direct_services"),
            "legacy_services_not_in_current_index": counts.get("legacy_services_not_in_current_index"),
            "meaning": "current rule-directory projection only; not a service-retirement authority",
        },
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": (
            "Canonical identity is sourced from the pinned Collection identity contract. "
            "The services map is the explicit Icon Registry authorization projection; "
            "canonical candidates remain represented in canonical_services but do not "
            "become Icon-required until approved. The current rule index is not identity authority."
        ),
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"wrote {args.out} canonical={len(canonical_services)} "
        f"icon_registry_required={len(icon_services)} "
        f"contract_ref={commit_sha} contract_sha256={contract_sha}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
