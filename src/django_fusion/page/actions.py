"""Declarative page/resource action policies and authorized dispatch."""

from __future__ import annotations

import inspect
import logging
import secrets
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable

from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpRequest, HttpResponse
from django.utils.encoding import force_str

from django_fusion.core.adapters import DjangoResponseAdapter, error_to_contract
from django_fusion.page.permissions import check_permission
from django_fusion.routes.contracts import ContractError, validate_methods
from django_fusion.routes.io_contracts import (
    JsonResponseContract,
    PermissionErrorResponse,
    ValidationErrorResponse,
)

logger = logging.getLogger(__name__)


class ActionNotFoundError(ContractError):
    """Raised when an action is not registered."""


class ActionPolicyError(ContractError):
    """Raised for invalid action policy declarations."""


@dataclass(frozen=True)
class ActionPolicy:
    """Immutable server-side action metadata + callable handler."""

    name: str
    handler: Callable[..., Any]
    permission: str | Callable[..., Any] | None = None
    methods: frozenset[str] = field(default_factory=lambda: frozenset({"POST"}))
    confirmation: str | None = None
    idempotent: bool = False
    audit_event: str | None = None
    label: str = ""
    style: str = "default"

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ActionPolicyError("action name must be non-empty")
        object.__setattr__(self, "name", self.name.strip())
        if any(ch.isspace() for ch in self.name):
            raise ActionPolicyError("action name must not contain whitespace")
        if not callable(self.handler):
            raise ActionPolicyError(
                f"handler for action {self.name!r} must be callable"
            )
        object.__setattr__(self, "methods", validate_methods(self.methods))
        if self.permission is not None and not (
            callable(self.permission)
            or (isinstance(self.permission, str) and self.permission.strip())
        ):
            raise ActionPolicyError(
                "permission must be a non-empty string, callable or None"
            )
        if self.confirmation is not None and not isinstance(self.confirmation, str):
            raise ActionPolicyError("confirmation must be a string or None")
        if self.audit_event is not None and not isinstance(self.audit_event, str):
            raise ActionPolicyError("audit_event must be a string or None")
        if not isinstance(self.idempotent, bool):
            raise ActionPolicyError("idempotent must be a boolean")

    def metadata(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "methods": sorted(self.methods),
            "confirmation": self.confirmation,
            "idempotent": self.idempotent,
            "audit_event": self.audit_event,
            "style": self.style,
        }


def _csrf_ok(request: HttpRequest) -> bool:
    if getattr(request, "_dont_enforce_csrf_checks", False):
        return True
    cookie = request.META.get("CSRF_COOKIE", "")
    header = request.META.get("HTTP_X_CSRFTOKEN", "") or request.META.get(
        "HTTP_CSRFTOKEN", ""
    )
    if not cookie or not header:
        return False
    return secrets.compare_digest(force_str(cookie), force_str(header))


def _call_handler(
    handler: Callable[..., Any],
    request: HttpRequest,
    *,
    obj: Any,
    payload: dict[str, Any],
    action: ActionPolicy,
) -> Any:
    try:
        signature = inspect.signature(handler)
    except (TypeError, ValueError):
        return handler(request, payload)
    parameters = signature.parameters
    kwargs: dict[str, Any] = {}
    values = {
        "request": request,
        "obj": obj,
        "payload": payload,
        "action": action,
    }
    accepts_kwargs = any(
        parameter.kind is inspect.Parameter.VAR_KEYWORD
        for parameter in parameters.values()
    )
    for name, value in values.items():
        if name in parameters or accepts_kwargs:
            parameter = parameters.get(name)
            if parameter is not None and parameter.kind is inspect.Parameter.POSITIONAL_ONLY:
                continue
            kwargs[name] = value
    return handler(**kwargs)


class PageActionRegistry:
    """Process-local registry for authorized page/resource actions."""

    def __init__(self) -> None:
        self._actions: dict[str, ActionPolicy] = {}
        self._lock = threading.Lock()
        self._idempotency: dict[tuple[str, str, str], tuple[int, Any]] = {}
        self._audit: deque[dict[str, Any]] = deque(maxlen=100)
        self.response_adapter = DjangoResponseAdapter()

    def register(self, policy: ActionPolicy) -> ActionPolicy:
        if not isinstance(policy, ActionPolicy):
            raise ActionPolicyError("register expects an ActionPolicy")
        with self._lock:
            if policy.name in self._actions:
                raise ActionPolicyError(f"action {policy.name!r} already registered")
            self._actions[policy.name] = policy
        return policy

    def action(
        self,
        name: str,
        *,
        handler: Callable[..., Any],
        permission: str | Callable[..., Any] | None = None,
        methods: tuple[str, ...] = ("POST",),
        confirmation: str | None = None,
        idempotent: bool = False,
        audit_event: str | None = None,
        label: str = "",
        style: str = "default",
    ) -> ActionPolicy:
        return self.register(
            ActionPolicy(
                name=name,
                handler=handler,
                permission=permission,
                methods=frozenset(methods),
                confirmation=confirmation,
                idempotent=idempotent,
                audit_event=audit_event,
                label=label,
                style=style,
            )
        )

    def get(self, name: str) -> ActionPolicy | None:
        return self._actions.get(name)

    def names(self) -> list[str]:
        return sorted(self._actions)

    def unregister(self, name: str) -> None:
        with self._lock:
            self._actions.pop(name, None)

    def clear(self) -> None:
        with self._lock:
            self._actions.clear()
            self._idempotency.clear()
            self._audit.clear()

    def audit_events(self) -> list[dict[str, Any]]:
        return list(self._audit)

    def visible(
        self,
        request: HttpRequest,
        *,
        obj: Any = None,
        permissions: tuple[str, ...] = (),
    ) -> list[ActionPolicy]:
        """Return actions allowed for *request*; metadata only, not authz."""
        result = []
        for name in self.names():
            policy = self._actions[name]
            if any(
                not check_permission(request, permission, obj=obj)
                for permission in permissions
            ):
                continue
            if check_permission(request, policy.permission, obj=obj):
                result.append(policy)
        return result

    def _record_audit(
        self,
        policy: ActionPolicy | None,
        request: HttpRequest,
        *,
        obj: Any,
        outcome: str,
        name: str,
    ) -> None:
        user = getattr(request, "user", None)
        event = {
            "action": name,
            "event": policy.audit_event if policy else None,
            "outcome": outcome,
            "user_id": getattr(user, "pk", None),
            "object_id": getattr(obj, "pk", None),
            "request_id": getattr(request, "request_id", None)
            or request.META.get("HTTP_X_REQUEST_ID"),
        }
        self._audit.append(event)
        logger.info("page_action %s", outcome, extra={"page_action": event})

    def _permission_callable(
        self, policy: ActionPolicy, permissions: tuple[str, ...]
    ) -> Callable[[HttpRequest], bool]:
        def allowed(request: HttpRequest) -> bool:
            return all(check_permission(request, item, obj=None) for item in permissions) and check_permission(
                request, policy.permission
            )

        return allowed

    def invoke(
        self,
        name: str,
        request: HttpRequest,
        *,
        obj: Any = None,
        payload: dict[str, Any] | None = None,
        permissions: tuple[str, ...] = (),
    ) -> HttpResponse:
        """Authorize and execute *name* on the server side."""
        policy = self._actions.get(name)
        payload = dict(payload or {})
        if policy is None:
            self._record_audit(None, request, obj=obj, outcome="not_found", name=name)
            response = self.response_adapter.render(
                JsonResponseContract(
                    payload={"error": "not_found", "message": "Action not found"},
                    status=404,
                )
            )
            return response

        method = str(getattr(request, "method", "GET")).upper()
        if method not in policy.methods:
            self._record_audit(policy, request, obj=obj, outcome="method_not_allowed", name=name)
            return self.response_adapter.render(
                JsonResponseContract(
                    payload={"error": "method_not_allowed"},
                    status=405,
                )
            )

        if method in {"POST", "PUT", "PATCH", "DELETE"}:
            if not _csrf_ok(request):
                self._record_audit(policy, request, obj=obj, outcome="csrf_failed", name=name)
                return self.response_adapter.render(
                    PermissionErrorResponse(
                        message="CSRF token missing or invalid", status=403
                    )
                )

        # Independent server-side authorization; UI visibility is irrelevant.
        if not all(check_permission(request, item, obj=obj) for item in permissions) or not check_permission(
            request, policy.permission, obj=obj
        ):
            self._record_audit(policy, request, obj=obj, outcome="denied", name=name)
            return self.response_adapter.render(
                PermissionErrorResponse(message="Forbidden", status=403)
            )

        idempotency_key = None
        if policy.idempotent:
            raw_key = (
                request.META.get("HTTP_IDEMPOTENCY_KEY")
                or request.META.get("HTTP_X_IDEMPOTENCY_KEY")
                or payload.get("idempotency_key")
            )
            if raw_key:
                user = getattr(request, "user", None)
                idempotency_key = (
                    policy.name,
                    str(getattr(user, "pk", "") or "anonymous"),
                    str(raw_key),
                )
                with self._lock:
                    cached = self._idempotency.get(idempotency_key)
                if cached is not None:
                    status, cached_payload = cached
                    self._record_audit(policy, request, obj=obj, outcome="replayed", name=name)
                    return self.response_adapter.render(
                        JsonResponseContract(payload=cached_payload, status=status)
                    )

        try:
            result = _call_handler(
                policy.handler,
                request,
                obj=obj,
                payload=payload,
                action=policy,
            )
        except PermissionDenied:
            self._record_audit(policy, request, obj=obj, outcome="denied", name=name)
            return self.response_adapter.render(
                PermissionErrorResponse(message="Forbidden", status=403)
            )
        except ValidationError as exc:
            self._record_audit(policy, request, obj=obj, outcome="invalid", name=name)
            return self.response_adapter.render(error_to_contract(exc))
        except Exception:  # noqa: BLE001 - defensive boundary
            logger.exception("page action %s failed", name)
            self._record_audit(policy, request, obj=obj, outcome="error", name=name)
            request_id = getattr(request, "request_id", None) or request.META.get(
                "HTTP_X_REQUEST_ID"
            )
            payload_error: dict[str, Any] = {"error": "internal_error"}
            if request_id:
                payload_error["request_id"] = str(request_id)
            return self.response_adapter.render(
                JsonResponseContract(payload=payload_error, status=500)
            )

        self._record_audit(policy, request, obj=obj, outcome="ok", name=name)
        if isinstance(result, HttpResponse):
            return result
        if idempotency_key is not None:
            with self._lock:
                self._idempotency[idempotency_key] = (200, result)
        return self.response_adapter.render(
            JsonResponseContract(payload=result, status=200)
        )


_default_actions: PageActionRegistry | None = None


def get_page_action_registry() -> PageActionRegistry:
    global _default_actions
    if _default_actions is None:
        _default_actions = PageActionRegistry()
    return _default_actions


__all__ = [
    "ActionNotFoundError",
    "ActionPolicy",
    "ActionPolicyError",
    "PageActionRegistry",
    "get_page_action_registry",
]
