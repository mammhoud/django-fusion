"""Contrib — pluggable extensions for admin, caching, debugging, and privacy.

Sub-packages
------------
contrib.admin           Custom admin site class and Wagtail admin hooks.
contrib.cache           Cache utility functions.
contrib.debug_tools     Dev-only diagnostics.
contrib.email_config    Email backend helpers.
contrib.enums           Shared choice enums.
contrib.privacy         Privacy consent middleware and cookie policy helpers.
contrib.utils           Miscellaneous shared utility functions.
"""

from __future__ import annotations

import re

# ── Re-export shared view/mixin primitives from framework internals ───────────
# ``django_fusion.contrib`` is the public entry point for shared mixins and
# view bases. ``ComponentViews`` (FragmentHandlerMixin + TemplateView) and
# ``NotificationMixin`` live in the routes layer but are re-exported here so
# product code can import them from a single stable location.
from django_fusion.routes.http.notifications import NotificationMixin  # noqa: F401
from django_fusion.routes.pages.handler import ComponentViews  # noqa: F401


# ── Utility functions ─────────────────────────────────────────────────

def camel_case_to_underscore(name: str) -> str:
    """Convert CamelCase to underscore_case.

    Examples::

        >>> camel_case_to_underscore("MyClassName")
        'my_class_name'
    """
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"_\2", s1).lower()


def list_path_components(path: str) -> list[str]:
    """Split a dotted / URL-style path into its components.

    Examples::

        >>> list_path_components("foo/bar/baz")
        ['foo', 'bar', 'baz']
        >>> list_path_components("foo.bar.baz")
        ['foo', 'bar', 'baz']
    """
    return [part for part in re.split(r"[./]", path) if part]


def strip_suffixes(name: str, suffixes: list[str]) -> str:
    """Remove any of the given suffixes from ``name``.

    Examples::

        >>> strip_suffixes("MyListView", ["View"])
        'MyList'
    """
    for suffix in suffixes:
        if name.endswith(suffix):
            name = name[: -len(suffix)]
    return name


def camel_case_to_title(name: str) -> str:
    """Convert CamelCase to Title Case (e.g. MyModel → My Model)."""
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r" \2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r" \2", s1)


# ── Sentinel ────────────────────────────────────────────────────────────────
class _DEFAULT:
    """Sentinel indicating "use the default value"."""

    def __repr__(self) -> str:
        return "<DEFAULT>"


DEFAULT = _DEFAULT()


def first_not_default(*values, default=None):
    """Return the first value that is not the DEFAULT sentinel."""
    for v in values:
        if v is not DEFAULT:
            return v
    return default


def has_object_perm(user, action: str, model, obj=None) -> bool:
    """Check if user has a Django model permission for the given action.

    Args:
        user: Django user instance.
        action: One of 'view', 'add', 'change', 'delete'.
        model: Django model class.
        obj: Optional model instance for object-level permission check.

    Returns:
        True if the user has the permission, False otherwise.
    """
    app_label = model._meta.app_label
    model_name = model._meta.model_name
    perm = f"{app_label}.{action}_{model_name}"
    if obj is not None:
        return user.has_perm(perm, obj)
    return user.has_perm(perm)


def get_object_data(obj) -> dict:
    """Return a dict of field name → value for a model instance."""
    if obj is None:
        return {}
    return {
        field.name: getattr(obj, field.name, None)
        for field in obj._meta.get_fields()
        if hasattr(field, "name")
    }


# ── Public API ──────────────────────────────────────────────────────────────

__all__ = [
    "ComponentViews",
    "DEFAULT",
    "NotificationMixin",
    "camel_case_to_title",
    "camel_case_to_underscore",
    "first_not_default",
    "get_object_data",
    "has_object_perm",
    "list_path_components",
    "strip_suffixes",
]
