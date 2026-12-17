"""JSON views for the django-fusion asset manifest.

This module is intentionally framework-level. Site-specific webpack output
paths remain configured by each Django project's ``FUSION_ASSETS`` setting.
"""

from __future__ import annotations

import hashlib
import json
import os
from copy import deepcopy
from pathlib import Path
from typing import Any

from django.http import JsonResponse
from django.views import View

from django_fusion.config.manifest import load_merged_asset_manifest, load_asset_manifest_v2
from django_fusion.config.asset_stacks import AssetManifestV2, Environment, ServingMode
from django_fusion.config.asset_pipeline import get_pipeline_registry, PipelineContext, StackResolver
from django_fusion.config.assets import get_default_stacks_setting, get_asset_env_setting
from django.conf import settings


def _get_asset_version_header() -> str:
    """Generate a version header for asset skew detection.

    Returns a hash based on the manifest file and settings.
    """
    try:
        # Try to get manifest file path
        manifest_settings = getattr(settings, "FUSION_ASSET_MANIFEST", {})
        manifest_path = manifest_settings.get("OUTPUT_PATH")
        static_root = getattr(settings, "STATIC_ROOT", None)

        if manifest_path:
            path = Path(manifest_path)
        elif static_root:
            path = Path(static_root) / "assets" / "manifest.json"
        else:
            path = Path("assets/manifest.json")

        if path.exists():
            # Hash the manifest file content
            with open(path, "rb") as f:
                content = f.read()
            return hashlib.sha256(content).hexdigest()[:16]

        # Fallback: hash the settings signature
        settings_sig = f"{getattr(settings, 'FUSION_ASSET_STACKS', {})}-{getattr(settings, 'FUSION_DEFAULT_STACKS', [])}"
        return hashlib.sha256(settings_sig.encode()).hexdigest()[:16]
    except Exception:
        return "unknown"


def _add_version_header(response: JsonResponse) -> JsonResponse:
    """Add version skew header to response."""
    response["X-Fusion-Asset-Version"] = _get_asset_version_header()
    return response


_DEFAULT_ASSETS: dict[str, dict[str, list[Any]]] = {
    "top": {
        "css": [],
        "fonts": [],
        "preconnect": [],
        "inline_css": [],
    },
    "bottom": {
        "js": [],
        "inline_js": [],
    },
}


def _get_assets_config() -> dict[str, Any]:
    """Return a defensive merged config for API and template consumers."""
    merged = load_merged_asset_manifest()
    result: dict[str, Any] = deepcopy(_DEFAULT_ASSETS)
    for section in ("top", "bottom"):
        values = merged.get(section, {}) or {}
        if isinstance(values, dict):
            result[section].update(values)
    for key in ("version", "components", "webpack"):
        if key in merged:
            result[key] = deepcopy(merged[key])
    return result


def _resolve_stacks_for_request(request) -> dict[str, Any]:
    """Resolve stacks based on request parameters."""
    # Extract query parameters
    stacks = request.GET.get("stacks", "").strip()
    page = request.GET.get("page", "").strip()
    layout = request.GET.get("layout", "").strip()
    preset = request.GET.get("preset", "").strip()
    env = request.GET.get("env", "").strip()

    stack_names = [s.strip() for s in stacks.split(",") if s.strip()] if stacks else None
    page_stacks = [page] if page else None
    layout_stacks = [layout] if layout else None

    registry = get_pipeline_registry()
    resolver = StackResolver(registry)
    context = PipelineContext()
    if env:
        context.env = env
    else:
        context.env = get_asset_env_setting()

    default_stacks = get_default_stacks_setting()

    result = resolver.resolve(
        explicit_stacks=[],
        page_stacks=page_stacks,
        layout_stacks=layout_stacks,
        default_stacks=default_stacks,
        preset=preset or None,
        env=env or None,
    )

    resolved = resolver.to_resolved_assets(result.entries)

    return {
        "resolved": resolved.to_dict(),
        "stacks_resolved": result.resolved_stacks,
        "warnings": result.warnings,
        "errors": result.errors,
    }


# ── Legacy v1 API ──────────────────────────────────────────────────────


class AssetsTopView(View):
    """Return CSS links, font preloads, and preconnect hints."""

    def get(self, request, *args: Any, **kwargs: Any) -> JsonResponse:
        # Check for v2 parameters
        if request.GET.get("stacks") or request.GET.get("page") or request.GET.get("layout"):
            result = _resolve_stacks_for_request(request)
            return _add_version_header(JsonResponse({"status": "ok", "data": result["resolved"].get("top", {})}))

        return _add_version_header(JsonResponse({"status": "ok", "data": _get_assets_config()["top"]}))


class AssetsBottomView(View):
    """Return deferred JavaScript assets for the end of the document."""

    def get(self, request, *args: Any, **kwargs: Any) -> JsonResponse:
        if request.GET.get("stacks") or request.GET.get("page") or request.GET.get("layout"):
            result = _resolve_stacks_for_request(request)
            return _add_version_header(JsonResponse({"status": "ok", "data": result["resolved"].get("bottom", {})}))

        return _add_version_header(JsonResponse({"status": "ok", "data": _get_assets_config()["bottom"]}))


class AssetsManifestView(View):
    """Return the complete top/bottom asset manifest."""

    def get(self, request, *args: Any, **kwargs: Any) -> JsonResponse:
        if request.GET.get("stacks") or request.GET.get("page") or request.GET.get("layout"):
            result = _resolve_stacks_for_request(request)
            return _add_version_header(JsonResponse({"status": "ok", "data": result["resolved"]}))

        return _add_version_header(JsonResponse({"status": "ok", "data": _get_assets_config()}))


# ── Per-component asset endpoints (Phase 3) ──────────────────────


class ComponentAssetsView(View):
    """Return the full component→chunk map."""

    def get(self, request, *args: Any, **kwargs: Any) -> JsonResponse:
        from django_fusion.core.assets.component_map import ComponentAssetMap

        asset_map = ComponentAssetMap()
        return _add_version_header(JsonResponse({
            "status": "ok",
            "data": asset_map.get_all_components(),
        }))


class ComponentAssetDetailView(View):
    """Return CSS/JS dependencies for a single component path."""

    def get(self, request, component_name: str, *args: Any, **kwargs: Any) -> JsonResponse:
        from django_fusion.core.assets.component_map import ComponentAssetMap

        asset_map = ComponentAssetMap()
        entry = asset_map.get_component_assets(component_name)
        if entry is None:
            return _add_version_header(JsonResponse(
                {"status": "error", "message": f"Component not found: {component_name}"},
                status=404,
            ))
        return _add_version_header(JsonResponse({"status": "ok", "data": entry.to_dict()}))


class PageAssetsView(View):
    """Return the minimal CSS/JS chunk set for a page's components."""

    def get(self, request, page_path: str, *args: Any, **kwargs: Any) -> JsonResponse:
        from django_fusion.fragments.skeleton.resolver import SkeletonResolver
        from django_fusion.core.assets.component_map import ComponentAssetMap

        resolver = SkeletonResolver()
        entries = resolver.resolve_page_skeleton(page_path)

        if not entries:
            return _add_version_header(JsonResponse(
                {"status": "error", "message": f"No components found for: {page_path}"},
                status=404,
            ))

        asset_map = ComponentAssetMap()
        component_paths = [e.component_path for e in entries]
        page_assets = asset_map.get_page_assets(component_paths)

        return _add_version_header(JsonResponse({"status": "ok", "data": page_assets}))


# ── v2 Stack-based API ─────────────────────────────────────────────────


class AssetStacksView(View):
    """Return all configured asset stacks."""

    def get(self, request, *args: Any, **kwargs: Any) -> JsonResponse:
        from django_fusion.config.assets import get_asset_stacks_settings
        from django_fusion.config.asset_stacks import StackKind

        stacks = get_asset_stacks_settings()
        output = {}
        for name, config in stacks.items():
            if isinstance(config, dict):
                output[name] = config
            else:
                output[name] = config.to_dict() if hasattr(config, "to_dict") else str(config)

        return _add_version_header(JsonResponse({"status": "ok", "data": output}))


class AssetStackDetailView(View):
    """Return a specific stack definition."""

    def get(self, request, stack_name: str, *args: Any, **kwargs: Any) -> JsonResponse:
        from django_fusion.config.assets import get_asset_stacks_settings

        stacks = get_asset_stacks_settings()
        if stack_name not in stacks:
            return _add_version_header(JsonResponse(
                {"status": "error", "message": f"Stack not found: {stack_name}"},
                status=404,
            ))

        config = stacks[stack_name]
        if isinstance(config, dict):
            return _add_version_header(JsonResponse({"status": "ok", "data": config}))
        elif hasattr(config, "to_dict"):
            return _add_version_header(JsonResponse({"status": "ok", "data": config.to_dict()}))
        else:
            return _add_version_header(JsonResponse({"status": "ok", "data": str(config)}))


class AssetManifestV2View(View):
    """Return the full v2 asset manifest."""

    def get(self, request, *args: Any, **kwargs: Any) -> JsonResponse:
        manifest = load_asset_manifest_v2()
        if not manifest:
            return _add_version_header(JsonResponse(
                {"status": "error", "message": "No v2 manifest found. Run generate_asset_manifest_v2."},
                status=404,
            ))

        # Check for query parameters to filter
        if request.GET.get("stacks") or request.GET.get("page") or request.GET.get("layout"):
            result = _resolve_stacks_for_request(request)
            output = {
                "version": 2,
                "env": manifest.env.value,
                "preset": manifest.preset,
                "serving_mode": manifest.serving_mode.value,
                "approach": manifest.approach,
                "resolved": result["resolved"],
                "warnings": result["warnings"],
                "errors": result["errors"],
            }
            return _add_version_header(JsonResponse({"status": "ok", "data": output}))

        return _add_version_header(JsonResponse({"status": "ok", "data": manifest.to_dict()}))


class AssetPresetsView(View):
    """Return available presets."""

    def get(self, request, *args: Any, **kwargs: Any) -> JsonResponse:
        # Presets are defined in settings
        from django.conf import settings

        presets = getattr(settings, "FUSION_ASSET_PRESETS", {}) or {}
        return _add_version_header(JsonResponse({"status": "ok", "data": presets}))


class AssetStackResolveView(View):
    """Resolve a specific combination of stacks and return the merged assets."""

    def get(self, request, *args: Any, **kwargs: Any) -> JsonResponse:
        result = _resolve_stacks_for_request(request)

        return _add_version_header(JsonResponse({
            "status": "ok",
            "data": {
                "resolved": result["resolved"],
                "stacks_resolved": result["stacks_resolved"],
                "warnings": result["warnings"],
                "errors": result["errors"],
            },
        }))