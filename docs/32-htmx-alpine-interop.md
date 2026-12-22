# HTMX × Alpine Interop — DF-032

> **Source:** `src/django_fusion/config/interactive.py`, `src/django_fusion/plugins/htmx/`, `src/django_fusion/comp/tags/components/{htmx,interactive,alpine}.py`, `js/fusion-js/src/modules/{htmx,alpine,interactive}.ts`

## Ownership rule

HTMX owns server-driven DOM replacement; Alpine owns local component state.
The bridge connects them: HTMX swaps → Alpine re-initialises new nodes and
destroys removed ones; Alpine state can feed HTMX request values.

## Lifecycle

`initInteractive()` (and the bundled `interactive-entry.ts`) resolves
`window.__FUSION_INTERACTIVE__` and wires:

| HTMX event | Bridge action |
|---|---|
| `htmx:load` | `initTree` on new nodes |
| `htmx:beforeCleanupElement` | `destroyTree` (skips `hx-preserve`) |
| `htmx:afterSwap` / `htmx:oobAfterSwap` | `initTree` on swapped/OOB roots |
| `htmx:afterSettle` | focus management for `data-autofocus` |
| `htmx:historyRestore` | re-init document body |
| `htmx:beforeRequest` / `afterRequest` | busy indicator |
| `htmx:configRequest` | CSRF header injection + `hx-vals` sync |
| `htmx:responseError` / `sendError` | error store + `fusion:error` event |

## Stores and magics

Stores registered: `$store.fusion` (`busy`, `errors`, `notify`, `confirm`,
`request`, `swap`) and `$store.htmx`. Magics: `$htmx`, `$request`, `$notify`,
`$confirm`, `$busy`, `$fragment`.

## `hx-vals` sync

Wrap a region with `data-fusion-vals="field1,field2"`; on `configRequest` the
bridge reads Alpine data for each named field and merges it into HTMX
parameters. Server-side use `attrs` / `args` metadata on an `{% action %}` tag
(or the `hx_*` tags) to declare the same names.

## Morph, OOB and SSE

- Morph: `bridge.morph` accepts `idiomorph`, `alpine`, or `none`. With
  Idiomorph, Alpine trees are preserved by morph id.
- Out-of-band: `hx-swap-oob` elements trigger `htmx:oobAfterSwap` and are
  initialised too.
- SSE: responses carry `X-Fusion-Approach` negotiation (see DF-018/approach);
  `SSEMixin.send_fragment(..., swap=..., oob=...)`, `send_alpine_store_event`,
  `close()`, and `reconnect()` shape events for the client.

## Template surface

```django
{% load components %}
{% interactive_assets %}
<button {% action "post" "/cart/add/" target="#cart" swap="outerHTML"
    indicator="#spin" confirm="Add?" action="cart:add" args=item attrs=extra %}>
  Add
</button>
```

`{% action %}` composes the HTMX bundle plus `data-fusion-action`,
`data-fusion-attrs`, `data-fusion-args`, and `data-fusion-sse-target` so the
bridge and HTMX extension can dispatch custom actions without ad-hoc scripts.

## Related

- [DF-033 Interactive patterns](33-interactive-patterns.md)
- [DF-034 Interactive configuration](34-interactive-configuration.md)
- [DF-024 Alpine integration](24-alpine-integration.md)
