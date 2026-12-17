# DF-031: Workspace Presets

> **Source:** `src/django_fusion/config/presets.py`

---

## Overview

Workspace presets are named, reusable configurations that match real project archetypes in the monorepo. They define the serving mode, default stacks, layout/page stacks, and adapter defaults for each project type. Projects opt in with a single setting and can override any key.

---

## Usage

```python
# settings.py
FUSION_ASSET_PRESET = "webpack-tailwind4"  # or any preset name

# Optional: override specific keys
FUSION_ASSET_STACKS = {
    "custom": {"kind": "static", "layer": "page", "assets": [...]},
}
FUSION_DEFAULT_STACKS = ["base", "tailwind4", "webpack", "custom"]
```

Presets are **data**, not code branches: a preset is merged into `FUSION_ASSET_STACKS`, `FUSION_LAYOUT_STACKS`, and `FUSION_PAGE_STACKS` with project settings winning.

---

## Preset Catalog (12 Presets)

| Preset | Serving Mode | Default Stacks | Target Projects |
|--------|--------------|----------------|-----------------|
| `fusion-default` | `django-template` | `["base"]` | Library demos, baseline |
| `webpack-bootstrap` | `django-template` | `["base", "bootstrap", "webpack"]` | CMS, theme/bol |
| `webpack-tailwind4` | `hybrid` | `["base", "tailwind4", "webpack"]` | platform, structa |
| `webpack-vue-tailwind4` | `hybrid` | `["base", "bootstrap", "tailwind4", "vue", "webpack"]` | ctc-research/assets |
| `astro-alpine-tailwind4` | `astro-static` | `["tailwind4", "astro"]` | platform/frontend, structa/frontend, ctc/frontend, CRM/frontend |
| `astro-react-tailwind4` | `astro-static` | `["tailwind4", "astro", "react"]` | POS/main, POS/solo, POS/cloud-server/frontend, CRM/frontend |
| `astro-ssr-tailwind4` | `astro-ssr` | `["tailwind4", "astro"]` | Notes/astro-frontend |
| `vite-react-pwa` | `vite-spa` | `["tailwind4", "vite", "pwa"]` | Notes/src |
| `vite-tailwind4` | `vite-spa` | `["tailwind4", "vite"]` | assets/pos-designs |
| `gulp-bootstrap` | `django-template` | `["bootstrap", "gulp"]` | assets/theme/bol |
| `tauri-desktop` | `tauri-desktop` | `["tailwind4", "vite", "desktop"]` | POS/main, Notes |
| `django-fusion-components` | `django-template` | `["base", "component"]` | All products (component layer) |

---

## Preset Definitions

### `fusion-default`

```python
{
    "serving_mode": "django-template",
    "default_stacks": ["base"],
    "layout_stacks": {"default": ["base"]},
    "page_stacks": {},
    "stacks": {
        "base": {"kind": "static", "layer": "framework", "assets": []},
    },
    "asset_layers": {},
    "env": None,
}
```

Baseline — no assets, no pipeline. Current library default behavior.

---

### `webpack-bootstrap`

```python
{
    "serving_mode": "django-template",
    "default_stacks": ["base", "bootstrap", "webpack"],
    "layout_stacks": {
        "default": ["base", "bootstrap", "webpack"],
        "admin": ["base", "bootstrap", "webpack", "admin"],
    },
    "stacks": {
        "base": {
            "kind": "static",
            "layer": "reset",
            "assets": [
                {"url": "https://fonts.googleapis.com", "type": "preconnect", "layer": "reset"},
                {"url": "https://fonts.gstatic.com", "type": "preconnect", "layer": "reset"},
            ],
        },
        "bootstrap": {
            "kind": "bootstrap",
            "entry": "styles/app.scss",
            "rtl": True,
            "layer": "framework",
            "variants": {
                "rtl": [{"url": "/static/css/app.rtl.css", "type": "css", "layer": "framework"}],
            },
        },
        "webpack": {
            "kind": "webpack",
            "stats_file": "assets/static/bundles/bundles.json",
            "entry": "app",
            "layer": "component",
        },
        "admin": {
            "kind": "static",
            "layer": "override",
            "assets": [{"url": "/static/css/admin.css", "type": "css", "layer": "override"}],
        },
    },
}
```

CMS and theme/bol — webpack + Bootstrap 5 with RTL variant.

---

### `webpack-tailwind4`

```python
{
    "serving_mode": "hybrid",
    "default_stacks": ["base", "tailwind4", "webpack"],
    "layout_stacks": {
        "default": ["base", "tailwind4", "webpack"],
        "landing": ["base", "tailwind4", "webpack", "landing"],
        "dashboard": ["base", "tailwind4", "webpack", "app"],
    },
    "page_stacks": {"pages/home.html": ["base", "tailwind4", "webpack", "landing"]},
    "stacks": {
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
            "content": ["templates/**/*.html", "components/**/*.html", "apps/**/templates/**/*.html"],
            "preflight": True,
            "layer": "framework",
            "optional": True,
        },
        "webpack": {
            "kind": "webpack",
            "stats_file": "assets/static/bundles/bundles.json",
            "entry": "landing",
            "layer": "component",
            "optional": True,
        },
        "landing": {
            "kind": "static",
            "layer": "page",
            "assets": [
                {"url": "/static/css/landing.css", "type": "css", "layer": "page"},
                {"url": "/static/js/landing.js", "type": "js", "layer": "page"},
            ],
        },
        "app": {
            "kind": "static",
            "layer": "page",
            "assets": [
                {"url": "/static/css/app.css", "type": "css", "layer": "page"},
                {"url": "/static/js/app.js", "type": "js", "layer": "page"},
            ],
        },
    },
}
```

Platform and structa — dual-source Tailwind (Vite for Astro, CLI for Django) + webpack.

---

### `webpack-vue-tailwind4`

```python
{
    "serving_mode": "hybrid",
    "default_stacks": ["base", "bootstrap", "tailwind4", "vue", "webpack"],
    "layout_stacks": {
        "default": ["base", "bootstrap", "tailwind4", "vue", "webpack"],
        "dashboard": ["base", "bootstrap", "tailwind4", "vue", "webpack", "dashboard"],
    },
    "stacks": {
        "base": { ... },
        "bootstrap": {"kind": "bootstrap", "entry": "styles/app.scss", "rtl": True, "layer": "framework"},
        "tailwind4": {
            "kind": "tailwind",
            "pipeline": "webpack",
            "entry": "styles/globals.css",
            "content": ["templates/**/*.html", "components/**/*.html", "apps/**/templates/**/*.html", "src/**/*.vue"],
            "preflight": False,
            "layer": "framework",
            "optional": True,
        },
        "vue": {"kind": "webpack", "stats_file": "assets/static/bundles/bundles.json", "entry": "vue", "layer": "component"},
        "webpack": {"kind": "webpack", "stats_file": "assets/static/bundles/bundles.json", "entry": "app", "layer": "component"},
        "dashboard": { ... },
    },
}
```

CTC Research assets — triple stack: Bootstrap + Vue 3 + Tailwind 4 + Webpack + Workbox.

---

### `astro-alpine-tailwind4`

```python
{
    "serving_mode": "astro-static",
    "default_stacks": ["tailwind4", "astro"],
    "layout_stacks": {
        "default": ["tailwind4", "astro"],
        "landing": ["tailwind4", "astro", "landing"],
    },
    "page_stacks": {"pages/home.html": ["tailwind4", "astro", "landing"]},
    "stacks": {
        "tailwind4": {
            "kind": "tailwind",
            "pipeline": "vite",
            "entry": "styles/globals.css",
            "content": ["../../backend/apps/**/templates/**/*.html", "../../assets/templates/**/*.html", "src/**/*.astro"],
            "preflight": True,
            "layer": "framework",
        },
        "astro": {"kind": "astro", "manifest": "dist/manifest.json", "layer": "page"},
        "landing": { ... },
    },
}
```

Platform/frontend, structa/frontend, CTC/frontend, CRM/frontend — Astro static + Alpine + Tailwind 4.

---

### `astro-react-tailwind4`

```python
{
    "serving_mode": "astro-static",
    "default_stacks": ["tailwind4", "astro", "react"],
    "layout_stacks": {
        "default": ["tailwind4", "astro", "react"],
        "pos": ["tailwind4", "astro", "react", "flyonui", "shadcn"],
    },
    "stacks": {
        "tailwind4": { ... },
        "astro": {"kind": "astro", "manifest": "dist/manifest.json", "layer": "page"},
        "react": {"kind": "vite", "manifest": "dist/.vite/manifest.json", "entry": "src/main.tsx", "layer": "component"},
        "flyonui": {"kind": "package", "package": "flyonui", "files": ["dist/flyonui.css"], "layer": "theme"},
        "shadcn": {"kind": "package", "package": "@radix-ui/react-icons", "files": [], "layer": "component"},
    },
}
```

POS/main, POS/solo, POS/cloud-server/frontend, CRM/frontend — Astro + React 18 + Tailwind 4 + shadcn/FlyonUI + RTL.

---

### `astro-ssr-tailwind4`

```python
{
    "serving_mode": "astro-ssr",
    "default_stacks": ["tailwind4", "astro"],
    "stacks": {
        "tailwind4": { ... },
        "astro": {"kind": "astro", "manifest": "dist/manifest.json", "layer": "page", "server_entry": "dist/server/entry.mjs"},
    },
}
```

Notes/astro-frontend — Astro SSR + Tailwind 4.

---

### `vite-react-pwa`

```python
{
    "serving_mode": "vite-spa",
    "default_stacks": ["tailwind4", "vite", "pwa"],
    "stacks": {
        "tailwind4": { ... },
        "vite": {"kind": "vite", "manifest": "dist/.vite/manifest.json", "entry": "src/main.tsx", "layer": "component"},
        "pwa": {
            "kind": "static",
            "layer": "override",
            "assets": [
                {"url": "/manifest.webmanifest", "type": "preload", "layer": "override"},
                {"url": "/icons/icon-192.png", "type": "preload", "layer": "override"},
                {"url": "/icons/icon-512.png", "type": "preload", "layer": "override"},
            ],
        },
    },
}
```

Notes/src — Vite 6 React 18 PWA + Tailwind 4 + HeroUI + shadcn.

---

### `vite-tailwind4`

```python
{
    "serving_mode": "vite-spa",
    "default_stacks": ["tailwind4", "vite"],
    "stacks": {
        "tailwind4": { ... },
        "vite": {"kind": "vite", "manifest": "dist/.vite/manifest.json", "entry": "src/main.ts", "layer": "component"},
    },
}
```

assets/pos-designs — Vite 6 + Tailwind 4 static demo.

---

### `gulp-bootstrap`

```python
{
    "serving_mode": "django-template",
    "default_stacks": ["bootstrap", "gulp"],
    "stacks": {
        "bootstrap": {"kind": "bootstrap", "entry": "scss/main.scss", "rtl": True, "layer": "framework"},
        "gulp": {"kind": "gulp", "manifest": "dist/manifest.json", "layer": "component"},
    },
}
```

assets/theme/bol — Legacy Gulp + Bootstrap 5.

---

### `tauri-desktop`

```python
{
    "serving_mode": "tauri-desktop",
    "default_stacks": ["tailwind4", "vite", "desktop"],
    "stacks": {
        "tailwind4": { ... },
        "vite": { ... },
        "desktop": {
            "kind": "static",
            "layer": "override",
            "assets": [{"url": "tauri://localhost/__FUSION_DESKTOP__", "type": "js", "layer": "override"}],
            "conditions": {"serving_mode": ["tauri-desktop"]},
        },
    },
}
```

POS/main, Notes — Tauri desktop (offline, no CDN). `desktop` stack only activates in `tauri-desktop` serving mode.

---

### `django-fusion-components`

```python
{
    "serving_mode": "django-template",
    "default_stacks": ["base", "component"],
    "stacks": {
        "base": {"kind": "static", "layer": "reset", "assets": []},
        "component": {"kind": "component", "layer": "component"},
    },
}
```

All products — co-located component assets layer.

---

## Per-Project Adoption Matrix

| Project | Preset | Settings Change | Build Change | Expected Result |
|---------|--------|-----------------|--------------|-----------------|
| `CMS` | `webpack-bootstrap` | add `FUSION_ASSET_PRESET`; keep `FUSION_ASSETS` (normalized) | add `bundles.json` manifest path | one manifest serves `{% render_bundle %}` and fusion tags; RTL variant |
| `platform` + `platforms/Clients/custom-platform` | `webpack-tailwind4` | `FUSION_ASSET_PRESET`; add `FUSION_PAGE_STACKS`/`FUSION_LAYOUT_STACKS` | keep Astro + webpack; add `assets_check` | Django tags and Astro `assets_api` return identical URLs; Tailwind compiled once, consumed twice |
| `platforms/Clients/ctc-research` | `webpack-vue-tailwind4` | preset + stacks for `frontend`/`dashboard` | webpack manifest + Astro manifest | Bootstrap+Vue chunks and Tailwind utilities ordered correctly |
| `CRM` | `astro-react-tailwind4` | preset + `FUSION_PAGE_STACKS` for `/` templates | Astro manifest path | Django templates + Astro islands share the manifest |
| `POS/main`, `solo`, `cloud-server/frontend` | `astro-react-tailwind4` + `tauri-desktop` | preset; `ALPINE_ENABLED` off (React) | Vite/Astro manifest; desktop build uses `desktop` delivery | same CSS/JS in web and Tauri; FlyonUI themes via `theme` layer |
| `Notes` (`src` + `astro-frontend`) | `vite-react-pwa` / `astro-ssr-tailwind4` | preset; PWA manifest in `inline`/`static` | Vite + Astro manifests | SPA assets + PWA icons; SSR pages load the same stacks |
| `assets/pos-designs` | `vite-tailwind4` | preset | Vite manifest | demo consumes resolver output |
| `assets/theme/bol` | `gulp-bootstrap` | preset | gulp manifest | legacy Bootstrap theme exposed as a stack |
| `libs/django-fusion` | `fusion-default` | none | optional `alpine`/`tailwind` entries | framework defaults stay no-op |

---

## Migration Recipes

### From Legacy `FUSION_ASSETS` to Preset

```python
# Before (legacy)
FUSION_ASSETS = {
    "top": {"css": ["/static/css/app.css"], "fonts": [...]},
    "bottom": {"js": ["/static/js/app.js"]},
}

# After (preset + minimal override)
FUSION_ASSET_PRESET = "webpack-tailwind4"
FUSION_ASSET_STACKS = {
    "custom": {"kind": "static", "layer": "page", "assets": [...]},
}
FUSION_DEFAULT_STACKS = ["base", "tailwind4", "webpack", "custom"]
```

### Adding a Custom Stack to a Preset

```python
FUSION_ASSET_PRESET = "astro-react-tailwind4"
FUSION_ASSET_STACKS = {
    "analytics": {"kind": "static", "layer": "page", "assets": [{"url": "/static/js/analytics.js", "type": "js"}]},
}
FUSION_DEFAULT_STACKS = ["tailwind4", "astro", "react", "analytics"]
```

### Overriding a Preset Stack

```python
FUSION_ASSET_PRESET = "webpack-tailwind4"
FUSION_ASSET_STACKS = {
    "tailwind4": {
        "kind": "tailwind",
        "pipeline": "cli",  # Override: use CLI instead of Vite
        "entry": "styles/custom-globals.css",
    },
}
```

---

## API: Listing Presets

```bash
# Via management command
python manage.py generate_asset_manifest_v2 --preset webpack-tailwind4 --check

# Via API
GET /apis/assets/presets/
# Returns: {"fusion-default": {...}, "webpack-tailwind4": {...}, ...}
```

---

## Creating Custom Presets

Projects can define their own presets in settings:

```python
# settings.py
FUSION_ASSET_PRESETS = {
    "my-preset": {
        "serving_mode": "django-template",
        "default_stacks": ["base", "custom"],
        "stacks": {
            "base": {"kind": "static", "layer": "reset", "assets": [...]},
            "custom": {"kind": "webpack", "layer": "component", "stats_file": "..."},
        },
    },
}

FUSION_ASSET_PRESET = "my-preset"
```

Custom presets merge with built-in presets (custom wins on name conflict).
