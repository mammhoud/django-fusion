"""Asset Pipeline Protocol and Registry for django-fusion.

This module defines the pluggable pipeline architecture for asset stacks.
Each stack kind (webpack, vite, astro, tailwind, etc.) has a pipeline adapter
that resolves the stack's source into AssetEntry objects.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from django.conf import settings

from django_fusion.config.asset_stacks import (
    AssetEntry,
    AssetLayer,
    AssetStack,
    AssetType,
    StackKind,
    get_layer_weights,
)

if TYPE_CHECKING:
    from django_fusion.config.asset_stacks import ResolvedAssets

logger = logging.getLogger(__name__)


# ── Pipeline Protocol ──────────────────────────────────────────────────


@runtime_checkable
class AssetPipeline(Protocol):
    """Protocol for asset pipeline adapters.

    Each pipeline adapter knows how to resolve a specific stack kind
    (webpack, vite, astro, tailwind, etc.) into a list of AssetEntry objects.
    """

    @property
    def kind(self) -> StackKind:
        """The stack kind this pipeline handles."""
        ...

    def resolve(self, stack: AssetStack, context: "PipelineContext") -> list[AssetEntry]:
        """Resolve a stack into asset entries.

        Args:
            stack: The stack definition to resolve
            context: Pipeline context with settings, manifest paths, etc.

        Returns:
            List of AssetEntry objects
        """
        ...

    def validate(self, stack: AssetStack, context: "PipelineContext") -> list[str]:
        """Validate a stack configuration.

        Returns:
            List of warning/error messages (empty if valid)
        """
        ...

    def get_manifest_path(self, stack: AssetStack, context: "PipelineContext") -> Path | None:
        """Get the manifest file path for this stack, if applicable."""
        ...


@dataclass(slots=True)
class PipelineContext:
    """Context passed to pipeline adapters during resolution."""
    settings: Any = field(default_factory=lambda: settings)
    base_dir: Path = field(default_factory=lambda: Path(getattr(settings, "BASE_DIR", ".")))
    static_root: Path | None = field(default_factory=lambda: Path(settings.STATIC_ROOT) if getattr(settings, "STATIC_ROOT", None) else None)
    static_url: str = field(default_factory=lambda: getattr(settings, "STATIC_URL", "/static/"))
    debug: bool = field(default_factory=lambda: getattr(settings, "DEBUG", False))
    env: str = field(default_factory=lambda: getattr(settings, "FUSION_ASSET_ENV", None) or ("dev" if getattr(settings, "DEBUG", False) else "prod"))
    manifest_cache: dict[str, Any] = field(default_factory=dict)
    layer_weights: dict[AssetLayer, int] = field(default_factory=get_layer_weights)
    csp_nonce: str | None = None
    # Condition/variant context
    page: str | None = None              # Page template path (e.g., "pages/home.html")
    language: str | None = None          # Current language code (e.g., "en", "ar")
    direction: str | None = None         # Text direction ("ltr" | "rtl")
    tenant: str | None = None            # Tenant identifier (for multi-tenant)
    template_path: str | None = None     # Template being rendered
    serving_mode: str | None = None      # Serving mode (django-template, astro-static, etc.)
    variant: str | None = None           # Active variant (light, dark, rtl, theme, brand)
    dark_mode: bool | None = None        # Whether dark mode is active
    theme: str | None = None             # Active theme name
    brand: str | None = None             # Active brand name


# ── Pipeline Registry ─────────────────────────────────────────────────


class PipelineRegistry:
    """Registry of asset pipeline adapters.

    Pipelines are registered by StackKind. The registry handles
    resolution of stacks through their corresponding pipeline adapters.
    """

    def __init__(self):
        self._pipelines: dict[StackKind, AssetPipeline] = {}
        self._hooks: list[Callable[["PipelineRegistry"], None]] = []

    def register(self, pipeline: AssetPipeline) -> None:
        """Register a pipeline adapter."""
        self._pipelines[pipeline.kind] = pipeline
        logger.debug("Registered asset pipeline: %s", pipeline.kind.value)

    def unregister(self, kind: StackKind) -> None:
        """Unregister a pipeline adapter."""
        self._pipelines.pop(kind, None)

    def get(self, kind: StackKind) -> AssetPipeline | None:
        """Get a pipeline adapter by kind."""
        return self._pipelines.get(kind)

    def resolve_stack(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        """Resolve a stack through its pipeline adapter."""
        pipeline = self.get(stack.kind)
        if pipeline is None:
            logger.warning("No pipeline adapter for stack kind: %s", stack.kind.value)
            # Fallback: treat as static assets
            return stack.assets
        try:
            return pipeline.resolve(stack, context)
        except Exception as exc:
            logger.exception("Pipeline %s failed for stack %s: %s", stack.kind.value, stack.name, exc)
            if not stack.optional:
                raise
            return []

    def validate_stack(self, stack: AssetStack, context: PipelineContext) -> list[str]:
        """Validate a stack through its pipeline adapter."""
        pipeline = self.get(stack.kind)
        if pipeline is None:
            return [f"No pipeline adapter for stack kind: {stack.kind.value}"]
        try:
            return pipeline.validate(stack, context)
        except Exception as exc:
            return [f"Pipeline validation error: {exc}"]

    def register_hook(self, hook: Callable[["PipelineRegistry"], None]) -> None:
        """Register a hook to be called when registry is initialized.

        Hooks can register additional pipelines or modify existing ones.
        """
        self._hooks.append(hook)

    def run_hooks(self) -> None:
        """Run all registered hooks."""
        for hook in self._hooks:
            try:
                hook(self)
            except Exception as exc:
                logger.exception("Pipeline registry hook failed: %s", exc)

    @property
    def registered_kinds(self) -> list[StackKind]:
        """List of registered stack kinds."""
        return list(self._pipelines.keys())


# Global registry instance
_registry: PipelineRegistry | None = None


def get_pipeline_registry() -> PipelineRegistry:
    """Get the global pipeline registry, initializing if needed."""
    global _registry
    if _registry is None:
        _registry = PipelineRegistry()
        _register_builtin_pipelines(_registry)
        _registry.run_hooks()
    return _registry


def register_asset_pipelines(registry: PipelineRegistry) -> None:
    """Hook for projects to register custom pipeline adapters.

    This function is called during registry initialization.
    Projects can override this by setting FUSION_ASSET_PIPELINE_HOOK
    to a dotted path, or by calling register_hook() on the registry.
    """
    # Default: no-op; projects can register hooks via settings
    pass


def _register_builtin_pipelines(registry: PipelineRegistry) -> None:
    """Register built-in pipeline adapters."""
    # Import here to avoid circular imports
    from django_fusion.config.asset_pipelines import (
        StaticPipeline,
        WebpackPipeline,
        VitePipeline,
        AstroPipeline,
        TailwindPipeline,
        BootstrapPipeline,
        ScssPipeline,
        GulpPipeline,
        CDNPipeline,
        ComponentPipeline,
        InlinePipeline,
        PackagePipeline,
        RemoteManifestPipeline,
        DjangoStaticPipeline,
        StackPipeline,
    )

    registry.register(StaticPipeline())
    registry.register(WebpackPipeline())
    registry.register(VitePipeline())
    registry.register(AstroPipeline())
    registry.register(TailwindPipeline())
    registry.register(BootstrapPipeline())
    registry.register(ScssPipeline())
    registry.register(GulpPipeline())
    registry.register(CDNPipeline())
    registry.register(ComponentPipeline())
    registry.register(InlinePipeline())
    registry.register(PackagePipeline())
    registry.register(RemoteManifestPipeline())
    registry.register(DjangoStaticPipeline())
    registry.register(StackPipeline())


# ── Stack Resolution ─────────────────────────────────────────────────


@dataclass(slots=True)
class StackResolutionResult:
    """Result of resolving a set of stacks."""
    entries: list[AssetEntry] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    resolved_stacks: list[str] = field(default_factory=list)


class StackResolver:
    """Resolves a collection of stacks into a ResolvedAssets object."""

    def __init__(self, registry: PipelineRegistry | None = None):
        self.registry = registry or get_pipeline_registry()

    def resolve(
        self,
        stacks: list[AssetStack],
        context: PipelineContext | None = None,
        page_stacks: list[str] | None = None,
        layout_stacks: list[str] | None = None,
        default_stacks: list[str] | None = None,
        preset: str | None = None,
        env: str | None = None,
    ) -> StackResolutionResult:
        """Resolve stacks into asset entries with layer ordering and deduping.

        Resolution order:
        1. Explicit stacks (from {% asset_stack %} or API parameter)
        2. Page stacks (from page template path)
        3. Layout stacks (from layout)
        4. Default stacks
        """
        context = context or PipelineContext()
        if env:
            context.env = env

        # Collect stack names in priority order
        stack_names = self._collect_stack_names(
            stacks, page_stacks, layout_stacks, default_stacks, preset
        )

        # Expand stacks (handle extends)
        expanded_stacks = self._expand_stacks(stack_names)

        # Resolve each stack through its pipeline
        all_entries: list[AssetEntry] = []
        all_warnings: list[str] = []
        all_errors: list[str] = []
        resolved_names: list[str] = []

        for stack in expanded_stacks:
            # Check conditions
            if not self._check_conditions(stack, context):
                continue

            # Apply variant if applicable
            variant_entries = self._get_variant_entries(stack, context)
            if variant_entries:
                all_entries.extend(variant_entries)
                continue

            # Resolve through pipeline
            try:
                entries = self.registry.resolve_stack(stack, context)
                all_entries.extend(entries)
                resolved_names.append(stack.name)

                # Validate
                warnings = self.registry.validate_stack(stack, context)
                all_warnings.extend(warnings)

            except Exception as exc:
                error_msg = f"Failed to resolve stack '{stack.name}': {exc}"
                all_errors.append(error_msg)
                logger.exception(error_msg)

        # Sort by layer, then by stack order, then by weight
        all_entries = self._sort_and_dedupe(all_entries)

        result = StackResolutionResult(
            entries=all_entries,
            warnings=all_warnings,
            errors=all_errors,
            resolved_stacks=resolved_names,
        )
        return result

    def _collect_stack_names(
        self,
        explicit_stacks: list[AssetStack],
        page_stacks: list[str] | None,
        layout_stacks: list[str] | None,
        default_stacks: list[str] | None,
        preset: str | None,
    ) -> list[str]:
        """Collect stack names in priority order."""
        names: list[str] = []

        # 1. Explicit stacks (highest priority)
        names.extend(s.name for s in explicit_stacks)

        # 2. Page stacks
        if page_stacks:
            names.extend(page_stacks)

        # 3. Layout stacks
        if layout_stacks:
            names.extend(layout_stacks)

        # 4. Default stacks
        if default_stacks:
            names.extend(default_stacks)

        # 5. Preset stacks (lowest priority, but preset can override defaults)
        if preset:
            # Preset stacks are merged into default_stacks via settings
            pass

        return names

    def _expand_stacks(self, stack_names: list[str]) -> list[AssetStack]:
        """Expand stack names, handling 'extends' recursively."""
        # Get all stack definitions from settings
        all_stacks = self._get_all_stack_definitions()
        expanded: list[AssetStack] = []
        seen: set[str] = set()

        def expand(name: str, path: list[str] | None = None):
            if path is None:
                path = []
            if name in path:
                raise ValueError(f"Circular stack dependency: {' -> '.join(path)} -> {name}")
            if name in seen:
                return
            if name not in all_stacks:
                logger.warning("Unknown stack: %s", name)
                return
            path.append(name)
            stack = all_stacks[name]
            # First expand parent stacks
            for parent_name in stack.extends:
                expand(parent_name, path.copy())
            # Then add this stack
            if name not in seen:
                expanded.append(stack)
                seen.add(name)
            path.pop()

        for name in stack_names:
            expand(name)

        return expanded

    def _get_all_stack_definitions(self) -> dict[str, AssetStack]:
        """Get all stack definitions from Django settings."""
        stacks: dict[str, AssetStack] = {}
        try:
            from django.conf import settings
            # FUSION_ASSET_STACKS
            asset_stacks = getattr(settings, "FUSION_ASSET_STACKS", {}) or {}
            for name, config in asset_stacks.items():
                if isinstance(config, dict):
                    stacks[name] = AssetStack.from_dict({**config, "name": name})
                elif isinstance(config, AssetStack):
                    stacks[name] = config

            # Also include legacy FUSION_ASSETS as "default" stack
            fusion_assets = getattr(settings, "FUSION_ASSETS", {}) or {}
            if fusion_assets:
                stacks.setdefault("default", self._fusion_assets_to_stack(fusion_assets))

        except Exception:
            pass
        return stacks

    def _fusion_assets_to_stack(self, fusion_assets: dict[str, Any]) -> AssetStack:
        """Convert legacy FUSION_ASSETS dict to a 'default' stack."""
        entries: list[AssetEntry] = []
        top = fusion_assets.get("top", {}) or {}
        bottom = fusion_assets.get("bottom", {}) or {}

        for bucket, urls in top.items():
            if isinstance(urls, list):
                for url in urls:
                    if isinstance(url, str):
                        asset_type = AssetType.FONT if bucket == "fonts" else (
                            AssetType.PRECONNECT if bucket == "preconnect" else
                            AssetType.INLINE_CSS if bucket == "inline_css" else
                            AssetType.CSS
                        )
                        entries.append(AssetEntry(
                            url=url,
                            type=asset_type,
                            layer=AssetLayer.FRAMEWORK,
                            source="fusion_assets",
                        ))
                    elif isinstance(url, dict):
                        entries.append(AssetEntry.from_dict({**url, "layer": AssetLayer.FRAMEWORK}))

        for bucket, urls in bottom.items():
            if isinstance(urls, list):
                for url in urls:
                    if isinstance(url, str):
                        asset_type = AssetType.JS if bucket == "js" else (
                            AssetType.MODULEPRELOAD if bucket == "modulepreload" else
                            AssetType.INLINE_JS
                        )
                        entries.append(AssetEntry(
                            url=url,
                            type=asset_type,
                            layer=AssetLayer.FRAMEWORK,
                            source="fusion_assets",
                        ))
                    elif isinstance(url, dict):
                        entries.append(AssetEntry.from_dict({**url, "layer": AssetLayer.FRAMEWORK}))

        return AssetStack(
            name="default",
            kind=StackKind.STATIC,
            assets=entries,
            layer=AssetLayer.FRAMEWORK,
        )

    def _check_conditions(self, stack: AssetStack, context: PipelineContext) -> bool:
        """Check if stack conditions are met.

        Conditions are a dict mapping condition type to allowed values:
        - "page": list of page template paths
        - "language": list of language codes
        - "direction": list of "ltr" | "rtl"
        - "tenant": list of tenant identifiers
        - "template_path": list of template paths
        - "serving_mode": list of serving modes
        - "theme": list of theme names
        - "brand": list of brand names

        All conditions must match (AND logic). Within a condition type,
        any value can match (OR logic).
        """
        if not stack.conditions:
            return True

        # Map condition types to context attributes
        condition_map = {
            "page": context.page,
            "language": context.language,
            "direction": context.direction,
            "tenant": context.tenant,
            "template_path": context.template_path,
            "serving_mode": context.serving_mode,
            "theme": context.theme,
            "brand": context.brand,
        }

        for condition_type, allowed_values in stack.conditions.items():
            current_value = condition_map.get(condition_type)
            if current_value is None:
                # No context for this condition type - condition not met
                return False
            if isinstance(allowed_values, list):
                if current_value not in allowed_values:
                    return False
            elif current_value != allowed_values:
                return False

        return True

    def _get_variant_entries(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry] | None:
        """Get variant-specific entries if applicable.

        Variants are a dict mapping variant name to list of AssetEntry objects.
        Supported variants: "light", "dark", "rtl", "theme", "brand", "tenant"

        Priority order (first match wins):
        1. Explicit context.variant
        2. Dark mode (if context indicates dark)
        3. RTL (if context.direction == "rtl")
        4. Theme variant (if context.theme matches)
        5. Brand variant (if context.brand matches)
        6. Tenant variant (if context.tenant matches)
        """
        if not stack.variants:
            return None

        # Build variant priority list
        variant_priority: list[str] = []

        # 1. Explicit variant from context
        if context.variant:
            variant_priority.append(context.variant)

        # 2. Dark/light mode
        # Check if there's a dark mode indicator in context
        # This could be set by a middleware or from the request
        if hasattr(context, "dark_mode") and context.dark_mode:
            variant_priority.append("dark")
        elif hasattr(context, "dark_mode") and context.dark_mode is False:
            variant_priority.append("light")

        # 3. RTL variant
        if context.direction == "rtl":
            variant_priority.append("rtl")

        # 4. Theme variant (named theme key first, then generic "theme" key)
        if context.theme:
            variant_priority.append(context.theme)
            variant_priority.append("theme")

        # 5. Brand variant (named brand key first, then generic "brand" key)
        if context.brand:
            variant_priority.append(context.brand)
            variant_priority.append("brand")

        # 6. Tenant variant (named tenant key first, then generic "tenant" key)
        if context.tenant:
            variant_priority.append(context.tenant)
            variant_priority.append("tenant")

        # Find first matching variant
        for variant_key in variant_priority:
            if variant_key in stack.variants:
                return stack.variants[variant_key]

        return None

    def _sort_and_dedupe(self, entries: list[AssetEntry]) -> list[AssetEntry]:
        """Sort entries by layer, then deduplicate by URL.

        Replacement rule: if an entry has replace=True, it replaces any
        existing entry with the same URL at the same or later layer.
        """
        # Sort by layer weight, then by source (stack order), then by weight
        layer_weights = get_layer_weights()
        entries.sort(key=lambda e: (
            layer_weights.get(e.layer, e.layer.value),
            e.source or "",
            e.weight,
        ))

        # Deduplicate by URL
        seen: dict[str, AssetEntry] = {}
        result: list[AssetEntry] = []

        for entry in entries:
            if entry.replace:
                # Replace any existing entry with same URL
                if entry.url in seen:
                    # Remove the old entry from result
                    result = [e for e in result if e.url != entry.url]
                    del seen[entry.url]
            elif entry.url in seen:
                # URL already seen, skip this one (first wins)
                continue

            seen[entry.url] = entry
            result.append(entry)

        return result

    def to_resolved_assets(self, entries: list[AssetEntry]) -> "ResolvedAssets":
        """Convert flat entry list to ResolvedAssets buckets."""
        from django_fusion.config.asset_stacks import ResolvedAssets

        resolved = ResolvedAssets()
        for entry in entries:
            if entry.type in (AssetType.CSS, AssetType.FONT, AssetType.PRECONNECT, AssetType.INLINE_CSS):
                bucket = "css"
                if entry.type == AssetType.FONT:
                    bucket = "fonts"
                elif entry.type == AssetType.PRECONNECT:
                    bucket = "preconnect"
                elif entry.type == AssetType.INLINE_CSS:
                    bucket = "inline_css"
                elif entry.preload:
                    bucket = "preload"
                resolved.top[bucket].append(entry)
            elif entry.type in (AssetType.JS, AssetType.MODULEPRELOAD, AssetType.INLINE_JS):
                bucket = "js"
                if entry.type == AssetType.MODULEPRELOAD or entry.preload:
                    bucket = "modulepreload"
                elif entry.type == AssetType.INLINE_JS:
                    bucket = "inline_js"
                resolved.bottom[bucket].append(entry)
            elif entry.type == AssetType.PRELOAD:
                resolved.top["preload"].append(entry)
        return resolved