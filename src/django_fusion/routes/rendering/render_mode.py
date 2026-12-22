"""Canonical render-mode resolver for django-fusion and its products.

.. deprecated:: 2.1.0
    Use :mod:`django_fusion.routes.rendering.approach` instead. This module is
    retained as a backwards-compatibility shim; every public name here re-exports
    (or wraps) the canonical implementation in :mod:`approach`.

The Fusion Approach replaces the render-first / data-mode boolean with a
three-way string: ``render`` / ``data`` / ``mixed``. See :mod:`approach` for
the full priority chain and the new canonical API.
"""

from __future__ import annotations

import warnings

from django.conf import settings as django_settings
from django.http import HttpRequest

from django_fusion.routes.rendering.approach import (
    APPROACH_DATA,
    APPROACH_MIXED,
    APPROACH_RENDER,
    coerce_approach,
    resolve_approach_setting,
)

# Legacy header / session key names (read by the shims below).
_LEGACY_HEADER = "X-Fusion-Render-First"
_LEGACY_MODE_HEADER = "X-Fusion-Render-Mode"
_LEGACY_SESSION_KEY = "fusion_render_first"
_LEGACY_MODE_SESSION_KEY = "fusion_render_mode"

# Legacy aliases kept for one major cycle. Call sites should migrate to the
# canonical names in :mod:`approach`.

_HEADER_DEPRECATION_WARNED = False
_SESSION_DEPRECATION_WARNED = False


def _warn(message: str, *, key: str) -> None:
    global _HEADER_DEPRECATION_WARNED, _SESSION_DEPRECATION_WARNED
    if key == "header" and _HEADER_DEPRECATION_WARNED:
        return
    if key == "session" and _SESSION_DEPRECATION_WARNED:
        return
    if key == "header":
        _HEADER_DEPRECATION_WARNED = True
    if key == "session":
        _SESSION_DEPRECATION_WARNED = True
    warnings.warn(message, DeprecationWarning, stacklevel=3)


def header_render_first(request: HttpRequest | None) -> bool | None:
    """Legacy bool view of :func:`header_approach`.

    Reads the legacy ``X-Fusion-Render-First`` header.
    """
    _warn(
        "header_render_first() is deprecated; use header_approach() from "
        "django_fusion.routes.rendering.approach instead.",
        key="header",
    )
    if request is None:
        return None
    try:
        header = request.headers.get(_LEGACY_HEADER)
    except Exception:  # noqa: BLE001
        return None
    if header in ("true", "false"):
        return header == "true"
    return None


def session_render_first(request: HttpRequest | None) -> bool | None:
    """Legacy bool view of :func:`session_approach`.

    Reads the legacy ``fusion_render_first`` session key.
    """
    _warn(
        "session_render_first() is deprecated; use session_approach() from "
        "django_fusion.routes.rendering.approach instead.",
        key="session",
    )
    if request is None:
        return None
    try:
        if _LEGACY_SESSION_KEY in request.session:
            return bool(request.session[_LEGACY_SESSION_KEY])
    except Exception:  # noqa: BLE001
        return None
    return None


def resolve_render_first(
    request: HttpRequest | None = None,
    *,
    force_render_first: bool | None = None,
    force_data_mode: bool = False,
    default: bool | None = None,
    setting_default: bool = False,
) -> bool:
    """Legacy bool view of :func:`resolve_approach`.

    ``True`` → ``approach="render"``; ``False`` → ``approach="data"``.
    """
    _warn(
        "resolve_render_first() is deprecated; use resolve_approach() from "
        "django_fusion.routes.rendering.approach instead.",
        key="header",
    )
    if force_render_first:
        return True
    if force_data_mode:
        return False

    header = header_render_first(request)
    if header is not None:
        return header

    session_value = session_render_first(request)
    if session_value is not None:
        return session_value

    if default is not None:
        return bool(default)

    return resolve_render_first_setting(default=setting_default)


# ── String render-mode chain (kept as thin shims) ──────────────────────────

_MODE_HEADER = _LEGACY_MODE_HEADER
MODE_SESSION_KEY = _LEGACY_MODE_SESSION_KEY


def header_render_mode(request: HttpRequest | None) -> str | None:
    """Legacy alias for :func:`header_approach`.

    Reads the legacy ``X-Fusion-Render-Mode`` header.
    """
    if request is None:
        return None
    try:
        header = request.headers.get(_LEGACY_MODE_HEADER)
    except Exception:  # noqa: BLE001
        return None
    if header is None:
        return None
    return coerce_approach(header)


def session_render_mode(request: HttpRequest | None) -> str | None:
    """Legacy alias for :func:`session_approach`.

    Reads the legacy ``fusion_render_mode`` session key.
    """
    if request is None:
        return None
    try:
        if _LEGACY_MODE_SESSION_KEY in request.session:
            return coerce_approach(request.session[_LEGACY_MODE_SESSION_KEY])
    except Exception:  # noqa: BLE001
        return None
    return None


def route_render_mode(request: HttpRequest | None) -> str | None:
    """Legacy alias for :func:`route_approach`.

    Reads the legacy ``FUSION_RENDER_MODE_ROUTES`` setting.
    """
    if request is None:
        return None
    try:
        routes = getattr(django_settings, "FUSION_RENDER_MODE_ROUTES", None)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(routes, dict):
        return None
    path = getattr(request, "path", "")
    best: str | None = None
    best_len = -1
    for prefix, mode in routes.items():
        if not isinstance(prefix, str) or not path.startswith(prefix):
            continue
        coerced = coerce_approach(mode)
        if coerced is not None and len(prefix) > best_len:
            best = coerced
            best_len = len(prefix)
    return best


def negotiate_mixed(mode: str, request: HttpRequest | None) -> str:
    """Legacy alias for :func:`approach.negotiate_mixed`."""
    from django_fusion.routes.rendering.approach import negotiate_mixed as _negotiate

    return _negotiate(mode, request)


def resolve_render_mode(
    request: HttpRequest | None = None,
    *,
    force_render_first: bool | None = None,
    force_data_mode: bool = False,
    default: str | None = None,
    setting_default: str = "data",
    negotiate: bool = True,
) -> str:
    """Legacy alias for :func:`resolve_approach` accepting string modes.

    Reads legacy header/session/setting names:
    ``X-Fusion-Render-Mode``, ``fusion_render_mode``, ``FUSION_RENDER_MODE``,
    ``FUSION_RENDER_MODE_ROUTES``.
    """
    _warn(
        "resolve_render_mode() is deprecated; use resolve_approach() from "
        "django_fusion.routes.rendering.approach instead.",
        key="header",
    )
    if force_render_first:
        return APPROACH_RENDER
    if force_data_mode:
        return APPROACH_DATA

    mode = header_render_mode(request)
    if mode is None:
        mode = session_render_mode(request)
    if mode is None:
        mode = route_render_mode(request)
    if mode is None and default is not None:
        mode = coerce_approach(default)
    if mode is None:
        mode = resolve_render_mode_setting(default=setting_default)

    return negotiate_mixed(mode, request) if negotiate else mode


# --- Settings-level shims ---------------------------------------------------

def resolve_render_mode_setting(default: str = "data") -> str:
    """Legacy alias for :func:`resolve_approach_setting`."""
    return resolve_approach_setting(default=default)


def resolve_render_first_setting(default: bool = False) -> bool:
    """Legacy bool view of :func:`resolve_approach_setting`."""
    mode = resolve_approach_setting(
        default="render" if default else "data"
    )
    return mode != APPROACH_DATA


__all__ = [
    "APPROACH_DATA",
    "APPROACH_MIXED",
    "APPROACH_RENDER",
    "coerce_approach",
    "header_render_first",
    "header_render_mode",
    "negotiate_mixed",
    "resolve_render_first",
    "resolve_render_mode",
    "resolve_render_mode_setting",
    "resolve_render_first_setting",
    "session_render_first",
    "session_render_mode",
]
