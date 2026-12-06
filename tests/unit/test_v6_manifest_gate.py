from __future__ import annotations
from scripts.v6_manifest_gate import STYLES, audit

def entries(service_ids):
    result=[]
    for sid in service_ids:
        variants={}
        for style in STYLES:
            for size in (128,256):
                digest=("a" if sid=="alpha" else "b")*64
                variants[f"{style}:{size}:png"]={"variant_hash":digest,"path":f"/v/{digest}.png"}
        result.append({"service_id":sid,"variants":variants})
    return result

def test_v6_gate_uses_authorized_subset():
    snap={"services":{"alpha":{"icon_registry_required":True},"beta":{"icon_registry_required":True},"gamma":{"icon_registry_required":False}},"icon_service_ids":["alpha","beta"]}
    report=audit({"release_id":"v6-test","entries":entries(["alpha","beta"])},snap,"v6-test")
    assert report["status"]=="pass"
    assert report["canonical_collection_services"]==3
    assert report["icon_registry_required_services"]==2

def test_v6_gate_rejects_candidate_manifest_entry():
    snap={"services":{"alpha":{"icon_registry_required":True},"beta":{"icon_registry_required":False}},"icon_service_ids":["alpha"]}
    report=audit({"release_id":"v6-test","entries":entries(["alpha","beta"])},snap,"v6-test")
    assert report["status"]=="drift"
    assert report["orphan_service_ids"]==["beta"]
