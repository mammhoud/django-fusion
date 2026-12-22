"""Composite interactive template tags and filters.

Provides ``{% interactive_assets %}``, ``{% interactive_config %}``, the
``{% interactive %}`` section block, and the ``json_attr`` / ``htmx_url``
filters.
"""

from __future__ import annotations

import json
from typing import Any

from django import template
from django.template.base import FilterExpression, NodeList, Parser, Token
from django.utils.html import conditional_escape, format_html
from django.utils.safestring import SafeString, mark_safe

from django_fusion.comp.tags.components import register
from django_fusion.comp.tags.components import alpine as alpine_tags
from django_fusion.comp.tags.components import htmx as htmx_tags

register = register


@register.simple_tag(takes_context=True)
def interactive_assets(
    context: template.Context,
    source: str | None = None,
    url: str | None = None,
    alpine_source: str | None = None,
    alpine_url: str | None = None,
) -> SafeString:
    """Emit HTMX + Alpine runtimes and config once per render context."""
    if context.get("_fusion_interactive_assets_emitted"):
        return mark_safe("")
    context["_fusion_interactive_assets_emitted"] = True
    parts: list[str] = []
    parts.append(str(htmx_tags.htmx_assets(context, source=source, url=url)))
    parts.append(
        str(
            alpine_tags.fusion_alpine_assets(
                context, source=alpine_source, url=alpine_url
            )
        )
    )
    parts.append(str(alpine_tags.fusion_alpine_config(context)))
    parts.append(str(interactive_config(context)))
    return mark_safe("".join(part for part in parts if part))


@register.simple_tag(takes_context=True)
def interactive_config(context: template.Context) -> SafeString:
    """Emit the full ``window.__FUSION_INTERACTIVE__`` config once."""
    return htmx_tags._config_script(context)


class InteractiveNode(template.Node):
    """Section block attaching interactive defaults to a wrapper element."""

    def __init__(
        self,
        nodelist: NodeList,
        options: list[tuple[str, FilterExpression]],
    ) -> None:
        self.nodelist = nodelist
        self.options = options

    def render(self, context: template.Context) -> str:
        tag = "div"
        attrs: list[str] = []
        for name, expr in self.options:
            value = expr.resolve(context)
            if value is None or value is False:
                continue
            clean_name = str(name).replace("_", "-")
            if clean_name == "tag":
                candidate = str(value).strip().lower()
                if candidate.isidentifier():
                    tag = candidate
                continue
            if value is True:
                attrs.append(f"data-fusion-{clean_name}")
            else:
                attrs.append(
                    str(
                        format_html(
                            'data-fusion-{}="{}"', clean_name, str(value)
                        )
                    )
                )
        attr_text = " ".join(["data-fusion-interactive", *attrs])
        inner = self.nodelist.render(context)
        return f"<{tag} {attr_text}>{inner}</{tag}>"


@register.tag
def interactive(parser: Parser, token: Token) -> InteractiveNode:
    bits = token.split_contents()[1:]
    options: list[tuple[str, FilterExpression]] = []
    for bit in bits:
        if "=" not in bit:
            raise template.TemplateSyntaxError(
                "interactive tag arguments must be key=value pairs"
            )
        name, raw_value = bit.split("=", 1)
        options.append((name, parser.compile_filter(raw_value)))
    nodelist = parser.parse(("endinteractive",))
    parser.delete_first_token()
    return InteractiveNode(nodelist, options)


@register.filter
def json_attr(value: Any) -> SafeString:
    """JSON-encode a value for placement inside an attribute."""
    if isinstance(value, str):
        return conditional_escape(value)
    payload = json.dumps(value, default=str, separators=(",", ":")).replace("</", "<\\/")
    return conditional_escape(payload)


@register.filter
def htmx_url(value: Any) -> SafeString:
    """Validate and escape a URL for an ``hx-*`` attribute."""
    text = str(value)
    if not text.strip() or any(ch in text for ch in "\r\n\x00"):
        raise template.TemplateSyntaxError("htmx_url requires a non-empty URL")
    return conditional_escape(text)


__all__ = [
    "htmx_url",
    "interactive",
    "interactive_assets",
    "interactive_config",
    "json_attr",
]
