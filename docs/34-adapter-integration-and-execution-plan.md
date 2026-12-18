# Django Fusion Adapter Integration and Master Execution Plan

> Document ID: DF-034  
> Repository: mammhoud/django-fusion  
> Branch: generic  
> Status: Master implementation blueprint; this document does not claim runtime work is complete.

## 1. Mission and scope

DF-034 consolidates the adapter and integration work discussed in the latest planning sessions. It defines a coherent target architecture, a dependency-ordered implementation backlog, a blueprint governance model, architecture diagrams, a conceptual ERD, acceptance gates and performance validation.

It covers:
- UI views, viewsets, components, fragments and actions.
- API routes, resource viewsets, validation, schemas and OpenAPI.
- Django request/response adapters.
- Custom forms, tables, full HTML I/O, HTMX and Alpine attributes.
- Plugin contracts and deterministic workflow execution.
- Querysets, filtering, sorting and database pagination.
- Component/action/workflow graphs, ERD and Designer generation.
- Django-only core and optional dependency isolation.
- django-bolt deprecation and complete removal.
- Requests-inspired outbound HTTP client with HTTPX and optional Rust backend.
- Optional Rust inbound HTTP/ASGI server.
- Performance baselines, benchmark reports, packaging and release.

Related plans:
- [Blueprint Registry](BLUEPRINTS.md)
- [DF-024 Rust HTTP Server and Client](24-rust-http-adapter.md)
- [DF-025 HTMX, Alpine and Workflows](25-htmx-alpine-workflows-erd.md)
- [DF-032 Custom Forms and Tables](32-custom-forms-and-tables.md)
- [DF-033 View Architecture and Viewsets](33-view-architecture-and-viewsets-blueprint.md)
- [DF-019 OpenAPI and Filtering](19-openapi-and-filtering.md)

## 2. Architecture decisions that must remain stable

1. **Adapters, not a universal base class.** Use small adapters around explicit contracts. Do not create one UniversalView or a huge inheritance tree.
2. **Django remains the application authority.** Django owns URL resolution, middleware, auth, sessions, CSRF, ORM, transactions, uploads, Wagtail and business logic.
3. **Separate adapter families.** UI Viewsets, API Viewsets, Wagtail SnippetViewSet integration, request/response conversion, outbound HTTP clients and ASGI servers have different lifecycles.
4. **Shared metadata, independent implementations.** Adapters may share ViewSpec, ActionSpec, capability metadata, validation utilities and plugin hooks without sharing a single runtime.
5. **Django URL patterns remain dispatch authority.** Registries and graphs support discovery, validation, documentation and generation; they do not replace Django's resolver.
6. **Native Django first.** The core package must work without optional frontend, Wagtail, HTTP or Rust extras where those integrations are not required.
7. **Bolt-free package.** django-bolt is deprecated as an integration target and must be removed from django-fusion source, extras, lockfiles, imports, exports, tests, docs and CI. No compatibility shim or runtime dependency remains inside django-fusion.
8. **Rust is optional.** The Python/Django and HTTPX paths remain portable fallbacks and correctness baselines.
9. **No performance claims without evidence.** Every percentage is a hypothesis until measured on the same workload and environment.

## 3. Current implementation inventory to verify before editing

The following paths and concepts were identified in the planning context. Phase 0 must re-fetch and inspect the actual branch before implementation; this list is not a substitute for a source audit.

| Area | Known implementation surface | Planned treatment |
|---|---|---|
| UI routing | routes.core.base.Viewset, Route, route() | Preserve and formalize adapter contract |
| Model UI | routes.models.base.BaseModelViewset; routes.models.crud.ModelViewset | Preserve public behavior; share metadata through composition |
| Components | RoutableComponent, FragmentComponent, fusion_view / dual-mode | Adapt through view/action metadata |
| Rendering | render_mode, renderers, rendering decorators | Formal response negotiation contract |
| Fragments | fragments.views, fragments.generic | Preserve fragment response behavior |
| Forms and tables | fragments.forms, fragments.tables | Complete custom rendering, binding, HTML I/O and pagination |
| Wagtail | fragments.viewsets | Keep as a Wagtail SnippetViewSet adapter, not generic UI Viewset |
| API | plugins.apis.viewsets.FusionApiViewset; plugins.apis.views.APISViewMixin | Preserve API resource semantics; remove Bolt coupling |
| Plugins | catalog, registry, manager, Pluggy hooks | Extend existing system; no second registry |
| Assets | asset stacks, Tailwind and page/layout selection docs | Integrate per-view asset requirements and avoid global payload bloat |
| Designer | existing Designer/MCP surfaces | Generate validated drafts from metadata and graph |
| HTTP | planned client/server adapters in DF-024 | Implement separate inbound/outbound contracts |

Audit tests, public imports, dependency extras, settings, migrations, lockfiles, packaging metadata and CI references. Do not assume that a documented symbol exists or that an old integration can be removed without a compatibility review.

## 4. Adapter taxonomy and ownership

| Adapter | Direction | Responsibility | Must not own |
|---|---|---|---|
| UI View adapter | Django inbound | Compile UI ViewSpec and actions into Django routes/views | API schema lifecycle or transport sockets |
| Model UI adapter | Django inbound | Adapt ModelViewset CRUD behavior and queryset policy | API serialization by default |
| Component/fragment adapter | Django inbound/render | Resolve component and fragment response modes | Django URL resolver replacement |
| Wagtail adapter | Admin integration | Adapt Wagtail SnippetViewSet configuration | Generic UI Viewset inheritance |
| API route/resource adapter | Django inbound | Parse, validate, authorize, serialize, document API actions | Rust server lifecycle |
| DjangoRequestAdapter | Request boundary | Create a bounded, explicit request context from HttpRequest/ASGI data | Authentication policy, ORM or routing |
| DjangoResponseAdapter | Response boundary | Convert typed response contracts to Django responses | Outbound connection pools |
| Forms/tables adapters | Render/input | Bind, validate and render forms/tables with HTML and fragment modes | Client-side authorization |
| Workflow adapter | Application orchestration | Execute registered, typed nodes in deterministic order | Arbitrary Python/JS execution |
| HTTP client facade | Outbound | Stable Python API for external HTTP requests | Inbound request lifecycle |
| HTTPX backend | Outbound transport | Portable Python transport implementation | Public API semantics |
| Rust client backend | Outbound transport | Optional reqwest/Tokio implementation of same client contract | Django auth, ORM or business logic |
| Rust ASGI server | Inbound transport | Optional HTTP socket server that drives ASGI | Django application semantics |

### 4.1 Adapter registration rules

- Adapter IDs are stable and unique.
- Capabilities are declared, validated and inspectable.
- Adapter selection is deterministic. Ambiguous matches fail during startup/configuration.
- Sync/async support is explicit.
- Optional imports occur only when an adapter is enabled.
- Failures are normalized without leaking credentials or hiding useful causes.
- Plugins can add adapters but cannot weaken authorization, CSRF or core security policy.
- Adapters must expose health/diagnostic metadata without exposing secrets.

## 5. Shared metadata contract

The following is a design sketch, not a committed public API. Final names and locations must be chosen after Phase 0.

~~~python
from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol


@dataclass(frozen=True)
class AdapterCapabilities:
    """Describe supported methods, response modes and execution features."""

    methods: frozenset[str] = frozenset()
    response_modes: frozenset[str] = frozenset()
    supports_streaming: bool = False
    supports_async: bool = False


@dataclass(frozen=True)
class AdapterSpec:
    """Identify an adapter and declare its supported capabilities."""

    name: str
    version: str
    kind: str
    capabilities: AdapterCapabilities
    options: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ViewSpec:
    """Describe a view independently of its host adapter."""

    name: str
    adapter: str
    route_name: str
    methods: frozenset[str]
    response_modes: frozenset[str]
    actions: tuple[str, ...] = ()


@dataclass(frozen=True)
class ActionSpec:
    """Declare an action's input, policy and response contract."""

    name: str
    methods: frozenset[str]
    permission: str | None = None
    input_schema: str | None = None
    response_mode: str = "html"
    workflow: str | None = None


class ViewAdapter(Protocol):
    """Compile view metadata into host-framework route and handler objects."""

    def supports(self, spec: ViewSpec) -> bool:
        """Return whether this adapter supports the supplied view."""
        ...

    def compile(self, spec: ViewSpec) -> Any:
        """Compile the view specification into host-framework objects."""
        ...
~~~

Contract constraints:
- Keep metadata declarative and serializable.
- Resolve handlers from registered Python callables, not arbitrary import strings.
- Do not evaluate Python, template code, SQL or JavaScript from metadata.
- Validate methods, response modes, attributes and permissions before route registration.
- Keep runtime-only objects such as QuerySets, HttpRequest and file handles out of persisted graph metadata.

## 6. Request, response and HTML I/O contracts

### 6.1 Request context

Normalize only what the endpoint needs: method, path, route identity, query parameters, validated headers, content type, bounded body metadata, request ID, principal reference and trace context.

Preserve the original HttpRequest for trusted in-process Django handlers where necessary. Do not eagerly read large bodies or uploads. Do not log cookies, authorization headers, secrets or full sensitive URLs.

### 6.2 Response variants

Support typed response variants for:
- Full HTML page.
- HTML fragment.
- JSON/API payload.
- Redirect.
- Validation and permission errors.
- File/download response.
- Streaming response and SSE where explicitly supported.

Each response declares status, content type, headers and body/stream behavior. Validate headers and status. Strip hop-by-hop headers. Ensure streaming iterators are closed on completion, failure and cancellation.

### 6.3 HTML and browser attributes

Use structured, allowlisted attribute metadata instead of concatenated raw HTML strings.

| Attribute family | Examples | Ownership |
|---|---|---|
| Native HTML | method, action, name, required, autocomplete | Django widget/template |
| Accessibility | aria-label, aria-describedby, aria-expanded | Component/field renderer |
| HTMX | hx-get, hx-post, hx-target, hx-swap, hx-sync | Registered server action and HTMX |
| Alpine | x-data, x-show, @click, :class | Local browser state |
| Stable hooks | data-action, data-view, data-testid | Shared view/action metadata |

Rules:
- Native HTML form submission must remain functional without JavaScript where practical.
- CSRF and authorization are enforced server-side.
- HTMX URLs derive from registered Django routes, not user-supplied arbitrary URLs.
- Alpine owns local UI state; HTMX owns server round-trips.
- Escape attribute values and HTML by default.
- Allow only documented attributes/directives and safe value types.
- Reinitialize or clean up client behavior after fragment swaps without duplicate event listeners.
- Never treat a hidden button or disabled client control as an authorization boundary.

See DF-032 for detailed form/table implementation requirements and DF-025 for interaction workflows.

## 7. Forms and tables work package

Forms:
- Support Django Form and ModelForm as the source of truth for validation.
- Define field, widget, bound/unbound, initial data, prefix and formset identity rules.
- Support custom field renderers and reusable form layouts.
- Support full-page and HTMX fragment submission with consistent validation errors.
- Preserve non-JavaScript submission and CSRF.
- Support file uploads with explicit size/type constraints and streaming-safe handling.
- Expose safe structured attributes for HTML, HTMX and Alpine.
- Integrate plugin renderers without allowing them to bypass validation.
- Define success/error response contracts and idempotency for repeated submissions.

Tables:
- Support native Django table rendering and optional django-tables2 integration.
- Provide a custom table/column renderer contract.
- Keep sorting/filtering/page state validated and allowlisted.
- Paginate at the database/queryset layer; do not materialize all rows to paginate in Python.
- Use select_related/prefetch_related where measured and appropriate.
- Define empty, loading, error, bulk-action and responsive states.
- Support full-page and fragment rendering with stable row/action identifiers.
- Enforce per-row and bulk-action permissions server-side.
- Test large datasets, invalid page numbers, malicious ordering keys and N+1 regressions.

Exit gate: forms and tables behave consistently in full HTML and fragment modes; validation and permission behavior match; large querysets remain bounded; custom renderers are isolated and testable.

## 8. API framework and Viewset integration

Keep UI and API viewsets distinct while sharing action metadata where appropriate.

API requirements:
- First-party route registration/decorators.
- Typed path, query, header and body parsing.
- Structured validation errors.
- Django authentication and permission adapters.
- Object-level permission enforcement.
- Serialization and content negotiation.
- OpenAPI generation from declared operations and schemas.
- Pagination/filter/search/ordering contract.
- Optional API resource ViewSet/CRUD helpers.
- Async endpoint support only where Django and all invoked dependencies support it.
- Explicit transaction boundaries and safe error mapping.

Do not require every UI Viewset to become an API Viewset. Do not let an API schema imply authorization. The same business service may be called from UI and API actions, but each entry point must declare its own input, permission and response contract.

## 9. Plugin and workflow architecture

Extend the existing PluginSpec catalog, registry, manager and Pluggy hooks. Do not create another plugin system.

Candidate hook families (proposed until signatures are implemented and tested):
- views.register_adapters
- views.register_actions
- views.resolve_policy
- views.request_context
- views.response_renderers
- forms.field_renderers
- tables.column_renderers
- workflows.register_nodes
- graphs.exporters
- openapi.operation_metadata

Define hook signatures, ordering, sync/async semantics, error handling and version compatibility before public release.

Workflow node types may include authorize, validate, query, transform, call_handler, bind_form, save_form, emit_event, render and respond.

Execution requirements:
- Stable ordered pipelines and optional dependency DAG.
- Validate unknown dependencies, duplicate IDs and cycles before execution.
- Deterministic ordering among ready nodes.
- Bounded node count, execution time and payload size.
- Explicit transaction boundaries.
- External side effects only after commit where appropriate.
- Idempotency keys and retry policy for external mutations.
- Trace ID, node timing and safe structured outcomes.
- No arbitrary eval/exec, import-by-user-string or arbitrary JS execution.
- Failure/compensation semantics documented; never silently retry a partially completed non-idempotent operation.

## 10. Query, filtering and pagination

- Keep QuerySets lazy until evaluation is required.
- Validate filter and ordering fields against declared allowlists.
- Use database-level pagination with bounded page sizes.
- Define stable ordering and tie-breakers to avoid duplicate/missing rows between pages.
- Specify behavior for invalid filters, invalid ordering and out-of-range pages.
- Add search backends through explicit adapters.
- Prevent unbounded export/list operations; large exports should stream or run as jobs.
- Add query-count and query-time tests to representative list/detail endpoints.
- Keep API and UI filtering semantics aligned where practical, but do not force identical presentation.

## 11. Graphs, ERD and Designer

The graph model is a read-only projection of registered metadata at first. Do not create database models merely to display static architecture.

Graph nodes:
- ViewSpec, ActionSpec, RouteSpec, AdapterSpec.
- ComponentSpec, TemplateSpec, ResponseSpec.
- PluginSpec, WorkflowSpec, WorkflowNode.
- QuerySpec and SchemaSpec where meaningful.

Graph edges:
- exposes, routes_to, renders, invokes, adapts, requires_plugin, depends_on, returns and validates_with.

Features:
- Export Mermaid, DOT and JSON.
- Validate duplicate IDs, missing references and dependency cycles.
- Show adapter capabilities and optional dependency requirements.
- Generate a conceptual ERD from metadata.
- Provide protected read-only architecture explorer.
- Designer generates draft Python/templates/config from validated metadata.
- Generated changes require review; no silent writes to project files.

## 12. Django-only core and optional dependency isolation

- Audit every import reachable from the package's base import path.
- Separate required Django dependencies from Wagtail, frontend build, API extras, HTTP client and Rust extras.
- Use lazy imports only where they improve optionality without hiding broken installations.
- Define extras and supported dependency matrix.
- Test clean installation with core dependencies only.
- Test each extra independently and in supported combinations.
- Verify docs and documented import paths match installed package contents.
- Build and inspect sdist and wheel metadata.
- Ensure optional plugin absence produces a clear configuration error only when activated.
- Do not remove a dependency simply because it was historically associated with Bolt; first prove no other package code uses it.

## 13. HTTP client and Rust runtime integration

See DF-024 for implementation details. Master-level requirements:

### Outbound client
- Provide a Requests-inspired but intentionally limited Python facade.
- HTTPX is the initial portable backend.
- reqwest + Tokio + PyO3 is an optional native backend implementing the same contract.
- Support explicit client lifecycle, pooling, timeouts, headers, params, JSON/form/raw bodies, bounded responses, redirects/TLS configuration, structured exceptions and streaming.
- No automatic retries for unsafe/non-idempotent requests.
- Keep Python fallback available if the native wheel is missing or unsupported.

### Inbound Rust ASGI server
- Optional Hyper + Tokio server.
- Drive the Django ASGI application; do not reimplement Django.
- Validate HTTP protocol behavior, disconnect/cancellation, backpressure, uploads, streaming, graceful shutdown and bounded concurrency.
- HTTP/1.1 and HTTP/2 support must be proven by conformance tests before advertising.
- WebSockets are a separately gated milestone.
- Standard Python ASGI deployment remains supported.

### django-bolt removal
Remove the integration completely from django-fusion:
- extras and dependency declarations;
- imports, adapters, exports and plugin registrations;
- settings and runtime hooks;
- tests, fixtures and examples;
- lockfiles and build metadata;
- CI workflows and install steps;
- README, docs, API reference and support matrix references.

Replace required API behavior with the first-party API contract. Do not mechanically port private Bolt internals. Verify a clean install and prove no Bolt package or import is required.

## 14. Master blueprint registry and priorities

Blueprint IDs are stable. Status describes implementation evidence, not document existence.

| Order | Blueprint | Priority | Main scope | Depends on |
|---:|---|---|---|---|
| 00 | BP-000 Registry/governance | P0 | Master register, status, release gates | — |
| 01 | BP-001 View/action architecture | P0 | ViewSpec, ActionSpec, UI/API separation | BP-000 |
| 02 | BP-002 Interaction inventory | P0 | Full page, fragments, HTMX, Alpine | BP-001 |
| 03 | BP-003 Forms/tables/HTML I/O | P0 | Forms, custom tables, django-tables2, attributes | BP-001, BP-002 |
| 04 | BP-004 Request/response contract | P0 | Typed request/response modes and errors | BP-001 |
| 05 | BP-005 Plugin/adapter contracts | P0 | Adapter registration, hooks and capability model | BP-001, BP-004 |
| 06 | BP-006 Workflow engine | P1 | Ordered nodes, DAG, transactions and tracing | BP-001, BP-005 |
| 07 | BP-007 Query/filter/pagination | P1 | Lazy QuerySets, allowlists, database pagination | BP-001, BP-003 |
| 08 | BP-008 API/OpenAPI | P0 | First-party API framework and resource viewsets | BP-001, BP-004, BP-007 |
| 09 | BP-009 Graph/ERD/explorer | P2 | Metadata graph, validation and exports | BP-001..BP-006 |
| 10 | BP-010 Designer/generation | P2 | Safe draft generation for views/forms/tables/workflows | BP-001, BP-003, BP-005 |
| 11 | BP-011 Django-only core | P0 | Dependency and optional import isolation; Bolt removal | BP-001, BP-005 |
| 12 | BP-012 Performance baselines | P1 | Benchmarks, regression budgets and reports | BP-001..BP-008 |
| 13 | BP-014 Adapter integration | P0 | Django request/response and adapter taxonomy | BP-001, BP-004, BP-005, BP-011 |
| 14 | BP-013 Rust HTTP runtime/client | P2 | Optional inbound Rust server and outbound Rust client | BP-004, BP-012, BP-014 |

### 14.1 Delivery waves

**Wave 0: Audit and baseline (P0)**
- Read AGENTS.md and current packaging/docs.
- Inventory source, public API, dependencies, Bolt references, tests and CI.
- Capture test and performance baseline.
- Freeze the compatibility contract before refactoring.

Exit: source inventory, dependency map, test matrix and baseline report reviewed.

**Wave 1: Contracts and Django core (P0)**
- Define ViewSpec, ActionSpec, AdapterSpec and response contract.
- Define request/response conversion.
- Preserve current UI/API/Wagtail distinctions.
- Remove Bolt coupling only after first-party API parity is established.
- Verify core-only install.

Exit: public imports and route behavior remain compatible; core install passes; Bolt is absent.

**Wave 2: Forms, tables and interactions (P0/P1)**
- Complete HTML I/O and structured attributes.
- Implement custom field/column renderers.
- Complete HTMX fragment and Alpine local-state conventions.
- Add database pagination and permission-safe actions.

Exit: full-page/fragment behavior and validation tests pass; bounded query behavior proven.

**Wave 3: API and plugins (P0/P1)**
- First-party API routing, validation, auth adapters and OpenAPI.
- Stable plugin hooks and adapter lifecycle.
- Shared action metadata without merging UI and API base classes.

Exit: same service can be exposed through UI/API with independently enforced policy and response contracts.

**Wave 4: Workflows and graphs (P1/P2)**
- Deterministic workflow pipeline and DAG.
- Traceability, transaction/idempotency behavior.
- Graph export and ERD.
- Read-only explorer and Designer draft generation.

Exit: deterministic tests, cycle detection, safe generation and no auth bypass.

**Wave 5: Performance and optional Rust (P1/P2)**
- Benchmark optimized Django paths.
- Implement HTTPX facade/backend.
- Implement Rust client parity.
- Implement optional Rust ASGI server only after the ASGI contract and benchmark need are established.

Exit: reproducible reports show value; fallback remains functional; no regression beyond agreed budgets.

**Wave 6: Release and maintenance**
- Upgrade guide, API docs, support matrix and examples.
- Wheel/sdist and clean install verification.
- Deprecation/removal notes for consumers.
- Release checklist and regression suite.

Exit: release artifacts, documentation and supported matrix agree with tested code.

## 15. Detailed execution backlog

| ID | Task | Priority | Prerequisite | Definition of done |
|---|---|---|---|---|
| T00 | Read AGENTS.md and repo rules | P0 | — | Constraints recorded |
| T01 | Source/API inventory | P0 | T00 | Source paths, public imports, routes and tests catalogued |
| T02 | Dependency/Bolt audit | P0 | T00 | All imports/extras/lock/CI references mapped |
| T03 | Baseline tests and benchmarks | P0 | T01 | Reproducible environment and raw results saved |
| T04 | View/action metadata contract | P0 | T01 | Contract tests and compatibility map |
| T05 | Request/response contract | P0 | T04 | Typed modes/errors/streaming tests |
| T06 | Adapter registry and capabilities | P0 | T04-T05 | Deterministic selection and optional imports |
| T07 | UI and component adapters | P0 | T06 | Existing route/component behavior preserved |
| T08 | API first-party adapter | P0 | T05-T06 | Auth, validation, serialization and OpenAPI |
| T09 | Wagtail adapter boundary | P1 | T06 | SnippetViewSet remains isolated |
| T10 | Forms and HTML I/O | P0 | T05-T07 | Bound/unbound/forms/formsets/file handling tests |
| T11 | Tables and django-tables2 | P1 | T05, T07 | Custom renderer and optional integration tests |
| T12 | HTMX/Alpine attributes | P1 | T10-T11 | Allowlisted attributes, fragment lifecycle and CSRF tests |
| T13 | Query/filter/pagination | P1 | T07-T11 | Lazy bounded querysets, allowlists, N+1 tests |
| T14 | Plugin hook contracts | P1 | T06 | Versioned signatures and plugin failure tests |
| T15 | Workflow engine | P1 | T08, T14 | Deterministic DAG, transactions, idempotency, tracing |
| T16 | Graph/ERD export | P2 | T04-T15 | Stable graph and invalid-reference/cycle tests |
| T17 | Designer scaffolds | P2 | T10-T16 | Generated drafts validate and require review |
| T18 | Django-only packaging | P0 | T02, T06 | Core-only clean install and optional matrix |
| T19 | Complete django-bolt removal | P0 | T08, T18 | No package/import/CI/runtime references remain |
| T20 | HTTP client facade | P1 | T05 | Requests-inspired supported contract and lifecycle |
| T21 | HTTPX backend | P1 | T20 | Pooling, timeout, streaming and close tests |
| T22 | Django request/response adapters | P0 | T05 | Upload, cancellation, response and streaming tests |
| T23 | Rust outbound client | P2 | T20-T21 | reqwest parity tests and fallback |
| T24 | Rust inbound ASGI server | P2 | T05, T22 | ASGI conformance and lifecycle tests |
| T25 | Performance comparison | P1 | T03, T13, T15, T21, T23-T24 | Matched workloads and report |
| T26 | Docs, migration and release | P0 | T07-T25 | Docs match shipped behavior; package artifacts verified |

## 16. Architecture diagram

~~~mermaid
flowchart TB
    Client[Browser or API client] --> ServerChoice{Inbound server}
    ServerChoice -->|Default| PyASGI[Python ASGI server]
    ServerChoice -->|Optional| RustASGI[Optional Rust Hyper/Tokio server]
    PyASGI --> ASGI[ASGI boundary]
    RustASGI --> ASGI
    ASGI --> Django[Django middleware, sessions, auth, CSRF]
    Django --> URL[Native Django URL resolver]
    URL --> ViewAdapter[UI / component / API adapters]
    ViewAdapter --> Spec[ViewSpec and ActionSpec]
    Spec --> Policy[Server-side policy and validation]
    Policy --> Service[Application services and Django ORM]
    Service --> Response[Typed response contract]
    Response --> DjangoResponse[DjangoResponseAdapter]
    DjangoResponse --> Django
    Service --> Workflow[Optional registered workflow engine]
    Workflow --> Plugins[Existing plugin manager and hooks]
    Service --> Outbound[Outbound HTTP Client facade]
    Outbound --> HTTPX[HTTPX backend]
    Outbound --> Native[Optional PyO3 backend]
    Native --> Reqwest[reqwest and Tokio]
    ViewAdapter --> Forms[Forms and table renderers]
    Forms --> HTML[Full HTML or HTMX fragment]
    Spec --> Graph[Metadata graph and ERD]
    Graph --> Designer[Read-only explorer and draft Designer]
~~~

The graph and Designer are metadata consumers, not dispatch authorities. Rust server/client paths are optional and must not be required for a normal Django install.

## 17. Conceptual ERD

This ERD is a logical model for metadata and execution traces. It is not an instruction to create database tables immediately. Begin with Python declarations and an in-memory graph. Persist definitions only if runtime editing, versioning or multi-process sharing becomes a demonstrated requirement.

~~~mermaid
erDiagram
    ADAPTER_SPEC ||--o{ VIEW_SPEC : adapts
    VIEW_SPEC ||--o{ ROUTE_SPEC : exposes
    VIEW_SPEC ||--o{ ACTION_SPEC : declares
    ACTION_SPEC }o--o{ PERMISSION_SPEC : requires
    ACTION_SPEC ||--o{ RESPONSE_SPEC : returns
    ACTION_SPEC }o--o| WORKFLOW_SPEC : invokes
    WORKFLOW_SPEC ||--|{ WORKFLOW_NODE : contains
    WORKFLOW_NODE }o--o{ WORKFLOW_NODE : depends_on
    VIEW_SPEC }o--o{ COMPONENT_SPEC : renders
    COMPONENT_SPEC }o--o{ TEMPLATE_SPEC : resolves
    ACTION_SPEC }o--o{ PLUGIN_SPEC : extends
    ADAPTER_SPEC }o--o{ PLUGIN_SPEC : provided_by
    ACTION_SPEC }o--o{ SCHEMA_SPEC : validates_with
    WORKFLOW_SPEC ||--o{ WORKFLOW_RUN : executes
    WORKFLOW_RUN ||--|{ NODE_RUN : records
    VIEW_SPEC ||--o{ PERFORMANCE_SAMPLE : measures
    ADAPTER_SPEC ||--o{ PERFORMANCE_SAMPLE : measures

    ADAPTER_SPEC {
        string id PK
        string name
        string kind
        string version
        json capabilities
        boolean optional
        string status
    }
    VIEW_SPEC {
        string id PK
        string name
        string adapter_id FK
        string route_name
        json methods
        json response_modes
        string source_path
    }
    ROUTE_SPEC {
        string id PK
        string view_id FK
        string route_name
        string path_pattern
        json methods
    }
    ACTION_SPEC {
        string id PK
        string view_id FK
        string name
        string handler_key
        string permission_key
        string workflow_id FK
    }
    PERMISSION_SPEC {
        string id PK
        string codename
        string policy_adapter
    }
    RESPONSE_SPEC {
        string id PK
        string action_id FK
        string mode
        int status_code
        string content_type
        boolean streaming
    }
    WORKFLOW_SPEC {
        string id PK
        string name
        int version
        string status
    }
    WORKFLOW_NODE {
        string id PK
        string workflow_id FK
        string handler_key
        int order_index
        json depends_on
        boolean idempotent
    }
    COMPONENT_SPEC {
        string id PK
        string name
        string view_id FK
        string fragment_name
    }
    TEMPLATE_SPEC {
        string id PK
        string component_id FK
        string template_path
        string response_mode
    }
    PLUGIN_SPEC {
        string id PK
        string name
        string version
        string hook_family
        boolean enabled
    }
    SCHEMA_SPEC {
        string id PK
        string name
        string schema_kind
        string version
    }
    WORKFLOW_RUN {
        string id PK
        string workflow_id FK
        string trace_id
        string status
        datetime started_at
        datetime finished_at
    }
    NODE_RUN {
        string id PK
        string workflow_run_id FK
        string node_id FK
        string status
        int duration_ms
    }
    PERFORMANCE_SAMPLE {
        string id PK
        string view_id FK
        string adapter_id FK
        string commit_sha
        int p50_ms
        int p95_ms
        int p99_ms
        int response_bytes
    }
~~~

ERD constraints:
- A static Python registry need not become a database schema.
- Use stable IDs and versioned metadata.
- Do not store arbitrary executable handler paths supplied by users.
- Store workflow execution traces only when operational observability requires persistence.
- Avoid storing request bodies, secrets, tokens or sensitive user data in traces.
- Performance samples must include environment metadata beyond the simplified ERD fields.

## 18. Blueprint dependency graph

~~~mermaid
flowchart TD
    BP000[BP-000 Governance] --> BP001[BP-001 View and Action Contract]
    BP001 --> BP002[BP-002 Interaction Inventory]
    BP001 --> BP004[BP-004 Request and Response]
    BP001 --> BP005[BP-005 Plugin and Adapter Contracts]
    BP002 --> BP003[BP-003 Forms and Tables]
    BP004 --> BP005
    BP001 --> BP007[BP-007 Query and Pagination]
    BP003 --> BP007
    BP004 --> BP008[BP-008 API and OpenAPI]
    BP007 --> BP008
    BP005 --> BP006[BP-006 Workflows]
    BP001 --> BP009[BP-009 Graph and ERD]
    BP006 --> BP009
    BP003 --> BP010[BP-010 Designer]
    BP005 --> BP010
    BP001 --> BP011[BP-011 Django-only Core]
    BP005 --> BP014[BP-014 Adapter Integration]
    BP004 --> BP014
    BP011 --> BP014
    BP001 --> BP012[BP-012 Performance Baselines]
    BP007 --> BP012
    BP008 --> BP012
    BP014 --> BP013[BP-013 Rust Runtime and Client]
    BP012 --> BP013
~~~

## 19. Priority and sequencing rules

- P0 correctness, security, packaging and public API integrity come first.
- P1 shared features that unblock multiple adapters and workflows come next.
- P2 optional runtime, graph UI and advanced developer experience follow proven contracts.
- Inventory before refactoring.
- Contract tests before implementation adapters.
- Django-native path before optional Rust paths.
- First-party API behavior before complete Bolt removal.
- Database pagination before advanced table UI optimization.
- Baselines before performance changes.
- Graph visualization before graph persistence.
- Rust server/client are independent deliverables; neither blocks Django-native use.

## 20. Performance plan and provisional expectations

All figures below are hypotheses, not benchmark results or guarantees. Effects overlap and must not be summed.

| Workload / optimization | Possible improvement on affected path | Required evidence |
|---|---:|---|
| Database pagination instead of loading all rows | 20–70% lower list query/serialization time | Existing path loads unused rows |
| N+1 query removal | 20–80% lower DB time on affected endpoints | Query profile proves N+1 |
| HTMX fragment instead of full page | 20–70% fewer response bytes | Fragment omits substantial layout |
| Permission-safe cache hits | 30–90% lower p95 on cache-hit path | High hit rate and correct invalidation |
| Lazy optional imports | 5–20% lower startup/import footprint | Heavy imports are common-path cost |
| Duplicate queryset/form/context work removal | 5–25% lower view work | Duplicate evaluation is material |
| Route metadata caching | 1–5% lower dispatch overhead | Dispatch is measurable bottleneck |
| Workflow orchestration | May add 1–8% overhead for simple actions | Depends on node count/tracing |

Planning range for the whole project: 5–20% lower typical request latency is plausible only if measured bottlenecks exist. Targeted list/detail p95 may improve 15–40% when N+1, unbounded materialization or duplicate work is confirmed. These are not promises. External API-bound endpoints may show little benefit from view metadata changes.

Benchmark protocol:
- Same commit, environment, database, hardware, worker count and concurrency.
- Warm-up and repeated runs; retain raw results.
- Report p50/p95/p99, requests/sec, error rate, CPU, RSS, DB query count/time, transaction time, response bytes, startup/import time, cache hit ratio and workflow node timing.
- Compare HTTPX vs Rust client and Python ASGI vs Rust ASGI separately.
- Include cold and pooled connections, small/large payloads, streaming and cancellation tests.
- Provisional budget: no more than 5% p95 regression on unchanged representative views without explicit approval; no new N+1; bounded pagination; no security/correctness regression.

## 21. Security, reliability and compatibility gates

- Auth, CSRF and object permissions are server-enforced.
- No user-defined eval/exec, arbitrary Python imports or untrusted template execution.
- Validate HTML/HTMX/Alpine attributes and escape values.
- Validate filters, sorting keys, page sizes, redirects and outbound destinations.
- Apply request/response body limits, timeouts and concurrency bounds.
- Verify TLS by default.
- Avoid logging credentials, cookies, authorization headers and sensitive request bodies.
- Define cancellation, disconnect, retry and idempotency behavior.
- Test optional extras absent, individually installed and in supported combinations.
- Test documented imports and clean wheel/sdist installation.
- Preserve a standard Python ASGI fallback.
- Treat WebSockets as a separately gated capability.

## 22. Timeline scenarios

Assumptions: current branch is stable enough to audit, CI is available and a reviewer can review architecture changes.

| Delivery model | Team assumption | Estimate | Trade-off |
|---|---|---:|---|
| Conservative | 1 engineer + part-time reviewer | 12–16 weeks | Lowest integration concurrency; graph editor and Rust server can be deferred |
| Balanced | 2 engineers + shared QA/reviewer | 8–11 weeks | Recommended; parallel contracts, forms/API and packaging work |
| Accelerated | 3 engineers + QA/architect | 5–7 weeks | More parallelism, higher merge and integration risk |

These are planning ranges, not commitments. Replace the illustrative start date in any Gantt chart after scope and staffing are approved.

## 23. Implementation prompts

Each task prompt must start by reading AGENTS.md, this blueprint, the linked blueprint and the current source/tests. Inspect before editing. Work only within the assigned task, add regression tests, run focused tests and the relevant full suite, update docs and report changed files plus measured results.

1. **Inventory:** Audit all view, viewset, route, action, form, table, plugin, workflow and adapter implementations. Produce a source map and public API compatibility matrix. Do not modify code.
2. **Bolt audit/removal:** Inventory every django-bolt reference and dependency. After first-party API parity is tested, remove Bolt completely from source, extras, lockfiles, imports, exports, hooks, tests, docs and CI. Verify clean installation and zero remaining references.
3. **View/action contract:** Implement metadata and adapter contracts while preserving Django URL dispatch and existing public behavior. Do not introduce UniversalView.
4. **Request/response:** Implement bounded Django request/response conversion with typed modes, uploads, streaming and cancellation tests.
5. **Forms/tables:** Complete custom Django form and table rendering, HTMX/Alpine attributes, django-tables2 adapter and database pagination.
6. **API framework:** Implement first-party Django-native routing, validation, authentication/permission adapters, serialization and OpenAPI.
7. **Plugins/workflows:** Extend existing plugin hooks and implement deterministic registered workflow nodes with cycle, transaction, idempotency and trace tests.
8. **Graphs/Designer:** Export validated Mermaid/DOT/JSON graphs and conceptual ERD; generate reviewed draft code only.
9. **Django-only packaging:** Verify base install and optional extras independently; isolate optional imports and test wheels/sdists.
10. **HTTPX client:** Implement a limited Requests-inspired client facade with explicit lifecycle, pooling, timeouts, bounded responses and streaming.
11. **Rust client:** Implement optional reqwest/Tokio/PyO3 backend against shared contract tests; preserve HTTPX fallback.
12. **Rust ASGI server:** Implement optional Hyper/Tokio server with ASGI conformance, backpressure, cancellation and graceful shutdown tests.
13. **Performance:** Run matched benchmarks and publish raw data, environment, p50/p95/p99, throughput, errors, CPU/RSS and DB metrics.
14. **Release:** Update API reference, upgrade guide, support matrix, examples and package artifacts; ensure documentation reflects shipped behavior only.

## 24. Definition of done

A blueprint is complete only when:
- Implementation is merged and public API decisions are documented.
- Unit, integration, security and compatibility tests pass.
- Base install and relevant optional extras install cleanly.
- No new import, route, middleware or permission regressions exist.
- Performance claims have reproducible measurements where applicable.
- Docs, examples, upgrade guide and support matrix match the implementation.
- Fallback and failure behavior are tested.
- Blueprint registry status is updated with evidence and release reference.

A plan being present in Git is not implementation evidence. Update statuses only after the exit gate passes.

## 25. Cross-links

- [BP-000 Blueprint Registry](BLUEPRINTS.md)
- [DF-024 Rust HTTP Server and Client](24-rust-http-adapter.md)
- [DF-025 HTMX, Alpine and Workflows](25-htmx-alpine-workflows-erd.md)
- [DF-032 Custom Forms and Tables](32-custom-forms-and-tables.md)
- [DF-033 View Architecture and Viewsets](33-view-architecture-and-viewsets-blueprint.md)
- [DF-019 OpenAPI and Filtering](19-openapi-and-filtering.md)


## 26. Consolidated session execution plan

This section is the single ordered execution sequence for the work discussed across the latest session messages. It merges the adapter architecture, the HTTP client/server plan, first-party API replacement, complete django-bolt removal, view/action contracts, forms/tables, HTMX/Alpine workflows, graph/ERD work, performance validation and release tasks. It is intentionally more specific than the blueprint register. Existing task IDs in Section 16 remain the implementation backlog; this sequence groups them into reviewable delivery gates.

### 26.1 Non-negotiable architecture boundaries

1. **Django is the application runtime and source of truth.** Keep URL resolution, middleware, sessions, authentication, CSRF, permissions, ORM, transactions, Wagtail integration and business logic in Python/Django.
2. **The API framework is first-party and Django-native.** It must run without Rust and without django-bolt.
3. **Inbound and outbound HTTP are separate products.** The Rust ASGI server handles inbound socket/ASGI transport. The Python HTTP client facade handles outbound requests. Their lifecycles, contracts and benchmarks remain independent.
4. **Adapters are boundaries, not a universal view abstraction.** UI Viewsets, API resource Viewsets, Wagtail SnippetViewSet integration, request/response conversion, form/table rendering, HTTPX and Rust transports remain distinct adapter families.
5. **Shared metadata is declarative.** ViewSpec, ActionSpec, AdapterSpec and capability metadata may be shared, but Django URL patterns remain the dispatch authority. Graphs are projections, not a second router.
6. **No Bolt compatibility layer.** Once first-party API parity is demonstrated, remove django-bolt completely from this repository. Do not retain a shim, alias or hidden optional dependency.
7. **Rust remains optional.** A core Django installation and a standard Python ASGI deployment must continue to work without native wheels.

### 26.2 Delivery sequence and task gates

| Gate | Tasks | Priority | Required output | Exit criteria |
|---|---|---|---|---|
| G0: Repository truth | T00–T02 | P0 | AGENTS review; source/public API inventory; Bolt/dependency/import/export/CI/lockfile map; test and package baseline | Every affected symbol and dependency has an owner; no implementation assumptions remain unverified |
| G1: Contracts first | T03–T06 | P0 | ViewSpec, ActionSpec, AdapterSpec, request/response types, capability rules, sync/async and error contracts | Contract tests pass; UI/API/Wagtail adapters remain separate; existing Django routes still dispatch |
| G2: Django-native core | T07–T10 | P0 | Django request/response adapters; Django-only import boundary; optional-extra matrix; first-party API router and typed validation | Clean base install works; API works without Rust and Bolt; auth/CSRF/object permissions are server enforced |
| G3: API parity and Bolt retirement | T11–T13 | P0 | Auth/permission adapters, serialization, structured errors, OpenAPI, pagination/filtering/CRUD helpers; complete Bolt deletion | First-party API parity matrix passes; no django-bolt package, import, setting, export, hook, test, CI or lockfile reference remains |
| G4: UI I/O and interaction | T14–T17 | P0/P1 | Forms, formsets, upload rules, custom tables, django-tables2 optional adapter, HTMX fragments, Alpine local state, safe HTML attributes | Full-page/fragment parity; CSRF and permissions tests; bounded DB pagination; no client-side authorization assumptions |
| G5: Plugins and workflows | T18–T20 | P1 | Stable Pluggy hook signatures; registered action/workflow nodes; DAG validation, transactions, idempotency, tracing and failure semantics | Deterministic execution; cycle/unknown-node rejection; side effects and retries are safe and tested |
| G6: Graph, ERD and Designer | T21–T22 | P2 | Mermaid/DOT/JSON exports, conceptual ERD, read-only explorer and reviewable Designer drafts | Graph references/cycles validate; no graph persistence or silent project-file writes |
| G7: Outbound HTTP client | T23–T24 | P0/P1 | Requests-inspired Python facade; HTTPX backend; optional reqwest/Tokio/PyO3 backend | Shared contract suite passes for HTTPX and Rust; lifecycle, timeout, TLS, body limits and streaming are tested; HTTPX fallback works |
| G8: Inbound Rust ASGI | T25 | P2 | Optional Hyper/Tokio server driving Django ASGI application | ASGI conformance, disconnect/cancellation, backpressure, upload/streaming, bounded concurrency and graceful shutdown pass |
| G9: Performance and release | T26 plus release checklist | P0/P1 | Matched benchmark reports, support matrix, migration/upgrade notes, wheel/sdist and CI release gates | Reproducible measurements; clean installs; docs describe shipped behavior; blueprint status updated only with evidence |

The task IDs are planning identifiers. Before implementation, reconcile them against the current T00–T26 definitions in Section 16 and keep one canonical definition per task. Do not create duplicate tickets for the same work package.

### 26.3 Detailed workstream checklists

#### A. Audit and dependency cleanup preparation
- Read repository and parent-workspace instructions where applicable.
- Inventory routes, function views, CBVs, UI Viewsets, API Viewsets, Wagtail adapters, components, fragments, forms, tables, plugins, actions and public imports.
- Search all source, tests, docs, examples, workflows, packaging files and lockfiles for django-bolt identifiers and Bolt-specific assumptions.
- Classify each dependency as core, optional, Bolt-only, or independently used. Remove a dependency only after checking every consumer.
- Record baseline tests, clean-install behavior, package metadata, import times and representative endpoint benchmarks.
- Produce a compatibility matrix for supported Django/Python/Wagtail versions and optional extras.

#### B. Adapter and request/response contracts
- Define immutable, serializable metadata for views, actions, adapters and capabilities.
- Keep handlers as registered Python callables; reject arbitrary import strings and executable metadata.
- Define normalized request context fields and body/upload limits without eagerly reading streams.
- Define response variants for HTML, fragments, JSON, redirects, validation/permission errors, files, streaming and SSE.
- Define header/status validation, cancellation, disconnect propagation, iterator cleanup and sync/async boundaries.
- Keep request/response adapters as conversion boundaries. They do not own routing, authentication policy, ORM or business logic.
- Register adapters through the existing catalog/registry/Pluggy system only after hook signatures and lifecycle semantics are stable.

#### C. First-party API framework and complete Bolt removal
- Implement router/decorator registration, typed path/query/header/body parsing and normalized validation errors.
- Add Django authentication, global and object-level permission adapters; never infer permission from schema metadata.
- Add serializers, response negotiation, exception mapping, OpenAPI generation and documented API ViewSet/CRUD helpers.
- Align pagination, filters, search and ordering with the shared allowlisted query contract.
- Prove API behavior with contract tests before removing Bolt integration.
- Remove Bolt bridge modules, imports, exports, settings, extras, hooks, startup code, test fixtures, CI jobs, documentation and lock entries.
- Update migration notes for consumers who previously enabled the Bolt integration. The migration note is documentation only, not a runtime compatibility shim.
- Verify zero remaining Bolt references in package code and metadata, and prove installation without django-bolt.

#### D. Forms, tables and browser workflows
- Use Django Forms/ModelForms as the validation and normalization authority.
- Specify bound/unbound state, prefixes, initial values, formsets, file uploads, error rendering and idempotent submission.
- Implement native table/column renderers first; keep django-tables2 optional.
- Validate sort/filter/page fields against allowlists and paginate QuerySets in the database.
- Define accessible, escaped, structured native HTML, ARIA, HTMX, Alpine and stable data attributes.
- Keep HTMX responsible for server requests/fragments and Alpine responsible for local presentation state.
- Preserve non-JavaScript form submission where practical; enforce CSRF and authorization on the server.
- Test fragment swaps, lifecycle cleanup, duplicate listeners, malicious attributes, invalid ordering, large datasets and N+1 behavior.

#### E. Plugins, actions and workflows
- Extend the existing plugin system rather than introducing another registry.
- Version hook contracts and specify ordering, sync/async behavior, errors and compatibility.
- Model workflow steps as registered typed nodes with explicit input/output schemas.
- Validate duplicate IDs, missing dependencies, cycles, limits and deterministic ordering before execution.
- Define transaction boundaries, after-commit side effects, idempotency keys, retries, compensation and trace events.
- Never eval/exec user content, import arbitrary modules or silently retry non-idempotent side effects.

#### F. Graph, ERD and Designer
- Build a read-only graph projection from registered metadata.
- Export Mermaid, DOT and JSON with stable IDs and validated edges.
- Generate a conceptual ERD from metadata without adding persistence models solely for visualization.
- Protect any explorer endpoint and avoid exposing secrets or internal callable details.
- Let Designer generate reviewable draft files/configuration only; require explicit human review before applying changes.

#### G. Outbound client and Rust backends
- Define a deliberately limited Requests-inspired Client API; do not promise full Requests compatibility.
- Implement HTTPX first as the portable reference backend with explicit lifecycle, pooling, timeouts, TLS verification, redirect policy, bounded responses and streaming cleanup.
- Implement reqwest/Tokio/PyO3 as an optional backend against the same contract tests.
- Preserve HTTPX fallback when native wheels are unavailable or unsupported.
- Do not retry unsafe requests automatically. Make retry policy explicit and idempotency-aware.
- Test sync/async behavior, context managers, connection reuse, cancellation, errors and platform packaging.

#### H. Inbound Rust ASGI server
- Implement a separate optional Hyper/Tokio server that invokes the Django ASGI application.
- Keep Django middleware, authentication, sessions, CSRF, ORM and application lifecycle in Python.
- Validate ASGI scope/event behavior, HTTP protocol semantics, body limits, uploads, streaming, disconnects, cancellation, backpressure, concurrency and graceful shutdown.
- Advertise HTTP/1.1 or HTTP/2 only after protocol conformance tests pass.
- Gate WebSockets as a separate milestone after HTTP ASGI conformance; do not make them a prerequisite for the first server release.
- Preserve standard Python ASGI server deployment as the fallback.

#### I. Benchmarks, packaging and release
- Benchmark HTTPX vs Rust client independently from Python ASGI vs Rust ASGI.
- Also measure adapter conversion overhead and end-to-end Django endpoint behavior separately.
- Match commit, hardware, OS, Python/Django versions, database, worker count, concurrency, payloads and warm-up.
- Report p50/p95/p99, throughput, errors, CPU, RSS, query count/time, response bytes, connection reuse, startup/import cost and streaming/cancellation results.
- Retain raw data and scripts. Do not combine overlapping percentage estimates.
- Build and inspect wheel/sdist; test core-only installation and each supported optional extra independently.
- Update README, API reference, examples, support matrix, changelog and consumer migration guide.
- Do not publish or tag a release unless separately requested.

### 26.4 Integrated dependency graph

~~~mermaid
flowchart TD
  A[Repository audit and baselines] --> B[Shared metadata and adapter contracts]
  B --> C[Django request/response boundaries]
  B --> D[First-party API framework]
  C --> D
  D --> E[API parity and security gate]
  E --> F[Remove django-bolt completely]
  B --> G[Forms, tables and UI adapters]
  G --> H[HTMX and Alpine interaction contracts]
  H --> I[Actions and workflows]
  D --> I
  I --> J[Graph exports, ERD and Designer]
  C --> K[HTTPX client facade and backend]
  K --> L[Optional Rust reqwest client]
  C --> M[Optional Rust Hyper/Tokio ASGI server]
  E --> M
  F --> N[Streaming and protocol hardening]
  L --> O[Matched benchmarks]
  M --> O
  G --> O
  J --> P[Documentation and release]
  N --> O
  O --> P
~~~

### 26.5 Cross-workstream acceptance checklist

- [ ] Existing documented public imports and route behavior are preserved or migrated with explicit release notes.
- [ ] UI Viewsets, API Viewsets and Wagtail SnippetViewSet adapters remain distinct.
- [ ] Django URL resolver remains the only route dispatch authority.
- [ ] API framework passes without Rust and without django-bolt.
- [ ] django-bolt is absent from runtime code, extras, lockfiles, exports, tests and CI.
- [ ] Core Django install works without optional integrations.
- [ ] Forms, tables, fragments and API actions enforce server-side CSRF/auth/permissions.
- [ ] Querysets are bounded and pagination occurs in the database.
- [ ] Workflow execution is deterministic, bounded, traceable and idempotency-aware.
- [ ] Graphs are read-only projections and Designer output is reviewable.
- [ ] HTTPX and Rust client pass the same supported contract suite.
- [ ] Python ASGI remains supported when the Rust server is not installed.
- [ ] Rust ASGI passes protocol, cancellation, streaming and shutdown conformance.
- [ ] Performance reports include reproducible raw data and do not present hypotheses as measurements.
- [ ] Wheel, sdist, clean installs, optional extras, docs and migration notes are verified before release.

### 26.6 Scope ownership and status

DF-034 is the master integration sequence. DF-024 remains the detailed HTTP client/server and django-bolt removal workstream; DF-033 remains the view/action architecture design; DF-025 remains the HTMX/Alpine/workflow and component graph design; DF-032 remains the detailed forms/tables implementation guide. Update those specialist documents when a contract changes, but keep the cross-workstream order and acceptance gates here and in `BLUEPRINTS.md`.

Blueprint statuses must reflect code and CI evidence, not planning completion. The current state remains a documentation blueprint until implementation tasks are actually merged and verified.


### 26.7 Alpine attributes, action transport and HTML I/O contracts

The browser interaction and HTML I/O requirements are specified in detail by [DF-025 Sections 9–11](25-htmx-alpine-workflows-erd.md#9-alpine-attribute-system-and-safe-enhancement-contract) and [DF-032 Section 12](32-custom-forms-and-tables.md#12-expanded-html-io-contract-and-implementation-plan). They are mandatory parts of G4 and G5, not optional polish.

**Alpine attribute enhancement**
- Define a structured attribute model for native HTML, ARIA, data hooks, HTMX and Alpine namespaces.
- Cover component state, visibility, binding, input models, events, effects, refs/focus, lifecycle cleanup, transitions and HTMX event bridges.
- Pin supported directives/modifiers to the consuming application's Alpine version.
- Escape ordinary values and restrict executable Alpine expressions to trusted application-authored or registered expressions.
- Keep Alpine local state separate from persisted Django state and HTMX request lifecycle.
- Preserve widget attribute compatibility while rejecting conflicting/unknown unsafe attributes.

**Action sender and reader**
- Sender: native HTML form semantics, stable action metadata, named submit controls, declared fields, HTMX progressive enhancement and CSRF.
- Reader: Django URL resolver, registered ActionSpec lookup, method check, authentication, object permission, bounded input parsing, Django Form/schema validation, handler/workflow execution and typed response.
- A posted action ID, `data-fusion-action`, `hx-*` attribute or Alpine state is never authorization and never selects an arbitrary Python callable.
- Normal browser and HTMX submissions execute the same business handler; only response rendering changes.
- Define idempotency, transaction commit, audit metadata and success/failure browser events.

**HTML input/output**
- Input: bounded URL-encoded, multipart and declared JSON parsing; request/file/field limits; one bound form instance; formset support; explicit field allowlists; CSRF and permission checks.
- Output: full documents, named fragments, form/table fragments, validation errors, redirects, JSON, files, SSE and streaming.
- Preserve semantic/accessibility HTML, stable fragment IDs, escaped attributes, explicit content types/status/cache/security headers, HTMX/Unpoly response metadata and stream cleanup.
- Test full-page/fragment parity, malformed/oversized input, uploads, output escaping, redirects, OOB swaps, event timing, resource cleanup and fragment lifecycle.

**Execution breakdown inside G4**
1. HIO-0: inventory templates, widget attributes, request methods and response modes.
2. HIO-1: structured attribute metadata and safe renderer.
3. HIO-2: ActionSpec sender/reader contract and Django resolver.
4. HIO-3: forms, formsets, validation errors and uploads.
5. HIO-4: tables, filters, database pagination and row actions.
6. HIO-5: response variants, redirects, OOB updates, JSON, files and streams.
7. HIO-6: accessibility, security and Alpine/HTMX lifecycle hardening.

G4 cannot pass until DF-025 and DF-032 acceptance tests pass for the shipped scope. G5 then adds workflow execution behind the same action contract; it must not invent a second browser-to-server action protocol.
