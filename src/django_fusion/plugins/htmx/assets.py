"""Resolve the HTMX runtime asset (CDN or bundled manifest chunk)."""

from __future__ import annotations

import warnings
from typing import Any

from django.utils.html import format_html
from django.utils.safestring import SafeString, mark_safe

from django_fusion.config.interactive import get_interactive_settings
from django_fusion.plugins.alpine.assets import _iter_manifest_js, _matches_entry


def resolve_htmx_assets(
    source: str | None = None,
    url: str | None = None,
) -> dict[str, Any]:
    """Resolve the HTMX runtime asset descriptor.

    Returns an empty dict when HTMX is disabled, ``source="none"``, or the
    bundle entry cannot be located (after warning).
    """
    settings = get_interactive_settings().htmx
    if not settings.enabled and not url:
        return {}
    if source is None and url is None and not settings.enabled:
        return {}

    if url:
        return {
            "source": "url",
            "url": url,
            "integrity": settings.integrity or None,
            "crossorigin": settings.crossorigin or None,
            "defer": settings.defer,
            "extensions": [],
        }

    resolved_source = (source or settings.source or "cdn").strip().lower()
    if url:
        resolved_source = "url"
    if resolved_source not in ("cdn", "bundle", "none"):
        resolved_source = "cdn"
    if resolved_source == "none":
        return {}

    if resolved_source == "cdn":
        extensions = [
            settings.extension_url(ext)
            for ext in settings.extensions
            if settings.extension_url(ext)
        ]
        return {
            "source": "cdn",
            "url": settings.cdn_script_url(),
            "integrity": settings.integrity or None,
            "crossorigin": settings.crossorigin or None,
            "defer": settings.defer,
            "extensions": extensions,
        }

    # Bundle resolution against legacy/v2 asset manifests.
    entry = "htmx"
    chunks = _iter_manifest_js()
    for chunk in chunks:
        if _matches_entry(chunk["url"], entry):
            return {
                "source": "bundle",
                "url": chunk["url"],
                "integrity": chunk.get("integrity") or settings.integrity or None,
                "crossorigin": chunk.get("crossorigin") or settings.crossorigin or None,
                "defer": chunk.get("defer", settings.defer),
                "extensions": [],
            }

    warnings.warn(
        "HTMX bundle entry 'htmx' was not found in the asset manifest; no "
        "script tag was emitted. Build the optional htmx entry or use "
        "source='cdn'.",
        UserWarning,
        stacklevel=3,
    )
    return {}


def _script_tag(
    url: str,
    *,
    integrity: str | None = None,
    crossorigin: str | None = None,
    defer: bool = True,
) -> SafeString:
    attrs: list[str] = []
    if defer:
        attrs.append(" defer")
    if integrity:
        attrs.append(str(format_html(' integrity="{}"', integrity)))
    if crossorigin:
        attrs.append(str(format_html(' crossorigin="{}"', crossorigin)))
    return format_html('<script src="{}"{}></script>', url, mark_safe("".join(attrs)))


def render_htmx_script(asset: dict[str, Any]) -> SafeString:
    """Render the resolved runtime and extension ``<script>`` tags."""
    url = asset.get("url")
    if not url:
        return mark_safe("")
    parts = [
        str(
            _script_tag(
                url,
                integrity=asset.get("integrity"),
                crossorigin=asset.get("crossorigin"),
                defer=bool(asset.get("defer", True)),
            )
        )
    ]
    for ext_url in asset.get("extensions") or []:
        parts.append(str(_script_tag(ext_url, defer=True)))
    return mark_safe("".join(parts))


def htmx_script_for(source: str | None = None, url: str | None = None) -> SafeString:
    asset = resolve_htmx_assets(source=source, url=url)
    if not asset:
        return mark_safe("")
    return render_htmx_script(asset)


__all__ = ["htmx_script_for", "render_htmx_script", "resolve_htmx_assets"]
