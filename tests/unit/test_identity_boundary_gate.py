from __future__ import annotations
import json
from pathlib import Path
from scripts.identity_boundary_gate import audit

def test_boundary_uses_icon_authorized_subset(tmp_path: Path):
    registry = tmp_path / "registry"
    registry.mkdir()
    (registry / "alpha.json").write_text(json.dumps({"service_id":"alpha","name":"Alpha","provider":"alpha"}))
    snapshot = {"services":{"alpha":{"display_name":"Alpha","provider":"alpha","icon_registry_required":True},"beta":{"display_name":"Beta","provider":"beta","icon_registry_required":False}},"icon_service_ids":["alpha"]}
    report = audit(snapshot, registry)
    assert report["status"] == "pass"
    assert report["canonical_service_count"] == 2
    assert report["icon_registry_required_service_count"] == 1

def test_boundary_rejects_premature_candidate(tmp_path: Path):
    registry = tmp_path / "registry"
    registry.mkdir()
    for sid in ("alpha","beta"):
        (registry / f"{sid}.json").write_text(json.dumps({"service_id":sid,"name":sid.title(),"provider":sid}))
    snapshot = {"services":{"alpha":{"display_name":"Alpha","provider":"alpha","icon_registry_required":True},"beta":{"display_name":"Beta","provider":"beta","icon_registry_required":False}},"icon_service_ids":["alpha"]}
    report = audit(snapshot, registry)
    assert report["status"] == "drift"
    assert [x["service_id"] for x in report["premature_registry_records"]] == ["beta"]
