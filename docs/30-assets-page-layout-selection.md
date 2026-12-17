# DF-030: Assets Page/Layout Selection

> **Source:** `src/django_fusion/config/asset_pipeline.py` (StackResolver), `src/django_fusion/builder/models.py`, `src/django_fusion/builder/rendering.py`

---

## Overview

Asset stacks can be selected per-page, per-layout, or globally. The resolver follows a clear priority chain, enabling fine-grained control over which CSS/JS loads on each page while keeping sensible defaults.

---

## Priority Chain (Highest → Lowest)

```
1. Explicit {% asset_stack "a" "b" %} in template
2. Explicit API ?stacks=a,b
3. Page stacks (Wagtail field / FUSION_PAGE_STACKS[template])
4. Layout stacks (FUSION_LAYOUT_STACKS[layout])
5. Default stacks (FUSION_DEFAULT_STACKS)
6. Preset defaults (FUSION_ASSET_PRESET)
```

---

## Per-Page Stacks

### 1. Wagtail Page Field (BuilderPage)

```python
# models.py (your product)
class MyPage(BuilderPage):
    asset_stacks = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_("Asset stacks"),
        help_text=_("Named asset stacks for this page. Overrides defaults."),
    )

    content_panels = Page.content_panels + [
        FieldPanel("asset_stacks", classname="collapsible"),
        ...
    ]
```

In template:
```django
{# base.html #}
<head>
    {% asset_stack_top %}
</head>
<body>
    ...
    {% asset_stack_bottom %}
</body>
```

The `BuilderRenderer.css_urls()` method automatically uses `page.asset_stacks` if present.

### 2. `FUSION_PAGE_STACKS` Setting

```python
FUSION_PAGE_STACKS = {
    "pages/home.html": ["base", "tailwind4", "landing"],
    "pages/dashboard.html": ["base", "app", "charts"],
    "pages/pricing.html": ["base", "tailwind4", "pricing"],
}
```

Template path keys match the template used to render the page (e.g., `pages/home.html`).

### 3. Explicit Template Tag

```django
{# pages/home.html #}
{% extends "base.html" %}

{% load fusion_assets %}
{% asset_stack "base" "tailwind4" "landing" %}

{% block content %}
    ...
{% endblock %}
```

---

## Per-Layout Stacks

### 1. `FUSION_LAYOUT_STACKS` Setting

```python
FUSION_LAYOUT_STACKS = {
    "landing": ["landing"],
    "dashboard": ["base", "app", "sidebar"],
    "marketing": ["base", "tailwind4", "marketing"],
    "auth": ["base", "auth"],
    "default": ["base"],
}
```

### 2. Layout Detection

Layout name comes from (in priority order):
1. `request.fusion_layout` — set by middleware/view
2. `{% fusion_layout "landing" %}` — template tag
3. Page's `layout` field (if using BuilderPage with layout field)
4. `default`

### 3. Template Tag

```django
{# base.html #}
{% load fusion_assets %}

{# Set layout for this template #}
{% fusion_layout "landing" %}

<head>
    {% asset_stack_top %}
</head>
```

---

## Global Defaults

```python
FUSION_DEFAULT_STACKS = ["base", "tailwind4", "webpack"]
```

Used when no page/layout/explicit stacks are specified.

---

## Preset Defaults

```python
FUSION_ASSET_PRESET = "webpack-tailwind4"
```

Presets define their own `default_stacks`, `layout_stacks`, `page_stacks` which act as fallbacks before `FUSION_DEFAULT_STACKS`. Project settings override preset defaults.

---

## Builder Integration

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

---

## Template Tags Usage

### In `base.html` (Auto-inject)

```django
{% load fusion_assets %}

<!DOCTYPE html>
<html {% if builder_theme_attrs %}{{ builder_theme_attrs }}{% endif %}>
<head>
    <meta charset="utf-8">
    <title>{% block title %}{% endblock %}</title>
    
    {# Auto-injects FUSION_DEFAULT_STACKS when FUSION_ASSETS_AUTO_INJECT=True #}
    {% asset_stack_top %}
    
    {% block extra_head %}{% endblock %}
</head>
<body>
    {% block content %}{% endblock %}
    
    {# Auto-injects FUSION_DEFAULT_STACKS #}
    {% asset_stack_bottom %}
</body>
</html>
```

Requires context processor:
```python
# settings.py
TEMPLATES[0]["OPTIONS"]["context_processors"].append(
    "django_fusion.contrib.assets.context_processors.fusion_assets_context"
)
FUSION_ASSETS_AUTO_INJECT = True
```

### In Page Template (Explicit)

```django
{% extends "base.html" %}
{% load fusion_assets %}

{# Override stacks for this page #}
{% asset_stack "base" "tailwind4" "landing" %}

{% block content %}
    ...
{% endblock %}
```

### In Layout/Partial (Layout-specific)

```django
{# fragments/page.html #}
{% load fusion_assets %}

{# This fragment uses landing layout stacks #}
{% fusion_layout "landing" %}

<main>
    {% asset_stack_top %}
    ...
</main>
```

---

## API Usage (Astro Frontend)

### Resolve Stacks for Page

```javascript
// Astro page component
const response = await fetch('/apis/assets/resolve/?page=pages/home.html&layout=landing');
const { resolved, stacks_resolved } = await response.json();

// resolved.top.css, resolved.bottom.js
// Use in <head> and before </body>
```

### Full Manifest

```javascript
const manifest = await fetch('/apis/assets/manifest/v2/').then(r => r.json());
// manifest.stacks, manifest.resolved, manifest.sources
```

### Stack Definitions

```javascript
const stacks = await fetch('/apis/assets/stacks/').then(r => r.json());
// stacks.data["tailwind4"] = { kind: "tailwind", entry: "...", ... }
```

---

## Resolution Example

### Settings

```python
FUSION_ASSET_STACKS = {
    "base": {"kind": "static", "layer": "reset", "assets": [{"url": "/static/css/reset.css", "type": "css"}]},
    "tailwind4": {"kind": "tailwind", "layer": "framework", "entry": "styles/globals.css"},
    "webpack": {"kind": "webpack", "layer": "component", "stats_file": "bundles.json"},
    "landing": {"kind": "stack", "extends": ["base", "tailwind4"], "layer": "page", "assets": [{"url": "/static/css/landing.css", "type": "css"}]},
    "app": {"kind": "stack", "extends": ["base", "tailwind4", "webpack"], "layer": "page"},
}

FUSION_DEFAULT_STACKS = ["base", "tailwind4"]
FUSION_LAYOUT_STACKS = {"landing": ["landing"], "dashboard": ["app"]}
FUSION_PAGE_STACKS = {"pages/home.html": ["landing"]}
```

### Request: Home Page (landing layout)

```python
# Resolver input
page = "pages/home.html"     # → FUSION_PAGE_STACKS["pages/home.html"] = ["landing"]
layout = "landing"           # → FUSION_LAYOUT_STACKS["landing"] = ["landing"]
explicit = None
defaults = ["base", "tailwind4"]
```

### Stack Collection (Priority Order)

1. Page stacks: `["landing"]`
2. Layout stacks: `["landing"]` (duplicate, ignored)
3. Default stacks: `["base", "tailwind4"]`

**Final stack order:** `["landing", "base", "tailwind4"]`

### Extends Expansion

1. `landing` → extends `["base", "tailwind4"]`
2. `base` → no extends
3. `tailwind4` → no extends

**Expanded order (depth-first):** `["base", "tailwind4", "landing"]`

### Pipeline Resolution

| Stack | Kind | Resolved Assets |
|-------|------|-----------------|
| `base` | static | reset.css (layer=reset) |
| `tailwind4` | tailwind | globals.css (layer=framework) |
| `landing` | stack | landing.css (layer=page) |

### Final Sorted Output

```
Top (CSS):
1. reset.css (layer=0, source=base)
2. globals.css (layer=20, source=tailwind4)
3. landing.css (layer=50, source=landing)

Bottom (JS):
- (none from these stacks)
```

---

## Conditions & Variants

### Page-Level Conditions

```python
"dark-mode-stack": {
    "kind": "static",
    "layer": "theme",
    "conditions": {
        "page": ["pages/home.html", "pages/dashboard.html"],
    },
    "assets": [{"url": "/static/css/dark-home.css", "type": "css"}],
}
```

Only included when `context.page` matches.

### Language/Direction Variants

```python
"tailwind4": {
    "kind": "tailwind",
    "variants": {
        "rtl": [{"url": "/static/css/rtl.css", "type": "css", "layer": "theme", "replace": True}],
    },
}
```

Auto-selected when `context.direction == "rtl"`.

### Dark Mode Variant

```python
"theme": {
    "kind": "static",
    "layer": "theme",
    "variants": {
        "dark": [{"url": "/static/css/dark-theme.css", "type": "css", "layer": "theme", "replace": True}],
        "light": [{"url": "/static/css/light-theme.css", "type": "css", "layer": "theme"}],
    },
}
```

Selected via `context.variant` or `context.dark_mode`.

---

## Validation

```bash
# Check all page/layout mappings point to known stacks
python manage.py assets_check

# Error: FUSION_PAGE_STACKS['pages/home.html'] references unknown stack: 'nonexistent'
```
