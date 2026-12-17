"""Workspace Presets for django-fusion Asset Stacks.

This module provides 12 workspace presets that match real project configurations.
Projects opt in with ``FUSION_ASSET_PRESET = "<name>"`` and can override any key.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any


# ── Preset Catalog ────────────────────────────────────────────────────────

PRESET_CATALOG: dict[str, dict[str, Any]] = {
    # ──────────────────────────────────────────────────────────────────────
    # 0. Library default (no-op baseline)
    # ──────────────────────────────────────────────────────────────────────
    "fusion-default": {
        "serving_mode": "django-template",
        "default_stacks": ["base"],
        "layout_stacks": {"default": ["base"]},
        "page_stacks": {},
        "stacks": {
            "base": {
                "kind": "static",
                "layer": "framework",
                "assets": [],
            },
        },
        "asset_layers": {},
        "env": None,
    },

    # ──────────────────────────────────────────────────────────────────────
    # 1. CMS / theme/bol — webpack + Bootstrap 5 + RTL
    # ──────────────────────────────────────────────────────────────────────
    "webpack-bootstrap": {
        "serving_mode": "django-template",
        "default_stacks": ["base", "bootstrap", "webpack"],
        "layout_stacks": {
            "default": ["base", "bootstrap", "webpack"],
            "admin": ["base", "bootstrap", "webpack", "admin"],
        },
        "page_stacks": {},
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
                "assets": [
                    {"url": "/static/css/admin.css", "type": "css", "layer": "override"},
                ],
            },
        },
        "asset_layers": {},
        "env": None,
    },

    # ──────────────────────────────────────────────────────────────────────
    # 2. platform + structa — webpack + Tailwind v4 (dual-source globals.css)
    # ──────────────────────────────────────────────────────────────────────
    "webpack-tailwind4": {
        "serving_mode": "hybrid",
        "default_stacks": ["base", "tailwind4", "webpack"],
        "layout_stacks": {
            "default": ["base", "tailwind4", "webpack"],
            "landing": ["base", "tailwind4", "webpack", "landing"],
            "dashboard": ["base", "tailwind4", "webpack", "app"],
        },
        "page_stacks": {
            "pages/home.html": ["base", "tailwind4", "webpack", "landing"],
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
            "tailwind4": {
                "kind": "tailwind",
                "pipeline": "vite",  # "vite" | "cli" | "postcss" | "webpack"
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
        "asset_layers": {},
        "env": None,
    },

    # ──────────────────────────────────────────────────────────────────────
    # 3. ctc-research/assets — webpack + Vue 3 + Bootstrap + Tailwind 4 + Workbox
    # ──────────────────────────────────────────────────────────────────────
    "webpack-vue-tailwind4": {
        "serving_mode": "hybrid",
        "default_stacks": ["base", "bootstrap", "tailwind4", "vue", "webpack"],
        "layout_stacks": {
            "default": ["base", "bootstrap", "tailwind4", "vue", "webpack"],
            "dashboard": ["base", "bootstrap", "tailwind4", "vue", "webpack", "dashboard"],
        },
        "page_stacks": {},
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
            },
            "tailwind4": {
                "kind": "tailwind",
                "pipeline": "webpack",
                "entry": "styles/globals.css",
                "content": [
                    "templates/**/*.html",
                    "components/**/*.html",
                    "apps/**/templates/**/*.html",
                    "src/**/*.vue",
                ],
                "preflight": False,  # Bootstrap provides reset
                "layer": "framework",
                "optional": True,
            },
            "vue": {
                "kind": "webpack",
                "stats_file": "assets/static/bundles/bundles.json",
                "entry": "vue",
                "layer": "component",
            },
            "webpack": {
                "kind": "webpack",
                "stats_file": "assets/static/bundles/bundles.json",
                "entry": "app",
                "layer": "component",
            },
            "dashboard": {
                "kind": "static",
                "layer": "page",
                "assets": [
                    {"url": "/static/css/dashboard.css", "type": "css", "layer": "page"},
                    {"url": "/static/js/dashboard.js", "type": "js", "layer": "page"},
                ],
            },
        },
        "asset_layers": {},
        "env": None,
    },

    # ──────────────────────────────────────────────────────────────────────
    # 4. platform/frontend, structa/frontend, ctc/frontend, CRM/frontend — Astro + Alpine + Tailwind 4
    # ──────────────────────────────────────────────────────────────────────
    "astro-alpine-tailwind4": {
        "serving_mode": "astro-static",
        "default_stacks": ["tailwind4", "astro"],
        "layout_stacks": {
            "default": ["tailwind4", "astro"],
            "landing": ["tailwind4", "astro", "landing"],
        },
        "page_stacks": {
            "pages/home.html": ["tailwind4", "astro", "landing"],
        },
        "stacks": {
            "tailwind4": {
                "kind": "tailwind",
                "pipeline": "vite",
                "entry": "styles/globals.css",
                "content": [
                    "../../backend/apps/**/templates/**/*.html",
                    "../../assets/templates/**/*.html",
                    "src/**/*.astro",
                ],
                "preflight": True,
                "layer": "framework",
            },
            "astro": {
                "kind": "astro",
                "manifest": "dist/manifest.json",
                "layer": "page",
            },
            "landing": {
                "kind": "static",
                "layer": "page",
                "assets": [
                    {"url": "/_astro/landing.css", "type": "css", "layer": "page"},
                    {"url": "/_astro/landing.js", "type": "js", "layer": "page"},
                ],
            },
        },
        "asset_layers": {},
        "env": None,
    },

    # ──────────────────────────────────────────────────────────────────────
    # 5. POS/main, POS/solo, POS/cloud-server/frontend, CRM/frontend — Astro + React 18 + Tailwind 4 + shadcn/FlyonUI + RTL
    # ──────────────────────────────────────────────────────────────────────
    "astro-react-tailwind4": {
        "serving_mode": "astro-static",
        "default_stacks": ["tailwind4", "astro", "react"],
        "layout_stacks": {
            "default": ["tailwind4", "astro", "react"],
            "pos": ["tailwind4", "astro", "react", "flyonui", "shadcn"],
        },
        "page_stacks": {},
        "stacks": {
            "tailwind4": {
                "kind": "tailwind",
                "pipeline": "vite",
                "entry": "styles/globals.css",
                "content": [
                    "src/**/*.{astro,tsx,ts,jsx,js}",
                    "../../shared/**/*.{astro,tsx,ts,jsx,js}",
                ],
                "preflight": True,
                "layer": "framework",
            },
            "astro": {
                "kind": "astro",
                "manifest": "dist/manifest.json",
                "layer": "page",
            },
            "react": {
                "kind": "vite",
                "manifest": "dist/.vite/manifest.json",
                "entry": "src/main.tsx",
                "layer": "component",
            },
            "flyonui": {
                "kind": "package",
                "package": "flyonui",
                "files": ["dist/flyonui.css"],
                "layer": "theme",
            },
            "shadcn": {
                "kind": "package",
                "package": "@radix-ui/react-icons",
                "files": [],
                "layer": "component",
            },
        },
        "asset_layers": {},
        "env": None,
    },

    # ──────────────────────────────────────────────────────────────────────
    # 6. Notes/astro-frontend — Astro SSR + Tailwind 4
    # ──────────────────────────────────────────────────────────────────────
    "astro-ssr-tailwind4": {
        "serving_mode": "astro-ssr",
        "default_stacks": ["tailwind4", "astro"],
        "layout_stacks": {
            "default": ["tailwind4", "astro"],
        },
        "page_stacks": {},
        "stacks": {
            "tailwind4": {
                "kind": "tailwind",
                "pipeline": "vite",
                "entry": "styles/globals.css",
                "content": [
                    "src/**/*.astro",
                    "src/**/*.{ts,tsx,js,jsx}",
                ],
                "preflight": True,
                "layer": "framework",
            },
            "astro": {
                "kind": "astro",
                "manifest": "dist/manifest.json",
                "layer": "page",
                "server_entry": "dist/server/entry.mjs",
            },
        },
        "asset_layers": {},
        "env": None,
    },

    # ──────────────────────────────────────────────────────────────────────
    # 7. Notes/src — Vite 6 React 18 PWA + Tailwind 4 + HeroUI + shadcn
    # ──────────────────────────────────────────────────────────────────────
    "vite-react-pwa": {
        "serving_mode": "vite-spa",
        "default_stacks": ["tailwind4", "vite", "pwa"],
        "layout_stacks": {
            "default": ["tailwind4", "vite", "pwa"],
        },
        "page_stacks": {},
        "stacks": {
            "tailwind4": {
                "kind": "tailwind",
                "pipeline": "vite",
                "entry": "src/styles/globals.css",
                "content": [
                    "src/**/*.{tsx,ts,jsx,js}",
                    "index.html",
                ],
                "preflight": True,
                "layer": "framework",
            },
            "vite": {
                "kind": "vite",
                "manifest": "dist/.vite/manifest.json",
                "entry": "src/main.tsx",
                "layer": "component",
            },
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
        "asset_layers": {},
        "env": None,
    },

    # ──────────────────────────────────────────────────────────────────────
    # 8. assets/pos-designs — Vite 6 + Tailwind 4 static demo
    # ──────────────────────────────────────────────────────────────────────
    "vite-tailwind4": {
        "serving_mode": "vite-spa",
        "default_stacks": ["tailwind4", "vite"],
        "layout_stacks": {"default": ["tailwind4", "vite"]},
        "page_stacks": {},
        "stacks": {
            "tailwind4": {
                "kind": "tailwind",
                "pipeline": "vite",
                "entry": "index.css",
                "content": ["index.html", "src/**/*.{vue,js,ts,jsx,tsx}"],
                "preflight": True,
                "layer": "framework",
            },
            "vite": {
                "kind": "vite",
                "manifest": "dist/.vite/manifest.json",
                "entry": "src/main.ts",
                "layer": "component",
            },
        },
        "asset_layers": {},
        "env": None,
    },

    # ──────────────────────────────────────────────────────────────────────
    # 9. assets/theme/bol — Gulp + Bootstrap 5 (legacy)
    # ──────────────────────────────────────────────────────────────────────
    "gulp-bootstrap": {
        "serving_mode": "django-template",
        "default_stacks": ["bootstrap", "gulp"],
        "layout_stacks": {"default": ["bootstrap", "gulp"]},
        "page_stacks": {},
        "stacks": {
            "bootstrap": {
                "kind": "bootstrap",
                "entry": "scss/main.scss",
                "rtl": True,
                "layer": "framework",
            },
            "gulp": {
                "kind": "gulp",
                "manifest": "dist/manifest.json",
                "layer": "component",
            },
        },
        "asset_layers": {},
        "env": None,
    },

    # ──────────────────────────────────────────────────────────────────────
    # 10. POS/main, Notes — Tauri desktop (offline, no CDN)
    # ──────────────────────────────────────────────────────────────────────
    "tauri-desktop": {
        "serving_mode": "tauri-desktop",
        "default_stacks": ["tailwind4", "vite", "desktop"],
        "layout_stacks": {"default": ["tailwind4", "vite", "desktop"]},
        "page_stacks": {},
        "stacks": {
            "tailwind4": {
                "kind": "tailwind",
                "pipeline": "vite",
                "entry": "styles/globals.css",
                "content": ["src/**/*.{tsx,ts,jsx,js,astro}"],
                "preflight": True,
                "layer": "framework",
            },
            "vite": {
                "kind": "vite",
                "manifest": "dist/.vite/manifest.json",
                "entry": "src/main.tsx",
                "layer": "component",
            },
            "desktop": {
                "kind": "static",
                "layer": "override",
                "assets": [
                    {"url": "tauri://localhost/__FUSION_DESKTOP__", "type": "js", "layer": "override"},
                ],
                "conditions": {
                    "serving_mode": ["tauri-desktop"],
                },
            },
        },
        "asset_layers": {},
        "env": None,
    },

    # ──────────────────────────────────────────────────────────────────────
    # 11. All products — django-fusion components layer
    # ──────────────────────────────────────────────────────────────────────
    "django-fusion-components": {
        "serving_mode": "django-template",
        "default_stacks": ["base", "component"],
        "layout_stacks": {"default": ["base", "component"]},
        "page_stacks": {},
        "stacks": {
            "base": {
                "kind": "static",
                "layer": "reset",
                "assets": [],
            },
            "component": {
                "kind": "component",
                "layer": "component",
            },
        },
        "asset_layers": {},
        "env": None,
    },
}


# ── Helper Functions ──────────────────────────────────────────────────────


def get_preset(name: str) -> dict[str, Any] | None:
    """Get a preset by name (returns a deep copy to prevent mutation)."""
    if name in PRESET_CATALOG:
        return deepcopy(PRESET_CATALOG[name])
    return None


def list_presets() -> list[str]:
    """List all available preset names."""
    return sorted(PRESET_CATALOG.keys())


def apply_preset(settings_dict: dict[str, Any], preset_name: str) -> dict[str, Any]:
    """Apply a preset to a settings dictionary.

    Project settings win over preset defaults (deep merge with project values taking precedence).

    Args:
        settings_dict: The project's settings dict (will be modified in place)
        preset_name: Name of the preset to apply

    Returns:
        The modified settings_dict
    """
    preset = get_preset(preset_name)
    if not preset:
        raise ValueError(
            f"Unknown preset: {preset_name}. Available: {', '.join(list_presets())}"
        )

    # Deep merge: preset provides defaults, project settings override
    for key, value in preset.items():
        if key not in settings_dict:
            settings_dict[key] = deepcopy(value)
        elif isinstance(value, dict) and isinstance(settings_dict[key], dict):
            # Recursively merge dicts
            _deep_merge(settings_dict[key], value)

    return settings_dict


def _deep_merge(target: dict[str, Any], source: dict[str, Any]) -> None:
    """Deep merge source into target (source values are defaults, target wins)."""
    for key, value in source.items():
        if key not in target:
            target[key] = deepcopy(value)
        elif isinstance(value, dict) and isinstance(target[key], dict):
            _deep_merge(target[key], value)
        # else: target already has a value, keep it (project overrides preset)