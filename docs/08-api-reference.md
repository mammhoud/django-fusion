# API Reference — DF-008

> Source of truth: every symbol below was read from
> `src/django_fusion/` at the time this doc was written. After a
> refactor, run:
>
> ```bash
> grep -rEn '^class |^def [A-Za-z_][A-Za-z0-9_]*' src/django_fusion
> ```
>
> and update the tables above. Tables are intentionally curated rather
> than auto-generated: prominent symbols get a one-line role
> description, internal `_underscore` names are skipped, and only
> the canonical import paths from `AGENTS.md` are listed.

## Routing — `django_fusion.routes`

```python
from django_fusion.routes.core.base import (
    Viewset,
    BaseViewset,
    ViewsetMeta,
    Route,
    route,
    menu_path,
    IndexViewMixin,
)
from django_fusion.core.utils import viewprop
from django_fusion.routes.models.base import BaseModelViewset
from django_fusion.routes.models.crud import (
    ModelViewset,
    ReadonlyModelViewset,
    ListBulkActionsMixin,
    CreateViewMixin,
    UpdateViewMixin,
    DeleteViewMixin,
    DetailViewMixin,
)
from django_fusion.routes.core.sites import (
    Application,
    AppMenuMixin,
    Site,
)
from django_fusion.routes.components.routable import RoutableComponent
from django_fusion.routes.components.fragments import FragmentComponent
from django_fusion.routes.http.detection import (
    FragmentDetector,
    FragmentDetectionMixin,
)
```

| Symbol | Role |
|--------|------|
| `Viewset`, `BaseViewset`, `ViewsetMeta` | Declarative URL-list container. `Meta` holds `route_name`, `template_name`, etc. |
| `Route`, `route`, `menu_path` | Per-route helpers. `route()` returns a `Route`; `menu_path()` registers it with `Site.menu_items` automatically. |
| `IndexViewMixin` | Glue for `/` index routes. |
| `viewprop` | Class-level descriptor for properties that depend on `self`. |
| `BaseModelViewset`, `ModelViewset`, `ReadonlyModelViewset` | CRUD scaffold. `ModelViewset` covers list+detail+create+update+delete; `ReadonlyModelViewset` drops form routes. |
| `ListBulkActionsMixin`, `CreateViewMixin`, `UpdateViewMixin`, `DeleteViewMixin`, `DetailViewMixin` | Pick-and-mix CRUD mixins. |
| `Application`, `AppMenuMixin` | Mid-level URL grouping. `AppMenuMixin` adds menu items derived from registered routes. |
| `Site` | Top-level URL config. `site.urls` yields the URLconf. |
| `RoutableComponent` | View + template pair; a `Viewset` whose member is a component. |
| `FragmentComponent` | Subclass of `RoutableComponent` that strips layout when `HX-Request: true`. |
| `FragmentDetector`, `FragmentDetectionMixin` | Ad-hoc HTMX awareness for non-component views. |

See [DF-005 Routing](05-routing.md) for the full breakdown.

## Generic CBVs — concrete `django_fusion.fragments` modules

```python
from django_fusion.fragments.generic.base import Action
from django_fusion.fragments.generic.list import BaseListModelView, ListModelView
from django_fusion.fragments.generic.detail import DetailModelView
from django_fusion.fragments.generic.actions import BaseBulkActionView, DeleteBulkActionView
from django_fusion.fragments.forms.create import CreateModelView
from django_fusion.fragments.forms.update import UpdateModelView
from django_fusion.fragments.forms.delete import DeleteModelView
from django_fusion.fragments.forms.search import SearchableViewMixin
from django_fusion.fragments.tables.table import TableView
```

| Symbol | Role |
|--------|------|
| `ListModelView`, `BaseListModelView` | Paginated list. `SearchableViewMixin` adds query-string filtering. |
| `CreateModelView`, `UpdateModelView`, `DeleteModelView`, `DetailModelView` | One-shot CRUD views. |
| `DeleteBulkActionView`, `BaseBulkActionView` | Bulk selection + delete. |
| `Action` | Declarative action button descriptor on a list row. |
| `SearchableViewMixin` | Adds `?q=...` filter wiring. |
| `TableView` | Auto-renders through `components/table.html` when paired with `table_headers`. |

## Handlers / Managers / Models / Services

```python
from django_fusion.routes.pages.handler import PageHandler
from django_fusion.management.managers import CachedManager
from django_fusion.models import TimeStampedModel
from django_fusion.services.base import BaseService
from django_fusion.comp.cache import ComponentMapCache, get_component_map_cache
from django_fusion.core.middlewares.errors import ErrorTrackerMiddleware
```

These are the concrete maintained modules. Import from them directly rather
than relying on historical package barrels.

## Filters / Views / Loaders — `django_fusion.routes.views.mixins` and `django_fusion.comp.loader`

```python
from django_fusion.routes.views.mixins import FilterMixin, SearchMixin
from django_fusion.comp.loader.htmx import component_loader
```

| Symbol | Role |
|--------|------|
| `FilterMixin` | Query-string filter chain (`?status=active&role=admin`). |
| `SearchMixin` | Single-field `?q=...` search. Often combined with `FilterMixin`. |
| `component_loader` | Decorator that marks a view as an HTMX-safe lazy loader. |

## Wagtail — `django_fusion.builder` + `django_fusion.fragments.viewsets`

There is no `django_fusion.wagtail` package in this checkout. The Wagtail
surface is split across the modules below.

```python
# StreamField blocks (14 bundled StructBlocks)
from django_fusion.builder.blocks import (
    LinkBlock, ButtonBlock, HeroBlock, FeatureBlock, FeaturesSectionBlock,
    StepBlock, StepsSectionBlock, StatBlock, StatsSectionBlock,
    PricingTierBlock, PricingSectionBlock, FaqItemBlock, FaqSectionBlock, CtaBlock,
)

# Snippet viewset helpers
from django_fusion.fragments.viewsets import BaseSnippetViewSet, export_to_csv

# Auth email template snippet (see DF-010: this hook currently has a
# dangling import, and the model lives in django_fusion.models.email)
from django_fusion.contrib.admin.wagtail_hooks import AuthEmailTemplateViewSet
from django_fusion.models.email import EmailTemplate
```

See [DF-010 Wagtail](10-wagtail-integration.md).

## Health — `django_fusion.core.health`

```python
from django_fusion.core.health.views import (
    HealthCheckView, DatabaseHealthView, AssetsHealthView,
)
from django_fusion.core.health.urls import urlpatterns as health_urlpatterns
```

See [DF-009 Health](09-health.md).

## Config — `django_fusion.config`

```python
from django_fusion.config.conf             import ImportStrategy, import_attribute
from django_fusion.config.conf_utils       import (
    ImportStrategy, import_model, import_form, import_adapter,
)
from django_fusion.config.loader import (
    DynaconfSettings, ModelsRegistry, TemplateRegistry, load_dynaconf_settings,
)
```

`config.constants` exists for runtime tunables (timeouts, pagination
limits, retries, slug/title/email length bounds, status / role /
permission enums, date formats). Import specific names — the file is
not a public re-export barrel.

## Cache — `django_fusion.comp.cache`

```python
from django_fusion.comp.cache import (
    ComponentMapCache, get_component_map_cache,
)
```

| Symbol | Role |
|--------|------|
| `ComponentMapCache` | Maps component names → template paths. |
| `get_component_map_cache()` | Singleton accessor. Returns the active cache instance. |

## Adapter contracts — `django_fusion.routes.contracts` + `route_adapters`

```python
from django_fusion.routes.contracts import (
    ActionSpec, AdapterCapabilities, AdapterSpec, ViewSpec,
)
from django_fusion.routes.route_adapters import (
    API_ADAPTER, COMPONENT_ADAPTER, FORMS_ADAPTER, TABLES_ADAPTER,
    UI_VIEWSET_ADAPTER, register_default_adapters,
)
from django_fusion.core.adapters import DjangoRequestAdapter, DjangoResponseAdapter
from django_fusion.plugins.adapters import AdapterRegistry
```

`ViewSpec`, `ActionSpec` and `AdapterSpec` are the shared runtime contracts.
UI viewsets, forms, tables, components and the Django-native API are distinct
adapters; `DjangoRequestAdapter`/`DjangoResponseAdapter` convert between Django
request/response objects and the transport-neutral `routes.io_contracts`.

## API plugin — `django_fusion.plugins.apis`

```python
from django_fusion.plugins.apis.router import ApiRouter, ApiError
from django_fusion.plugins.apis.auth import (
    DjangoBearerAuthentication, DjangoPermissionAdapter,
    verify_token_user, verify_request_user,
)
from django_fusion.plugins.apis.viewsets import (
    FusionApiViewset, mount_api_viewsets, register_api_viewset,
)
from django_fusion.plugins.apis.openapi import (
    OpenAPISpec, spec_from_router, openapi_json, openapi_docs,
)
```

`ApiRouter` is the Django-native router (mounted with `router.as_urlpatterns()`
through the normal Django URL resolver). Token helpers need the `api` extra
(`PyJWT`). `FusionApiViewset` provides declarative JSON CRUD with field
allowlists, tenant scoping and bounded pagination; `ApiRouter` auth hooks and
`DjangoPermissionAdapter` enforce server-side authentication/permissions.
See [DF-019 OpenAPI & filtering](19-openapi-and-filtering.md).

## HTTP client — `django_fusion.core.http_client`

```python
from django_fusion.core.http_client import (
    Client, HttpBackend, HttpxBackend, Response,
    HttpClientError, HttpClientTimeoutError, HttpClientConnectionError,
)
from django_fusion.core.http_client_rust import RustHttpBackend, is_rust_backend_available
```

`Client` is a bounded Requests-inspired facade with explicit lifecycle
(`close()`, `aclose()`, context managers), timeouts, redirect policy, response
size limits, structured errors and opt-in retries limited to safe methods. The
HTTPX backend is optional (`httpx`); `RustHttpBackend` uses the optional
`django_fusion_rust_client` wheel (`rust-client` extra).

## Rust ASGI server launcher — `django_fusion.core.asgi_server`

```python
from django_fusion.core.asgi_server import (
    PythonAsgiBridge, RustServerUnavailableError, ServerHandle,
    ServerLaunchConfig, get_rust_server_metrics, is_rust_server_available,
    launch,
)
```

`launch(config=None, *, asgi_app=None, use_rust=False)` starts the ASGI server.
With `use_rust=True` and the compiled `django_fusion_rust_server` extension
installed, the Rust Hyper/Tokio server runs on a background thread and a
`ServerHandle` is returned; otherwise (the default) a `PythonAsgiBridge` is
returned so standard Python ASGI servers (uvicorn/daphne) remain the reference
deployment path. `asgi_app` defaults to `django.core.asgi.get_asgi_application()`.
Requesting the Rust road when the extra is absent raises
`RustServerUnavailableError`.

`ServerLaunchConfig` fields: `host` (default `127.0.0.1`), `port` (default
`8000`), `max_body_bytes` (default 10 MiB), `max_concurrency` (default 256),
`shutdown_timeout_seconds` (default 30.0).

`ServerHandle.shutdown()` stops the server gracefully; `ServerHandle.get_metrics()`
and `get_rust_server_metrics(state=None)` return the live Rust counters
(`active_connections`, `requests_total`, `bytes_received`, `bytes_sent`,
`errors_total`, `uptime_seconds`), degrading to `None` when the extension is
absent or no server state exists. `is_rust_server_available()` probes whether
the compiled extension can be imported.

## Workflows, graphs and Designer — `django_fusion.services` + analyzers

```python
from django_fusion.services.workflows import WorkflowEngine, WorkflowNode
from django_fusion.fragments.analyzer.graph_export import (
    ComponentGraph, graph_from_views, export_graph,
)
from django_fusion.plugins.designer.drafts import (
    generate_view_draft, generate_form_draft, generate_table_draft,
    generate_workflow_draft,
)
```

`WorkflowEngine` runs deterministic DAG pipelines with validation, node limits,
transactions, idempotency and trace events. Graphs are read-only projections
(`mermaid`, `dot`, `json`); Designer drafts are marked `requires_review=True`.


## Interactive stack — `django_fusion.config.interactive`, `plugins.htmx`, `plugins.alpine`

```python
from django_fusion.config.interactive import (
    InteractiveSettings, get_interactive_settings, reset_interactive_settings, PRESETS,
)
from django_fusion.plugins.htmx import (
    HtmxDetails, is_htmx_request, render_strategy, SSEMixin,
    push_url, replace_url, redirect, refresh, location, reswap, retarget,
    reselect, trigger_client_event, set_status, set_header, vary_on_htmx,
    stop_polling, no_content, oob,
)
from django_fusion.plugins.alpine import (
    alpine_attrs, x_data, x_show, x_on, resolve_alpine_assets,
)
```

Template tags live in `django_fusion.comp.tags.components`:
`htmx_assets`, `htmx_config`, `htmx_csrf`, `hx_get/post/put/delete`,
`hx_target/swap/trigger/vals/headers/include/indicator/confirm/prompt/disabled/on`,
`action`, `interactive_assets`, `interactive_config`, `interactive`,
`fusion_alpine_assets` (`alpine_assets`), `fusion_alpine_config`, and the `x_*`
helpers.

See [DF-024](24-alpine-integration.md), [DF-032](32-htmx-alpine-interop.md),
[DF-033](33-interactive-patterns.md), and
[DF-034](34-interactive-configuration.md).

## Related

- [DF-024 Alpine integration](24-alpine-integration.md)
- [DF-032 HTMX × Alpine interop](32-htmx-alpine-interop.md)
- [DF-035 Object API](35-object-api.md)
