#!/usr/bin/env python3
"""Validate the Collection canonical identity contract against the Icon Registry."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

SHA_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
LEGACY_EVIDENCE = {"legacy_published_service_index", "existing_icon_registry"}
CANDIDATE_EVIDENCE = {
    "config/service_primary.yaml",
    "config/service_primary_extra.yaml",
    "config/service_model/services.yaml",
    "config/p0_service_identity.yaml",
}


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_snapshot_contract(snapshot: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    source = snapshot.get("source") if isinstance(snapshot.get("source"), dict) else {}
    if source.get("path") != "config/service_identity/canonical_services.json":
        errors.append("snapshot source must be the canonical Collection identity contract")
    if not COMMIT_RE.fullmatch(str(source.get("ref") or "")):
        errors.append("snapshot source.ref must be an immutable Collection commit SHA")
    if not SHA_RE.fullmatch(str(source.get("file_sha256") or "")):
        errors.append("snapshot source.file_sha256 must be a SHA-256 digest")

    canonical = snapshot.get("canonical_services")
    icon_services = snapshot.get("services")
    aliases = snapshot.get("aliases")
    aggregates = snapshot.get("aggregates")
    review = snapshot.get("review_required")
    views = snapshot.get("build_report_service_views")
    for name, value in (
        ("canonical_services", canonical),
        ("services", icon_services),
        ("aliases", aliases),
        ("aggregates", aggregates),
        ("review_required", review),
        ("build_report_service_views", views),
    ):
        if not isinstance(value, dict):
            errors.append(f"snapshot {name} must be an object")
    if errors and any(
        not isinstance(value, dict)
        for value in (canonical, icon_services, aliases, aggregates, review, views)
    ):
        return errors

    canonical = canonical or {}
    icon_services = icon_services or {}
    aliases = aliases or {}
    aggregates = aggregates or {}
    review = review or {}
    views = views or {}

    overlap = (
        (set(canonical) & set(aliases))
        | (set(canonical) & set(aggregates))
        | (set(canonical) & set(review))
        | (set(aliases) & set(aggregates))
        | (set(aliases) & set(review))
        | (set(aggregates) & set(review))
    )
    if overlap:
        errors.append(f"identity classification buckets overlap: {sorted(overlap)[:10]}")
    classified = set(canonical) | set(aliases) | set(aggregates) | set(review)
    if classified != set(views):
        errors.append(
            "identity classification does not partition Build Report views: "
            f"missing={sorted(set(views) - classified)[:10]}, "
            f"extra={sorted(classified - set(views))[:10]}"
        )

    expected_icon: dict[str, Any] = {}
    for service_id, item in canonical.items():
        if not isinstance(item, dict):
            errors.append(f"{service_id}: canonical identity record must be an object")
            continue
        if item.get("identity_class") != "service" or item.get("canonical") is not True:
            errors.append(f"{service_id}: invalid canonical service classification")
        if not item.get("display_name") or not item.get("provider"):
            errors.append(f"{service_id}: canonical service must have display_name and provider")
        status = item.get("identity_status")
        icon_required = item.get("icon_registry_required")
        if status == "established_legacy" and icon_required is not True:
            errors.append(f"{service_id}: established legacy identity must remain Icon-required")
        elif status == "declared_candidate" and icon_required is not False:
            errors.append(f"{service_id}: declared candidate must remain Icon-deferred")
        elif status not in {"established_legacy", "declared_candidate"}:
            errors.append(f"{service_id}: unsupported identity_status {status!r}")
        rule_projection = item.get("rule_projection")
        if not isinstance(rule_projection, dict):
            errors.append(f"{service_id}: rule_projection must be an object")
            rule_projection = {}
        if rule_projection.get("current_index_state") not in {
            "indexed_service",
            "not_in_current_index",
        }:
            errors.append(f"{service_id}: invalid current rule-index projection state")
        if rule_projection.get("independent_rule_entry") is not (
            rule_projection.get("current_index_state") == "indexed_service"
        ):
            errors.append(f"{service_id}: rule projection boolean disagrees with index state")

        evidence = item.get("evidence")
        evidence_set = set(evidence) if isinstance(evidence, list) else set()
        if not evidence_set:
            errors.append(f"{service_id}: canonical identity requires explicit evidence")
        if status == "established_legacy" and not LEGACY_EVIDENCE.issubset(evidence_set):
            errors.append(
                f"{service_id}: established legacy identity lacks legacy publication/Registry evidence"
            )
        if status == "declared_candidate" and not (CANDIDATE_EVIDENCE & evidence_set):
            errors.append(
                f"{service_id}: declared candidate lacks explicit identity evidence"
            )
        if icon_required is True:
            expected_icon[service_id] = item

    if set(expected_icon) != set(icon_services):
        errors.append(
            "Icon authorization projection mismatch: "
            f"missing={sorted(set(expected_icon) - set(icon_services))[:10]}, "
            f"unexpected={sorted(set(icon_services) - set(expected_icon))[:10]}"
        )
    for service_id in sorted(set(expected_icon) & set(icon_services)):
        if expected_icon[service_id] != icon_services[service_id]:
            errors.append(f"{service_id}: Icon service projection differs from canonical record")

    for bucket_name, bucket in (
        ("aliases", aliases),
        ("aggregates", aggregates),
        ("review_required", review),
    ):
        for item_id, item in bucket.items():
            if not isinstance(item, dict):
                errors.append(f"{item_id}: {bucket_name} record must be an object")
                continue
            if item.get("icon_registry_required") is not False:
                errors.append(f"{item_id}: {bucket_name} identities cannot require an Icon Registry record")
            if item.get("canonical") is not False:
                errors.append(f"{item_id}: {bucket_name} identities cannot be canonical services")

    counts = (snapshot.get("identity_contract") or {}).get("counts") or {}
    actual = {
        "build_report_service_views": len(views),
        "canonical_services": len(canonical),
        "icon_registry_required_services": len(expected_icon),
        "new_alias_ids": len(aliases),
        "new_aggregate_ids": len(aggregates),
        "new_review_required_ids": len(review),
    }
    for key, value in actual.items():
        if counts.get(key) != value:
            errors.append(
                f"identity contract count mismatch for {key}: "
                f"contract={counts.get(key)!r}, snapshot={value}"
            )

    if snapshot.get("canonical_service_count") != len(canonical):
        errors.append("canonical_service_count does not match canonical_services")
    if snapshot.get("icon_registry_service_count") != len(expected_icon):
        errors.append("icon_registry_service_count does not match Icon authorization")
    if snapshot.get("service_count") != len(icon_services):
        errors.append("service_count does not match the Icon services projection")

    baseline = snapshot.get("published_identity_baseline")
    if not isinstance(baseline, dict):
        errors.append("snapshot is missing published_identity_baseline")
    else:
        if baseline.get("path") != "rule/_index.yaml":
            errors.append("published identity baseline must pin rule/_index.yaml")
        if not COMMIT_RE.fullmatch(str(baseline.get("ref") or "")):
            errors.append("published identity baseline ref must be an immutable commit SHA")
        baseline_sha = str(baseline.get("file_sha256") or baseline.get("file_sha") or "")
        if not SHA_RE.fullmatch(baseline_sha):
            errors.append("published identity baseline must include a SHA-256 digest")

    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", type=Path, default=Path("config/collection_identity_snapshot.json"))
    ap.add_argument("--registry", type=Path, default=Path("registry/services"))
    ap.add_argument("--write-report", type=Path, default=None)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    snap = load_json(args.snapshot)
    if snap.get("schema") != "collection_icon_identity_snapshot_v1":
        raise SystemExit("unexpected snapshot schema")

    contract_errors = validate_snapshot_contract(snap)
    icon_authorized = snap.get("services") if isinstance(snap.get("services"), dict) else {}

    report = {
        "schema": "icon_identity_boundary_report_v2",
        "snapshot": snap.get("source"),
        "canonical_service_count": len(snap.get("canonical_services") or {}),
        "icon_registry_authorized_service_count": len(icon_authorized),
        "registry_file_count": 0,
        "registry_service_count": 0,
        "missing_registry_records": [],
        "orphan_registry_records": [],
        "display_name_mismatches": [],
        "provider_mismatches": [],
        "file_id_mismatches": [],
        "invalid_registry_json": [],
        "duplicate_service_ids": [],
        "contract_errors": contract_errors,
    }

    seen: set[str] = set()
    for path in sorted(args.registry.glob("*.json")):
        report["registry_file_count"] += 1
        try:
            item = load_json(path)
        except Exception as exc:
            report["invalid_registry_json"].append({"file": str(path), "error": str(exc)})
            continue

        service_id = item.get("service_id")
        report["registry_service_count"] += 1
        if service_id in seen:
            report["duplicate_service_ids"].append(service_id)
        seen.add(service_id)

        if service_id != path.stem:
            report["file_id_mismatches"].append(
                {"file": str(path), "file_id": path.stem, "service_id": service_id}
            )

        if service_id not in icon_authorized:
            report["orphan_registry_records"].append(
                {
                    "service_id": service_id,
                    "name": item.get("name"),
                    "provider": item.get("provider"),
                }
            )
            continue

        expected = icon_authorized[service_id]
        if item.get("name") != expected.get("display_name"):
            report["display_name_mismatches"].append(
                {
                    "service_id": service_id,
                    "icon_name": item.get("name"),
                    "canonical_name": expected.get("display_name"),
                }
            )
        if item.get("provider") != expected.get("provider"):
            report["provider_mismatches"].append(
                {
                    "service_id": service_id,
                    "icon_provider": item.get("provider"),
                    "canonical_provider": expected.get("provider"),
                }
            )

    report["missing_registry_records"] = sorted(set(icon_authorized) - seen)
    counts = {
        key: len(report[key])
        for key in (
            "missing_registry_records",
            "orphan_registry_records",
            "display_name_mismatches",
            "provider_mismatches",
            "file_id_mismatches",
            "invalid_registry_json",
            "duplicate_service_ids",
            "contract_errors",
        )
    }
    report["counts"] = counts
    report["status"] = "pass" if not any(counts.values()) else "drift"

    encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    print(encoded, end="")
    if args.write_report:
        args.write_report.parent.mkdir(parents=True, exist_ok=True)
        args.write_report.write_text(encoded, encoding="utf-8")

    return 1 if args.strict and report["status"] != "pass" else 0


if __name__ == "__main__":
    raise SystemExit(main())
