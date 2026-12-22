"""
HTMX plugin for django-fusion fragments
=======================================

Provides HTMX request detection, the expanded ``HtmxDetails`` wrapper, SSE
helpers, the complete HTMX response helper set, and ``render_strategy``.

Usage::

    from django_fusion.plugins.htmx import HtmxDetails, is_htmx_request

    def my_view(request):
        if is_htmx_request(request):
            target = request.htmx.target
            ...
"""

from .core import (
    HtmxDetails,
    ServerSentEvent,
    SSEMixin,
    is_fragment_request,
    is_htmx_request,
    supports_htmx,
    supports_sse,
)
from .rendering import RenderStrategy, render_strategy
from .response import (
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
    "RenderStrategy",
    "SSEMixin",
    "ServerSentEvent",
    "is_fragment_request",
    "is_htmx_request",
    "location",
    "no_content",
    "oob",
    "push_url",
    "redirect",
    "refresh",
    "replace_url",
    "render_strategy",
    "reselect",
    "reswap",
    "retarget",
    "set_header",
    "set_status",
    "stop_polling",
    "supports_htmx",
    "supports_sse",
    "trigger_client_event",
    "validate_selector",
    "validate_swap",
    "validate_trigger",
    "vary_on_htmx",
]
