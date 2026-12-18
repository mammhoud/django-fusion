# Blueprint Registry & Delivery Roadmap

> Central index for architecture blueprints, dependencies, priorities, order and verification state.
> A blueprint is a plan, not proof that its implementation exists.

## 1. Governance

Blueprint lifecycle: Proposed → Audited → Designed → Ready → In progress → Verified → Released.
Never mark a blueprint Verified because its document exists. Verification requires merged code, passing tests, packaging checks and, where relevant, reproducible benchmarks.

Priority:
- P0 Critical: correctness, security, public API integrity and installability.
- P1 High: shared architecture and core capabilities.
- P2 Medium: developer experience, optional adapters and tooling.
- P3 Later: experimental runtimes and advanced optimization.

Ordering rules:
1. Inventory and correctness before performance tuning.
2. Shared contracts before adapters and generators.
3. Native Django path before optional integrations.
4. Database pagination before advanced table UI.
5. View/action contracts before workflow orchestration.
6. Baseline benchmarks before performance claims.
7. Rust runtime work must not block the Django-native implementation.

## 2. Master blueprint register

| Order | ID | Blueprint | Priority | Dependencies | Status |
|---:|---|---|---|---|---|
| 00 | BP-000 | This registry and governance | P0 | — | Proposed governance |
| 01 | BP-001 | View, Viewset and Action Architecture | P0 | BP-000 | Designed in DF-033 |
| 02 | BP-002 | View/template/HTMX/Alpine interaction inventory | P0 | BP-001 | Planned in DF-025 |
| 03 | BP-003 | Forms, tables and HTML I/O | P0 | BP-001, BP-002 | Planned in DF-032 |
| 04 | BP-004 | Request, response and render negotiation | P0 | BP-001 | Existing foundations; audit required |
| 05 | BP-005 | Plugin and adapter contracts | P1 | BP-001, BP-004 | Catalog exists; extension contract planned |
| 06 | BP-006 | Ordered workflow/action engine | P1 | BP-001, BP-005 | Planned in DF-025 |
| 07 | BP-007 | Query, filtering, sorting and pagination | P1 | BP-001, BP-003 | Partial APIs exist; unify carefully |
| 08 | BP-008 | OpenAPI, schemas and API viewsets | P1 | BP-001, BP-004, BP-007 | Partial implementation; audit |
| 09 | BP-009 | Component graph, ERD and architecture explorer | P2 | BP-001..BP-006 | Planned in DF-025 |
| 10 | BP-010 | Designer and custom view generation | P2 | BP-001, BP-003, BP-005 | Designer exists; expand later |
| 11 | BP-011 | Django-only core and optional integration isolation | P0 | BP-001, BP-005 | Planned in DF-025 |
| 12 | BP-012 | Performance baselines and optimization reports | P1 | BP-001..BP-008 | Targets only; measurements pending |
| 13 | BP-013 | Rust HTTP/ASGI runtime and outbound client | P2 | BP-004, BP-012, BP-014 | Planned in DF-024 |\n| 14 | BP-014 | Django request/response, API and transport adapter contracts | P0 | BP-001, BP-004, BP-005, BP-011 | Planned in DF-034 |

## 3. Existing documents and links

| Document | Role | Blueprint relationship |
|---|---|---|
| [DF-005 Routing](05-routing.md) | Existing routing reference | Source contract for Site, Application, Viewset and ModelViewset |
| [DF-008 API reference](08-api-reference.md) | Existing API reference | Public symbols and imports |
| [DF-019 OpenAPI and filtering](19-openapi-and-filtering.md) | Existing API integration guide | BP-008 |
| [DF-024 Rust HTTP adapter](24-rust-http-adapter.md) | Runtime adapter plan | BP-013 |
| [DF-025 HTMX, Alpine and workflows](25-htmx-alpine-workflows-erd.md) | Interaction/workflow blueprint | BP-002, BP-004, BP-006, BP-009, BP-011, BP-012 |
| [DF-028 Asset stacks](28-asset-stacks-and-pipelines.md) | Asset pipeline plan | View/component client assets |
| [DF-029 Tailwind stack](29-tailwind-stack.md) | Styling plan | Forms, tables and components |
| [DF-030 Page/layout asset selection](30-assets-page-layout-selection.md) | Asset selection plan | View/layout asset policy |
| [DF-031 Workspace presets](31-workspace-presets.md) | Workspace configuration plan | Project-level presets |
| [DF-032 Custom Forms and Tables](32-custom-forms-and-tables.md) | Forms/tables blueprint | BP-003, BP-005, BP-006, BP-007, BP-010, BP-012 |
| [DF-033 View Architecture](33-view-architecture-and-viewsets-blueprint.md) | Master view architecture blueprint | BP-001 and cross-cutting design |\n| [DF-034 Adapter Integration](34-adapter-integration-and-execution-plan.md) | Django request/response, API, HTTPX and Rust adapter contracts and execution backlog | BP-005, BP-008, BP-011, BP-013, BP-014 |

## 4. Delivery waves

### Wave A — Stabilize contracts (P0)
1. Inventory all view surfaces, routes, templates, actions, imports and tests.
2. Define canonical request context, action metadata, response modes and errors.
3. Fix form binding, form instance identity, safe rendering and table pagination.
4. Establish a Django-only import/install test matrix and isolate optional imports.
5. Capture latency, query count, payload size, memory and startup baselines.

Exit gate: no undocumented duplicate view/action contract; public imports tested;
base install works without optional extras; correctness tests and baseline
reports exist.

### Wave B — Compose view types (P1)
1. Define a generic view/action contract without replacing Django CBVs.
2. Adapt UI Viewset, ModelViewset, API Viewset, function views and components.
3. Add action metadata, method/permission/response contracts.
4. Add validated filters, ordering and database pagination.
5. Add plugin hooks for lifecycle, renderers, attributes and actions.

Exit gate: the same business action can be exposed through supported adapters
with consistent authorization, validation and response semantics.

### Wave C — Workflows and graphs (P1/P2)
1. Compose ordered workflow nodes from registered handlers.
2. Support explicit order and dependency edges with cycle detection.
3. Export graph representations and custom graph adapters.
4. Integrate forms and tables as workflow entry points.
5. Generate a read-only ERD and protected architecture explorer.

Exit gate: deterministic execution, rollback behavior, permission checks,
traceable node results and graph validation.

### Wave D — Developer experience (P2)
1. Expand Designer scaffolds for views, viewsets, actions and workflows.
2. Generate complete HTML template examples and attribute metadata.
3. Add plugin recipes and custom adapter examples.
4. Publish migration and upgrade guidance.

Exit gate: generated code validates and remains a draft; no unsafe automatic
project-file writes.

### Wave E — Optimize and optional runtimes (P1/P3)
1. Compare baseline and post-change results.
2. Optimize measured bottlenecks only.
3. Add cache policies and query instrumentation where evidence supports them.
4. Evaluate Rust runtime/client adapters independently.
5. Keep Python/Django fallback as the compatibility baseline.

Exit gate: measured benefit, no material correctness/security regression and a
documented fallback.

## 5. Cross-blueprint dependency graph

~~~mermaid
flowchart TD
 BP000[BP-000 Registry] --> BP001[BP-001 View Architecture]
 BP001 --> BP002[BP-002 Interaction Inventory]
 BP001 --> BP004[BP-004 Request and Response]
 BP002 --> BP003[BP-003 Forms Tables HTML IO]
 BP001 --> BP005[BP-005 Plugin Adapters]
 BP004 --> BP005
 BP001 --> BP007[BP-007 Query and Pagination]
 BP003 --> BP007
 BP004 --> BP008[BP-008 OpenAPI and API Viewsets]
 BP007 --> BP008
 BP005 --> BP006[BP-006 Workflow Engine]
 BP001 --> BP006
 BP006 --> BP009[BP-009 ERD and Explorer]
 BP003 --> BP010[BP-010 Designer]
 BP005 --> BP010
 BP001 --> BP011[BP-011 Django-only Core]
 BP001 --> BP012[BP-012 Performance]
 BP003 --> BP012
 BP007 --> BP012
 BP008 --> BP012
 BP004 --> BP014[BP-014 Adapter Contracts]\n BP005 --> BP014\n BP011 --> BP014\n BP014 --> BP013[BP-013 Rust Runtime]
~~~

## 6. Definition of done

Every blueprint must include scope/non-goals, current source paths, APIs to
preserve, proposed APIs, dependencies, migration strategy, security review,
tests, packaging checks, benchmark plan where relevant, documentation updates,
acceptance criteria and explicit out-of-scope items.

## 7. Performance claims policy

Do not add percentages across overlapping optimizations. Database time,
template CPU, network bytes, startup footprint and cache-hit latency are
different dimensions. Workflow orchestration can add overhead. Rust does not
make Python business logic or ORM queries faster automatically.

DF-033 defines conditional estimates and the measurement protocol. Report
latency, throughput, DB time/query count, response bytes, memory and startup
separately.

## 8. Change management

- Register new blueprint IDs here before implementation.
- Keep IDs stable if filenames change.
- Update this registry and affected cross-links in the same documentation PR.
- Keep shipped API references separate from future-state blueprints.
- Update implementation status only from merged code and passing CI.
- Record benchmark numbers only with environment, commit, repetitions and raw data.
