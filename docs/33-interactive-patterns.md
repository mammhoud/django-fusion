# Interactive Patterns — DF-033

> **Source:** `src/django_fusion/comp/tags/components/{htmx,interactive}.py`, `src/django_fusion/plugins/htmx/response.py`, `js/fusion-js/src/modules/interactive.ts`

Recipes combine the template tags, response helpers and bridge. Every helper
below is imported from `django_fusion.plugins.htmx`.

## Navigation (`hx-boost`)

Emit `{% htmx_assets %}` once in the layout. Mark the shell with
`hx-boost="true"`. Return `full` for boosted/history-restore requests and
`fragment` otherwise (`render_strategy(request)`).

## Forms

```django
<form hx-post="/items/" hx-target="#list" hx-swap="outerHTML">
  {% csrf_token %}
</form>
```

Include `{% htmx_csrf %}` (or rely on the configRequest CSRF injection) so
every non-GET request carries `X-CSRFToken`.

## Search

```django
<input name="q" hx-get="/search/" hx-trigger="input changed delay:300ms"
       hx-target="#results" hx-indicator="#spin">
```

## Tables and pagination

Use `action` attributes on a shared `#table` target; respond with `reswap`/
`retarget` when a row disappears, or `refresh()` to reload the page.

## Modals and confirmations

`hx-confirm` on destructive buttons; `{% action ... confirm="Delete?" %}` for
one-shot bundles. Focus lands on `[data-autofocus]` after settle.

## Infinite scroll

```django
<div hx-get="/items/?page=2" hx-trigger="revealed" hx-swap="afterend"></div>
```

Return `204` via `no_content(response)` when there are no more pages.

## Uploads

Use standard multipart forms with `hx-encoding="multipart/form-data"`; respond
with `trigger_client_event(response, "upload:done", {"id": id})`.

## Optimistic UI

Set Alpine state locally, issue the request, and revert on `fusion:error`.
`$store.fusion.errors` keeps the last 50 failures.

## SSE push

```python
from django_fusion.plugins.htmx import SSEMixin

class FeedView(SSEMixin, View):
    def get(self, request):
        return self.send_fragment("#feed", html="<div>new</div>", swap="beforeend")
```

`close()` emits a terminal `close` event and `reconnect(retry_ms)` asks the
client to retry.

## Related

- [DF-032 HTMX × Alpine interop](32-htmx-alpine-interop.md)
- [DF-034 Interactive configuration](34-interactive-configuration.md)
