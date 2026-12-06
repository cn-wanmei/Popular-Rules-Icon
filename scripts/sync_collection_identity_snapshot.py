#!/usr/bin/env python3
"""Build an Icon identity snapshot from the independent Collection identity contract."""
from __future__ import annotations
import argparse
import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CONTRACT_URL = "https://raw.githubusercontent.com/cn-wanmei/Popular-Rules-Collection/{ref}/config/service_identity/canonical_services.json"

def http_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "icon-contract-snapshot-sync", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))

def load_contract(path: Path | None, url: str | None) -> tuple[dict[str, Any], bytes]:
    if path is not None:
        raw = path.read_bytes()
    elif url:
        req = urllib.request.Request(url, headers={"User-Agent": "icon-contract-snapshot-sync"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
    else:
        raise SystemExit("need --contract-path or --contract-url")
    try:
        return json.loads(raw.decode("utf-8")), raw
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SystemExit(f"invalid Collection canonical identity contract: {exc}") from exc

def validate_contract(contract: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    if contract.get("schema") != "collection_service_identity_contract_v1":
        raise SystemExit("unexpected Collection identity contract schema")
    services = contract.get("services")
    if not isinstance(services, dict) or not services:
        raise SystemExit("Collection identity contract has no services mapping")
    icon_ids = sorted(sid for sid, item in services.items() if isinstance(item, dict) and item.get("icon_registry_required") is True)
    if not icon_ids:
        raise SystemExit("Collection identity contract has no Icon-authorized service IDs")
    for sid, item in services.items():
        if not isinstance(item, dict) or item.get("identity_class") != "service":
            raise SystemExit(f"{sid}: invalid canonical service record")
        if item.get("canonical") is not True:
            raise SystemExit(f"{sid}: canonical service flag is not true")
        if not str(item.get("display_name") or "").strip():
            raise SystemExit(f"{sid}: missing display_name")
        if not str(item.get("provider") or "").strip():
            raise SystemExit(f"{sid}: missing provider")
    views = contract.get("build_report_service_views") or {}
    if not isinstance(views, dict):
        raise SystemExit("Build Report view inventory must be an object")
    classified = set(services) | set(contract.get("aliases") or {}) | set(contract.get("aggregates") or {}) | set(contract.get("review_required") or {})
    if classified != set(views):
        raise SystemExit(f"identity classification is not a complete partition: missing={sorted(set(views)-classified)[:10]}, extra={sorted(classified-set(views))[:10]}")
    return services, icon_ids

def git_blob_sha1(raw: bytes) -> str:
    header = f"blob {len(raw)}\0".encode("ascii")
    return hashlib.sha1(header + raw).hexdigest()

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--contract-path", type=Path, default=None)
    ap.add_argument("--contract-url", default=None)
    ap.add_argument("--commit-sha", default=None, help="Exact Collection commit SHA; default resolves main")
    ap.add_argument("--index-path", type=Path, default=None, help="Deprecated alias for --contract-path; file must contain canonical identity JSON")
    ap.add_argument("--out", type=Path, default=Path("config/collection_identity_snapshot.json"))
    args = ap.parse_args()
    local_path = args.contract_path or args.index_path
    commit_sha = (args.commit_sha or "").strip()
    if not commit_sha and local_path is None:
        meta = http_json("https://api.github.com/repos/cn-wanmei/Popular-Rules-Collection/commits/main")
        commit_sha = str(meta.get("sha") or "")
        if len(commit_sha) != 40:
            raise SystemExit(f"could not resolve Collection main SHA: {commit_sha!r}")
    url = args.contract_url
    if local_path is None and not url:
        url = CONTRACT_URL.format(ref=commit_sha)
    contract, raw = load_contract(local_path, url)
    if local_path is not None and not commit_sha:
        commit_sha = "local"
    services, icon_ids = validate_contract(contract)
    file_sha256 = hashlib.sha256(raw).hexdigest()
    blob_sha1 = git_blob_sha1(raw)
    prev: dict[str, Any] = {}
    if args.out.is_file():
        try:
            prev = json.loads(args.out.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            prev = {}
    views = contract.get("build_report_service_views") or {}
    payload = {
        "schema": "collection_icon_identity_snapshot_v2",
        "version": int(prev.get("version") or 1) + 1,
        "source": {
            "repository": "cn-wanmei/Popular-Rules-Collection",
            "ref": commit_sha,
            "path": "config/service_identity/canonical_services.json",
            "git_blob_sha1": blob_sha1,
            "file_sha256": file_sha256,
            "file_sha": file_sha256,
            "contract_schema": contract.get("schema"),
            "contract_version": contract.get("version"),
            "counts": contract.get("counts") or {},
            "selection": {"identity_class": "service", "canonical": True},
        },
        "service_count": len(services),
        "services": services,
        "icon_service_count": len(icon_ids),
        "icon_service_ids": icon_ids,
        "aliases": contract.get("aliases") or {},
        "aggregates": contract.get("aggregates") or {},
        "review_required": contract.get("review_required") or {},
        "build_report_service_views": views,
        "build_report_service_view_count": len(views),
        "entity_universe": {
            "aliases": contract.get("aliases") or {},
            "aggregates": contract.get("aggregates") or {},
            "review_required": contract.get("review_required") or {},
        },
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": "Pinned to exact Collection identity contract. services is the canonical identity universe; icon_service_ids is the separately authorized Icon/V6 release set. rule/_index.yaml is only a rule projection.",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.out} canonical_services={len(services)} icon_services={len(icon_ids)} build_views={len(views)} ref={commit_sha} file_sha256={file_sha256[:12]}… git_blob_sha1={blob_sha1[:12]}…")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
