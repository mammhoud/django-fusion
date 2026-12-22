# Cookbook — DF-037

> **Source:** recipes collected from `django_fusion.guide` (`src/django_fusion/guide/recipes/`) and the operations catalog in the dx-and-guides recommendation.

## Overview

Each row is an executable recipe: the id, the title, and the capabilities. Run them with `python manage.py fusion_guide <id>` or inspect them via `fusion.guide`. There are **45 recipes**; every row below maps 1:1 to a registered recipe id (enforced by `tests/test_dx_facade.py::test_cookbook_ids_match_registry`).

| ID | Title | Capabilities |
|---|---|---|
| `htmx.a11y` | Accessibility announce | a11y\|alpine\|htmx |
| `htmx.action` | Custom action with attrs/args metadata | action\|htmx\|sse |
| `htmx.autosave` | Autosave draft with debounce | autosave\|forms\|alpine |
| `htmx.bulk` | Bulk action over a POST of ids | bulk\|htmx\|alpine |
| `htmx.command` | Command palette over a search endpoint | command\|search\|alpine |
| `htmx.confirm` | Confirm before destructive actions | confirm\|htmx |
| `htmx.dependent` | Dependent selects with filtered fragment | dependent\|forms\|alpine |
| `htmx.empty` | Server-rendered empty states | empty\|ui |
| `htmx.export` | Export as a download response | export\|htmx |
| `htmx.infinite` | Infinite scroll with a sentinel trigger | infinite\|htmx\|alpine |
| `htmx.inline` | Inline edit via PATCH fragment | inline\|htmx\|alpine |
| `htmx.loadmore` | Load more with busy state | load-more\|htmx |
| `htmx.modal` | Modal rendered into a target | modal\|htmx\|alpine |
| `htmx.optimistic` | Optimistic toggle with rollback | optimistic\|alpine\|htmx |
| `htmx.pagination` | Pagination via fragment responses | pagination\|htmx |
| `htmx.permissions` | Permission gating | permissions\|htmx |
| `htmx.ratelimit` | Rate-limit feedback | ratelimit\|htmx |
| `htmx.reorder` | Drag-to-reorder rows | drag\|reorder\|htmx\|alpine |
| `htmx.search` | Debounced search with a fragment response | search\|htmx\|alpine |
| `htmx.skeleton` | Skeleton loading state | skeleton\|htmx |
| `htmx.tablesort` | Table sort/filter via viewset params | table\|htmx\|alpine |
| `htmx.toasts` | Toasts via trigger_client_event | toasts\|sse\|alpine |
| `htmx.upload` | File upload with progress | upload\|htmx\|alpine |
| `htmx.wizard` | Multi-step wizard with push/replace URL | wizard\|htmx |
| `alpine.bulk` | Bulk selection state | bulk\|alpine |
| `alpine.empty` | Empty state rendering | empty\|alpine |
| `alpine.forms` | Form state via x-data | forms\|alpine |
| `alpine.modal` | Modal with Alpine state and focus | modal\|alpine |
| `alpine.ratelimit` | Countdown state | ratelimit\|alpine |
| `alpine.search` | Client-side search state | search\|alpine |
| `alpine.state` | Local Alpine state | alpine\|state |
| `alpine.tables` | Table row state via x-data | tables\|alpine |
| `alpine.toggle` | Alpine toggle that survives HTMX swaps | alpine\|htmx |
| `alpine.undo` | Undo state | undo\|alpine |
| `alpine.upload` | Upload preview state | upload\|alpine |
| `sse.close` | Close and reconnect SSE streams | sse |
| `sse.feed` | SSE push of HTML fragments | sse\|htmx |
| `sse.live` | Live counter updates over SSE | sse\|htmx |
| `sse.store` | Alpine store updates over SSE | sse\|alpine |
| `sse.stream` | SSE fragment stream with approach hint | sse\|htmx |
| `interactive.assets` | Combined interactive runtime config | interactive\|htmx\|alpine |
| `interactive.vals` | hx-vals sync from Alpine state | interactive\|htmx\|alpine |
| `dx.doctor` | Diagnostics with fusion.doctor() | dx\|doctor\|diagnostics |
| `dx.facade` | The fusion facade | dx\|facade |
| `comp.usage` | Component registry usage | comp\|components |

## Remarks & Notes

The full recipe bodies (server, client, template, URL, checks, pitfalls) live in the registry; the CLI renders them:

```bash
python manage.py fusion_guide --list search
python manage.py fusion_guide htmx.search
python manage.py fusion_guide --check
```

## Tips

- Add a recipe module under `src/django_fusion/guide/recipes/`; it is collected automatically.
- `python manage.py fusion_guide --check` runs every recipe check in CI.
- Keep this table in sync with the registry: the consistency test fails if a row has no recipe or a recipe has no row.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| `python manage.py fusion_guide --check` fails | a recipe check string evaluates false | fix the check string in the recipe module |
| Recipe not listed | module not importable | keep recipe modules importable from `django_fusion.guide.recipes` |
| Consistency test fails | cookbook table and registry drifted | regenerate the table from `collect_recipes()` |

## Related

- [DF-035 Object API](35-object-api.md)
- [DF-036 Cheatsheet](36-cheatsheet.md)
