"""Tests for the F-2 (SSE approach negotiation) and F-3 (custom actions)
follow-ups."""

from __future__ import annotations

import json


from django_fusion.plugins.htmx import SSEMixin
from django_fusion.routes.components.data import DataApproachMixin
from django_fusion.routes.rendering.approach import negotiate_mixed
from django_fusion.routes.rendering.data import DataPayload


def test_negotiate_mixed_returns_data_for_json_accept(rf):
    request = rf.get("/", HTTP_ACCEPT="application/json")
    assert negotiate_mixed("mixed", request) == "data"


def test_negotiate_mixed_returns_render_for_browser(rf):
    request = rf.get("/")
    assert negotiate_mixed("mixed", request) == "render"


def test_negotiate_mixed_passthrough():
    assert negotiate_mixed("data", None) == "data"
    assert negotiate_mixed("render", None) == "render"


def test_sse_response_pushes_approach_header():
    mixin = SSEMixin()
    response = mixin.sse_response("fragment", {"target": "#x"}, approach="data")
    assert response["X-Fusion-Approach"] == "data"


def test_sse_response_without_approach_has_no_header():
    mixin = SSEMixin()
    response = mixin.sse_response("fragment", {"target": "#x"})
    assert "X-Fusion-Approach" not in response


class _StubDataComponent(DataApproachMixin):
    def get_fragment_name(self):
        return "components.stub"

    def get_module_context(self):
        return None

    def get_data_payload(self):
        return DataPayload(
            data={"items": [1]},
            meta={
                "action": "refresh",
                "attrs": {"class": "grid"},
                "args": {"ids": [1, 2]},
                "sse_target": "#events",
            },
        )


def test_get_data_action_returns_custom_action_fields():
    comp = _StubDataComponent()
    action = comp.get_data_action(comp.get_data_payload())
    assert action == {
        "action": "refresh",
        "attrs": {"class": "grid"},
        "args": {"ids": [1, 2]},
        "sse_target": "#events",
    }


def test_render_data_response_merges_custom_action_meta():
    comp = _StubDataComponent()
    response = comp.render_data_response(request=None)
    payload = json.loads(response.content)
    meta = payload["data"]["meta"]
    assert meta["action"] == "refresh"
    assert meta["attrs"] == {"class": "grid"}
    assert meta["args"] == {"ids": [1, 2]}
    assert meta["sse_target"] == "#events"


def test_get_data_action_none_without_meta():

    class _Plain(DataApproachMixin):
        def get_fragment_name(self):
            return "components.stub"

        def get_module_context(self):
            return None

        def get_data_payload(self):
            return DataPayload(data={"a": 1})

    plain = _Plain()
    assert plain.get_data_action(plain.get_data_payload()) is None
    assert plain.get_data_action() is None
