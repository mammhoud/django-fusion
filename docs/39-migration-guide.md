# Migration Guide — DF-039

> **Covers:** render-first → approach, `FUSION_ASSETS` → stacks, new alpine/htmx config, attribute grammar changes, deprecations.

## Overview

Single page mapping the four recommendations to concrete actions.

## Render-first → approach

- `FUSION_RENDER_FIRST` → `FUSION_APPROACH` (`render`, `data`, `mixed`).
- `resolve_render_mode()` still works; it is a shim over the approach chain.

## `FUSION_ASSETS` → stacks

- `FUSION_ASSETS` / `FUSION_PIPELINE` / `FUSION_COMPONENTS` keep working.
- Prefer `FUSION_ASSET_STACKS`, `FUSION_DEFAULT_STACKS`, and `FUSION_ASSET_PRESET`.

## Alpine / HTMX configuration

- `ALPINE_ENABLED` / `ALPINE_SOURCE` → `FUSION_INTERACTIVE` with preset `fusion-alpine` or `fusion-hypermedia`.
- `FUSION_HTMX` / `FUSION_ALPINE` are shorthands that merge into `FUSION_INTERACTIVE`.

## Attribute grammar changes

- `hx_get` → `hx-get`, `x_on__click` → `x-on:click`, `at_click` → `@click`.
- `title__json` / `title__raw` control value encoding.
- `False` / `None` omit the attribute.

## Deprecation table

| Old | New |
|---|---|
| `FUSION_RENDER_FIRST` | `FUSION_APPROACH` |
| `FUSION_ASSETS` | `FUSION_ASSET_STACKS` |
| exact `HX-Request == "true"` | `is_htmx_request(request)` (case-insensitive) |
| hand-written `hx-*` | `{% hx_* %}` tags or `fusion.htmx.*` builders |

## Remarks & Notes

Additive: every deprecated path still imports.

## Tips

- Run `python manage.py fusion_doctor` after upgrading.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Old setting silently ignored | rename not applied | set both during transition |

## Related

- [DF-034 Interactive configuration](34-interactive-configuration.md)
- [DF-032 HTMX × Alpine interop](32-htmx-alpine-interop.md)
