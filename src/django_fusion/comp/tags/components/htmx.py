"""HTMX template tags — attribute helpers, CSRF, assets, and composite action.

Usage after ``{% load components %}``::

    <button {% hx_get "/items/" target="#list" swap="innerHTML" %}>Load</button>
    {% htmx_assets %}
    {% action "post" "/cart/add/" target="#cart" swap="outerHTML" %}
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from django import template
from django.utils.html import conditional_escape, format_html
from django.utils.safestring import SafeString, mark_safe

from django_fusion.comp.tags.components import register
from django_fusion.config.interactive import get_interactive_settings
from django_fusion.config.params import AttrMode, resolve_param
from django_fusion.plugins.htmx import response as htmx_response
from django_fusion.plugins.htmx.assets import render_htmx_script, resolve_htmx_assets

register = register

_EVENT_NAME_RE = re.compile(r"^[A-Za-z_][\w:.\-]*$")
_ALLOWED_ACTION_METHODS = ("get", "post", "put", "patch", "delete")


def _json_payload(payload: Any) -> str:
    text = json.dumps(payload, default=str, separators=(",", ":"))
    return text.replace("</", "<\\/")


def _meta_attrs(
    attrs: Mapping[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
    sse_target: str | None = None,
) -> list[str]:
    parts: list[str] = []
    if action:
        parts.append(str(format_html('data-fusion-action="{}"', action)))
    if sse_target:
        parts.append(str(format_html('data-fusion-sse-target="{}"', sse_target)))
    if attrs:
        parts.append(str(format_html('data-fusion-attrs="{}"', _json_payload(attrs))))
    if args is not None:
        parts.append(str(format_html('data-fusion-args="{}"', _json_payload(args))))
    return parts


def _join(parts: list[str]) -> SafeString:
    return mark_safe(" ".join(part for part in parts if part))


def _attr(name: str, value: Any, mode: AttrMode | str | None = None) -> str:
    return resolve_param(name, value, mode)


def _validate_url(url: Any) -> str:
    if not isinstance(url, str) or not url.strip():
        raise template.TemplateSyntaxError("URL must be a non-empty string")
    if any(ch in url for ch in "\r\n\x00"):
        raise template.TemplateSyntaxError("URL must not contain control characters")
    # Template literals arrive as SafeString; force a plain string so
    # ``format_html`` escapes the URL (``&`` → ``&amp;``).
    return "".join([str(url)])


def _config_script(context: template.Context) -> SafeString:
    if context.get("_fusion_interactive_config_emitted"):
        return mark_safe("")
    context["_fusion_interactive_config_emitted"] = True
    context["_fusion_htmx_config_emitted"] = True
    settings = get_interactive_settings()
    return settings.emit_script()


@register.simple_tag(takes_context=True)
def htmx_assets(
    context: template.Context,
    source: str | None = None,
    url: str | None = None,
) -> SafeString:
    """Emit the resolved HTMX runtime, extensions, and config once."""
    if context.get("_fusion_htmx_assets_emitted"):
        return mark_safe("")
    settings = get_interactive_settings()
    if not settings.htmx.enabled and not url:
        return mark_safe("")
    asset = resolve_htmx_assets(source=source, url=url)
    context["_fusion_htmx_assets_emitted"] = True
    parts: list[str] = []
    if asset:
        parts.append(str(render_htmx_script(asset)))
    parts.append(str(_config_script(context)))
    return mark_safe("".join(parts))


@register.simple_tag(takes_context=True)
def htmx_config(context: template.Context) -> SafeString:
    """Emit the interactive/HTMX config script once."""
    return _config_script(context)


def _resolve_csrf_token(context: template.Context) -> str:
    token = context.get("csrf_token")
    if token:
        return str(token)
    request = context.get("request")
    if request is None:
        return ""
    token = getattr(request, "META", {}).get("CSRF_COOKIE", "")
    if not token:
        try:
            token = request.COOKIES.get("csrftoken", "")
        except Exception:  # noqa: BLE001
            token = ""
    return str(token or "")


@register.simple_tag(takes_context=True)
def htmx_csrf(context: template.Context) -> SafeString:
    """Emit a hidden CSRF input carrying an ``hx-headers`` token."""
    token = _resolve_csrf_token(context)
    if not token:
        return mark_safe("")
    headers = json.dumps({"X-CSRFToken": token}, separators=(",", ":"))
    return format_html(
        '<input type="hidden" name="csrfmiddlewaretoken" value="{}" hx-headers="{}">',
        token,
        headers,
    )


def _method_tag(
    method: str,
    url: str,
    *,
    target: str | None = None,
    swap: str | None = None,
    trigger: str | None = None,
    indicator: str | None = None,
    include: str | None = None,
    confirm: str | None = None,
    prompt: str | None = None,
    vals: Any = None,
    headers: Any = None,
    attrs: Mapping[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
    sse_target: str | None = None,
    extra: Mapping[str, Any] | None = None,
) -> SafeString:
    url = _validate_url(url)
    parts = [str(format_html('hx-{}="{}"', method, url))]
    if target is not None:
        parts.append(_attr("hx-target", htmx_response.validate_selector(target)))
    if swap is not None:
        parts.append(_attr("hx-swap", htmx_response.validate_swap(swap)))
    if trigger is not None:
        parts.append(_attr("hx-trigger", htmx_response.validate_trigger(trigger)))
    if indicator is not None:
        parts.append(_attr("hx-indicator", htmx_response.validate_selector(indicator)))
    if include is not None:
        parts.append(_attr("hx-include", htmx_response.validate_selector(include)))
    if confirm is not None:
        parts.append(_attr("hx-confirm", str(confirm)))
    if prompt is not None:
        parts.append(_attr("hx-prompt", str(prompt)))
    if vals is not None:
        parts.append(_attr("hx-vals", vals, AttrMode.JSON if isinstance(vals, (dict, list)) else None))
    if headers is not None:
        parts.append(_attr("hx-headers", headers, AttrMode.JSON if isinstance(headers, (dict, list)) else None))
    for key, value in (extra or {}).items():
        parts.append(resolve_param(key, value))
    parts.extend(_meta_attrs(attrs, args, action, sse_target))
    return _join(parts)


@register.simple_tag
def hx_get(
    url: str,
    target: str | None = None,
    swap: str | None = None,
    trigger: str | None = None,
    indicator: str | None = None,
    include: str | None = None,
    confirm: str | None = None,
    prompt: str | None = None,
    vals: Any = None,
    headers: Any = None,
    attrs: Mapping[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
    sse_target: str | None = None,
    **extra: Any,
) -> SafeString:
    return _method_tag(
        "get", url, target=target, swap=swap, trigger=trigger, indicator=indicator,
        include=include, confirm=confirm, prompt=prompt, vals=vals, headers=headers,
        attrs=attrs, args=args, action=action, sse_target=sse_target, extra=extra,
    )


@register.simple_tag
def hx_post(
    url: str,
    target: str | None = None,
    swap: str | None = None,
    trigger: str | None = None,
    indicator: str | None = None,
    include: str | None = None,
    confirm: str | None = None,
    prompt: str | None = None,
    vals: Any = None,
    headers: Any = None,
    attrs: Mapping[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
    sse_target: str | None = None,
    **extra: Any,
) -> SafeString:
    return _method_tag(
        "post", url, target=target, swap=swap, trigger=trigger, indicator=indicator,
        include=include, confirm=confirm, prompt=prompt, vals=vals, headers=headers,
        attrs=attrs, args=args, action=action, sse_target=sse_target, extra=extra,
    )


@register.simple_tag
def hx_put(
    url: str,
    target: str | None = None,
    swap: str | None = None,
    trigger: str | None = None,
    indicator: str | None = None,
    include: str | None = None,
    confirm: str | None = None,
    prompt: str | None = None,
    vals: Any = None,
    headers: Any = None,
    attrs: Mapping[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
    sse_target: str | None = None,
    **extra: Any,
) -> SafeString:
    return _method_tag(
        "put", url, target=target, swap=swap, trigger=trigger, indicator=indicator,
        include=include, confirm=confirm, prompt=prompt, vals=vals, headers=headers,
        attrs=attrs, args=args, action=action, sse_target=sse_target, extra=extra,
    )


@register.simple_tag
def hx_delete(
    url: str,
    target: str | None = None,
    swap: str | None = None,
    trigger: str | None = None,
    indicator: str | None = None,
    include: str | None = None,
    confirm: str | None = None,
    prompt: str | None = None,
    vals: Any = None,
    headers: Any = None,
    attrs: Mapping[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
    sse_target: str | None = None,
    **extra: Any,
) -> SafeString:
    return _method_tag(
        "delete", url, target=target, swap=swap, trigger=trigger, indicator=indicator,
        include=include, confirm=confirm, prompt=prompt, vals=vals, headers=headers,
        attrs=attrs, args=args, action=action, sse_target=sse_target, extra=extra,
    )


@register.simple_tag
def hx_target(selector: str) -> SafeString:
    return _join([_attr("hx-target", htmx_response.validate_selector(selector))])


@register.simple_tag
def hx_swap(spec: str) -> SafeString:
    return _join([_attr("hx-swap", htmx_response.validate_swap(spec))])


@register.simple_tag
def hx_trigger(spec: str) -> SafeString:
    return _join([_attr("hx-trigger", htmx_response.validate_trigger(spec))])


@register.simple_tag
def hx_vals(mapping: Any) -> SafeString:
    mode = AttrMode.JSON if isinstance(mapping, (dict, list)) else None
    return _join([_attr("hx-vals", mapping, mode)])


@register.simple_tag
def hx_headers(mapping: Any) -> SafeString:
    mode = AttrMode.JSON if isinstance(mapping, (dict, list)) else None
    return _join([_attr("hx-headers", mapping, mode)])


@register.simple_tag
def hx_include(selector: str) -> SafeString:
    return _join([_attr("hx-include", htmx_response.validate_selector(selector))])


@register.simple_tag
def hx_indicator(selector: str) -> SafeString:
    return _join([_attr("hx-indicator", htmx_response.validate_selector(selector))])


@register.simple_tag
def hx_confirm(message: str) -> SafeString:
    return _join([_attr("hx-confirm", str(message))])


@register.simple_tag
def hx_prompt(message: str) -> SafeString:
    return _join([_attr("hx-prompt", str(message))])


@register.simple_tag
def hx_disabled(selector: str) -> SafeString:
    return _join([_attr("hx-disabled-elt", htmx_response.validate_selector(selector))])


@register.simple_tag
def hx_on(event: str, expr: str) -> SafeString:
    if not isinstance(event, str) or not _EVENT_NAME_RE.match(event):
        raise template.TemplateSyntaxError(f"Invalid HTMX event name: {event!r}")
    return _join([f'hx-on:{event}="{conditional_escape(expr)}"'])


@register.simple_tag(takes_context=True)
def action(
    context: template.Context,
    method: str,
    url: str,
    target: str | None = None,
    swap: str | None = None,
    indicator: str | None = None,
    include: str | None = None,
    trigger: str | None = None,
    confirm: str | None = None,
    prompt: str | None = None,
    disabled: str | None = None,
    vals: Any = None,
    headers: Any = None,
    csrf: bool = True,
    attrs: Mapping[str, Any] | None = None,
    args: Any = None,
    sse_target: str | None = None,
    **extra: Any,
) -> SafeString:
    """Compose one correct HTMX attribute bundle."""
    if not isinstance(method, str) or method.lower() not in _ALLOWED_ACTION_METHODS:
        raise template.TemplateSyntaxError(
            f"action method must be one of {_ALLOWED_ACTION_METHODS}; got {method!r}"
        )
    verb = method.lower()
    url = _validate_url(url)
    parts = [str(format_html('hx-{}="{}"', verb, url))]
    if target is not None:
        parts.append(_attr("hx-target", htmx_response.validate_selector(target)))
    if swap is not None:
        parts.append(_attr("hx-swap", htmx_response.validate_swap(swap)))
    if indicator is not None:
        parts.append(_attr("hx-indicator", htmx_response.validate_selector(indicator)))
    if include is not None:
        parts.append(_attr("hx-include", htmx_response.validate_selector(include)))
    if trigger is not None:
        parts.append(_attr("hx-trigger", htmx_response.validate_trigger(trigger)))
    if confirm is not None:
        parts.append(_attr("hx-confirm", str(confirm)))
    if prompt is not None:
        parts.append(_attr("hx-prompt", str(prompt)))
    if disabled is not None:
        parts.append(_attr("hx-disabled-elt", htmx_response.validate_selector(disabled)))
    if vals is not None:
        parts.append(_attr("hx-vals", vals, AttrMode.JSON if isinstance(vals, (dict, list)) else None))
    if headers is not None:
        parts.append(_attr("hx-headers", headers, AttrMode.JSON if isinstance(headers, (dict, list)) else None))
    if csrf and verb != "get":
        token = _resolve_csrf_token(context)
        if token:
            parts.append(
                _attr("hx-headers", {"X-CSRFToken": token}, AttrMode.JSON)
            )
    fusion_action = extra.pop("action", None)
    fusion_attrs = extra.pop("attrs", None)
    for key, value in extra.items():
        parts.append(resolve_param(key, value))
    parts.extend(
        _meta_attrs(
            attrs or fusion_attrs,
            args,
            fusion_action,
            sse_target,
        )
    )
    return _join(parts)


__all__ = [
    "action",
    "htmx_assets",
    "htmx_config",
    "htmx_csrf",
    "hx_confirm",
    "hx_delete",
    "hx_disabled",
    "hx_get",
    "hx_headers",
    "hx_include",
    "hx_indicator",
    "hx_on",
    "hx_post",
    "hx_prompt",
    "hx_put",
    "hx_swap",
    "hx_target",
    "hx_trigger",
    "hx_vals",
]
