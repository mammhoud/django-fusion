"""Compile django-fusion route classes to ViewSpec metadata.

This module projects existing Viewset, Route, RoutableComponent, and
FragmentComponent registrations onto immutable ViewSpec objects for
discovery, validation, and documentation — without replacing Django's
URL resolver.
"""

from __future__ import annotations

from typing import Any

from django_fusion.routes.contracts import (
    ActionSpec,
    AdapterCapabilities,
    AdapterSpec,
    ViewSpec,
)
from django_fusion.routes.core.base import BaseViewset, Route
from django_fusion.routes.components.routable import RoutableComponent
from django_fusion.routes.components.fragments import FragmentComponent


_ACTION_DEFAULT_METHODS: dict[str, frozenset[str]] = {
    "list": frozenset({"GET"}),
    "create": frozenset({"GET", "POST"}),
    "retrieve": frozenset({"GET"}),
    "update": frozenset({"GET", "POST", "PUT", "PATCH"}),
    "partial_update": frozenset({"PATCH"}),
    "destroy": frozenset({"GET", "POST", "DELETE"}),
    "search": frozenset({"GET"}),
    "bulk_action": frozenset({"POST"}),
}


def _collect_actions_from_viewset(viewset: BaseViewset) -> tuple[ActionSpec, ...]:
    """Extract action metadata from a viewset class."""
    actions = []
    for name, default_methods in _ACTION_DEFAULT_METHODS.items():
        handler = getattr(viewset, name, None)
        if not callable(handler):
            continue
        # Skip if it's just inherited from a base without being meaningful?
        # Keep it if defined on the class or its MRO (not just object)
        method_attr = getattr(viewset, f"{name}_method", None)
        permission_attr = getattr(viewset, f"{name}_permission", None)
        methods = default_methods
        if isinstance(method_attr, str):
            methods = frozenset({method_attr.upper()})
        elif isinstance(method_attr, (list, tuple, set, frozenset)):
            methods = frozenset(m.upper() for m in method_attr)
        actions.append(
            ActionSpec(
                name=name,
                methods=methods,
                permission=permission_attr,
                response_mode="html",
            )
        )
    return tuple(actions)


def _collect_actions_from_routable(component: RoutableComponent) -> tuple[ActionSpec, ...]:
    """Extract action metadata from a RoutableComponent."""
    actions = []
    # Only collect handlers explicitly defined on the component class (not base TemplateView)
    for method_name in ("get", "post", "put", "patch", "delete", "head", "options"):
        # Check if method is defined on this class or a subclass of RoutableComponent
        handler = getattr(component.__class__, method_name, None)
        base_handler = getattr(RoutableComponent, method_name, None)
        if handler is None or handler is base_handler:
            # Also check ComponentViews base
            from django_fusion.routes.pages.handler import ComponentViews
            cv_handler = getattr(ComponentViews, method_name, None)
            if handler is cv_handler:
                continue
        if not callable(getattr(component, method_name, None)):
            continue
        # Only include if it's overridden from a meaningful base
        if handler is base_handler:
            continue
        actions.append(
            ActionSpec(
                name=method_name,
                methods=frozenset({method_name.upper()}),
                permission=getattr(component, "permission_required", None),
                response_mode="fragment" if isinstance(component, FragmentComponent) else "html",
            )
        )
    # Fallback: if no explicit handlers found, report GET as default
    if not actions:
        actions.append(
            ActionSpec(
                name="get",
                methods=frozenset({"GET"}),
                permission=getattr(component, "permission_required", None),
                response_mode="fragment" if isinstance(component, FragmentComponent) else "html",
            )
        )
    return tuple(actions)


def compile_viewset_spec(viewset: BaseViewset) -> ViewSpec:
    """Compile a BaseViewset (Viewset, Application, Module) to a ViewSpec."""
    # Determine adapter kind
    adapter_name = "ui-viewset"
    if isinstance(viewset, FragmentComponent):
        adapter_name = "fusion-forms"
    elif isinstance(viewset, RoutableComponent):
        adapter_name = "fusion-component"
    elif hasattr(viewset, "model") or viewset.__class__.__name__.endswith("ModelViewset"):
        adapter_name = "ui-viewset"

    # Extract methods from declared patterns
    methods = frozenset({"GET"})
    response_modes = frozenset({"html"})

    # Viewsets that handle forms typically support POST
    if hasattr(viewset, "form_class") or hasattr(viewset, "get_form_class"):
        methods = methods | frozenset({"POST"})
        response_modes = response_modes | frozenset({"fragment"})

    # Fragment components
    if isinstance(viewset, FragmentComponent):
        response_modes = frozenset({"html", "fragment"})
        # Fragments may handle POST if they have form handlers
        if hasattr(viewset.__class__, "post") and getattr(viewset.__class__, "post") is not getattr(RoutableComponent, "post", None):
            methods = methods | frozenset({"POST"})

    # Extract route name
    route_name = getattr(viewset, "route_name", None)
    if route_name is None:
        route_name = getattr(viewset, "app_name", None)

    # Collect actions
    if isinstance(viewset, RoutableComponent):
        actions = _collect_actions_from_routable(viewset)
    else:
        actions = _collect_actions_from_viewset(viewset)

    # Ensure view methods include all action methods
    for action in actions:
        methods = methods | action.methods
        # Ensure action response modes are compatible
        if action.response_mode not in response_modes:
            response_modes = response_modes | frozenset({action.response_mode})

    # Determine permission
    permission = getattr(viewset, "permission_required", None)
    if permission is None:
        permission = getattr(viewset, "login_required", None)
    if isinstance(permission, list):
        permission = ",".join(str(p) for p in permission)

    # Build metadata
    metadata: dict[str, str] = {}
    if hasattr(viewset, "fragment_name") and getattr(viewset, "fragment_name"):
        metadata["fragment_name"] = str(viewset.fragment_name)
    if hasattr(viewset, "template_name") and getattr(viewset, "template_name"):
        metadata["template_name"] = str(viewset.template_name)
    if hasattr(viewset, "model") and getattr(viewset, "model"):
        model = viewset.model
        metadata["model"] = f"{model._meta.app_label}.{model.__name__}"
    if hasattr(viewset, "paginate_by") and getattr(viewset, "paginate_by"):
        metadata["paginate_by"] = str(viewset.paginate_by)

    return ViewSpec(
        name=viewset.__class__.__name__,
        adapter=adapter_name,
        route_name=route_name,
        methods=methods,
        response_modes=response_modes,
        actions=actions,
        permission=str(permission) if permission is not None else None,
        description=(viewset.__class__.__doc__ or "").strip(),
        metadata=tuple(sorted(metadata.items())),
    )


def compile_route_spec(route_obj: Route) -> ViewSpec:
    """Compile a Route to a ViewSpec."""
    viewset = route_obj.viewset
    base_spec = compile_viewset_spec(viewset)
    prefix = route_obj.prefix.strip("/").replace("/", "-") or "root"
    return ViewSpec(
        name=f"{prefix}-{base_spec.name}",
        adapter=base_spec.adapter,
        route_name=base_spec.route_name,
        methods=base_spec.methods,
        response_modes=base_spec.response_modes,
        actions=base_spec.actions,
        permission=base_spec.permission,
        description=f"Route: {route_obj.prefix} -> {viewset.__class__.__name__}",
        metadata=base_spec.metadata,
    )


def compile_component_spec(component: RoutableComponent) -> ViewSpec:
    """Compile a RoutableComponent or FragmentComponent to a ViewSpec."""
    return compile_viewset_spec(component)


def get_all_view_specs(viewset: BaseViewset) -> list[ViewSpec]:
    """Recursively collect ViewSpecs from a viewset and its children."""
    specs = [compile_viewset_spec(viewset)]

    # Collect from declared patterns (Route instances)
    for attr_name in getattr(viewset, "declared_patterns", {}):
        attr_value = getattr(viewset, attr_name)
        if isinstance(attr_value, Route):
            specs.append(compile_route_spec(attr_value))

    # Collect from viewsets list
    for child in getattr(viewset, "viewsets", []) or []:
        specs.extend(get_all_view_specs(child))

    return specs


# Default UI adapter spec for django-fusion viewsets
UI_VIEWSET_ADAPTER = AdapterSpec(
    name="ui-viewset",
    version="1.0.0",
    kind="ui",
    capabilities=AdapterCapabilities(
        methods=frozenset({"GET", "POST", "PUT", "PATCH", "DELETE"}),
        response_modes=frozenset({"html", "fragment", "json", "redirect"}),
        features={"pagination", "filtering", "search", "breadcrumbs", "menu"},
    ),
    description="django-fusion declarative Viewset with CRUD, fragment and full-page rendering",
    module="django_fusion.routes.core.base",
)

# Component adapter spec
COMPONENT_ADAPTER = AdapterSpec(
    name="fusion-component",
    version="1.0.0",
    kind="component",
    capabilities=AdapterCapabilities(
        methods=frozenset({"GET", "POST"}),
        response_modes=frozenset({"html", "fragment"}),
        features={"breadcrumbs", "menu", "permissions", "fragments", "oob"},
    ),
    description="django-fusion RoutableComponent and FragmentComponent for root-routed views",
    module="django_fusion.routes.components.routable",
)

# Forms adapter spec
FORMS_ADAPTER = AdapterSpec(
    name="fusion-forms",
    version="1.0.0",
    kind="forms",
    capabilities=AdapterCapabilities(
        methods=frozenset({"GET", "POST"}),
        response_modes=frozenset({"html", "fragment", "json"}),
        features={"create", "update", "delete", "search", "validation", "htmx"},
    ),
    description="django-fusion form mixins and fragment form components",
    module="django_fusion.fragments.forms",
)

# Tables adapter spec
TABLES_ADAPTER = AdapterSpec(
    name="fusion-tables",
    version="1.0.0",
    kind="tables",
    capabilities=AdapterCapabilities(
        methods=frozenset({"GET"}),
        response_modes=frozenset({"html", "fragment", "json"}),
        features={"pagination", "sorting", "filtering", "row-actions", "htmx"},
    ),
    description="django-fusion table mixins and fragment table components",
    module="django_fusion.fragments.tables",
)

# Django-native API adapter spec
API_ADAPTER = AdapterSpec(
    name="django-api",
    version="1.0.0",
    kind="api",
    capabilities=AdapterCapabilities(
        methods=frozenset({"GET", "POST", "PUT", "PATCH", "DELETE"}),
        response_modes=frozenset({"json"}),
        features={"crud", "auth", "permissions", "openapi", "pagination", "filtering"},
    ),
    description="Django-native API router and viewset adapter",
    module="django_fusion.plugins.apis.router",
)


def register_default_adapters(registry: Any) -> None:
    """Register the default django-fusion adapter specs."""
    for spec in (UI_VIEWSET_ADAPTER, COMPONENT_ADAPTER, FORMS_ADAPTER, TABLES_ADAPTER, API_ADAPTER):
        try:
            registry.register_adapter(spec)
        except Exception:
            # idempotent: ignore duplicates in long-lived processes/tests
            if registry.get_adapter(spec.name) is None:
                raise


__all__ = [
    "compile_viewset_spec",
    "compile_route_spec",
    "compile_component_spec",
    "get_all_view_specs",
    "register_default_adapters",
    "UI_VIEWSET_ADAPTER",
    "COMPONENT_ADAPTER",
    "FORMS_ADAPTER",
    "TABLES_ADAPTER",
    "API_ADAPTER",
]