"""Fusion assets template tags.

Provides template tags for dynamic asset injection in Django/Wagtail templates.

Usage::

    {% load fusion_assets %}

    {% fusion_top_assets %}       → CSS links + font preloads in <head>
    {% fusion_bottom_assets %}    → JS scripts before </body>
    {% fusion_assets_manifest %}  → full manifest as JSON <script> block

    {% asset_stack "base" %}      → Inject a specific stack (v2)
    {% fusion_top_assets stacks="base,theme" %}  → Filter by stacks (v2)
"""

from __future__ import annotations

import json
from typing import Any

from django import template
from django.utils.html import format_html, mark_safe

# Use the canonical merged config from the views module to keep template
# tags and API endpoints on exactly one asset-link contract.
from django_fusion.core.assets.views import _get_assets_config
from django_fusion.config.asset_pipeline import get_pipeline_registry, PipelineContext, StackResolver
from django_fusion.config.asset_stacks import AssetManifestV2, AssetType, StackKind
from django_fusion.config.assets import get_asset_stacks_settings, get_default_stacks_setting

register = template.Library()

# Cache for v2 manifest
_v2_manifest_cache: AssetManifestV2 | None = None


def _get_v2_manifest() -> AssetManifestV2 | None:
    """Get the v2 asset manifest, loading from disk if needed."""
    global _v2_manifest_cache
    if _v2_manifest_cache is not None:
        return _v2_manifest_cache
    from django_fusion.config.manifest import load_asset_manifest_v2
    _v2_manifest_cache = load_asset_manifest_v2()
    return _v2_manifest_cache


def _resolve_entries_for_stacks(
    stack_names: list[str] | None = None,
    page_stacks: list[str] | None = None,
    layout_stacks: list[str] | None = None,
) -> dict[str, Any]:
    """Resolve asset entries for given stack names using the new v2 system."""
    if not stack_names and not page_stacks and not layout_stacks:
        return {}

    registry = get_pipeline_registry()
    resolver = StackResolver(registry)
    context = PipelineContext()

    # Get default stacks from settings
    default_stacks = get_default_stacks_setting()

    # Get explicit stacks from settings if names provided
    explicit_stacks = []
    if stack_names:
        all_stacks = resolver._get_all_stack_definitions()
        for name in stack_names:
            if name in all_stacks:
                explicit_stacks.append(all_stacks[name])

    result = resolver.resolve(
        stacks=explicit_stacks,
        page_stacks=page_stacks,
        layout_stacks=layout_stacks,
        default_stacks=default_stacks,
    )

    # Return full v2 format with AssetEntry metadata
    resolved_assets = resolver.to_resolved_assets(result.entries)
    return resolved_assets.to_dict()


def _render_top_assets(top: dict[str, list[dict[str, Any]]]) -> str:
    """Render top assets from v2 format (expects list of AssetEntry dicts per bucket)."""
    parts: list[str] = []

    for entry in top.get("preconnect", []):
        url = entry.get("url", "")
        crossorigin = entry.get("crossorigin", "anonymous")
        integrity = entry.get("integrity")
        fetchpriority = entry.get("fetchpriority")
        attrs = []
        if integrity:
            attrs.append(f'integrity="{integrity}"')
        if crossorigin:
            attrs.append(f'crossorigin="{crossorigin}"')
        if fetchpriority:
            attrs.append(f'fetchpriority="{fetchpriority}"')
        attr_str = " " + " ".join(attrs) if attrs else ""
        parts.append(format_html('<link rel="preconnect" href="{}"{}>', url, mark_safe(attr_str)))

    for entry in top.get("fonts", []):
        url = entry.get("url", "")
        integrity = entry.get("integrity")
        crossorigin = entry.get("crossorigin")
        fetchpriority = entry.get("fetchpriority")
        attrs = []
        if integrity:
            attrs.append(f'integrity="{integrity}"')
        if crossorigin:
            attrs.append(f'crossorigin="{crossorigin}"')
        if fetchpriority:
            attrs.append(f'fetchpriority="{fetchpriority}"')
        attr_str = " " + " ".join(attrs) if attrs else ""
        parts.append(format_html(
            "<link rel=\"stylesheet\" href=\"{}\" media=\"print\" onload=\"this.media='all'\"{}>", url, mark_safe(attr_str)
        ))

    for entry in top.get("css", []):
        url = entry.get("url", "")
        integrity = entry.get("integrity")
        crossorigin = entry.get("crossorigin")
        nonce = entry.get("nonce")
        fetchpriority = entry.get("fetchpriority")
        attrs = []
        if integrity:
            attrs.append(f'integrity="{integrity}"')
        if crossorigin:
            attrs.append(f'crossorigin="{crossorigin}"')
        if nonce:
            attrs.append(f'nonce="{nonce}"')
        if fetchpriority:
            attrs.append(f'fetchpriority="{fetchpriority}"')
        attr_str = " " + " ".join(attrs) if attrs else ""
        parts.append(format_html('<link rel="stylesheet" href="{}"{}>', url, mark_safe(attr_str)))

    for entry in top.get("inline_css", []):
        css = entry.get("url", "")
        nonce = entry.get("nonce")
        attrs = []
        if nonce:
            attrs.append(f'nonce="{nonce}"')
        attr_str = " " + " ".join(attrs) if attrs else ""
        parts.append(format_html("<style{}>{}</style>", mark_safe(attr_str), mark_safe(css)))

    return mark_safe("\n".join(parts))

def _render_bottom_assets(bottom: dict[str, list[dict[str, Any]]]) -> str:
    """Render bottom assets from v2 format (expects list of AssetEntry dicts per bucket)."""
    parts: list[str] = []

    for entry in bottom.get("js", []):
        url = entry.get("url", "")
        integrity = entry.get("integrity")
        crossorigin = entry.get("crossorigin")
        nonce = entry.get("nonce")
        defer = entry.get("defer", True)
        async_attr = entry.get("async_attr", False)
        module = entry.get("module", False)
        nomodule = entry.get("nomodule", False)
        fetchpriority = entry.get("fetchpriority")
        attrs = []
        if integrity:
            attrs.append(f'integrity="{integrity}"')
        if crossorigin:
            attrs.append(f'crossorigin="{crossorigin}"')
        if nonce:
            attrs.append(f'nonce="{nonce}"')
        if defer:
            attrs.append("defer")
        if async_attr:
            attrs.append("async")
        if module:
            attrs.append('type="module"')
        if nomodule:
            attrs.append("nomodule")
        if fetchpriority:
            attrs.append(f'fetchpriority="{fetchpriority}"')
        attr_str = " " + " ".join(attrs) if attrs else ""
        parts.append(format_html('<script src="{}"{}>', url, mark_safe(attr_str)))

    for entry in bottom.get("inline_js", []):
        js = entry.get("url", "")
        nonce = entry.get("nonce")
        attrs = []
        if nonce:
            attrs.append(f'nonce="{nonce}"')
        attr_str = " " + " ".join(attrs) if attrs else ""
        parts.append(format_html("<script{}>{}</script>", mark_safe(attr_str), mark_safe(js)))

    for entry in bottom.get("modulepreload", []):
        url = entry.get("url", "")
        integrity = entry.get("integrity")
        crossorigin = entry.get("crossorigin")
        fetchpriority = entry.get("fetchpriority")
        attrs = []
        if integrity:
            attrs.append(f'integrity="{integrity}"')
        if crossorigin:
            attrs.append(f'crossorigin="{crossorigin}"')
        if fetchpriority:
            attrs.append(f'fetchpriority="{fetchpriority}"')
        attr_str = " " + " ".join(attrs) if attrs else ""
        parts.append(format_html('<link rel="modulepreload" href="{}"{}>', url, mark_safe(attr_str)))

    return mark_safe("\n".join(parts))

@register.simple_tag(takes_context=True)
def fusion_top_assets(context=None, stacks: str = "") -> str:
    """Emit CSS links, font preloads, and preconnect hints for ``<head>``.

    Args:
        stacks: Comma-separated stack names to include (v2). If empty, uses FUSION_DEFAULT_STACKS
                from context (requires FUSION_ASSETS_AUTO_INJECT=True and context processor),
                then falls back to legacy v1 behavior.

    Output example::

        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="stylesheet" href="/static/css/fusion.css">
        <link rel="stylesheet" href="/static/fonts/remixicon/remixicon.css">
        <style><!-- inline_css --></style>
    """
    # If stacks specified, use v2 resolver
    if stacks:
        stack_names = [s.strip() for s in stacks.split(",") if s.strip()]
        entries = _resolve_entries_for_stacks(stack_names=stack_names)
        if entries:
            return _render_top_assets(entries)

    # Try v2 with default stacks from context
    fusion_assets = context.get("fusion_assets", {}) if context else {}
    default_stacks = fusion_assets.get("default_stacks", [])
    if default_stacks:
        entries = _resolve_entries_for_stacks(stack_names=default_stacks)
        if entries:
            return _render_top_assets(entries)

    # Fallback to legacy v1 behavior - convert to v2 format
    config = _get_assets_config()
    top = config.get("top", {})
    # Convert legacy URL lists to v2 entry dicts
    v2_top = {}
    for bucket, urls in top.items():
        v2_top[bucket] = [{"url": u} for u in urls]
    return _render_top_assets(v2_top)


@register.simple_tag(takes_context=True)
def fusion_bottom_assets(context=None, stacks: str = "") -> str:
    """Emit JS scripts for before ``</body>``.

    Args:
        stacks: Comma-separated stack names to include (v2). If empty, uses FUSION_DEFAULT_STACKS
                from context (requires FUSION_ASSETS_AUTO_INJECT=True and context processor),
                then falls back to legacy v1 behavior.

    Output example::

        <script src="/static/js/fusion-bridge.js" defer></script>
        <script><!-- inline_js --></script>
    """
    if stacks:
        stack_names = [s.strip() for s in stacks.split(",") if s.strip()]
        entries = _resolve_entries_for_stacks(stack_names=stack_names)
        if entries:
            return _render_bottom_assets(entries)

    # Try v2 with default stacks from context
    fusion_assets = context.get("fusion_assets", {}) if context else {}
    default_stacks = fusion_assets.get("default_stacks", [])
    if default_stacks:
        entries = _resolve_entries_for_stacks(stack_names=default_stacks)
        if entries:
            return _render_bottom_assets(entries)

    config = _get_assets_config()
    bottom = config.get("bottom", {})
    # Convert legacy URL lists to v2 entry dicts
    v2_bottom = {}
    for bucket, urls in bottom.items():
        v2_bottom[bucket] = [{"url": u} for u in urls]
    return _render_bottom_assets(v2_bottom)


@register.simple_tag
def fusion_assets_manifest(stacks: str = "", page: str = "", layout: str = "") -> str:
    """Emit the full assets manifest as a JSON ``<script>`` block.

    Args:
        stacks: Comma-separated stack names to include (v2)
        page: Page template path for page-specific stacks (v2)
        layout: Layout name for layout-specific stacks (v2)

    The frontend reads ``window.__FUSION_ASSETS__`` to hydrate assets
    dynamically without a second API call.
    """
    # Try v2 manifest first
    manifest = _get_v2_manifest()
    if manifest:
        # If explicit stacks requested, resolve them
        if stacks:
            stack_names = [s.strip() for s in stacks.split(",") if s.strip()]
            page_stacks = [page] if page else None
            layout_stacks = [layout] if layout else None
            entries = _resolve_entries_for_stacks(
                stack_names=stack_names,
                page_stacks=page_stacks,
                layout_stacks=layout_stacks,
            )
            if entries:
                json_str = json.dumps(entries, default=str)
                return format_html(
                    "<script>window.__FUSION_ASSETS__ = {};</script>",
                    mark_safe(json_str),
                )

        # Use full v2 manifest
        json_str = json.dumps(manifest.to_dict(), default=str)
        return format_html(
            "<script>window.__FUSION_ASSETS_V2__ = {};</script>",
            mark_safe(json_str),
        )

    # Fallback to legacy v1 manifest
    config = _get_assets_config()
    json_str = json.dumps(config, default=str)
    return format_html(
        "<script>window.__FUSION_ASSETS__ = {};</script>",
        mark_safe(json_str),
    )


@register.simple_tag
def fusion_component_assets_json() -> str:
    """Emit the component→chunk asset map as a JSON ``<script>`` block.

    The frontend reads ``window.__FUSION_COMPONENT_ASSETS__`` to lazy-load
    only the JS/CSS chunks for the components visible on the current page.

    Requires ``FUSION_COMPONENTS['ENABLED']`` to be ``True`` (legacy name
    ``FUSION_COMPONENT_ASSETS`` still accepted) and a valid webpack
    ``bundles.json`` to be reachable.
    """
    try:
        from django.conf import settings
        comp_cfg = (
            getattr(settings, "FUSION_COMPONENTS", None)
            or getattr(settings, "FUSION_COMPONENT_ASSETS", None)
            or {}
        )
    except Exception:
        comp_cfg = {}

    if not comp_cfg.get("ENABLED", False):
        return ""

    from django_fusion.core.assets.component_map import ComponentAssetMap

    asset_map = ComponentAssetMap()
    manifest = asset_map.to_manifest()

    if not manifest.get("components"):
        return ""

    json_str = json.dumps(manifest, default=str)
    return format_html(
        "<script>window.__FUSION_COMPONENT_ASSETS__ = {};</script>",
        mark_safe(json_str),
    )


# ── New v2 Stack-based Template Tags ────────────────────────────────────


@register.simple_tag(takes_context=True)
def asset_stack(context, *stack_names: str) -> str:
    """Inject assets for the given stack names.

    Usage::

        {% asset_stack "base" "theme" %}
        {% asset_stack "tailwind" %}

    This is the primary way to inject stack-based assets in v2.
    It renders both top and bottom assets for the given stacks.

    If no stack names are provided, uses FUSION_DEFAULT_STACKS from context
    (requires FUSION_ASSETS_AUTO_INJECT=True and context processor).
    """
    # Use explicit stacks if provided, otherwise fall back to context default_stacks
    effective_stacks = list(stack_names)
    if not effective_stacks:
        fusion_assets = context.get("fusion_assets", {}) if context else {}
        effective_stacks = fusion_assets.get("default_stacks", [])

    if not effective_stacks:
        return ""

    entries = _resolve_entries_for_stacks(stack_names=effective_stacks)
    if not entries:
        return ""

    top_html = _render_top_assets(entries.get("top", {}))
    bottom_html = _render_bottom_assets(entries.get("bottom", {}))

    return mark_safe(top_html + "\n" + bottom_html)


@register.simple_tag(takes_context=True)
def asset_stack_top(context, *stack_names: str) -> str:
    """Inject only top (CSS) assets for the given stack names.

    If no stack names are provided, uses FUSION_DEFAULT_STACKS from context
    (requires FUSION_ASSETS_AUTO_INJECT=True and context processor).
    """
    # Use explicit stacks if provided, otherwise fall back to context default_stacks
    effective_stacks = list(stack_names)
    if not effective_stacks:
        fusion_assets = context.get("fusion_assets", {}) if context else {}
        effective_stacks = fusion_assets.get("default_stacks", [])

    if not effective_stacks:
        return ""

    entries = _resolve_entries_for_stacks(stack_names=effective_stacks)
    if not entries:
        return ""

    return _render_top_assets(entries.get("top", {}))


@register.simple_tag(takes_context=True)
def asset_stack_bottom(context, *stack_names: str) -> str:
    """Inject only bottom (JS) assets for the given stack names.

    If no stack names are provided, uses FUSION_DEFAULT_STACKS from context
    (requires FUSION_ASSETS_AUTO_INJECT=True and context processor).
    """
    # Use explicit stacks if provided, otherwise fall back to context default_stacks
    effective_stacks = list(stack_names)
    if not effective_stacks:
        fusion_assets = context.get("fusion_assets", {}) if context else {}
        effective_stacks = fusion_assets.get("default_stacks", [])

    if not effective_stacks:
        return ""

    entries = _resolve_entries_for_stacks(stack_names=effective_stacks)
    if not entries:
        return ""

    return _render_bottom_assets(entries.get("bottom", {}))


@register.simple_tag
def asset_manifest_v2(
    stacks: str = "",
    page: str = "",
    layout: str = "",
    preset: str = "",
    env: str = "",
) -> str:
    """Emit the full v2 asset manifest as a JSON ``<script>`` block.

    Args:
        stacks: Comma-separated stack names to include
        page: Page template path for page-specific stacks
        layout: Layout name for layout-specific stacks
        preset: Preset name
        env: Environment (dev, preview, prod)

    The frontend reads ``window.__FUSION_ASSETS_V2__`` for the full manifest
    or ``window.__FUSION_ASSETS__`` for the resolved assets only.
    """
    manifest = _get_v2_manifest()
    if not manifest:
        return ""

    if stacks or page or layout or preset or env:
        # Resolve specific combination
        stack_names = [s.strip() for s in stacks.split(",") if s.strip()] if stacks else None
        page_stacks = [page] if page else None
        layout_stacks = [layout] if layout else None

        entries = _resolve_entries_for_stacks(
            stack_names=stack_names,
            page_stacks=page_stacks,
            layout_stacks=layout_stacks,
        )

        # Get defaults for preset/env
        default_stacks = get_default_stacks_setting()
        registry = get_pipeline_registry()
        resolver = StackResolver(registry)
        context = PipelineContext()
        if env:
            context.env = env

        result = resolver.resolve(
            explicit_stacks=[],
            page_stacks=page_stacks,
            layout_stacks=layout_stacks,
            default_stacks=default_stacks,
            preset=preset or None,
            env=env or None,
        )

        resolved = resolver.to_resolved_assets(result.entries)

        # Build output
        output = {
            "version": 2,
            "env": env or manifest.env.value,
            "preset": preset or manifest.preset,
            "resolved": resolved.to_dict(),
            "stacks": {k: v for k, v in manifest.stacks.items() if k in (stack_names or [])},
        }
    else:
        # Full manifest
        output = manifest.to_dict()

    json_str = json.dumps(output, default=str)
    return format_html(
        "<script>window.__FUSION_ASSETS_V2__ = {};</script>",
        mark_safe(json_str),
    )