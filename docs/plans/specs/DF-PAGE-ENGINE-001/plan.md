# Plan — DF-PAGE-ENGINE-001

## Meta

- Feature: DF-PAGE-ENGINE-001
- State: designed
- Profile: deep
- Tasking: gated
- Engine: skill-discovery
- Branch: `plan/page-engine-usage-deprecation`
- Base commit: `ab2a5328233f3a2f4a94244dbd728970cb6649ff`
- Tags: PL-274 .. PL-322

## Phases

| Phase | Purpose | Tags |
|---|---|---|
| P0 | Repository baseline and actual feature usage discovery | PL-274 .. PL-280, PL-321 |
| P1 | Deprecation, replacement and adoption intelligence | PL-281 .. PL-287, PL-322 |
| P2 | Shared page contracts and compiler | PL-288 .. PL-295 |
| P3 | Short public page/resource APIs | PL-296 .. PL-303 |
| P4 | Renderer/provider integrations | PL-304 .. PL-309 |
| P5 | Performance, security and compatibility | PL-310 .. PL-315 |
| P6 | Documentation, release and follow-up closeout | PL-316 .. PL-320 |

## Tasks

### PL-274
Feature: DF-PAGE-ENGINE-001
Phase: P0
Tags: PL-274
Depends on: —
Paths: pyproject.toml, docs/INDEX.md, docs/support-matrix.md
Scope: Verify repository baseline, instructions, branch, commit and package environment
Change: Capture branch/base commit/dirty state, read applicable AGENTS.md files, package metadata, support matrix and current CI workflow
Sample: `git status --short --branch && git rev-parse HEAD`
Verify: Record exact outputs and source paths in analysis/evidence; do not infer a local working tree from GitHub
Remarks: Discovery only; no source edits

### PL-275
Feature: DF-PAGE-ENGINE-001
Phase: P0
Tags: PL-275
Depends on: PL-274
Paths: src/django_fusion/dx/fusion.py, src/django_fusion/routes, src/django_fusion/comp, src/django_fusion/fragments
Scope: Build the public API and namespace inventory
Change: Map exported names, lazy namespaces, builders, route contracts, component/fragment registries and current consumers
Sample: Symbol map with module, public name, consumer count and stability evidence
Verify: `rg -n "fusion\.|ModelViewset|FragmentComponent|RoutableComponent" src tests docs`
Remarks: Distinguish public exports from internal implementation details

### PL-276
Feature: DF-PAGE-ENGINE-001
Phase: P0
Tags: PL-276
Depends on: PL-275
Paths: docs/02-architecture.md, docs/03-component-system.md, docs/05-routing.md, docs/17-integration-modes.md
Scope: Map existing capabilities to real application use cases
Change: Produce reuse/gap matrix for dashboard, CRUD admin, analytics, storefront, SPA/Inertia and Wagtail pages
Sample: Each scenario identifies existing classes, extension points, missing orchestration and an acceptance example
Verify: Review each scenario against source symbols and tests; mark unverified assumptions
Remarks: The goal is to find use for what exists before adding new code

### PL-277
Feature: DF-PAGE-ENGINE-001
Phase: P0
Tags: PL-277
Depends on: PL-275
Paths: tests, docs, src/django_fusion
Scope: Discover real usage and underused features
Change: Search imports, tests, examples, docs, package exports and plugin registration; classify usage as internal, documented, example-only, external-unknown or unused-in-repo
Sample: Usage register with evidence paths and confidence, not guessed download/adoption counts
Verify: `rg -n "ENTRYPOINT_GROUP|FUSION_ASSET_STACKS|ModelViewset|FragmentComponent|ApiRouter" src tests docs`
Remarks: No runtime telemetry or external consumer count is assumed

### PL-278
Feature: DF-PAGE-ENGINE-001
Phase: P0
Tags: PL-278
Depends on: PL-275
Paths: src/django_fusion/plugins/apis, docs/19-openapi-and-filtering.md, docs/upgrade-guide.md, CHANGELOG.md
Scope: Verify django-bolt replacement coverage
Change: Confirm runtime package/import removal and map routing, schemas, auth, OpenAPI, filtering, CRUD/API and transport responsibilities to native Django Fusion modules
Sample: Replacement matrix: former capability → current module → test → usage example
Verify: `rg -n "django-bolt|from bolt|import bolt|bolt\." pyproject.toml src tests`; inspect complete matches
Remarks: Historical documentation references are allowed when clearly labelled; do not restore compatibility

### PL-279
Feature: DF-PAGE-ENGINE-001
Phase: P0
Tags: PL-279
Depends on: PL-275, PL-276
Paths: src/django_fusion/routes/contracts.py, src/django_fusion/routes/io_contracts.py, src/django_fusion/routes/rendering, src/django_fusion/core/rendering.py
Scope: Map renderer and response contracts
Change: Trace full-page, fragment, HTMX, Unpoly, JSON/API, Wagtail and asset resolution dispatch paths; identify overlap and non-overlap
Sample: Provider matrix with request input, response type, context contract, assets and tests
Verify: Focused renderer tests plus call graph inspection
Remarks: Do not merge specialized renderers solely to reduce file count

### PL-280
Feature: DF-PAGE-ENGINE-001
Phase: P0
Tags: PL-280
Depends on: PL-274
Paths: pyproject.toml, .github/workflows, docs/support-matrix.md
Scope: Reconcile dependency and runtime support claims
Change: Compare classifiers, declared dependencies, extras, lockfiles and CI matrix; identify Wagtail/Django/Python gaps
Sample: Declared-versus-tested compatibility table
Verify: Compare every support claim to a passing CI job
Remarks: Metadata correction is separate from API deprecation

### PL-281
Feature: DF-PAGE-ENGINE-001
Phase: P1
Tags: PL-281
Depends on: PL-276, PL-277, PL-278
Paths: docs/plans/specs/DF-PAGE-ENGINE-001/analysis.md
Scope: Create a source-backed deprecation and risk-candidate register
Change: Classify confirmed removals, announced deprecations, expected candidates and non-deprecation risks with evidence/confidence
Sample: Lifecycle register includes subject, source, source date, last verified date, consumers and replacement
Verify: Every classification links to a source path or is explicitly marked as an unverified hypothesis
Remarks: No forecast is presented as an official decision

### PL-282
Feature: DF-PAGE-ENGINE-001
Phase: P1
Tags: PL-282
Depends on: PL-281
Paths: docs/plans/specs/DF-PAGE-ENGINE-001/analysis.md
Scope: Score evidence confidence and usage coverage
Change: Define deterministic confidence levels from source evidence, tests, docs, examples and verified consumers
Sample: High = source + tests + documented contract; medium = source + partial tests/docs; low = naming or indirect signal only
Verify: Review sample classifications and ensure confidence can be explained
Remarks: Do not invent usage metrics or treat search result counts as adoption metrics

### PL-283
Feature: DF-PAGE-ENGINE-001
Phase: P1
Tags: PL-283
Depends on: PL-277, PL-281
Paths: docs/plans/specs/DF-PAGE-ENGINE-001/analysis.md
Scope: Build dependency and consumer impact graph
Change: Link deprecated/risk candidates to modules, imports, public exports, tests, docs, examples and downstream tasks
Sample: Subject → consumer → replacement → migration task → removal gate
Verify: Every edge has evidence and unknown external consumers remain explicitly unknown
Remarks: Preserve cross-plan task history and IDs

### PL-284
Feature: DF-PAGE-ENGINE-001
Phase: P1
Tags: PL-284
Depends on: PL-276, PL-277
Paths: docs/37-cookbook.md, docs/36-cheatsheet.md
Scope: Find practical usage for underused existing features
Change: Select high-value existing features and create minimal end-to-end usage recipes before adding APIs
Sample: Examples for ModelViewset, API viewsets, fragments, asset stacks, component composition and plugin providers
Verify: Run examples in a test project or mark runtime execution as pending
Remarks: Adoption/documentation improvement can eliminate unnecessary implementation tasks

### PL-285
Feature: DF-PAGE-ENGINE-001
Phase: P1
Tags: PL-285
Depends on: PL-283
Paths: docs/plans/specs/DF-PAGE-ENGINE-001/plan.md
Scope: Generate replacement and migration tasks from impact findings
Change: Create explicit bridge, migration, test, documentation and removal tasks for approved lifecycle transitions
Sample: Every removal task depends on consumer migration and compatibility verification
Verify: Linter validates replacement links and removal evidence rules
Remarks: Do not auto-create source-removal tasks for risk candidates

### PL-286
Feature: DF-PAGE-ENGINE-001
Phase: P1
Tags: PL-286
Depends on: PL-281
Paths: references/deprecation-lifecycle.md, docs/plans/specs/DF-PAGE-ENGINE-001/analysis.md
Scope: Enforce date provenance and forecast uncertainty
Change: Record announced_at, effective_from, removal_on, source_date and last_verified_at separately; unknown stays unknown
Sample: ISO-8601 timestamps include timezone; forecast dates are not source dates
Verify: Run deprecation linter and manually inspect every date conflict
Remarks: Use Intel Planning lifecycle contract; never derive dates from file modification time

### PL-287
Feature: DF-PAGE-ENGINE-001
Phase: P1
Tags: PL-287
Depends on: PL-281, PL-283
Paths: docs/39-migration-guide.md, docs/17-integration-modes.md, src/django_fusion/plugins/manager.py
Scope: Decide lifecycle and follow-up for historical and compatibility candidates
Change: Verify django-bolt removal; review render-first shim, legacy assets config, HTMX patterns, django-block group, asset API v1, Wagtail dependency and unverified support claims
Sample: Decision table records keep/migrate/deprecate/blocked with evidence and owner decision
Verify: No item is marked deprecated without an approved source decision; no date is fabricated
Remarks: v1 assets, Wagtail and django-block remain active/unknown until evidence supports a change

### PL-288
Feature: DF-PAGE-ENGINE-001
Phase: P2
Tags: PL-288
Depends on: PL-279
Paths: src/django_fusion/routes/contracts.py, src/django_fusion/plugins/adapters.py
Scope: Define typed component and page capability descriptors
Change: Add a stable descriptor for identity, props/schema, slots, provider support, assets, permissions and lifecycle
Sample: Immutable descriptor validated at registration/composition time
Verify: Unit tests cover invalid descriptors, duplicate identity and optional capabilities
Remarks: Do not replace existing registry storage in this task

### PL-289
Feature: DF-PAGE-ENGINE-001
Phase: P2
Tags: PL-289
Depends on: PL-288
Paths: src/django_fusion/comp/registry.py, src/django_fusion/fragments/registry.py
Scope: Add registry adapters while preserving specialized registries
Change: Expose read-only discovery and descriptor adapters for components and fragments; retain separate registration and resolution semantics
Sample: ComponentRegistryAdapter and FragmentRegistryAdapter behind a narrow protocol
Verify: Existing registration, template discovery and fragment lookup tests pass unchanged
Remarks: No global mutable registry merge

### PL-290
Feature: DF-PAGE-ENGINE-001
Phase: P2
Tags: PL-290
Depends on: PL-279, PL-288
Paths: src/django_fusion/routes/rendering/renderers.py, src/django_fusion/core/rendering.py
Scope: Define shared renderer/provider protocol
Change: Specify capability negotiation, context, response, errors, partial/full-page behavior and asset ownership
Sample: Protocol plus adapters around existing renderer implementations
Verify: Contract tests run against every existing provider
Remarks: No second rendering pipeline

### PL-291
Feature: DF-PAGE-ENGINE-001
Phase: P2
Tags: PL-291
Depends on: PL-288, PL-290
Paths: src/django_fusion/page/blueprint.py (new), src/django_fusion/page/schemas.py (new)
Scope: Define PageBlueprint and schema
Change: Model layout, regions, components, data sources, actions, navigation, assets, provider and metadata
Sample: Immutable validated page definition with explicit version
Verify: Schema tests cover unknown keys, invalid nesting, missing components and unsupported provider capabilities
Remarks: Keep page definition serializable and independent of request state

### PL-292
Feature: DF-PAGE-ENGINE-001
Phase: P2
Tags: PL-292
Depends on: PL-291
Paths: src/django_fusion/page/composer.py (new), src/django_fusion/page/builder.py (new)
Scope: Implement deterministic page composition compiler
Change: Compile shortcut/fluent/blueprint declarations into canonical PageBlueprint and execution plan
Sample: Same declaration yields same normalized blueprint and validation output
Verify: Snapshot-free structural tests and deterministic compilation tests
Remarks: No side effects during declaration or import

### PL-293
Feature: DF-PAGE-ENGINE-001
Phase: P2
Tags: PL-293
Depends on: PL-291, PL-292
Paths: src/django_fusion/page/resolvers/data.py (new), src/django_fusion/page/resources.py (new)
Scope: Define safe data-source resolution
Change: Support callable/queryset/service sources, explicit serialization, select_related/prefetch_related hints and bounded pagination
Sample: Request-scoped resolver that never evaluates a queryset during import or declaration
Verify: Query-count, lazy evaluation and serialization tests
Remarks: Queryset and tenant scope must be applied before pagination

### PL-294
Feature: DF-PAGE-ENGINE-001
Phase: P2
Tags: PL-294
Depends on: PL-291
Paths: src/django_fusion/page/actions.py (new), src/django_fusion/page/permissions.py (new)
Scope: Define action lifecycle and server-side authorization
Change: Model action declaration, validation, confirmation metadata, handler invocation, audit event and permission checks
Sample: Action visible only when allowed and independently authorized on invocation
Verify: Denied direct POST, object-level permission and tenant-isolation tests
Remarks: UI visibility is not authorization

### PL-295
Feature: DF-PAGE-ENGINE-001
Phase: P2
Tags: PL-295
Depends on: PL-291, PL-292
Paths: src/django_fusion/page/resolvers/layout.py (new), src/django_fusion/page/resolvers/assets.py (new), src/django_fusion/page/resolvers/navigation.py (new)
Scope: Resolve layouts, navigation and assets
Change: Bridge existing layout selection, menu/navigation, asset stack and page-level asset contracts
Sample: One page blueprint resolves the existing asset stack manifest and navigation metadata
Verify: Ordering, duplicate assets, cache invalidation and provider ownership tests
Remarks: Do not duplicate asset pipeline resolution

### PL-296
Feature: DF-PAGE-ENGINE-001
Phase: P3
Tags: PL-296
Depends on: PL-292
Paths: src/django_fusion/dx/fusion.py, src/django_fusion/page/__init__.py (new)
Scope: Add concise `fusion.page()` public entry point
Change: Add typed lazy namespace method that creates the canonical page builder
Sample: `fusion.page(title="Orders", layout="dashboard").component("orders.table").as_view()`
Verify: Import safety, type hints, namespace discoverability and end-to-end page tests
Remarks: Example API is proposed and must be reconciled with current facade conventions

### PL-297
Feature: DF-PAGE-ENGINE-001
Phase: P3
Tags: PL-297
Depends on: PL-296, PL-288
Paths: src/django_fusion/routes/models/crud.py, src/django_fusion/plugins/apis/viewsets.py, src/django_fusion/page/resources.py
Scope: Add concise `fusion.resource()` facade over existing CRUD/API implementations
Change: Configure existing ModelViewset or API viewset through adapters; do not duplicate model CRUD behavior
Sample: `fusion.resource(Order).crud(layout="dashboard", features="standard").urls()`
Verify: Generated URLs and handlers match existing viewset behavior and permission rules
Remarks: Select UI vs JSON provider explicitly; no implicit unsafe exposure

### PL-298
Feature: DF-PAGE-ENGINE-001
Phase: P3
Tags: PL-298
Depends on: PL-297
Paths: src/django_fusion/fragments/forms, src/django_fusion/fragments/tables, src/django_fusion/routes/models/crud.py
Scope: Infer safe fields, forms and table columns
Change: Use model metadata and existing form/table adapters; allow explicit include/exclude and field-level overrides
Sample: Safe defaults exclude sensitive, write-only and non-editable fields
Verify: Tests cover relation fields, secrets, file fields, nullable fields and custom labels
Remarks: Never infer business validation or writable fields from model names alone

### PL-299
Feature: DF-PAGE-ENGINE-001
Phase: P3
Tags: PL-299
Depends on: PL-297, PL-298
Paths: src/django_fusion/routes/models/crud.py, src/django_fusion/plugins/apis/viewsets.py
Scope: Configure search, filters, sorting, pagination and bulk actions
Change: Compile feature presets into existing queryset/filter/paginator/action hooks
Sample: Feature preset with explicit allowlists and maximum page size
Verify: Invalid fields rejected; query count bounded; bulk actions re-check permissions
Remarks: No unrestricted ordering/filter field inference

### PL-300
Feature: DF-PAGE-ENGINE-001
Phase: P3
Tags: PL-300
Depends on: PL-294, PL-297
Paths: src/django_fusion/page/actions.py (new), src/django_fusion/routes/actions.py
Scope: Add custom resource actions and action policies
Change: Support handler, permission, confirmation, idempotency and audit metadata
Sample: `approve` action bound to a real service function and model permission
Verify: Handler, CSRF, idempotency and direct invocation authorization tests
Remarks: Never synthesize business behavior

### PL-301
Feature: DF-PAGE-ENGINE-001
Phase: P3
Tags: PL-301
Depends on: PL-296, PL-297
Paths: src/django_fusion/routes/core, src/django_fusion/routes/route_adapters.py
Scope: Generate predictable routes, URL names, breadcrumbs and navigation
Change: Compile route declarations using existing route and Application contracts
Sample: Stable namespaced URL patterns with collision diagnostics
Verify: Reverse/resolve, namespace and duplicate route tests
Remarks: Preserve user-owned URL mounts

### PL-302
Feature: DF-PAGE-ENGINE-001
Phase: P3
Tags: PL-302
Depends on: PL-298, PL-290
Paths: src/django_fusion/fragments/forms, src/django_fusion/routes/io_contracts.py
Scope: Normalize validation and form errors across page providers
Change: Map Django form errors and API schema errors into a provider-neutral validation contract
Sample: Same field error is represented consistently in Django, HTMX and optional Inertia responses
Verify: Error serialization, CSRF and invalid form regression tests
Remarks: Keep current response semantics for existing endpoints

### PL-303
Feature: DF-PAGE-ENGINE-001
Phase: P3
Tags: PL-303
Depends on: PL-296, PL-297
Paths: docs/35-object-api.md, docs/36-cheatsheet.md
Scope: Stabilize public API shape and extension points
Change: Document typed signatures, defaults, escape hatches, versioning and deprecation policy before implementation is declared stable
Sample: Public API contract and compatibility test
Verify: API examples import and run in a clean Django test project
Remarks: Avoid exposing internal compiler classes as permanent public API

### PL-304
Feature: DF-PAGE-ENGINE-001
Phase: P4
Tags: PL-304
Depends on: PL-290, PL-296
Paths: src/django_fusion/page/providers/django.py (new), src/django_fusion/routes/rendering
Scope: Add Django template provider adapter
Change: Render full pages through existing TemplateResponse/template resolver and current context contract
Sample: Provider maps blueprint regions and assets to existing Django template components
Verify: Existing Django rendering tests and page integration tests pass
Remarks: Django remains the baseline provider

### PL-305
Feature: DF-PAGE-ENGINE-001
Phase: P4
Tags: PL-305
Depends on: PL-290, PL-304
Paths: src/django_fusion/page/providers/htmx.py (new), src/django_fusion/page/providers/unpoly.py (new), src/django_fusion/plugins/htmx, src/django_fusion/plugins/unpoly
Scope: Add HTMX and Unpoly adapters
Change: Reuse existing partial response headers, fragment resolver and request detection
Sample: Full-page request and fragment request resolve the same blueprint with different response strategy
Verify: Header, fragment selection, asset ownership and fallback tests
Remarks: Do not duplicate HTMX/Unpoly response negotiation

### PL-306
Feature: DF-PAGE-ENGINE-001
Phase: P4
Tags: PL-306
Depends on: PL-290, PL-293
Paths: src/django_fusion/page/providers/json.py (new), src/django_fusion/plugins/apis/router.py
Scope: Add JSON/API page-data provider
Change: Use existing Django-native router and safe serialization contracts for page data
Sample: Explicit API endpoint returns only declared page props and resource fields
Verify: Schema, authentication, authorization, request limits and serialization tests
Remarks: Do not expose arbitrary model fields or internal context

### PL-307
Feature: DF-PAGE-ENGINE-001
Phase: P4
Tags: PL-307
Depends on: PL-280, PL-290
Paths: pyproject.toml, docs/17-integration-modes.md
Scope: Run Inertia adapter compatibility spike
Change: Verify current inertia-django maintenance, package metadata, Django/Python versions, middleware, redirects, validation, shared props and SSR assumptions
Sample: Compatibility report and minimal disposable proof-of-concept
Verify: Install and integration tests against every claimed supported Django version
Remarks: No dependency or support claim change during the spike

### PL-308
Feature: DF-PAGE-ENGINE-001
Phase: P4
Tags: PL-308
Depends on: PL-307, PL-304, PL-302
Paths: src/django_fusion/integrations/inertia (new), docs/17-integration-modes.md
Scope: Implement optional Inertia provider only after compatibility approval
Change: Add lazy optional adapter, prop serialization, shared props, validation redirects, asset/version contract and SSR boundary
Sample: `render("inertia", component="Orders/Index", props=...)`
Verify: Optional-extra isolation, middleware, CSRF, redirects, errors, version mismatch and no-Inertia import tests
Remarks: If compatibility is not verified, keep task blocked and publish the report only

### PL-309
Feature: DF-PAGE-ENGINE-001
Phase: P4
Tags: PL-309
Depends on: PL-291, PL-304
Paths: src/django_fusion/builder, docs/10-wagtail-integration.md
Scope: Add Wagtail Builder adapter without replacing its lifecycle
Change: Map BuilderPage metadata and rendering into page descriptors only where compatible; preserve preview, live/publish and specific-page behavior
Sample: Wagtail content page uses existing BuilderRenderer and optional shared page regions
Verify: Wagtail preview, live page, subclass discovery and rendering regression tests
Remarks: Wagtail remains an active integration; support-matrix gap is handled separately

### PL-310
Feature: DF-PAGE-ENGINE-001
Phase: P5
Tags: PL-310
Depends on: PL-276
Paths: src/django_fusion/builder/api.py
Scope: Optimize BuilderPage enumeration and retrieval
Change: Replace eager cross-model list materialization with bounded, deterministic querying or a compatible iterator strategy; add slug-indexed lookup where feasible
Sample: Paginated list endpoint with stable ordering and no full-table materialization
Verify: Query-count and memory tests with multiple concrete subclasses and large fixtures
Remarks: Preserve response contract or version it explicitly

### PL-311
Feature: DF-PAGE-ENGINE-001
Phase: P5
Tags: PL-311
Depends on: PL-274
Paths: src/django_fusion/builder/api.py, src/django_fusion/plugins/apis/router.py
Scope: Prevent internal exception leakage in public error responses
Change: Return safe generic 500 payloads with correlation/request IDs while retaining structured server-side exception logs
Sample: `{"error":"Internal server error","request_id":"..."}`
Verify: Tests assert response does not expose exception text, paths, SQL or secrets
Remarks: Do not swallow errors or remove diagnostic logging

### PL-312
Feature: DF-PAGE-ENGINE-001
Phase: P5
Tags: PL-312
Depends on: PL-293, PL-299, PL-310
Paths: src/django_fusion/page/resolvers/data.py (new), src/django_fusion/routes/models/crud.py, src/django_fusion/plugins/apis/viewsets.py
Scope: Establish query and payload budgets
Change: Add explicit pagination caps, relation prefetch hints, bounded serialization and benchmark fixtures for representative page/resource use cases
Sample: Query budget per page type and max serialized payload size
Verify: Reproducible pytest query-count tests and benchmark report with environment details
Remarks: No fabricated throughput or productivity claims

### PL-313
Feature: DF-PAGE-ENGINE-001
Phase: P5
Tags: PL-313
Depends on: PL-294, PL-306
Paths: src/django_fusion/page/permissions.py (new), tests
Scope: Verify authorization and tenant/object isolation
Change: Test route, object, action, bulk operation and serialized-prop boundaries
Sample: Unauthorized direct requests fail even if UI action metadata is hidden
Verify: Permission matrix, cross-tenant fixtures, CSRF and serializer allowlist tests
Remarks: Critical security gate; independent review required

### PL-314
Feature: DF-PAGE-ENGINE-001
Phase: P5
Tags: PL-314
Depends on: PL-280
Paths: .github/workflows, docs/support-matrix.md, pyproject.toml
Scope: Align Python, Django and Wagtail support claims with CI
Change: Add tested matrix entries or correct classifiers/metadata; pin or explicitly bound Wagtail versions before claiming support
Sample: Declared and CI-verified versions table generated/reviewed against workflow
Verify: Full CI matrix passes on minimum and maximum claimed versions
Remarks: Do not raise minimum versions solely to satisfy an optional Inertia package

### PL-315
Feature: DF-PAGE-ENGINE-001
Phase: P5
Tags: PL-315
Depends on: PL-304, PL-305, PL-306, PL-309, PL-310, PL-311, PL-312, PL-313, PL-314
Paths: tests, rust-server/tests, rust-client/tests
Scope: Run complete regression, security and performance verification
Change: Verify existing component, fragments, route, API, asset, Wagtail, Python/Rust optional backend and new page provider contracts
Sample: Test report includes exact commands, runtime versions, counts and residual failures
Verify: Python suite, Rust contract suites, ruff, package build, compatibility matrix and benchmark checks
Remarks: No task closes from a plan or source diff alone; attach actual evidence

### PL-316
Feature: DF-PAGE-ENGINE-001
Phase: P6
Tags: PL-316
Depends on: PL-303, PL-315
Paths: docs/02-architecture.md, docs/03-component-system.md, docs/18-render-contract.md
Scope: Refresh architecture and namespace documentation
Change: Document page blueprint, composer, registry adapters, provider boundaries and public facade after implementation is verified
Sample: Before/after architecture diagram with existing contracts clearly retained
Verify: Link checker, docs build and example validation
Remarks: Documentation must reflect shipped code, not planned APIs

### PL-317
Feature: DF-PAGE-ENGINE-001
Phase: P6
Tags: PL-317
Depends on: PL-284, PL-303, PL-315, PL-321
Paths: docs/37-cookbook.md, docs/36-cheatsheet.md, docs/12-integration-examples.md
Scope: Publish complete practical usage recipes
Change: Add dashboard, ModelViewset-backed resource, custom page, JSON/API, HTMX/Unpoly, Wagtail and optional Inertia recipes
Sample: Copyable example project with URLs, models, templates, tests and permission declarations
Verify: Execute recipes in clean fixtures; mark any unexecuted example clearly
Remarks: Examples should demonstrate existing feature usage as well as new shortcuts

### PL-318
Feature: DF-PAGE-ENGINE-001
Phase: P6
Tags: PL-318
Depends on: PL-285, PL-286, PL-287, PL-315, PL-322
Paths: docs/39-migration-guide.md, CHANGELOG.md, docs/upgrade-guide.md
Scope: Publish lifecycle and migration documentation
Change: Update deprecation table, replacement map, support windows and release notes only for approved decisions
Sample: Each lifecycle item links to source decision, replacement and migration steps
Verify: Plan linter, cross-plan tag review and migration examples
Remarks: Unknown dates remain unknown; no speculative removal dates

### PL-319
Feature: DF-PAGE-ENGINE-001
Phase: P6
Tags: PL-319
Depends on: PL-316, PL-317, PL-318
Paths: docs/INDEX.md, docs/README.md, pyproject.toml
Scope: Reconcile docs index, package metadata and release surface
Change: Update docs navigation, optional extras, public exports and version/changelog notes to match actual shipped behavior
Sample: No undocumented public namespace or stale package extra
Verify: Link check, package build, install smoke test and public API import tests
Remarks: Release metadata only changes after compatibility and CI evidence

### PL-320
Feature: DF-PAGE-ENGINE-001
Phase: P6
Tags: PL-320
Depends on: PL-315, PL-316, PL-317, PL-318, PL-319, PL-321, PL-322
Paths: docs/plans/specs/DF-PAGE-ENGINE-001/progress.md, docs/plans/specs/DF-PAGE-ENGINE-001/followups.md
Scope: Complete final follow-up and plan closeout review
Change: Reconcile leaf tasks, unresolved findings, superseded tasks, deprecation status, evidence hashes, timeline and learning log
Sample: Closeout report lists verified outcomes, blocked items, owners, exact test evidence and residual risk
Verify: Plan linter, cross-spec tag audit, docs checks and human go/no-go
Remarks: Do not mark spec done while any required gate or critical follow-up is unresolved

### PL-321
Feature: DF-PAGE-ENGINE-001
Phase: P0
Tags: PL-321
Depends on: PL-275, PL-276, PL-277, PL-284
Paths: docs/plans/specs/DF-PAGE-ENGINE-001/usage-matrix.md
Scope: Publish a structured usage matrix for existing Django Fusion capabilities
Change: Record concrete scenarios, existing implementation, code/test/doc evidence, reuse decision and verified gaps
Sample: One row per capability and use case with a no-duplicate-build decision
Verify: Every row links to source symbols and runnable example/tests or is marked pending verification
Remarks: Use this artifact to decide what to expose through the page API and what not to rebuild

### PL-322
Feature: DF-PAGE-ENGINE-001
Phase: P1
Tags: PL-322
Depends on: PL-281, PL-282, PL-283, PL-286, PL-287
Paths: docs/plans/specs/DF-PAGE-ENGINE-001/deprecations.md
Scope: Maintain a dedicated source-backed deprecation and replacement register
Change: Record lifecycle, evidence, source dates, consumers, replacement, migration tasks and removal readiness for every candidate
Sample: Separate removed, deprecated, active, risk-only and unknown entries
Verify: Lifecycle lint, date provenance review and cross-plan dependency audit
Remarks: Never turn an expected candidate into a deprecation decision without approval
