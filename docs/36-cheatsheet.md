# Cheatsheet — DF-036

> **Source:** `src/django_fusion/comp/tags/components/{htmx,interactive,alpine}.py`, `src/django_fusion/config/params.py`, `src/django_fusion/plugins/htmx/response.py`

## One-screen-per-topic reference

### HTMX attributes

| Attribute | Written | Meaning |
|---|---|---|
| Method | `hx-post="/cart/add/"` | HTTP method + URL |
| Target | `hx-target="#cart"` | Swap target selector |
| Swap | `hx-swap="outerHTML"` | Swap strategy (+ modifiers) |
| Trigger | `hx-trigger="input changed delay:300ms"` | Events |
| Indicator | `hx-indicator="#spin"` | Busy indicator selector |
| Include | `hx-include="#form"` | Include selector |
| Confirm | `hx-confirm="Delete?"` | Confirm dialog |
| Prompt | `hx-prompt="Name?"` | Prompt dialog |
| Vals | `hx-vals="{...}"` | Extra parameters |
| Headers | `hx-headers="{...}"` | Extra headers |

Attribute names follow the grammar: `hx_get` → `hx-get`; `hx_target` → `hx-target`; `x_on__click` → `x-on:click`; `at_click` → `@click`.

### Alpine attributes

| Written | Rendered | Meaning |
|---|---|---|
| `x_data state` | `x-data="..."` | Alpine state |
| `x_show "open"` | `x-show="open"` | Boolean visibility |
| `x_on "click" "open = !open"` | `x-on:click="..."` | Alpine event |
| `x_model "q"` | `x-model:q` | Binding name |
| `x_bind "disabled"` | `x-bind:disabled` | Binding |
| `x_cloak` | `x-cloak` | Cloak |

### Response helpers (`django_fusion.plugins.htmx`)

| Helper | Effect |
|---|---|
| `push_url(response, url_or_False)` | `HX-Push-Url` |
| `replace_url(...)` | `HX-Replace-Url` |
| `redirect(response, url)` | `HX-Redirect` |
| `refresh(response)` | `HX-Refresh: true` |
| `location(response, path, target=..., swap=...)` | `HX-Location` JSON |
| `reswap`, `retarget`, `reselect` | override swap/target/select |
| `trigger_client_event(...)` | merge-safe `HX-Trigger*` |
| `set_status`, `stop_polling`, `no_content` | status codes (286 / 204) |
| `set_header`, `vary_on_htmx` | headers |
| `oob(html, swap=..., selector=...)` | HTMX out-of-band marker |

### Template tags

```django
{% htmx_assets %}
{% htmx_config %}
{% htmx_csrf %}
{% hx_get "/items/search" target="#results" swap="innerHTML" %}
{% hx_vals {"q": "a"} %}
{% action "post" "/cart/add/" target="#cart" swap="outerHTML" confirm="Add?" %}
{% interactive_assets %}
{% fusion_alpine_assets %}
{% fusion_alpine_config %}
```

### Configuration

```python
FUSION_INTERACTIVE_PRESET = "fusion-hypermedia"
FUSION_INTERACTIVE = {"htmx": {"version": "2.0.4", "extensions": ["sse"]}}
ALPINE_ENABLED = True
ALPINE_SOURCE = "cdn"
```

## Remarks & Notes

- `False` and `None` attributes are omitted; `True` renders a bare attribute.
- JSON-aware attributes (`hx-vals`, `hx-headers`, `x-data`, `x-bind`, `x-on`, `hx-location`, `data-*json*`) auto-encode dicts and lists.
- `js:` prefixed values are passed through for HTMX evaluation.

## Tips

- Use `render_strategy(request)` to decide full vs fragment vs OOB.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| `&` becomes `&amp;` in URLs | double escaping | template literals are escaped once |
| Boolean attrs missing | value was `False` | `False` is intentionally omitted |

## Related

- [DF-032 HTMX × Alpine interop](32-htmx-alpine-interop.md)
- [DF-034 Interactive configuration](34-interactive-configuration.md)
- [DF-035 Object API](35-object-api.md)
