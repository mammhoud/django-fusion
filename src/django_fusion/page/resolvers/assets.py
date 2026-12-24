"""Page asset resolution bridged to the existing asset stack pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django_fusion.routes.contracts import ContractError


class AssetResolutionError(ContractError):
    """Raised when page assets cannot be resolved."""


@dataclass(frozen=True)
class AssetResolution:
    """Resolved asset URLs and stack names for one page."""

    stacks: tuple[str, ...]
    resolved_stacks: tuple[str, ...]
    css: tuple[str, ...] = ()
    js: tuple[str, ...] = ()
    fonts: tuple[str, ...] = ()
    preconnect: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "stacks": list(self.stacks),
            "resolved_stacks": list(self.resolved_stacks),
            "css": list(self.css),
            "js": list(self.js),
            "fonts": list(self.fonts),
            "preconnect": list(self.preconnect),
            "warnings": list(self.warnings),
            "errors": list(self.errors),
        }


def _bucket(entries: tuple[Any, ...], names: set[str]) -> tuple[str, ...]:
    urls: list[str] = []
    for entry in entries:
        type_value = getattr(entry, "type", None)
        type_name = getattr(type_value, "value", str(type_value))
        if type_name in names:
            url = getattr(entry, "url", None)
            if isinstance(url, str) and url and url not in urls:
                urls.append(url)
    return tuple(urls)


def resolve_page_assets(
    stacks: tuple[str, ...] | list[str] = (),
    *,
    layout: str | None = None,
    page_stacks: tuple[str, ...] | list[str] | None = None,
    preset: str | None = None,
    env: str | None = None,
    context: Any | None = None,
) -> AssetResolution:
    """Resolve page stacks through the existing ``StackResolver``.

    The pipeline adapter deduplicates/orders entries; this helper only selects
    and groups the already-resolved entries into page-facing buckets.
    """
    from django_fusion.config.asset_pipeline import (
        PipelineContext,
        StackResolver,
        get_pipeline_registry,
    )
    from django_fusion.config.assets import get_default_stacks_setting

    stack_names = tuple(stacks or ())
    layout_names = (layout,) if layout else None
    page_names = tuple(page_stacks) if page_stacks else None
    pipeline_context = context if context is not None else PipelineContext()
    if env:
        pipeline_context.env = env

    resolver = StackResolver(get_pipeline_registry())
    all_definitions: dict[str, Any] = {}
    try:
        all_definitions = resolver._get_all_stack_definitions()
    except Exception:
        all_definitions = {}
    explicit = [
        all_definitions[name]
        for name in stack_names
        if name in all_definitions
    ]
    default_stacks = get_default_stacks_setting()
    result = resolver.resolve(
        stacks=explicit,
        context=pipeline_context,
        page_stacks=page_names,
        layout_stacks=layout_names,
        default_stacks=default_stacks,
        preset=preset,
        env=env,
    )
    entries = tuple(result.entries)
    return AssetResolution(
        stacks=stack_names,
        resolved_stacks=tuple(result.resolved_stacks),
        css=_bucket(entries, {"css", "inline_css"}),
        js=_bucket(entries, {"js", "inline_js", "modulepreload"}),
        fonts=_bucket(entries, {"font", "preload"}),
        preconnect=_bucket(entries, {"preconnect"}),
        warnings=tuple(str(item) for item in result.warnings),
        errors=tuple(str(item) for item in result.errors),
    )


__all__ = ["AssetResolution", "AssetResolutionError", "resolve_page_assets"]
