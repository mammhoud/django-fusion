"""Plugin catalog for django-fusion.

The catalog is the single source of truth for *what each plugin package
does*. It maps a plugin module to:

- ``capabilities`` — feature keywords the plugin provides (e.g. ``htmx``,
  ``fragments``, ``sse``, ``webpack``). Use these with
  :meth:`PluginRegistry.recommend` to discover the right plugin for a
  capability.
- ``signals`` — request-side markers the plugin understands (e.g. an
  ``HX-Request`` header for the HTMX plugin). The registry's
  :meth:`PluginRegistry.detect` scans an incoming ``HttpRequest`` for
  these and reports which plugins are relevant.

Plugins may extend the catalog through the ``register_plugin_specs``
hook (see :mod:`django_fusion.plugins.hookspecs`).
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: The **only** authority on which plugins register themselves at import.
#: ``django_fusion.plugins.manager`` iterates this tuple, so there is no second
#: list to drift from, and ``PluginSpec.core`` must agree with it: if a spec is
#: ``core=True`` and its name is not here, the manager would never register it
#: and the flag would be lying. Asserted by ``tests/test_plugin_introspection.py``.
CORE_PLUGINS: tuple[str, ...] = (
    "django_fusion.config.staticfiles",
    "django_fusion.comp.loader.templates",
)


@dataclass(frozen=True, slots=True)
class PluginSpec:
    """Static description of one django-fusion plugin package."""

    name: str
    capabilities: frozenset[str] = field(default_factory=frozenset)
    description: str = ""
    signals: frozenset[str] = field(default_factory=frozenset)
    core: bool = False

    @property
    def short_name(self) -> str:
        """Last dotted segment — e.g. ``htmx`` for ``django_fusion.plugins.htmx``."""
        return self.name.rsplit(".", 1)[-1]

    def to_dict(self, *, available: bool = False, registered: bool = False) -> dict:
        """Serializable payload for views/JSON endpoints."""
        return {
            "name": self.name,
            "short_name": self.short_name,
            "description": self.description,
            "capabilities": sorted(self.capabilities),
            "signals": sorted(self.signals),
            "core": self.core,
            "available": available,
            "registered": registered,
        }


#: Built-in catalog.
#:
#: ``core=True`` means exactly one thing — **registered by the manager on
#: import**, i.e. the name is in :data:`CORE_PLUGINS`. It does *not* mean "ships
#: with the framework" (every entry here does) and it does not mean "more
#: important". A spec that ships in the distribution but that sites opt into is
#: ``core=False``; that is why ``plugins.designer`` and ``django_fusion.tasks``
#: are no longer flagged, and why the invariant is now a test rather than a
#: comment.
PLUGIN_CATALOG: dict[str, PluginSpec] = {
    "django_fusion.config.staticfiles": PluginSpec(
        name="django_fusion.config.staticfiles",
        capabilities=frozenset(
            {"staticfiles", "assets", "component-assets", "css", "js", "asset-pipeline"}
        ),
        description=(
            "Serves component static assets and registers the CSS/JS asset "
            "pipeline (AssetType collection) used by {% comp %} rendering."
        ),
        core=True,
    ),
    "django_fusion.comp.loader.templates": PluginSpec(
        name="django_fusion.comp.loader.templates",
        capabilities=frozenset(
            {"templates", "component-discovery", "loader", "template-usage"}
        ),
        description=(
            "Discovers component templates, tracks template→component usage, "
            "and feeds the component registry + render-history tracker."
        ),
        core=True,
    ),
    "django_fusion.plugins.htmx": PluginSpec(
        name="django_fusion.plugins.htmx",
        capabilities=frozenset({"htmx", "fragments", "sse", "ajax", "partial-render"}),
        signals=frozenset({"htmx-request", "fragment-request", "sse"}),
        description=(
            "HTMX request detection (HtmxDetails), fragment swap helpers, SSE "
            "push utilities and HTMX response helpers for dual-mode views."
        ),
    ),
    "django_fusion.plugins.alpine": PluginSpec(
        name="django_fusion.plugins.alpine",
        capabilities=frozenset({"alpine", "reactive-ui", "client-state"}),
        signals=frozenset(),  # Alpine sends no headers; detection is N/A
        description=(
            "Alpine.js attribute helpers, optional CDN/bundled runtime selection, "
            "and HTMX-swap re-initialization for reactive components."
        ),
    ),
    "django_fusion.plugins.unpoly": PluginSpec(
        name="django_fusion.plugins.unpoly",
        capabilities=frozenset({"unpoly", "progressive-enhancement", "pushstate"}),
        signals=frozenset({"unpoly-request"}),
        description=(
            "Unpoly progressive-enhancement support: request detection and "
            "adapter helpers for pages served with the Unpoly JS runtime."
        ),
    ),
    "django_fusion.plugins.apis": PluginSpec(
        name="django_fusion.plugins.apis",
        capabilities=frozenset({"api", "schemas", "serialization", "openapi", "django-api"}),
        signals=frozenset({"api-request"}),
        description=(
            "Django-native API helpers: router, schema registry, model↔schema "
            "mapping, auth/permission adapters, and OpenAPI generation."
        ),
    ),
    "django_fusion.plugins.webpack": PluginSpec(
        name="django_fusion.plugins.webpack",
        capabilities=frozenset({"webpack", "bundle-tracker", "assets"}),
        description=(
            "Webpack bundle-tracker compatibility so django-webpack-loader "
            "manifests resolve through the fusion asset pipeline."
        ),
    ),
    "django_fusion.plugins.debug_tools": PluginSpec(
        name="django_fusion.plugins.debug_tools",
        capabilities=frozenset(
            {"debugging", "introspection", "dev-tools", "monitoring", "profiling"}
        ),
        description=(
            "Development tooling: debug toolbar, Silk, livereload, Prometheus "
            "metrics, error views and the fusion introspection dashboard."
        ),
    ),
    # Ships with the framework but is NOT auto-registered: the designer's
    # catalog/audit views are opt-in per site, so ``core`` stays False.
    "django_fusion.plugins.designer": PluginSpec(
        name="django_fusion.plugins.designer",
        description="Interactive designer: component catalog, Wagtail field suggestions, "
        "form/table scaffolds, website audits, and safe component previews.",
        capabilities={"designer", "component-catalog", "wagtail-field", "form-scaffold", "table-scaffold"},
        signals=frozenset({"designer_tools_call"}),
    ),
    # Ships with the framework but is NOT auto-registered: the task API is
    # opt-in (a site that wants background work registers it deliberately).
    "django_fusion.tasks": PluginSpec(
        name="django_fusion.tasks",
        description="Unified background-task API with broker-agnostic registration, "
        "Dramatiq/in-process backends, task logging, idempotency, and MCP-safe enqueue.",
        capabilities={"tasks", "background-jobs", "dramatiq", "async-email"},
        signals=frozenset({"task_enqueued", "task_completed", "task_failed"}),
    ),
    "django_fusion.plugins.robyn": PluginSpec(
        name="django_fusion.plugins.robyn",
        capabilities=frozenset({"robyn", "async-server", "health"}),
        description=(
            "Robyn async-server adapter that mounts fusion viewsets as Robyn "
            "routes with a /fusion/health endpoint."
        ),
    ),
}


def get_catalog() -> dict[str, PluginSpec]:
    """Return the full catalog (built-ins only — hook specs are merged by the registry)."""
    return dict(PLUGIN_CATALOG)
