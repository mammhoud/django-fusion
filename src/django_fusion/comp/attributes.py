"""Structured safe HTML/ARIA/HTMX/Alpine attribute rendering."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from django.utils.html import escape

HTML_ALLOWED = {
    "id", "class", "style", "title", "alt", "href", "src", "type", "value",
    "placeholder", "disabled", "checked", "readonly", "required", "name",
    "role", "tabindex", "hidden",
}
ARIA_ALLOWED = {
    "aria-label", "aria-labelledby", "aria-describedby", "aria-expanded",
    "aria-hidden", "aria-disabled", "aria-required", "aria-controls",
    "aria-current", "aria-selected", "aria-live", "aria-atomic",
}
DATA_PREFIX = "data-"
HX_PREFIX = "hx-"

_NAME_RE = re.compile(r"^[a-zA-Z@_:][-a-zA-Z0-9_:.@]*$")

#: Application-registered trusted Alpine expressions (PL-192). Only these
#: ``x-*`` / ``@event`` / ``:bind`` names may carry executable expressions.
#: Executable Alpine values are never inferred from schema or user metadata.
_TRUSTED_ALPINE: set[str] = set()


class SafeAttributesError(ValueError):
    pass


def register_trusted_alpine(*names: str) -> None:
    """Register trusted Alpine expression names for this application."""
    for name in names:
        normalized = str(name).strip().lower()
        if not normalized:
            raise SafeAttributesError("trusted alpine name must be non-empty")
        _TRUSTED_ALPINE.add(normalized)


def get_trusted_alpine() -> frozenset[str]:
    """Return the current trusted Alpine expression registry (immutable view)."""
    return frozenset(_TRUSTED_ALPINE)


def clear_trusted_alpine() -> None:
    """Clear the trusted Alpine registry (test/teardown helper)."""
    _TRUSTED_ALPINE.clear()


@dataclass
class AttributeSpec:
    name: str
    family: str = field(init=False)

    def __post_init__(self):
        name = self.name.strip().lower()
        if not _NAME_RE.match(name):
            raise SafeAttributesError(f"invalid attribute name: {self.name!r}")
        if name in HTML_ALLOWED or name in ARIA_ALLOWED or name.startswith(DATA_PREFIX):
            self.family = "html"
        elif name.startswith(HX_PREFIX):
            self.family = "hx"
        elif name.startswith("x-") or name.startswith("@") or name.startswith(":"):
            self.family = "alpine"
        elif name.startswith("on"):
            raise SafeAttributesError(f"unsafe event attribute not allowed: {name!r}")
        else:
            raise SafeAttributesError(f"unknown attribute family for: {name!r}")


def _render_value(value: Any) -> str:
    if isinstance(value, bool):
        return ""
    if value is None:
        return ""
    return escape(str(value))


@dataclass
class SafeAttributes:
    attrs: dict[str, Any] = field(default_factory=dict)
    trusted_alpine: set[str] = field(default_factory=set)

    def render(self) -> str:
        return render_attributes(self.attrs, trusted_alpine=self.trusted_alpine)


def render_attributes(attrs: Any, *, trusted_alpine: set[str] | None = None) -> str:
    parts: list[str] = []
    # Union of per-call trust, instance trust, and the application registry.
    trusted = set(_TRUSTED_ALPINE)
    if trusted_alpine:
        trusted |= {str(n).strip().lower() for n in trusted_alpine}
    if isinstance(attrs, SafeAttributes):
        trusted |= {str(n).strip().lower() for n in attrs.trusted_alpine}
        attrs = attrs.attrs
    for raw_name, value in attrs.items():
        name = str(raw_name).strip().lower()
        spec = AttributeSpec(name)
        if spec.family == "alpine":
            if name not in trusted:
                raise SafeAttributesError(f"alpine expression not trusted: {name!r}")
            parts.append(f'{name}="{_render_value(value)}"')
            continue
        if spec.family == "hx":
            parts.append(f'{name}="{_render_value(value)}"')
            continue
        # html/aria/data
        if isinstance(value, bool):
            if value:
                parts.append(name)
            continue
        rendered = _render_value(value)
        if rendered == "":
            continue
        parts.append(f'{name}="{rendered}"')
    return " ".join(parts)


__all__ = [
    "ARIA_ALLOWED",
    "HTML_ALLOWED",
    "AttributeSpec",
    "SafeAttributes",
    "SafeAttributesError",
    "clear_trusted_alpine",
    "get_trusted_alpine",
    "register_trusted_alpine",
    "render_attributes",
]