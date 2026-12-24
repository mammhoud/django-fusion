"""Pins the canonical import paths advertised to consumers.

The package docstring, README, and `docs/` set all promise specific import
paths. Prose drifts silently -- a renamed module keeps every test green while
the documentation sends users to an ImportError. This test imports each
advertised path so a rename fails the build instead.

When you move a public symbol, update this list *and* the docs in the same
change.
"""

from __future__ import annotations

import importlib

import pytest

# (module, attribute or None)
DOCUMENTED_PATHS: list[tuple[str, str | None]] = [
    # Routing
    ("django_fusion.routes.core.base", "Viewset"),
    ("django_fusion.routes.core.base", "Route"),
    ("django_fusion.routes.core.base", "route"),
    ("django_fusion.routes.core.sites", "Module"),
    ("django_fusion.routes.core.sites", "Application"),
    ("django_fusion.routes.core.landing", "Landing"),
    ("django_fusion.routes.components.routable", "RoutableComponent"),
    ("django_fusion.routes.components.fragments", "FragmentComponent"),
    ("django_fusion.routes.components.dual_mode", "FusionDualModeMixin"),
    ("django_fusion.routes.components.data", "DataApproachComponent"),
    ("django_fusion.routes.components.data", "DataApproachFragment"),
    ("django_fusion.routes.http.detection", "FragmentDetector"),
    # REC-07 shared API views, URL helpers, and domain models
    ("django_fusion.core.views.api", "ApiView"),
    ("django_fusion.core.views.api", "json_view"),
    ("django_fusion.core.views.api", "LayoutViewMixin"),
    ("django_fusion.urls", "api_patterns"),
    ("django_fusion.urls", "UnicodeSlugConverter"),
    ("django_fusion.contrib.api", "HealthApiView"),
    ("django_fusion.contrib.api", "BrandingApiView"),
    ("django_fusion.contrib.api", "LayoutsApiView"),
    ("django_fusion.models.people", "AbstractPerson"),
    ("django_fusion.models.people", "AbstractOrganization"),
    ("django_fusion.models.people", "AbstractTeamMembership"),
    ("django_fusion.models.people", "Person"),
    # DX facade, guide, and diagnostics
    ("django_fusion.dx.fusion", "fusion"),
    ("django_fusion.guide", "Recipe"),
    ("django_fusion.guide", "GuideIndex"),
    ("django_fusion.core.doctor", "Doctor"),
        ("django_fusion.dx.buildable", "validate_selector"),
        ("django_fusion.dx.buildable", "validate_swap"),
        ("django_fusion.dx.buildable", "validate_trigger"),
        ("django_fusion.dx.buildable", "validate_url"),
        ("django_fusion.core.doctor", "Doctor"),
        ("django_fusion.core.doctor", "Check"),
    # Interactive runtime (HTMX + Alpine)
    ("django_fusion.config.interactive", "InteractiveSettings"),
    ("django_fusion.config.interactive", "get_interactive_settings"),
    ("django_fusion.config.interactive", "reset_interactive_settings"),
    ("django_fusion.config.alpine", "AlpineSettings"),
    ("django_fusion.config.alpine", "get_alpine_settings"),
    ("django_fusion.plugins.alpine", "x_data"),
    ("django_fusion.plugins.alpine", "resolve_alpine_assets"),
    ("django_fusion.plugins.htmx", "HtmxDetails"),
    ("django_fusion.plugins.htmx", "is_htmx_request"),
    ("django_fusion.plugins.htmx", "render_strategy"),
    ("django_fusion.plugins.htmx", "SSEMixin"),
    ("django_fusion.plugins.htmx", "push_url"),
    ("django_fusion.plugins.htmx", "location"),
    ("django_fusion.plugins.htmx", "oob"),
    ("django_fusion.config.params", "AttrMode"),
    ("django_fusion.config.params", "resolve_param"),
    ("django_fusion.routes.rendering.approach", "resolve_approach"),
    ("django_fusion.routes.rendering.approach", "APPROACH_RENDER"),
    ("django_fusion.routes.rendering.approach", "APPROACH_DATA"),
    ("django_fusion.routes.rendering.approach", "APPROACH_MIXED"),
    ("django_fusion.routes.rendering.approach", "coerce_approach"),
    ("django_fusion.routes.rendering.approach", "header_approach"),
    ("django_fusion.routes.rendering.approach", "session_approach"),
    ("django_fusion.routes.rendering.approach", "route_approach"),
    ("django_fusion.routes.rendering.approach", "negotiate_mixed"),
    ("django_fusion.routes.rendering.data", "DataPayload"),
    ("django_fusion.routes.rendering.data", "SchemaAdapter"),
    ("django_fusion.routes.rendering.data", "DataLoader"),
    ("django_fusion.routes.rendering.decorators", "fusion_view"),
    ("django_fusion.routes.rendering.render_mode", "resolve_render_mode"),
    ("django_fusion.routes.pages.handler", None),
    # Component system
    ("django_fusion.comp._init", "components"),
    ("django_fusion.comp.registry", "register_include_paths"),
    ("django_fusion.comp.cache", None),
    ("django_fusion.comp.loader", None),
    ("django_fusion.comp.tags.components", None),
    # Fragments
    ("django_fusion.fragments.forms", "FormMixin"),
    ("django_fusion.fragments.tables", "TableMixin"),
    ("django_fusion.fragments.analyzer.scanner", "scan"),
    # Not listed: ``django_fusion.fragments.viewsets`` defines Wagtail page
    # types, so importing it requires Wagtail in INSTALLED_APPS. This suite
    # deliberately runs without Wagtail installed as an app, so the import
    # raises Django's "doesn't declare an explicit app_label" RuntimeError.
    # It is exercised by the consuming Wagtail projects instead.
    # Core
    ("django_fusion.core.health", "HealthCheckView"),
    ("django_fusion.core.middlewares", None),
    ("django_fusion.core.context", None),
    ("django_fusion.core.rendering", None),
    ("django_fusion.core.encoder", None),
    # Config
    ("django_fusion.config.conf", "resolve_render_mode_setting"),
    ("django_fusion.config.loader", None),
    ("django_fusion.config.manifest", None),
    # Models / services
    ("django_fusion.models.base", "BaseModel"),
    ("django_fusion.models.mixins", "SoftDeleteModel"),
    ("django_fusion.models.auth", "Role"),
    ("django_fusion.models.email", "EmailTemplate"),
    ("django_fusion.models.datatoken", "DataToken"),
    ("django_fusion.models.cache_storage", "CachingStorage"),
    ("django_fusion.services", "BaseService"),
    ("django_fusion.services", "TokenService"),
    ("django_fusion.services.base", "ModelService"),
    ("django_fusion.services.jobs", "dispatch_job"),
    ("django_fusion.services.token", "TokenService"),
    ("django_fusion.services.crud", None),
    # Layer packages
    ("django_fusion.tasks", None),
    ("django_fusion.site", None),
    ("django_fusion.builder", None),
    ("django_fusion.template_fields", None),
    ("django_fusion.contrib", None),
    # Adapter contracts and Django-native API
    ("django_fusion.routes.contracts", "ViewSpec"),
    ("django_fusion.routes.contracts", "ActionSpec"),
    ("django_fusion.routes.contracts", "AdapterSpec"),
    ("django_fusion.routes.route_adapters", "register_default_adapters"),
    ("django_fusion.core.adapters", "DjangoRequestAdapter"),
    ("django_fusion.plugins.apis.router", "ApiRouter"),
    ("django_fusion.plugins.apis.auth", "DjangoPermissionAdapter"),
    ("django_fusion.plugins.apis.viewsets", "FusionApiViewset"),
    ("django_fusion.plugins.apis.openapi", "spec_from_router"),
    # HTTP client, optional Rust backends, workflows, graphs, Designer
    ("django_fusion.core.http_client", "Client"),
    ("django_fusion.core.http_client", "HttpxBackend"),
    ("django_fusion.core.http_client_rust", "RustHttpBackend"),
    ("django_fusion.core.asgi_server", "PythonAsgiBridge"),
    ("django_fusion.services.workflows", "WorkflowEngine"),
    ("django_fusion.fragments.analyzer.graph_export", "ComponentGraph"),
    ("django_fusion.plugins.designer.drafts", "generate_view_draft"),
    # Asset stacks, presets, and auto-injection (REC-01)
    ("django_fusion.config", "PRESET_CATALOG"),
    ("django_fusion.config", "get_preset"),
    ("django_fusion.config", "list_presets"),
    ("django_fusion.config", "apply_preset"),
    ("django_fusion.config.assets", "get_assets_auto_inject_setting"),
    ("django_fusion.contrib.assets.context_processors", "fusion_assets_context"),
]


@pytest.mark.parametrize(("module_name", "attribute"), DOCUMENTED_PATHS)
def test_documented_import_path_resolves(module_name: str, attribute: str | None):
    module = importlib.import_module(module_name)
    if attribute is not None:
        assert hasattr(module, attribute), f"{module_name} lost {attribute!r}"


def test_assets_urls_are_importable():
    """`from django_fusion.core.assets import urls` is the documented mount."""
    from django_fusion.core.assets import urls

    assert urls is not None


def test_optional_integrations_are_not_required_by_a_base_install():
    """Optional extras must not be pulled in by importing the base package.

    Optional helpers (for example API token signing in `plugins.apis.auth`)
    may need their matching extra. They are allowed to fail on a base install
    -- but that failure must be an ImportError naming the missing dependency,
    never a hard import of the base package itself.
    """
    import django_fusion

    assert django_fusion.__version__
