from __future__ import annotations

from copy import deepcopy

from scripts.identity_boundary_gate import validate_snapshot_contract


def _snapshot():
    legacy = {
        "id": "alpha",
        "display_name": "Alpha",
        "provider": "alpha-provider",
        "identity_class": "service",
        "identity_status": "established_legacy",
        "canonical": True,
        "icon_registry_required": True,
        "evidence": ["legacy_published_service_index", "existing_icon_registry"],
        "rule_projection": {
            "current_index_state": "indexed_service",
            "independent_rule_entry": True,
        },
    }
    candidate = {
        "id": "beta",
        "display_name": "Beta",
        "provider": "beta-provider",
        "identity_class": "service",
        "identity_status": "declared_candidate",
        "canonical": True,
        "icon_registry_required": False,
        "evidence": ["config/service_primary.yaml"],
        "rule_projection": {
            "current_index_state": "not_in_current_index",
            "independent_rule_entry": False,
        },
    }
    alias = {
        "display_name": "Beta alias",
        "provider": "beta-provider",
        "identity_class": "alias",
        "canonical": False,
        "canonical_service_id": "beta",
        "icon_registry_required": False,
    }
    aggregate = {
        "display_name": "Example aggregate",
        "provider": "example",
        "identity_class": "provider_aggregate",
        "canonical": False,
        "icon_registry_required": False,
    }
    review = {
        "display_name": "Unreviewed",
        "identity_class": "review_required",
        "canonical": False,
        "icon_registry_required": False,
    }
    counts = {
        "build_report_service_views": 5,
        "canonical_services": 2,
        "icon_registry_required_services": 1,
        "new_alias_ids": 1,
        "new_aggregate_ids": 1,
        "new_review_required_ids": 1,
    }
    return {
        "schema": "collection_icon_identity_snapshot_v1",
        "source": {
            "path": "config/service_identity/canonical_services.json",
            "ref": "a" * 40,
            "file_sha256": "b" * 64,
        },
        "identity_contract": {
            "schema": "collection_service_identity_contract_v1",
            "version": 1,
            "source_snapshot": {"commit": "c" * 40},
            "counts": counts,
        },
        "canonical_service_count": 2,
        "icon_registry_service_count": 1,
        "service_count": 1,
        "canonical_services": {"alpha": legacy, "beta": candidate},
        "services": {"alpha": legacy},
        "aliases": {"beta-alias": alias},
        "aggregates": {"example-aggregate": aggregate},
        "review_required": {"unreviewed": review},
        "build_report_service_views": {
            "alpha": {},
            "beta": {},
            "beta-alias": {},
            "example-aggregate": {},
            "unreviewed": {},
        },
        "published_identity_baseline": {
            "path": "rule/_index.yaml",
            "ref": "d" * 40,
            "file_sha256": "e" * 64,
        },
    }


def test_canonical_contract_keeps_identity_and_icon_authorization_separate():
    snapshot = _snapshot()
    assert validate_snapshot_contract(snapshot) == []


def test_declared_candidate_is_canonical_but_not_icon_authorized():
    snapshot = _snapshot()
    assert "beta" in snapshot["canonical_services"]
    assert "beta" not in snapshot["services"]
    assert snapshot["canonical_services"]["beta"]["icon_registry_required"] is False
    assert validate_snapshot_contract(snapshot) == []


def test_candidate_cannot_enter_icon_registry_projection_without_authorization():
    snapshot = _snapshot()
    snapshot["services"]["beta"] = deepcopy(snapshot["canonical_services"]["beta"])
    errors = validate_snapshot_contract(snapshot)
    assert any("Icon authorization projection mismatch" in error for error in errors)
    assert any("service_count does not match the Icon services projection" in error for error in errors)


def test_review_required_view_cannot_be_promoted_to_canonical_service():
    snapshot = _snapshot()
    snapshot["review_required"].pop("unreviewed")
    snapshot["canonical_services"]["unreviewed"] = {
        "id": "unreviewed",
        "display_name": "Unreviewed",
        "provider": "unverified",
        "identity_class": "service",
        "identity_status": "declared_candidate",
        "canonical": True,
        "icon_registry_required": False,
        "evidence": ["build_report_views.services"],
        "rule_projection": {
            "current_index_state": "not_in_current_index",
            "independent_rule_entry": False,
        },
    }
    snapshot["identity_contract"]["counts"]["canonical_services"] = 3
    errors = validate_snapshot_contract(snapshot)
    assert any("declared candidate lacks explicit identity evidence" in error for error in errors)


def test_alias_and_aggregate_cannot_require_independent_icon_registry_records():
    snapshot = _snapshot()
    snapshot["aliases"]["beta-alias"]["icon_registry_required"] = True
    snapshot["aggregates"]["example-aggregate"]["canonical"] = True
    errors = validate_snapshot_contract(snapshot)
    assert any("aliases identities cannot require" in error for error in errors)
    assert any("aggregates identities cannot be canonical" in error for error in errors)



def test_invalid_rule_projection_state_is_rejected():
    snapshot = _snapshot()
    snapshot["canonical_services"]["alpha"]["rule_projection"]["current_index_state"] = "retired"
    errors = validate_snapshot_contract(snapshot)
    assert any("invalid current rule-index projection state" in error for error in errors)


def test_rule_projection_boolean_must_match_index_state():
    snapshot = _snapshot()
    snapshot["canonical_services"]["alpha"]["rule_projection"]["independent_rule_entry"] = False
    errors = validate_snapshot_contract(snapshot)
    assert any("rule projection boolean disagrees" in error for error in errors)
