# Troubleshooting — DF-013

> Source of truth: edge-cases mined from `tests/test_conftest_debug_is_quiet.py`,
> `tests/test_django_settings_configure_contract.py`,
> `tests/test_component_tag.py`, `tests/test_register_include_path_render_equivalence.py`,
> `tests/test_form_components.py`,
> `tests/test_routable_components.py`.

## Component template not found

**Symptom:** `TemplateDoesNotExist: components/foo.html`.

**Cause:** You used `{% comp "foo.html" %}` but the include path was
not registered. Component names without a leading `components/` are
still searched under `/components/`, so `foo.html` resolves to
`components/foo.html`.

**Fix:**

1. Place the file under a registered template directory and ensure
   `register_include_paths([…])` has been called in `AppConfig.ready()`.
2. Or use the literal path: `{% comp "myapp/foo.html" / %}`.

## `fragment_name` rejected as a synonym

**Symptom:** `TemplateSyntaxError: aliasing 'fragment_name' to
'fragment' is forbidden`.

**Cause:** You used `fragment="x"` or `name="x"` on `{% comp %}`.

**Fix:** Replace with the reserved name `fragment_name="x"`. The
aliases are enforced by
`tests/test_routable_components.py:TestFragmentNameConvention`.

## `DJANGO_DEBUG_CONFTEST` does nothing despite being set

**Symptom:** No diagnostic output even after exporting the env var.

**Cause:** The guard is exact-match `== "1"`. Empty strings, numeric
strings (`"true"`), or accidental whitespace don't trigger.

**Fix:** Use `export DJANGO_DEBUG_CONFTEST=1` (not `=true`, not `=yes`,
not `= `).

## `settings.configure()` triggered twice

**Symptom:** `RuntimeError: settings already configured`.

**Cause:** `pytest-django` configured settings via
`DJANGO_SETTINGS_MODULE=tests.settings` *and* the `conftest.py` called
`settings.configure()` itself.

**Fix:** Don't set `DJANGO_SETTINGS_MODULE` for these tests. The
conftest's `settings.configure(...)` is the supported path — see the
comment in `pyproject.toml` under `[tool.pytest.ini_options]` and
`tests/test_django_settings_configure_contract.py`.

## `ComponentMapCache` falls back unexpectedly

**Symptom:** All requests feel `O(n)` for component lookups; Redis
hits `0`.

**Cause:** Redis backend isn't installed or unreachable, and the
fallback cache is doing all the work — see `src/django_fusion/comp/cache.py`.

**Fix:**

1. Verify `pip install redis` is in your `requirements.txt`.
2. Check `CACHES["default"]["BACKEND"]` resolves to
   `django.core.cache.backends.redis.RedisCache`.
3. Ensure your settings module is the one actually loaded — set
   `DJANGO_DEBUG_CONFTEST=1` and conftest will print the active cache
   configuration.

## `register_include_paths` order matters

**Symptom:** A site-specific template override is silently not picked
up.

**Cause:** `register_default_partials()` registers paths in the
order it finds them; later calls append. If your site-level
`AppConfig.ready()` runs before django-fusion's, your entries are
overwritten.

**Fix:** Put `register_include_paths` in a `CoreExtAppConfig.ready()`
hook or the lowest-priority `AppConfig`, so it runs last. The
COMPONENT_CASE_STUDIES *theming via component directories* recipe
covers this.

## `PaginatedListView` fragment_name falls back incorrectly

**Symptom:** You set `model = Article` and `fragment_name = None`,
expecting `components.<app>.<model>_list`, but you get
`components/items/list`.

**Cause:** The model-derived path requires **explicit** `None`. The
default `fragment_name = "components.paginated_list"` is set on the
base class.

**Fix:** Set `fragment_name = None` *explicitly* on the subclass
(yes, this is the only way to opt in to derivation).

> Reference test: `tests/test_routable_components.py:TestLegacyPaginatorsFragmentName`.

## `{% %}` parse error: "Unknown tag: comp"

**Symptom:** `TemplateSyntaxError: Invalid block tag on line N: 'comp'`.

**Cause:** `django_fusion.comp.tags.components` was not added
to `TEMPLATES[0]["OPTIONS"]["builtins"]`.

**Fix:** Either add it to `builtins` (recommended), or
`{% load components %}` at the top of every template.

## `extra_attrs` is rendered as plain text

**Symptom:** You passed `extra_attrs='hx-get="…" hx-target="…"'`, and
the literal string appears in the output.

**Cause:** The component template forgot to mark `extra_attrs` as
`{% load components %}` and use `{{ attrs }}`.

**Fix:** Add `{{ attrs }}` to the relevant element in the component
template, and verify the template has
`{% load components %}` once at the top.

## Component renders twice / slot content duplicated

**Symptom:** A component appears twice on the page, or content passed
inside `{% slot %}…{% endslot %}` is visibly duplicated (e.g. HTMX
fragments rendering their own copy of a component, expensive tags like
`{% image %}` running twice).

**Cause:** Pre-0.5.0, `BoundComponent.fill_slots` eagerly rendered the
caller's slot nodelist to a string, and `SlotNode.render` fed that
string back into a fresh `template.Template(...)` compile. Every
`{{ }}` / `{% %}` in the slot body was therefore evaluated **twice** —
once at fill time, once at render time. See
[DF-018 Slot & Prop Render Contract](18-render-contract.md) §1 for the
root cause and the code-level fix.

**Fix:**

1. Upgrade to **django-fusion 0.5.0+**, which stores slot content as a
   raw `NodeList` and renders it exactly once.
2. Audit callers that were **relying on double-rendering** — i.e. they
   passed raw template syntax inside a slot expecting it to be compiled
   by the slot. Render first, then pass the result:

   ```django
   {# ✅ 0.5.0: slot body renders exactly once, at slot render time #}
   {% comp "components/panels/header.html" title=page.title %}
     {% slot subtitle %}{% include "partials/subtitle.html" %}{% endslot %}
   {% endcomp %}
   ```

3. If content still appears twice, look for a slot body that contains
   template syntax as *data* (`{{ some_markup_string }}`) — see the
   migration examples in DF-018 §1.

> Regression coverage: `tests/test_slot_prop_fixes.py` (slot content with
> `{{ var }}` and nested `{% %}` renders exactly once).

## All pages suddenly 500 after a Wagtail upgrade

**Symptom:** `wagtail.contrib.forms` import errors during deploy.

**Cause:** the Wagtail snippet helpers require Wagtail 5+; older `wagtail`
versions may break `BaseSnippetViewSet` (see
`src/django_fusion/fragments/viewsets.py`).

**Fix:** Pin `wagtail>=5` in `pyproject.toml` and rebuild the lock file.

## Health endpoint returns 503 in production

**Symptom:** Load balancer marks the pod unhealthy; logs show 503
on `/health/db/`.

**Cause:** Either DB connection pool exhaustion, or
`ALLOWED_HOSTS` not matching the probe's `Host` header.

**Fix:** Configure your probe's `Host` header to match
`ALLOWED_HOSTS`, and verify Postgres connection limits.

## Cross-references

- [DF-014 FAQ](14-faq.md) — quick fixes for the most common setup questions
- [DF-035 Object API](35-object-api.md) — facade + builder contract
- [DF-038 Diagnostics](38-diagnostics.md) — `fusion.doctor()` checks
- [DF-007 Configuration](07-configuration.md) — settings reference
- [DF-009 Health](09-health.md) — JSON shape and error meanings
- [DF-018 Slot & Prop Render Contract](18-render-contract.md) — root cause
  for double-rendered slots and the 0.5.0 fix


## Interactive runtime troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| HTMX/Alpine initialises twice after a swap | both bridge and manual `initTree` run | use one `{% interactive_assets %}` and let the bridge own lifecycle |
| `hx-vals` ignored or dropped | value is `False`/`None` or wrong attribute mode | use `hx_vals` tag or `__json` suffix; booleans omit by design |
| Strict CSP blocks Alpine | default CDN build uses `unsafe-eval` | set `ALPINE_CSP=True` |
| History navigation renders fragment | boosted/history-restore not detected | `render_strategy()` returns `full` for both; check proxy strips `HX-*` |
| SSE polling keeps reconnecting | status `286` not emitted | return `stop_polling(response)` or `no_content(response)` for `204` |
| Unknown `FUSION_INTERACTIVE` key silently ignored | typo | check the warning hint; wrong types raise `ImproperlyConfigured` |

## Cross-references

- [DF-032 HTMX × Alpine interop](32-htmx-alpine-interop.md)
- [DF-034 Interactive configuration](34-interactive-configuration.md)
