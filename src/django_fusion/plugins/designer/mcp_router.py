"""Django-native router for the django-fusion interactive designer.

This exposes a minimal JSON endpoint surface for designer MCP tools.
"""

from __future__ import annotations

import json
from typing import Any

from django.http import HttpRequest, JsonResponse
from django.urls import path
from django.views import View

from django_fusion.plugins.designer import tools as designer_tools


def _tool_specs() -> dict[str, dict[str, Any]]:
    return getattr(designer_tools, "MCP_DESIGNER_TOOLS", {}) or {}


def _handler_for(name: str):
    # Support either explicit handler map or conventionally named functions.
    handlers = getattr(designer_tools, "MCP_DESIGNER_HANDLERS", None)
    if isinstance(handlers, dict) and name in handlers:
        return handlers[name]
    attr = name.replace(".", "_")
    fn = getattr(designer_tools, attr, None)
    return fn if callable(fn) else None


class DesignerToolsView(View):
    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
        tools = []
        for name, spec in _tool_specs().items():
            tools.append({"name": name, "description": spec.get("description", ""), "parameters": spec.get("parameters", {})})
        return JsonResponse({"tools": tools})


class DesignerToolCallView(View):
    def post(self, request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
        try:
            body = json.loads(request.body.decode("utf-8") or "{}")
        except Exception:
            return JsonResponse({"error": "Invalid JSON body"}, status=400)
        params = body.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return JsonResponse({"error": "arguments must be an object"}, status=400)
        handler = _handler_for(str(name))
        if handler is None:
            return JsonResponse({"error": f"Unknown tool: {name}", "available": sorted(_tool_specs().keys())}, status=404)
        try:
            result = handler(**arguments)
        except Exception as exc:  # noqa: BLE001
            return JsonResponse({"error": str(exc)}, status=500)
        return JsonResponse({"jsonrpc": "2.0", "id": body.get("id"), "result": result})


def get_urlpatterns(prefix: str = "") -> list[Any]:
    base = prefix.strip("/")
    p = f"{base}/" if base else ""
    return [
        path(f"{p}designer/tools", DesignerToolsView.as_view(), name="designer-mcp-tools"),
        path(f"{p}designer/call", DesignerToolCallView.as_view(), name="designer-mcp-call"),
    ]


class DesignerMCPRouter:
    def __init__(self, *, prefix: str = "", api_key: str | None = None, **kwargs: Any) -> None:
        self.prefix = prefix
        self.api_key = api_key
        self.urlpatterns = get_urlpatterns(prefix)

    @staticmethod
    def get_urlpatterns(prefix: str = "") -> list[Any]:
        return get_urlpatterns(prefix)


def register_designer_routes(*, prefix: str = "", api_key: str | None = None) -> list[Any]:
    return get_urlpatterns(prefix)
