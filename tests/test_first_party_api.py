"""Tests for first-party Django-native API router (PL-170)."""

from __future__ import annotations

import json

from django.test import RequestFactory
from django.urls.resolvers import URLResolver, RoutePattern

from django_fusion.plugins.apis.router import ApiError, ApiRouter


def _make_resolver(patterns):
    return URLResolver(RoutePattern(""), patterns)


class TestApiRouterRegistration:
    def test_registers_routes(self):
        router = ApiRouter(prefix="api")

        @router.get("items/", name="items-list")
        def list_items(request, **kwargs):
            return {"items": []}

        assert len(router.routes) == 1
        assert router.routes[0].method == "GET"
        assert router.routes[0].path == "api/items/"
        assert router.routes[0].name == "items-list"

    def test_urlpatterns_dispatch_get(self):
        router = ApiRouter(prefix="api")

        @router.get("ping/", name="ping")
        def ping(request, **kwargs):
            return {"pong": True}

        resolver = _make_resolver(router.as_urlpatterns())
        rf = RequestFactory()
        request = rf.get("/api/ping/")
        match = resolver.resolve("api/ping/")
        response = match.func(request, **match.kwargs)
        assert response.status_code == 200
        assert json.loads(response.content) == {"pong": True}

    def test_urlpatterns_dispatch_post_json_body(self):
        router = ApiRouter(prefix="api")

        @router.post("items/", name="items-create")
        def create(request, payload=None, **kwargs):
            return {"created": payload}

        resolver = _make_resolver(router.as_urlpatterns())
        rf = RequestFactory()
        request = rf.post("/api/items/", data=json.dumps({"name": "x"}), content_type="application/json")
        match = resolver.resolve("api/items/")
        response = match.func(request, **match.kwargs)
        assert response.status_code == 200
        assert json.loads(response.content) == {"created": {"name": "x"}}

    def test_method_not_allowed(self):
        router = ApiRouter(prefix="api")

        @router.get("only-get/", name="only-get")
        def only_get(request, **kwargs):
            return {"ok": True}

        resolver = _make_resolver(router.as_urlpatterns())
        rf = RequestFactory()
        request = rf.post("/api/only-get/")
        match = resolver.resolve("api/only-get/")
        response = match.func(request, **match.kwargs)
        assert response.status_code == 405
        data = json.loads(response.content)
        assert data["error"] == "method_not_allowed"

    def test_invalid_json_returns_400(self):
        router = ApiRouter(prefix="api")

        @router.post("items/", name="items-create")
        def create(request, payload=None, **kwargs):
            return payload

        resolver = _make_resolver(router.as_urlpatterns())
        rf = RequestFactory()
        request = rf.post("/api/items/", data="{bad", content_type="application/json")
        match = resolver.resolve("api/items/")
        response = match.func(request, **match.kwargs)
        assert response.status_code == 400
        data = json.loads(response.content)
        assert data["error"] == "validation_error"
        assert "body" in data["errors"]

    def test_api_error_mapping(self):
        router = ApiRouter(prefix="api")

        @router.get("boom/", name="boom")
        def boom(request, **kwargs):
            raise ApiError("nope", status=422, errors={"field": "bad"})

        resolver = _make_resolver(router.as_urlpatterns())
        rf = RequestFactory()
        request = rf.get("/api/boom/")
        match = resolver.resolve("api/boom/")
        response = match.func(request, **match.kwargs)
        assert response.status_code == 422
        data = json.loads(response.content)
        assert data["message"] == "nope"
        assert data["errors"]["field"] == "bad"

    def test_path_params_passed(self):
        router = ApiRouter()

        @router.get("items/<int:pk>/", name="item-detail")
        def detail(request, params=None, **kwargs):
            return {"pk": params.get("pk")}

        resolver = _make_resolver(router.as_urlpatterns())
        rf = RequestFactory()
        request = rf.get("/items/42/")
        match = resolver.resolve("items/42/")
        response = match.func(request, **match.kwargs)
        assert response.status_code == 200
        assert json.loads(response.content) == {"pk": 42}

    def test_query_params_passed(self):
        router = ApiRouter()

        @router.get("items/", name="items")
        def items(request, query=None, **kwargs):
            return {"q": query.get("q")}

        resolver = _make_resolver(router.as_urlpatterns())
        rf = RequestFactory()
        request = rf.get("/items/?q=hello")
        match = resolver.resolve("items/")
        response = match.func(request, **match.kwargs)
        assert json.loads(response.content) == {"q": "hello"}

    def test_auth_hook_rejects(self):
        router = ApiRouter()

        def require_auth(request):
            return False

        @router.get("secret/", name="secret", auth=require_auth)
        def secret(request, **kwargs):
            return {"ok": True}

        resolver = _make_resolver(router.as_urlpatterns())
        rf = RequestFactory()
        request = rf.get("/secret/")
        match = resolver.resolve("secret/")
        response = match.func(request, **match.kwargs)
        assert response.status_code == 403
        assert json.loads(response.content)["error"] == "permission_denied"