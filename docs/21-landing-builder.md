# Landing Builder (DF-021)

> **Status:** ✅ Exists · **Source:** `src/django_fusion/builder/`
> **Consumers:** Loop-CRM reference mount (`apps.pages.BuilderPage`), Custom Platforms, Platform, CRM

## Purpose

The landing builder assembles landing pages from the shared `op-*` component
catalog on top of Wagtail, with **four** levers per page:

1. **Theme picking** — every page stores a `theme` (and optional `brand` /
   `dark_mode`) that the renderer emits as `data-theme` / `data-brand` /
   `.dark` on `<html>`, activating the theme engine's token remap.
2. **Section assembly** — editors compose a StreamField from generic,
   theme-agnostic section blocks (hero, features, steps, stats, pricing, FAQ,
   CTA) that render through `builder/sections/<type>.html` partials composing
   the `op-*` BEM components.
3. **Dynamic template fields** — any text value may contain
   `{{ company.name }}` placeholders resolved against the page's
   `template_context` by the sandboxed engine (see DF-022).
4. **Asset stacks** — per-page asset stack selection via `asset_stacks` field
   (overrides `FUSION_DEFAULT_STACKS`), consumed by `BuilderRenderer.css_urls()`
   and exposed in `to_dict()` for Astro/SPA frontends.

It is the thin assembly layer that turns three duplicated landing shells
(Precis, CTC, Loop-CRM) into one reusable surface, and the first real
consumer of the shared theme engine.

## Architecture

```text
Wagtail admin (/cms/)
   │  BuilderPage (abstract, django_fusion.builder.models)
   │    ├─ theme / brand / dark_mode   → theme engine activation
   │    ├─ template_context (JSON)     → dynamic field values
   │    ├─ sections (StreamField)      → section blocks
   │    └─ asset_stacks (JSON list)    → per-page stack selection
   ▼
BuilderRenderer (django_fusion.builder.rendering)
   │  1. flatten stream → plain dicts (PageChooser → URLs)
   │  2. resolve {{ var }} via TemplateFieldEngine (+ URL sanitization)
   │  3. render section partials (op-* components)
   │  4. resolve asset stacks via v2 StackResolver (if configured)
   ├─► server HTML (Wagtail preview / public template)
   └─► to_dict() JSON (data-API road)
   ▼
django_fusion.builder.api  →  GET /builder/pages/  ·  GET /builder/pages/<slug>/
```

The abstract `BuilderPage` has no table; each consuming product subclasses it
concretely. The API discovers concrete subclasses automatically.

## Examples

### Mount in a product (Loop-CRM reference)

```python
# apps/pages/models.py
from django_fusion.builder.models import BuilderPage as FusionBuilderPage

class BuilderPage(FusionBuilderPage):
    template = "builder/page.html"
    parent_page_types = ["pages.HomePage"]
    subpage_types = []
```

```python
# settings INSTALLED_APPS — enables builder templates + static
"django_fusion.builder",
```

```python
# urls.py — the data-API road
from django_fusion.builder.api import builder_page_data, builder_page_list
path("apis/builder/", builder_page_list, name="builder_page_list"),
path("apis/builder/<slug:slug>/", builder_page_data, name="builder_page_data"),
```

### Render a page programmatically

```python
from apps.pages.models import BuilderPage

page = BuilderPage.objects.get(slug="saas-launch").specific
renderer = page.get_builder_renderer()
renderer.theme_attrs()      # 'data-theme="saas" data-brand="loop"'
renderer.sections_html()    # composed op-* section HTML
renderer.css_urls()         # Resolved CSS URLs from v2 asset stacks (or default)
renderer.to_dict()          # JSON payload (theme + resolved sections + issues + asset_stacks)
```

## Asset Stacks Integration (v2)

### Page Model Field

```python
# django_fusion.builder.models.BuilderPage (abstract)
asset_stacks = models.JSONField(
    default=list,
    blank=True,
    verbose_name=_("Asset stacks"),
    help_text=_("Named asset stacks for this page. Example: [\"base\", \"tailwind4\", \"landing\"]"),
)
```

Editors can set `asset_stacks` in the Wagtail admin (collapsible panel).

### Renderer Usage

```python
# django_fusion.builder.rendering.BuilderRenderer
def css_urls(self) -> list[str]:
    page_stacks = getattr(self.page, "asset_stacks", None) or []
    if page_stacks:
        # Use v2 resolver with page-specific stacks
        result = resolver.resolve(page_stacks=page_stacks, ...)
        return [entry.url for entry in resolved.top.get("css", [])]
    return [_safe_static(path) for path in _DEFAULT_CSS]
```

### Data API Payload

```python
def to_dict(self) -> dict:
    page_stacks = getattr(self.page, "asset_stacks", None) or []
    return {
        ...
        "asset_stacks": {
            "page_stacks": page_stacks,
            "default_stacks": get_default_stacks_setting(),
        },
    }
```

The Astro frontend reads `asset_stacks.page_stacks` to know which stacks to request via `/apis/assets/resolve/`.

### Template Usage

```django
{# base.html #}
{% load fusion_assets %}
<!DOCTYPE html>
<html {% if builder_theme_attrs %}{{ builder_theme_attrs }}{% endif %}>
<head>
    <meta charset="utf-8">
    <title>{% block title %}{% endblock %}</title>
    {% asset_stack_top %}   {# auto-injects page.asset_stacks or FUSION_DEFAULT_STACKS #}
</head>
<body>
    {% block content %}{% endblock %}
    {% asset_stack_bottom %}
</body>
</html>
```

```django
{# pages/home.html #}
{% extends "base.html" %}
{% load fusion_assets %}

{# Override stacks for this page #}
{% asset_stack "base" "tailwind4" "landing" %}

{% block content %}
    ...
{% endblock %}
```

## Usage

- **Editors** compose pages in Wagtail: add sections, pick a theme/brand/dark
  mode in the Theme panel, store dynamic-field values in
  `template_context` (e.g. `{"company": {"name": "Custom Platforms"}}`), and
  optionally set `asset_stacks` per page.
- **Frontends** consume `/apis/builder/<slug>/` (resolved JSON) instead of
  duplicating the landing shell. Use `asset_stacks.page_stacks` to request
  the correct assets via `/apis/assets/resolve/`.
- **Previews** render server-side through `builder/page.html`; in preview
  mode a sticky bar reports unresolved dynamic fields.

## Customization

| Need | How |
|---|---|
| Own page shell | Override `template` on the concrete subclass (extend `builder/page.html`). |
| Own theme CSS | Override the `theme_css` block to link your compiled theme SCSS. |
| Own section set | Subclass `BuilderPage` and override `sections` StreamField with your block list. |
| Own section markup | Override `builder/sections/<type>.html` in your templates dir. |
| Extra renderer behavior | Override `get_builder_renderer()` on the concrete model. |
| Extra context values | Pass `context_override` to the renderer (previews, A/B). |
| Per-page assets | Set `asset_stacks` on the page (Wagtail admin) or via `FUSION_PAGE_STACKS`/`FUSION_LAYOUT_STACKS` settings. |

## Best practices

- Keep blocks theme-agnostic — styling lives in the section templates and the
  theme engine, never in block field help text.
- Use `template_context` for dynamic values; never hard-code per-tenant copy.
- Validate with `renderer.preview_issues()` before publishing; unresolved
  fields render empty (fail-safe) but should be fixed.
- Compile the full theme SCSS (your project's `assets/theme/_index.scss`) into your
  pipeline rather than shipping the lean reference build for production.
- Use `asset_stacks` field for page-specific asset bundles; keep global defaults
  in `FUSION_DEFAULT_STACKS` and layout defaults in `FUSION_LAYOUT_STACKS`.

## Remarks & Notes

- The reference mount lives in Loop-CRM (`apps.pages.BuilderPage`,
  `seed_builder`, `/apis/builder/`). Other products mount the same abstract
  model (Custom Platforms, Platform, CRM).
- The abstract model produces no migrations; the concrete subclass does.
- `django_fusion.builder.__init__` must stay import-light (no Wagtail model
  imports) — Django imports it before the app registry is populated.
- v2 asset stacks are opt-in; the builder falls back to `_DEFAULT_CSS` if
  `FUSION_ASSET_STACKS` is not configured.

## Cross-references

- [DF-028 Asset Stacks & Pipelines](28-asset-stacks-and-pipelines.md) — Complete v2 reference
- [DF-029 Tailwind Stack](29-tailwind-stack.md) — Tailwind v3/v4 pipeline details
- [DF-030 Page/Layout Selection](30-assets-page-layout-selection.md) — Per-page/layout stacks
- [DF-031 Workspace Presets](31-workspace-presets.md) — 12 presets for all projects
- [DF-003 Component System](03-component-system.md) — Component assets layer
- [DF-022 Template Fields](22-template-fields.md) — Dynamic field resolution
