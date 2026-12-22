# Interactive Configuration — DF-034

> **Source:** `src/django_fusion/config/interactive.py`

## Precedence

1. Framework defaults.
2. `FUSION_INTERACTIVE_PRESET`.
3. `FUSION_INTERACTIVE` (deep merge).
4. `FUSION_HTMX` / `FUSION_ALPINE` shorthands (deep merge).

`get_interactive_settings()` caches the resolved object and refreshes when the
relevant Django settings change.

## Settings object

```python
FUSION_INTERACTIVE_PRESET = "fusion-hypermedia"
FUSION_INTERACTIVE = {
    "htmx": {
        "enabled": True,
        "source": "cdn",
        "version": "2.0.4",
        "integrity": "sha384-...",
        "extensions": ["sse"],
        "config": {"defaultSwapStyle": "innerHTML"},
    },
    "alpine": {"enabled": True, "source": "cdn", "csp": False},
    "bridge": {"enabled": True, "morph": "idiomorph"},
    "assets": {"nonce": "..."},
}
```

## Presets

`fusion-htmx`, `fusion-alpine`, `fusion-hypermedia`, `fusion-spa`,
`fusion-desktop` (bundle sources), `fusion-none`.

## Validation

- Unknown keys warn with the closest known key suggestion.
- Wrong types raise `ImproperlyConfigured` with the key path.
- `htmx.source="cdn"` requires `cdn_url`; empty `integrity` warns in production.
- `htmx.extensions` entries must be built-in names or importable dotted paths.
- `bridge.morph` must be `idiomorph`, `alpine`, or `none`.
- `bridge.enabled=True` without both HTMX and Alpine disables the bridge (and
  warns when explicitly requested).

## Security

- `allowEval` defaults to `False`; use `ALPINE_CSP=True` for strict CSP.
- `assets.nonce` is emitted on bootstrap scripts and can be overridden per
  render via `emit_script(nonce=...)`.
- `hx-vals` / `hx-headers` values are escaped by `resolve_param`; `js:` values
  are preserved only where HTMX evaluates them.
