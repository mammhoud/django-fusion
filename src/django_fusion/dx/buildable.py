"""Builder contract for the ``fusion`` facade.

Every facade builder is immutable, chainable, and exposes
``attrs`` / ``render()`` / ``dict()`` / ``__html__()``.
"""

from __future__ import annotations

from typing import Any, Protocol

from django.utils.safestring import SafeString


class Buildable(Protocol):
    """Structural contract implemented by every facade builder."""

    attrs: dict[str, Any]

    def render(self, *, request=None) -> SafeString: ...

    def dict(self) -> dict[str, Any]: ...

    def __html__(self) -> str: ...

    def __str__(self) -> str: ...


def validate_selector(selector: Any) -> str:
    """Validate an HTMX selector (target/include/indicator/hx-disabled-elt)."""
    if not isinstance(selector, str) or not selector.strip():
        raise ValueError("selector must be a non-empty string")
    for bad in "\r\n\x00<>`":
        if bad in selector:
            raise ValueError(f"invalid selector: {selector!r}")
    return selector


def validate_swap(spec: Any) -> str:
    """Validate an HTMX swap specification (style + optional modifiers)."""
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError("swap must be a non-empty string")
    known = ("innerHTML", "outerHTML", "beforebegin", "afterbegin", "beforeend", "afterend", "delete", "none", "morph")
    head = spec.strip().split(None, 1)[0] if spec.strip() else ""
    if head not in known:
        raise ValueError(f"invalid swap spec: {spec!r}")
    return spec.strip()


def validate_trigger(spec: Any) -> str:
    """Validate an ``hx-trigger`` expression."""
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError("trigger must be a non-empty string")
    for bad in "\r\n\x00<>\"":
        if bad in spec:
            raise ValueError(f"invalid trigger: {spec!r}")
    return spec.strip()


def validate_method(method: Any) -> str:
    if not isinstance(method, str) or method.lower() not in ("get", "post", "put", "patch", "delete"):
        raise ValueError(f"invalid HTTP method: {method!r}")
    return method.lower()


def validate_url(url: Any) -> str:
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url must be a non-empty string")
    for bad in "\r\n\x00":
        if bad in url:
            raise ValueError(f"invalid url: {url!r}")
    return url


class Builder:
    """Base for immutable, chainable facade builders."""

    _attrs: dict[str, Any]

    def __init__(self, attrs: dict[str, Any] | None = None) -> None:
        self._attrs = dict(attrs or {})

    def option(self, name: str, value: Any) -> "Builder":
        clone = self.clone()
        clone._attrs[name] = value
        return clone

    def clone(self) -> "Builder":
        clone = self.__class__.__new__(self.__class__)
        clone._attrs = dict(self._attrs)
        return clone

    def _clone_with(self, **changes: Any) -> "Builder":
        clone = self.clone()
        for key, value in changes.items():
            if value is None and key not in self._attrs:
                continue
            clone._attrs[key] = value
        return clone

    @property
    def attrs(self) -> dict[str, Any]:
        return dict(self._attrs)

    def dict(self) -> dict[str, Any]:
        return dict(self._attrs)

    def render(self, *, request=None) -> SafeString:
        parts: list[str] = []
        for key, value in self._attrs.items():
            if value is True:
                parts.append(key)
            elif value is None or value is False:
                continue
            else:
                parts.append(f'{key}="{value}"')
        from django.utils.safestring import mark_safe

        return mark_safe(" ".join(parts))

    def __html__(self) -> str:
        return str(self.render())

    def __str__(self) -> str:
        return str(self.render())
