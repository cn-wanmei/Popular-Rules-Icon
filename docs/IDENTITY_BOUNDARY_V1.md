# Canonical Service Identity Boundary

> **Status: Consumer migration to independent Collection identity contract**  
> Canonical authority: Collection `config/service_identity/canonical_services.json`  
> Icon snapshot: `config/collection_identity_snapshot.json`  
> Production / rollback: `config/release-pointers.yaml`

## Authority and projection

Collection's canonical identity contract is authoritative for service ID, display name, provider, alias, aggregate, review status, and eligibility.

`rule/_index.yaml` is only a generated human rule-directory projection. A service missing from its direct `entity: service` entries is not thereby retired. Build Report `views.services` is a view inventory, not a canonical service registry.

## Reconciled counts

| Population | Count |
|---|---:|
| Canonical service identities | 410 |
| Established legacy services | 394 |
| Newly declared service candidates | 16 |
| Icon Registry / V6-eligible services now | 394 |
| Build Report service views | 456 |
| Explicit aliases among the 456 view IDs | 2 |
| Domestic aggregate among the 456 view IDs | 1 |
| Review-required view IDs | 43 |
| Legacy services still direct in current rule index | 179 |
| Legacy services absent from current direct index | 215 |

All 394 pre-existing Icon Registry services remain canonical and release-eligible. The 16 new candidates are canonical service identities but remain Icon-deferred until registry evidence and assets are approved. Aliases, aggregates, and review-required IDs are not independent Icon services.

## Release invariant

- Registry filenames and `service_id` equal the canonical ID.
- Registry names and providers match Collection's canonical fields.
- A Registry record must be explicitly eligible through `icon_registry_required`.
- V6 production and rollback manifests are checked against `icon_service_ids`, not every canonical service.
- No identity deletion, alias merge, manifest mutation, or production/rollback pointer change is implied by this consumer migration.

The current production and rollback pointers remain unchanged until an independent release review authorizes any future V6 promotion.
