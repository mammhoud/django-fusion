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

## 12. Delivery strategy and timeline options

These are planning estimates, not committed delivery dates. They assume one
experienced maintainer, an existing test suite that can be run locally, and no
major upstream Django/Wagtail compatibility surprises. Calendar time changes
with team size, review latency, and the amount of legacy behavior discovered
during Phase 0.

### 12.1 Timeline choices

| Option | Estimated duration | Staffing assumption | Delivery style | Risk |
|---|---:|---|---|---|
| A — Incremental / safest | 10–14 weeks | 1 engineer, part-time review | Sequential phases; migrate by module | Lowest integration risk, longest elapsed time |
| B — Balanced / recommended | 7–9 weeks | 2 engineers with shared architecture ownership | Audit and packaging work overlap; staged integration | Moderate risk and good feedback cadence |
| C — Accelerated | 4–6 weeks | 3 engineers plus dedicated reviewer/QA | Parallel workstreams with strict interfaces and daily integration | Highest merge, regression, and review risk |

Do not parallelize changes to the same package metadata, routing contracts, or
shared component registry without an explicit owner. More people do not make
shared mutable architecture magically parallel.

### 12.2 Option A — Incremental timeline

| Week | Work | Exit gate |
|---|---|---|
| 1–2 | Phase 0 inventory, baseline tests, dependency/import graph | Audit report reviewed |
| 3 | Phase 1 HTMX/Alpine conventions | Golden request/response tests pass |
| 4–5 | Phase 2 view/action contracts and first migrated modules | Legacy and new views behave equivalently |
| 6–7 | Phase 3 workflow engine and one CRUD workflow | Ordering, permissions, transaction, and idempotency tests pass |
| 8 | Phase 4 ERD generator and protected explorer | Inventory/ERD match registered metadata |
| 9–11 | Phase 5 Django-only isolation and extras | Minimal install and extra matrix pass |
| 12–14 | Phase 6 migration, performance review, docs, release candidate | Release checklist complete |

### 12.3 Option B — Balanced timeline (recommended)

| Week | Workstream 1 | Workstream 2 | Workstream 3 |
|---|---|---|---|
| 1 | Repository/view/template audit | Dependency/import audit | Baseline test + benchmark harness |
| 2 | HTMX/Alpine contract | Optional import boundary design | Benchmark baseline report |
| 3 | Attribute helpers and component examples | Django-only core refactor | View/action contract tests |
| 4 | Migrate first view domains | Workflow contracts and node registry | ERD inventory generator |
| 5 | CRUD workflow integration | Dependency extras and isolated installs | ERD explorer UI/API |
| 6 | Migrate remaining prioritized views | Wagtail/optional integration isolation | Performance comparison + regression |
| 7 | Security, edge cases, docs | Packaging/build matrix | Release candidate and migration guide |
| 8–9 | Contingency, fixes, supported-version matrix | Optional integrations validation | Final performance report and release |

The workstreams must share stable interfaces:
- Workstream 1 owns HTMX/Alpine conventions and view migration.
- Workstream 2 owns workflow execution and dependency boundaries.
- Workstream 3 owns inventory, ERD, benchmark harness, and release evidence.
A single architecture owner approves changes to shared contracts.

### 12.4 Option C — Accelerated timeline

| Week | Parallel deliverables | Required control |
|---|---|---|
| 1 | Audit + benchmark baseline + dependency graph | Architecture owner signs off inventory |
| 2 | HTMX/Alpine contract + optional import refactor + ERD scanner | Frozen public interfaces |
| 3 | View/action migration + workflow engine + explorer | Daily integration and test gates |
| 4 | Django-only matrix + workflow integration + performance runs | Dedicated regression/security review |
| 5 | Full migration, docs, compatibility checks | Release candidate only if all gates pass |
| 6 | Contingency, fixes, supported-version validation | No scope expansion |

Option C is viable only if the repository audit finds manageable coupling and
the team can keep separate ownership boundaries. Otherwise, it merely compresses
the time available to discover defects.

### 12.5 Mermaid Gantt blueprint

The following is an illustrative schedule for Option B. It starts at project
week 1, not a calendar date.

```mermaid
gantt
    title django-fusion Balanced Delivery Plan
    dateFormat YYYY-MM-DD
    axisFormat Week %W
    section Discovery
    View and template inventory       :a1, 2027-01-04, 2w
    Dependency and import audit       :a2, 2027-01-04, 2w
    Baseline tests and benchmarks     :a3, 2027-01-04, 2w
    section Interaction and Views
    HTMX Alpine contract              :b1, after a1, 1w
    Attribute helpers and view APIs   :b2, after b1, 1w
    View migration                    :b3, after b2, 3w
    section Workflow and ERD
    Workflow contracts and runner     :c1, after b1, 3w
    ERD inventory and generator       :c2, after a1, 2w
    Protected ERD explorer            :c3, after c2, 2w
    section Packaging
    Optional dependency isolation     :d1, after a2, 4w
    Django-only install matrix        :d2, after d1, 1w
    section Verification
    Security and regression           :e1, after b3, 1w
    Performance comparison            :e2, after c1, 2w
    Release candidate and docs        :e3, after d2, 2w
```

Calendar dates in the Mermaid source are placeholders for a sample start week.
When implementation is approved, replace them with the actual kickoff date and
recalculate the schedule from real team availability.

### 12.6 Decision gates

- Gate 0 — Scope: audit coverage and current behavior are understood.
- Gate 1 — Contract: normal Django and HTMX request/response behavior is stable.
- Gate 2 — Workflow: one representative CRUD workflow passes security and
  transaction tests.
- Gate 3 — Architecture explorer: generated ERD agrees with source inventory.
- Gate 4 — Packaging: Django-only and each optional extra install independently.
- Gate 5 — Performance: measured results meet agreed budgets or have documented
  trade-offs and no material regression.
- Gate 6 — Release: supported Django/Python matrix, docs, wheel metadata,
  security, and rollback/migration guidance are approved.

## 13. Potential performance reports for the blueprints

Performance reporting is part of the architecture deliverable, not a final
screenshot added after implementation. Each blueprint should state its
hypothesis, baseline, workload, metric, target budget, measured result, and
decision. A report must distinguish measured values from estimates.

### 13.1 Report set

| Report ID | Blueprint | What to measure | Comparison |
|---|---|---|---|
| PERF-01 | View and response modes | p50/p95/p99 latency, throughput, error rate | Full page vs HTMX fragment vs JSON |
| PERF-02 | HTMX interaction | Request count, response bytes, DOM swap time, duplicate requests | Current templates vs standardized attributes |
| PERF-03 | Alpine local state | JS bundle size, initialization time, interaction latency | Local Alpine state vs unnecessary server round-trips |
| PERF-04 | Workflow engine | Total duration, per-node duration, node overhead, allocations | Direct view path vs workflow path |
| PERF-05 | Component rendering | Cold/warm render time, template lookup, cache hit ratio | Existing component rendering vs optimized path |
| PERF-06 | Django-only packaging | Install time, wheel size, import time, dependency count | Current base vs Django-only base |
| PERF-07 | Optional integrations | Import/startup overhead and feature-specific latency | Base install vs each selected extra |
| PERF-08 | Database behavior | Query count, query duration, rows read, transaction duration | Existing CRUD vs migrated workflow |
| PERF-09 | Streaming/SSE | Time to first event, event delay, open connections, memory per connection | Current SSE path vs any proposed optimization |
| PERF-10 | Runtime resource use | RSS, CPU, event-loop/thread usage, worker saturation | Same workload and deployment settings |

### 13.2 Required benchmark scenarios

Use a repeatable workload and record:
- Python and Django versions, OS, CPU, RAM, database and version.
- Debug mode, worker count, ASGI/WSGI server, concurrency, and cache state.
- Dataset size, endpoint mix, authentication mode, and request payload sizes.
- Warm-up duration, measurement duration, number of repetitions, and confidence
  interval or run-to-run spread.
- Commit SHA, dependency lock hash, benchmark script version, and configuration.

At minimum benchmark these paths:
1. Standard Django full-page view.
2. Same view returning an HTMX fragment.
3. Same view returning JSON/data.
4. Same action executed directly and through the workflow runner.
5. Component render cold and warm.
6. Django-only startup/import and startup with each optional extra.
7. Database-heavy CRUD at low and representative concurrency.
8. SSE only if the deployment actually uses SSE.

Never compare different payloads, database states, cache states, worker counts,
or security checks and call the result a framework speedup.

### 13.3 Suggested initial performance budgets

These are provisional engineering budgets to validate against the current
baseline. They are not claims about current django-fusion performance.

| Area | Initial budget / guardrail |
|---|---|
| Workflow overhead | p95 overhead no more than 10% over the equivalent direct path for a workflow with 3–5 lightweight nodes |
| HTMX fragment payload | At least 30% smaller than the equivalent full-page response for representative fragment interactions |
| Duplicate interactions | Zero duplicate mutation requests in tested rapid-click/retry scenarios |
| View latency regression | No more than 5% p95 regression for unchanged non-workflow views |
| Component warm render | No more than 5% p95 regression versus baseline |
| Django-only import | No optional integration imported during a clean minimal install |
| Base distribution | Django is the only runtime dependency in wheel metadata |
| Database queries | No unexplained query-count increase for migrated CRUD actions |
| Error rate | No increase under the same load and test conditions |
| Memory | No unbounded growth during sustained request/stream tests |

Targets must be reviewed after Phase 0. If the existing baseline is already
outside a proposed budget, record the baseline and prioritize realistic
improvements rather than manipulating the test to produce a green chart.

### 13.4 Report format

Every performance report should include:

1. Summary and decision: pass, investigate, or regression accepted.
2. Blueprint and commit SHA.
3. Hypothesis and expected trade-off.
4. Environment and exact reproduction command.
5. Workload profile and sample size.
6. Results: p50/p95/p99, throughput, errors, bytes, CPU, memory, and DB queries
   where applicable.
7. Baseline vs candidate tables and charts.
8. Statistical spread and known limitations.
9. Profiling evidence for regressions.
10. Follow-up issue, owner, and retest condition.

Recommended generated artifacts:
- `docs/reports/performance/summary.md`
- `docs/reports/performance/results.json`
- `docs/reports/performance/view-latency.md`
- `docs/reports/performance/workflow-nodes.md`
- `docs/reports/performance/package-footprint.md`
- `docs/reports/performance/component-rendering.md`

Store raw benchmark outputs as CI artifacts when large. Commit only stable,
reviewable summaries and reproducible scripts; do not commit machine-specific
temporary files as if they were portable results.

### 13.5 Performance instrumentation blueprint

Instrument at explicit boundaries:
- Django middleware: request ID, route, method, response mode, status, total time.
- View/action boundary: handler duration and selected response mode.
- Workflow runner: workflow/version and per-node duration/outcome.
- Component renderer: component/fragment identity, render duration, cache result.
- Database: query count and aggregate time in benchmark/test mode; use Django
  database instrumentation rather than logging SQL parameters.
- HTMX: request/response size and request lifecycle timing in browser tests.
- Package startup: import-time profiling in a clean subprocess.

Use monotonic clocks for durations. Keep labels low-cardinality: do not use
user IDs, raw URLs with arbitrary parameters, or request payloads as metric
labels. Avoid storing sensitive form data or session contents.

### 13.6 CI performance policy

- Pull requests run a short smoke benchmark and compare only on a stable runner.
- Nightly CI runs the representative concurrency and resource suite.
- Release candidates run the full benchmark matrix.
- A performance regression threshold should trigger investigation, not automatic
  claims that a candidate is faster or slower from one noisy run.
- Keep benchmark baselines versioned and update them only with an explanation,
  environment metadata, and reviewer approval.

## 14. Recommended decision

Use **Option B — Balanced (7–9 weeks)** as the planning baseline. It provides
enough overlap to shorten elapsed time without forcing workflow design,
dependency surgery, and view migration into one high-risk rewrite.

Keep Option A as the fallback if the Phase 0 audit finds tightly coupled
optional imports or fragile rendering behavior. Use Option C only when the
team has dedicated owners, reliable CI, and frozen interface contracts.

Do not start the broad view migration or remove runtime dependencies before the
inventory, baseline tests, and dependency graph are reviewed. The audit is the
evidence that makes the schedule credible.


## Cross-blueprint governance

This document is tracked as BP-002, BP-004, BP-006, BP-009, BP-011 and BP-012 in the [central Blueprint Registry](BLUEPRINTS.md). The wider view/viewset/action adapter architecture is in [DF-033](33-view-architecture-and-viewsets-blueprint.md). Implement the shared view/action contract before the workflow runner or graph explorer.


## 9. Alpine attribute system and safe enhancement contract

This section expands the attribute plan from a short list into a typed, validated rendering contract. It is a target design, not a claim that a complete Alpine attribute compiler currently exists.

### 9.1 Attribute groups

| Group | Attributes / directives | Intended responsibility | Validation |
|---|---|---|---|
| Component state | `x-data`, `x-init`, `x-id` | Initialize a small local component and stable IDs | Prefer registered component names and JSON-compatible initial state; restrict executable expressions |
| Visibility | `x-show`, `x-if`, `x-cloak` | Conditional presentation | Bind only to local state; preserve accessible fallback |
| Binding | `x-bind`, `:class`, `:style`, `:aria-*`, `:disabled` | Reflect local state into DOM attributes | Allowlist target attributes; escape values |
| Input state | `x-model`, `x-model.lazy`, `x-model.debounce`, `x-model.number`, `x-model.trim` | Local form state and input ergonomics | Django remains final parser/validator; avoid duplicate state stores |
| Events | `x-on:`, `@click`, `@keydown`, `@submit`, `@change` | Local UI events and named integration events | Event names and modifiers are allowlisted; unsafe mutations go through registered server actions |
| Effects | `x-effect`, `$watch` | Derive local UI state | No network calls, authorization decisions or hidden persistence |
| Refs and focus | `x-ref`, `$refs`, `$nextTick`, `$dispatch` | Focus, DOM coordination and local custom events | Scope to the component; avoid leaking arbitrary DOM references |
| Lifecycle | `x-init`, `x-destroy` where supported by the pinned Alpine version | Initialize and clean up local behavior | Cleanup listeners/subscriptions on fragment removal |
| Transitions | `x-transition` and modifiers | Local visual transitions | Respect reduced-motion preferences |
| Teleport / ignore | `x-teleport`, `x-ignore` | Advanced DOM placement / third-party ownership | Explicitly reviewed; avoid breaking HTMX swap boundaries |
| HTMX bridge | `hx-on::before-request`, `hx-on::after-request`, `htmx:*` events | Synchronize pending/error/success UI | HTMX owns network lifecycle; Alpine reacts to named events |

The supported directive list must be pinned to the Alpine major/minor version shipped by the consuming application. Do not silently assume every directive or modifier is available in every Alpine release.

### 9.2 Attribute metadata model

Represent attributes as structured metadata before rendering:

| Field | Meaning |
|---|---|
| `namespace` | `html`, `aria`, `data`, `htmx`, or `alpine` |
| `name` | Attribute/directive name, such as `x-model` or `hx-post` |
| `value_kind` | `literal`, `json`, `registered_expression`, or `route_reference` |
| `value` | Validated value; never an untrusted executable string |
| `scope` | `element`, `component`, `form`, or `view` |
| `source` | Framework default, component declaration, plugin, or application override |
| `version` | Optional frontend contract version |
| `safety` | Validation policy identifier, not a user-controlled trust flag |

Rules:
- Keep the original Django widget/template attribute APIs usable where they are already public.
- Normalize and validate attributes at a single rendering boundary.
- Reject duplicate/conflicting declarations such as two different `hx-post` routes on one action element.
- HTML-escape ordinary values. Do not use Django `mark_safe` on assembled attribute strings.
- Treat Alpine expressions as executable code. Only trusted application-authored or registered expressions may be emitted; never interpolate user input into an expression.
- Prefer named Alpine components registered in a local bundle over large inline `x-data` expressions.
- JSON-encode initial state and keep it small. Do not embed secrets, permission decisions, whole model objects or large form payloads.
- Do not let a plugin bypass the attribute allowlist or emit arbitrary script tags.
- Unknown attributes are reported by the inventory scanner and rejected or explicitly allowed by policy, not silently accepted.

### 9.3 State ownership and synchronization

- Alpine state is ephemeral presentation state: open panels, selected local tab, local preview, focus and pending indicator.
- Django form values are submitted through native form fields and validated on the server.
- HTMX request state belongs to HTMX. Alpine may mirror a pending flag for presentation, but must clear it on success, error, abort and fragment replacement.
- Persisted domain state belongs to Django and the database. A local Alpine toggle is not a persisted mutation until a registered server action accepts and validates it.
- Avoid maintaining duplicate values in both `x-model` and a second hand-written JavaScript store.
- For fragment swaps, initialize behavior once and clean up removed components/listeners. Prefer delegated/document-level HTMX events where appropriate.

### 9.4 Example: named Alpine component reacting to HTMX

~~~html
<div x-data="fusionActionPanel({ pending: false, error: null })"
     @htmx:before-request="pending = true; error = null"
     @htmx:after-request="pending = false">
  <button type="button" :disabled="pending" :aria-busy="pending.toString()">
    <span x-show="!pending">Refresh</span>
    <span x-show="pending" x-cloak>Loading…</span>
  </button>
  <p x-show="error" x-text="error" role="alert"></p>
</div>
~~~

The named component should be registered in the project's local Alpine bundle. This example illustrates state ownership only; the actual request remains an HTMX request declared on the relevant action/form element.

## 10. Server action sender/reader and HTML action contract

The action pipeline must define both sides explicitly: how HTML sends an action intent and how Django reads, resolves, validates and executes it. The browser may identify an action, but it never chooses the permission or Python handler.

### 10.1 Action identity and declaration

Each action declaration should expose stable, non-secret metadata:

- `action_id`: stable unique identifier.
- `name`: human-readable/action name.
- `route_name`: Django URL name or registered route reference.
- `method`: allowed HTTP method.
- `input_schema`: named schema/form contract.
- `permission`: server-side permission policy identifier.
- `response_mode`: full HTML, fragment, JSON, redirect or stream.
- `target`: optional stable DOM target for fragment updates.
- `workflow`: optional registered workflow ID/version.
- `idempotency`: whether the operation requires an idempotency key.
- `events`: named success/failure events safe to expose to the browser.

Do not expose Python callable paths, internal service names, secrets, or permission outcomes as trusted client data.

### 10.2 Sender: HTML and HTMX

Use real HTML semantics as the baseline:

~~~django
<form method="post"
      action="{% url 'orders:approve' order.pk %}"
      hx-post="{% url 'orders:approve' order.pk %}"
      hx-target="#order-status"
      hx-swap="outerHTML"
      hx-sync="this:replace"
      data-fusion-action="orders.approve"
      data-fusion-action-version="1">
  {% csrf_token %}
  <input type="hidden" name="action_id" value="orders.approve">
  <button type="submit" name="intent" value="approve">
    Approve
  </button>
</form>
~~~

Sender rules:
- Native `action`, `method`, named submit controls and form fields remain usable without JavaScript.
- HTMX enhances the same route; it does not create a parallel endpoint or bypass normal form parsing.
- Use `data-fusion-action` only as a diagnostic/stable DOM hook, not as proof that the request is authorized.
- For button-driven actions without a form, use a real form with a submit button rather than relying on a click handler to synthesize an unsafe request.
- Include CSRF tokens for unsafe internal requests. Do not put CSRF tokens in `data-*`, Alpine state or URLs.
- Send only declared inputs. Do not serialize an entire DOM subtree by default.
- Use `hx-include` or declared form fields only when the action schema requires them.
- Use an idempotency key for high-impact or retryable mutations, generated and validated under a documented policy.
- Never allow the client to supply a permission name, handler name, workflow implementation, arbitrary redirect URL or response template.

### 10.3 Reader: Django request and action resolver

The server-side reader follows this sequence:

~~~mermaid
flowchart TD
  A[Receive Django HttpRequest] --> B[Resolve Django URL pattern]
  B --> C[Resolve registered action by route and method]
  C --> D[Authenticate principal]
  D --> E[Check action and object permissions]
  E --> F[Parse declared form / JSON input]
  F --> G[Validate schema and CSRF]
  G --> H{Valid and authorized?}
  H -- No --> I[Return correct 400 / 403 / 404 / 405 response]
  H -- Yes --> J[Run registered handler or workflow]
  J --> K[Apply transaction and idempotency rules]
  K --> L[Build typed response contract]
  L --> M{Request response mode}
  M --> N[Full HTML or redirect]
  M --> O[HTMX fragment / OOB response]
  M --> P[JSON or stream]
~~~

Reader rules:
- Resolve the endpoint through Django's URL resolver. Do not dispatch by trusting a posted `action_id` alone.
- Match the registered action against the resolved route, HTTP method and view metadata.
- Authenticate and re-check global and object-level permissions on every request.
- Parse `request.POST` and `request.FILES` for form submissions; parse JSON only when the declared content type and endpoint contract permit it.
- Treat hidden fields, `data-fusion-action`, `hx-* `, and Alpine state as untrusted request metadata.
- Validate CSRF using Django's normal middleware/token mechanism for unsafe methods.
- Validate input with the declared Django Form/Serializer/schema and reject unknown fields according to the endpoint policy.
- Execute the same handler/workflow for normal HTML and HTMX submissions. Response negotiation changes rendering, not business behavior.
- Return 405 with `Allow` for unsupported methods; preserve 400/403/404 semantics.
- Normalize errors without leaking stack traces, secrets or permission internals.
- Record action ID/version, request correlation ID, actor reference, outcome and duration in safe audit metadata.

### 10.4 Action response and browser event contract

| Outcome | Full HTML | HTMX | Alpine/browser event |
|---|---|---|---|
| Success | PRG redirect or page | Declared fragment/OOB response | Named success event after server success |
| Validation error | Bound form with errors | Bound form/error fragment | Optional validation event; field errors remain server output |
| Permission denied | 403 page | 403/error fragment | No success event |
| Missing object | 404 page | 404/error fragment | No success event |
| Conflict / duplicate | Conflict page or form state | Conflict fragment | Optional conflict event |
| Unexpected error | Safe 500 page | Safe error fragment/status | Generic failure event only |

Use response headers such as HTMX trigger headers only for documented, non-sensitive event names and small payloads. Never treat a client event as proof that a transaction committed. Emit success events after the database transaction commits; use `transaction.on_commit()` for external side effects where appropriate.

## 11. HTML I/O enhancement plan

This workstream makes HTML input/output a first-class, testable contract across full pages, fragments and data responses. It complements DF-032, which owns detailed forms and tables.

### 11.1 Input pipeline

- Native HTML controls and form semantics are the baseline: method, action, enctype, names, labels, autocomplete and required state.
- Django `HttpRequest` is the authoritative request object. Preserve `GET`, `POST`, `FILES`, headers, content type, path, method and request metadata without eagerly consuming streaming bodies.
- Define bounded parsing for URL-encoded forms, multipart uploads and JSON endpoints. Enforce request body, field count, file count and per-file size limits.
- Normalize only after parsing; keep raw input separate from validated/cleaned data.
- Bind one Django Form/ModelForm instance per request lifecycle. Do not instantiate separate forms for rendering and field metadata.
- Support formsets and management fields without losing prefixes or counts.
- Reject unexpected methods and content types with explicit 405/415 responses.
- Protect against mass assignment: bind only declared fields and use explicit ModelForm field allowlists.
- Validate upload type, size and storage policy server-side; do not trust filename extensions or browser MIME claims.
- Preserve CSRF validation and authentication/authorization independently of input validation.

### 11.2 Output pipeline

- Define typed output variants: full document, named HTML fragment, JSON, redirect, file/download, SSE and streaming response.
- Keep HTML templates responsible for semantic markup and accessibility; keep Python responsible for context, authorization and response status.
- Escape text and attribute values by default. Require explicit review for safe HTML, raw SVG, inline scripts and third-party markup.
- Set content type, charset, cache policy, security headers and status deliberately.
- Preserve response headers required by HTMX and Unpoly adapters without leaking internal headers.
- Support out-of-band fragment updates only for declared stable targets.
- Define redirect behavior separately for normal navigation and HTMX requests.
- Close streaming iterators and file handles on completion, failure and client disconnect.
- Add response-size limits or streaming paths for large exports; never materialize unbounded datasets just to render HTML.

### 11.3 Negotiation and adapter flow

~~~mermaid
flowchart LR
  Browser[Native HTML / HTMX / Alpine] --> DjangoRequest[Django HttpRequest]
  DjangoRequest --> RequestAdapter[Request adapter]
  RequestAdapter --> Resolver[Django URL and action resolver]
  Resolver --> Input[Form / schema / upload validation]
  Input --> Handler[Authorized view / action / workflow]
  Handler --> Output[Typed response contract]
  Output --> Renderer[HTML / fragment / JSON / stream renderer]
  Renderer --> Browser
~~~

The request adapter must not become a second router or authorization system. It provides bounded normalized request data to Django handlers. The response adapter converts declared response variants into Django response classes and preserves the correct HTML/HTMX/data behavior.

### 11.4 Required test matrix

- Full page and HTMX fragment invoke the same action and business service.
- GET/HEAD are safe and do not mutate; unsafe methods require CSRF.
- Missing/invalid CSRF, unauthenticated requests and object permission failures return correct statuses.
- URL-encoded, multipart and permitted JSON input parse correctly.
- Oversized bodies, too many fields/files, invalid content types and malformed JSON fail safely.
- Bound form instance is reused for context and field metadata.
- Invalid form returns field/non-field errors in both full-page and fragment modes.
- Unknown fields and malicious sort/filter/redirect values are rejected.
- Output escapes HTML and attributes; unsafe raw markup is not emitted.
- Redirect, OOB swap, response-trigger event, file download, SSE, streaming and client disconnect behavior are covered.
- Large table/list output uses bounded DB pagination and does not introduce N+1 queries.
- Fragment replacement does not duplicate Alpine initialization or event listeners.
