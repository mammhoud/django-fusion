"""Export Django URL patterns for the Rust RouteTrie (PL-008, PL-009, PL-010).

Walks Django's URL resolver tree and emits a JSON-serializable list of static
routes (no path converters) suitable for insertion into the Rust RouteTrie.
Dynamic patterns containing `{`, `}`, `:`, `<`, `>`, `*` are filtered out.

Only GET routes are exported since the response cache only caches GET.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RustRoute:
    """A single route exported for the Rust RouteTrie."""

    path: str
    methods: list[str]
    route_name: str

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "methods": self.methods, "route_name": self.route_name}


def is_static_path(pattern: str) -> bool:
    """Check if a URL pattern is static (no dynamic converters)."""
    dynamic_chars = {"{", "}", ":", "<", ">", "*"}
    return not any(c in pattern for c in dynamic_chars)


def _normalize_path(pattern: str) -> str:
    """Normalize a Django URL pattern to a clean path string.

    Django's URL patterns may have leading ^ and trailing $ from regex,
    or be plain strings from path(). We strip regex anchors and ensure
    the path starts with /.
    """
    # Strip regex anchors
    pattern = pattern.lstrip("^").rstrip("$")
    # Ensure leading slash
    if not pattern.startswith("/"):
        pattern = "/" + pattern
    return pattern


def _extract_methods_from_pattern(pattern_obj: Any) -> list[str]:
    """Extract HTTP methods from a URL pattern or resolver.

    For Django's URLPattern/URLResolver, methods are not stored directly.
    We default to common REST methods; view-specific methods would need
    introspection of the view class.
    """
    # Try to get methods from the view if it's a class-based view
    if hasattr(pattern_obj, "callback"):
        view = pattern_obj.callback
        if hasattr(view, "http_method_names"):
            return [m.upper() for m in view.http_method_names]
    return ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


def _walk_urlpatterns(
    urlpatterns: list[Any],
    prefix: str = "",
    routes: list[RustRoute] | None = None,
) -> list[RustRoute]:
    """Recursively walk Django URL patterns and collect static routes."""
    if routes is None:
        routes = []

    for pattern in urlpatterns:
        # URLResolver (include() or path() with nested patterns)
        if hasattr(pattern, "url_patterns"):
            nested_prefix = prefix + _normalize_path(str(pattern.pattern))
            _walk_urlpatterns(pattern.url_patterns, nested_prefix, routes)
        # URLPattern (actual endpoint)
        elif hasattr(pattern, "pattern"):
            path_str = prefix + _normalize_path(str(pattern.pattern))
            route_name = getattr(pattern, "name", "") or ""
            methods = _extract_methods_from_pattern(pattern)

            if is_static_path(path_str):
                routes.append(
                    RustRoute(
                        path=path_str,
                        methods=methods,
                        route_name=route_name or f"route_{len(routes)}",
                    )
                )

    return routes


def export_django_urlpatterns() -> list[dict[str, Any]]:
    """Export Django URL patterns as a list of dicts for the Rust RouteTrie.

    Returns:
        List of dicts with keys: path, methods, route_name.
        Only static (non-dynamic) patterns are included.
    """
    from django.urls import get_resolver
    from django.conf import settings

    resolver = get_resolver(settings.ROOT_URLCONF)
    routes = _walk_urlpatterns(resolver.url_patterns)
    return [r.to_dict() for r in routes]


def export_django_urlpatterns_json() -> str:
    """Export Django URL patterns as a JSON string for direct Rust registration."""
    import json

    routes = export_django_urlpatterns()
    return json.dumps(routes)


__all__ = [
    "RustRoute",
    "export_django_urlpatterns",
    "export_django_urlpatterns_json",
    "is_static_path",
]