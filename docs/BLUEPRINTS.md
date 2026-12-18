# Blueprint Registry & Delivery Roadmap

> Central source of truth for blueprint scope, priority, dependencies, delivery order and verification state.
> A blueprint is a plan, not proof that its implementation exists.

## 1. Governance

Lifecycle: Proposed → Audited → Designed → Ready → In progress → Verified → Released.

A document's existence never makes its blueprint Verified. Verification requires merged runtime code, passing tests, packaging checks and reproducible benchmarks where relevant.

Priority:
- **P0 Critical:** correctness, security, public API integrity, dependency integrity and installability.
- **P1 High:** shared architecture and core capabilities.
- **P2 Medium:** developer experience, optional adapters, tooling and runtime extensions.
- **P3 Later:** experimental capabilities not required for the Django-native product.

Ordering rules:
1. Audit source, tests and public APIs before editing.
2. Define shared contracts before implementing adapters.
3. Stabilize the Django-native path before optional runtimes.
4. Prove first-party API parity before removing Bolt integration.
5. Complete form binding and database pagination before advanced table UI.
6. Define action contracts before workflows.
7. Establish baselines before performance claims.
8. Keep graph visualization read-only until persistence is justified.
9. Treat inbound server and outbound client as independent Rust deliverables.

## 2. Master blueprint register

| Order | ID | Blueprint | Priority | Dependencies | Current planning status |
|---:|---|---|---|---|---|
| 00 | BP-000 | Registry and governance | P0 | — | Defined here |
| 01 | BP-001 | View, Viewset and Action Architecture | P0 | BP-000 | Designed in DF-033 |
| 02 | BP-002 | View/template/HTMX/Alpine interaction inventory | P0 | BP-001 | Planned in DF-025 |
| 03 | BP-003 | Forms, tables and HTML I/O | P0 | BP-001, BP-002 | Planned in DF-032 |
| 04 | BP-004 | Request, response and render negotiation | P0 | BP-001 | Existing foundations; audit required |
| 05 | BP-005 | Plugin and adapter contracts | P0 | BP-001, BP-004 | Existing plugin system; contract work planned |
| 06 | BP-006 | Ordered workflow/action engine | P1 | BP-001, BP-005 | Planned in DF-025 |
| 07 | BP-007 | Query, filtering, sorting and pagination | P1 | BP-001, BP-003 | Partial APIs; audit and unify |
| 08 | BP-008 | OpenAPI, schemas and API viewsets | P0 | BP-001, BP-004, BP-007 | Partial implementation; first-party parity planned |
| 09 | BP-009 | Component graph, ERD and architecture explorer | P2 | BP-001..BP-006 | Planned in DF-025 and DF-034 |
| 10 | BP-010 | Designer and custom view generation | P2 | BP-001, BP-003, BP-005 | Existing Designer; safe generation expansion planned |
| 11 | BP-011 | Django-only core and optional integration isolation | P0 | BP-001, BP-005 | Planned in DF-025 and DF-034 |
| 12 | BP-012 | Performance baselines and optimization reports | P1 | BP-001..BP-008 | Targets only; measurements pending |
| 13 | BP-014 | Django request/response and adapter integration | P0 | BP-001, BP-004, BP-005, BP-011 | Defined in DF-034 |
| 14 | BP-013 | Optional Rust HTTP/ASGI server and outbound client | P2 | BP-004, BP-012, BP-014 | Planned in DF-024 |

## 3. Blueprint and document map

| Document | Role | Blueprint relationship |
|---|---|---|
| [DF-005 Routing](05-routing.md) | Existing routing reference | BP-001 |
| [DF-008 API reference](08-api-reference.md) | Public symbols and imports | BP-001, BP-008 |
| [DF-019 OpenAPI and filtering](19-openapi-and-filtering.md) | API schemas and query integration | BP-007, BP-008 |
| [DF-024 Rust HTTP adapter](24-rust-http-adapter.md) | Rust inbound server, outbound client and Bolt removal backlog | BP-013, BP-014, BP-011 |
| [DF-025 HTMX, Alpine and workflows](25-htmx-alpine-workflows-erd.md) | Interaction, workflow, Django-only and performance plans | BP-002, BP-004, BP-006, BP-009, BP-011, BP-012 |
| [DF-028 Asset stacks](28-asset-stacks-and-pipelines.md) | Asset pipeline | BP-002, BP-010 |
| [DF-029 Tailwind stack](29-tailwind-stack.md) | Styling pipeline | BP-003 |
| [DF-030 Page/layout asset selection](30-assets-page-layout-selection.md) | Per-page asset policy | BP-002, BP-010 |
| [DF-031 Workspace presets](31-workspace-presets.md) | Workspace configuration | BP-010 |
| [DF-032 Custom Forms and Tables](32-custom-forms-and-tables.md) | Custom forms, tables, HTML attributes and integrations | BP-003, BP-005, BP-006, BP-007, BP-010, BP-012 |
| [DF-033 View Architecture](33-view-architecture-and-viewsets-blueprint.md) | View, Viewset, action, workflow and graph architecture | BP-001 |
| [DF-034 Adapter Integration](34-adapter-integration-and-execution-plan.md) | Master adapter taxonomy, ERD, sequencing and execution backlog | BP-005, BP-008, BP-009, BP-011, BP-013, BP-014 |

## 4. Recommended delivery order

### Wave 0 — Audit and baseline (P0)
1. Read repository instructions and inspect current source.
2. Inventory routes, views, viewsets, actions, components, fragments, forms, tables, APIs and public imports.
3. Audit dependencies, optional extras, django-bolt references, lockfiles, packaging and CI.
4. Establish unit/integration test and clean-install baselines.
5. Capture representative performance baselines.

Exit gate: reviewed source inventory, dependency map, compatibility matrix and reproducible baseline.

### Wave 1 — Core contracts and Django-only foundation (P0)
1. Define ViewSpec, ActionSpec, AdapterSpec and request/response contracts.
2. Keep UI, API and Wagtail adapter families distinct.
3. Implement deterministic adapter registration using the existing plugin system.
4. Isolate optional dependencies and verify the base Django installation.
5. Implement first-party API parity, then remove django-bolt completely.

Exit gate: existing route behavior is preserved; core install passes; no django-bolt runtime/package references remain.

### Wave 2 — Forms, tables and browser interactions (P0/P1)
1. Complete form binding, formsets, file handling and validation.
2. Complete custom table renderers and optional django-tables2 adapter.
3. Add safe structured HTML/HTMX/Alpine attributes.
4. Add fragment lifecycle and CSRF/permission tests.
5. Implement bounded database pagination, filters and sorting.

Exit gate: full-page and fragment behavior is consistent; permissions remain server-side; querysets stay bounded.

### Wave 3 — API, plugins and workflows (P0/P1)
1. Complete first-party API routing, validation, auth adapters, serialization and OpenAPI.
2. Stabilize plugin hook signatures and adapter lifecycle.
3. Implement deterministic workflow pipelines and DAG validation.
4. Add transaction, idempotency, tracing and failure semantics.

Exit gate: shared services can be exposed through distinct UI/API adapters with consistent security and explicit response contracts.

### Wave 4 — Graphs and developer experience (P2)
1. Export validated metadata as Mermaid, DOT and JSON.
2. Generate a conceptual ERD and protected read-only explorer.
3. Expand Designer to generate reviewable draft views, forms, tables and workflows.
4. Add examples, migration notes and troubleshooting.

Exit gate: stable graph output, cycle/reference validation and safe draft generation.

### Wave 5 — Performance and optional Rust runtime (P1/P2)
1. Optimize only measured bottlenecks.
2. Implement the Requests-inspired client facade and HTTPX backend.
3. Implement the optional reqwest/Tokio/PyO3 client with parity tests.
4. Implement the optional Hyper/Tokio ASGI server behind conformance gates.
5. Compare both Rust paths independently against their Python baselines.

Exit gate: reproducible benefit on target workloads, fallback preserved, no material correctness/security regression.

### Wave 6 — Release and maintenance
1. Update API reference, upgrade guide, support matrix and examples.
2. Build and inspect wheels and source distributions.
3. Verify clean installation and optional extras.
4. Update blueprint statuses only from merged code and CI evidence.

Exit gate: release artifacts, docs and compatibility matrix agree with tested behavior.

## 5. Cross-blueprint dependency graph

~~~mermaid
flowchart TD
 BP000[BP-000 Governance] --> BP001[BP-001 View and Action]
 BP001 --> BP002[BP-002 Interaction Inventory]
 BP001 --> BP004[BP-004 Request and Response]
 BP001 --> BP005[BP-005 Plugins and Adapters]
 BP002 --> BP003[BP-003 Forms and Tables]
 BP004 --> BP005
 BP001 --> BP007[BP-007 Query and Pagination]
 BP003 --> BP007
 BP004 --> BP008[BP-008 API and OpenAPI]
 BP007 --> BP008
 BP005 --> BP006[BP-006 Workflows]
 BP006 --> BP009[BP-009 Graph and ERD]
 BP003 --> BP010[BP-010 Designer]
 BP005 --> BP010
 BP001 --> BP011[BP-011 Django-only Core]
 BP005 --> BP014[BP-014 Adapter Integration]
 BP004 --> BP014
 BP011 --> BP014
 BP001 --> BP012[BP-012 Performance]
 BP007 --> BP012
 BP008 --> BP012
 BP014 --> BP013[BP-013 Rust Runtime]
 BP012 --> BP013
~~~

## 6. Status policy

Use these statuses consistently:
- **Proposed:** scope not yet audited.
- **Audited:** current implementation and compatibility impact inventoried.
- **Designed:** target contract and diagrams reviewed.
- **Ready:** dependencies, tests and acceptance criteria are clear.
- **In progress:** implementation PR exists.
- **Verified:** merged implementation and all exit gates pass.
- **Released:** included in a published release with migration documentation.

A blueprint can be Designed while implementation remains absent. Never mark a blueprint complete merely because its document exists.

## 7. Performance claims policy

Do not sum overlapping percentage estimates. Separate server latency, DB time, payload bytes, startup/import footprint, memory and cache-hit latency. Rust transport does not automatically speed up Django ORM, middleware or business logic.

DF-033 and DF-034 define hypotheses and measurement protocols. Record commit, environment, Python/Django/database versions, hardware, worker count, concurrency, warm-up, repetitions and raw results.

## 8. Change management

- Register new blueprint IDs here before implementation.
- Keep IDs stable if filenames change.
- Update this registry and affected cross-links in the same documentation change.
- Keep shipped API reference separate from future-state blueprints.
- Update status only after the relevant implementation and exit gate pass.
- Store benchmark raw data and environment details with every reported result.
- If scope changes, update dependencies and diagrams before implementation continues.


## 9. Consolidated session execution gates

The detailed end-to-end sequence is maintained in [DF-034 Section 26](34-adapter-integration-and-execution-plan.md#26-consolidated-session-execution-plan). Use the following gates as the project-level execution order; do not start dependent work early merely because its document exists.

| Gate | Scope | Blueprint IDs | Required exit evidence |
|---|---|---|---|
| G0 | Repository instructions, source/API inventory, django-bolt/dependency audit, tests, packaging and performance baselines | BP-000, BP-011, BP-012 | Source map, compatibility matrix, dependency ownership map and reproducible baselines |
| G1 | Shared ViewSpec/ActionSpec/AdapterSpec, request/response contracts and adapter lifecycle | BP-001, BP-004, BP-005, BP-014 | Contract tests; Django URL resolver remains authoritative; UI/API/Wagtail adapters remain distinct |
| G2 | Django-native request/response boundaries, Django-only core and first-party API foundation | BP-004, BP-008, BP-011, BP-014 | Clean core install; API runs without Rust or django-bolt; security tests pass |
| G3 | API parity and complete django-bolt removal | BP-008, BP-011, BP-013 | First-party API contract matrix passes; zero Bolt runtime/package/CI/lockfile references |
| G4 | Forms, tables, HTML I/O, HTMX/Alpine and database pagination | BP-002, BP-003, BP-007 | Full-page/fragment parity, server-side permission checks and bounded queryset tests |
| G5 | Plugin hook contracts, actions and deterministic workflows | BP-005, BP-006 | Hook compatibility tests, DAG validation, transaction/idempotency/failure tests |
| G6 | Graph exports, conceptual ERD and Designer draft generation | BP-009, BP-010 | Validated read-only graph exports; reviewable generated drafts |
| G7 | Requests-inspired client facade, HTTPX backend and optional Rust reqwest client | BP-013, BP-014 | Shared backend contract suite, HTTPX fallback, lifecycle and streaming tests |
| G8 | Optional Hyper/Tokio Rust ASGI server | BP-013, BP-014 | ASGI/protocol conformance, cancellation, backpressure, upload and shutdown tests |
| G9 | Matched benchmarks, package validation, docs and release readiness | BP-000, BP-012, BP-013 | Raw reproducible benchmark data, clean wheel/sdist installs, migration and support docs |

### Execution rules

1. Complete G0 before modifying public contracts or removing dependencies.
2. Complete G1 before implementing multiple adapters or plugin hook families.
3. Prove first-party API parity before G3 removes django-bolt.
4. Keep the API framework independently usable without either Rust component.
5. G7 and G8 are independent transport workstreams; neither may block the Django-native core.
6. Do not start G8 protocol feature expansion or WebSockets before HTTP ASGI conformance.
7. Run G9 comparisons on matched workloads. Rust adoption requires measured benefit, not language preference.
8. Update blueprint lifecycle states only after the corresponding exit evidence is attached to a merged implementation.

The gate labels are planning controls, not claims that any gate has passed. DF-024, DF-025, DF-032 and DF-033 remain the detailed specialist documents; DF-034 is the integrated sequence and acceptance checklist.


### 9.1 G4/G5 browser and HTML I/O acceptance detail

G4 includes the complete contracts in [DF-025 Sections 9–11](25-htmx-alpine-workflows-erd.md#9-alpine-attribute-system-and-safe-enhancement-contract) and [DF-032 Section 12](32-custom-forms-and-tables.md#12-expanded-html-io-contract-and-implementation-plan):

- Structured and allowlisted native HTML, ARIA, data, HTMX and Alpine attributes.
- Alpine state, binding, event, lifecycle and HTMX bridge directives with trusted-expression rules.
- HTML action sender metadata and native form semantics.
- Django server action reader using URL resolution, ActionSpec, auth, object permissions, CSRF, bounded parsing and form/schema validation.
- Full-page, fragment, form/table, JSON, redirect, file, SSE and streaming output contracts.
- HTML escaping, accessibility, upload/body limits, stable fragment IDs and lifecycle cleanup.
- Regression tests proving normal HTML and HTMX invoke the same business handler.

G5 adds registered workflow execution behind that action contract. It must not create a second client-side action protocol. A browser-provided action ID, Alpine value or HTMX attribute is never a permission grant or trusted handler selector.

G4/G5 remain unverified until implementation and tests pass; these documentation additions do not change blueprint lifecycle status.
