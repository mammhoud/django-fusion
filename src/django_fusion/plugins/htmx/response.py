"""Complete HTMX response-header helper set with validation."""

from __future__ import annotations

import json
import re
from typing import Any, Literal, TypeVar

from django.core.serializers.json import DjangoJSONEncoder
from django.http.response import HttpResponseBase
from django.utils.cache import patch_vary_headers
from django.utils.safestring import SafeString, mark_safe

_HTMX_RESPONSE = TypeVar("_HTMX_RESPONSE", bound=HttpResponseBase)

_SWAP_RE = re.compile(
    r"^(innerHTML|outerHTML|beforebegin|afterbegin|beforeend|afterend|delete|none|morph)"
    r"(\s+[A-Za-z][\w:-]*(?::[^\s]+)?)*$"
)
_SELECTOR_FORBIDDEN = re.compile(r"[\r\n\x00<>`]")
_TRIGGER_EVENT_RE = re.compile(r"^[A-Za-z_][\w:.\-]*$")


def _validate_selector(selector: str, *, what: str = "selector") -> str:
    if not isinstance(selector, str) or not selector.strip():
        raise ValueError(f"{what} must be a non-empty CSS selector")
    if _SELECTOR_FORBIDDEN.search(selector):
        raise ValueError(f"Invalid {what}: {selector!r}")
    return selector


def validate_swap(spec: str) -> str:
    """Validate an HTMX swap specification (style + optional modifiers)."""
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError("swap specification must be a non-empty string")
    if not _SWAP_RE.match(spec.strip()):
        raise ValueError(f"Invalid HTMX swap specification: {spec!r}")
    return spec.strip()


def validate_selector(selector: str) -> str:
    """Validate a CSS selector used by target/include/indicator attributes."""
    return _validate_selector(selector)


def validate_trigger(spec: str) -> str:
    """Validate an ``hx-trigger`` / event-trigger expression."""
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError("trigger specification must be a non-empty string")
    if re.search(r"[\r\n\x00<>\"]", spec):
        raise ValueError(f"Invalid HTMX trigger specification: {spec!r}")
    return spec.strip()


def _validate_method(method: str) -> str:
    if not isinstance(method, str) or not method.strip():
        raise ValueError("HTTP method must be a non-empty string")
    return method.strip().lower()


def _json_header(payload: Any) -> str:
    return json.dumps(payload, cls=DjangoJSONEncoder, separators=(",", ":"))


def push_url(response: _HTMX_RESPONSE, url: str | Literal[False]) -> _HTMX_RESPONSE:
    """Push a URL to browser history (``False`` disables the push)."""
    if url is False:
        response["HX-Push-Url"] = "false"
        return response
    if not isinstance(url, str) or not url:
        raise ValueError("push_url expects a non-empty URL or False")
    response["HX-Push-Url"] = url
    return response


def replace_url(response: _HTMX_RESPONSE, url: str | Literal[False]) -> _HTMX_RESPONSE:
    """Replace the current URL in browser history (``False`` disables it)."""
    if url is False:
        response["HX-Replace-Url"] = "false"
        return response
    if not isinstance(url, str) or not url:
        raise ValueError("replace_url expects a non-empty URL or False")
    response["HX-Replace-Url"] = url
    return response


def redirect(response: _HTMX_RESPONSE, url: str) -> _HTMX_RESPONSE:
    """Full client-side redirect via ``HX-Redirect``."""
    if not isinstance(url, str) or not url:
        raise ValueError("redirect expects a non-empty URL")
    response["HX-Redirect"] = url
    return response


def refresh(response: _HTMX_RESPONSE) -> _HTMX_RESPONSE:
    """Force a full page refresh."""
    response["HX-Refresh"] = "true"
    return response


def location(
    response: _HTMX_RESPONSE,
    path: str,
    *,
    source: str | None = None,
    event: str | None = None,
    handler: str | None = None,
    target: str | None = None,
    swap: str | None = None,
    values: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    select: str | None = None,
) -> _HTMX_RESPONSE:
    """Client-side navigation to *path* with optional swap context."""
    if not isinstance(path, str) or not path:
        raise ValueError("location expects a non-empty path")
    payload: dict[str, Any] = {"path": path}
    if source is not None:
        if source not in ("get", "post", "put", "patch", "delete"):
            raise ValueError(f"Invalid location source: {source!r}")
        payload["source"] = source
    if event is not None:
        payload["event"] = validate_trigger(event)
    if handler is not None:
        payload["handler"] = handler
    if target is not None:
        payload["target"] = _validate_selector(target, what="target selector")
    if swap is not None:
        payload["swap"] = validate_swap(swap)
    if values is not None:
        payload["values"] = values
    if headers is not None:
        payload["headers"] = headers
    if select is not None:
        payload["select"] = _validate_selector(select, what="select selector")
    response["HX-Location"] = _json_header(payload)
    return response


def _validate_trigger_event(name: str) -> str:
    if not isinstance(name, str) or not _TRIGGER_EVENT_RE.match(name):
        raise ValueError(f"Invalid client event name: {name!r}")
    return name


def trigger_client_event(
    response: _HTMX_RESPONSE,
    name: str,
    params: dict[str, Any] | None = None,
    *,
    after: Literal["receive", "settle", "swap"] = "receive",
    encoder: type[json.JSONEncoder] = DjangoJSONEncoder,
) -> _HTMX_RESPONSE:
    """Merge a client event into the appropriate ``HX-Trigger*`` header."""
    _validate_trigger_event(name)
    params = params or {}
    header_map = {
        "receive": "HX-Trigger",
        "settle": "HX-Trigger-After-Settle",
        "swap": "HX-Trigger-After-Swap",
    }
    if after not in header_map:
        raise ValueError(f"after must be one of {tuple(header_map)}; got {after!r}")
    header = header_map[after]
    current = response.headers.get(header, "{}")
    try:
        data = json.loads(current)
        if not isinstance(data, dict):
            data = {}
    except (json.JSONDecodeError, TypeError):
        data = {}
    if name in data and isinstance(data[name], dict) and isinstance(params, dict):
        data[name] = {**data[name], **params}
    else:
        data[name] = params
    response.headers[header] = json.dumps(data, cls=encoder)
    return response


def reswap(response: _HTMX_RESPONSE, spec: str) -> _HTMX_RESPONSE:
    """Override the swap strategy for this response."""
    response["HX-Reswap"] = validate_swap(spec)
    return response


def retarget(response: _HTMX_RESPONSE, selector: str) -> _HTMX_RESPONSE:
    """Override the target element for this response."""
    response["HX-Retarget"] = _validate_selector(selector, what="target selector")
    return response


def reselect(response: _HTMX_RESPONSE, selector: str) -> _HTMX_RESPONSE:
    """Override the HTML selection of the response body."""
    response["HX-Reselect"] = _validate_selector(selector, what="select selector")
    return response


def stop_polling(response: _HTMX_RESPONSE) -> _HTMX_RESPONSE:
    """Stop polling with HTMX's 286 status code."""
    response.status_code = 286
    return response


def no_content(response: _HTMX_RESPONSE) -> _HTMX_RESPONSE:
    """Return 204 No Content (no swap)."""
    response.status_code = 204
    return response


def set_status(response: _HTMX_RESPONSE, status: int) -> _HTMX_RESPONSE:
    """Set an HTTP status after validating it is in range."""
    if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
        raise ValueError(f"Invalid HTTP status code: {status!r}")
    response.status_code = status
    return response


def set_header(response: _HTMX_RESPONSE, name: str, value: Any) -> _HTMX_RESPONSE:
    """Set an allowed header (``HX-*`` or ``Vary``)."""
    if not isinstance(name, str) or not name:
        raise ValueError("Header name must be a non-empty string")
    if not (name.startswith("HX-") or name == "Vary"):
        raise ValueError(f"Header {name!r} is not allowed; only HX-* headers are accepted")
    if "\r" in str(value) or "\n" in str(value):
        raise ValueError("Header value must not contain newlines")
    response[name] = str(value)
    return response


def vary_on_htmx(response: _HTMX_RESPONSE) -> _HTMX_RESPONSE:
    """Add ``HX-Request`` to the ``Vary`` header (merge-safe)."""
    patch_vary_headers(response, ("HX-Request",))
    return response


def oob(
    html: str,
    *,
    swap: str = "true",
    selector: str | None = None,
) -> SafeString:
    """Mark an HTML fragment as an out-of-band swap.

    Accepts HTMX's ``true`` value or a swap strategy; an optional *selector*
    is appended as ``strategy:#selector``.
    """
    if not isinstance(html, str) or not html.strip():
        raise ValueError("oob expects non-empty HTML")
    if swap == "true":
        value = "true"
    else:
        value = validate_swap(swap)
    if selector:
        sel = _validate_selector(selector, what="OOB selector")
        if not sel.startswith("#") and not sel.startswith(".") and "[" not in sel:
            sel = f"#{sel}"
        strategy = value if value != "true" else "outerHTML"
        value = f"{strategy}:{sel}"

    match = re.search(r"<([A-Za-z][\w:-]*)(\s[^<>]*?)?/?>", html)
    if not match:
        # Plain text / no root element: wrap in a neutral container.
        container = f'<template hx-swap-oob="{value}">{html}</template>'
        return mark_safe(container)
    start, end = match.span()
    tag = match.group(0)
    if tag.endswith("/>"):
        replacement = f'{tag[:-2]} hx-swap-oob="{value}"/>'
    else:
        replacement = f'{tag[:-1]} hx-swap-oob="{value}">'
    return mark_safe(html[:start] + replacement + html[end:])


__all__ = [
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
