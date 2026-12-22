"""
Dual-mode rendering for routable components and fragments.

``FusionDualModeMixin`` gives any ``RoutableComponent`` / ``FragmentComponent``
a **render-first** vs **data-mode** contract, mirroring the ``fusion_render_first``
flag already used by ``RoutableComponent``:

* ``fusion_render_first=True``  → the component renders its HTML fragment
  (server-rendered HTML is the source of truth — SEO friendly).
* ``fusion_render_first=False`` → the component returns a codec-encoded JSON
  payload (``FusionCodec``) so a client-side frontend (Astro + Alpine.js,
  Next.js, etc.) can render from data. The payload includes the **Module**
  encapsulation (navigation, apps, branding, active language) so the client
  can build chrome around the content.

This module is now a **backwards-compatibility shim** over
:class:`~django_fusion.routes.components.data.DataApproachMixin`. The canonical
names are:

* ``fusion_approach`` (``"render"`` | ``"data"`` | ``"mixed"``) replaces
  ``fusion_render_first`` (bool).
* ``resolve_approach()`` replaces ``resolve_render_first()``.
* ``FUSION_APPROACH`` replaces ``FUSION_RENDER_FIRST`` / ``FUSION_RENDER_MODE``.

Legacy names keep working through aliases and a single centralised
deprecation helper (see :func:`_deprecated_alias`).

Usage::

    from django_fusion.routes.components.dual_mode import FusionDualModeMixin
    from django_fusion.routes.components.fragments import FragmentComponent

    class CourseGridFragment(FusionDualModeMixin, FragmentComponent):
        route_name = "course-grid"
        route_path = "courses/grid/"
        fragment_name = "courses.grid"
        fusion_render_first = True   # still works, maps to approach="render"

        def get_fragment_data(self):
            return list(self.get_queryset().values("id", "title", "price"))

Dual mode is also available for full-page ``RoutableComponent`` views — mix it in
and override :meth:`get_fragment_data` (data payload) and optionally
:get_method:`get_data_meta` (title / layout / breadcrumbs).
"""

from __future__ import annotations

import warnings
from typing import Any

from django.http import HttpRequest, JsonResponse

from django_fusion.routes.components.data import (
    DataApproachMixin,
    DataApproachComponent,
    DataApproachFragment,
)
from django_fusion.routes.rendering.approach import (
    APPROACH_DATA,
    APPROACH_RENDER,
    coerce_approach,
    resolve_approach,
)
from django_fusion.routes.rendering.data import DataLoader, DataPayload


# ---------------------------------------------------------------------------
# Deprecation helper — single source, avoids warning spam.
# ---------------------------------------------------------------------------

_DEPRECATION_WARNED: set[str] = set()


def _deprecated_alias(old_name: str, new_name: str, stacklevel: int = 3) -> None:
    """Warn once per (old_name, new_name) pair so call sites are not spammed."""
    key = (old_name, new_name)
    if key in _DEPRECATION_WARNED:
        return
    _DEPRECATION_WARNED.add(key)
    warnings.warn(
        f"{old_name} is deprecated; use {new_name} instead.",
        DeprecationWarning,
        stacklevel=stacklevel,
    )


def _warn_bool_to_approach(name: str) -> str:
    """Map a legacy bool flag to an approach string, warning once."""
    _deprecated_alias(name, "fusion_approach")
    return APPROACH_RENDER if name else APPROACH_DATA


# Backwards-compatible module-level alias for call sites that import the
# resolver directly from here.
resolve_render_first = resolve_approach


class FusionDualModeMixin(DataApproachMixin):
    """Legacy alias for :class:`DataApproachMixin`.

    Accepts the legacy ``fusion_render_first`` bool and maps it to
    ``fusion_approach``. Emits a deprecation warning once per class.
    """

    #: Legacy bool flag. True → ``approach="render"``; False → ``approach="data"``.
    fusion_render_first: bool | None = None

    #: Legacy hard overrides kept for call sites still using bool names.
    force_render_first: bool = False
    force_data_mode: bool = False

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if "fusion_render_first" in cls.__dict__:
            _deprecated_alias(
                f"{cls.__name__}.fusion_render_first",
                f"{cls.__name__}.fusion_approach",
                stacklevel=2,
            )

    def get_fusion_approach(self) -> str | None:
        """Return the Fusion approach, preferring ``fusion_approach``.

        ``fusion_approach`` takes priority; otherwise maps the legacy
        ``fusion_render_first`` bool (True → render, False → data); unset →
        ``None`` falls through to the setting default.
        """
        canonical = getattr(self, "fusion_approach", None)
        if canonical is not None:
            return coerce_approach(canonical)
        legacy = getattr(self, "fusion_render_first", None)
        if legacy is None:
            return None
        _deprecated_alias(
            "fusion_render_first", "fusion_approach", stacklevel=2
        )
        return APPROACH_RENDER if legacy else APPROACH_DATA

    def get_fusion_render_first(self) -> bool:
        """Return the legacy bool view of :meth:`get_fusion_approach`.

        ``True`` → ``approach="render"``; ``False`` → ``approach="data"``.
        """
        approach = self.get_fusion_approach()
        if approach == APPROACH_DATA:
            return False
        if approach == APPROACH_RENDER:
            return True
        # Mixed / unset → fall back to the legacy attribute or default False.
        legacy = getattr(self, "fusion_render_first", None)
        if legacy is not None:
            return bool(legacy)
        return False

    def get_effective_approach(
        self, request: HttpRequest | None = None
    ) -> str:
        """Map legacy force flags to the canonical approach chain."""
        request = request or getattr(self, "request", None)
        return resolve_approach(
            request,
            force_render=bool(getattr(self, "force_render_first", False)),
            force_data=bool(getattr(self, "force_data_mode", False)),
            default=self.get_fusion_approach(),
            setting_default="data",
        )

    def get_effective_render_first(self, request: HttpRequest | None = None) -> bool:
        """Legacy bool view of :meth:`get_effective_approach`."""
        _deprecated_alias(
            "get_effective_render_first()", "get_effective_approach()", stacklevel=2
        )
        approach = self.get_effective_approach(request)
        return approach == APPROACH_RENDER

    def get_data_meta(self) -> dict[str, Any]:
        """Legacy meta shape — includes both ``fusion_render_first`` and ``approach``."""
        meta = super().get_data_meta()
        meta["fusion_render_first"] = self.get_fusion_render_first()
        return meta

    def render_data_response(self, request: HttpRequest | None = None) -> JsonResponse:
        """Legacy data response — keeps the ``fusion_render_first`` key in meta."""
        response = super().render_data_response(request)
        return response


# Backwards-compatible re-exports for any code importing these names from here.
__all__ = [
    "FusionDualModeMixin",
    "DataApproachComponent",
    "DataApproachFragment",
    "resolve_render_first",
    "DataPayload",
    "DataLoader",
]
