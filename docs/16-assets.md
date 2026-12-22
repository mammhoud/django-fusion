# Assets Pipeline — DF-016

> **Source:** `src/django_fusion/core/assets/views.py`, `src/django_fusion/core/assets/urls.py`, `src/django_fusion/comp/tags/fusion_assets.py`, `src/django_fusion/config/asset_stacks.py`, `src/django_fusion/config/asset_pipeline.py`, `src/django_fusion/config/asset_pipelines.py`

## Overview

The assets module provides API endpoints and template tags that describe which CSS, font, and JS assets should be loaded by the frontend. Designed for **Astro/Next.js + django-fusion** architectures where Wagtail/Django controls the asset manifest and the frontend fetches it at runtime.

**New in v2:** Asset Stacks & Pluggable Pipelines (see [DF-028](28-asset-stacks-and-pipelines.md)) enable named, composable asset stacks with 13 pipeline adapters (webpack, Vite, Astro, Tailwind, Bootstrap, CDN, etc.), layer ordering, variants, and page/layout selection.

---

## Views

### Legacy v1 Endpoints (Backward Compatible)

| Class | URL | Returns | Status codes |
|-------|-----|---------|--------------|
| `AssetsTopView` | `/apis/assets/top/` | `{"status":"ok","data":{"css":[...],"fonts":[...],...}}` | `200` |
| `AssetsBottomView` | `/apis/assets/bottom/` | `{"status":"ok","data":{"js":[...],"inline_js":[...]}}` | `200` |
| `AssetsManifestView` | `/apis/assets/manifest/` | Combined top + bottom manifest | `200` |

All v1 endpoints accept v2 query parameters: `?stacks=...&page=...&layout=...&preset=...&env=...`

### v2 Stack-Based Endpoints

| Class | URL | Description |
|-------|-----|-------------|
| `AssetStacksView` | `/apis/assets/stacks/` | All configured stack definitions |
| `AssetStackDetailView` | `/apis/assets/stacks/<name>/` | Single stack definition |
| `AssetManifestV2View` | `/apis/assets/manifest/v2/` | Full v2 manifest with resolved assets |
| `AssetPresetsView` | `/apis/assets/presets/` | Available workspace presets |
| `AssetStackResolveView` | `/apis/assets/resolve/` | Resolve specific stack combination |

All v2 endpoints return `X-Fusion-Asset-Version` header for version skew detection.

### Per-Component Asset Endpoints (Phase 3)

| Class | URL | Description |
|-------|-----|-------------|
| `ComponentAssetsView` | `/apis/assets/components/` | Full component→chunk map |
| `ComponentAssetDetailView` | `/apis/assets/components/<name>/` | Single component assets |
| `PageAssetsView` | `/apis/assets/page/<path>/` | Minimal chunk set for page |

---

## Wiring

```python
# urls.py
from django_fusion.core.assets import urls as assets_urls

urlpatterns = [
    # ... other routes ...
    path("apis/assets/", include(assets_urls)),
]
```

This exposes all endpoints under `/apis/assets/`.

---

## Configuration

### Legacy: `FUSION_ASSETS` / `FUSION_PIPELINE`

```python
FUSION_ASSETS = {
    "top": {
        "css": ["/static/css/fusion.css"],
        "fonts": ["/static/fonts/remixicon/remixicon.css"],
        "preconnect": ["https://fonts.googleapis.com"],
        "inline_css": [],
    },
    "bottom": {
        "js": ["/static/js/fusion-bridge.js"],
        "inline_js": [],
    },
}

FUSION_PIPELINE = {
    "enabled": True,
    "static_url": "/static/",
    "webpack": {
        "enabled": True,
        "stats_file": "/path/to/bundles.json",
        "bundle_dir": "bundles/cms-fusion/",
    },
    "components": {
        "enabled": True,
        "manifest_path": "/path/to/components/manifest.json",
    },
}
```

**Normalized to v2:** Legacy `FUSION_ASSETS` becomes the `default` stack in `FUSION_ASSET_STACKS`. Pipeline settings map to stack configurations.

---

### v2: Asset Stacks (Recommended)

```python
FUSION_ASSET_STACKS = {
    "base": {
        "kind": "static",
        "layer": "reset",
        "assets": [
            {"url": "https://fonts.googleapis.com", "type": "preconnect", "layer": "reset"},
            {"url": "https://fonts.gstatic.com", "type": "preconnect", "layer": "reset"},
            {"url": "https://fonts.googleapis.com/css2?family=...", "type": "font", "layer": "tokens"},
        ],
    },
    "tailwind4": {
        "kind": "tailwind",
        "pipeline": "vite",
        "entry": "styles/globals.css",
        "content": ["templates/**/*.html", "components/**/*.html"],
        "preflight": True,
        "layer": "framework",
        "optional": True,
    },
    "webpack": {
        "kind": "webpack",
        "stats_file": "/path/to/bundles.json",
        "entry": "landing",
        "layer": "component",
        "optional": True,
    },
    "components": {
        "kind": "component",
        "layer": "component",
        "optional": True,
    },
}

FUSION_DEFAULT_STACKS = ["base", "tailwind4", "webpack"]
FUSION_LAYOUT_STACKS = {"landing": ["landing"], "dashboard": ["app"]}
FUSION_PAGE_STACKS = {"pages/home.html": ["landing"]}
FUSION_ASSET_LAYERS = {"reset": 0, "tokens": 10, "framework": 20, "theme": 30, "layout": 40, "page": 50, "component": 60, "override": 70}
FUSION_ASSET_MANIFEST = {"OUTPUT_PATH": "assets/manifest.json", "VERSION": 2, "SERVING_MODE": "hybrid", "APPROACH": "render"}
FUSION_WORKSPACE_PACKAGES = {"@operit/design-system": "packages/design-system/dist"}
FUSION_ASSETS_AUTO_INJECT = True
FUSION_ASSET_PRESET = None
FUSION_ASSET_ENV = None
```

See [DF-028](28-asset-stacks-and-pipelines.md) for complete schema.

---

## Response Shapes

### Legacy v1 Top Assets

```json
{
  "status": "ok",
  "data": {
    "css": ["/static/css/fusion.css"],
    "fonts": ["/static/fonts/remixicon/remixicon.css"],
    "preconnect": ["https://fonts.googleapis.com"],
    "inline_css": []
  }
}
```

### Legacy v1 Bottom Assets

```json
{
  "status": "ok",
  "data": {
    "js": ["/static/js/fusion-bridge.js"],
    "inline_js": []
  }
}
```

### v2 Manifest (Full)

```json
{
  "status": "ok",
  "data": {
    "version": 2,
    "env": "prod",
    "preset": "webpack-tailwind4",
    "serving_mode": "hybrid",
    "approach": "render",
    "stacks": {...},
    "resolved": {
      "top": {"preconnect": [], "fonts": [], "css": [], "preload": [], "inline_css": []},
      "bottom": {"js": [], "modulepreload": [], "inline_js": []}
    },
    "sources": {"webpack": ".../bundles.json", "vite": ".../.vite/manifest.json"},
    "warnings": [],
    "errors": []
  }
}
```

### v2 Resolve (Specific Stacks)

```json
{
  "status": "ok",
  "data": {
    "resolved": {...},
    "stacks_resolved": ["base", "tailwind4", "webpack"],
    "warnings": [],
    "errors": []
  }
}
```

---

## Template Tags

```django
{% load fusion_assets %}

<head>
    {# v2: explicit stacks #}
    {% asset_stack_top "base" "tailwind4" %}
    {% asset_stack_bottom "webpack" "components" %}
    
    {# v2: auto-inject (requires FUSION_ASSETS_AUTO_INJECT=True + context processor) #}
    {% asset_stack_top %}
    {% asset_stack_bottom %}
    
    {# v2: full manifest #}
    {% asset_manifest_v2 stacks="base,webpack" page="pages/home.html" preset="full" env="prod" %}
    
    {# v1: legacy (backward compatible) #}
    {% fusion_top_assets stacks="base,webpack" %}
    {% fusion_bottom_assets stacks="webpack,components" %}
    {% fusion_assets_manifest stacks="..." page="..." layout="..." %}
</head>
```

| Tag | Output |
|-----|--------|
| `{% asset_stack "a" "b" %}` | Top + bottom assets for stacks |
| `{% asset_stack_top "a" "b" %}` | Top assets only |
| `{% asset_stack_bottom "a" "b" %}` | Bottom assets only |
| `{% asset_manifest_v2 %}` | `<script>window.__FUSION_ASSETS_V2__ = {...}</script>` |
| `{% fusion_top_assets %}` | Legacy — CSS links + font preloads |
| `{% fusion_bottom_assets %}` | Legacy — JS scripts |
| `{% fusion_assets_manifest %}` | Legacy — `<script>window.__FUSION_ASSETS__ = {...}</script>` |

---

## Auto-Inject in `base.html`

Add context processor to `settings.py`:

```python
TEMPLATES[0]["OPTIONS"]["context_processors"].append(
    "django_fusion.contrib.assets.context_processors.fusion_assets_context"
)
FUSION_ASSETS_AUTO_INJECT = True  # default
```

Then in `base.html`:

```django
{% load fusion_assets %}

<head>
    <meta charset="utf-8">
    <title>{% block title %}{% endblock %}</title>
    {% asset_stack_top %}
</head>
<body>
    {% block content %}{% endblock %}
    {% asset_stack_bottom %}
</body>
```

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

# Comprehensive validation (CI)
python manage.py assets_check \
    [--env dev|preview|prod|test] \
    [--manifest PATH] \
    [--strict] \
    [--check-skew] \
    [--frontend-build PATH]
```

---

## Next.js / Astro Integration

### Astro (Server-Rendered)

```astro
---
// layouts/Layout.astro
const response = await fetch('/apis/assets/resolve/?page=pages/home.html&layout=landing');
const { resolved } = await response.json();
---

<html>
<head>
    {resolved.top.css.map(url => <link rel="stylesheet" href={url} />)}
    {resolved.top.preconnect.map(url => <link rel="preconnect" href={url} />)}
    {resolved.top.inline_css.map(css => <style set:html={css} />)}
</head>
<body>
    <slot />
    {resolved.bottom.js.map(url => <script src={url} defer />)}
    {resolved.bottom.inline_js.map(js => <script set:html={js} />)}
</body>
</html>
```

### Next.js (Client-Side)

```tsx
// components/FusionAssets.tsx
useEffect(() => {
    fetch('/apis/assets/manifest/v2/')
        .then(r => r.json())
        .then(data => {
            data.resolved.top.css.forEach(url => {
                const link = document.createElement('link');
                link.rel = 'stylesheet';
                link.href = url;
                document.head.appendChild(link);
            });
            data.resolved.bottom.js.forEach(url => {
                const script = document.createElement('script');
                script.src = url;
                script.defer = true;
                document.body.appendChild(script);
            });
        });
}, []);
```

---

## Design Rationale

| Asset Type | Loading Strategy | Why |
|------------|-----------------|-----|
| CSS (Tailwind/SCSS) | Build-time import or API | Needed before first paint |
| Fonts (Google/self-hosted) | Build-time or API preconnect | Performance — font loading should not wait |
| JS (fusion-bridge, chunks) | Runtime API fetch | Deferred scripts don't block rendering; backend can change manifest without rebuild |
| Critical CSS | Inline via `inline_css` | Above-the-fold paint optimization |

---

## Cross-References

- [DF-028 Asset Stacks & Pipelines](28-asset-stacks-and-pipelines.md) — Complete v2 reference
- [DF-029 Tailwind Stack](29-tailwind-stack.md) — Tailwind v3/v4 pipeline details
- [DF-030 Page/Layout Selection](30-assets-page-layout-selection.md) — Per-page/layout stacks
- [DF-031 Workspace Presets](31-workspace-presets.md) — 12 presets for all projects
- [DF-009 Health Checks](09-health.md) — Health module
- [DF-003 Component System](03-component-system.md) — Component assets
- [DF-007 Configuration](07-configuration.md) — Settings reference
- [DF-017 Integration Modes](17-integration-modes.md) — Asset road per mode
- [DF-021 Landing Builder](21-landing-builder.md) — Builder stack selection


## Interactive runtime assets

`{% htmx_assets %}` emits the HTMX script (CDN with SRI or the optional
`htmx` bundle entry) plus configured extensions and the interactive config.
`{% fusion_alpine_assets %}` does the same for Alpine, and
`{% interactive_assets %}` combines both with the bridge config — each is
idempotent per render.

Optional webpack entries (`htmx`, `alpine`) are registered only when their npm
dependency resolves, so a base install never requires them. Point
`ALPINE_BUNDLE_URL` / `htmx.cdn_url` or `FUSION_WEBPACK_ENTRIES` at a custom
build when you self-host the runtimes.

HTMX is CDN-delivered by design: `{% htmx_assets %}` emits the CDN script with
the integrity hash from `FUSION_INTERACTIVE.htmx` (SRI), so no `htmx` webpack
entry is required for the default road. The interactive **bridge** (HTMX ×
Alpine lifecycle, SSE client, stores) is not part of the webpack bundle — it
ships in [`js/fusion-js`](../js/fusion-js) (`@fusion-js` modules: `htmx`,
`alpine`, `interactive`), built separately with `npm run build` there and
consumed by Astro/SPA frontends (see [DF-032](32-htmx-alpine-interop.md)).
