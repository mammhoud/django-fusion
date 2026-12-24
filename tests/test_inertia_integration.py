"""Inertia integration tests.

Covers the Inertia.js adapter: ``InertiaView``, base classes,
``inertia_render``, ``HandleInertiaRequests`` middleware shared props,
``inertia_view`` decorator, and ``InertiaClient`` contract.

Skips gracefully when optional dependencies are missing.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.http import HttpRequest

from django_fusion.integrations.inertia.views import (
    InertiaAuthMixin,
    InertiaDashboardView,
    InertiaFormView,
    InertiaListView,
    InertiaRedirectMixin,
    InertiaView,
    inertia_render,
)
from django_fusion.integrations.inertia.middleware import HandleInertiaRequests
from django_fusion.integrations.inertia.client import InertiaClient


# -- helper views -----------------------------------------------------------

class _DashboardView(InertiaDashboardView):
    """Concrete dashboard view for testing."""

    def get_props(self, request: HttpRequest) -> dict[str, Any]:
        return {"stats": [{"label": "users", "value": 42}]}


class _AuthDashboardView(InertiaDashboardView):
    require_auth = True


class _ListView(InertiaListView):
    component = "ProductList"

    def get_props(self, request: HttpRequest) -> dict[str, Any]:
        return {"items": [{"id": 1, "name": "Widget"}]}


class _FormView(InertiaFormView, InertiaRedirectMixin):
    component = "Settings"

    def get_props(self, request: HttpRequest) -> dict[str, Any]:
        return {"form": {"email": "a@b.c"}}

    def post(self, request: HttpRequest, *args: Any, **kwargs: Any):
        return self.redirect_response("/settings/saved")


def _json(response) -> dict:
    return json.loads(response.content)


# -- InertiaView -----------------------------------------------------------


def test_inertia_view_returns_json_with_component_and_props(rf):
    request = rf.get("/app/dashboard/")
    request.user = type("U", (), {"is_authenticated": False})()
    request.session = {}

    response = _DashboardView.as_view()(request)

    assert response["X-Inertia"] == "true"
    assert response["Vary"] == "X-Inertia"
    data = _json(response)
    assert data["component"] == "Dashboard"
    assert data["props"]["stats"] == [{"label": "users", "value": 42}]
    assert data["props"]["appName"] == "Custom Platforms"


def test_inertia_view_component_required():
    """InertiaView without a component raises ValueError."""

    class NoComponent(InertiaView):
        pass

    view = NoComponent()
    with pytest.raises(ValueError, match="must define a `component` attribute"):
        view.get_component(HttpRequest())


def test_inertia_view_get_props_default_empty(rf):
    """get_props() returns {} by default."""
    view = InertiaView()
    view.component = "Test"
    request = rf.get("/")
    assert view.get_props(request) == {}


def test_inertia_view_version_default(rf):
    """get_version() returns the INERTIA_ASSET_VERSION setting."""
    view = InertiaView()
    view.component = "Test"
    request = rf.get("/")
    assert view.get_version(request) == "1"


# -- InertiaAuthMixin -------------------------------------------------------


def test_inertia_auth_mixin_allows_authenticated(rf):
    """Authenticated users pass through without redirect."""
    request = rf.get("/app/dashboard/")
    request.user = type("U", (), {"is_authenticated": True})()
    mixin = InertiaAuthMixin()
    assert mixin.check_auth(request) is None


def test_inertia_auth_mixin_redirects_unauthenticated(rf):
    """Unauthenticated users get a redirect response."""
    request = rf.get("/app/dashboard/")
    request.user = type("U", (), {"is_authenticated": False})()
    mixin = InertiaAuthMixin()
    mixin.require_auth = True
    response = mixin.check_auth(request)
    assert response is not None
    assert response.status_code == 302
    assert response["Location"] == "/login/"


def test_auth_dashboard_view_redirects_unauthenticated(rf):
    """InertiaDashboardView with require_auth redirects unauthenticated users."""
    request = rf.get("/app/dashboard/")
    request.user = type("U", (), {"is_authenticated": False})()
    request.session = {}
    response = _AuthDashboardView.as_view()(request)
    assert response.status_code == 302


# -- InertiaListView / InertiaFormView -------------------------------------


def test_inertia_list_view(rf):
    """InertiaListView renders list component with items."""
    request = rf.get("/app/products/")
    request.user = type("U", (), {"is_authenticated": False})()
    request.session = {}

    response = _ListView.as_view()(request)
    data = _json(response)
    assert data["component"] == "ProductList"
    assert data["props"]["items"] == [{"id": 1, "name": "Widget"}]


def test_inertia_form_view_post_redirect(rf):
    """InertiaFormView.post() returns redirect via X-Inertia-Location."""
    request = rf.post("/app/settings/")
    request.user = type("U", (), {"is_authenticated": False})()
    request.session = {}

    response = _FormView.as_view()(request)
    assert response["X-Inertia-Location"] == "/settings/saved"
    assert response["X-Inertia"] == "true"


# -- InertiaRedirectMixin ---------------------------------------------------


def test_inertia_redirect_mixin_sets_location_header():
    """InertiaRedirectMixin.redirect_response() sets X-Inertia-Location."""

    class RedirectView(InertiaRedirectMixin):
        pass

    mixin = RedirectView()
    response = mixin.redirect_response("/dashboard/saved")
    assert response["X-Inertia-Location"] == "/dashboard/saved"
    assert response["X-Inertia"] == "true"
    assert response["Vary"] == "X-Inertia"
    assert _json(response) == {"redirect": "/dashboard/saved"}


# -- inertia_render helper --------------------------------------------------


def test_inertia_render_sets_headers_and_shape(rf):
    """inertia_render() returns JsonResponse with Inertia shape + headers."""
    request = rf.get("/")
    response = inertia_render(request, "Welcome", {"msg": "hi"})
    assert response["X-Inertia"] == "true"
    assert response["Vary"] == "X-Inertia"
    data = _json(response)
    assert data["component"] == "Welcome"
    assert data["props"]["msg"] == "hi"
    assert data["version"] == "1"


def test_inertia_render_custom_version_and_status(rf):
    """inertia_render() accepts custom version and status."""
    request = rf.get("/")
    response = inertia_render(request, "Welcome", {}, version="2", status=201)
    assert response.status_code == 201
    assert _json(response)["version"] == "2"


# -- HandleInertiaRequests shared props ------------------------------------


def test_handle_inertia_requests_shared_props(rf):
    """get_shared_props() returns all shared keys."""
    request = rf.get("/")
    request.user = type(
        "U",
        (),
        {
            "is_authenticated": True,
            "pk": 1,
            "username": "alice",
            "email": "a@b.c",
            "is_staff": False,
            "is_superuser": False,
        },
    )()
    request.session = {"status": "saved"}

    props = HandleInertiaRequests.get_shared_props(request)
    assert props["appName"] == "Custom Platforms"
    assert props["authUser"]["id"] == 1
    assert props["authUser"]["username"] == "alice"
    assert props["flashStatus"] == "saved"
    assert props["version"] == "1"


def test_handle_inertia_requests_shared_props_unauthenticated(rf):
    """get_shared_props() returns authUser=None for unauthenticated users."""
    request = rf.get("/")
    request.user = type("U", (), {"is_authenticated": False})()
    request.session = {}

    props = HandleInertiaRequests.get_shared_props(request)
    assert props["authUser"] is None
    assert props["flashStatus"] is None


# -- InertiaClient contract -------------------------------------------------


def test_inertia_client_component_path():
    """InertiaClient.component_path() returns conventional TSX path."""
    assert InertiaClient.component_path("Dashboard") == "src/components/pages/Dashboard.tsx"


def test_inertia_client_shared_props_keys():
    """InertiaClient.shared_props_keys() returns all shared prop keys."""
    keys = InertiaClient.shared_props_keys()
    assert "appName" in keys
    assert "authUser" in keys
    assert "flashStatus" in keys
    assert "csrfToken" in keys
    assert "version" in keys


# -- inertia_view decorator -------------------------------------------------


def test_inertia_view_decorator_renders_inertia_json(rf):
    """inertia_view() decorator returns Inertia JSON response."""

    from django_fusion.routes.rendering.decorators import inertia_view

    @inertia_view(component="Dashboard")
    def my_view(request):
        return {"stats": [{"label": "n", "value": 1}]}

    request = rf.get("/")
    request.user = type("U", (), {"is_authenticated": False})()
    request.session = {}

    response = my_view(request)
    assert response["X-Inertia"] == "true"
    data = _json(response)
    assert data["component"] == "Dashboard"
    assert data["props"]["stats"] == [{"label": "n", "value": 1}]


def test_inertia_view_decorator_require_auth(rf):
    """inertia_view() decorator redirects unauthenticated users when require_auth=True."""

    from django_fusion.routes.rendering.decorators import inertia_view

    @inertia_view(component="Dashboard", require_auth=True)
    def my_view(request):
        return {}

    request = rf.get("/")
    request.user = type("U", (), {"is_authenticated": False})()
    request.session = {}

    response = my_view(request)
    assert response.status_code == 302
