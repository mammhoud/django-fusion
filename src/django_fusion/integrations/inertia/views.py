"""
Inertia.js views for django-fusion.

Provides:

* ``InertiaView`` — a Django class-based view that renders an Inertia TSX
  component instead of HTML. Returns JSON shaped for the Inertia client::

    {
      "component": "Dashboard",
      "props": { "appName": ..., "authUser": ..., ... },
      "version": "1"
    }

  with an ``X-Inertia: true`` response header.

* ``inertia_render`` — convenience function-based shortcut::

    def my_view(request):
        return inertia_render(request, "Dashboard", {"stats": stats})

The view reads shared props from ``HandleInertiaRequests.get_shared_props``
and merges them with view-specific props, so every Inertia page receives the
same shared data the Fusion HTML templates receive via context processors.

Usage (product side)::

    # urls.py
    path("app/dashboard/", MyInertiaView.as_view(), name="dashboard"),

    # views.py
    from django_fusion.integrations.inertia.views import InertiaView

    class DashboardView(InertiaView):
        component = "Dashboard"

        def get_props(self, request):
            return {"stats": stats}
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.http import HttpRequest, JsonResponse
from django.shortcuts import redirect
from django.views.generic import View

from django_fusion.integrations.inertia.middleware import HandleInertiaRequests


class InertiaAuthMixin:
    """Mixin that requires authentication for Inertia views.

    Set ``require_auth = True`` on an ``InertiaView`` subclass; unauthenticated
    users are redirected to ``login_url`` (defaults to ``"/login/"``).
    """

    require_auth: bool = False
    login_url: str = "/login/"

    def check_auth(self, request: HttpRequest) -> JsonResponse | None:
        """Return a redirect response if the user is not authenticated.

        Returns ``None`` when authentication is not required or the user is
        authenticated.
        """
        if self.require_auth and not request.user.is_authenticated:
            return redirect(self.login_url)
        return None


class InertiaView(View, InertiaAuthMixin):
    """Class-based view that renders an Inertia TSX component.

    Attributes:
        component: The Inertia/TSX component name (e.g. ``"Dashboard"``).
          Maps to a Vite-resolved frontend entry point.
        require_auth: When True, unauthenticated users are redirected to
          ``login_url``.
        login_url: Login redirect target (defaults to ``"/login/"``).

    Methods to override:
        get_component(request) → component name override.
        get_props(request) → view-specific props dict.
        get_version(request) → asset version string.
    """

    component: str | None = None

    def setup(self, request: HttpRequest, *args: Any, **kwargs: Any) -> None:
        super().setup(request, *args, **kwargs)
        self._redirect = self.check_auth(request)

    def get_component(self, request: HttpRequest) -> str:
        """Return the Inertia component name for this request."""
        if self.component is None:
            raise ValueError(
                f"{self.__class__.__name__} must define a `component` attribute"
            )
        return self.component

    def get_props(self, request: HttpRequest) -> dict[str, Any]:
        """Return view-specific props (merged with shared props)."""
        return {}

    def get_version(self, request: HttpRequest) -> str:
        """Return the asset version for cache busting."""
        return getattr(settings, "INERTIA_ASSET_VERSION", "1")

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
        if self._redirect is not None:
            return self._redirect

        component = self.get_component(request)
        shared = HandleInertiaRequests.get_shared_props(request)
        view_props = self.get_props(request) or {}
        props = {**shared, **view_props}

        return inertia_render(
            request,
            component,
            props,
            version=self.get_version(request),
        )

    def post(self, request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
        """Default POST handler — subclasses override for mutations."""
        return self.get(request, *args, **kwargs)


class InertiaDashboardView(InertiaView):
    """Base view for Inertia dashboard pages.

    Provides sensible defaults for dashboard-style pages: a ``component``
    of ``"Dashboard"`` and optional auth requirement. Subclasses override
    ``get_props`` to supply dashboard data.
    """

    component = "Dashboard"


class InertiaListView(InertiaView):
    """Base view for Inertia list/index pages.

    Subclasses set ``component`` and implement ``get_props`` to return a
    list of items. The props key is conventionally ``"items"``.
    """

    pass


class InertiaFormView(InertiaView):
    """Base view for Inertia form/mutation pages.

    Subclasses set ``component`` and override ``get_props`` to return form
    data. POST handlers should mutate state and return the updated props
    or a redirect via ``X-Inertia-Location``.
    """

    def post(self, request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
        """Default POST handler — subclasses override for form submissions."""
        return super().post(request, *args, **kwargs)


class InertiaRedirectMixin:
    """Mixin for Inertia responses that redirect client-side.

    Sets the ``X-Inertia-Location`` header so the Inertia client performs
    a client-side navigation instead of a full page reload.
    """

    def redirect_response(
        self, location: str, status: int = 302
    ) -> JsonResponse:
        """Return a JSON response with ``X-Inertia-Location`` set."""
        response = JsonResponse({"redirect": location}, status=status)
        response["X-Inertia-Location"] = location
        response["X-Inertia"] = "true"
        response["Vary"] = "X-Inertia"
        return response


def inertia_render(
    request: HttpRequest,
    component: str,
    props: dict[str, Any] | None = None,
    *,
    version: str = "1",
    status: int = 200,
) -> JsonResponse:
    """Render an Inertia JSON response.

    Response shape::

        {
          "component": "Dashboard",
          "props": { ...shared + view props... },
          "version": "1"
    }

    Sets ``X-Inertia: true`` and ``Vary: X-Inertia`` so the Inertia client
    recognises the response and caches correctly.
    """
    response_data: dict[str, Any] = {
        "component": component,
        "props": props or {},
        "version": version,
    }
    response = JsonResponse(response_data, status=status)
    response["X-Inertia"] = "true"
    response["Vary"] = "X-Inertia"
    return response
