"""Canonical Fusion Approach resolver for django-fusion and its products.

This module owns the single source of truth for answering "does this request
render server HTML (``render``), return a JSON payload (``data``), or negotiate
per request (``mixed``)?" — the **Fusion approach**.

It replaces ``render_mode.py`` as the source of truth. ``render_mode.py`` is
retained as a deprecation shim that imports from here.

Priority order (first match wins):

1. ``force_render`` / ``force_data`` hard overrides.
2. ``X-Fusion-Approach: render|data|mixed`` request header.
3. An **explicitly stored** session preference
   (``request.session["fusion_approach"]``). Deliberately *not* the auto-seeding
   heuristic — the configured setting default stays reachable for browser traffic.
4. A per-route override (``FUSION_APPROACH_ROUTES``).
5. ``default`` (an explicit per-view/component override).
6. The Django setting (``FUSION_APPROACH``, legacy bool names accepted), then
   ``setting_default``.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings as django_settings
from django.http import HttpRequest

__all__ = [
    "APPROACH_RENDER",
    "APPROACH_DATA",
    "APPROACH_MIXED",
    "APPROACHES",
    "header_approach",
    "session_approach",
    "route_approach",
    "negotiate_mixed",
    "resolve_approach",
    "resolve_approach_setting",
    "coerce_approach",
]

APPROACH_RENDER = "render"
APPROACH_DATA = "data"
APPROACH_MIXED = "mixed"
APPROACHES = (APPROACH_RENDER, APPROACH_DATA, APPROACH_MIXED)

#: Header consulted for the per-request approach override.
_APPROACH_HEADER = "X-Fusion-Approach"
#: Legacy header name (read for backwards compatibility).
_LEGACY_APPROACH_HEADER = "X-Fusion-Render-First"
#: Session key consulted for an explicitly stored preference.
_APPROACH_SESSION_KEY = "fusion_approach"
#: Legacy session key name (read for backwards compatibility).
_LEGACY_APPROACH_SESSION_KEY = "fusion_render_first"
#: Setting consulted for per-route overrides.
_APPROACH_ROUTES_SETTING = "FUSION_APPROACH_ROUTES"
#: Legacy route-override setting name.
_LEGACY_ROUTES_SETTING = "FUSION_RENDER_MODE_ROUTES"


def coerce_approach(value: Any) -> str | None:
    """Normalise a value into ``render`` / ``data`` / ``mixed``.

    Accepts the canonical strings, plus boolean values and boolean-ish strings
    for the legacy ``FUSION_RENDER_FIRST`` shape (True → render, False → data).
    Returns ``None`` for values that do not resolve to a known approach.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return APPROACH_RENDER if value else APPROACH_DATA
    text = str(value).strip().lower()
    if text in APPROACHES:
        return text
    if text in ("true", "1", "yes", "on"):
        return APPROACH_RENDER
    if text in ("false", "0", "no", "off"):
        return APPROACH_DATA
    return None


def resolve_approach_setting(default: str = APPROACH_DATA) -> str:
    """Resolve the effective approach from Django settings.

    Reads the canonical ``FUSION_APPROACH`` string first (``render`` /
    ``data`` / ``mixed``), then the legacy bool names
    ``FUSION_RENDER_FIRST`` / ``FUSION_RENDER_FIRST_DEFAULT`` /
    ``COMPONENTS_FUSION_RENDER_FIRST_DEFAULT``, falling back to *default*.
    """
    names = (
        "FUSION_APPROACH",
        "FUSION_RENDER_MODE",
        "FUSION_RENDER_FIRST",
        "FUSION_RENDER_FIRST_DEFAULT",
        "COMPONENTS_FUSION_RENDER_FIRST_DEFAULT",
    )
    try:
        for name in names:
            try:
                value = getattr(django_settings, name, None)
            except Exception:  # noqa: BLE001
                value = None
            if value is not None:
                mode = coerce_approach(value)
                if mode is not None:
                    return mode
    except Exception:  # noqa: BLE001
        pass
    return default


def header_approach(request: HttpRequest | None) -> str | None:
    """Return the per-request ``X-Fusion-Approach`` override, or ``None``.

    Also accepts the legacy ``X-Fusion-Render-First`` header
    (``true`` → ``render``, ``false`` → ``data``).
    """
    if request is None:
        return None
    try:
        header = request.headers.get(_APPROACH_HEADER)
        if header is None:
            header = request.headers.get(_LEGACY_APPROACH_HEADER)
    except Exception:  # noqa: BLE001 - header access is best-effort
        return None
    if header is None:
        return None
    return coerce_approach(header)


def session_approach(request: HttpRequest | None) -> str | None:
    """Return an explicitly stored session approach, or ``None``.

    Reads ``fusion_approach`` first, then the legacy ``fusion_render_first``
    key (True → render, False → data). Only an explicitly stored value is
    consulted — never the auto-seeding heuristic.
    """
    if request is None:
        return None
    try:
        if _APPROACH_SESSION_KEY in request.session:
            return coerce_approach(request.session[_APPROACH_SESSION_KEY])
        if _LEGACY_APPROACH_SESSION_KEY in request.session:
            legacy = request.session[_LEGACY_APPROACH_SESSION_KEY]
            return coerce_approach(legacy)
    except Exception:  # noqa: BLE001 - no session middleware → no preference
        return None
    return None


def route_approach(request: HttpRequest | None) -> str | None:
    """Resolve a per-route override from ``FUSION_APPROACH_ROUTES``.

    Also reads the legacy ``FUSION_RENDER_MODE_ROUTES`` setting.
    The setting maps a path prefix to an approach
    (``{"/courses/": "mixed"}``). The longest matching prefix wins so more
    specific routes can override a broader one.
    """
    if request is None:
        return None
    try:
        routes = getattr(django_settings, _APPROACH_ROUTES_SETTING, None)
        if routes is None:
            routes = getattr(django_settings, _LEGACY_ROUTES_SETTING, None)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(routes, dict):
        return None
    path = getattr(request, "path", "")
    best: str | None = None
    best_len = -1
    for prefix, approach in routes.items():
        if not isinstance(prefix, str) or not path.startswith(prefix):
            continue
        coerced = coerce_approach(approach)
        if coerced is not None and len(prefix) > best_len:
            best = coerced
            best_len = len(prefix)
    return best


def negotiate_mixed(approach: str, request: HttpRequest | None) -> str:
    """Reduce a ``mixed`` approach to ``render`` or ``data`` for this request.

    API clients (``Accept: application/json``) receive ``data``; browsers and
    every other client receive ``render`` (full server HTML).
    """
    if approach != APPROACH_MIXED:
        return approach
    accept = ""
    if request is not None:
        try:
            accept = request.headers.get("Accept", "") or ""
        except Exception:  # noqa: BLE001
            accept = ""
    return APPROACH_DATA if "application/json" in accept.lower() else APPROACH_RENDER


def resolve_approach(
    request: HttpRequest | None = None,
    *,
    force_render: bool | None = None,
    force_data: bool = False,
    default: str | None = None,
    setting_default: str = APPROACH_DATA,
    negotiate: bool = True,
) -> str:
    """Resolve the effective Fusion approach for *request*.

    Returns ``render`` / ``data`` / ``mixed``. Priority order (first match):

    1. ``force_render`` / ``force_data`` hard overrides.
    2. ``X-Fusion-Approach: render|data|mixed`` request header.
    3. An explicitly stored session approach (``fusion_approach``).
    4. A per-route override (``FUSION_APPROACH_ROUTES``).
    5. ``default`` (an explicit per-view/component override).
    6. The ``FUSION_APPROACH`` setting (legacy bool names accepted).

    When ``negotiate`` is true (default), a resolved ``mixed`` is converted to
    a concrete ``render``/``data`` via Accept-header negotiation.
    """
    if force_render:
        return APPROACH_RENDER
    if force_data:
        return APPROACH_DATA

    approach = header_approach(request)
    if approach is None:
        approach = session_approach(request)
    if approach is None:
        approach = route_approach(request)
    if approach is None and default is not None:
        approach = coerce_approach(default)
    if approach is None:
        approach = resolve_approach_setting(default=setting_default)

    return negotiate_mixed(approach, request) if negotiate else approach
