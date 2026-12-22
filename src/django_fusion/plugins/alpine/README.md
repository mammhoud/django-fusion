# `django_fusion.plugins.alpine`

Opt-in Alpine.js runtime and attribute helpers for django-fusion.

## Settings

```python
ALPINE_ENABLED = False          # master switch
ALPINE_SOURCE = "cdn"           # "cdn" | "bundle" | "none"
ALPINE_VERSION = "3"
ALPINE_CSP = False              # use the @alpinejs/csp build
ALPINE_DEFER = True
ALPINE_INTEGRITY = ""
ALPINE_CROSSORIGIN = "anonymous"
ALPINE_BUNDLE_ENTRY = "alpine"
ALPINE_BUNDLE_URL = ""
ALPINE_BUNDLE_CSP_URL = ""
ALPINE_PLUGINS = []
ALPINE_STORES = {}
```

## Template usage

```django
{% load components %}
<div {% x_data open=False %} {% x_show "open" %}>
  <button {% x_on "click" "open = !open" %}>Toggle</button>
</div>
{% fusion_alpine_assets %}
{% fusion_alpine_config %}
```

`fusion_alpine_assets` (alias `alpine_assets`) is idempotent per render and a
no-op when `ALPINE_ENABLED` is false or `source="none"`. An explicit
`url="..."` overrides settings. `fusion_alpine_config` emits
`window.__FUSION_ALPINE__` when the runtime is enabled.

## Python usage

```python
from django_fusion.plugins.alpine import (
    alpine_attrs, resolve_alpine_assets, x_data, x_on, x_show,
)
```
