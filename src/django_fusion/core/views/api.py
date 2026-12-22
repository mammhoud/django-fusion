"""Shared API views: ``json_view``, ``ApiView``, and ``LayoutViewMixin``.

The JSON shape is the de-facto contract::

    {"status": <int>, "message": <str>, "data": <Any>}

and is produced by ``fusion_json_response`` so library, product, and
Django Ninja APIs never disagree.
"""

from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from django.http import HttpRequest, HttpResponse, HttpResponseBase, HttpResponseNotAllowed
from django.views import View

from django_fusion.routes.rendering.renderers import fusion_json_response


def _unpack_result(result: Any) -> tuple[Any, int, Any]:
    """Normalize a view result into (data, status, extra kwargs)."""
    if isinstance(result, (HttpResponse, HttpResponseBase)):
        return result, None, {}
    if isinstance(result, tuple) and result:
        data = result[0]
        status = 200
        extra: dict[str, Any] = {}
        if len(result) > 1:
            status = result[1]
        if len(result) > 2:
            second = result[2]
            if isinstance(second, dict):
                extra = second
            else:
                extra = {"message": second}
        return data, status, extra
    return result, None, {}


def json_view(func: Callable[..., Any] | None = None, *, methods: list[str] | None = None):
    """Decorator that wraps a function view in the fusion JSON envelope.

    Supported signatures (all optional)::

        @json_view
        def my_view(request): ...

        @json_view
        def my_view(request):
            return {"status": 200, "data": {...}}

        @json_view
        def my_view(request):
            return {"data": {...}}

        @json_view
        def my_view(request):
            return ({"data": {...}}, 201)

        @json_view
        def my_view(request):
            return ({"data": {...}}, 201, "Created")

    If the view returns an ``HttpResponse``, it is passed through unchanged.
    """

    def decorator(view_func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(view_func)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
            if methods and request.method not in methods:
                return HttpResponseNotAllowed([m.upper() for m in methods])
            result = view_func(request, *args, **kwargs)
            data, status, extra = _unpack_result(result)
            if not isinstance(data, (dict, list, str, int, float, bool, type(None))):
                return data
            if status is None:
                status = 200
            return fusion_json_response(data, status=status, **extra)

        return wrapper

    if func is None:
        return decorator
    return decorator(func)


class ApiView(View):
    """Base class for JSON API views built on the fusion envelope.

    Subclasses implement ``get_payload(request, *args, **kwargs)`` (or a
    ``payload()`` method) and may override ``respond(...)``. Supported HTTP
    methods are ``get``, ``post``, ``put``, ``patch``, ``delete``; the
    payload is taken from ``get_payload`` for all of them unless the
    subclass overrides the method handlers.
    """

    #: Called for every method unless the subclass overrides the handler.
    def get_payload(self, request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
        raise NotImplementedError("ApiView subclasses must implement get_payload")

    def respond(
        self,
        data: Any,
        *,
        status: int = 200,
        message: str | None = None,
        **kwargs: Any,
    ):
        return fusion_json_response(data, status=status, message=message, **kwargs)

    def _render_payload(self, payload: Any):
        data, status, extra = _unpack_result(payload)
        if data is None and status is None and not extra:
            # Already a response (or nothing).
            return payload
        if status is None:
            status = 200
        return self.respond(data, status=status, **extra)

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any):
        return self._render_payload(self.get_payload(request, *args, **kwargs))

    def post(self, request: HttpRequest, *args: Any, **kwargs: Any):
        return self._render_payload(self.get_payload(request, *args, **kwargs))

    def put(self, request: HttpRequest, *args: Any, **kwargs: Any):
        return self._render_payload(self.get_payload(request, *args, **kwargs))

    def patch(self, request: HttpRequest, *args: Any, **kwargs: Any):
        return self._render_payload(self.get_payload(request, *args, **kwargs))

    def delete(self, request: HttpRequest, *args: Any, **kwargs: Any):
        return self._render_payload(self.get_payload(request, *args, **kwargs))


class LayoutViewMixin:
    """Resolve ``effective_layout`` and ``effective_fragment_name``.

    Mixin for page-ish views: when the view has a page-like object
    (``get_page()`` or ``page``), the page wins; otherwise the view's own
    ``layout`` / ``fragment_name`` class attributes are used.
    """

    layout: str = "default"
    fragment_name: str | None = None

    def get_page(self) -> Any | None:
        return None

    def effective_layout(self) -> str:
        page = self.get_page()
        if page is not None:
            value = getattr(page, "effective_layout", None)
            if value is None:
                value = getattr(page, "layout", None)
            if value:
                return str(value)
        return str(self.layout)

    def effective_fragment_name(self) -> str | None:
        page = self.get_page()
        if page is not None:
            value = getattr(page, "fragment_name", None)
            if value:
                return str(value)
            model = getattr(page, "_meta", None)
            if model is not None and model.model_name:
                return f"{model.app_label}.{model.model_name}"
        if self.fragment_name:
            return str(self.fragment_name)
        return None

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = kwargs
        context = dict(context)
        context["layout"] = self.effective_layout()
        fragment_name = self.effective_fragment_name()
        if fragment_name:
            context["fragment_name"] = fragment_name
        return context


__all__ = ["ApiView", "LayoutViewMixin", "json_view"]
