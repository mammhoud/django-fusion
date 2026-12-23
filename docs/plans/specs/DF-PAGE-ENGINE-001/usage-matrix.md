# Existing Capability Usage Matrix

**Purpose:** Find real usage for current Django Fusion capabilities before implementing another abstraction.  
**Evidence baseline:** `generic` at `ab2a5328233f3a2f4a94244dbd728970cb6649ff`.  
**State:** Initial remote-source mapping; implementation-checkout verification pending.

| Capability | Existing source | Practical usage | Proposed enhancement | Build new code? |
|---|---|---|---|---|
| Component registry and `{% comp %}` | `comp/registry.py`, component tags | Reusable cards, forms, tables, navigation and page regions | Add descriptor-based discovery and page composition | Only descriptor adapter/compiler |
| Routable components | `routes/components/routable.py` | Full-page routes with component context | Allow page blueprint to compile into routable component configuration | No new route engine |
| Fragment components | `routes/components/fragments.py`, `fragments/renderer.py` | Partial updates, async sections and reusable list/detail/form regions | Reuse fragment descriptors and request negotiation | No new fragment renderer |
| ModelViewset | `routes/models/crud.py` | Admin CRUD, list/detail/create/update/delete and bulk actions | Provide `fusion.resource()` shortcut over existing viewset | No second CRUD engine |
| API router | `plugins/apis/router.py` | JSON endpoints, typed input, auth hook and response handling | Resource/page data provider | No second API router |
| API viewsets/OpenAPI | `plugins/apis/viewsets.py`, `openapi.py`, `schemas.py` | Filtered/paginated API resources and generated API docs | Page resource adapter and explicit field allowlists | No duplicate schemas |
| HTMX plugin | `plugins/htmx/*` | Search, forms, actions, fragment swaps and SSE | Provider adapter using current response contract | No duplicate HTMX stack |
| Unpoly plugin | `plugins/unpoly/*` | Fragment navigation and progressive enhancement | Provider adapter over current Unpoly behavior | No duplicate Unpoly stack |
| Asset stacks | `config/asset_stacks.py`, core asset APIs | Layout/page-specific CSS/JS and pipeline manifests | Resolve page assets from blueprint | No duplicate asset resolver |
| Wagtail Builder | `builder/models.py`, `builder/rendering.py` | Editorial landing/content pages and preview/live lifecycle | Optional descriptor adapter | No replacement Builder |
| Plugin manager | `plugins/manager.py`, `plugins/registry.py` | Core and third-party provider registration | Capability discovery through typed descriptors | Preserve entry-point contract |
| Rust server/client | `core/asgi_server.py`, `core/http_client*.py` | Optional transport acceleration | Keep transport outside page composition; benchmark separately | No coupling to page engine |

## Concrete page recipes to prove

| Use case | Existing building blocks | Expected result | Missing layer to validate |
|---|---|---|---|
| Operations dashboard | Components + data services + asset stacks | Cards, charts and activity table | Unified page metadata/region composition |
| Order administration | ModelViewset + forms/tables + permissions | CRUD list/detail/edit and bulk actions | Concise resource declaration and safe defaults |
| Analytics report | API viewset + component/fragment rendering | Filterable charts and tables | Page-level data-source and filter composition |
| Customer storefront | Routable components + fragments + asset stacks | Public catalog, search and detail | Shared composition contract; customer auth policy stays app-owned |
| SPA page | API router + schema + asset API | Decoupled page props and asset manifest | Optional page-data provider; Inertia only after compatibility proof |
| Wagtail landing page | BuilderPage + BuilderRenderer + components | Editable/published page | Preserve Wagtail lifecycle; add adapter only if a real gap exists |

## Usage evidence classification

For each row, implementation review must record:
- source symbol(s) and import/export paths;
- internal callsites and tests;
- docs/examples that teach the feature;
- known downstream use, if verifiable;
- missing or incomplete examples;
- confidence and date last checked.

Do not use GitHub search-result counts as consumer counts. Public repository search cannot prove how many downstream projects use a public API.
