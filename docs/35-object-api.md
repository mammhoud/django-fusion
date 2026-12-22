# Object API — DF-035

> **Source:** `src/django_fusion/dx/fusion.py`, `src/django_fusion/dx/buildable.py`, `src/django_fusion/dx/builders/`, `src/django_fusion/guide/`

## Overview

The `fusion` facade collapses Python-side builder authoring. `from django_fusion import fusion` gives lazy namespaces; every builder is immutable, chainable, and exposes `attrs`, `render()`, `dict()`, `__html__()`, and `__str__()`.

## Namespaces

| Namespace | Owns | Entry points |
|---|---|---|
| `fusion.htmx` | HTMX request builders | `fusion.htmx.get(url)`, `.post(url)`, `.put(url)`, `.delete(url)` |
| `fusion.alpine` | Alpine attribute builders | `fusion.alpine.data(state)`, `.on(event, expr)`, `.model(name)`, `.cloak()` |
| `fusion.guide` | executable recipe index | `fusion.guide()`, `.search(query)`, `.get(id)`, `.for_capability(cap)` |
| `fusion.doctor` | diagnostics | `fusion.doctor()` returns a report |
| `fusion.settings` | resolved interactive settings | `fusion.settings.interactive` |

## Builder contract

```python
from django_fusion.dx.builders.htmx import HtmxBuilder

builder = HtmxBuilder({"hx-get": "/x"}).target("#a").swap("outerHTML")
builder.attrs          # {'hx-get': '/x', 'hx-target': '#a', 'hx-swap': 'outerHTML'}
builder.dict()        # same as attrs
str(builder)          # rendered attribute string
builder.render()      # SafeString
builder.__html__()    # same as str
```

Options are immutable: every `.option()` returns a new instance.

## HTMX example

```python
from django_fusion import fusion

fusion.htmx.post("/cart/add").target("#cart").swap("outerHTML").indicator("#spin").confirm("Add?")
```

## Alpine example

```python
fusion.alpine.data({"open": False}).on("click", "open = !open").cloak()
```

## Guide

```python
from django_fusion.guide import get_recipe

recipe = get_recipe("htmx.search")
index = fusion.guide
index.search("upload")
```

## CLI

```bash
python manage.py fusion_guide
python manage.py fusion_guide htmx.search
python manage.py fusion_guide --list search
python manage.py fusion_guide --check
python manage.py fusion_guide --json
python manage.py fusion_doctor
```

## Remarks & Notes

- Builders validate selectors, swap specs, trigger expressions, URLs, and methods via the shared validators in `src/django_fusion/dx/buildable.py`.
- `fusion` is lazy: nothing reads Django settings at import time.
- Boolean `True` values render as bare attributes; `False`/`None` are omitted.

## Tips

- Prefer `fusion.htmx.*` over hand-written `hx-*` attributes.
- Use the guide checks to validate recipes in CI.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| `TypeError: replace() should be called on dataclass instances` | clone used `dataclasses.replace` on a non-dataclass | `Builder.clone` copies `_attrs` manually |
| Chain stops after one option | method returned `None` | every fluent method returns a new builder |

## Related

- [DF-036 Cheatsheet](36-cheatsheet.md)
- [DF-037 Cookbook](37-cookbook.md)
- [DF-034 Interactive configuration](34-interactive-configuration.md)
