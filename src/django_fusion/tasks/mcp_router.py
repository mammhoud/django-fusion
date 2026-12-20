"""Django-native router for django-fusion task MCP tools.

Exposes task management tools (inspect, queues, history, retry, trigger,
stats, purge, workers) as plain Django JSON endpoints.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from django.http import HttpRequest, JsonResponse
from django.urls import path
from django.views import View

from django_fusion.tasks.mcp_handlers import (
    handle_task_history,
    handle_task_inspect,
    handle_task_purge,
    handle_task_queues,
    handle_task_retry,
    handle_task_stats,
    handle_task_trigger,
    handle_task_workers,
)
from django_fusion.tasks.mcp_tools import MCP_TASK_TOOLS

logger = logging.getLogger(__name__)

_HANDLERS: dict[str, Any] = {
    "task.inspect": handle_task_inspect,
    "task.queues": handle_task_queues,
    "task.history": handle_task_history,
    "task.retry": handle_task_retry,
    "task.trigger": handle_task_trigger,
    "task.stats": handle_task_stats,
    "task.purge": handle_task_purge,
    "task.workers": handle_task_workers,
}


def _read_json_body(request: HttpRequest) -> dict[str, Any] | None:
    raw = request.body
    if not raw:
        return {}
    try:
        body = json.loads(raw.decode("utf-8"))
    except (TypeError, ValueError, UnicodeDecodeError):
        return None
    return body if isinstance(body, dict) else None


class TaskToolsListView(View):
    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
        return JsonResponse(
            {
                "tools": [
                    {
                        "name": name,
                        "description": spec["description"],
                        "parameters": spec["parameters"],
                    }
                    for name, spec in MCP_TASK_TOOLS.items()
                ]
            }
        )


class TaskToolsCallView(View):
    def post(self, request: HttpRequest, *args: Any, **kwargs: Any) -> JsonResponse:
        body = _read_json_body(request)
        if body is None:
            return JsonResponse({"error": "Invalid JSON body"}, status=400)

        params = body.get("params") or {}
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return JsonResponse({"error": "arguments must be an object"}, status=400)

        handler = _HANDLERS.get(tool_name)
        if handler is None:
            return JsonResponse(
                {"error": f"Unknown tool: {tool_name}", "available": sorted(_HANDLERS.keys())},
                status=404,
            )

        try:
            result = handler(**arguments)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Task MCP tool %r failed", tool_name)
            return JsonResponse({"error": str(exc)}, status=500)

        return JsonResponse({"jsonrpc": "2.0", "id": body.get("id"), "result": result})


def get_urlpatterns(prefix: str = "") -> list[Any]:
    base = prefix.strip("/")
    p = f"{base}/" if base else ""
    return [
        path(f"{p}tasks/tools", TaskToolsListView.as_view(), name="task-mcp-tools"),
        path(f"{p}tasks/call", TaskToolsCallView.as_view(), name="task-mcp-call"),
    ]


class TaskMCPRouter:
    """Django-native task MCP router."""

    def __init__(self, *, prefix: str = "", **kwargs: Any) -> None:
        self.prefix = prefix
        self.urlpatterns = get_urlpatterns(prefix)

    @staticmethod
    def get_urlpatterns(prefix: str = "") -> list[Any]:
        return get_urlpatterns(prefix)