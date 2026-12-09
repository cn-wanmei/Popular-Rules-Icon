# Canonical Identity Consumption Contract

**Status:** PR review contract  
**Authority:** `cn-wanmei/Popular-Rules-Collection/config/service_identity/canonical_services.json`

## Identity and authorization are different sets

The Collection contract is the authority for service identity. It is independent of the current rule-directory index and generated client views.

The Icon snapshot intentionally publishes two service maps:

| Snapshot field | Meaning | Current reviewed count |
|---|---|---:|
| `canonical_services` | All identities classified as canonical services by Collection | 410 |
| `services` | Canonical services explicitly authorized to have Icon Registry records and participate in the existing V6 contract | 394 |

The `services` field remains the compatibility projection consumed by the existing V6 manifest and release-pointer gates. It must not be populated by parsing `rule/_index.yaml`.

## Classification boundaries

- Established legacy identities (394) remain Icon-authorized. Their Registry records are retained.
- Declared service candidates (16) are canonical identities, but remain Icon-deferred until asset, provider, Registry, and release approvals are complete.
- Aliases (2) resolve to their declared canonical target and do not create independent Registry records.
- Aggregates (1) describe groupings, not independent service identities.
- Review-required Build Report IDs (43) remain non-canonical and cannot be promoted automatically.

The classification maps must form a disjoint, complete partition of the pinned Build Report service-view IDs.

## Historical production baseline

`published_identity_baseline` records the immutable 394-service identity baseline used by currently published Icon production and rollback manifests. It is separate from:

- `source`: the immutable Collection canonical identity contract commit and content hash;
- `current_rule_projection`: the current `rule/_index.yaml` content and hash.

A current index projection that contains only 179 direct service entries does not retire the 215 legacy identities missing from that projection. No production or rollback pointer is changed by refreshing the identity snapshot.

## Gate requirements

The strict Identity Boundary Gate validates:

1. Canonical/alias/aggregate/review maps are disjoint and partition all Build Report views.
2. Canonical records have evidence, valid classification, identity status, display name, and provider.
3. The `services` projection equals exactly the canonical records with `icon_registry_required: true`.
4. Aliases, aggregates, and review-required records cannot independently require Icon Registry entries.
5. The pinned historical production baseline is present and immutable.
6. Registry names, providers, file IDs, and authorized service IDs match exactly.

The V6 manifest and production/rollback pointer gates continue to consume only the 394 authorized identities until a separately reviewed promotion changes that boundary.
