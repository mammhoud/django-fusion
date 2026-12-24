"""Server-side authorization helpers for page/resource actions.

UI visibility is never authorization: every helper here is called again on
direct invocation and supports object-level checks.
"""

from __future__ import annotations

import inspect
from typing import Any, Callable

from django.core.exceptions import PermissionDenied


def user_is_authenticated(request: Any) -> bool:
    user = getattr(request, "user", None)
    return bool(user is not None and getattr(user, "is_authenticated", False))


def _call_permission(permission: Callable[..., Any], request: Any, obj: Any) -> bool:
    try:
        signature = inspect.signature(permission)
    except (TypeError, ValueError):
        return bool(permission(request, obj))
    parameters = list(signature.parameters.values())
    positional = [
        parameter
        for parameter in parameters
        if parameter.kind
        in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        )
    ]
    if len(positional) >= 2 or any(
        parameter.kind is inspect.Parameter.VAR_POSITIONAL for parameter in parameters
    ):
        return bool(permission(request, obj))
    return bool(permission(request))


def check_permission(
    request: Any,
    permission: str | Callable[..., Any] | None,
    *,
    obj: Any = None,
) -> bool:
    """Return whether *request* satisfies *permission* for *obj*."""
    if permission is None:
        return True
    if callable(permission):
        try:
            return _call_permission(permission, request, obj)
        except PermissionDenied:
            return False
        except Exception:
            return False
    if not isinstance(permission, str) or not permission.strip():
        return False
    if not user_is_authenticated(request):
        return False
    user = request.user
    has_perm = getattr(user, "has_perm", None)
    if not callable(has_perm):
        return False
    try:
        if obj is not None:
            return bool(has_perm(permission, obj))
        return bool(has_perm(permission))
    except TypeError:
        # Custom user implementations may not accept an object.
        return bool(has_perm(permission)) if obj is None else False
    except Exception:
        return False


def require_permission(
    request: Any,
    permission: str | Callable[..., Any] | None,
    *,
    obj: Any = None,
    message: str = "Permission denied",
) -> None:
    """Raise :class:`PermissionDenied` unless permission is granted."""
    if not check_permission(request, permission, obj=obj):
        raise PermissionDenied(message)


def check_permissions(
    request: Any,
    permissions: tuple[str | Callable[..., Any], ...] | list[str | Callable[..., Any]],
    *,
    obj: Any = None,
) -> bool:
    """Require every permission in *permissions*."""
    return all(check_permission(request, item, obj=obj) for item in permissions)


__all__ = [
    "check_permission",
    "check_permissions",
    "require_permission",
    "user_is_authenticated",
]
