"""HTMX request detection, request wrapper, SSE, and response helpers."""

from __future__ import annotations

import asyncio
import json
import logging
import warnings
from collections.abc import Iterable
from typing import Any
from urllib.parse import unquote

from django.core.serializers.json import DjangoJSONEncoder
from django.http.request import HttpRequest
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


# ============================================================================
# DETECTION
# ============================================================================


def is_htmx_request(request: HttpRequest) -> bool:
    """Return ``True`` when the request carries ``HX-Request: true``.

    Header comparison is case-insensitive (HTMX clients have shipped both
    ``true`` and ``True``).
    """
    value = request.headers.get("HX-Request")
    return value is not None and str(value).strip().lower() == "true"


def is_fragment_request(request: HttpRequest) -> bool:
    """Return ``True`` for HTMX or Unpoly fragment requests."""
    return is_htmx_request(request) or "X-Up-Version" in request.headers


def supports_htmx(request: HttpRequest) -> bool:
    """Check HTMX support and warn callers to use ``is_htmx_request``.

    Deprecated since the canonical predicate is ``is_htmx_request``.
    """
    warnings.warn(
        "supports_htmx() is deprecated; use is_htmx_request() instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    return is_htmx_request(request)


def supports_sse(request: HttpRequest) -> bool:
    """Check if client accepts Server-Sent Events."""
    accept = request.headers.get("Accept", "") or ""
    return "text/event-stream" in accept


# ============================================================================
# REQUEST WRAPPER
# ============================================================================


def _truthy(value: Any) -> bool:
    return value is not None and str(value).strip().lower() in ("true", "1", "on", "yes")


class HtmxDetails:
    """Expanded HTMX request details with URI decoding support."""

    def __init__(self, request: HttpRequest) -> None:
        self.request = request

    def __bool__(self) -> bool:
        return is_htmx_request(self.request)

    @property
    def is_htmx(self) -> bool:
        return is_htmx_request(self.request)

    @property
    def boosted(self) -> bool:
        return _truthy(self._get_header("HX-Boosted"))

    @property
    def current_url(self) -> str | None:
        return self._get_header("HX-Current-URL")

    @property
    def target(self) -> str | None:
        return self._get_header("HX-Target")

    @property
    def trigger(self) -> str | None:
        return self._get_header("HX-Trigger")

    @property
    def trigger_name(self) -> str | None:
        return self._get_header("HX-Trigger-Name")

    @property
    def prompt(self) -> str | None:
        return self._get_header("HX-Prompt")

    @property
    def history_restore(self) -> bool:
        return _truthy(self._get_header("HX-History-Restore-Request"))

    @property
    def triggering_event(self) -> Any:
        value = self._get_header("Triggering-Event")
        if value:
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                pass
        return None

    @property
    def method(self) -> str:
        """Effective HTTP method honoring override headers and ``_method``."""
        override = (
            self.request.headers.get("X-HTTP-Method-Override")
            or self.request.headers.get("X-Method-Override")
        )
        if override:
            return str(override).strip().upper()
        request_method = str(getattr(self.request, "method", "GET")).upper()
        if request_method in ("GET", "POST"):
            value: Any = None
            try:
                value = self.request.GET.get("_method")
            except Exception:  # noqa: BLE001
                value = None
            if not value and request_method == "POST":
                try:
                    value = self.request.POST.get("_method")
                except Exception:  # noqa: BLE001
                    value = None
            if value:
                return str(value).strip().upper()
        return request_method

    @property
    def is_get(self) -> bool:
        return self.method == "GET"

    @property
    def is_post(self) -> bool:
        return self.method == "POST"

    @property
    def wants_fragment(self) -> bool:
        """True when the client wants a fragment rather than a full page."""
        return self.is_htmx and not self.boosted and not self.history_restore

    @property
    def is_oob(self) -> bool:
        """True when the request/response context is an out-of-band swap."""
        header = self.request.headers.get("HX-Swap-OOB")
        if header is not None and _truthy(header):
            return True
        try:
            body = self.request.body
        except Exception:  # noqa: BLE001
            return False
        if not body:
            return False
        try:
            text = body.decode("utf-8", errors="ignore")
        except Exception:  # noqa: BLE001
            return False
        return "hx-swap-oob" in text

    def _get_header(self, name: str) -> str | None:
        """Get a header value and URI-decode it when encoded."""
        value = self.request.headers.get(name)
        if value in (None, ""):
            return None
        if self.request.headers.get(f"{name}-URI-AutoEncoded") == "true" or "%" in value:
            try:
                return unquote(value)
            except Exception:  # noqa: BLE001
                return value
        return value


# ============================================================================
# SSE
# ============================================================================


class ServerSentEvent:
    """Single SSE-compatible event with HTMX extensions."""

    def __init__(
        self,
        data: Any = None,
        html: str | None = None,
        event: str | None = None,
        event_id: str | None = None,
        retry: int | None = None,
        comment: str | None = None,
        head: str | None = None,
        preload: list[str] | None = None,
        target: str | None = None,
        encoder: type[json.JSONEncoder] = DjangoJSONEncoder,
    ):
        self.data = data
        self.html = html
        self.event = event
        self.id = event_id
        self.retry = retry
        self.comment = comment
        self.head = head
        self.preload = preload
        self.target = target
        self.encoder = encoder

    def encode(self) -> bytes:
        """Serialize to SSE wire format."""
        lines = []

        if self.comment:
            lines.append(f": {self.comment}")
        if self.id:
            lines.append(f"id: {self.id}")
        if self.event:
            lines.append(f"event: {self.event}")
        if self.retry:
            lines.append(f"retry: {self.retry}")
        if self.head:
            lines.append(f"head: {json.dumps(self.head)}")
        if self.preload:
            lines.append(f"preload: {json.dumps(self.preload)}")
        if self.target:
            lines.append(f"target: {self.target}")

        if self.html:
            for line in self.html.splitlines():
                lines.append(f"data: {line}")
        elif self.data is not None and self.data != "":
            if not isinstance(self.data, str):
                try:
                    self.data = json.dumps(self.data, cls=self.encoder)
                except Exception:  # noqa: BLE001
                    self.data = str(self.data)
            for line in self.data.splitlines():
                lines.append(f"data: {line}")

        return "\n".join(lines).encode("utf-8") + b"\n\n"


class SSEMixin:
    """Reusable SSE response mixin."""

    @staticmethod
    def build_sse_event(event: str, data: dict) -> ServerSentEvent:
        """Create SSE event with data."""
        return ServerSentEvent(event=event, data=data, retry=3000)

    def _sse_stream_response(self, events, content_type: str, approach: str | None = None):
        """Build a StreamingHttpResponse from encoded SSE events.

        When *approach* is given it is pushed onto the response as the
        ``X-Fusion-Approach`` header so the HTMX bridge can read the
        negotiated approach (SSE-driven approach negotiation).
        """
        from django.http import StreamingHttpResponse

        def stream():
            try:
                for item in events:
                    yield item.encode()
            except (asyncio.CancelledError, GeneratorExit):
                return

        response = StreamingHttpResponse(stream(), content_type=content_type)
        if approach is not None:
            response["X-Fusion-Approach"] = approach
        return response

    def sse_response(self, event: str, data: dict, approach: str | None = None):
        """Create StreamingHttpResponse with single SSE event.

        *approach* (``render`` / ``data``) sets the ``X-Fusion-Approach``
        response header.
        """
        event_obj = self.build_sse_event(event, data)
        return self._sse_stream_response([event_obj], "text/event-stream", approach=approach)

    def sse_stream(self, events: Iterable[ServerSentEvent], approach: str | None = None):
        """Create StreamingHttpResponse from a sequence of SSE events.

        The generator exits cleanly on client disconnect (``GeneratorExit``)
        and ASGI cancellation.
        """
        return self._sse_stream_response(events, "text/event-stream", approach=approach)

    def send_notify(self, message: str, level: str = "error", approach: str | None = None, **extra):
        """Send notification event."""
        data = {"message": message, "level": level, **extra}
        return self.sse_response("notify", data, approach=approach)

    def send_redirect(self, url: str, approach: str | None = None, **extra):
        """Send redirect event."""
        data = {"url": url, **extra}
        return self.sse_response("redirect", data, approach=approach)

    def send_fragment(
        self,
        target: str,
        template: str | None = None,
        html: str | None = None,
        context: dict | None = None,
        swap: str | None = None,
        oob: bool | str = False,
        **extra,
    ):
        """Send HTML fragment update, optionally out-of-band."""
        if html is None and template:
            html = render_to_string(template, context or {})
        elif html is None:
            raise ValueError("Either template or html must be provided")

        if oob:
            from .response import oob as mark_oob

            swap_spec = oob if isinstance(oob, str) else (swap or "true")
            html = str(mark_oob(html, swap=swap_spec))

        data: dict[str, Any] = {"target": target, "html": html, **extra}
        if swap:
            from .response import validate_swap

            data["swap"] = validate_swap(swap)
        if oob:
            data["oob"] = True
        return self.sse_response("fragment", data, approach=extra.get("approach"))

    def send_alpine_store_event(
        self,
        target: str,
        store: str,
        payload: Any,
        **extra,
    ):
        """Push an Alpine store update over the SSE stream."""
        data = {"target": target, "store": store, "payload": payload, **extra}
        return self.sse_response("alpine-store", data)

    def close(self) -> ServerSentEvent:
        """Build an SSE ``close`` event (clients close the stream)."""
        return ServerSentEvent(event="close", data={"status": "closed"})

    def reconnect(self, retry_ms: int = 3000) -> ServerSentEvent:
        """Build an SSE event instructing the client to reconnect after *retry_ms*."""
        if isinstance(retry_ms, bool) or not isinstance(retry_ms, int) or retry_ms <= 0:
            raise ValueError("retry_ms must be a positive integer")
        return ServerSentEvent(retry=retry_ms, comment="reconnect")


# Re-export the response helpers from the dedicated module for compatibility
# with the historical ``plugins.htmx.core`` import path.
from .response import (  # noqa: E402
    location,
    no_content,
    oob,
    push_url,
    redirect,
    refresh,
    replace_url,
    reselect,
    reswap,
    retarget,
    set_header,
    set_status,
    stop_polling,
    trigger_client_event,
    validate_selector,
    validate_swap,
    validate_trigger,
    vary_on_htmx,
)

__all__ = [
    "HtmxDetails",
    "SSEMixin",
    "ServerSentEvent",
    "is_fragment_request",
    "is_htmx_request",
    "supports_htmx",
    "supports_sse",
    "location",
    "no_content",
    "oob",
    "push_url",
    "redirect",
    "refresh",
    "replace_url",
    "reselect",
    "reswap",
    "retarget",
    "set_header",
    "set_status",
    "stop_polling",
    "trigger_client_event",
    "validate_selector",
    "validate_swap",
    "validate_trigger",
    "vary_on_htmx",
]
