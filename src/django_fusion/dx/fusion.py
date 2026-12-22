"""The ``fusion`` facade.

A lazy, attribute-dispatching facade. Nothing reads Django settings at
import time; namespaces instantiate on first access.
"""

from __future__ import annotations

import difflib
from typing import Any

from django_fusion.dx.builders.alpine import AlpineBuilder
from django_fusion.dx.builders.htmx import HtmxBuilder, HtmxRequest
from django_fusion.dx.buildable import Builder
from django_fusion.dx.buildable import validate_url
from django_fusion.guide import GuideIndex

#: Namespaces known to the facade.
_NAMESPACES = ("htmx", "alpine", "guide", "doctor", "settings")


class _HtmxNamespace:
    """Namespace facade for HTMX request builders."""

    def __init__(self) -> None:
        self.HtmxBuilder = HtmxBuilder
        self.HtmxRequest = HtmxRequest
        self.get = lambda url: HtmxBuilder({"hx-get": validate_url(url)})
        self.post = lambda url: HtmxBuilder({"hx-post": validate_url(url)})
        self.put = lambda url: HtmxBuilder({"hx-put": validate_url(url)})
        self.delete = lambda url: HtmxBuilder({"hx-delete": validate_url(url)})


class _AlpineNamespace:
    """Namespace facade for Alpine builders."""

    def __init__(self) -> None:
        self.AlpineBuilder = AlpineBuilder
        self.data = lambda state: AlpineBuilder({"x-data": state})


class _DoctorNamespace:
    """Namespace facade for diagnostics."""

    def __init__(self) -> None:
        from django_fusion.core.doctor import Doctor

        self.doctor = Doctor()


def _suggestions(name: str) -> list[str]:
    return difflib.get_close_matches(name, list(_NAMESPACES), n=3)


class Fusion:
    """Lazy facade: ``fusion.htmx.post(...)`` etc."""

    def __init__(self) -> None:
        self._cache: dict[str, Any] = {}

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        if name not in _NAMESPACES:
            suggestions = _suggestions(name)
            hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
            raise AttributeError(f"Unknown fusion namespace {name!r}{hint}")
        if name not in self._cache:
            if name == "htmx":
                self._cache[name] = _HtmxNamespace()
            elif name == "alpine":
                self._cache[name] = _AlpineNamespace()
            elif name == "guide":
                self._cache[name] = GuideIndex()
            elif name == "doctor":
                self._cache[name] = _DoctorNamespace()
            elif name == "settings":
                from django_fusion.config.interactive import get_interactive_settings

                self._cache[name] = type(
                    "Settings", (), {"interactive": staticmethod(get_interactive_settings)}
                )()
        return self._cache[name]


fusion = Fusion()


def htmx_get(url: str) -> HtmxRequest:
    return HtmxRequest({"hx-get": url})


def htmx_post(url: str) -> HtmxRequest:
    return HtmxRequest({"hx-post": url})


__all__ = ["Builder", "fusion", "htmx_get", "htmx_post"]
