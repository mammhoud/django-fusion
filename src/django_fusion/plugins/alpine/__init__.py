"""Opt-in Alpine.js runtime plugin for django-fusion.

Exports the ``x_*`` attribute helpers, the optional CDN/bundled runtime
resolver, and the settings accessor.  Alpine sends no request headers, so the
plugin stays import-safe and opt-in (``ALPINE_ENABLED`` defaults to False).
"""

from __future__ import annotations

from django_fusion.config.alpine import (
    AlpineSettings,
    get_alpine_settings,
    reset_alpine_settings,
    resolve_alpine_settings,
)

from .assets import alpine_script_for, render_alpine_script, resolve_alpine_assets
from .core import (
    alpine_attrs,
    normalize_alpine_attr_name,
    x_bind,
    x_cloak,
    x_data,
    x_init,
    x_model,
    x_on,
    x_ref,
    x_show,
    x_transition,
)

__all__ = [
    "AlpineSettings",
    "alpine_attrs",
    "alpine_script_for",
    "get_alpine_settings",
    "normalize_alpine_attr_name",
    "render_alpine_script",
    "reset_alpine_settings",
    "resolve_alpine_assets",
    "resolve_alpine_settings",
    "x_bind",
    "x_cloak",
    "x_data",
    "x_init",
    "x_model",
    "x_on",
    "x_ref",
    "x_show",
    "x_transition",
]
