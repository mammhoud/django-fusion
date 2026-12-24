"""Tests for ``FusionApiViewset`` and ``FusionSetupRedirectMiddleware``.

Covers:

- Settings-driven viewset resolution + ``mount_api_viewsets`` URL patterns.
- Declarative viewset CRUD against a real model (``auth.Group``) with
  tenant scoping disabled.
- Permission classes (IsAuthenticated, DjangoModelPermissions, DjangoObjectPermissions).
- ``FusionSetupRedirectMiddleware`` app-name resolution, predicate
  evaluation, redirect + loop-guard + exclude handling.

Run with::

    cd libs/django-fusion && uv run pytest tests/test_apis_viewsets_and_setup.py -v
"""

from __future__ import annotations

import itertools
import json
from types import SimpleNamespace
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseRedirect
from django.test import RequestFactory, override_settings
from django_fusion.core.middlewares.setup import FusionSetupRedirectMiddleware
from django_fusion.plugins.apis.viewsets import (
    DjangoModelPermissions,
    DjangoObjectPermissions,
    FusionApiViewset,
    IsAuthenticated,
    get_api_viewset,
    mount_api_viewsets,
    register_api_viewset,
)

pytestmark = pytest.mark.django_db(transaction=True)

_counter = itertools.count()


def _uid(name: str) -> str:
    return f"{name}_{next(_counter)}"


# ---------------------------------------------------------------------------
# Viewset: settings-driven model config + mount
# ---------------------------------------------------------------------------


class TestViewsetRegistry:
    def test_mount_registered_programmatic(self) -> None:
        slug = _uid("groups")
        viewset = type("GroupApiViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
        })
        register_api_viewset(slug, viewset)
        patterns = mount_api_viewsets(prefix="api/")
        names = {p.name for p in patterns if slug in (p.name or "")}
        assert f"fusion_api_{slug}_list" in names
        assert f"fusion_api_{slug}_detail" in names

    @override_settings(FUSION_API_VIEWSETS={
        "settings_groups": {
            "model": "auth.Group",
            "read_fields": ["id", "name"],
            "write_fields": ["name"],
            "required_fields": ["name"],
        }
    })
    def test_settings_driven_resolution(self) -> None:
        viewset = get_api_viewset("settings_groups")
        assert viewset is not None
        assert viewset.model is Group
        assert viewset.read_fields == ("id", "name")
        assert viewset.tenant_field == "workspace_id"  # default retained


class TestViewsetCrud:
    def test_crud_round_trip(self, rf: RequestFactory) -> None:
        viewset = type("GroupApiViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
        })()

        create = viewset.post(
            rf.post("/", data='{"name": "ops"}', content_type="application/json")
        )
        assert create.status_code == 201
        group_id = Group.objects.get(name="ops").id

        listing = viewset.get(rf.get("/"))
        assert listing.status_code == 200
        payload = json.loads(listing.content)
        rows = payload["data"]["data"]["results"]
        assert any(row["name"] == "ops" for row in rows)

        patch = viewset.patch(
            rf.patch(f"/{group_id}/", data='{"name": "revops"}', content_type="application/json"),
            pk=group_id,
        )
        assert patch.status_code == 200
        assert Group.objects.get(id=group_id).name == "revops"

        delete = viewset.delete(rf.delete(f"/{group_id}/"), pk=group_id)
        assert delete.status_code == 200
        assert not Group.objects.filter(id=group_id).exists()

    def test_create_requires_fields(self, rf: RequestFactory) -> None:
        viewset = type("GroupApiViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
        })()
        response = viewset.post(
            rf.post("/", data="{}", content_type="application/json")
        )
        assert response.status_code == 400


# ---------------------------------------------------------------------------
# Setup redirect middleware
# ---------------------------------------------------------------------------


def _resolver(app_name: str | None, viewset_app: str | None = None) -> Any:
    url_name = SimpleNamespace(extra={})
    if viewset_app:
        url_name.extra["app"] = SimpleNamespace(app_name=viewset_app)
    return SimpleNamespace(url_name=url_name, app_name=app_name, namespace=None)


class TestSetupRedirectMiddleware:
    def _mw(self) -> FusionSetupRedirectMiddleware:
        return FusionSetupRedirectMiddleware(lambda r: HttpResponse("OK"))

    def test_resolve_app_name_from_extra(self) -> None:
        request = SimpleNamespace(resolver_match=_resolver(None, viewset_app="loop_crm"))
        assert self._mw().resolve_app_name(request) == "loop_crm"

    def test_resolve_app_name_fallback(self) -> None:
        request = SimpleNamespace(resolver_match=_resolver("loop_crm"))
        assert self._mw().resolve_app_name(request) == "loop_crm"

    def test_evaluate_predicate_forms(self) -> None:
        mw = self._mw()
        assert mw.evaluate_predicate(lambda r: True, None) is True
        assert mw.evaluate_predicate(False, None) is False
        assert mw.evaluate_predicate(None, None) is False

    @override_settings(FUSION_SETUP_REDIRECTS={
        "loop_crm": {"predicate": True, "url": "/setup/"}
    })
    def test_redirect_when_unconfigured(self) -> None:
        request = SimpleNamespace(
            resolver_match=_resolver(None, viewset_app="loop_crm"),
            path="/crm/",
        )
        result = self._mw().process_view(request, lambda r: None, [], {})
        assert isinstance(result, HttpResponseRedirect)
        assert result["Location"] == "/setup/"

    @override_settings(FUSION_SETUP_REDIRECTS={
        "loop_crm": {"predicate": True, "url": "/setup/"}
    })
    def test_loop_guard_no_redirect_on_setup_url(self) -> None:
        request = SimpleNamespace(
            resolver_match=_resolver(None, viewset_app="loop_crm"),
            path="/setup/",
        )
        assert self._mw().process_view(request, lambda r: None, [], {}) is None

    @override_settings(FUSION_SETUP_REDIRECTS={
        "loop_crm": {"predicate": True, "url": "/setup/", "exclude": ["/api/"]}
    })
    def test_excluded_path_not_redirected(self) -> None:
        request = SimpleNamespace(
            resolver_match=_resolver(None, viewset_app="loop_crm"),
            path="/api/v1/companies/",
        )
        assert self._mw().process_view(request, lambda r: None, [], {}) is None


# ---------------------------------------------------------------------------
# Permission classes
# ---------------------------------------------------------------------------


class TestIsAuthenticatedPermission:
    def test_allows_authenticated_user(self, rf: RequestFactory) -> None:
        user = get_user_model().objects.create_user(username="testuser", password="pass")
        request = rf.get("/")
        request.user = user

        perm = IsAuthenticated()
        assert perm.has_permission(request, None) is True
        assert perm.has_object_permission(request, None, None) is True

    def test_denies_anonymous_user(self, rf: RequestFactory) -> None:
        from django.contrib.auth.models import AnonymousUser

        request = rf.get("/")
        request.user = AnonymousUser()

        perm = IsAuthenticated()
        assert perm.has_permission(request, None) is False
        assert perm.has_object_permission(request, None, None) is False


class TestDjangoModelPermissions:
    def setup_method(self) -> None:
        self.user = get_user_model().objects.create_user(username="permuser", password="pass")
        self.group = Group.objects.create(name="test_group")
        self.content_type = ContentType.objects.get_for_model(Group)

    def _grant_perm(self, codename: str) -> None:
        perm = Permission.objects.get(codename=codename, content_type=self.content_type)
        self.user.user_permissions.add(perm)

    def test_allows_with_required_permission(self, rf: RequestFactory) -> None:
        self._grant_perm("view_group")
        request = rf.get("/")
        request.user = self.user

        view = SimpleNamespace(model=Group)
        perm = DjangoModelPermissions()
        assert perm.has_permission(request, view) is True

    def test_denies_without_required_permission(self, rf: RequestFactory) -> None:
        request = rf.get("/")
        request.user = self.user

        view = SimpleNamespace(model=Group)
        perm = DjangoModelPermissions()
        assert perm.has_permission(request, view) is False

    def test_post_requires_add_permission(self, rf: RequestFactory) -> None:
        self._grant_perm("add_group")
        request = rf.post("/", data="{}", content_type="application/json")
        request.user = self.user

        view = SimpleNamespace(model=Group)
        perm = DjangoModelPermissions()
        assert perm.has_permission(request, view) is True

    def test_patch_requires_change_permission(self, rf: RequestFactory) -> None:
        self._grant_perm("change_group")
        request = rf.patch("/", data="{}", content_type="application/json")
        request.user = self.user

        view = SimpleNamespace(model=Group)
        perm = DjangoModelPermissions()
        assert perm.has_permission(request, view) is True

    def test_delete_requires_delete_permission(self, rf: RequestFactory) -> None:
        self._grant_perm("delete_group")
        request = rf.delete("/")
        request.user = self.user

        view = SimpleNamespace(model=Group)
        perm = DjangoModelPermissions()
        assert perm.has_permission(request, view) is True

    def test_object_permission_delegates_to_has_perms(self, rf: RequestFactory) -> None:
        self._grant_perm("change_group")
        request = rf.patch("/", data="{}", content_type="application/json")
        request.user = self.user

        view = SimpleNamespace(model=Group)
        obj = self.group
        perm = DjangoModelPermissions()

        # DjangoModelPermissions.has_object_permission delegates to
        # request.user.has_perms(perms, obj)
        assert perm.has_object_permission(request, view, obj) == request.user.has_perms(
            ["auth.change_group"], obj
        )


class TestDjangoObjectPermissions:
    def setup_method(self) -> None:
        self.user = get_user_model().objects.create_user(username="objpermuser", password="pass")
        self.group = Group.objects.create(name="test_group_obj")
        self.content_type = ContentType.objects.get_for_model(Group)

    def _grant_perm(self, codename: str) -> None:
        perm = Permission.objects.get(codename=codename, content_type=self.content_type)
        self.user.user_permissions.add(perm)

    def test_list_view_falls_back_to_model_permissions(self, rf: RequestFactory) -> None:
        self._grant_perm("view_group")
        request = rf.get("/")
        request.user = self.user

        view = SimpleNamespace(model=Group, kwargs={})
        perm = DjangoObjectPermissions()
        assert perm.has_permission(request, view) is True

    def test_detail_view_uses_object_permissions(self, rf: RequestFactory) -> None:
        self._grant_perm("view_group")
        request = rf.get("/")
        request.user = self.user

        view = SimpleNamespace(model=Group, kwargs={"pk": self.group.pk}, lookup_field="pk")
        perm = DjangoObjectPermissions()

        # DjangoObjectPermissions.has_object_permission delegates to
        # request.user.has_perms(perms, obj)
        assert perm.has_object_permission(request, view, self.group) == self.user.has_perms(
            ["auth.view_group"], self.group
        )


class TestFusionApiViewsetPermissions:
    def test_check_permissions_allows_when_no_permission_classes(self, rf: RequestFactory) -> None:
        user = get_user_model().objects.create_user(username="noperm", password="pass")
        request = rf.get("/")
        request.user = user

        viewset = type("TestViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
            "permission_classes": (),
        })()
        viewset.request = request
        viewset.kwargs = {}

        # Should not raise
        viewset.check_permissions(request)
        viewset.check_permissions(request, obj=Group.objects.create(name="test"))

    def test_check_permissions_denies_when_permission_class_denies(self, rf: RequestFactory) -> None:
        from django.contrib.auth.models import AnonymousUser

        request = rf.get("/")
        request.user = AnonymousUser()

        viewset = type("TestViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
            "permission_classes": (IsAuthenticated,),
        })()
        viewset.request = request
        viewset.kwargs = {}

        with pytest.raises(PermissionDenied):
            viewset.check_permissions(request)

    def test_get_list_denies_without_permission(self, rf: RequestFactory) -> None:
        from django.contrib.auth.models import AnonymousUser

        request = rf.get("/")
        request.user = AnonymousUser()

        viewset = type("TestViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
            "permission_classes": (IsAuthenticated,),
        })()

        response = viewset.get(request)
        assert response.status_code == 403

    def test_get_list_allows_with_permission(self, rf: RequestFactory) -> None:
        user = get_user_model().objects.create_user(username="withperm", password="pass")
        request = rf.get("/")
        request.user = user

        viewset = type("TestViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
            "permission_classes": (IsAuthenticated,),
        })()

        response = viewset.get(request)
        assert response.status_code == 200

    def test_get_detail_denies_without_object_permission(self, rf: RequestFactory) -> None:
        from django.contrib.auth.models import AnonymousUser

        group = Group.objects.create(name="detail_test")
        request = rf.get("/")
        request.user = AnonymousUser()

        viewset = type("TestViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
            "permission_classes": (IsAuthenticated,),
        })()

        response = viewset.get(request, pk=group.pk)
        assert response.status_code == 403

    def test_get_detail_allows_with_object_permission(self, rf: RequestFactory) -> None:
        user = get_user_model().objects.create_user(username="detailperm", password="pass")
        group = Group.objects.create(name="detail_test")
        request = rf.get("/")
        request.user = user

        viewset = type("TestViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
            "permission_classes": (IsAuthenticated,),
        })()

        response = viewset.get(request, pk=group.pk)
        assert response.status_code == 200

    def test_post_denies_without_permission(self, rf: RequestFactory) -> None:
        from django.contrib.auth.models import AnonymousUser

        request = rf.post("/", data='{"name": "new"}', content_type="application/json")
        request.user = AnonymousUser()

        viewset = type("TestViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
            "permission_classes": (IsAuthenticated,),
        })()

        response = viewset.post(request)
        assert response.status_code == 403

    def test_post_allows_with_permission(self, rf: RequestFactory) -> None:
        user = get_user_model().objects.create_user(username="postperm", password="pass")
        request = rf.post("/", data='{"name": "new_group"}', content_type="application/json")
        request.user = user

        viewset = type("TestViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
            "permission_classes": (IsAuthenticated,),
        })()

        response = viewset.post(request)
        assert response.status_code == 201

    def test_patch_denies_without_object_permission(self, rf: RequestFactory) -> None:
        from django.contrib.auth.models import AnonymousUser

        group = Group.objects.create(name="patch_test")
        request = rf.patch(f"/{group.pk}/", data='{"name": "updated"}', content_type="application/json")
        request.user = AnonymousUser()

        viewset = type("TestViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
            "permission_classes": (IsAuthenticated,),
        })()

        response = viewset.patch(request, pk=group.pk)
        assert response.status_code == 403

    def test_delete_denies_without_object_permission(self, rf: RequestFactory) -> None:
        from django.contrib.auth.models import AnonymousUser

        group = Group.objects.create(name="delete_test")
        request = rf.delete(f"/{group.pk}/")
        request.user = AnonymousUser()

        viewset = type("TestViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
            "permission_classes": (IsAuthenticated,),
        })()

        response = viewset.delete(request, pk=group.pk)
        assert response.status_code == 403

    def test_django_model_permissions_integration(self, rf: RequestFactory) -> None:
        user = get_user_model().objects.create_user(username="djangoperm", password="pass")
        # Grant view permission
        content_type = ContentType.objects.get_for_model(Group)
        perm = Permission.objects.get(codename="view_group", content_type=content_type)
        user.user_permissions.add(perm)

        request = rf.get("/")
        request.user = user

        viewset = type("TestViewset", (FusionApiViewset,), {
            "model": Group,
            "read_fields": ("id", "name"),
            "write_fields": ("name",),
            "required_fields": ("name",),
            "tenant_field": None,
            "fusion_render_first": False,
            "permission_classes": (DjangoModelPermissions,),
        })()

        response = viewset.get(request)
        assert response.status_code == 200
