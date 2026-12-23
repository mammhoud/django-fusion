"""Debug & Introspection Tools — registration entry point.

This module decides which tools are active and mounts their URL configuration.
"""

from __future__ import annotations

from django.conf import settings
from django.urls import include, path

from django_fusion.plugins.debug_tools.detection import is_debug_tools_allowed


def debug_tools_urls():
    """Return URL patterns for active debug tools.

    Only includes tools when ``is_debug_tools_allowed()`` returns ``True``.
    This function is called at URL resolution time, not at module import,
    so it respects runtime settings changes.
    """
    if not is_debug_tools_allowed():
        return []

    urlpatterns = []

    # Django Debug Toolbar
    if getattr(settings, "DEBUG_TOOLBAR_CONFIG", None) is not None:
        try:
            import debug_toolbar  # noqa: F401
            urlpatterns.append(path("__debug__/", include(debug_toolbar.urls)))
        except ImportError:
            pass

    # Silk profiling
    if getattr(settings, "SILKY_PYTHON_PROFILER", False):
        try:
            import silk  # noqa: F401
            urlpatterns.append(path("silk/", include("silk.urls", namespace="silk")))
        except ImportError:
            pass

    # Prometheus metrics
    if getattr(settings, "PROMETHEUS_EXPORT_MIGRATIONS", False):
        try:
            import django_prometheus  # noqa: F401
            urlpatterns.append(path("metrics/", include("django_prometheus.urls")))
        except ImportError:
            pass

    # Fusion introspection dashboard
    from django_fusion.plugins.debug_tools.introspection import (
        FusionIntrospectionDashboardView,
    )

    urlpatterns.append(
        path("fusion/introspect/", FusionIntrospectionDashboardView.as_view(), name="fusion-introspect")
    )

    return urlpatterns


def get_active_tools():
    """Return a list of active debug tool names for the introspection dashboard."""
    if not is_debug_tools_allowed():
        return []

    tools = []
    if getattr(settings, "DEBUG_TOOLBAR_CONFIG", None) is not None:
        tools.append("debug_toolbar")
    if getattr(settings, "SILKY_PYTHON_PROFILER", False):
        tools.append("silk")
    if getattr(settings, "PROMETHEUS_EXPORT_MIGRATIONS", False):
        tools.append("prometheus")
    tools.append("introspection")
    return tools