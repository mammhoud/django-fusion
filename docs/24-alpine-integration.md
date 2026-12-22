# Alpine Integration — DF-024

> **Source:** `src/django_fusion/config/alpine.py`, `src/django_fusion/plugins/alpine/`, `src/django_fusion/comp/tags/components/alpine.py`, `js/fusion-js/src/modules/alpine.ts`

## Why Alpine alongside HTMX

HTMX moves HTML over the wire; Alpine owns local UI state that never needs a
server round-trip (menus, tabs, toggles). Use HTMX for server truth and Alpine
for the transient bits around it. Both runtimes are opt-in.

## Settings

See `django_fusion.config.alpine.AlpineSettings`:

```python
ALPINE_ENABLED = True
ALPINE_SOURCE = "cdn"        # "cdn" | "bundle" | "none"
ALPINE_VERSION = "3"
ALPINE_CSP = False           # True loads the @alpinejs/csp build
ALPINE_DEFER = True
ALPINE_INTEGRITY = "sha384-..."
ALPINE_CROSSORIGIN = "anonymous"
ALPINE_BUNDLE_ENTRY = "alpine"
ALPINE_BUNDLE_URL = ""
ALPINE_BUNDLE_CSP_URL = ""
ALPINE_PLUGINS = []
ALPINE_STORES = {}
```

`ALPINE_SOURCE="cdn"` requires a CDN URL and warns when `ALPINE_INTEGRITY` is
empty in production. `ALPINE_SOURCE="none"` emits nothing.

## Template tags

```django
{% load components %}
{% fusion_alpine_assets %}
<div {% x_data open=False %} {% x_show "open" %}>
  <button {% x_on "click" "open = !open" %}>Toggle</button>
</div>
{% fusion_alpine_config %}
```

- `{% fusion_alpine_assets %}` (alias `alpine_assets`) is idempotent per render.
  Supports `source="cdn|bundle|none"` and `url="..."` overrides.
- `{% fusion_alpine_config %}` emits `window.__FUSION_ALPINE__` with plugins,
  stores, CSP flag, and source.
- Attribute tags: `x_data`, `x_show`, `x_on`, `x_model`, `x_bind`, `x_cloak`,
  `x_transition`, `x_ref`, `x_init`. Each accepts optional `attrs`, `args`,
  and `action` and emits `data-fusion-*` metadata for the interactive bridge.

Attribute names follow the grammar from [DF-004](04-component-tag.md):
`x_on__click.prevent` → `x-on:click.prevent`.

## CDN vs bundle

- **CDN:** zero build. The tag emits `<script src="..." defer ...>` with SRI
  and crossorigin.
- **Bundle:** add the optional webpack entry `alpine` (only registered when
  `alpinejs` resolves in `node_modules`) or point `ALPINE_BUNDLE_URL` at your
  build. A missing bundle entry warns and emits nothing — the base install never
  depends on `alpinejs`.
- **CSP:** without `ALPINE_CSP = True`, Alpine needs `unsafe-eval`. With it,
  expressions must use the CSP build subset.

## HTMX coexistence

The bridge lives in [DF-032](32-htmx-alpine-interop.md). It re-initialises
Alpine trees after HTMX swaps and destroys them before cleanup, so dropdowns
and local state keep working inside fragments. `SSEMixin.send_alpine_store_event`
pushes store updates over SSE.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| No script tag | `ALPINE_ENABLED=False` or `source="none"` | enable and set a source |
| CSP violation `unsafe-eval` | CDN default build under strict CSP | set `ALPINE_CSP=True` |
| State lost after swap | Alpine tree not re-initialised | include `{% interactive_assets %}` / bridge |
| Bundle warning, empty output | `alpine` webpack entry not built | build it or use `ALPINE_BUNDLE_URL` |

## Related

- [DF-032 HTMX × Alpine interop](32-htmx-alpine-interop.md)
- [DF-016 Assets](16-assets.md)
- [DF-017 Integration modes](17-integration-modes.md)
