# DF-028: Asset Stacks and Pluggable Pipelines

> **Source:** `src/django_fusion/config/asset_stacks.py`, `src/django_fusion/config/asset_pipeline.py`, `src/django_fusion/config/asset_pipelines.py`

---

## Overview

Asset stacks provide a declarative way to define named, ordered sets of frontend assets (CSS, JS, fonts, preconnect, inline) with pluggable pipeline adapters that resolve each stack from its build system (webpack, Vite, Astro, Tailwind, Bootstrap, CDN, etc.). This replaces the legacy single `FUSION_ASSETS` dictionary with a composable, layered system that supports:

- **Named stacks** — `base`, `tailwind4`, `webpack`, `components`, `landing`, etc.
- **Pipeline adapters** — 13 built-in adapters for every build system in the workspace
- **Layer ordering** — `reset → tokens → framework → theme → layout → page → component → override`
- **Stack inheritance** — `extends: ["base", "tailwind4"]` with cycle detection
- **Variants** — `dark`, `light`, `rtl`, `theme`, `brand`, `tenant`
- **Conditions** — per page, language, direction, tenant, template path, serving mode
- **Page/layout selection** — explicit stacks per page template or layout

---

## Settings Schema

### `FUSION_ASSET_STACKS`

```python
FUSION_ASSET_STACKS = {
    "base": {
        "kind": "static",
        "layer": "framework",
        "assets": [
            {"url": "https://fonts.googleapis.com", "type": "preconnect", "layer": "reset"},
            {"url": "https://fonts.gstatic.com", "type": "preconnect", "layer": "reset"},
            {"url": "https://fonts.googleapis.com/css2?family=...", "type": "font", "layer": "tokens"},
        ],
    },
    "tailwind4": {
        "kind": "tailwind",
        "pipeline": "vite",           # "vite" | "cli" | "postcss" | "webpack"
        "entry": "styles/globals.css",
        "content": ["templates/**/*.html", "components/**/*.html"],
        "preflight": True,
        "layer": "framework",
        "optional": True,
    },
    "webpack": {
        "kind": "webpack",
        "layer": "component",
        "stats_file": "/path/to/bundles.json",
        "entry": "landing",
        "optional": True,
    },
    "components": {
        "kind": "component",
        "layer": "component",
        "optional": True,
    },
    "landing": {
        "kind": "stack",
        "extends": ["base", "tailwind4"],
        "assets": [
            {"url": "/static/css/landing.css", "type": "css", "layer": "page"},
            {"url": "/static/js/landing.js", "type": "js", "layer": "page"},
        ],
    },
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `kind` | string | Yes | Pipeline adapter: `static`, `webpack`, `vite`, `astro`, `tailwind`, `bootstrap`, `scss`, `gulp`, `cdn`, `component`, `inline`, `package`, `remote-manifest`, `django-static`, `stack` |
| `extends` | list[str] | No | Stack names to inherit from (depth-first, cycle-detected) |
| `assets` | list | No | Explicit `AssetEntry` objects (for `static`, `cdn`, `inline`, `stack` kinds) |
| `pipeline` | string | No | Sub-pipeline for `tailwind`: `vite`, `cli`, `postcss`, `webpack` |
| `entry` | string | No | Entry point (e.g., `styles/globals.css`, `src/main.tsx`) |
| `content` | list[str] | No | Content globs for Tailwind scanning |
| `preflight` | bool | No | Include Tailwind preflight (default: `True`) |
| `layer` | string/int | No | Default layer for this stack's assets |
| `stats_file` | string | No | Path to webpack `bundles.json` |
| `manifest` | string | No | Path to Vite/Astro manifest.json |
| `rtl` | bool | No | Include RTL variant for Bootstrap/SCSS |
| `variants` | dict | No | Variant-specific asset lists: `dark`, `light`, `rtl`, `theme`, `brand`, `tenant` |
| `conditions` | dict | No | Condition → allowed values mapping |
| `optional` | bool | No | Warn + skip if missing (default: `False`) |
| `scope` | string | No | `global`, `layout`, `page`, `component` (default: `global`) |

### `FUSION_DEFAULT_STACKS`

```python
FUSION_DEFAULT_STACKS = ["base", "tailwind4", "webpack"]
```

List of stack names to include by default (lowest priority in resolution).

### `FUSION_LAYOUT_STACKS`

```python
FUSION_LAYOUT_STACKS = {
    "landing": ["landing"],
    "dashboard": ["base", "app"],
    "default": ["base"],
}
```

Layout name → stack list mapping. Layout is determined from template context or `{% fusion_layout %}` tag.

### `FUSION_PAGE_STACKS`

```python
FUSION_PAGE_STACKS = {
    "pages/home.html": ["landing"],
    "pages/dashboard.html": ["base", "app", "charts"],
}
```

Page template path → stack list mapping. Highest priority in resolution.

### `FUSION_ASSET_LAYERS`

```python
FUSION_ASSET_LAYERS = {
    "reset": 0,
    "tokens": 10,
    "framework": 20,
    "theme": 30,
    "layout": 40,
    "page": 50,
    "component": 60,
    "override": 70,
}
```

Custom layer weights (lower = earlier). Merged with defaults.

### `FUSION_ASSET_MANIFEST`

```python
FUSION_ASSET_MANIFEST = {
    "OUTPUT_PATH": "assets/manifest.json",
    "VERSION": 2,
    "SERVING_MODE": "django-template",
    "APPROACH": "render",
}
```

Manifest output configuration.

### `FUSION_WORKSPACE_PACKAGES`

```python
FUSION_WORKSPACE_PACKAGES = {
    "@operit/design-system": "packages/design-system/dist",
    "fusion-js": "packages/fusion-js/dist",
}
```

Maps workspace package names to their public static paths (for `PackagePipeline`).

### `FUSION_ASSETS_AUTO_INJECT`

```python
FUSION_ASSETS_AUTO_INJECT = True  # default
```

When `True`, the context processor injects `FUSION_DEFAULT_STACKS` into every template, enabling `{% asset_stack_top %}` and `{% asset_stack_bottom %}` without explicit `{% asset_stack %}` tags.

### `FUSION_ASSET_PRESET`

```python
FUSION_ASSET_PRESET = "webpack-tailwind4"  # or any preset name
```

Opt-in to a workspace preset (see DF-031).

### `FUSION_ASSET_ENV`

```python
FUSION_ASSET_ENV = "prod"  # "dev" | "preview" | "prod" | "test" | None → DEBUG-derived
```

Environment for asset resolution.

---

## Resolution Algorithm

`StackResolver.resolve(request=None, page=None, layout=None, stacks=None, preset=None, env=None) -> ResolvedAssets`

### Step 1: Select Stacks (Priority Order)

1. **Explicit `stacks=` argument** — from `{% asset_stack "a" "b" %}` or API `?stacks=a,b`
2. **Context stacks** — pushed by `{% asset_stack %}` tag in template
3. **Page stacks** — `page.get_asset_stacks()` / Wagtail field / `FUSION_PAGE_STACKS[template]`
4. **Layout stacks** — `FUSION_LAYOUT_STACKS[layout]`
5. **Default stacks** — `FUSION_DEFAULT_STACKS`
6. **Preset stacks** — from `FUSION_ASSET_PRESET` (merged as defaults)

### Step 2: Expand `extends`

Depth-first expansion of `kind="stack"` via `extends`. Cycle detection prevents infinite loops. `optional` stacks warn and skip; `required` (default) raise on missing.

### Step 3: Adapt via Pipeline

Each stack runs through its pipeline adapter → `AssetEntry[]`.

### Step 4: Add Component Layer

Co-located assets for every `{% comp %}` on the page (from analyzer/component map).

### Step 5: Sort & Dedupe

Sort by `(layer_weight, stack_order, entry_weight)`. Dedupe by URL (first wins). Later `override` layer with `replace=True` replaces earlier.

### Step 6: Emit `ResolvedAssets`

```python
{
    "top": {
        "preconnect": [...],
        "fonts": [...],
        "css": [...],
        "preload": [...],
        "inline_css": [...],
    },
    "bottom": {
        "js": [...],
        "modulepreload": [...],
        "inline_js": [...],
    }
}
```

### Step 7: Cache

Keyed by `(page, layout, stacks, preset, env, settings_signature, manifest_mtime)`.

---

## Pipeline Adapters (13 Built-in)

| Kind | Source | Use Case |
|------|--------|----------|
| `static` | Explicit URL lists | Legacy `FUSION_ASSETS`, fonts, CDN preconnect |
| `webpack` | `bundles.json` (chunks/assets) | CMS, platform, ctc assets, django-fusion |
| `vite` | `.vite/manifest.json` | POS, CRM, Notes, pos-designs |
| `astro` | `dist/_astro/*` + `manifest.json` | platform, structa, ctc, CRM, POS, Notes |
| `tailwind` | v4 CSS-first (Vite/CLI/PostCSS/webpack) or v3 config | All Tailwind projects |
| `bootstrap` | SCSS entry or compiled CSS + RTL | CMS, ctc assets, theme/bol |
| `scss` | Generic Sass entry | platform, ctc, theme |
| `gulp` | Legacy gulp manifest | `assets/theme/bol` |
| `cdn` | URL + integrity/crossorigin/nonce | HTMX CDN, fonts, Alpine CDN |
| `component` | Co-located `.css`/`.js` + component manifest | django-fusion components |
| `inline` | `inline_css` / `inline_js` | Critical CSS, runtime config |
| `package` | `node_modules` / workspace packages | `@operits/design-system`, `fusion-js` |
| `remote-manifest` | Runtime JSON fetch | Multi-service deployments |
| `django-static` | `staticfiles_storage` / `ManifestStaticFilesStorage` | All Django serving |
| `stack` | Composite via `extends` (handled by resolver) | Composed stacks |

---

## AssetEntry Flags

```python
AssetEntry(
    url="/static/css/app.css",
    type=AssetType.CSS,
    layer=AssetLayer.FRAMEWORK,
    media="screen",
    integrity="sha384-...",      # SRI
    crossorigin="anonymous",
    nonce="...",           # CSP nonce
    defer=False,
    async_attr=False,
    module=False,
    nomodule=False,
    preload=True,          # rel="preload" as="style"
    prefetch=False,
    weight=0,
    source="tailwind4",
    condition="dark",      # conditional inclusion
    replace=True,          # replace earlier same-URL entry
    fetchpriority="high",
)
```

---

## AssetManifest v2 Format

```json
{
  "version": 2,
  "generated_at": "2026-...",
  "env": "prod",
  "preset": "webpack-tailwind4",
  "stacks": {"landing": {"kind": "stack", "extends": ["base", "tailwind4"]}},
  "resolved": {
    "top": {"preconnect": [], "fonts": [], "css": [], "preload": [], "inline_css": []},
    "bottom": {"js": [], "modulepreload": [], "inline_js": []}
  },
  "sources": {"webpack": ".../bundles.json", "vite": ".../.vite/manifest.json", "astro": ".../manifest.json"},
  "approach": "render"
}
```

Written by `collectstatic`/`sync_assets` and consumed by both Django template tags and Astro frontend via `/apis/assets/manifest/v2/`.

---

## Template Tags (v2)

```django
{% load fusion_assets %}

{# Explicit stacks #}
{% asset_stack "base" "tailwind4" "webpack" %}
{% asset_stack_top "base" "tailwind4" %}
{% asset_stack_bottom "webpack" "components" %}

{# Auto-inject (requires FUSION_ASSETS_AUTO_INJECT=True + context processor) #}
<head>
    {% asset_stack_top %}
</head>
<body>
    ...
    {% asset_stack_bottom %}
</body>

{# Full v2 manifest #}
{% asset_manifest_v2 stacks="base,webpack" page="pages/home.html" preset="full" env="prod" %}
```

### Enhanced v1 Tags (Backward Compatible)

```django
{% fusion_top_assets stacks="base,theme" %}
{% fusion_bottom_assets stacks="webpack,components" %}
{% fusion_assets_manifest stacks="..." page="..." layout="..." %}
```

---

## API Endpoints (v2)

| Endpoint | Description |
|----------|-------------|
| `GET /apis/assets/stacks/` | All configured stacks |
| `GET /apis/assets/stacks/<name>/` | Single stack definition |
| `GET /apis/assets/manifest/v2/` | Full v2 manifest |
| `GET /apis/assets/presets/` | Available presets |
| `GET /apis/assets/resolve/?stacks=...&page=...&layout=...&preset=...&env=...` | Resolve stacks |

All v2 endpoints return `X-Fusion-Asset-Version` header for version skew detection.

### Enhanced v1 Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /apis/assets/top/?stacks=...&page=...&layout=...` | Top assets |
| `GET /apis/assets/bottom/?stacks=...&page=...&layout=...` | Bottom assets |
| `GET /apis/assets/manifest/?stacks=...&page=...&layout=...` | Full manifest |

---

## Management Commands

```bash
# Generate v2 manifest
python manage.py generate_asset_manifest_v2 \
    [--output PATH] \
    [--page PAGE_TEMPLATE] \
    [--layout LAYOUT] \
    [--preset PRESET] \
    [--env dev|preview|prod|test] \
    [--check]

# Comprehensive validation (recommended for CI)
python manage.py assets_check \
    [--env dev|preview|prod|test] \
    [--manifest PATH] \
    [--strict] \
    [--check-skew] \
    [--frontend-build PATH]
```

### `assets_check` Validates

- Every stack name resolves and has a pipeline adapter
- Every local static URL exists on disk
- Tailwind content globs match ≥1 file
- No duplicate URLs across layers without `replace=True`
- Every page/layout mapping points to a known stack
- Manifest file parses and is valid v2
- Dev/preview/prod manifests agree on entry names
- Desktop mode has no external URLs unless `allow_remote=True`
- Version skew between Django manifest and frontend build

---

## Backward Compatibility

- **Zero breaking changes** to existing `FUSION_ASSETS`, `FUSION_PIPELINE`, `FUSION_COMPONENT_ASSETS`
- Legacy template tags (`fusion_top_assets`, `fusion_bottom_assets`, `fusion_assets_manifest`) work unchanged
- Legacy API endpoints work unchanged
- Legacy manifest v1 still generated and consumed
- New features are opt-in via `FUSION_ASSET_STACKS` setting

---

## Migration Path

1. Add `FUSION_ASSET_STACKS` to settings
2. Add `FUSION_DEFAULT_STACKS` to settings
3. Run `python manage.py generate_asset_manifest_v2`
4. Update templates to use `{% asset_stack_top/bottom %}` for new stacks
5. Update frontend to use `/apis/assets/resolve/` or `/apis/assets/manifest/v2/`
6. Legacy `{% fusion_top_assets %}` continues to work for backward compatibility
