"""Tests for REC-07 additive surfaces: json_view, ApiView, LayoutViewMixin,
the shared contrib API views, and api_patterns."""

from __future__ import annotations

import json

import pytest
from django.http import HttpResponse, HttpResponseNotAllowed
from django.contrib.sessions.backends.db import SessionStore
from django.test import RequestFactory

from django_fusion.contrib.api import BrandingApiView, HealthApiView, LayoutsApiView
from django_fusion.core.views.api import ApiView, LayoutViewMixin, json_view
from django_fusion.urls import api_patterns


@pytest.fixture
def rf():
    return RequestFactory()


class SamplePage:
    effective_layout = "full_width"
    fragment_name = "pages.home"


class PageLayoutView(LayoutViewMixin):
    layout = "default"

    def get_page(self):
        return SamplePage()


class SampleApiView(ApiView):
    def get_payload(self, request):
        return {"hello": "world"}


class TupleApiView(ApiView):
    def get_payload(self, request):
        return ({"x": 1}, 201, "Created")


def test_json_view_wraps_dict(rf):
    @json_view
    def view(request):
        return {"hello": "world"}

    response = view(rf.get("/"))
    assert response.status_code == 200
    payload = json.loads(response.content)
    assert payload["data"] == {"hello": "world"}
    assert payload["status"] == 200


def test_json_view_tuple_status_and_message(rf):
    @json_view
    def view(request):
        return ({"x": 1}, 201, "Created")

    response = view(rf.get("/"))
    assert response.status_code == 201
    payload = json.loads(response.content)
    assert payload["data"] == {"x": 1}
    assert payload["message"] == "Created"


def test_json_view_passthrough_http_response(rf):
    @json_view
    def view(request):
        return HttpResponse("raw")

    response = view(rf.get("/"))
    assert isinstance(response, HttpResponse)


def test_json_view_method_restriction(rf):
    @json_view(methods=["GET"])
    def view(request):
        return {}

    assert isinstance(view(rf.post("/")), HttpResponseNotAllowed)


def test_api_view_envelope(rf):
    response = SampleApiView.as_view()(rf.get("/"))
    payload = json.loads(response.content)
    assert payload["status"] == 200
    assert payload["data"] == {"hello": "world"}


def test_api_view_tuple_payload(rf):
    response = TupleApiView.as_view()(rf.get("/"))
    payload = json.loads(response.content)
    assert payload["status"] == 201
    assert payload["message"] == "Created"
    assert payload["data"] == {"x": 1}


def test_layout_view_mixin(rf):
    view = PageLayoutView()
    assert view.effective_layout() == "full_width"
    assert view.effective_fragment_name() == "pages.home"
    context = view.get_context_data()
    assert context["layout"] == "full_width"
    assert context["fragment_name"] == "pages.home"


def test_contrib_api_views(rf):
    request = rf.get("/", HTTP_USER_AGENT="curl")
    request.session = SessionStore()
    health_response = HealthApiView.as_view()(request)
    health_payload = json.loads(health_response.content)
    assert health_payload["status"] == 200
    assert "fusion_render_first" in health_payload["data"]

    branding_response = BrandingApiView.as_view()(rf.get("/branding/"))
    assert "json" in branding_response.headers["Content-Type"]
    assert "site_name" in json.loads(branding_response.content)


def test_layouts_api_view(rf):
    response = LayoutsApiView.as_view()(rf.get("/layouts/"))
    payload = json.loads(response.content)
    assert payload["status"] == 200
    assert "available" in payload["data"]


def test_api_patterns(rf):
    patterns = api_patterns()
    routes = [(str(p.pattern), p.name) for p in patterns]
    assert routes == [("health/", "health"), ("branding/", "branding"), ("layouts/", "layouts")]
