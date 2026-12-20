"""Registered server action reader and dispatcher.

Actions are registered explicitly as :class:`~django_fusion.routes.contracts.ActionSpec`
objects with a callable handler. Browser-submitted action IDs are matched only
against the server-side registry; arbitrary Python callables are never resolved
from request input.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse

from django_fusion.routes.contracts import (
    ActionSpec,
    ContractError,
    ViewSpec,
)
from django_fusion.routes.io_contracts import (
    JsonResponseContract,
    PermissionErrorResponse,
    RequestLimits,
    ValidationErrorResponse,
)
from django_fusion.core.adapters import DjangoResponseAdapter


class ActionNotFoundError(ContractError):
    pass


class ActionMethodNotAllowedError(ContractError):
    pass


@dataclass
class RegisteredAction:
    spec: ActionSpec
    handler: Callable[..., Any]
    view: ViewSpec | None = None
    form_class: type | None = None
    schema_class: type | None = None
    limits: RequestLimits = field(default_factory=RequestLimits)


class ActionRegistry:
    def __init__(self) -> None:
        self._actions: dict[str, RegisteredAction] = {}
        self.response_adapter = DjangoResponseAdapter()

    def register(
        self,
        spec: ActionSpec,
        handler: Callable[..., Any],
        *,
        view: ViewSpec | None = None,
        form_class: type | None = None,
        schema_class: type | None = None,
        limits: RequestLimits | None = None,
    ) -> RegisteredAction:
        if spec.name in self._actions:
            raise ContractError(f"action {spec.name!r} already registered")
        action = RegisteredAction(
            spec=spec,
            handler=handler,
            view=view,
            form_class=form_class,
            schema_class=schema_class,
            limits=limits or RequestLimits(),
        )
        self._actions[spec.name] = action
        return action

    def get(self, name: str) -> RegisteredAction | None:
        return self._actions.get(name)

    def names(self) -> list[str]:
        return sorted(self._actions.keys())

    def unregister(self, name: str) -> None:
        self._actions.pop(name, None)

    def clear(self) -> None:
        self._actions.clear()


_default_registry: ActionRegistry | None = None


def get_action_registry() -> ActionRegistry:
    global _default_registry
    if _default_registry is None:
        _default_registry = ActionRegistry()
    return _default_registry


def _parse_body(request: HttpRequest, limits: RequestLimits) -> dict[str, Any]:
    content_type = (getattr(request, "content_type", "") or "").split(";")[0].strip().lower()
    if request.method not in {"POST", "PUT", "PATCH"}:
        return {}
    length = request.META.get("CONTENT_LENGTH")
    if length:
        try:
            if int(length) > limits.max_body_bytes:
                raise ContractError("request body exceeds limit")
        except (TypeError, ValueError):
            raise ContractError("invalid Content-Length")
    body = request.body
    if len(body) > limits.max_body_bytes:
        raise ContractError("request body exceeds limit")
    if not body:
        return {}
    if content_type in {"application/json", "text/json"}:
        try:
            return json.loads(body.decode("utf-8"))
        except Exception as exc:
            raise ContractError("invalid JSON body") from exc
    # URL-encoded / multipart are parsed by Django request.POST/FILES; callers
    # should pass a dict built from POST/FILES.
    return {}


def _check_method(request: HttpRequest, spec: ActionSpec) -> None:
    if request.method.upper() not in spec.methods:
        raise ActionMethodNotAllowedError(
            f"action {spec.name!r} does not allow {request.method}"
        )


def _check_csrf(request: HttpRequest) -> None:
    from django.utils.encoding import force_str

    token = request.META.get("CSRF_COOKIE", "")
    header = request.META.get("HTTP_X_CSRFTOKEN", "") or request.META.get("HTTP_CSRFTOKEN", "")
    if not token or not header or force_str(token) != force_str(header):
        raise PermissionDenied("CSRF token missing or invalid")


def _check_permission(request: HttpRequest, spec: ActionSpec) -> None:
    if not spec.permission:
        return
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        raise PermissionDenied("Authentication required")
    if not user.has_perm(spec.permission):
        raise PermissionDenied(f"Permission denied: {spec.permission}")


def _validate_and_payload(request: HttpRequest, action: RegisteredAction) -> tuple[dict[str, Any], ValidationErrorResponse | None]:
    payload: dict[str, Any] = {}
    if request.method in {"POST", "PUT", "PATCH"}:
        payload.update(request.POST.dict())
        if request.FILES:
            payload["files"] = request.FILES
    if action.form_class is not None:
        form = action.form_class(request.POST.dict() if request.method in {"POST", "PUT", "PATCH"} else None)
        if not form.is_valid():
            errors = tuple((k, "; ".join(v)) for k, v in form.errors.items())
            return payload, ValidationErrorResponse(errors=errors, message="Invalid input", status=400)
        payload["form"] = form.cleaned_data
    return payload, None


def dispatch_action(
    request: HttpRequest,
    name: str,
    *,
    registry: ActionRegistry | None = None,
) -> HttpResponse:
    reg = registry or get_action_registry()
    action = reg.get(name)
    if action is None:
        raise ActionNotFoundError(f"unknown action: {name!r}")

    from django.core.exceptions import PermissionDenied as PD

    try:
        _check_method(request, action.spec)
        if not getattr(request, "_dont_enforce_csrf_checks", False):
            _check_csrf(request)
        _check_permission(request, action.spec)
    except PD as exc:
        return reg.response_adapter.render(PermissionErrorResponse(message=str(exc) or "Forbidden", status=403))

    from django.core.exceptions import PermissionDenied as PD

    try:
        _parse_body(request, action.limits)
        payload, err = _validate_and_payload(request, action)
        if err is not None:
            return reg.response_adapter.render(err)
    except PD as exc:
        return reg.response_adapter.render(PermissionErrorResponse(message=str(exc) or "Forbidden", status=403))
    except ContractError as exc:
        return reg.response_adapter.render(
            ValidationErrorResponse(errors=(("__all__", str(exc)),), message="Invalid input", status=400)
        )

    try:
        result = action.handler(request, payload=payload, action=action.spec)
    except PermissionDenied:
        return reg.response_adapter.render(PermissionErrorResponse(message="Forbidden", status=403))
    except Exception as exc:  # noqa: BLE001
        from django_fusion.core.adapters import error_to_contract

        return reg.response_adapter.render(error_to_contract(exc))

    if isinstance(result, HttpResponse):
        return result
    return reg.response_adapter.render(JsonResponseContract(payload=result, status=200))


def resolve_action(request: HttpRequest, name: str, *, registry: ActionRegistry | None = None) -> RegisteredAction:
    reg = registry or get_action_registry()
    action = reg.get(name)
    if action is None:
        raise ActionNotFoundError(f"unknown action: {name!r}")
    return action


__all__ = [
    "ActionMethodNotAllowedError",
    "ActionNotFoundError",
    "ActionRegistry",
    "RegisteredAction",
    "dispatch_action",
    "get_action_registry",
    "resolve_action",
]