"""
Data Approach components for django-fusion.

``DataApproachMixin`` gives any ``RoutableComponent`` / ``FragmentComponent``
a **render** vs **data** vs **mixed** contract. It supersedes
``FusionDualModeMixin`` (kept as an alias with a deprecation warning).

* ``approach="render"`` → the component renders its HTML fragment
  (server-rendered HTML is the source of truth — SEO friendly).
* ``approach="data"`` → the component returns a codec-encoded JSON payload
  shaped by a :class:`~django_fusion.routes.rendering.data.DataPayload` so a
  client-side frontend (Astro + Alpine.js, Next.js, etc.) can render from data.
* ``approach="mixed"`` → negotiated per request via Accept header.

Custom actions are carried in ``meta`` via ``action`` / ``attrs`` / ``args`` /
``sse_target`` (see `package-research-attrs-args-sse.md`) so the bridge / SSE
layer can dispatch them.

Usage::

    from django_fusion.routes.components.data import DataApproachFragment
    from django_fusion.routes.rendering.data import DataPayload

    class CourseGridFragment(DataApproachFragment):
        route_name = "course-grid"
        route_path = "courses/grid/"
        fragment_name = "courses.grid"
        fusion_approach = "data"
        schema_model = Course

        def get_data_payload(self):
            return DataPayload(
                data=list(self.get_queryset().values("id", "title", "price")),
                meta={"action": "refresh", "attrs": {"class": "grid"}},
            )
"""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.utils.translation import get_language

from django_fusion.plugins.htmx.core import is_htmx_request
from django_fusion.routes.components.fragments import FragmentComponent
from django_fusion.routes.components.routable import RoutableComponent
from django_fusion.routes.rendering.approach import (
    APPROACH_DATA,
    APPROACH_RENDER,
    coerce_approach,
    resolve_approach,
)
from django_fusion.routes.rendering.data import DataLoader, DataPayload
from django_fusion.routes.rendering.renderers import fusion_json_response


class DataApproachMixin:
    """Route requests between render HTML and codec-encoded JSON data.

    The decision is made from :meth:`get_effective_approach`, which prefers
    the per-request header/session preference and falls back to the
    component's ``get_fusion_approach()`` (which itself honours
    ``FUSION_APPROACH``).

    Subclasses should implement:

    * :meth:`get_data_payload` — the :class:`DataPayload` used in data mode.
      Defaults to ``DataPayload(data={})``.
    * :meth:`get_data_meta` — optional metadata merged into the data payload.
      Defaults to component identity, approach, fragment name, active language,
      and (when resolvable) the Module encapsulation.
    """

    #: Force render approach even when the session/header says data.
    force_render: bool = False
    #: Force data approach even when the session/header says render.
    force_data: bool = False
    #: Canonical approach flag: ``"render"`` | ``"data"`` | ``"mixed"`` | None.
    fusion_approach: str | None = None
    #: Optional SchemaAdapter class / instance for shaping data payloads.
    schema_adapter: Any = None
    #: Optional Django model class used to derive a schema id.
    schema_model: Any = None
    #: DataLoader used to build payloads.
    data_loader: DataLoader = DataLoader()

    # ------------------------------------------------------------------
    # Approach resolution
    # ------------------------------------------------------------------

    def get_fusion_approach(self) -> str | None:
        """Return the component's declared approach, or ``None``."""
        if self.fusion_approach is not None:
            return coerce_approach(self.fusion_approach)
        return None

    def get_effective_approach(
        self, request: HttpRequest | None = None
    ) -> str:
        """Resolve the effective Fusion approach for this component/request.

        Delegates to the canonical ``resolve_approach`` chain
        (force → header → explicit session → route → component/setting
        default).
        """
        request = request or getattr(self, "request", None)
        return resolve_approach(
            request,
            force_render=self.force_render,
            force_data=self.force_data,
            default=self.get_fusion_approach(),
            setting_default="data",
        )

    def is_render_approach(self, request: HttpRequest | None = None) -> bool:
        """True when the effective approach renders server HTML."""
        return self.get_effective_approach(request) == APPROACH_RENDER

    def is_data_approach(self, request: HttpRequest | None = None) -> bool:
        """True when the effective approach returns JSON data."""
        return self.get_effective_approach(request) == APPROACH_DATA

    # ------------------------------------------------------------------
    # Data payload
    # ------------------------------------------------------------------

    def get_data_payload(self) -> DataPayload | Any:
        """Return the :class:`DataPayload` for data mode.

        Defaults to an empty payload. Override to return real data.
        """
        return DataPayload(data={})

    def get_data_meta(self) -> dict[str, Any]:
        """Return metadata merged into the data-mode payload envelope."""
        meta: dict[str, Any] = {
            "component": type(self).__name__,
            "approach": self.get_effective_approach(),
            "fragment_name": self.get_fragment_name(),  # type: ignore[attr-defined]
            "language": get_language(),
        }
        module_ctx = self.get_module_context()
        if module_ctx:
            meta["module"] = module_ctx
        return meta

    def get_module_context(self) -> dict[str, Any] | None:
        """Walk the parent viewset hierarchy to find the enclosing ``Module``.

        Returns ``None`` when no Module is reachable. Otherwise returns a
        serialisable dict so a client-side frontend can render chrome around
        data-mode content.
        """
        from django_fusion.routes.core.sites import Application, Module

        module: Module | None = None
        app: Application | None = None
        current = getattr(self, "parent", None)
        while current is not None:
            if isinstance(current, Module) and module is None:
                module = current
            if isinstance(current, Application) and app is None:
                app = current
            current = getattr(current, "parent", None)

        if module is None:
            return None

        navigation: list[dict[str, Any]] = []
        for item in module.menu_items():
            nav_item: dict[str, Any] = {}
            if isinstance(item, Application):
                nav_item = {
                    "type": "application",
                    "title": item.title,
                    "icon": getattr(item, "icon", ""),
                    "app_name": getattr(item, "app_name", None),
                    "active": item is app,
                    "menu_items": [
                        {
                            "title": getattr(menu, "title", None),
                            "icon": getattr(menu, "icon", "view_carousel"),
                            "name": getattr(menu, "name", None),
                        }
                        for menu in item.menu_items()
                        if getattr(menu, "show_in_menu", True)
                    ],
                }
            else:
                nav_item = {
                    "type": "item",
                    "title": getattr(item, "title", None),
                    "icon": getattr(item, "icon", "dashboard"),
                    "name": getattr(item, "name", None),
                }
            navigation.append(nav_item)

        return {
            "title": module.title,
            "navigation": navigation,
            "active_app": app.title if app else None,
        }

    # ------------------------------------------------------------------
    # Rendering dispatch
    # ------------------------------------------------------------------

    def get_data_action(self, payload: Any = None, request: HttpRequest | None = None) -> dict[str, Any] | None:
        """Return the custom-action metadata for a payload.

        Collects ``action`` / ``attrs`` / ``args`` / ``sse_target`` from
        ``payload.meta``. Returns ``None`` when the payload has no such
        keys.
        """
        if payload is None:
            request = request or getattr(self, "request", None)
            payload = self.data_loader.load(self, request=request)
        if payload is None or not isinstance(payload.meta, dict):
            return None
        action = {
            key: payload.meta[key]
            for key in ("action", "attrs", "args", "sse_target")
            if key in payload.meta
        }
        return action or None

    def dispatch(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        """Route GET/HEAD requests to data mode when the approach is ``data``.

        Only safe (read-only) methods are intercepted so that POST/PUT/DELETE
        action endpoints always run their normal handler.
        """
        if request.method in ("GET", "HEAD"):
            approach = self.get_effective_approach(request)
            if approach == APPROACH_DATA:
                return self.render_data_response(request)
        return super().dispatch(request, *args, **kwargs)  # type: ignore[misc]

    def render_data_response(self, request: HttpRequest | None = None) -> JsonResponse:
        """Build the codec-encoded JSON payload response.

        Envelope::

            {
              "status": 200,
              "message": "Success",
              "data": {
                "approach": "data",
                "encoded": "fusion_v1:…",
                "schema": {…},
                "data": {…},
                "meta": { component, approach, fragment_name, language, module }
              }
            }
        """
        request = request or getattr(self, "request", None)
        payload = self.data_loader.load(self, request=request)
        meta = self.get_data_meta()
        # Merge custom-action fields into meta when present.
        action = self.get_data_action(payload)
        if action:
            meta.update(action)

        encoded = payload.encode()
        response = fusion_json_response(
            data={
                "approach": APPROACH_DATA,
                "encoded": encoded,
                "schema": payload.schema,
                "data": payload.data,
                "meta": meta,
            },
            status=200,
        )
        if request is not None and is_htmx_request(request):
            response["HX-Partial"] = "true"
        return response


class DataApproachComponent(DataApproachMixin, RoutableComponent):
    """Full-page routable component with the Data Approach contract."""

    pass


class DataApproachFragment(DataApproachMixin, FragmentComponent):
    """Fragment component with the Data Approach contract."""

    pass


__all__ = [
    "DataApproachMixin",
    "DataApproachComponent",
    "DataApproachFragment",
]
