# OpenAPI & API Filtering — DF-019

> Source of truth: `src/django_fusion/plugins/apis/openapi.py`,
> `src/django_fusion/plugins/apis/router.py`, and
> `src/django_fusion/plugins/apis/viewsets.py`. This doc maps the concepts from
> the django-bolt OpenAPI guide onto the django-fusion `apis` plugin so the same
> documentation/filtering discipline applies. django-bolt is **not** a runtime
> dependency; the API path is Django-native.

## Status

The API path is Django-native:

1. **Django-native OpenAPI** — `OpenAPISpec` + `openapi_json` / `openapi_docs`
   (`src/django_fusion/plugins/apis/openapi.py`). Zero extra dependencies,
   works on any gunicorn/uvicorn-served site. `spec_from_router(router)` can
   generate the OpenAPI document directly from registered `ApiRouter` routes.
2. **Django-native API router** — `ApiRouter` (`src/django_fusion/plugins/apis/router.py`)
   registers decorator-based endpoints and returns standard Django URL patterns
   via `as_urlpatterns()`. Request parsing, limits, typed errors and JSON
   responses go through the shared request/response adapters.

The former `django-bolt` bridge and its `bolt.py` module were removed. Any
historical Bolt concepts below are mapping guidance only.

Both roads answer with the same dual-mode `APISViewMixin.respond` contract
(component HTML in render-first mode, codec JSON in data mode).

## Concept mapping (django-bolt OpenAPI guide → django-fusion)

| django-bolt (from the OpenAPI guide) | django-fusion equivalent |
|---------------------------------------|--------------------------|
| `OpenAPIConfig(title, version, description, enabled, ...)` | `OpenAPISpec(title=..., version=..., description=...)` |
| `@api.get("/users/{id}", summary=..., description=..., tags=[...])` | `spec.add_path(path, "get", summary=..., tags=[...])` |
| `response_model=User` (msgspec.Struct) | `OpenAPISpec.json_response(desc, schema)` + `add_component_schema()` |
| Per-status-code `response_model={200: Item, 404: Error}` | `responses={200: ..., 404: ...}` in `add_path()` |
| Typed query params `q: str, page: int = 1, limit: int = 20` | `params=[{"name": "q", "in": "query", ...}]` + viewset `filter_fields` / `_page()` |
| `include_in_schema=False` to hide an endpoint | Omit the path from the spec |

## Django-native OpenAPI

```python
# your_project/core/openapi.py
from django_fusion.plugins.apis.openapi import OpenAPISpec

spec = OpenAPISpec(
    title="CTC Research API",
    version="1.0.0",
    description="Evidence, publications, and learning resources.",
)
spec.add_tag("research", "Publications and documents")

spec.add_component_schema("Publication", {
    "type": "object",
    "properties": {
        "id": {"type": "integer"},
        "title": {"type": "string"},
        "slug": {"type": "string"},
        "language": {"type": "string"},
        "published_at": {"type": "string", "format": "date-time"},
    },
})

spec.add_path(
    "/apis/research/publications/",
    "get",
    summary="List research publications",
    description="Localized publications, filtered by language.",
    tags=["research"],
    params=[
        {"name": "lang", "in": "query", "schema": {"type": "string", "default": "en"}},
        {"name": "q", "in": "query", "schema": {"type": "string"}},
        {"name": "limit", "in": "query", "schema": {"type": "integer", "default": 100}},
        {"name": "page", "in": "query", "schema": {"type": "integer", "default": 1}},
    ],
    responses={
        200: OpenAPISpec.json_response("Publications", {
            "type": "object",
            "properties": {"documents": {"type": "array", "items": OpenAPISpec.ref("Publication")}},
        }),
        404: OpenAPISpec.json_response("Not found"),
    },
    operation_id="listPublications",
)
```

Mount it:

```python
# urls.py
from django.urls import path
from django_fusion.plugins.apis.openapi import openapi_docs, openapi_json
from apps.core.openapi import spec

urlpatterns = [
    path("apis/openapi.json", openapi_json, {"spec": spec}, name="openapi-json"),
    path("apis/docs/", openapi_docs, {"spec": spec}, name="openapi-docs"),
]
```

`/apis/docs/` renders Swagger UI; `/apis/openapi.json` returns the raw
OpenAPI 3.1 document. Pass `?spec_url=<path>` to `openapi_docs` when the JSON
route is not a sibling of the docs route.

## Viewset filtering, search, ordering, pagination

`FusionApiViewset` accepts declarative query surfaces so one subclass exposes
a filterable API without hand-written queryset branches:

```python
class PublicationApiViewset(FusionApiViewset):
    model = Publication
    read_fields = ("id", "title", "slug", "language", "published_at")
    tenant_field = None
    filter_fields = ("language",)          # ?language=en  (exact match)
    search_fields = ("title", "abstract")   # ?q=cohort  (icontains, OR-combined)
    ordering_fields = ("published_at", "title")  # ?ordering=-published_at
    page_size = 50                          # ?limit=50&page=2  (or ?offset=100)
```

| Parameter | Behaviour | Default |
|-----------|-----------|---------|
| `?<field>=<value>` | exact match, only for `filter_fields` | — |
| `?q=` / `?search=` | `icontains` across `search_fields` | — |
| `?ordering=` | comma list of `ordering_fields` (`-` descends) | model default |
| `?limit=` | page size (clamped to `max_page_size`) | `page_size` (100) |
| `?page=` | 1-based page | 1 |
| `?offset=` | 0-based offset (alternative to `page`) | 0 |

Undeclared query parameters are ignored (never raise `FieldError`), so the
surface stays explicit and safe. List responses include `results`, `count`,
`total`, `page`, and `page_size`.

Source: `FusionApiViewset.apply_filters`, `apply_ordering`, `_page`
(`src/django_fusion/plugins/apis/viewsets.py`).

## Django-native API router

`ApiRouter` registers endpoints with method decorators and exposes ordinary
Django URL patterns. Handlers receive the Django `request` plus `payload`
(parsed JSON for `POST`/`PUT`/`PATCH`), `query` and path `params`.

```python
from django_fusion.plugins.apis.router import ApiRouter, ApiError
from django_fusion.plugins.apis.openapi import spec_from_router

api = ApiRouter(prefix="api")


@api.get("publications/", name="publication-list", summary="List publications", tags=["research"])
def list_publications(request, *, payload, query, params, context):
    return {"results": []}


@api.post("publications/", name="publication-create")
def create_publication(request, *, payload, query, params, context):
    if not payload.get("title"):
        raise ApiError("title is required", status=400, errors={"title": "required"})
    return {"created": payload}


# urls.py
urlpatterns = api.as_urlpatterns()

# OpenAPI generated from the registered routes
spec = spec_from_router(api, title="Research API", version="1.0.0")
```

Route `auth=` accepts a callable `(request) -> bool` (returning `False` or
raising yields a 403); Django sessions, CSRF and permissions stay the authority.
Malformed JSON maps to a 400, oversized bodies to a 413, and unknown methods to
a 405.

## Choosing a road

- **Django-served site**: use the Django-native `ApiRouter` + `OpenAPISpec` +
  viewset filtering. No second process to run.
- **High-throughput Rust transport** (optional): the Rust ASGI server is a
  transport-only backend — application auth, permissions and OpenAPI stay in
  Django. It is not required, and Python ASGI (gunicorn/uvicorn) remains the
  reference path.

Do not mount two serving roads for the same resource — pick one per endpoint and
keep the URL prefixes distinct.


## Blueprint links

Forward-looking ViewSpec/ActionSpec, adapter strategy, sequencing and dependency
plans live outside this shipped reference set. API viewsets remain a distinct
adapter from UI route viewsets.
