"""First-party Django-native API router.

Provides decorator/registration-based API routing for Django.
Handlers receive a Django request and typed parsed input, and return
JSON-serializable payloads or Django HttpResponse objects.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.urls import path as django_path
from django.views import View

from django_fusion.core.adapters import DjangoRequestAdapter, DjangoResponseAdapter, error_to_contract
from django_fusion.routes.io_contracts import JsonResponseContract, RequestLimits


class ApiError(Exception):
    def __init__(self, message: str, *, status: int = 400, errors: dict[str, str] | None = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.errors = errors or {"__all__": message}


@dataclass
class RouteDefinition:
    method: str
    path: str
    handler: Callable[..., Any]
    name: str
    auth: Any = None
    tags: tuple[str, ...] = ()
    summary: str = ""


class ApiRouter:
    """Small Django-native API router."""

    def __init__(self, *, prefix: str = "", limits: RequestLimits | None = None):
        self.prefix = prefix.strip("/")
        self.limits = limits or RequestLimits()
        self._routes: list[RouteDefinition] = []
        self.request_adapter = DjangoRequestAdapter(self.limits)
        self.response_adapter = DjangoResponseAdapter()

    @property
    def routes(self) -> list[RouteDefinition]:
        return list(self._routes)

    def add_route(self, method: str, route_path: str, handler: Callable[..., Any], *, name: str | None = None, auth: Any = None, tags: list[str] | tuple[str, ...] = (), summary: str = "") -> RouteDefinition:
        method = method.upper()
        full_path = self._join(self.prefix, route_path)
        route_def = RouteDefinition(
            method=method,
            path=full_path,
            handler=handler,
            name=name or getattr(handler, "__name__", "api_handler"),
            auth=auth,
            tags=tuple(tags),
            summary=summary,
        )
        self._routes.append(route_def)
        return route_def

    def get(self, route_path: str, **kwargs):
        return self._decorator("GET", route_path, **kwargs)

    def post(self, route_path: str, **kwargs):
        return self._decorator("POST", route_path, **kwargs)

    def put(self, route_path: str, **kwargs):
        return self._decorator("PUT", route_path, **kwargs)

    def patch(self, route_path: str, **kwargs):
        return self._decorator("PATCH", route_path, **kwargs)

    def delete(self, route_path: str, **kwargs):
        return self._decorator("DELETE", route_path, **kwargs)

    def _decorator(self, method: str, route_path: str, **kwargs):
        def decorator(func: Callable[..., Any]):
            self.add_route(method, route_path, func, **kwargs)
            return func

        return decorator

    def _join(self, *parts: str) -> str:
        cleaned = [p.strip("/") for p in parts if p and str(p).strip("/")]
        joined = "/".join(cleaned)
        # Preserve trailing slash if the last non-empty part had one
        last = next((p for p in reversed(parts) if p), "")
        if last.endswith("/") and joined:
            joined += "/"
        return joined

    def parse_json_body(self, request: HttpRequest) -> Any:
        if not request.body:
            return {}
        content_type = (getattr(request, "content_type", "") or "").split(";")[0].strip().lower()
        if content_type and content_type not in ("application/json", "text/json", "application/*+json"):
            raise ApiError("Unsupported content type", status=415, errors={"content_type": "Expected application/json"})
        try:
            raw = self.request_adapter.read_body(request)
            return json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError as exc:
            raise ApiError("Invalid JSON body", status=400, errors={"body": f"Invalid JSON: {exc.msg}"}) from exc
        except ValueError as exc:
            raise ApiError(str(exc), status=413, errors={"body": str(exc)}) from exc

    def dispatch(self, request: HttpRequest, route_def: RouteDefinition, **kwargs: Any) -> HttpResponse:
        ctx = self.request_adapter.to_context(request, route_name=route_def.name, response_mode="json")
        try:
            if route_def.auth is not None:
                # Minimal auth hook: callable(request) -> bool or raises
                result = route_def.auth(request) if callable(route_def.auth) else True
                if result is False:
                    raise PermissionError("Authentication required")
            payload = self.parse_json_body(request) if request.method in {"POST", "PUT", "PATCH"} else {}
            query = dict(request.GET.items())
            response = route_def.handler(request, payload=payload, query=query, params=kwargs, context=ctx)
            if isinstance(response, HttpResponse):
                return response
            contract = JsonResponseContract(payload=response, status=200)
            return self.response_adapter.render(contract, ctx)
        except PermissionError as exc:
            from django_fusion.routes.io_contracts import PermissionErrorResponse

            return self.response_adapter.render(PermissionErrorResponse(message=str(exc) or "Forbidden", status=403), ctx)
        except ApiError as exc:
            from django_fusion.routes.io_contracts import ValidationErrorResponse

            status = exc.status
            return self.response_adapter.render(
                ValidationErrorResponse(errors=tuple(exc.errors.items()), message=exc.message, status=status),
                ctx,
            )
        except Exception as exc:  # noqa: BLE001
            contract = error_to_contract(exc)
            return self.response_adapter.render(contract, ctx)

    def as_urlpatterns(self):
        """Build Django URL patterns for registered routes.

        Routes are grouped by path; a single view dispatches by method.
        """
        by_path: dict[str, list[RouteDefinition]] = {}
        for route_def in self._routes:
            by_path.setdefault(route_def.path, []).append(route_def)

        patterns = []
        for route_path, defs in by_path.items():
            patterns.append(django_path(route_path, _RouterView.as_view(router=self, route_defs=defs), name=defs[0].name))
        return patterns


class _RouterView(View):
    router: ApiRouter | None = None
    route_defs: list[RouteDefinition] = []

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        method = (request.method or "GET").upper()
        for route_def in self.route_defs:
            if route_def.method == method:
                assert self.router is not None
                return self.router.dispatch(request, route_def, **kwargs)
        return JsonResponse(
            {"error": "method_not_allowed", "message": f"Method {method} not allowed"},
            status=405,
        )


__all__ = ["ApiRouter", "ApiError", "RouteDefinition"]