# Component System (Python side) — DF-003

> Companion to [DF-004 `{% comp %}` template tag](04-component-tag.md).
> This doc covers the Python API.
> Source of truth: `src/django_fusion/comp/registry.py`,
> `src/django_fusion/comp/routes/components.py`,
> `src/django_fusion/comp/routes/fragments.py`,
> `src/django_fusion/comp/routes/detection.py`.

## What "component" means here

A *component* is the pair of:

1. A **template** at a stable path (e.g. `components/button.html`)
2. Either a **string is enough** (use `{% comp "components/button.html" %}` from
   any Django template), or a **Python class** that gives it routes, props
   binding, fragment identity, or pagination.

`django-fusion` favours the string-only approach for simple UI, and a
Python class for anything that needs routing, `model` binding, or
HTMX fragment scoping.

## Class hierarchy

```
RoutableComponent        — full Django view + template fragment
└── FragmentComponent    — same, but stripped to a fragment when HTMX calls
ModelViewset             — CRUD scaffold; can be wrapped into a RoutableComponent
```

`FragmentComponent` differs from `RoutableComponent` only in render:
it returns the fragment template only when `HX-Request: true` is set.

## `RoutableComponent` — full example

```python
# myapp/components/pricing_rows.py
from django_fusion.routes.components.routable import RoutableComponent

class PricingRows(RoutableComponent):
    route_name = "pricing_rows"
    route_path = "pricing/rows/"
    template_name = "pricing/rows.html"
    paginate_by = 10
    fragment_name = "components.pricing_rows"   # dotted HTMX identity
```

Hook into a parent `Application`:

```python
# myapp/apps.py
from django.apps import AppConfig

class MyAppConfig(AppConfig):
    name = "myapp"

    def ready(self):
        from django_fusion.comp.registry import register_include_paths
        register_include_paths([
            "components/button.html",
            "components/card.html",
            "pricing/rows.html",
        ])
```

## `fragment_name` derivation

If you don't set `fragment_name`, it is derived by
`get_fragment_name()` in this order:

1. Explicit `fragment_name` (routed strings, return-as-is)
2. `route_name` (e.g. `dashboard` → `components.dashboard` → `components/dashboard.html`)
3. `items_template` (e.g. `components/items/list.html` → `components.items.list`)
4. `model._meta` for `PaginatedListView` (e.g. `app_label=blog`, `model_name=article` → `components.blog.article_list`)
5. `None`

> Remark: Setting `fragment_name = None` *explicitly* opts you into
> model-based derivation. Read the priority rule carefully in
> `tests/test_routable_components.py:TestLegacyPaginatorsFragmentName`.

## `FragmentComponent` — HTMX fragment scope

```python
from django_fusion.routes.components.fragments import FragmentComponent

class PostPreviewFragment(FragmentComponent):
    route_path = "blog/<slug:slug>/preview/"
    fragment_name = "blog.fragments.post_preview"
    template_name = "blog/fragments/post_preview.html"
```

When called with `HX-Request: true`, the fragment template is rendered
*without* any layout wrapper. From a list page:

```django
<a hx-get="{% url 'blog.fragments.post_preview' post.slug %}"
   hx-target="#post-detail">…</a>
```

## `FragmentDetector` / `FragmentDetectionMixin`

For ad-hoc views that need to switch between fragment and full-page
output without inheriting from `RoutableComponent`:

```python
from django_fusion.routes.http.detection import FragmentDetectionMixin
from django.views.generic import TemplateView

class PricingPage(FragmentDetectionMixin, TemplateView):
    template_name = "pricing/page.html"
    fragment_template_name = "pricing/_rows.html"

    def get_context_data(self, **kwargs):
        return {"plans": Plan.objects.all()}
```

`FragmentDetectionMixin` reads the `HX-Request` header and sets
`self.strategy = "fragment"` or `"document"`. The default rendering
pickup lives in `comp.routes.template_resolver.resolve_template_name`.

## Component template resolution

`comp/routes/template_resolver.py` defines the cascade:

1. Site-specific override: `<site>/templates/<name>.html`
2. Shared assets: `assets/templates/<name>.html`
3. Generic fallback: `django_fusion/comp/templates/<name>.html`
4. Final fallback: `django_fusion/comp/routes/templates/routable_components/<name>.html`

Use `register_include_paths(["myapp/templates/foo.html"])` in
`AppConfig.ready()` to add an extra template root.

## `RegisterIncludePath` & `IncludePathComponent`

For non-class templates, use `register_include_paths([...])` to map
plain `*.html` files to component names verbatim. This is what powers
the "string = enough" path: you do not need a Python class to render
`{% comp "components/button.html" / %}`. Just register the path once at
startup.

## Lifecycle

```mermaid
sequenceDiagram
    participant App as AppConfig.ready()
    participant Reg as ComponentRegistry
    participant Res as TemplateResolver
    participant Tag as {% comp %} tag
    App->>Reg: register / register_include_paths
    Note over Reg: ComponentRegistry._by_name & _by_path
    Tag->>Reg: lookup by name
    Reg-->>Tag: returns (path, props schema)
    Tag->>Res: resolve_template_name(strategy)
    Res-->>Tag: final template path
    Tag->>Tag: {% prop %} / {% slot %} binding
    Tag-->>Caller: rendered HTML
```

## FAQ

See DF-014 for the most common questions. The most common gotchas:

1. **AppConfig.ready() ordering.** `register_include_paths()` must run
   before the first template render. For django-fusion's bundled
   components, `CoreExtAppConfig.ready()` runs last so it overwrites
   any conflicting registration.
2. **`fragment_name = None` is meaningful.** Setting it to `None`
   *opts in* to model/strategy derivation. Setting it to `"something"`
   pins the value; *not setting* it falls back to `route_name`.
3. **`{% comp "path" %}` and `{% include "path" %}`** aren't
   interchangeable. `{% comp %}` initialises props / slots / vars
   scopes; `{% include %}` doesn't.
4. **Props are exposed twice.** Since 0.5.0 a declared `{% prop name %}`
   is available in the component template both as `{{ props.name }}`
   (the documented mapping) **and** as a bare context variable
   `{{ name }}` (see [DF-018](18-render-contract.md) §2). Use either
   form — but remember a declared-but-unpassed prop resolves to `None`
   and shadows any outer-context variable of the same name.

## Component Assets (v2 Layer)

In the v2 asset stack system, component assets are a dedicated layer (`component` = 60) that merges with global/page/layout stacks.

### Co-located Assets

Place `.css` and `.js` files next to your component template:

```
myapp/
├── components/
│   ├── button.html
│   ├── button.css      # Auto-discovered
│   └── button.js       # Auto-discovered
```

The `component` pipeline adapter (`kind: "component"`) scans registered component paths for co-located assets and adds them to the resolved manifest.

### Stack Configuration

```python
FUSION_ASSET_STACKS = {
    "components": {
        "kind": "component",
        "layer": "component",
        "optional": True,
    },
}
FUSION_DEFAULT_STACKS = ["base", "tailwind4", "webpack", "components"]
```

### Resolution Order

```
1. Global stacks (FUSION_DEFAULT_STACKS)
2. Layout stacks (FUSION_LAYOUT_STACKS)
3. Page stacks (FUSION_PAGE_STACKS / page.asset_stacks)
4. Component layer (auto-discovered from {% comp %} on page)
```

Component assets are deduplicated against global/page stacks (first URL wins). Use `replace: True` in component asset entries to override.

### Data API

```bash
GET /apis/assets/components/                    # All component→chunk map
GET /apis/assets/components/<name>/            # Single component
GET /apis/assets/page/<template_path>/         # Page's component chunks
```

### Template Tags

```django
{% load fusion_assets %}

{# Component assets included automatically when "components" stack is active #}
{% asset_stack_top "base" "components" %}
{% asset_stack_bottom "webpack" "components" %}
```

### Legacy `FUSION_COMPONENTS`

```python
FUSION_COMPONENTS = {"ENABLED": True}  # Still works — normalized to component stack
```

---

## Cross-references

- [DF-004 `{% comp %}` template tag](04-component-tag.md) — every
  template-side feature (props, slots, vars, attrs, fragment_name).
- [DF-005 Routing](05-routing.md) — how components plug into URLs.
- [DF-011 Best practices](11-best-practices.md) — when to use a
  class-routed component versus a string-only component.
- [DF-028 Asset Stacks & Pipelines](28-asset-stacks-and-pipelines.md) — Complete v2 reference.
- [DF-030 Page/Layout Selection](30-assets-page-layout-selection.md) — Component layer merge.
