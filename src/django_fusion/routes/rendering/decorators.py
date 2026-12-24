"""
Function-view decorators for django-fusion rendering.

The class-based roads (``Application.respond``, ``APISViewMixin``,
``FusionPageView``) already expose the dual-mode contract.  ``fusion_view``
brings the same option to **plain function views** — the common case for
small product endpoints — so a single view function can respond as either:

* **Render-first (component road)** — server-rendered HTML from a template,
  with ``data`` in the context (``fusion_render_first=True``), or
* **Data API road** — the codec-encoded JSON payload
  (``fusion_render_first=False`` / JSON client).

The mode is resolved by the canonical :func:`resolve_render_first` chain
(header override → session preference → per-view default → setting), so the
decorator never re-implements mode resolution.

Usage::

    from django_fusion.routes.rendering.decorators import fusion_view

    @fusion_view(template_name="components/products/list.html")
    def product_list(request):
        return {"products": Product.objects.all(), "total": 42}

    # GET /products/?X-Fusion-Render-First=true   → rendered HTML component
    # GET /products/?X-Fusion-Render-First=false  → {status, message, data:{encoded,...}}
"""

from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from django.http import HttpRequest, HttpResponse
from django.template.loader import render_to_string

from django_fusion.routes.rendering.approach import resolve_approach
from django_fusion.routes.rendering.renderers import fusion_json_response
from django_fusion.routes.rendering.session import FusionCodec
from django_fusion.integrations.inertia.middleware import HandleInertiaRequests

__all__ = ["fusion_view", "dual_mode", "inertia_view"]


def fusion_view(
    *,
    template_name: str | None = None,
    fusion_render_first: bool | None = None,
    force_data_mode: bool = False,
    message: str | None = None,
    context_processors: list[Callable] | None = None,
) -> Callable[[Callable[..., Any]], Callable[..., HttpResponse]]:
    """Decorate a plain function view with the dual-mode response contract.

    The wrapped view must **return a plain Python object** (dict / list /
    ORM values).  ``fusion_view`` decides what to send:

    * ``True``  (render-first) → ``HttpResponse`` built from
      ``template_name`` with ``{"data": <returned object>, "request": …}``
      merged into the context.  Without a template it falls back to a JSON
      payload marked ``rendered=False`` rather than crashing.
    * ``False`` (data API) → ``fusion_json_response`` shaped
      ``{status, message, data: {encoded, data, view_name}}`` where
      ``encoded`` is ``FusionCodec.encode(...)``.

    Keyword options:

    * ``template_name`` — component template for the render-first road.
    * ``fusion_render_first`` — per-view default (``None`` → the Django
      ``FUSION_RENDER_FIRST`` setting / session / header decide).
    * ``force_data_mode`` — hard override to the data-API road.
    * ``message`` — optional message on JSON responses.
    * ``context_processors`` — extra callables ``(request) -> dict`` merged
      into the render-first context.

    If the wrapped view already returns an ``HttpResponse`` (e.g. a
    redirect), it is passed through untouched.
    """

    def decorator(view_func: Callable[..., Any]) -> Callable[..., HttpResponse]:
        @wraps(view_func)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
            result = view_func(request, *args, **kwargs)
            if isinstance(result, HttpResponse):
                return result

            # Map the legacy bool fusion_render_first to an approach string.
            default_approach: str | None = None
            if fusion_render_first is not None:
                default_approach = "render" if fusion_render_first else "data"

            approach = resolve_approach(
                request,
                force_data=force_data_mode,
                default=default_approach,
                setting_default="render",
            )

            if approach != "render":
                payload: dict[str, Any] = {
                    "encoded": FusionCodec.encode(result),
                    "data": result,
                    "view_name": view_func.__name__,
                }
                return fusion_json_response(payload, message=message)

            if not template_name:
                payload = {"rendered": False, "reason": "no-template", "data": result}
                return fusion_json_response(
                    payload, message=message or "Component response unavailable"
                )

            base_context: dict[str, Any] = {
                "data": result,
                "request": request,
                "fusion_render_first": True,
                "fusion_approach": "render",
            }
            for processor in context_processors or []:
                try:
                    base_context.update(processor(request) or {})
                except Exception:  # noqa: BLE001 - processors must never break a page
                    continue
            html = render_to_string(template_name, base_context, request=request)
            return HttpResponse(html, status=200)

        return wrapper

    return decorator


# Backwards-friendly alias: the plugin name used across the docs.
dual_mode = fusion_view


def inertia_view(
    *,
    component: str,
    require_auth: bool = False,
    login_url: str = "/login/",
) -> Callable[[Callable[..., Any]], Callable[..., HttpResponse]]:
    """Decorate a plain function view to render an Inertia TSX component.

    The wrapped view must return a plain Python object (dict / list / ORM
    values) that becomes the Inertia page ``props``. The decorator builds the
    full Inertia response (shared props + view props) via ``inertia_render``.

    Usage::

        from django_fusion.routes.rendering.decorators import inertia_view

        @inertia_view(component="Dashboard")
        def dashboard(request):
            return {"stats": stats}

    Keyword options:

    * ``component`` — the Inertia TSX component name (e.g. ``"Dashboard"``).
    * ``require_auth`` — redirect unauthenticated users to ``login_url``.
    * ``login_url`` — login redirect target (defaults to ``"/login/"``).

    The Inertia response carries ``X-Inertia: true`` and ``Vary: X-Inertia``
    headers so the Inertia client recognises it. Shared props
    (``appName``, ``authUser``, ``flashStatus``, ``csrfToken``, ``version``)
    are merged automatically via ``HandleInertiaRequests.get_shared_props``.
    """

    def decorator(view_func: Callable[..., Any]) -> Callable[..., HttpResponse]:
        @wraps(view_func)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
            from django.shortcuts import redirect

            if require_auth and not request.user.is_authenticated:
                return redirect(login_url)

            result = view_func(request, *args, **kwargs)
            if isinstance(result, HttpResponse):
                return result

            view_props = result if isinstance(result, dict) else {}
            from django_fusion.integrations.inertia.views import inertia_render

            shared = HandleInertiaRequests.get_shared_props(request)
            props = {**shared, **view_props}
            return inertia_render(request, component, props)

        return wrapper

    return decorator
