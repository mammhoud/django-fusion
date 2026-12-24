"""Optional Inertia.js integration for django-fusion.

This package provides an Inertia adapter that can be mounted alongside the
existing Django Fusion HTML rendering pipeline. It is intentionally optional —
a base django-fusion install does not depend on it, and importing it does not
pull in any product-specific vocabulary.

Components:

* ``HandleInertiaRequests`` middleware — adds ``X-Inertia`` headers,
  handles ``X-Inertia-Location`` redirects, and shares props with Inertia
  TSX pages (``appName``, ``authUser``, ``flashStatus``, ``csrfToken``,
  ``version``).
* ``InertiaView`` — class-based view that renders an Inertia TSX component
  (returns JSON with ``component`` + ``props`` instead of HTML).
* ``inertia_render`` — convenience helper to render an Inertia response.
* ``InertiaClient`` — client-side contract for TSX/React page resolution.

Usage::

    # settings.py (product side)
    MIDDLEWARE += [
        "django_fusion.integrations.inertia.middleware.HandleInertiaRequests",
    ]

    # urls.py — apply middleware only to Inertia route group
    path("app/", include(inertia_urls)),
    path("", include(fusion_html_urls)),  # no Inertia middleware
"""

from __future__ import annotations

__all__ = [
    "HandleInertiaRequests",
    "InertiaView",
    "InertiaAuthMixin",
    "InertiaDashboardView",
    "InertiaListView",
    "InertiaFormView",
    "InertiaRedirectMixin",
    "inertia_render",
    "InertiaClient",
]
