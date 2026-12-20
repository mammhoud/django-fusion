"""Tests for registered server action reader/dispatch (PL-177)."""

from __future__ import annotations

import json

import pytest
from django import forms
from django.http import QueryDict
from django.test import RequestFactory

from django_fusion.routes.actions import (
    ActionMethodNotAllowedError,
    ActionNotFoundError,
    ActionRegistry,
    dispatch_action,
)
from django_fusion.routes.contracts import ActionSpec


class ItemForm(forms.Form):
    name = forms.CharField(max_length=50)


def _make_user(allowed: bool = True, authenticated: bool = True):
    class User:
        is_authenticated = authenticated

        def has_perm(self, perm, obj=None):
            return allowed

    return User()


def _registry():
    reg = ActionRegistry()
    reg.register(
        ActionSpec(name="items.create", methods=frozenset({"POST"}), permission="app.add_item"),
        lambda request, payload=None, action=None: {"ok": True, "got": payload.get("name")},
        form_class=ItemForm,
    )
    return reg


def test_success():
    reg = _registry()
    rf = RequestFactory()
    post = QueryDict("name=hello")
    request = rf.post("/action/", data=post)
    request.user = _make_user()
    request.COOKIES["csrftoken"] = "abc"
    request.META["CSRF_COOKIE"] = "abc"
    request.META["HTTP_X_CSRFTOKEN"] = "abc"
    resp = dispatch_action(request, "items.create", registry=reg)
    assert resp.status_code == 200
    data = json.loads(resp.content)
    assert data["ok"] is True
    assert data["got"] == "hello"


def test_validation_failure():
    reg = _registry()
    rf = RequestFactory()
    post = QueryDict("name=")
    request = rf.post("/action/", data=post)
    request.user = _make_user()
    request.META["CSRF_COOKIE"] = "abc"
    request.META["HTTP_X_CSRFTOKEN"] = "abc"
    resp = dispatch_action(request, "items.create", registry=reg)
    assert resp.status_code == 400
    data = json.loads(resp.content)
    assert data["error"] == "validation_error"
    assert "name" in data["errors"]


def test_permission_denied():
    reg = _registry()
    rf = RequestFactory()
    request = rf.post("/action/", data=QueryDict("name=x"))
    request.user = _make_user(allowed=False)
    request.META["CSRF_COOKIE"] = "abc"
    request.META["HTTP_X_CSRFTOKEN"] = "abc"
    resp = dispatch_action(request, "items.create", registry=reg)
    assert resp.status_code == 403


def test_csrf_rejection():
    reg = _registry()
    rf = RequestFactory()
    request = rf.post("/action/", data=QueryDict("name=x"))
    request.user = _make_user()
    request.META["CSRF_COOKIE"] = "abc"
    request.META["HTTP_X_CSRFTOKEN"] = "wrong"
    resp = dispatch_action(request, "items.create", registry=reg)
    assert resp.status_code == 403


def test_oversized_body():
    reg = ActionRegistry()
    reg.register(
        ActionSpec(name="items.big", methods=frozenset({"POST"})),
        lambda request, payload=None, action=None: {"ok": True},
    )
    rf = RequestFactory()
    request = rf.generic(
        "POST",
        "/action/",
        body=iter([b"x" * 100]),
        content_type="application/octet-stream",
    )
    request.META["CONTENT_LENGTH"] = "100"
    request.user = _make_user()
    request.META["CSRF_COOKIE"] = "abc"
    request.META["HTTP_X_CSRFTOKEN"] = "abc"
    action = reg.get("items.big")
    action.limits = type(action.limits)(max_body_bytes=10)
    resp = dispatch_action(request, "items.big", registry=reg)
    assert resp.status_code == 400


def test_unknown_action():
    reg = _registry()
    rf = RequestFactory()
    request = rf.post("/action/", data=QueryDict("name=x"))
    request.user = _make_user()
    with pytest.raises(ActionNotFoundError):
        dispatch_action(request, "missing.action", registry=reg)


def test_method_not_allowed():
    reg = _registry()
    rf = RequestFactory()
    request = rf.get("/action/")
    request.user = _make_user()
    with pytest.raises(ActionMethodNotAllowedError):
        dispatch_action(request, "items.create", registry=reg)
