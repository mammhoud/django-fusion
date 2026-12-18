# View, Viewset, Action and Workflow Architecture Blueprint — DF-033

> Status: Architecture blueprint; not an implementation claim.
> Repository: mammhoud/django-fusion, branch generic.
> Parent: [Blueprint Registry](BLUEPRINTS.md).
> Primary blueprint ID: BP-001. Related IDs: BP-002 through BP-013.

## 1. Goals

1. Integrate function views, Django CBVs, generic CRUD views, RoutableComponents,
   FragmentComponents, UI Viewsets, ModelViewsets, API viewsets and custom views.
2. Support declarative and imperative configuration without forcing one style.
3. Make actions first-class: HTTP method, route, permission, validation,
   transaction, workflow, response and client attributes.
4. Support full HTML, fragments, JSON, redirects, files, streaming and SSE.
5. Connect plugins and workflows without duplicate registries.
6. Represent routes, views, actions, components, templates and workflow nodes
   as inspectable graphs.
7. Keep Django request lifecycle, ORM, middleware and security authoritative.
8. Preserve optional dependency boundaries.

## 2. Current implementation inventory

| Existing surface | Current role | Integration concern |
|---|---|---|
| routes.core.base.Viewset, Route, route() | Declarative non-model routes | Preserve route registration and naming |
| routes.models.base.BaseModelViewset | Model-oriented viewset base | Generic model capabilities and mixin composition |
| routes.models.crud.ModelViewset | CRUD route generation | Preserve route names, templates and overrides |
| CRUD mixins | Pick-and-mix CRUD actions | Consistent action metadata and method semantics |
| RoutableComponent | Route-aware component/view | HTML/component lifecycle and fragments |
| FragmentComponent | Fragment identity and data/render modes | Stable fragment_name and response contract |
| fragments.views and fragments.generic | Generic Django CBVs and helpers | Avoid overlap with route/model viewsets |
| fragments.forms and fragments.tables | Form and table views/mixins | Correctness and request/response integration |
| fusion_view / dual_mode | Function-view HTML/data adapter | Share canonical response contract |
| plugins.apis.viewsets.FusionApiViewset | Declarative JSON model CRUD | API field allowlists, tenant scoping and serialization |
| plugins.apis.views.APISViewMixin | API plugin response adapter | Keep optional adapter isolated |
| routes.rendering.render_mode | Canonical render-mode resolution | Single source of truth |
| routes.rendering.renderers | JSON and fragment response helpers | Consolidate error/status mapping |
| plugins.catalog / registry / manager | Plugin catalog and lifecycle | Extend hooks; no second plugin manager |
| fragments.viewsets | Wagtail SnippetViewSet adapter | Treat as optional Wagtail integration |

### Important distinction

There are two Viewset families:

- UI route viewsets: routes.core.base.Viewset, routes.models.base.BaseModelViewset
  and routes.models.crud.ModelViewset.
- API resource viewsets: plugins.apis.viewsets.FusionApiViewset.

The API viewset has API-specific projection, write allowlists, tenant scoping,
filtering and serialization. It is not a drop-in subclass of the UI Viewset.
Share metadata and action contracts, not inheritance.

The fragments.viewsets module is a Wagtail SnippetViewSet adapter, not the
generic Viewset base.

## 3. Target architecture: one contract, multiple adapters

~~~mermaid
flowchart TB
 Consumer[Consumer project] --> Registry[Route and View Registry]
 Registry --> Contract[Canonical View and Action Contract]
 Contract --> Dispatch[Django Request Dispatcher]
 Dispatch --> Auth[Authentication and Authorization]
 Auth --> Action[Action Resolver]
 Action --> Workflow[Optional Workflow Runner]
 Workflow --> Handler[Registered Handler or Django View]
 Handler --> Query[Query and Service Layer]
 Handler --> Response[Response Negotiator]
 Response --> HTML[Full HTML]
 Response --> Fragment[HTMX or Unpoly Fragment]
 Response --> JSON[JSON and API]
 Response --> Stream[Streaming and SSE]
 Response --> File[File and CSV]
 Templates[HTML Templates and Components] --> HTML
 Templates --> Fragment
 Client[HTMX and Alpine] <--> Fragment
 Plugin[Plugins and Adapters] -. extend .-> Registry
 Plugin -. hooks .-> Action
 Plugin -. renderers .-> Response
~~~

The contract describes what a view/action does. It does not dictate whether
the implementation is a function, CBV, component, UI viewset or API viewset.
Adapters translate the contract into each existing execution model. Django URL
patterns remain the actual dispatch authority.

## 4. View implementation options

| Option | Best use | Advantages | Trade-offs | Recommendation |
|---|---|---|---|---|
| Plain Django function view | Small one-off endpoints | Explicit, low abstraction | Repeated auth/response glue | Keep; provide adapter |
| Django CBV / generic CBV | Conventional pages and CRUD | Native lifecycle and ecosystem | Mixin composition can be opaque | Primary compatibility surface |
| RoutableComponent / FragmentComponent | Component-driven pages | Stable identity and render modes | Must avoid duplicate generic CBVs | First-class UI adapter |
| Declarative UI Viewset | Group routes/actions | Discoverable route map | Preserve route generation | First-class route adapter |
| ModelViewset | Standard model CRUD | Fast scaffold | Strict field/permission defaults needed | First-class CRUD adapter |
| FusionApiViewset | JSON resource CRUD | Field allowlists and tenant scoping | API concerns differ from UI | API adapter |
| Custom class/function handler | Non-standard behavior | Maximum flexibility | Must declare metadata | Support by registration |
| Graph-defined workflow | Multi-step orchestration | Inspectable and reorderable | Runtime overhead/complexity | Add after action contract |

Do not create one UniversalView that conditionally behaves as CBV, API viewset,
component, form, table and workflow. It creates inheritance and MRO hazards.
Use protocols, metadata and adapters.

## 5. Canonical view/action metadata

Proposed contract names, not existing public classes:

~~~python
from dataclasses import dataclass, field
from typing import Any, Literal

@dataclass(frozen=True)
class ActionSpec:
    """Describe an executable view action without embedding business logic."""

    name: str
    handler: str
    methods: tuple[str, ...] = ("GET",)
    route: str | None = None
    permission: str | None = None
    input_schema: str | None = None
    output_schema: str | None = None
    response_modes: tuple[str, ...] = ("html",)
    workflow: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)
    idempotent: bool = False
    transaction: Literal["none", "atomic"] = "none"


@dataclass(frozen=True)
class ViewSpec:
    """Describe a view and the adapters that can execute it."""

    name: str
    implementation: str
    adapter: Literal[
        "function", "django_cbv", "component", "viewset",
        "model_viewset", "api_viewset", "custom"
    ]
    actions: tuple[ActionSpec, ...] = ()
    template: str | None = None
    fragment_name: str | None = None
    response_modes: tuple[str, ...] = ("html",)
    plugins: tuple[str, ...] = ()
~~~

Implementation rules:

- Prefer immutable specs and validate at registration.
- Resolve handler paths lazily to avoid importing optional adapters at startup.
- Use Django URL patterns as actual dispatch authority.
- Registry/graph is introspection and composition, not a second URL resolver.
- Use stable explicit IDs, not Python object IDs.
- Keep runtime config separate from per-request mutable state.
- Store JSON-compatible metadata in serializable graphs.

Every action should declare stable name/route, allowed methods, authentication,
permission and object scope, input validation, transaction/idempotency,
response modes/status mapping, optional workflow, client attributes/target,
and audit classification.

Client attributes must never grant permissions or select arbitrary handlers.

## 6. Request, response and full I/O contract

Normalize request context once:

- request, user, session and tenant/site context;
- route/view/action identifiers;
- path parameters and validated query parameters;
- parsed form/body data and uploaded files;
- negotiated client mode: normal, HTMX, Unpoly or JSON;
- correlation/request ID and locale;
- resolved plugin capabilities.

Do not eagerly parse request bodies in ways that break streaming uploads or
Django semantics. Query parameters and body data remain distinct.

~~~mermaid
flowchart LR
 Request[Incoming request] --> Resolve[Resolve view and action]
 Resolve --> Validate[Auth, permission and input validation]
 Validate --> Execute[Handler or workflow]
 Execute --> Negotiate[Response negotiator]
 Negotiate --> Full[Full HTML]
 Negotiate --> Partial[Fragment HTML]
 Negotiate --> Data[JSON]
 Negotiate --> Redirect[Redirect]
 Negotiate --> Stream[Streaming and SSE]
 Negotiate --> Download[File and CSV]
 Negotiate --> Error[Typed error]
~~~

| Response | Browser | HTMX | API client |
|---|---|---|---|
| Full HTML | Normal page | Explicit full-page fallback | Not applicable |
| Fragment HTML | Optional fragment route | Targeted swap | Not applicable |
| JSON | Explicit data client | Only when negotiated | Primary |
| Redirect | PRG/navigation | Documented HX redirect behavior | 3xx semantics |
| Validation errors | Bound form HTML | Bound form fragment | Structured field errors |
| File/CSV | Download | Documented navigation/download | Binary response |
| Streaming/SSE | Event stream | SSE client | Event-stream client |
| 403/404/405/409/422/429/500 | Consistent error page | Stable fragment/error policy | Stable JSON error schema |

Do not force the same response envelope on every content type. A redirect is
not a JSON payload, and invalid form data is not a successful empty response.

Continue using routes.rendering.render_mode as the single render-mode resolver.
Test precedence: force render, force data, explicit request header, explicit
session preference, per-view default, project setting. Add Accept/Content-Type
negotiation as a separate documented layer. An HTMX header must not silently
force JSON.

## 7. Routing and Viewset integration strategies

### Option A — Metadata adapters (recommended)

Keep existing classes and add adapters that expose ViewSpec and ActionSpec.

- UI Viewset adapter reads existing Route declarations and generated patterns.
- ModelViewset adapter exposes CRUD actions and template conventions.
- Component adapter exposes fragment identity and render modes.
- API Viewset adapter exposes resource actions and schema/field allowlists.
- Function/CBV adapter uses decorators or class attributes.
- Custom adapter implements a small protocol.

Pros: lowest migration risk, no forced inheritance, incremental rollout.

### Option B — Composition-based FusionView

Introduce a composed runtime object containing a Django handler, action map,
render policy, permission policy and optional workflow.

Pros: shared lifecycle and easier tooling.
Cons: larger migration surface and potentially less transparent Django debugging.

### Option C — Declarative graph-first routing

Declare routes/actions/workflow nodes as a graph, validate it, then compile to
Django URL patterns and handlers.

Pros: visualization, generation and orchestration.
Cons: highest complexity and possible loss of static Django conventions.

Decision: implement A first. Use B only where composition reduces repeated
logic. Keep C opt-in for advanced projects, not the only route definition.

## 8. Workflow graph and custom graph support

Workflow nodes: authorize, validate, query, transform, call_handler, form_bind,
form_save, emit_event, render and respond.

Two execution modes:

1. Ordered pipeline: stable integer order.
2. Dependency DAG: a node runs after all depends_on nodes succeed.

When both are present, order is the deterministic tie-breaker among ready
nodes. Validate unknown dependencies, duplicate IDs, cycles, unreachable
nodes and invalid transitions before execution.

~~~mermaid
flowchart TD
 Start[Action entry] --> Auth[Authorize]
 Auth --> Input[Parse and validate]
 Input --> Query[Query or service]
 Query --> Branch{Condition}
 Branch -->|valid| Mutate[Atomic mutation]
 Branch -->|read-only| Render[Render output]
 Mutate --> Commit[Commit transaction]
 Commit --> Event[on_commit event]
 Event --> Render
 Render --> Respond[Negotiate response]
 Branch -->|invalid| Error[Typed validation error]
 Error --> Respond
~~~

Custom graph plugins may provide schema validators, node registries, exporters
(Mermaid/DOT/JSON) and editor UI. Runtime executes registered Python handlers
only. Never evaluate arbitrary Python, import paths, template expressions or
JavaScript from a graph.

Execution guarantees: deterministic order, bounded nodes/time, retries only
for idempotent nodes, idempotency keys for external mutations, explicit
transaction boundaries, on_commit for external side effects, trace IDs and
per-node timings. Never silently retry partially completed non-idempotent work.

## 9. Plugin integration

The project already has PluginSpec catalog, registry, manager and Pluggy hooks.
Extend these rather than creating a second plugin API.

Proposed hook families (not current registered hooks):

| Family | Purpose |
|---|---|
| views.register_adapters | Custom view implementation adapters |
| views.register_actions | Named action handlers |
| views.resolve_policy | Permission policy providers |
| views.request_context | Validated request context |
| views.response_renderers | Response modes/renderers |
| forms.field_renderers | Bound field rendering |
| tables.column_renderers | Typed table columns |
| workflows.register_nodes | Workflow node handlers |
| graphs.exporters | Mermaid, DOT and JSON export |
| openapi.operation_metadata | OpenAPI operation metadata |

Define signatures, ordering, sync/async semantics and failure behavior before
publishing hooks. Optional imports occur on plugin activation, not base import.
Unavailable plugins are reported clearly. Plugins cannot weaken core auth,
CSRF or object permissions. Plugin HTML is escaped unless explicitly trusted.

## 10. HTML, HTMX and Alpine attributes

Represent attributes as structured metadata and render through an allowlisted,
escaped renderer. Never accept a raw concatenated HTML string.

| Metadata | Example | Owner |
|---|---|---|
| Native HTML | method, action, name, required | Django widget/template |
| Accessibility | aria-label, aria-expanded | Component/field renderer |
| HTMX | hx-post, hx-target, hx-swap, hx-sync | Server endpoint + HTMX |
| Alpine | x-data, x-show, @click, :class | Local browser state |
| Stable hooks | data-action, data-view, data-testid | Component/action contract |

Native submission remains usable without JS. CSRF and authorization remain
server-enforced. Action attributes derive from registered routes. Alpine owns
local state; HTMX owns server requests. Swapped fragments must not leak event
listeners. Attribute names/values are validated and escaped.

See [DF-032](32-custom-forms-and-tables.md) for form/table specifics and
[DF-025](25-htmx-alpine-workflows-erd.md) for interaction inventory.

## 11. Graph model and ERD

~~~mermaid
erDiagram
 VIEW_SPEC ||--o{ ACTION_SPEC : exposes
 ACTION_SPEC ||--o{ ACTION_ATTRIBUTE : declares
 ACTION_SPEC ||--o| WORKFLOW_SPEC : invokes
 ACTION_SPEC }o--o{ PLUGIN_SPEC : extends
 WORKFLOW_SPEC ||--|{ WORKFLOW_NODE : contains
 WORKFLOW_NODE }o--o{ WORKFLOW_NODE : depends_on
 VIEW_SPEC }o--o{ COMPONENT_SPEC : renders
 COMPONENT_SPEC }o--o{ TEMPLATE_SPEC : resolves
 ACTION_SPEC }o--o{ RESPONSE_SPEC : supports
 VIEW_SPEC ||--o{ ROUTE_SPEC : maps
 WORKFLOW_SPEC ||--o{ WORKFLOW_RUN : executes
 WORKFLOW_RUN ||--|{ NODE_RUN : records
~~~

These are conceptual metadata entities. Do not create database tables merely
to visualize static Python declarations. Begin with a read-only in-memory
graph; persist workflow definitions only if runtime editing/versioning becomes
a real requirement.

Graph fields: id, kind, name, source_path, adapter, route_name, methods,
response_modes, plugin_requirements, template_paths, fragment_name,
permission_policy, workflow_id, depends_on, attributes and status.

## 12. Implementation sequence and priority

| Phase | Priority | Work | Dependency | Exit criteria |
|---|---|---|---|---|
| 0 Inventory | P0 | Scan views, routes, templates, actions, imports and tests | — | Machine-readable inventory |
| 1 Contract | P0 | ViewSpec, ActionSpec, request/response/error contract | 0 | Contract tests cover modes |
| 2 Adapters | P0 | Expose UI/API/function/component views through metadata | 1 | No route/import regression |
| 3 Security | P0 | Authorization, methods and validation boundaries | 1–2 | Permission matrix passes |
| 4 Query layer | P1 | Validated filters/order/pagination, preserve QuerySets | 1–2 | DB pagination and bounded queries |
| 5 Plugins | P1 | Adapter/renderer/node hooks | 1–2 | Missing extras do not break base |
| 6 Workflow | P1 | Ordered pipeline and DAG executor | 1,3,5 | Cycle, transaction and determinism tests |
| 7 Graphs | P2 | Export route/action/component/workflow graph | 1–6 | Stable reproducible graph |
| 8 Designer | P2 | Generate views/viewsets/actions/templates/graphs | 2,5,7 | Generated examples validate |
| 9 Performance | P1 | Baseline and compare adapter paths | 0–8 | Reproducible reports |
| 10 Docs/release | P0 | Update DF-005/008/019/025/032 and upgrade docs | All | Docs match tested implementation |

## 13. Timeline options

Assumptions: stable codebase, CI access and dedicated reviewer. Estimates are
not calendar commitments.

| Option | Team | Duration | Scope |
|---|---|---:|---|
| A Conservative | 1 engineer + part-time reviewer | 12–16 weeks | Contracts, adapters, correctness, core workflows; graph editor deferred |
| B Balanced (recommended) | 2 engineers + shared QA/reviewer | 8–11 weeks | Full adapters, workflows, query contract, graph export, Designer scaffolds |
| C Accelerated | 3 engineers + QA/architect | 5–7 weeks | Parallel inventory, adapters and UI; higher integration/rework risk |

~~~mermaid
gantt
 title Balanced delivery estimate
 dateFormat YYYY-MM-DD
 axisFormat %b %d
 section Foundations
 Inventory and baseline :a1, 2027-01-04, 1w
 View/action contract :a2, after a1, 1w
 section Integration
 Adapter layer and security :b1, after a2, 2w
 Query/filter/pagination :b2, after a2, 2w
 Plugin extension contracts :b3, after a2, 2w
 section Orchestration
 Workflow executor :c1, after b1, 2w
 Graph export and ERD :c2, after c1, 1w
 section Delivery
 Designer, docs and QA :d1, after c2, 2w
 Performance comparison :d2, after b2, 2w
~~~

The start date is illustrative and must be replaced by the approved kickoff.

## 14. Performance estimates and measurement

The percentages below are conditional engineering hypotheses, not measured
results or guarantees. They apply only when the named bottleneck exists.

| Optimization | Possible effect on affected path | Condition |
|---|---:|---|
| DB pagination vs materializing all rows | 20–70% lower list query/serialization time | Current path loads unused rows |
| Eliminate duplicate QuerySet/form/context construction | 5–25% lower view work | Duplicate evaluation is material |
| select_related/prefetch_related and N+1 removal | 20–80% lower DB time on affected endpoints | N+1 exists |
| HTMX fragment vs full-page transfer | 20–70% fewer response bytes | Fragment excludes substantial layout |
| Permission-safe read caching | 30–90% lower p95 on cache hits | High hit rate and correct invalidation |
| Lazy optional imports | 5–20% lower startup/import footprint | Heavy imports are on common path |
| Route/metadata caching | 1–5% lower dispatch overhead | Resolution cost is measurable |
| Workflow engine | May add 1–8% overhead for simple actions | Dispatch/tracing cost |

These effects overlap and must not be summed. Network payload reduction is not
server CPU improvement. Cache-hit latency is not cold-request latency.
Workflow orchestration may add overhead.

### Whole-project planning range

Until baseline and target hardware are measured:

- Typical whole-project request latency: 5–20% lower after correctness, query
  and rendering optimizations, if those bottlenecks exist.
- Targeted list/detail endpoints: 15–40% lower p95 is plausible when unbounded
  materialization, N+1 or duplicate evaluation is verified.
- HTMX transfer: 20–70% fewer bytes on suitable partial responses.
- Startup/import footprint: 5–20% improvement is possible after isolating
  heavy optional dependencies.
- Throughput: no project-wide percentage until load tests identify CPU, DB and
  worker saturation.

An already optimized project may see near-zero improvement. External API-bound
workloads will not be fixed by view metadata or graphs. No aggregate percentage
is defensible before measuring.

### Required report

Capture p50/p95/p99 by adapter and response mode, requests/second, error rate,
DB query count/time/rows, transaction duration, response bytes, CPU, RSS,
startup/import time, cache hit/miss ratio, and workflow node timings.

Store raw results with commit SHA, Python/Django/DB versions, hardware, worker
count, concurrency, warm-up and repetitions.

Provisional acceptance budgets:
- no more than 5% p95 regression on unchanged representative views;
- no new N+1 patterns;
- pagination does not materialize rows outside the requested page;
- fragment response smaller than equivalent full page on representative screens;
- simple workflow overhead below 10% p95 for 3–5 lightweight nodes unless
  explicitly accepted;
- no correctness/security regression.

## 15. Risks and non-goals

- Do not merge UI and API viewsets into one inheritance tree.
- Do not let a graph replace Django URL dispatch or middleware.
- Do not execute user-supplied Python, templates or JavaScript in workflows.
- Do not create duplicate plugin or route registries.
- Do not persist graph models before runtime editing is required.
- Do not make Rust mandatory.
- Do not claim performance gains without reproducible results.
- Do not remove public imports without a migration plan.

## 16. Cross-blueprint links

- [BP-000 Blueprint Registry](BLUEPRINTS.md)
- [BP-002 HTMX/Alpine workflows — DF-025](25-htmx-alpine-workflows-erd.md)
- [BP-003 Forms/Tables/HTML I/O — DF-032](32-custom-forms-and-tables.md)
- [BP-008 OpenAPI and filtering — DF-019](19-openapi-and-filtering.md)
- [BP-011 Django-only dependencies — DF-025](25-htmx-alpine-workflows-erd.md)
- [BP-012 Performance report blueprints — DF-025](25-htmx-alpine-workflows-erd.md)
- [BP-013 Rust adapters — DF-024](24-rust-http-adapter.md)

## 17. Source paths for implementation audit

- src/django_fusion/routes/core/base.py
- src/django_fusion/routes/models/base.py
- src/django_fusion/routes/models/crud.py
- src/django_fusion/routes/components/routable.py
- src/django_fusion/routes/components/fragments.py
- src/django_fusion/routes/components/dual_mode.py
- src/django_fusion/routes/rendering/decorators.py
- src/django_fusion/routes/rendering/render_mode.py
- src/django_fusion/routes/rendering/renderers.py
- src/django_fusion/fragments/views.py
- src/django_fusion/fragments/viewsets.py (Wagtail SnippetViewSet adapter)
- src/django_fusion/fragments/forms/
- src/django_fusion/fragments/tables/
- src/django_fusion/plugins/apis/views.py
- src/django_fusion/plugins/apis/viewsets.py
- src/django_fusion/plugins/catalog.py
- src/django_fusion/plugins/hookspecs.py
- src/django_fusion/plugins/manager.py
- tests/test_routes_*, tests/test_apis_*, tests/test_form_*,
  tests/test_documented_import_paths.py
