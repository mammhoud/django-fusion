"""Navigation resolution bridging to existing landing/menu providers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from django_fusion.page.schemas import NavigationItem


@dataclass(frozen=True)
class NavigationResolution:
    items: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {"items": [dict(item) for item in self.items]}


def resolve_navigation(navigation: Iterable[NavigationItem] = ()) -> NavigationResolution:
    """Normalize blueprint navigation items into render-ready dictionaries."""
    items: list[dict[str, Any]] = []
    for item in navigation:
        if not isinstance(item, NavigationItem):
            raise TypeError("navigation must contain NavigationItem instances")
        if not item.visible:
            continue
        items.append(
            {
                "label": item.label,
                "href": item.href,
                "children": [
                    {"label": child.label, "href": child.href}
                    for child in item.children
                    if child.visible
                ],
            }
        )
    return NavigationResolution(items=tuple(items))


def resolve_landing_navigation(landing: Any, request: Any = None) -> NavigationResolution:
    """Adapt an existing ``Landing``-style provider without copying its logic."""
    getter = getattr(landing, "get_navigation_context", None)
    if not callable(getter):
        raise TypeError("landing provider must expose get_navigation_context(request)")
    raw = getter(request) or []
    items: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        children = [
            {"label": child.get("label", ""), "href": child.get("href", "")}
            for child in (item.get("children") or [])
            if child.get("show_in_nav", True)
        ]
        if not item.get("show_in_nav", True):
            continue
        items.append(
            {
                "label": str(item.get("label", "")),
                "href": str(item.get("href", "")),
                "active": bool(item.get("active", False)),
                "children": children,
            }
        )
    return NavigationResolution(items=tuple(items))


__all__ = ["NavigationResolution", "resolve_landing_navigation", "resolve_navigation"]
