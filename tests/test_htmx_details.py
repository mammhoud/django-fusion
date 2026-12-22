"""Tests for expanded HtmxDetails and render_strategy (REC-03 §4)."""

from __future__ import annotations

import pytest
from django.test import RequestFactory

from django_fusion.plugins.htmx import (
    HtmxDetails,
    is_htmx_request,
    render_strategy,
)
from django_fusion.routes.http.detection import render_strategy as detection_strategy


@pytest.fixture
def rf():
    return RequestFactory()


class TestDetection:
    def test_case_insensitive_htmx_header(self, rf):
        assert is_htmx_request(rf.get("/", HTTP_HX_REQUEST="true"))
        assert is_htmx_request(rf.get("/", HTTP_HX_REQUEST="True"))
        assert not is_htmx_request(rf.get("/", HTTP_HX_REQUEST="false"))


class TestHtmxDetails:
    def test_expanded_headers(self, rf):
        request = rf.get(
            "/",
            HTTP_HX_REQUEST="true",
            HTTP_HX_BOOSTED="true",
            HTTP_HX_CURRENT_URL="/courses/?q=a%20b",
            HTTP_HX_TARGET="course-list",
            HTTP_HX_TRIGGER="search-btn",
            HTTP_HX_TRIGGER_NAME="q",
            HTTP_HX_PROMPT="really?",
            HTTP_HX_HISTORY_RESTORE_REQUEST="true",
            HTTP_TRIGGERING_EVENT='{"type": "click"}',
        )
        details = HtmxDetails(request)
        assert details.is_htmx is True
        assert bool(details) is True
        assert details.boosted is True
        assert details.current_url == "/courses/?q=a b"
        assert details.target == "course-list"
        assert details.trigger == "search-btn"
        assert details.trigger_name == "q"
        assert details.prompt == "really?"
        assert details.history_restore is True
        assert details.triggering_event == {"type": "click"}
        assert details.wants_fragment is False

    def test_wants_fragment_default(self, rf):
        details = HtmxDetails(rf.get("/", HTTP_HX_REQUEST="true"))
        assert details.wants_fragment is True

    def test_method_override_query_and_header(self, rf):
        assert HtmxDetails(rf.post("/?_method=put")).method == "PUT"
        assert HtmxDetails(rf.get("/", HTTP_X_HTTP_METHOD_OVERRIDE="patch")).method == "PATCH"
        details = HtmxDetails(rf.get("/"))
        assert details.is_get is True
        assert details.is_post is False

    def test_is_oob_header_and_body(self, rf):
        assert HtmxDetails(rf.get("/", HTTP_HX_SWAP_OOB="true")).is_oob is True
        assert HtmxDetails(rf.post("/", data="<div hx-swap-oob='true'></div>", content_type="text/html")).is_oob is True
        assert HtmxDetails(rf.get("/")).is_oob is False


class TestRenderStrategy:
    def test_plain_request_is_full(self, rf):
        assert render_strategy(rf.get("/")) == "full"

    def test_history_restore_and_boosted_are_full(self, rf):
        assert render_strategy(rf.get("/", HTTP_HX_REQUEST="true", HTTP_HX_HISTORY_RESTORE_REQUEST="true")) == "full"
        assert render_strategy(rf.get("/", HTTP_HX_REQUEST="true", HTTP_HX_BOOSTED="true")) == "full"

    def test_target_is_fragment(self, rf):
        request = rf.get("/", HTTP_HX_REQUEST="true", HTTP_HX_TARGET="main")
        assert render_strategy(request) == "fragment"
        assert detection_strategy(request) == "fragment"

    def test_oob(self, rf):
        request = rf.get("/", HTTP_HX_REQUEST="true", HTTP_HX_SWAP_OOB="true")
        assert render_strategy(request) == "oob"
