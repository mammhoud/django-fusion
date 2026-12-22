"""Core view primitives.

The :mod:`django_fusion.core.views.api` module holds the shared
``json_view`` decorator, the ``ApiView`` base, and the ``LayoutViewMixin``.
"""

from .api import ApiView, LayoutViewMixin, json_view

__all__ = ["ApiView", "LayoutViewMixin", "json_view"]
