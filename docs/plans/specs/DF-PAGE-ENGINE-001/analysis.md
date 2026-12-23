# Analysis — Repository Findings and Usage Discovery

**Analysis date:** 2026-12-23  
**Repository:** `mammhoud/django-fusion`  
**Branch/base inspected:** `generic` / `ab2a5328233f3a2f4a94244dbd728970cb6649ff`  
**Package metadata:** `django-fusion 2.0.2`, Python `>=3.11`, Django declared `>=4.2`.

## 1. Verified repository facts

| Area | Existing implementation | Usage opportunity |
|---|---|---|
| Component system | `comp/registry.py`, component tags, slots/props and component assets | Compose page layouts from reusable UI components; retain template-first authoring |
| Routable components | `routes/components/routable.py`, dual-mode components | Page-level route handlers with existing request/render behavior |
| Fragment system | `fragments/registry.py`, `fragments/renderer.py`, generic list/detail/actions, forms and tables | Reusable list, detail and form regions inside full pages |
| Model CRUD | `routes/models/crud.py`, `ModelViewset`, readonly and mixin patterns | Resource pages should delegate to this implementation |
| Django-native API | `plugins/apis/router.py`, `viewsets.py`, `schemas.py`, `auth.py`, `openapi.py` | JSON data providers, CRUD APIs, typed schemas, authentication and OpenAPI |
| Renderer contracts | `routes/contracts.py`, `routes/io_contracts.py`, `routes/rendering/*`, `core/rendering.py` | Common typed boundary for full-page and partial render providers |
| HTMX/Unpoly | `plugins/htmx/*`, `plugins/unpoly/*`, route adapters | Progressive enhancement and fragment navigation |
| Asset system | v1/v2 asset API, stacks, pipeline adapters, layout/page selection | Resolve assets from the same page definition and provider |
| Wagtail Builder | `builder/models.py`, `builder/api.py`, `builder/rendering.py` | Preserve content-driven pages and add composition hooks only where needed |
| Plugin system | `plugins/manager.py`, `plugins/registry.py`, `plugins/adapters.py` | Provider registration and capability discovery |
| Rust backends | optional `rust-client` and `rust-server`; Python/HTTPX/ASGI remain baselines | Keep transport optimization optional and separate from page composition |

## 2. High-value reuse findings

### Resource pages

The existing `ModelViewset` already covers list/create/update/delete behavior, with detail and mixin composition. The API plugin has its own API viewsets, filtering, ordering and pagination. The new resource shortcut should be a declarative compiler that configures these existing viewsets, forms, table and permission hooks. It must not implement a second CRUD engine.

### Full pages

The component registry, routable components, fragment renderer, layout selection and asset stack resolver provide most primitives. Missing capability is likely the shared composition/orchestration contract: page metadata, data sources, slots/regions, navigation, actions and provider selection in one validated definition. Gate G0 must confirm exact gaps before this is frozen.

### Renderer consolidation

Several rendering modules exist for valid reasons: document rendering, fragments, HTMX/Unpoly negotiation and Wagtail builder rendering. Do not collapse them into one concrete renderer. Define a small protocol and adapters so each implementation retains its specialized behavior.

### API and former django-bolt responsibilities

Current API implementation is Django-native. The changelog and upgrade guide state that the `django-bolt` bridge, module and extra were removed. The current API router, schemas, auth helpers, OpenAPI generator and API viewsets are the intended replacement surface. Remaining textual references should be classified as historical migration/documentation references, not runtime dependencies.

## 3. Deprecation and risk candidates

| Subject | Current evidence | Classification | Required action |
|---|---|---|---|
| django-bolt bridge/extra | Changelog says removed; current upgrade guide documents breaking removal; current code search finds documentation references | Removed (verify source absence and tests) | Keep migration record and replacement map; do not add compatibility |
| `FUSION_RENDER_FIRST` | Migration guide maps to `FUSION_APPROACH` and says shim remains | Deprecated legacy configuration | Verify all import/config consumers and sunset policy; no removal date invented |
| `FUSION_ASSETS` legacy config | Migration guide recommends asset stacks; integration docs say legacy config normalizes to v2 default stack | Deprecated/preferred replacement, compatibility retained | Measure/document adoption; preserve until approved removal |
| Exact `HX-Request == "true"` checks | Migration guide recommends `is_htmx_request(request)` | Deprecated coding pattern | Search callsites; migrate remaining internal examples |
| Hand-written `hx-*` attributes | Migration guide recommends tags/builders | Adoption candidate, not automatically an API deprecation | Find usage and document when tags/builders add value |
| `django-block` entry-point group | Manager documents historical name mismatch and warns rename would unregister published plugins | Compatibility risk only | Inventory third-party usage; design versioned dual-read migration only if evidence supports it |
| Wagtail hard dependency | `wagtail` is required in base dependencies; support matrix says no CI-verified Wagtail minor | Packaging/support risk | Measure non-Wagtail usage, test matrix, then decide whether optional extra is safe |
| Python 3.13 classifier | Advertised in metadata but not in CI matrix | Metadata/support inconsistency | Add CI or remove unsupported claim |
| Asset API v1 | Docs explicitly call it backward-compatible while v2 exists | Active compatibility contract | Do not deprecate absent telemetry/adoption evidence and formal decision |
| `ModelViewset`, component/fragment registries, BuilderPage | Current docs/code expose them as core surfaces | Active | Preserve; add adapters rather than replacement claims |

Dates for historical deprecations are recorded as unknown unless a dated decision or commit proves them. The 2026-12-22 source-removal commit is evidence for the django-bolt removal date, not proof of its earlier announcement date.

## 4. Concrete usage scenarios to validate

1. **Operations dashboard:** existing component layout + query-backed cards + fragment table + asset stack; add page-level composition only if no current API handles the complete contract.
2. **Model administration:** `fusion.resource(Order)` compiles to `ModelViewset`, existing forms/tables and permission hooks.
3. **Read-only analytics:** existing API viewset or query service supplies data; component/fragment system renders chart and table.
4. **Customer storefront:** routable page and asset resolver compose product/search/cart regions; authentication remains optional per route policy.
5. **SPA/Inertia page:** Django owns auth, ORM, route, validation and permissions; optional adapter serializes a validated page definition and shared props.
6. **Wagtail content page:** existing BuilderPage and BuilderRenderer remain authoritative for content/editorial lifecycle; page engine can be used by an adapter only if no Wagtail contract is bypassed.

## 5. Findings requiring code-level verification before implementation

- Exact current renderer dispatch and duplication boundaries.
- Registry lifecycle, cache invalidation and duplicate registration semantics.
- Queryset behavior, object scoping and bulk action authorization.
- Builder page enumeration cost and whether current list endpoint can be paginated without breaking consumers.
- Public error responses: builder endpoints currently include `str(exc)` in 500 responses; replace with safe generic messages and server-side logging.
- Actual third-party usage of the `django-block` entry-point group.
- Wagtail and Django/Python CI matrix, including package build/test matrix.
- `inertia-django` current compatibility, maintenance and request/response contract.

## 6. Evidence and confidence

Evidence sources are the current branch tree, package metadata, current docs, and inspected source files. Search snippets are discovery aids; implementation tasks must fetch complete files and tests before editing. Repository tree/base commit is recorded above. A content-hash evidence manifest must be generated in the implementation checkout before relying on this analysis after source changes.

