"""URL helpers for django-fusion.

Registers the ``unislug`` path converter once and exposes
:func:`api_patterns` for the shared health/branding/layouts API trio.
"""

from django.urls import path, register_converter

from django_fusion.routes.core.converters import UnicodeSlugConverter

__all__ = ["UnicodeSlugConverter", "api_patterns"]

#: Register the Unicode slug converter once (idempotent).
register_converter(UnicodeSlugConverter, "unislug")


def api_patterns():
    """Return the shared health/branding/layouts URL patterns."""
    from .contrib import api as contrib_api

    health_view = getattr(contrib_api, "HealthApiView", None)
    branding_view = getattr(contrib_api, "BrandingApiView", None)
    layouts_view = getattr(contrib_api, "LayoutsApiView", None)
    if health_view is None:
        from django_fusion.core.views.api import ApiView

        health_view = type("HealthApiView", (ApiView,), {"get_payload": lambda self, request: {}})
    if branding_view is None:
        from django_fusion.core.views.api import ApiView

        branding_view = type("BrandingApiView", (ApiView,), {"get_payload": lambda self, request: {}})
    if layouts_view is None:
        from django_fusion.core.views.api import ApiView

        layouts_view = type("LayoutsApiView", (ApiView,), {"get_payload": lambda self, request: {}})
    return [
        path("health/", health_view.as_view(), name="health"),
        path("branding/", branding_view.as_view(), name="branding"),
        path("layouts/", layouts_view.as_view(), name="layouts"),
    ]
