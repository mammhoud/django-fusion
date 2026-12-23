# Deprecation and Replacement Register

**State:** Initial candidate register, pending G1 source verification.  
**Rule:** A forecast is not a deprecation announcement. No removal date is inferred.

| Subject | Lifecycle / classification | Evidence | Replacement / usage | Next action |
|---|---|---|---|---|
| django-bolt bridge and `bolt` extra | removed (verify source absence) | Changelog and upgrade guide describe breaking removal; latest implementation commit says source/tests/metadata removal completed | Django-native API router, API viewsets, schemas, auth helpers and OpenAPI | Verify source imports/extras and tests; retain migration history; no compatibility layer |
| `FUSION_RENDER_FIRST` | deprecated legacy configuration | `docs/39-migration-guide.md` maps it to `FUSION_APPROACH` and describes shim behavior | `FUSION_APPROACH` | Search settings, imports, tests and downstream docs; establish migration window only with maintainer decision |
| Legacy `FUSION_ASSETS` configuration | deprecated/preferred replacement, compatibility retained | Migration and integration docs say legacy config normalizes to v2 default stack | `FUSION_ASSET_STACKS`, default stacks and presets | Inventory use and migration examples; do not remove v1 behavior |
| Exact HX header equality pattern | deprecated coding pattern | Migration guide recommends `is_htmx_request(request)` | Shared HTMX request detector | Search internal callsites and examples; migrate confirmed callsites |
| Hand-written `hx-*` attributes | adoption opportunity, not a confirmed API deprecation | Migration guide recommends template tags/builders | HTMX tags and `fusion.htmx` builders | Compare expressiveness/accessibility; document benefits without forcing migration |
| `django-block` entry-point group | compatibility risk, not deprecated | `plugins/manager.py` records historical name mismatch and warns that rename would unregister published plugins | No approved replacement | Find external consumers; if needed, propose versioned dual-registration and sunset plan |
| Wagtail hard dependency | packaging risk, not deprecated | Base dependencies include Wagtail; support matrix says no CI-verified Wagtail minor | Potential optional Wagtail extra, only if architecture and user demand justify it | Measure non-Wagtail install/use cases and build a CI matrix before deciding |
| Python 3.13 classifier | support metadata inconsistency, not deprecation | Classifier advertises 3.13; support matrix reports CI only for 3.11/3.12 | Add 3.13 CI or remove unsupported classifier | Align metadata and CI |
| Asset API v1 | active compatibility contract | Integration docs explicitly state v1 is backward compatible alongside v2 | Asset API v2 | Keep v1; only propose sunset after verified consumer inventory and formal approval |
| `ModelViewset`, component/fragment registries, BuilderPage | active public/core surfaces | Current source and docs use these as primary building blocks | None | Preserve; extend through adapters and concise facade |

## Source-date ledger

| Field | Value | Provenance |
|---|---|---|
| django-bolt source removal | 2026-12-22 (commit date) | Commit `d3b3f8ee114826011796b2c9355ff5c12fd9a8f9` and changelog/upgrade guide |
| django-bolt announcement date | unknown | No dated announcement was verified in this review |
| `FUSION_RENDER_FIRST` announcement/effective/removal dates | unknown | Migration guide gives replacement, not a verified date schedule |
| Legacy asset configuration dates | unknown | Compatibility behavior is documented; no removal decision verified |
| All other candidate dates | unknown | No source-backed deprecation announcement located |

## Removal readiness policy

An item can move to `removed` only when the target branch/release confirms code and dependency absence, consumer migration is complete, tests pass, release evidence exists and an independent reviewer approves. A task may be `in-progress` while carrying a lifecycle tag; lifecycle never replaces execution status.
