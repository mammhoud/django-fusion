"""Shared REST API views (health, branding, layouts).

These views live here (implemented on top of
``django_fusion.core.views.api``) so projects can attach permissions
without forking. The legacy module-level callables ``health``,
``branding``, and ``layouts`` remain importable.

Usage::

    # urls.py
    from django_fusion.contrib.api import branding, health, layouts

    urlpatterns = [
        path("health/", health, name="health"),
        path("branding/", branding, name="branding"),
        path("layouts/", layouts, name="layouts"),
    ]
"""

from __future__ import annotations

import logging
import os
from typing import Any

from django.http import HttpRequest, JsonResponse

from django_fusion.core.views.api import ApiView
from django_fusion.routes.rendering.session import FusionSessionChecker

logger = logging.getLogger(__name__)

# Global checker instance — uses default heuristic (browser UA → True)
health_checker = FusionSessionChecker()


def _health_payload(request: HttpRequest) -> dict[str, Any]:
    was_cached = "fusion_render_first" in request.session
    preference = health_checker.get_preference(request)
    ua = (request.META.get("HTTP_USER_AGENT") or "").lower()[:60]
    return {
        "fusion_render_first": preference,
        "reason": f"user_agent: {ua}",
        "session_cached": was_cached,
    }


def _branding_payload(request=None) -> dict[str, Any]:
    try:
        from django_fusion.contrib.branding.context_processors import fusion_branding_context

        ctx = fusion_branding_context(None)
        data = ctx.get("fusion_branding") or {}
        if data:
            return data
    except Exception:  # noqa: BLE001
        pass
    return {
        "site_name": os.environ.get("FUSION_SITE_NAME", "Fusion"),
        "company_name": os.environ.get("FUSION_COMPANY_NAME", "Fusion Inc."),
        "creator_name": os.environ.get("FUSION_CREATOR_NAME", "Fusion Team"),
        "primary_color": os.environ.get("FUSION_PRIMARY_COLOR", "#00a1b3"),
    }


def _layouts_payload(request=None) -> dict[str, Any]:
    from django_fusion.config.conf import get_settings

    components = get_settings()
    available = getattr(components, "LAYOUTS", ())
    default = getattr(components, "DEFAULT_LAYOUT", "")
    if not available:
        available = ("default", "full_width", "sidebar", "blank")
        default = default or "default"
    return {"available": list(available), "default": default}


class HealthApiView(ApiView):
    """Shared ``/health/`` view (rendering-strategy preference)."""

    def get_payload(self, request: HttpRequest) -> dict[str, Any]:
        return _health_payload(request)


class BrandingApiView(ApiView):
    """Shared ``/branding/`` view (dynamic site branding).

    The legacy ``branding`` view returns the raw JSON mapping; this
    subclass keeps that shape so projects do not see a breaking change.
    """

    def get_payload(self, request: HttpRequest) -> dict[str, Any]:
        return _branding_payload()

    def respond(self, data: Any, **kwargs: Any):

        return JsonResponse(data)


class LayoutsApiView(ApiView):
    """Shared ``/layouts/`` view (available layout options)."""

    def get_payload(self, request: HttpRequest) -> dict[str, Any]:
        return _layouts_payload()


#: Legacy callables (kept for existing URL wiring).
health = HealthApiView.as_view()
branding = BrandingApiView.as_view()
layouts = LayoutsApiView.as_view()

__all__ = [
    "HealthApiView",
    "BrandingApiView",
    "LayoutsApiView",
    "branding",
    "health",
    "health_checker",
    "layouts",
]
