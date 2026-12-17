# DF-029: Tailwind Stack

> **Source:** `src/django_fusion/config/asset_pipelines.py` (TailwindPipeline), `src/django_fusion/assets/tailwind.css`

---

## Overview

The `tailwind` stack kind uses the `TailwindPipeline` adapter to compile Tailwind CSS from a CSS-first entry point (v4) or a `tailwind.config.js` (v3). It supports four build modes and integrates with the asset stack layer ordering system.

---

## Tailwind v4 (CSS-First) — Recommended

### Configuration

```python
FUSION_ASSET_STACKS = {
    "tailwind4": {
        "kind": "tailwind",
        "pipeline": "vite",           # "vite" | "cli" | "postcss" | "webpack"
        "entry": "styles/globals.css",
        "content": [
            "templates/**/*.html",
            "components/**/*.html",
            "apps/**/templates/**/*.html",
        ],
        "preflight": True,
        "layer": "framework",
        "optional": True,
    },
}
```

### Pipeline Modes

| Mode | Tool | Description |
|------|------|-------------|
| `vite` | `@tailwindcss/vite` | Vite plugin — fastest, HMR, recommended for Astro/Vite apps |
| `cli` | `@tailwindcss/cli` | Standalone CLI — compiles to file, used by Django road (platform/structa) |
| `postcss` | `@tailwindcss/postcss` | PostCSS plugin — for webpack/postcss pipelines |
| `webpack` | `postcss-loader` + config | Legacy webpack integration |

### CSS Entry (`styles/globals.css`)

```css
@import "tailwindcss";

@source "../../../backend/apps/**/templates/";
@source "../../../assets/templates/";
@source "../../components/**/*.html";

@theme {
    --color-primary: #00a1b3;
    --font-sans: "Public Sans", sans-serif;
}

@layer base {
    /* Custom base styles */
}

@layer components {
    /* Custom component styles */
}

@layer utilities {
    /* Custom utilities */
}
```

**Key points:**
- `@import "tailwindcss";` — imports Tailwind v4 CSS-first
- `@source "...";` — content scanning paths (replaces `content` in v3 config)
- `@theme { }` — design tokens (colors, fonts, spacing)
- `@layer base/components/utilities` — layer ordering for cascade control

### Dual-Source Compilation (platform/structa)

The platform and structa projects compile the **same** `globals.css` twice:

1. **Astro road** — `@tailwindcss/vite` in `frontend/astro.config.mjs`
2. **Django road** — `@tailwindcss/cli` via Makefile → `assets/static/css/fusion.css`

Both use identical `@source` globs pointing to backend templates. This ensures Django-rendered HTML and Astro-rendered HTML have identical Tailwind utilities.

---

## Tailwind v3 (Config-Based)

### Configuration

```python
FUSION_ASSET_STACKS = {
    "tailwind3": {
        "kind": "tailwind",
        "pipeline": "webpack",        # or "vite", "cli", "postcss"
        "entry": "styles/app.css",    # @tailwind base; @tailwind components; @tailwind utilities;
        "content": [
            "./templates/**/*.html",
            "./components/**/*.html",
        ],
        "preflight": True,
        "layer": "framework",
        "optional": True,
    },
}
```

### CSS Entry (`styles/app.css`)

```css
@tailwind base;
@tailwind components;
@tailwind utilities;

/* Custom styles after */
```

### Config (`tailwind.config.js`)

```js
/** @type {import('tailwindcss').Config} */
module.exports = {
    content: [
        "./templates/**/*.html",
        "./components/**/*.html",
    ],
    theme: {
        extend: {
            colors: { primary: "#00a1b3" },
            fontFamily: { sans: ["Public Sans", "sans-serif"] },
        },
    },
    plugins: [],
};
```

**Note:** v3 stacks read `tailwind.config.js` content globs for validation only; compilation uses the CSS entry. The `content` setting in `FUSION_ASSET_STACKS` is used by `assets_check` to validate globs match files.

---

## Content Scanning Validation

`assets_check` validates that every Tailwind content glob matches at least one file:

```bash
python manage.py assets_check
# Warning: [tailwind4] Tailwind content glob matches no files: templates/**/*.html
```

Default globs (when `content` not specified):
- `COMPONENTS_DIR_NAMES` (e.g., `components/`, `apps/*/components/`)
- Project `TEMPLATES` dirs
- Explicit `@source` paths from CSS entry

---

## Preflight Conflict Resolution

Tailwind's preflight (reset/normalize) can conflict with existing SCSS/Bootstrap resets.

### Options

| Approach | Description |
|----------|-------------|
| `preflight: True` (default) | Include preflight. Use when Tailwind is the **only** CSS framework. |
| `preflight: False` | Skip preflight. Use when Bootstrap/SCSS provides reset (e.g., `webpack-bootstrap` preset). |
| `@layer base { @import "tailwindcss/preflight"; }` | Manual control in CSS entry. |

### Layer Ordering

```
reset (0) → tokens (10) → framework (20: Tailwind preflight/utilities) → theme (30) → ...
```

With `preflight: True`, Tailwind sits at `framework` layer (20). Bootstrap at same layer can cause cascade conflicts. Use `assets_check` warning:

```
Warning: Both 'bootstrap' and 'tailwind4' stacks active at framework layer with preflight=True
```

### `@layer` Interaction

Tailwind v4 uses `@layer base/components/utilities` internally. Custom CSS should use same layers:

```css
@layer base {
    /* Runs with Tailwind preflight */
}

@layer components {
    /* Runs with Tailwind components */
}

@layer utilities {
    /* Runs after Tailwind utilities - highest specificity */
}
```

---

## Makefile Targets

```makefile
# Compile Tailwind via CLI (Django road)
css:
	@npx @tailwindcss/cli -i styles/globals.css -o static/css/fusion.css --minify

# Watch mode for development
css-watch:
	@npx @tailwindcss/cli -i styles/globals.css -o static/css/fusion.css --watch

# Compile via Vite (Astro road - in frontend package.json)
# "build": "astro build"
# "dev": "astro dev"
```

---

## RTL Support

```python
"tailwind4": {
    "kind": "tailwind",
    "pipeline": "vite",
    "entry": "styles/globals.css",
    "rtl": True,           # Enables RTL variant
    "layer": "framework",
}
```

When `rtl: True`, the pipeline generates an RTL variant using `@tailwindcss/vite`'s RTL support or `rtlcss` post-processor. The variant is available as `variants["rtl"]` and auto-selected when `context.direction == "rtl"`.

---

## Troubleshooting

### No CSS Output / Empty Manifest

| Cause | Fix |
|-------|-----|
| `content` globs match no files | Add explicit `@source` paths in CSS entry; run `assets_check` |
| Missing `tailwindcss` package | `npm install -D tailwindcss @tailwindcss/vite` (or cli/postcss) |
| Entry file not found | Verify `entry` path relative to project root |
| `@import "tailwindcss"` fails | Ensure Tailwind v4 is installed (`tailwindcss` package, not `tailwindcss@3`) |

### Duplicate Styles / Wrong Order

| Cause | Fix |
|-------|-----|
| Both Bootstrap and Tailwind preflight active | Set `preflight: False` on one; use `assets_check` to detect |
| Custom CSS loads before Tailwind | Ensure custom CSS uses `@layer components` or higher |
| `!important` abuse | Use `@layer utilities` for overrides instead |

### Dev vs Prod Parity

| Environment | Behavior |
|-------------|----------|
| `dev` | Source paths, HMR entry, no manifest required |
| `preview` | Built but unhashed; same URLs as prod |
| `prod` | Hashed manifest, immutable caching, SRI/CSP |

Use `assets_check --check-skew --frontend-build ./frontend/dist` to validate dev/prod entry names match.

---

## Integration with Asset Stacks

### As Framework Layer

```python
FUSION_ASSET_STACKS = {
    "base": {"kind": "static", "layer": "reset", "assets": [...]},
    "tailwind4": {"kind": "tailwind", "layer": "framework", ...},
    "webpack": {"kind": "webpack", "layer": "component", ...},
}
FUSION_DEFAULT_STACKS = ["base", "tailwind4", "webpack"]
```

### With Variants

```python
"tailwind4": {
    "kind": "tailwind",
    "pipeline": "vite",
    "entry": "styles/globals.css",
    "variants": {
        "dark": [{"url": "/static/css/dark.css", "type": "css", "layer": "theme"}],
    },
    "layer": "framework",
}
```

Dark variant auto-selected when `context.variant == "dark"` or `context.dark_mode == True`.

---

## Presets Using Tailwind

| Preset | Pipeline | Use Case |
|--------|----------|----------|
| `webpack-tailwind4` | vite + webpack | platform, structa (dual-source) |
| `astro-alpine-tailwind4` | vite | platform/frontend, CRM/frontend |
| `astro-react-tailwind4` | vite | POS, CRM |
| `astro-ssr-tailwind4` | vite | Notes/astro-frontend |
| `vite-react-pwa` | vite | Notes/src |
| `vite-tailwind4` | vite | assets/pos-designs |
| `tauri-desktop` | vite | POS/main, Notes (desktop) |
