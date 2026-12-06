#!/usr/bin/env python3
"""Validate Icon Registry records against Collection's independent identity contract."""
from __future__ import annotations
import argparse, json
from pathlib import Path
from typing import Any

def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))

def icon_service_ids(snapshot: dict[str, Any]) -> set[str]:
    raw = snapshot.get("icon_service_ids")
    if isinstance(raw, list):
        return {str(item) for item in raw}
    if isinstance(raw, dict):
        return {str(item) for item in raw}
    return set((snapshot.get("services") or {}).keys())

def audit(snapshot: dict[str, Any], registry_path: Path) -> dict[str, Any]:
    canonical = snapshot.get("services") or {}
    expected = icon_service_ids(snapshot)
    problems: list[str] = []
    if not isinstance(canonical, dict) or not canonical:
        problems.append("snapshot has no canonical services")
        canonical = {}
    if not expected:
        problems.append("snapshot has no Icon-authorized service IDs")
    invalid = sorted(expected - set(canonical))
    if invalid:
        problems.append(f"Icon-authorized IDs are not canonical services: {invalid[:20]}")
    for sid in expected:
        item = canonical.get(sid)
        if isinstance(item, dict) and item.get("icon_registry_required") is False:
            problems.append(f"{sid}: Icon authorization conflicts with canonical contract")
    report = {
        "schema": "icon_identity_boundary_report_v2",
        "snapshot": snapshot.get("source"),
        "canonical_service_count": len(canonical),
        "icon_registry_required_service_count": len(expected),
        "build_report_service_view_count": snapshot.get("build_report_service_view_count"),
        "registry_file_count": 0, "registry_service_count": 0,
        "missing_registry_records": [], "orphan_registry_records": [],
        "premature_registry_records": [], "display_name_mismatches": [],
        "provider_mismatches": [], "file_id_mismatches": [],
        "invalid_registry_json": [], "duplicate_service_ids": [],
        "contract_errors": problems,
    }
    seen: set[str] = set()
    for path in sorted(registry_path.glob("*.json")):
        report["registry_file_count"] += 1
        try:
            item = load_json(path)
        except Exception as exc:
            report["invalid_registry_json"].append({"file": str(path), "error": str(exc)})
            continue
        sid = item.get("service_id")
        report["registry_service_count"] += 1
        if sid in seen:
            report["duplicate_service_ids"].append(sid)
        seen.add(sid)
        if sid != path.stem:
            report["file_id_mismatches"].append({"file": str(path), "file_id": path.stem, "service_id": sid})
        if sid not in canonical:
            report["orphan_registry_records"].append({"service_id": sid, "name": item.get("name"), "provider": item.get("provider")})
            continue
        if sid not in expected:
            report["premature_registry_records"].append({"service_id": sid, "name": item.get("name"), "provider": item.get("provider"), "identity_status": canonical[sid].get("identity_status")})
            continue
        target = canonical[sid]
        if item.get("name") != target.get("display_name"):
            report["display_name_mismatches"].append({"service_id": sid, "icon_name": item.get("name"), "canonical_name": target.get("display_name")})
        if item.get("provider") != target.get("provider"):
            report["provider_mismatches"].append({"service_id": sid, "icon_provider": item.get("provider"), "canonical_provider": target.get("provider")})
    report["missing_registry_records"] = sorted(expected - seen)
    keys = ("missing_registry_records", "orphan_registry_records", "premature_registry_records", "display_name_mismatches", "provider_mismatches", "file_id_mismatches", "invalid_registry_json", "duplicate_service_ids", "contract_errors")
    report["counts"] = {key: len(report[key]) for key in keys}
    report["status"] = "pass" if not any(report["counts"].values()) else "drift"
    return report

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, default=Path("config/collection_identity_snapshot.json"))
    parser.add_argument("--registry", type=Path, default=Path("registry/services"))
    parser.add_argument("--write-report", type=Path, default=None)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    report = audit(load_json(args.snapshot), args.registry)
    encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    print(encoded, end="")
    if args.write_report:
        args.write_report.parent.mkdir(parents=True, exist_ok=True)
        args.write_report.write_text(encoded, encoding="utf-8")
    return 1 if args.strict and report["status"] != "pass" else 0

if __name__ == "__main__":
    raise SystemExit(main())
