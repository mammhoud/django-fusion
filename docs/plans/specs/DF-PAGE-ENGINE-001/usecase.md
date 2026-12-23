# Use Case: Django Fusion Page Engine, Usage Discovery & Deprecation Reconciliation

- **Feature:** `DF-PAGE-ENGINE-001`
- **Name:** Django Fusion Page Engine, Usage Discovery & Deprecation Reconciliation
- **Profile:** `deep`
- **Tasking:** `gated`
- **State:** `designed`

## Actors

- Django application developer building admin, dashboard, CRM, LMS, POS or storefront pages.
- Django Fusion maintainer responsible for public API and backwards compatibility.
- Reviewer responsible for architecture, security, performance and release evidence.
- Intel Planning agent responsible for source discovery, impact analysis, task reconciliation and follow-ups.

## Goal

Allow a developer to build a production-ready page or model-backed resource page with a small, readable declaration while reusing the existing Django Fusion capabilities. Discover concrete uses for existing features before adding new abstractions. Identify genuine deprecation candidates, replacements and consumer migration work without turning speculation into removal policy.

## Preconditions

- Read repository-level and nested agent instructions that exist in the checked-out repository.
- Verify branch, commit, dirty state and current source tree.
- Read current package metadata, support matrix, changelog and migration guide.
- Inspect component, fragment, route, API, asset, plugin, builder and Wagtail contracts.
- Reconcile PL tags with the plan-local allocator and inspect cross-spec collisions before persistence.
- Record source paths, symbols and evidence confidence.

## Main Flow

1. Inspect the actual project environment and current package support claims.
2. Inventory current APIs and map their consumers across code, tests, docs, examples and package exports.
3. Map capabilities to concrete use cases: dashboard, CRUD admin, detail page, analytics page, customer-facing page and API-backed SPA.
4. Verify the completed django-bolt removal and map each former responsibility to a current Django-native implementation.
5. Classify legacy items as active, deprecated, sunset, removed, superseded, blocked or only a risk candidate.
6. Link every candidate to evidence, known consumers, replacement, migration steps and source-verified dates.
7. Design a typed Page Blueprint and compiler that orchestrates existing contracts.
8. Expose concise `fusion.page()` and `fusion.resource()` APIs without duplicating CRUD or renderers.
9. Add provider adapters incrementally and verify optional Inertia compatibility before implementation.
10. Improve discovered performance, error-handling, support-matrix and documentation gaps.
11. Verify compatibility, security, query budgets and examples.
12. Update progress, cross-plan dependencies, leaf follow-ups and learning log.

## Alternate Flows

- A1: Existing capability already satisfies the use case → document and expose it; do not build a duplicate.
- A2: No verified replacement exists → create a design task and block removal.
- A3: Date evidence is missing → record `unknown`; request a source check; do not invent a date.
- A4: Candidate has external consumers → create bridge/migration tasks and preserve compatibility until exit criteria pass.
- A5: Inertia adapter is incompatible with the supported Django matrix → keep it experimental/blocked; do not raise the minimum Django version silently.
- A6: A legacy item is still required → retain it and improve discoverability instead of deprecating it.
- A7: New API cannot preserve current contracts → revise the API design before implementation.

## Out of Scope

- Replacing Django ORM, Django URL routing, authentication or Wagtail.
- Merging component and fragment registries into one global registry.
- Rewriting the existing CRUD stack, API router, forms/tables or asset pipelines.
- Making Inertia, React, Vue, Svelte or Rust mandatory.
- Deleting asset API v1 or renaming the third-party `django-block` entry-point group without a separate migration decision.
- Runtime telemetry or collection of application usage data without a privacy, retention and opt-in design.
- Treating forecast scores as proof of deprecation or usage.

## Design

### Interaction State Matrix

| State | Trigger | Next state | Action |
|---|---|---|---|
| draft | Repository baseline captured | designed | G0 review |
| designed | Analysis, requirements and plan linted | approved | G1 approval |
| approved | Shared contracts accepted | in-progress | G2 implementation |
| in-progress | Task acceptance and tests pass | verified | Update progress with evidence |
| verified | All providers and compatibility checks pass | documented | G5/G6 |
| documented | Docs and follow-ups accepted | done | Close and archive |
| blocked | Missing evidence or compatibility decision | blocked | Record owner, blocker and next review |

### Contract Decisions

- Page API is an orchestration layer over existing Django Fusion capabilities.
- Resource API delegates model behavior to existing viewsets/querysets/forms/actions.
- Renderer selection is explicit and capability-based.
- Permission checks are enforced server-side at route, object and action boundaries.
- Registry adapters preserve specialized registries and their semantics.
- Deprecation lifecycle metadata is separate from execution status.
- No removal without verified absence, migration evidence and approval.

## EARS Acceptance Criteria

- [ ] E1: Every proposed page/resource feature is mapped to an existing implementation or a documented gap.
- [ ] E2: The usage matrix cites source files, symbols, tests and docs where available.
- [ ] E3: django-bolt responsibilities have a verified replacement map and no runtime dependency is reintroduced.
- [ ] E4: Deprecation records distinguish observed facts, decisions, forecasts and risk candidates.
- [ ] E5: Every public API proposal compiles to existing contracts rather than parallel CRUD/rendering implementations.
- [ ] E6: Component and fragment registry behavior remains backward compatible.
- [ ] E7: Django, HTMX, Unpoly, JSON/API and Wagtail modes pass regression tests.
- [ ] E8: Inertia remains optional and is tested against the supported runtime matrix before being declared supported.
- [ ] E9: Server-side authorization, object scoping, tenant isolation and safe serialization are tested.
- [ ] E10: Performance work is supported by measured query counts/latency and does not fabricate benchmark results.
- [ ] E11: `lint_plan.py`, cross-spec tag review, documentation checks and CI pass.
- [ ] E12: All leaf tasks have follow-up decisions and evidence-backed closeout.

