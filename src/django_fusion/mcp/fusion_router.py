"""Django-native router exposing django-fusion metadata and health checks.

Import-safe: does not configure Django at import time.
"""

from __future__ import annotations

import logging
import os
from importlib import import_module, util
from pathlib import Path
from typing import Any

from django.http import JsonResponse
from django.urls import path
from django.views import View

logger = logging.getLogger(__name__)


def _find_spec(module_name: str) -> Any | None:
    try:
        return util.find_spec(module_name)
    except ModuleNotFoundError:
        return None


def _optional_import(module_name: str) -> Any | None:
    if _find_spec(module_name) is None:
        return None
    return import_module(module_name)


def _json_error(message: str, status_code: int, **details: Any) -> JsonResponse:
    payload = {"ok": False, "error": message, **details}
    return JsonResponse(payload, status=status_code)


def _django_status() -> dict[str, Any]:
    if _find_spec("django") is None:
        return {"available": False, "configured": False, "error": "Optional dependency 'django' is not installed."}
    django_conf = import_module("django.conf")
    settings = django_conf.settings
    configured = bool(settings.configured)
    return {
        "available": True,
        "configured": configured,
        "settings_module": os.environ.get("DJANGO_SETTINGS_MODULE"),
        "error": None if configured else "Django is not configured. Set DJANGO_SETTINGS_MODULE before using Django routes.",
    }


def _django_fusion_info() -> dict[str, Any]:
    if _find_spec("django_fusion") is None:
        return {"available": False, "error": "Optional package 'django_fusion' is not importable."}
    fusion = import_module("django_fusion")
    return {
        "available": True,
        "version": getattr(fusion, "__version__", "unknown"),
        "path": str(Path(fusion.__file__).parent),
    }


class FusionHealthView(View):
    def get(self, request, *args, **kwargs):
        return JsonResponse({"ok": True, "django": _django_status(), "django_fusion": _django_fusion_info()})


def register_fusion_routes(*, prefix: str = "") -> list[Any]:
    base = prefix.strip("/")
    p = f"{base}/" if base else ""
    return [path(f"{p}health", FusionHealthView.as_view(), name="fusion-mcp-health")]


class FusionMCPRouter:
    def __init__(self, *, prefix: str = "", **kwargs: Any) -> None:
        self.urlpatterns = register_fusion_routes(prefix=prefix)