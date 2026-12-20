"""Tests for the Django-native DesignerMCPRouter (Django-native)."""

from __future__ import annotations

import json

from django.test import RequestFactory
from django.urls.resolvers import URLResolver, RoutePattern

from django_fusion.plugins.designer.mcp_router import DesignerMCPRouter, get_urlpatterns


def _resolver(patterns):
    return URLResolver(RoutePattern(""), patterns)


def test_designer_router_urlpatterns():
    router = DesignerMCPRouter(prefix="mcp")
    assert len(router.urlpatterns) == 2


def test_designer_tools_endpoint():
    resolver = _resolver(get_urlpatterns("mcp"))
    rf = RequestFactory()
    request = rf.get("/mcp/designer/tools")
    match = resolver.resolve("mcp/designer/tools")
    response = match.func(request, **match.kwargs)
    assert response.status_code == 200
    data = json.loads(response.content)
    assert "tools" in data
    assert isinstance(data["tools"], list)


def test_designer_call_unknown_tool():
    resolver = _resolver(get_urlpatterns("mcp"))
    rf = RequestFactory()
    request = rf.post(
        "/mcp/designer/call",
        data=json.dumps({"params": {"name": "designer.nope", "arguments": {}}}),
        content_type="application/json",
    )
    match = resolver.resolve("mcp/designer/call")
    response = match.func(request, **match.kwargs)
    assert response.status_code == 404
    assert "Unknown tool" in json.loads(response.content)["error"]