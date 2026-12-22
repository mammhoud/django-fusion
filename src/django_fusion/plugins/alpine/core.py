"""Alpine.js attribute builders and runtime helpers."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from django.utils.html import format_html
from django.utils.safestring import SafeString, mark_safe

from .assets import alpine_script_for, render_alpine_script, resolve_alpine_assets

_ATTR_NAME_RE = re.compile(r"^[@:A-Za-z_][\w:.@\-]*$")


def normalize_alpine_attr_name(name: str) -> str:
    """Apply the Alpine/HTMX attribute-name grammar.

    - ``at_click`` → ``@click``
    - ``x_on__click`` → ``x-on:click``
    - ``x_on__click___outside`` → ``x-on:click.outside``
    - single ``_`` → ``-`` (``x_data`` → ``x-data``)
    - literal ``:``/``@``/``-`` names are preserved.
    """
    if not isinstance(name, str) or not name:
        raise ValueError("Attribute name must be a non-empty string")
    if name.startswith("at_"):
        name = "@" + name[3:]
    dot_token = "\x00DOT\x00"
    name = name.replace("___", dot_token)
    name = name.replace("__", ":")
    name = name.replace("_", "-")
    name = name.replace(dot_token, ".")
    if not _ATTR_NAME_RE.match(name):
        raise ValueError(f"Invalid attribute name: {name!r}")
    return name


def _render_attrs(pairs: list[tuple[str, Any]]) -> SafeString:
    parts: list[str] = []
    for raw_name, value in pairs:
        name = normalize_alpine_attr_name(raw_name)
        if value is None or value is False:
            continue
        if value is True:
            parts.append(name)
            continue
        parts.append(str(format_html('{}="{}"', name, value)))
    return mark_safe(" ".join(parts))


def alpine_attrs(**kwargs: Any) -> SafeString:
    """Build a safe attribute string using the Alpine name/value grammar.

    ``None``/``False`` attributes are omitted, ``True`` renders as a bare
    attribute, and underscore shorthands map to ``-``/``:``/``.``.
    """
    return _render_attrs(list(kwargs.items()))


def _json_attr(name: str, value: Any) -> SafeString:
    payload = json.dumps(value, default=str)
    return format_html('{}="{}"', name, payload)


def x_data(state: Any = None, **kwargs: Any) -> SafeString:
    """Emit ``x-data`` from a mapping and/or keyword state."""
    if state is None:
        payload: Any = dict(kwargs)
    elif isinstance(state, Mapping):
        payload = {**state, **kwargs}
    elif kwargs:
        payload = {"value": state, **kwargs}
    else:
        payload = state
    if isinstance(payload, (dict, list)):
        return _json_attr("x-data", payload)
    return format_html('x-data="{}"', payload)


def x_show(expr: str) -> SafeString:
    """Emit ``x-show="expr"``."""
    return format_html('x-show="{}"', expr)


def x_on(event: str, expr: str) -> SafeString:
    """Emit ``x-on:{event}="expr"``."""
    return format_html('x-on:{}="{}"', event, expr)


def x_model(expr: str) -> SafeString:
    """Emit ``x-model="expr"``."""
    return format_html('x-model="{}"', expr)


def x_bind(attr: str, expr: str) -> SafeString:
    """Emit ``x-bind:{attr}="expr"``."""
    return format_html('x-bind:{}="{}"', attr, expr)


def x_cloak() -> SafeString:
    """Emit the bare ``x-cloak`` attribute."""
    return mark_safe("x-cloak")


def x_transition(spec: str = "") -> SafeString:
    """Emit ``x-transition`` (bare or with a spec value)."""
    if not spec:
        return mark_safe("x-transition")
    return format_html('x-transition="{}"', spec)


def x_ref(name: str) -> SafeString:
    """Emit ``x-ref="{name}"``."""
    return format_html('x-ref="{}"', name)


def x_init(expr: str) -> SafeString:
    """Emit ``x-init="expr"``."""
    return format_html('x-init="{}"', expr)


__all__ = [
    "alpine_attrs",
    "alpine_script_for",
    "normalize_alpine_attr_name",
    "render_alpine_script",
    "resolve_alpine_assets",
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
