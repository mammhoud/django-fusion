# HTMX + Alpine.js, View Workflows, Optional Dependencies & Component ERD — DF-025

> Status: **Architecture and implementation plan**. This document does not claim
> that the workflow engine, ERD explorer endpoint, or dependency decoupling have
> already been implemented.
>
> Existing contracts to preserve: Django views, `RoutableComponent`,
> `FragmentComponent`, `FragmentDetectionMixin`, `fragment_name`,
> `FUSION_RENDER_MODE`, the `{% comp %}` registry, and the existing HTMX,
> Unpoly, and SSE response paths.

## 1. Goals

1. Make HTMX the declarative server-interaction layer and Alpine.js the local
   browser-state layer. Avoid overlapping responsibilities.
2. Audit every view, viewset, component, fragment, form, action, and template.
   Record its methods, response types, fragment contract, and client-side
   attributes before changing behavior.
3. Standardize reusable view/action patterns and generate HTMX/Alpine attributes
   from explicit metadata rather than scattering string literals.
4. Add an ordered, composable workflow abstraction whose nodes can be enabled,
   configured, and reordered by explicit order or dependency attributes.
5. Generate a component relationship ERD and provide a protected in-project
   explorer route.
6. Make the published base distribution depend on **Django only**. Integrations
   such as Wagtail, Dynaconf, django-colorfield, Colorama, attrs, Pluggy,
   Pydantic, structlog, HTTP clients, and task backends must be optional or
   replaced with standard-library/Django implementations where they are core.
7. Keep optional integrations usable when installed, without importing them
   eagerly or requiring them in a minimal Django installation.

## 2. Existing architecture to preserve and audit

The current project already has several overlapping but useful primitives:

- `RoutableComponent` and `FragmentComponent` provide view/template routes.
- `FragmentDetectionMixin` and `FragmentDetector` detect HTMX fragment calls.
- `fragment_name` gives a stable dotted identity for component/fragment lookup.
- `ModelViewset` and CRUD mixins provide list/detail/create/update/delete routes.
- `fusion_view` and `FUSION_RENDER_MODE` provide render/data response modes.
- `django_fusion.plugins.htmx` exposes request details, SSE, URL updates, and
  client event helpers.
- `{% comp %}` and the component registry provide reusable template rendering.

Do not introduce a second router, second fragment naming system, or a separate
component registry. The workflow layer must compose these existing contracts.

### 2.1 Repository audit inventory

The first implementation phase must enumerate source and template files and
produce a machine-readable report. Search for:

- Python views: subclasses of Django `View`, generic CBVs, `APIView`-like
  adapters, `RoutableComponent`, `FragmentComponent`, `ModelViewset`,
  `fusion_view`, `FragmentDetectionMixin`, and function views.
- Methods: `get`, `post`, `put`, `patch`, `delete`, `head`, `options`,
  `dispatch`, `form_valid`, `form_invalid`, `get_queryset`,
  `get_context_data`, and custom action handlers.
- Templates: `hx-*`, `x-*`, `@*`, `:*`, `x-on:*`, `data-hx-*`,
  `data-* ` values that encode actions, and inline script blocks.
- Response variants: full HTML, fragment HTML, JSON/data, redirects, validation
  errors, SSE/streaming, file responses, and status-only responses.
- Security: CSRF, authentication, permission checks, method restrictions,
  object-level authorization, form validation, and safe URL handling.

Output:
- `docs/reports/view-interaction-inventory.json` (generated; do not hand-edit).
- `docs/reports/view-interaction-inventory.md` (human-readable summary).
- Coverage counts by app/module, view class, HTTP method, response mode,
  fragment identity, HTMX attribute family, and Alpine directive family.

The scanner must distinguish a real use from a textual mention in comments,
documentation, tests, or generated bundles. Report unknown/dynamic attributes
instead of silently guessing.

## 3. HTMX and Alpine.js responsibility contract

### HTMX owns server communication

Use HTMX for:
- GET/POST/PATCH/PUT/DELETE requests to Django endpoints.
- Server-rendered fragment replacement, append, prepend, and out-of-band swaps.
- Request indicators, target selection, history/push URL, confirmation,
  synchronization, and request lifecycle events.
- Server-triggered client events through response headers.
- SSE connection/display where the existing SSE integration is used.

### Alpine.js owns local UI state

Use Alpine for:
- Local open/closed state, tabs, dropdowns, accordions, popovers, and toggles.
- Client-only derived display state and small form interactions.
- Keyboard/focus behavior and transitions.
- Coordinating UI state in response to HTMX lifecycle events.

Do not use Alpine `fetch()` as a parallel server API for normal Django actions.
Do not use HTMX to manage purely local state. Avoid putting the same state in
both Alpine and server-rendered DOM unless an explicit synchronization contract
exists.

### 3.1 Attribute taxonomy

| Concern | HTMX attributes | Alpine attributes | Rule |
|---|---|---|---|
| Request | `hx-get`, `hx-post`, `hx-put`, `hx-patch`, `hx-delete` | none | Server action is declared by the endpoint/method |
| Target/swap | `hx-target`, `hx-swap`, `hx-select`, `hx-select-oob` | none | Target must have a stable component/fragment ID |
| Request data | `hx-include`, `hx-vals`, `hx-params`, `hx-headers` | `x-model` | Do not place secrets in client attributes |
| Lifecycle | `hx-trigger`, `hx-sync`, `hx-indicator`, `hx-disabled-elt` | `x-on:...` | Alpine may react to HTMX events; it must not duplicate the request |
| History | `hx-push-url`, `hx-replace-url` | none | URL state belongs to the server-navigation contract |
| Local state | none | `x-data`, `x-show`, `x-if`, `x-model`, `x-bind` | Keep state local unless it must persist server-side |
| Events | `hx-on::before-request`, `hx-on::after-request`, response trigger headers | `x-on:`, `@event` | Use named, documented events |
| Safety | `hx-confirm`, CSRF header/form token, server authorization | `x-effect` only for UI effects | Client attributes are never authorization |

### 3.2 Canonical patterns

Search/filter with debouncing:

```django
<form
    hx-get="{% url 'catalog:list' %}"
    hx-target="#catalog-results"
    hx-trigger="submit, input changed delay:300ms from:#catalog-search"
    hx-swap="innerHTML"
>
  <input id="catalog-search" type="search" name="q"
         x-data x-model.debounce.300ms="$el.value">
</form>
<section id="catalog-results" aria-live="polite">
  {% include "catalog/_results.html" %}
</section>
```

Local disclosure with no network request:

```html
<div x-data="{ open: false }">
  <button type="button" @click="open = !open"
          :aria-expanded="open.toString()">
    Filters
  </button>
  <section x-cloak x-show="open" x-transition>
    <!-- local controls -->
  </section>
</div>
```

Mutation with server validation and fragment replacement:

```django
<form method="post"
      hx-post="{% url 'orders:update' order.pk %}"
      hx-target="#order-panel"
      hx-swap="outerHTML"
      hx-disabled-elt="find button[type=submit]">
  {% csrf_token %}
  {{ form }}
  <button type="submit">Save</button>
</form>
```

The server remains responsible for CSRF, authentication, authorization,
validation, persistence, and choosing the correct response. Non-HTMX requests
must continue to work as normal Django requests.

### 3.3 Response contract

| Request context | Success | Validation/error | Notes |
|---|---|---|---|
| Normal browser | Full page or redirect | Full page with errors | Progressive enhancement baseline |
| HTMX | Named fragment / OOB fragments | Error fragment with appropriate status | Preserve `fragment_name` |
| Data client | JSON through existing render/data contract | Stable JSON error envelope | Never return HTML accidentally |
| SSE | Event stream | Explicit stream error/close behavior | Separate from ordinary fragment responses |

Do not return a 302 to an HTMX request without defining redirect semantics.
Prefer explicit HTMX redirect/location response headers when navigation is
intended. Preserve meaningful HTTP status codes for validation and permission
errors.

## 4. View and action contract

Every view should declare or inherit a consistent metadata contract:

- `view_name`, `route_name`, `fragment_name`, `template_name`
- `allowed_methods`, `authentication`, `permissions`
- `response_modes` (document, fragment, data, stream)
- `actions` (named server actions with method, URL name, permission, and
  response contract)
- `workflow` (optional ordered workflow definition)

A view audit must classify all HTTP method variations, not assume every
mutation is a POST. Keep Django semantics: GET/HEAD are safe; mutations use
POST/PUT/PATCH/DELETE; unsupported methods return 405 with `Allow`.

### 4.1 Action definition (proposed API, not yet implemented)

```python
from django_fusion.workflows import ActionSpec, ViewContract

class OrderDetailView(ViewContract):
    template_name = "orders/detail.html"
    fragment_name = "orders.detail"

    actions = (
        ActionSpec(
            name="approve",
            method="POST",
            route_name="orders:approve",
            permission="orders.approve_order",
            response="fragment",
            target="#order-status",
        ),
        ActionSpec(
            name="cancel",
            method="POST",
            route_name="orders:cancel",
            permission="orders.cancel_order",
            response="fragment",
            target="#order-status",
        ),
    )
```

The action registry must generate metadata for templates and diagnostics, not
replace Django URL resolution or permission enforcement. The server must
re-check permissions for every request.

## 5. Ordered workflow nodes

A workflow is a server-side sequence/graph of small, testable nodes. It is not
a client-side sequence of arbitrary JavaScript callbacks.

### 5.1 Node contract

Each node has:

- `id`: stable unique identifier.
- `kind`: registered node handler, never an import path supplied by a user.
- `order`: integer ordering for simple linear workflows.
- `depends_on`: optional node IDs for dependency ordering.
- `enabled`: boolean.
- `when`: named predicate registered in Python; no eval/exec.
- `config`: validated JSON-compatible settings.
- `inputs` / `outputs`: declared data keys.
- `on_success` / `on_error`: explicit transition policy.
- `timeout`, `retry`, and `idempotency_key` where applicable.

Ordering rules:
1. If only `order` is supplied, execute ascending order, then stable ID.
2. If `depends_on` is supplied, topologically sort and reject cycles.
3. A node cannot depend on a disabled or missing node unless the workflow
   explicitly declares a skip policy.
4. Reordering is a definition change and must be versioned/audited.
5. Node configuration is schema-validated before execution.
6. Side-effecting nodes must declare idempotency and transaction behavior.

### 5.2 Node kinds

Initial built-ins should stay small:

| Node kind | Responsibility | Example |
|---|---|---|
| `validate` | Validate input/schema | Validate order payload |
| `authorize` | Check server-side policy | Check approve permission |
| `query` | Read through Django ORM | Load order and lines |
| `transform` | Pure data transformation | Build response context |
| `form` | Bind/validate Django form | Validate submitted values |
| `mutate` | Persist through service/model layer | Update order state |
| `emit_event` | Emit a named domain/client event | `order.updated` |
| `render` | Render full/fragment template | `orders/_status.html` |
| `respond` | Return redirect/HTML/JSON/SSE | HTMX fragment response |

No arbitrary Python, shell, SQL, template, or JavaScript execution from
workflow configuration. Use registered handlers, explicit permissions,
validated schemas, and a restricted context object.

### 5.3 Example workflow definition (illustrative)

```python
APPROVE_ORDER = WorkflowSpec(
    name="orders.approve",
    version=1,
    nodes=(
        NodeSpec(id="load", kind="query", order=10,
                 config={"query": "orders.get_for_update"}),
        NodeSpec(id="permission", kind="authorize", order=20,
                 depends_on=("load",),
                 config={"permission": "orders.approve_order"}),
        NodeSpec(id="validate", kind="validate", order=30,
                 depends_on=("load", "permission"),
                 config={"schema": "orders.approval"}),
        NodeSpec(id="save", kind="mutate", order=40,
                 depends_on=("validate",),
                 config={"service": "orders.approve"}),
        NodeSpec(id="event", kind="emit_event", order=50,
                 depends_on=("save",),
                 config={"event": "order.updated"}),
        NodeSpec(id="render", kind="render", order=60,
                 depends_on=("event",),
                 config={"template": "orders/_status.html"}),
    ),
)
```

### 5.4 Workflow execution guarantees

- Django owns database transactions and ORM operations.
- Validate and authorize before mutation.
- Use `transaction.atomic()` around coherent database changes.
- Use `transaction.on_commit()` for external notifications/events.
- Do not retry a non-idempotent side effect automatically.
- Record workflow ID/version, node ID, outcome, duration, and correlation ID.
- Never log credentials, CSRF tokens, session values, or full sensitive payloads.
- Provide dry-run/trace mode for staff diagnostics, with side effects disabled.
- Keep the workflow runner independent of HTMX and Alpine. A normal form POST
  and an HTMX request must execute the same server workflow.

## 6. Component ERD

The following is the conceptual target model. It is a design ERD, not a claim
that these database tables already exist. Prefer Python definitions first;
persist workflow definitions only when editing/versioning them at runtime is
an actual requirement.

```mermaid
erDiagram
    DJANGO_VIEW ||--o{ VIEW_ACTION : exposes
    DJANGO_VIEW ||--o{ VIEW_COMPONENT : renders
    DJANGO_VIEW ||--o| WORKFLOW : invokes
    VIEW_COMPONENT ||--o{ COMPONENT_ATTRIBUTE : declares
    VIEW_COMPONENT ||--o{ COMPONENT_EVENT : emits_or_handles
    VIEW_ACTION ||--o{ ACTION_ATTRIBUTE : configures
    WORKFLOW ||--|{ WORKFLOW_NODE : contains
    WORKFLOW_NODE ||--o{ NODE_ATTRIBUTE : configures
    WORKFLOW_NODE }o--o{ WORKFLOW_NODE : depends_on
    WORKFLOW_NODE ||--o{ NODE_EXECUTION : records
    WORKFLOW ||--o{ WORKFLOW_EXECUTION : runs
    WORKFLOW_EXECUTION ||--|{ NODE_EXECUTION : contains
    DJANGO_VIEW {
        string view_id PK
        string route_name
        string fragment_name
        string template_name
        json response_modes
        json allowed_methods
    }
    VIEW_ACTION {
        string action_id PK
        string view_id FK
        string name
        string method
        string route_name
        string permission
        string response_mode
    }
    VIEW_COMPONENT {
        string component_id PK
        string view_id FK
        string template_path
        string fragment_name
        string role
    }
    COMPONENT_ATTRIBUTE {
        string attribute_id PK
        string component_id FK
        string namespace
        string name
        json value_schema
    }
    COMPONENT_EVENT {
        string event_id PK
        string component_id FK
        string event_name
        string direction
    }
    ACTION_ATTRIBUTE {
        string attribute_id PK
        string action_id FK
        string namespace
        string name
        json value
    }
    WORKFLOW {
        string workflow_id PK
        string name
        int version
        bool enabled
        string entry_node
    }
    WORKFLOW_NODE {
        string node_id PK
        string workflow_id FK
        string kind
        int order
        bool enabled
        json config
        json inputs
        json outputs
    }
    NODE_ATTRIBUTE {
        string attribute_id PK
        string node_id FK
        string name
        json value
    }
    WORKFLOW_EXECUTION {
        string execution_id PK
        string workflow_id FK
        int workflow_version
        string status
        datetime started_at
        datetime finished_at
    }
    NODE_EXECUTION {
        string node_execution_id PK
        string execution_id FK
        string node_id FK
        string status
        int attempt
        int duration_ms
    }
```

Relationship notes:
- A view may expose many actions and render many components.
- A component declares HTMX/Alpine attributes and named events, but those
  attributes do not grant server permissions.
- A view may invoke zero or one workflow per action initially. Nested workflow
  composition should wait until execution semantics are proven.
- Workflow definitions are versioned. Executions pin the exact workflow version.
- Node dependencies are a directed acyclic graph; `order` is the simple
  sequential convenience, not a replacement for dependency edges.

## 7. In-project ERD explorer

### Proposed route

`/__fusion__/architecture/components/`

This route is **planned**, not currently available. It should be mounted only
when `DEBUG=True` or an explicit `FUSION_ENABLE_ARCHITECTURE_EXPLORER=True`
setting is enabled, and require staff/superuser permission. It must not be
publicly exposed by default.

Proposed UI:
- Mermaid ERD view with zoom/pan and selectable entities.
- Component → View → Action → Workflow → Node relationship navigation.
- Filters by app, view class, component template, HTMX attributes, Alpine
  directives, response mode, and workflow node kind.
- Source file/line references for each discovered relationship.
- Inventory coverage and unresolved/dynamic-attribute warnings.
- Export Mermaid source and JSON inventory.
- Read-only by default. Editing workflow definitions is a separate feature
  requiring explicit permissions, validation, audit history, and CSRF.

Implementation choices:
1. Generate a static ERD/inventory from source introspection and scanner output.
2. Serve the explorer through a Django staff-only view and bundled local assets.
3. Keep Mermaid source as the canonical export format.
4. Never execute source code or import arbitrary project modules merely to draw
   the ERD. Prefer static AST/template analysis plus explicitly registered
   runtime metadata.

## 8. Django-only base package and optional integrations

### Target packaging contract

The base installation must declare only:

```toml
[project]
dependencies = [
    "Django>=4.2",
]
```

The prior DF-024 decision remains binding: remove `django-bolt`, its `bolt` extra,
its adapter package/imports, and its related shims completely. Do not preserve a
compatibility shim or reintroduce Bolt as an optional extra. Rebuild the first-party
API surface independently, as documented in DF-024.

Every other third-party dependency moves to a named extra, or is removed /
replaced with Python standard library and Django APIs where appropriate.

Proposed extras (final names must follow the audited import graph):

| Extra | Optional packages | Feature |
|---|---|---|
| `wagtail` | `wagtail` | Wagtail blocks, pages, snippets, integrations |
| `config` | `dynaconf` | Dynaconf settings loader |
| `branding` | `django-colorfield`, `colorama` | Color model/admin fields and terminal styling |
| `plugins` | `pluggy` | Third-party hook/entry-point integration |
| `schemas` | `pydantic[email]` | Typed schemas and email validation |
| `logging` | `structlog` | Structured logging adapter |
| `utilities` | `attrs` | Attrs-based helper models, if retained |
| `tables` | `django-tables2` | Table adapter |
| `auth` | `django-allauth` | Allauth adapter |
| `webpack` | `django-webpack-loader` | Webpack bundle integration |
| `tasks` | `dramatiq[redis]`, `apscheduler` | Background task adapters |
| `test` / `dev` | test/build/lint tools | Development only |

Do not add a dependency merely because it is installed in the consuming project.
An integration is available only when its extra is installed and its feature is
enabled. Feature detection must be lazy and produce a precise installation hint
when a user invokes an unavailable integration.

### Required refactor before changing metadata

1. Search every import of `wagtail`, `dynaconf`, `colorfield`, `colorama`,
   `attrs`, `pluggy`, `pydantic`, `structlog`, `httpx`, `requests`,
   `redis`, `dramatiq`, `apscheduler`, `django_tables2`, and `allauth`.
2. Classify each import as core, optional integration, test-only, or dead code.
3. Move optional imports into integration modules / functions; avoid eager
   imports from `django_fusion.__init__`, AppConfig, URL modules, and core APIs.
4. Replace small core uses with stdlib/Django where that reduces dependency
   surface without degrading behavior. Do not create weak home-grown clones of
   mature libraries just to remove a dependency.
5. Split Wagtail-only models, apps, routes, template tags, and checks behind
   `django-fusion[wagtail]`. A Django-only install must not import Wagtail.
6. Make optional AppConfigs and URL includes conditional and idempotent.
7. Regenerate `uv.lock`; verify the base lock/install contains Django only.
8. Test in isolated environments: Django-only, each extra independently, and
   all-extras.
9. Build sdist/wheel and inspect metadata to ensure no accidental dependency
   leaks. Test imports and `django check` without optional packages.

Important: `attrs`, `pluggy`, `pydantic`, and `structlog` are currently in
base metadata. Do not simply delete them from `pyproject.toml`: first audit
whether core modules import them at import time. The same applies to Wagtail,
Dynaconf, django-colorfield, and Colorama.

### Naming clarification

The request mentioned "colorlib" and "ligs". This plan maps the likely intended
packages to the currently declared `django-colorfield` and `colorama`, but
does not assume that "colorlib" or "ligs" are actual distribution names. Confirm
the exact package names before adding any new distribution.

## 9. Implementation phases

### Phase 0 — Baseline and inventory
- Read `AGENTS.md`, project conventions, canonical import map, and tests.
- Build the view/template/dependency inventory.
- Record current behavior and known response variations.
- Add golden tests for existing fragment and render-mode behavior.

### Phase 1 — HTMX/Alpine conventions
- Define attribute metadata and safe rendering helpers.
- Add component-level conventions and examples.
- Normalize target IDs, fragment names, loading/error states, and event names.
- Test normal browser fallback and HTMX requests side by side.

### Phase 2 — View contracts and actions
- Add a view/action metadata protocol without forcing every view to inherit a
  new base class.
- Adapt existing generic CRUD actions and ModelViewset actions incrementally.
- Validate method, permission, CSRF, and response-mode contracts.
- Add a report showing views not yet migrated.

### Phase 3 — Workflow engine
- Implement immutable `WorkflowSpec`, `NodeSpec`, `ActionSpec`, and registered
  node handlers.
- Add stable ordering, dependency sorting, cycle detection, enable/disable,
  named predicates, validation, trace records, and transaction hooks.
- Keep execution synchronous initially; add async/background execution only
  behind a separate backend contract.
- Ensure standard Django and HTMX requests call the same workflow.

### Phase 4 — ERD and explorer
- Generate JSON inventory and Mermaid ERD.
- Add protected route `/__fusion__/architecture/components/`.
- Add source links, filters, export, and coverage warnings.
- Verify it is absent or denied in production by default.

### Phase 5 — Django-only distribution
- Complete optional import isolation and Wagtail split.
- Move optional dependencies to extras or replace/remove after usage audit.
- Remove eager dependency imports and update docs/install instructions.
- Regenerate lockfile and test clean minimal environments.

### Phase 6 — Migration and release
- Migrate built-in views/templates by domain, not with a risky global rewrite.
- Keep compatibility adapters for one deprecation window where appropriate.
- Add release notes and migration guide.
- Publish only after base-install, per-extra, all-extra, security, and coverage
  tests pass.

## 10. Acceptance criteria

- A clean `pip install django-fusion` installs Django as the only runtime
  dependency.
- A minimal Django project can import the package, configure its app, run
  `django check`, render a component, and use basic routing without Wagtail or
  optional packages.
- Installing `django-fusion[wagtail]` enables Wagtail integrations; omitting
  it does not break unrelated features.
- Dynaconf, django-colorfield, Colorama, and other integrations are imported
  only when their features are selected.
- Every built-in view/action has an inventory entry and a declared response
  contract or an explicit "unclassified" warning.
- HTMX and Alpine responsibilities do not overlap by default.
- Every mutation is protected by server-side authentication, authorization,
  CSRF, validation, and method restrictions.
- Workflow node ordering is deterministic; cycles and invalid dependencies
  fail validation before execution.
- The same workflow produces equivalent domain outcomes for normal and HTMX
  requests.
- The ERD is generated from current metadata and the explorer is staff-only.
- Existing fragment names, component rendering, render modes, and documented
  import paths remain covered by regression tests.

## 11. Prompts for phased implementation

### Prompt 1 — Audit only
"Inspect the entire django-fusion repository. Build a source-grounded inventory
of every Django view, viewset, component, template, HTTP method, response type,
HTMX attribute, Alpine directive, and third-party import. Do not modify code.
Return file/line references, uncertain findings, and a migration risk report."

### Prompt 2 — HTMX/Alpine contract
"Implement the documented HTMX/Alpine responsibility contract using existing
fragment_name, render-mode, and component systems. Do not add another router or
fragment registry. Add tests for normal browser, HTMX, validation, redirects,
and response events."

### Prompt 3 — Actions and workflow
"Implement ActionSpec, WorkflowSpec, NodeSpec, registered handlers, stable
ordering, dependency validation, cycle detection, and secure execution. Keep
Django ORM and transaction ownership in Django. Do not execute arbitrary code
from node configuration. Integrate one representative CRUD action first."

### Prompt 4 — ERD explorer
"Generate component/view/action/workflow ERD and JSON inventory from static
analysis plus registered metadata. Add the staff-only, DEBUG-gated
/__fusion__/architecture/components/ explorer. Never expose source internals
or allow public workflow editing."

### Prompt 5 — Django-only package
"Audit all runtime imports and refactor optional integrations so the base
django-fusion distribution depends on Django only. Split Wagtail and optional
packages into extras, use lazy feature detection, regenerate uv.lock, and test
Django-only plus every extra in isolated environments. Do not delete a package
from metadata until its eager imports and usage are resolved."

### Prompt 6 — Migration and release
"Migrate built-in views/templates in small domains, keep regression coverage,
update the docs/index/readme/changelog, and verify wheel metadata and clean
installation matrices before release."
