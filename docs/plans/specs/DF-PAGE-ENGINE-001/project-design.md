# Project Design — Page Engine

## Current architecture to preserve

```text
Django / Wagtail application
        |
        v
fusion facade (lazy DX namespace)
        |
        +--> Routes / Applications / ModelViewset
        +--> Django-native API Router / API Viewsets
        +--> Component Registry / {% comp %}
        +--> Fragment Registry / Fragment Renderer
        +--> HTMX / Unpoly adapters
        +--> Asset stacks / pipeline adapters
        +--> Wagtail BuilderPage / BuilderRenderer
        |
        v
Existing request, permission, queryset and response contracts
```

## Proposed orchestration layer

```text
fusion.page() / fusion.resource() / PageBlueprint
                    |
                    v
          Page Composer / Compiler
                    |
          +---------+----------+
          |         |          |
       Data       Actions    Metadata
      Resolver   + Policy  Layout/Nav/Assets
          |         |          |
          +---------+----------+
                    |
             Provider Protocol
          +---------+---------+---------+
          |         |         |         |
        Django    HTMX      Unpoly    JSON/API
          |                              |
          +-------- optional ------------+
                   Inertia
```

## Namespace proposal

```text
src/django_fusion/
├── page/
│   ├── blueprint.py
│   ├── builder.py
│   ├── composer.py
│   ├── schemas.py
│   ├── validation.py
│   ├── resources.py
│   ├── actions.py
│   ├── permissions.py
│   └── resolvers/
│       ├── data.py
│       ├── layout.py
│       ├── assets.py
│       └── navigation.py
└── integrations/
    └── inertia/
        ├── adapter.py
        ├── renderer.py
        ├── props.py
        ├── responses.py
        ├── middleware.py
        └── compatibility.py
```

All paths are proposed. Do not create the entire tree by default: G0 must confirm each module has a cohesive responsibility. Inertia package import and installation must remain optional.

## Public API sketches

```python
# Proposed, not implemented.
from django.urls import path
from django_fusion import fusion

orders = fusion.resource(Order).crud(
    layout="dashboard",
    features=("search", "filters", "sorting", "pagination", "bulk_actions"),
    permissions="model",
)
urlpatterns = [*orders.urls()]
```

```python
# Proposed, not implemented.
orders_page = (
    fusion.page(title="Orders", layout="dashboard")
    .component("orders.revenue_chart", position="top")
    .resource(Order, name="orders")
    .table(columns=("number", "customer", "status", "total"))
    .action("approve", handler=approve_order, permission="orders.change_order")
    .render("django")
    .as_view()
)
```

## Core design rules

1. The page definition is immutable and validated before request execution.
2. A compiler maps high-level declarations to existing routes, viewsets, components, fragments, assets and providers.
3. Data resolution is lazy and request-scoped; no queryset evaluation during import or builder declaration.
4. Actions reference real handlers. The compiler does not infer business logic.
5. Permissions are evaluated on every request/action and scoped to object/tenant before serialization.
6. Component and fragment registries remain separate; descriptor adapters enable cross-discovery.
7. Provider capabilities are explicit; unsupported features fail with actionable validation errors.
8. Cache only compiled immutable metadata. Never cache user-specific permissions or unscoped data.
9. The Django template provider is the baseline. Inertia is optional and compatibility-gated.
10. Wagtail's editor, preview, live and specific-page lifecycle remains authoritative.

