"""API parity tests for Django-native auth/permissions/OpenAPI/pagination (PL-171)."""

from __future__ import annotations

import json

import pytest
from django.test import RequestFactory
from django.urls.resolvers import URLResolver, RoutePattern

from django_fusion.plugins.apis.auth import (
    ApiPermissionError,
    DjangoPermissionAdapter,
)
from django_fusion.plugins.apis.openapi import OpenAPISpec, spec_from_router
from django_fusion.plugins.apis.router import ApiRouter


def _resolver(router: ApiRouter):
    return URLResolver(RoutePattern(""), router.as_urlpatterns())


class TestAuthAndPermissions:
    def test_unauthenticated_rejected_by_permission_adapter(self):
        adapter = DjangoPermissionAdapter(permissions=("myapp.view_item",), require_authenticated=True)
        rf = RequestFactory()
        request = rf.get("/items/")

        class Anon:
            is_authenticated = False

            def has_perm(self, perm, obj=None):
                return False

        request.user = Anon()
        with pytest.raises(ApiPermissionError, match="Authentication required"):
            adapter.check(request)

    def test_forbidden_rejected_by_permission_adapter(self):
        adapter = DjangoPermissionAdapter(permissions=("myapp.change_item",), require_authenticated=True)
        rf = RequestFactory()
        request = rf.get("/items/")

        class User:
            is_authenticated = True

            def has_perm(self, perm, obj=None):
                return False

        request.user = User()
        with pytest.raises(ApiPermissionError, match="Permission denied"):
            adapter.check(request)

    def test_object_level_permission_check(self):
        adapter = DjangoPermissionAdapter(permissions=("myapp.change_item",), require_authenticated=True)
        rf = RequestFactory()
        request = rf.get("/items/1/")

        class User:
            is_authenticated = True

            def has_perm(self, perm, obj=None):
                return perm == "myapp.change_item" and getattr(obj, "pk", None) == 1

        request.user = User()
        adapter.check(request, obj=type("Obj", (), {"pk": 1})())
        with pytest.raises(ApiPermissionError):
            adapter.check(request, obj=type("Obj", (), {"pk": 2})())

    def test_router_auth_hook_returns_403(self):
        router = ApiRouter()

        def deny(request):
            return False

        @router.get("secret/", name="secret", auth=deny)
        def secret(request, **kwargs):
            return {"ok": True}

        resolver = _resolver(router)
        request = RequestFactory().get("/secret/")
        match = resolver.resolve("secret/")
        response = match.func(request, **match.kwargs)
        assert response.status_code == 403
        assert json.loads(response.content)["error"] == "permission_denied"


class TestValidationAndCrud:
    def test_invalid_json_returns_structured_400(self):
        router = ApiRouter()

        @router.post("items/", name="items-create")
        def create(request, payload=None, **kwargs):
            return payload

        resolver = _resolver(router)
        request = RequestFactory().post("/items/", data="{bad", content_type="application/json")
        match = resolver.resolve("items/")
        response = match.func(request, **match.kwargs)
        assert response.status_code == 400
        data = json.loads(response.content)
        assert data["error"] == "validation_error"
        assert "body" in data["errors"]

    def test_crud_dispatch(self):
        router = ApiRouter()
        store: dict[int, dict] = {1: {"id": 1, "name": "a"}}

        @router.get("items/", name="items-list")
        def list_items(request, **kwargs):
            return {"results": list(store.values())}

        @router.post("items/", name="items-create")
        def create_item(request, payload=None, **kwargs):
            item = {"id": 2, **(payload or {})}
            store[item["id"]] = item
            return item

        @router.get("items/<int:pk>/", name="items-detail")
        def get_item(request, params=None, **kwargs):
            return store[int(params["pk"])]

        resolver = _resolver(router)
        rf = RequestFactory()

        match = resolver.resolve("items/")
        resp = match.func(rf.get("/items/"), **match.kwargs)
        assert resp.status_code == 200
        assert json.loads(resp.content)["results"][0]["id"] == 1

        match = resolver.resolve("items/")
        resp = match.func(rf.post("/items/", data=json.dumps({"name": "b"}), content_type="application/json"), **match.kwargs)
        assert json.loads(resp.content)["name"] == "b"

        match = resolver.resolve("items/2/")
        resp = match.func(rf.get("/items/2/"), **match.kwargs)
        assert json.loads(resp.content)["id"] == 2


class TestOpenApiParity:
    def test_spec_from_router_generates_paths(self):
        router = ApiRouter(prefix="api")

        @router.get("items/", name="items_list", tags=["items"], summary="List items")
        def list_items(request, **kwargs):
            return []

        @router.get("items/<int:pk>/", name="items_detail", tags=["items"])
        def detail(request, params=None, **kwargs):
            return {}

        spec = spec_from_router(router, title="Test API", version="1.2.3")
        doc = spec.as_dict()
        assert doc["openapi"] == "3.1.0"
        assert doc["info"]["title"] == "Test API"
        assert "/api/items/" in doc["paths"]
        assert "get" in doc["paths"]["/api/items/"]
        assert doc["paths"]["/api/items/"]["get"]["summary"] == "List items"
        detail_op = doc["paths"]["/api/items/{pk}/"]["get"]
        assert any(p["name"] == "pk" and p["in"] == "path" for p in detail_op["parameters"])
        assert "400" in detail_op["responses"]
        assert "403" in detail_op["responses"]

    def test_openapi_spec_json_response_helper(self):
        resp = OpenAPISpec.json_response("OK", {"type": "object"})
        assert resp["description"] == "OK"
        assert resp["content"]["application/json"]["schema"]["type"] == "object"


class TestPaginationBoundaries:
    def test_page_size_clamped(self):
        # Use the existing viewset pagination helper logic via a small harness
        from django_fusion.plugins.apis.viewsets import FusionApiViewset

        class V(FusionApiViewset):
            page_size = 10
            max_page_size = 50

        rf = RequestFactory()
        request = rf.get("/items/?limit=999&page=1")
        v = V()
        page = v._page(request)
        assert page["limit"] == 50
        assert page["page"] == 1
        assert page["offset"] == 0

    def test_offset_takes_precedence_over_page(self):
        from django_fusion.plugins.apis.viewsets import FusionApiViewset

        class V(FusionApiViewset):
            page_size = 10
            max_page_size = 100

        rf = RequestFactory()
        request = rf.get("/items/?limit=10&page=5&offset=20")
        v = V()
        page = v._page(request)
        assert page["offset"] == 20
        assert page["limit"] == 10

    def test_invalid_pagination_falls_back(self):
        from django_fusion.plugins.apis.viewsets import FusionApiViewset

        class V(FusionApiViewset):
            page_size = 25
            max_page_size = 100

        rf = RequestFactory()
        request = rf.get("/items/?limit=bad&page=bad&offset=bad")
        v = V()
        page = v._page(request)
        assert page["limit"] == 25
        assert page["page"] == 1
        assert page["offset"] == 0
