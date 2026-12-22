"""Alpine.js template tags — ``x_*`` attribute helpers and runtime assets.

Usage in a template after ``{% load components %}``::

    <div {% x_data open=False %} {% x_show "open" %}>...</div>
    <button {% x_on "click" "open = !open" %}>toggle</button>

    {% fusion_alpine_assets %}
    {% fusion_alpine_config %}
"""

from __future__ import annotations

import json
from typing import Any

from django import template
from django.utils.html import format_html
from django.utils.safestring import SafeString, mark_safe

from django_fusion.comp.tags.components import register
from django_fusion.plugins.alpine import assets as alpine_assets
from django_fusion.plugins.alpine import core as alpine
from django_fusion.plugins.alpine import get_alpine_settings

register = register


def _escape_json(payload: Any) -> str:
    text = json.dumps(payload, default=str)
    return text.replace("</", "<\\/")


def _append_meta(
    html: SafeString,
    attrs: dict[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
) -> SafeString:
    """Append custom-action metadata attributes to a rendered attribute."""
    extras: list[SafeString] = []
    if action:
        extras.append(format_html(' data-fusion-action="{}"', action))
    if attrs:
        extras.append(format_html(' data-fusion-attrs="{}"', _escape_json(attrs)))
    if args is not None:
        extras.append(format_html(' data-fusion-args="{}"', _escape_json(args)))
    if not extras:
        return html
    return mark_safe(str(html) + "".join(str(item) for item in extras))


@register.simple_tag
def x_data(
    state: Any = None,
    attrs: dict[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
    **kwargs: Any,
) -> SafeString:
    """Render ``x-data`` from a dict and/or keyword state."""
    return _append_meta(alpine.x_data(state, **kwargs), attrs=attrs, args=args, action=action)


@register.simple_tag
def x_show(
    expr: str,
    attrs: dict[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
) -> SafeString:
    return _append_meta(alpine.x_show(expr), attrs=attrs, args=args, action=action)


@register.simple_tag
def x_on(
    event: str,
    expr: str,
    attrs: dict[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
) -> SafeString:
    return _append_meta(alpine.x_on(event, expr), attrs=attrs, args=args, action=action)


@register.simple_tag
def x_model(
    expr: str,
    attrs: dict[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
) -> SafeString:
    return _append_meta(alpine.x_model(expr), attrs=attrs, args=args, action=action)


@register.simple_tag
def x_bind(
    attr: str,
    expr: str,
    attrs: dict[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
) -> SafeString:
    return _append_meta(alpine.x_bind(attr, expr), attrs=attrs, args=args, action=action)


@register.simple_tag
def x_cloak(
    attrs: dict[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
) -> SafeString:
    return _append_meta(alpine.x_cloak(), attrs=attrs, args=args, action=action)


@register.simple_tag
def x_transition(
    spec: str = "",
    attrs: dict[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
) -> SafeString:
    return _append_meta(alpine.x_transition(spec), attrs=attrs, args=args, action=action)


@register.simple_tag
def x_ref(
    name: str,
    attrs: dict[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
) -> SafeString:
    return _append_meta(alpine.x_ref(name), attrs=attrs, args=args, action=action)


@register.simple_tag
def x_init(
    expr: str,
    attrs: dict[str, Any] | None = None,
    args: Any = None,
    action: str | None = None,
) -> SafeString:
    return _append_meta(alpine.x_init(expr), attrs=attrs, args=args, action=action)


def fusion_alpine_assets(
    context: template.Context,
    source: str | None = None,
    url: str | None = None,
    csp: bool | None = None,
) -> SafeString:
    """Emit the resolved Alpine runtime once per render context."""
    if context.get("_fusion_alpine_assets_emitted"):
        return mark_safe("")
    asset = alpine_assets.resolve_alpine_assets(source=source, url=url, csp=csp)
    if not asset:
        return mark_safe("")
    context["_fusion_alpine_assets_emitted"] = True
    return alpine_assets.render_alpine_script(asset)


register.simple_tag(fusion_alpine_assets, takes_context=True, name="fusion_alpine_assets")
register.simple_tag(fusion_alpine_assets, takes_context=True, name="alpine_assets")


@register.simple_tag(takes_context=True)
def fusion_alpine_config(context: template.Context) -> SafeString:
    """Emit ``window.__FUSION_ALPINE__`` runtime configuration once per render."""
    if context.get("_fusion_alpine_config_emitted"):
        return mark_safe("")
    settings = get_alpine_settings()
    payload = None
    if settings.enabled:
        payload = {
            "plugins": list(settings.plugins),
            "stores": dict(settings.stores),
            "csp": settings.csp,
            "source": settings.source,
        }
    else:
        try:
            from django_fusion.config.interactive import get_interactive_settings

            interactive_alpine = get_interactive_settings().alpine
            if interactive_alpine.enabled:
                payload = {
                    "plugins": list(interactive_alpine.plugins),
                    "stores": dict(interactive_alpine.stores),
                    "csp": interactive_alpine.csp,
                    "source": interactive_alpine.source,
                }
        except Exception:  # noqa: BLE001
            payload = None
    if payload is None:
        return mark_safe("")
    context["_fusion_alpine_config_emitted"] = True
    script = _escape_json(payload)
    return format_html(
        "<script>window.__FUSION_ALPINE__ = {};</script>",
        mark_safe(script),
    )


__all__ = [
    "fusion_alpine_assets",
    "fusion_alpine_config",
    "x_bind",
    "x_cloak",
    "x_data",
    "x_init",
    "x_model",
    "x_on",
    "x_ref",
    "x_show",
    "x_transition",
]
