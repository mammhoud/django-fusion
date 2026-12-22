# Frequently Asked Questions — DF-014

> Source of truth: questions answered by tests in `tests/`. Each entry
> has a test reference if you want to verify the behaviour yourself.

## General

### Q: What's the minimum Python version?

A: Python 3.11 (`requires-python = ">=3.11"` in `pyproject.toml`).
Justified by the `from __future__ import annotations` imports and PEP 695
generic syntax used across the package.

### Q: What's the minimum Django version?

A: Django 4.2 LTS. Django 5.0+ is also supported. `pyproject.toml`
declares `django>=4.2`.

### Q: Does it work with Wagtail 6?

A: Yes. The Wagtail surface — `django_fusion.builder.blocks` (StreamField
blocks) and `django_fusion.fragments.viewsets` (snippet viewsets) — targets
Wagtail 5.x and 6.x. Older 4.x versions may break `BaseSnippetViewSet`.
There is no `django_fusion.wagtail` package.

## Components

### Q: Can I use `{% comp %}` without `{% load components %}`?

A: Yes, by adding `django_fusion.comp.tags.components` to
`TEMPLATES[0]["OPTIONS"]["builtins"]`. See DF-001.

### Q: Difference between `fragment_name` and `route_name`?

A: `route_name` is the URL name registered with `Site`; `fragment_name`
is the dotted identity used by `ComponentRegistry` and
`FragmentComponent`. They often overlap but are separate concerns:
a single component can have multiple `route_name`s but one
`fragment_name`.

### Q: Can I set both `model` and `fragment_name` on `PaginatedListView`?

A: Yes, but priority order wins: explicit `fragment_name` > model
derivation > `items_template` derivation > base class default.
See `tests/test_routable_components.py:TestResolveTemplateNameIntegration`.

### Q: Are `fragment`, `name`, `fragment_slug`, `fragment_key` valid aliases?

A: **No.** They're rejected with `TemplateSyntaxError` to enforce the
single reserved kwarg. See
`tests/test_routable_components.py:TestFragmentNameConvention`.

### Q: Do I have to use `{{ props.name }}`, or can I write `{{ name }}`?

A: Both work since 0.5.0. A declared `{% prop name %}` is exposed
**both** as `{{ props.name }}` (the documented mapping) and as a bare
context variable `{{ name }}` — see
[DF-018 §2](18-render-contract.md). The one gotcha: a
**declared-but-unpassed** prop resolves to `None` and shadows any
outer-context variable of the same name, so pass values explicitly at
call sites: `{% comp "…" name=name / %}`.

## Models / Database

### Q: How do migrations work with `CachedManager`?

A: `CachedManager` doesn't add a column; it's a manager-level feature.
Migrations are unaffected. Use `python manage.py makemigrations` as
usual.

### Q: Do `TimeStampedModel` and `CachedManager` work together?

A: Yes, both come from `django_fusion.models` and
`django_fusion.management.managers` respectively. Stack freely.

## Settings

### Q: Should I use `DJANGO_SETTINGS_MODULE=tests.settings` in CI?

A: **No.** For `django-fusion`'s own tests, the conftest's
`settings.configure()` is the canonical path — pytest-django's lazy
init can fail to resolve. This is enforced by
`tests/test_django_settings_configure_contract.py`.

### Q: How does Dynaconf know which YAML to read?

A: From any of these locations (first match wins):

```text
config/settings.yml
config/settings.yaml
config/settings.toml
config/settings.json
config/settings.env
```

### Q: How do I switch between environments?

A: Set `DJANGO_ENV=production`, `DJANGO_ENV=development`, etc.
Dynaconf picks the matching YAML top-level key.

### Q: Should I export `DJANGO_DEBUG_CONFTEST=1` in production?

A: **No.** This is a conftest-only diagnostic flag; it prints the
active Django config to stderr. Keep it in dev / CI test runs.

## Health endpoint

### Q: What does `/health/db/` 503 mean?

A: Postgres is unreachable from inside the worker process. Common
causes: connection-pool exhaustion, mis-set `DATABASES["default"]["HOST"]`,
or wrong `ALLOWED_HOSTS` rejecting the probe header.

## Wagtail

### Q: Can I add a custom block without forking `blocks.py`?

A: Yes — define `CallToActionBlock` (or any `StructBlock`) in your
**site's** `wagtail_blocks.py`, then reference it in `StreamField`.
Editing `django_fusion/wagtail/blocks.py` directly is **anti-pattern**
because upgrades overwrite it.

### Q: How do I enable `export_to_csv` on a snippet?

A: You don't — `BaseSnippetViewSet` (`django_fusion.fragments.viewsets`)
always contributes the `export_csv` and `duplicate` bulk actions, so the
buttons appear in the listing toolbar as soon as a viewset subclasses it.
There is no `export_csv_fields` attribute; to choose the columns, call the
module-level `export_to_csv(queryset, fields=[...])` helper.

## Tests

### Q: How do I run only the registry tests?

A: `pytest tests/test_comp_registry.py -v`. The fast loop is
typically <2 s.

### Q: How do I enable verbose conftest logging?

A: `DJANGO_DEBUG_CONFTEST=1 pytest -s tests/test_comp_registry.py`.
Exact-match `== "1"`; `=true` and `=yes` won't trigger.

## Where to go next

- [DF-013 Troubleshooting](13-troubleshooting.md) — symptom → cause → fix
- [DF-011 Best practices](11-best-practices.md) — patterns
- [DF-012 Integration examples](12-integration-examples.md) — end-to-end

## Related

- [DF-024 Alpine integration](24-alpine-integration.md)
- [DF-032 HTMX × Alpine interop](32-htmx-alpine-interop.md)
- [DF-035 Object API](35-object-api.md)
