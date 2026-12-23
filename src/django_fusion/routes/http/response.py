import json
import logging
from collections.abc import Generator, Iterable
from typing import Any

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.http.response import (
    HttpResponse,
    HttpResponseRedirectBase,
    StreamingHttpResponse,
)

logger = logging.getLogger(__name__)

from django_fusion.plugins.htmx.core import HtmxDetails, ServerSentEvent

# ============================================================================
# HTMX RESPONSE CLASSES
# ============================================================================
EventStream = Iterable["ServerSentEvent"] | Generator["ServerSentEvent", None, None]


class HttpResponseStopPolling(HttpResponse):
    """HTMX-only: Stop polling (status 286)."""

    status_code = 286
    reason_phrase = "Stop Polling"


class HttpResponseClientRedirect(HttpResponseRedirectBase):
    """HTMX client-side redirect via HX-Redirect."""

    status_code = 200

    def __init__(self, redirect_to: str, *args: Any, **kwargs: Any) -> None:
        super().__init__(redirect_to, *args, **kwargs)
        self["HX-Redirect"] = self["Location"]
        del self["Location"]


class HttpResponseClientRefresh(HttpResponse):
    """HTMX full page refresh."""

    def __init__(self) -> None:
        super().__init__()
        self["HX-Refresh"] = "true"


class HttpResponseLocation(HttpResponseRedirectBase):
    """Advanced HTMX redirect with swap/target control."""

    status_code = 200

    def __init__(
        self,
        redirect_to: str,
        *args: Any,
        source: str | None = None,
        event: str | None = None,
        target: str | None = None,
        swap: str | None = None,
        select: str | None = None,
        values: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(redirect_to, *args, **kwargs)
        spec: dict[str, Any] = {"path": self["Location"]}
        del self["Location"]

        for key, value in {
            "source": source,
            "event": event,
            "target": target,
            "swap": swap,
            "select": select,
            "headers": headers,
            "values": values,
        }.items():
            if value:
                spec[key] = value

        self["HX-Location"] = json.dumps(spec, cls=DjangoJSONEncoder)


class HttpResponseServerSentEvents(StreamingHttpResponse):
    """Streaming response for SSE events."""

    def __init__(self, stream: EventStream, *args: Any, **kwargs: Any) -> None:
        def event_generator():
            for event in stream:
                yield event.encode() if isinstance(event, ServerSentEvent) else event

        super().__init__(
            content=event_generator(), content_type="text/event-stream", *args, **kwargs
        )
        self["Cache-Control"] = "no-cache"
        self["X-Accel-Buffering"] = "no"


def _get_security_headers() -> dict[str, str]:
    """Build standard security headers from Django settings.

    Settings:
    - FUSION_SECURITY_HEADERS (dict): Custom headers to add/override
    - FUSION_CSP (str): Custom CSP policy string
    - FUSION_HSTS_MAX_AGE (int): HSTS max-age in seconds (default: 31536000 = 1 year)
    - FUSION_HSTS_INCLUDE_SUBDOMAINS (bool): Include subdomains in HSTS (default: True)
    - FUSION_HSTS_PRELOAD (bool): HSTS preload directive (default: False)
    - FUSION_REFERRER_POLICY (str): Referrer-Policy value (default: "strict-origin-when-cross-origin")
    - FUSION_PERMISSIONS_POLICY (str): Permissions-Policy value
    - FUSION_X_FRAME_OPTIONS (str): X-Frame-Options value (default: "DENY")
    """
    headers = {}

    # X-Frame-Options
    headers["X-Frame-Options"] = getattr(
        settings, "FUSION_X_FRAME_OPTIONS", "DENY"
    )

    # X-Content-Type-Options
    headers["X-Content-Type-Options"] = "nosniff"

    # X-XSS-Protection (legacy but still useful for older browsers)
    headers["X-XSS-Protection"] = "1; mode=block"

    # Referrer-Policy
    headers["Referrer-Policy"] = getattr(
        settings, "FUSION_REFERRER_POLICY", "strict-origin-when-cross-origin"
    )

    # Permissions-Policy (Feature-Policy)
    permissions_policy = getattr(settings, "FUSION_PERMISSIONS_POLICY", None)
    if permissions_policy:
        headers["Permissions-Policy"] = permissions_policy

    # HSTS (Strict-Transport-Security) - only add in production/HTTPS
    hsts_max_age = getattr(settings, "FUSION_HSTS_MAX_AGE", 31536000)
    hsts_include_subdomains = getattr(settings, "FUSION_HSTS_INCLUDE_SUBDOMAINS", True)
    hsts_preload = getattr(settings, "FUSION_HSTS_PRELOAD", False)
    if hsts_max_age > 0:
        hsts_value = f"max-age={hsts_max_age}"
        if hsts_include_subdomains:
            hsts_value += "; includeSubDomains"
        if hsts_preload:
            hsts_value += "; preload"
        headers["Strict-Transport-Security"] = hsts_value

    return headers


def _get_csp_header() -> str:
    """Get CSP header from settings or use secure default."""
    return getattr(
        settings,
        "FUSION_CSP",
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; "
        "img-src 'self' data:; "
        "font-src 'self'; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )


class HtmxResponseMixin:
    """HTMX-aware view mixin with CSP and security headers."""

    # Override these in subclasses for custom behavior
    csp_header: str | None = None
    security_headers: dict[str, str] | None = None

    def dispatch(self, request, *args, **kwargs):
        request.htmx = getattr(request, "htmx", HtmxDetails(request))

        response = super().dispatch(request, *args, **kwargs)

        # Apply CSP
        csp = self.csp_header or _get_csp_header()
        if not response.headers.get("Content-Security-Policy"):
            response["Content-Security-Policy"] = csp

        # Apply security headers
        for header, value in (self.security_headers or _get_security_headers()).items():
            if not response.headers.get(header):
                response[header] = value

        return response
