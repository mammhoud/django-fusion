# Integration Modes, Health, and Project Boundaries — DF-017

This guide records the supported ways to use django-fusion in a Django/Wagtail
site and the boundaries between reusable library code and deployment-specific
project code.

## 1. Project organization

django-fusion is installed into your project, so the two trees sit side by
side rather than in one another. The library half is fixed; the project half is
yours to shape:

```text
django-fusion/                               # the installed package
├── src/django_fusion/core/assets/           # canonical asset JSON API (v1 + v2)
├── src/django_fusion/core/health/           # app, DB, media, asset probes
├── src/django_fusion/comp/templatetags/     # fusion and component tags
└── docs/                                    # library contracts and examples

your-project/                                # your Django/Wagtail site
├── apps/                                    # your models, routes, adapters
├── configs/                                 # your layered project config (DF-007)
├── www/urls.py                              # your URL mounts
├── templates/                               # your templates and fragments
└── static/bundles/                          # your webpack output
```

**Rule:** reusable request/response behavior belongs in `django-fusion`;
site-specific paths, CDN credentials, storage providers, and proxy mounts stay
in the site or infrastructure layer.

## 2. Mode A — Django templates with webpack loader

Use this mode when Django/Wagtail returns the document or a `TemplateResponse`.
The webpack stats file is read by `django-webpack-loader` and the template emits
the generated bundle tags.

```django
{% load render_bundle from webpack_loader %}
<head>
    {% render_bundle 'fusion' 'css' %}
</head>
<body>
    {{ page_content }}
    {% render_bundle 'fusion' 'js' %}
</body>
```

Typical settings are site-owned because each site has a different bundle
folder and stats file:

```python
WEBPACK_LOADER = {
    "DEFAULT": {
        "BUNDLE_DIR_NAME": "bundles/main/",
        "STATS_FILE": BASE_DIR / "staticfiles" / "bundles" / "main" / "webpack-stats.json",
    }
}
```

Use this mode for:

- full-page server rendering;
- Wagtail previews and admin-adjacent pages;
- HTMX responses where the outer document already owns the asset tags.

For HTMX, use the existing fusion rendering pipeline and `TemplateResponse`;
do not return an asset JSON payload in place of the requested fragment.

## 3. Mode B — django-fusion asset JSON API (v1 + v2)

Use this mode when a decoupled frontend (for example Astro, Next.js) owns the page
shell and needs a backend-controlled manifest.

Mount the canonical URL module from the site URL configuration. The path is
site-owned; keep one mount per site and do not add compatibility aliases:

```python
from django.urls import include, path
from django_fusion.core.assets import urls as assets_urls

urlpatterns = [
    path("apis/assets/", include(assets_urls)),
]
```

Current project mounts are:

| Site | Asset API mount |
|---|---|
| Custom Platforms (unified) | `/apis/assets/` |
| Platform (multi-tenant) | `/apis/assets/` |
| CMS Fusion | `/apis/assets/` |

### v1 Endpoints (Backward Compatible)

| Endpoint | Response |
|---|---|
| `<mount>/top/` | CSS, fonts, preconnect, inline CSS |
| `<mount>/bottom/` | deferred JS and inline JS |
| `<mount>/manifest/` | combined `top` and `bottom` manifest |

All v1 endpoints accept v2 query parameters: `?stacks=...&page=...&layout=...&preset=...&env=...`

### v2 Stack-Based Endpoints (New)

| Endpoint | Response |
|---|---|
| `<mount>/stacks/` | All configured stack definitions |
| `<mount>/stacks/<name>/` | Single stack definition |
| `<mount>/manifest/v2/` | Full v2 manifest with resolved assets |
| `<mount>/presets/` | Available workspace presets |
| `<mount>/resolve/?stacks=...&page=...&layout=...&preset=...&env=...` | Resolve specific stack combination |

All v2 endpoints return `X-Fusion-Asset-Version` header for version skew detection.

### Legacy Configuration (Normalized to v2 `default` stack)

```python
FUSION_ASSETS = {
    "top": {"css": ["/static/bundles/site.css"], "fonts": [], "preconnect": []},
    "bottom": {"js": ["/static/bundles/site.js"], "inline_js": []},
}
```

The same manifest can be embedded in a server-rendered document:

```django
{% load fusion_assets %}
{% fusion_assets_manifest %}
```

This writes `window.__FUSION_ASSETS__` and lets a frontend hydrate without a
second request. The API and template tag share `_get_assets_config()`; there
is one source of truth.

## 4. Response selection by use case

| Use case | Return | Asset source |
|---|---|---|
| Full Django page | `TemplateResponse` / normal template | webpack loader tags or fusion tags (v1/v2) |
| HTMX/Unpoly fragment | fragment `TemplateResponse` with fusion headers | parent document owns bundles |
| Astro/Next.js/SPA page | `JsonResponse` page data | `/apis/assets/resolve/` (v2) or `/apis/assets/manifest/v2/` |
| Health probe | `JsonResponse` with `status`, `checks`, warnings/errors | `django_fusion.core.health` |
| Webhook/API client | explicit JSON API response | asset API only when needed |

Do not mix these contracts: a fragment endpoint should not silently switch to
JSON just because a client also needs assets.

## 5. Asset Stacks & Pluggable Pipelines (v2)

New in v2.0.2: declarative asset stacks with 13 pipeline adapters (webpack, Vite, Astro, Tailwind, Bootstrap, CDN, etc.), layer ordering, variants, conditions, and page/layout selection. This is an **opt-in** layer on top of the existing v1 pipeline.

### Quick Start

```python
# settings.py
FUSION_ASSET_STACKS = {
    "base": {
        "kind": "static",
        "layer": "reset",
        "assets": [
            {"url": "https://fonts.googleapis.com", "type": "preconnect", "layer": "reset"},
            {"url": "https://fonts.gstatic.com", "type": "preconnect", "layer": "reset"},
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
}

FUSION_DEFAULT_STACKS = ["base", "tailwind4", "webpack"]
FUSION_LAYOUT_STACKS = {"landing": ["landing"], "dashboard": ["app"]}
FUSION_PAGE_STACKS = {"pages/home.html": ["landing"]}
FUSION_ASSET_MANIFEST = {"OUTPUT_PATH": "assets/manifest.json", "VERSION": 2, "SERVING_MODE": "hybrid", "APPROACH": "render"}
FUSION_ASSETS_AUTO_INJECT = True
FUSION_ASSET_PRESET = "webpack-tailwind4"  # or any preset from DF-031
```

### Template Integration

```django
{% load fusion_assets %}

<head>
    {% asset_stack_top %}        {# auto-injects FUSION_DEFAULT_STACKS #}
    {% asset_stack_top "base" "tailwind4" "landing" %}  {# explicit #}
</head>
<body>
    {% block content %}{% endblock %}
    {% asset_stack_bottom %}
</body>
```

Requires context processor in `settings.py`:

```python
TEMPLATES[0]["OPTIONS"]["context_processors"].append(
    "django_fusion.contrib.assets.context_processors.fusion_assets_context"
)
```

### API Integration (Astro Example)

```astro
---
const response = await fetch('/apis/assets/resolve/?page=pages/home.html&layout=landing');
const { resolved } = await response.json();
---

<html>
<head>
    {resolved.top.css.map(url => <link rel="stylesheet" href={url} />)}
    {resolved.top.preconnect.map(url => <link rel="preconnect" href={url} />)}
</head>
<body>
    <slot />
    {resolved.bottom.js.map(url => <script src={url} defer />)}
</body>
</html>
```

### Validation

```bash
# Generate manifest
python manage.py generate_asset_manifest_v2 --check

# Comprehensive validation (CI)
python manage.py assets_check --strict --check-skew --frontend-build ./frontend/dist
```

See [DF-028](28-asset-stacks-and-pipelines.md) for complete reference, [DF-029](29-tailwind-stack.md) for Tailwind, [DF-030](30-assets-page-layout-selection.md) for page/layout selection, and [DF-031](31-workspace-presets.md) for 12 workspace presets.

---

## 6. Health and shared-media boundary

Reusable checks now live in `django_fusion.core.health`:

```python
from django_fusion.core.health import (
    asset_health_check,
    media_health_check,
)
```

The checks preserve the historical response shape:

```json
{
  "status": "ok | degraded | unhealthy",
  "checks": {},
  "warnings": [],
  "errors": []
}
```

`media_health_check` checks `MEDIA_ROOT`, writability, file count, and common
subdirectories. `asset_health_check` checks `STATIC_ROOT`, `MEDIA_ROOT`, the
webpack `STATS_FILE`, and bundle files.

Site-specific CMS/LMS health adapters may remain thin project-layer integrations,
but the shared implementation is canonical in django-fusion. New code should
import directly from django-fusion. Keep these concerns in the project layer:

- S3/CDN credentials and remote availability;
- host-specific `shared-media` routing;
- site-specific required directories;
- deployment policy deciding whether degraded should fail readiness.

The shared Nginx service remains infrastructure, not a Django model or asset
registry. It serves read-only static/media mounts; Django health checks verify
the source roots and generated bundles.

## 7. Remarks and failure modes

- `django-webpack-loader` is optional. Install `django-fusion[webpack]` only
  for the loader mode.
- A missing webpack stats file is normally `degraded`, not an import failure;
  production readiness policy can promote it to a hard failure.
- Keep `/health/` unauthenticated for container probes unless the deployment
  adds a probe token or network restriction.
- The historical `django_fusion.plugins.webpack.assets` compatibility package was
  removed. Import asset views and URL patterns directly from
  `django_fusion.core.assets` and `django_fusion.core.assets.urls`.
- Use `fragment_name` for fragment identity. Do not invent parallel context
  keys such as `fragment`, `name`, or `fragment_slug`.
- **Zero breaking changes** — legacy `FUSION_ASSETS`, `FUSION_PIPELINE`, `FUSION_COMPONENTS` settings continue to work unchanged.

## 8. Forward work

This chapter describes shipped integration modes only. Build-pipeline
enhancements are kept outside this reference set. Do not add a phase table
here; a chapter that grows a roadmap is how the old plan files went stale.

## Related

- [DF-009 Health checks](09-health.md)
- [DF-016 Assets pipeline](16-assets.md)
- [DF-028 Asset Stacks & Pipelines](28-asset-stacks-and-pipelines.md)
- [DF-029 Tailwind Stack](29-tailwind-stack.md)
- [DF-030 Page/Layout Selection](30-assets-page-layout-selection.md)
- [DF-031 Workspace Presets](31-workspace-presets.md)
- [DF-005 Routing](05-routing.md)
- [DF-000 Documentation index](INDEX.md)


## Interactive stack per integration mode

| Mode | HTMX | Alpine | Bridge |
|---|---|---|---|
| Django templates | `hx_*` tags + `{% htmx_assets %}` | optional `{% fusion_alpine_assets %}` | `{% interactive_assets %}` |
| Astro / SPA frontends | HTMX CDN or bundle | Alpine CDN or bundle | `initInteractive()` from `fusion-js` |
| Tauri desktop | bundle source | bundle source (`fusion-desktop` preset) | bundle (`interactive-entry.ts`) |

Select a starting point with `FUSION_INTERACTIVE_PRESET` (`fusion-htmx`,
`fusion-alpine`, `fusion-hypermedia`, `fusion-spa`, `fusion-desktop`,
`fusion-none`) — see [DF-034](34-interactive-configuration.md).
