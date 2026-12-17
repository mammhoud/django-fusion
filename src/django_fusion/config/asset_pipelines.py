"""Built-in Asset Pipeline Adapters for django-fusion.

Each adapter implements the AssetPipeline protocol for a specific stack kind.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from django.conf import settings

from django_fusion.config.asset_pipeline import AssetPipeline, PipelineContext
from django_fusion.config.asset_stacks import (
    AssetEntry,
    AssetLayer,
    AssetManifestV2,
    AssetStack,
    AssetType,
    StackKind,
)

logger = logging.getLogger(__name__)


# ── Base Pipeline ─────────────────────────────────────────────────────


class BasePipeline:
    """Base class with common utilities for pipeline adapters."""

    @property
    def kind(self) -> StackKind:
        raise NotImplementedError

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        raise NotImplementedError

    def validate(self, stack: AssetStack, context: PipelineContext) -> list[str]:
        return []

    def get_manifest_path(self, stack: AssetStack, context: PipelineContext) -> Path | None:
        return None

    def _resolve_path(self, path: str, context: PipelineContext) -> Path | None:
        """Resolve a path relative to base_dir or static_root."""
        if not path:
            return None
        path_obj = Path(path)
        if path_obj.is_absolute():
            return path_obj if path_obj.exists() else None
        # Try static_root first
        if context.static_root:
            candidate = context.static_root / path
            if candidate.exists():
                return candidate
        # Try base_dir
        candidate = context.base_dir / path
        if candidate.exists():
            return candidate
        return None

    def _make_url(self, path: str, context: PipelineContext) -> str:
        """Convert a relative path to a public URL."""
        if path.startswith(("/", "http://", "https://", "//")):
            return path
        prefix = context.static_url.rstrip("/")
        return f"{prefix}/{path.lstrip('/')}"


# ── Static Pipeline (wraps existing FUSION_ASSETS) ─────────────────────


class StaticPipeline(BasePipeline):
    """Pipeline for static URL lists (legacy FUSION_ASSETS behavior)."""

    @property
    def kind(self) -> StackKind:
        return StackKind.STATIC

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        return stack.assets


# ── Webpack Pipeline ──────────────────────────────────────────────────


class WebpackPipeline(BasePipeline):
    """Pipeline for webpack-bundle-tracker (bundles.json)."""

    @property
    def kind(self) -> StackKind:
        return StackKind.WEBPACK

    def get_manifest_path(self, stack: AssetStack, context: PipelineContext) -> Path | None:
        if stack.stats_file:
            return self._resolve_path(stack.stats_file, context)
        # Check Django settings
        try:
            pipeline = getattr(settings, "FUSION_PIPELINE", {}) or {}
            webpack_cfg = pipeline.get("webpack", {}) if isinstance(pipeline, dict) else {}
            stats_file = webpack_cfg.get("stats_file")
            if stats_file:
                return self._resolve_path(stats_file, context)
        except Exception:
            pass
        return None

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        manifest_path = self.get_manifest_path(stack, context)
        if not manifest_path or not manifest_path.exists():
            if stack.optional:
                return []
            logger.warning("Webpack manifest not found: %s", stack.stats_file)
            return []

        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Failed to read webpack manifest: %s", exc)
            return [] if stack.optional else []

        entries: list[AssetEntry] = []
        chunks = payload.get("chunks", {}) if isinstance(payload, dict) else {}
        if not isinstance(chunks, dict):
            chunks = {}

        # Also handle "assets" format
        if not chunks and isinstance(payload, dict) and isinstance(payload.get("assets"), dict):
            chunks = payload["assets"]

        for bundle_name, chunk_entries in chunks.items():
            # Skip runtime/vendor/common bundles
            if bundle_name in ("main", "runtime", "vendor", "vendors", "common"):
                continue

            # Map bundle name to component path (for component layer)
            comp_path = self._bundle_to_component(bundle_name)

            for entry in (chunk_entries if isinstance(chunk_entries, list) else []):
                if isinstance(entry, dict):
                    url = entry.get("url") or entry.get("name") or entry.get("path", "")
                    name = entry.get("name", "")
                else:
                    url = entry
                    name = entry

                if not url:
                    continue

                # Ensure URL is properly formed
                if url.startswith(("http://", "https://", "//")):
                    final_url = url
                elif url.startswith("/"):
                    final_url = url
                else:
                    final_url = self._make_url(url, context)

                suffix = Path(name.split("?", 1)[0]).suffix.lower() if name else ""
                asset_type = AssetType.CSS if suffix == ".css" else AssetType.JS

                entries.append(AssetEntry(
                    url=final_url,
                    type=asset_type,
                    layer=stack.layer,
                    source=f"webpack:{bundle_name}",
                    weight=0,
                ))

        return entries

    def validate(self, stack: AssetStack, context: PipelineContext) -> list[str]:
        warnings = []
        manifest_path = self.get_manifest_path(stack, context)
        if not manifest_path or not manifest_path.exists():
            msg = f"Webpack manifest not found at {stack.stats_file or 'configured path'}"
            if stack.optional:
                warnings.append(f"Warning: {msg}")
            else:
                warnings.append(f"Error: {msg}")
        return warnings

    @staticmethod
    def _bundle_to_component(bundle_name: str) -> str | None:
        """Map webpack entry name to component template path."""
        if bundle_name in ("main", "runtime", "vendor", "vendors", "common"):
            return None
        candidate = bundle_name.replace("_", "/") + ".html"
        if "/" in candidate:
            return candidate
        return None


# ── Vite Pipeline ─────────────────────────────────────────────────────


class VitePipeline(BasePipeline):
    """Pipeline for Vite manifest (.vite/manifest.json)."""

    @property
    def kind(self) -> StackKind:
        return StackKind.VITE

    def get_manifest_path(self, stack: AssetStack, context: PipelineContext) -> Path | None:
        if stack.manifest:
            return self._resolve_path(stack.manifest, context)
        # Common Vite manifest locations
        for path in [
            context.base_dir / ".vite" / "manifest.json",
            context.base_dir / "dist" / ".vite" / "manifest.json",
            context.static_root / ".vite" / "manifest.json" if context.static_root else None,
        ]:
            if path and path.exists():
                return path
        return None

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        manifest_path = self.get_manifest_path(stack, context)
        if not manifest_path or not manifest_path.exists():
            if stack.optional:
                return []
            logger.warning("Vite manifest not found: %s", stack.manifest)
            return []

        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Failed to read Vite manifest: %s", exc)
            return [] if stack.optional else []

        entries: list[AssetEntry] = []
        if not isinstance(payload, dict):
            return entries

        # Determine which entry to use
        entry_name = stack.entry or "main"
        entry_data = payload.get(entry_name)
        if not entry_data:
            # Try to find any entry
            for v in payload.values():
                if isinstance(v, dict) and v.get("isEntry"):
                    entry_data = v
                    break

        if not entry_data or not isinstance(entry_data, dict):
            return entries

        # Process main entry
        file_path = entry_data.get("file")
        if file_path:
            entries.append(AssetEntry(
                url=self._make_url(file_path, context),
                type=AssetType.JS,
                layer=stack.layer,
                source=f"vite:{entry_name}",
                weight=0,
            ))

        # Process CSS imports
        for css_file in entry_data.get("css", []):
            entries.append(AssetEntry(
                url=self._make_url(css_file, context),
                type=AssetType.CSS,
                layer=stack.layer,
                source=f"vite:{entry_name}:css",
                weight=0,
            ))

        # Process dynamic imports recursively
        for imp in entry_data.get("imports", []):
            imp_data = payload.get(imp)
            if imp_data and isinstance(imp_data, dict):
                if imp_data.get("file"):
                    entries.append(AssetEntry(
                        url=self._make_url(imp_data["file"], context),
                        type=AssetType.JS,
                        layer=AssetLayer.COMPONENT,
                        source=f"vite:{imp}",
                        weight=10,
                    ))
                for css_file in imp_data.get("css", []):
                    entries.append(AssetEntry(
                        url=self._make_url(css_file, context),
                        type=AssetType.CSS,
                        layer=AssetLayer.COMPONENT,
                        source=f"vite:{imp}:css",
                        weight=10,
                    ))

        return entries

    def validate(self, stack: AssetStack, context: PipelineContext) -> list[str]:
        warnings = []
        manifest_path = self.get_manifest_path(stack, context)
        if not manifest_path or not manifest_path.exists():
            msg = f"Vite manifest not found at {stack.manifest or 'standard locations'}"
            if stack.optional:
                warnings.append(f"Warning: {msg}")
            else:
                warnings.append(f"Error: {msg}")
        return warnings


# ── Astro Pipeline ────────────────────────────────────────────────────


class AstroPipeline(BasePipeline):
    """Pipeline for Astro build output."""

    @property
    def kind(self) -> StackKind:
        return StackKind.ASTRO

    def get_manifest_path(self, stack: AssetStack, context: PipelineContext) -> Path | None:
        if stack.manifest:
            return self._resolve_path(stack.manifest, context)
        # Common Astro manifest locations
        for path in [
            context.base_dir / "dist" / "manifest.json",
            context.base_dir / "dist" / ".vite" / "manifest.json",
            context.static_root / "manifest.json" if context.static_root else None,
        ]:
            if path and path.exists():
                return path
        return None

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        manifest_path = self.get_manifest_path(stack, context)
        if not manifest_path or not manifest_path.exists():
            if stack.optional:
                return []
            logger.warning("Astro manifest not found: %s", stack.manifest)
            return []

        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Failed to read Astro manifest: %s", exc)
            return [] if stack.optional else []

        entries: list[AssetEntry] = []

        # Astro manifest can be route-based or a flat list
        if isinstance(payload, dict):
            # Check for route manifest
            if "routes" in payload:
                for route_data in payload["routes"].values():
                    self._process_astro_route(route_data, entries, context)
            # Check for entry manifest (Vite-style)
            elif any(isinstance(v, dict) and "file" in v for v in payload.values()):
                for entry_name, entry_data in payload.items():
                    if isinstance(entry_data, dict) and entry_data.get("file"):
                        entries.append(AssetEntry(
                            url=self._make_url(entry_data["file"], context),
                            type=AssetType.JS if entry_data["file"].endswith(".js") else AssetType.CSS,
                            layer=stack.layer,
                            source=f"astro:{entry_name}",
                            weight=0,
                        ))
                        for css_file in entry_data.get("css", []):
                            entries.append(AssetEntry(
                                url=self._make_url(css_file, context),
                                type=AssetType.CSS,
                                layer=stack.layer,
                                source=f"astro:{entry_name}:css",
                                weight=0,
                            ))
        return entries

    def _process_astro_route(self, route_data: dict, entries: list[AssetEntry], context: PipelineContext):
        """Process a single Astro route entry."""
        for script in route_data.get("scripts", []):
            if isinstance(script, str):
                entries.append(AssetEntry(
                    url=self._make_url(script, context),
                    type=AssetType.JS,
                    layer=AssetLayer.PAGE,
                    source="astro:route:script",
                    weight=0,
                ))
            elif isinstance(script, dict) and script.get("src"):
                entries.append(AssetEntry(
                    url=self._make_url(script["src"], context),
                    type=AssetType.JS,
                    layer=AssetLayer.PAGE,
                    source="astro:route:script",
                    weight=0,
                    module=script.get("type") == "module",
                ))

        for style in route_data.get("styles", []):
            if isinstance(style, str):
                entries.append(AssetEntry(
                    url=self._make_url(style, context),
                    type=AssetType.CSS,
                    layer=AssetLayer.PAGE,
                    source="astro:route:style",
                    weight=0,
                ))

    def validate(self, stack: AssetStack, context: PipelineContext) -> list[str]:
        warnings = []
        manifest_path = self.get_manifest_path(stack, context)
        if not manifest_path or not manifest_path.exists():
            msg = f"Astro manifest not found at {stack.manifest or 'standard locations'}"
            if stack.optional:
                warnings.append(f"Warning: {msg}")
            else:
                warnings.append(f"Error: {msg}")
        return warnings


# ── Tailwind Pipeline ─────────────────────────────────────────────────


class TailwindPipeline(BasePipeline):
    """Pipeline for Tailwind CSS (v4 CSS-first or v3 config)."""

    @property
    def kind(self) -> StackKind:
        return StackKind.TAILWIND

    def get_manifest_path(self, stack: AssetStack, context: PipelineContext) -> Path | None:
        # Tailwind doesn't have a traditional manifest, but we can check for output CSS
        if stack.entry:
            return self._resolve_path(stack.entry, context)
        return None

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        entries: list[AssetEntry] = []

        # For Tailwind, the output is typically a compiled CSS file
        # The entry point is the input CSS file (e.g., styles/globals.css)
        # The output path depends on the build system (vite, cli, webpack, postcss)

        pipeline = stack.pipeline or "vite"

        if pipeline == "vite":
            # Vite handles Tailwind via @tailwindcss/vite plugin
            # Output is in Vite manifest
            return self._resolve_vite_tailwind(stack, context)
        elif pipeline == "cli":
            # @tailwindcss/cli compiles to a CSS file
            return self._resolve_cli_tailwind(stack, context)
        elif pipeline == "postcss":
            # PostCSS plugin
            return self._resolve_postcss_tailwind(stack, context)
        elif pipeline == "webpack":
            # webpack with postcss-loader
            return self._resolve_webpack_tailwind(stack, context)

        return entries

    def _resolve_vite_tailwind(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        """Resolve Tailwind via Vite - delegate to VitePipeline."""
        # The Vite manifest will contain the Tailwind CSS
        # We just need to ensure the entry is included
        return []

    def _resolve_cli_tailwind(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        """Resolve Tailwind CLI output."""
        # Default output is typically assets/static/css/fusion.css or similar
        output_paths = [
            "assets/static/css/fusion.css",
            "assets/static/css/tailwind.css",
            "static/css/fusion.css",
            "static/css/tailwind.css",
        ]
        for path in output_paths:
            full_path = context.base_dir / path
            if full_path.exists():
                return [AssetEntry(
                    url=self._make_url(path, context),
                    type=AssetType.CSS,
                    layer=stack.layer,
                    source="tailwind:cli",
                    weight=0,
                )]
        return []

    def _resolve_postcss_tailwind(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        """Resolve Tailwind via PostCSS."""
        return []

    def _resolve_webpack_tailwind(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        """Resolve Tailwind via webpack."""
        return []

    def validate(self, stack: AssetStack, context: PipelineContext) -> list[str]:
        warnings = []

        # Validate content globs
        if not stack.content and stack.pipeline != "vite":
            warnings.append("Tailwind stack has no content globs; CSS may be empty")

        # Check if tailwindcss is available
        try:
            import tailwindcss  # noqa: F401
        except ImportError:
            if stack.pipeline == "cli":
                warnings.append("tailwindcss package not installed; CLI build will fail")

        return warnings


# ── Bootstrap Pipeline ────────────────────────────────────────────────


class BootstrapPipeline(BasePipeline):
    """Pipeline for Bootstrap SCSS/CSS."""

    @property
    def kind(self) -> StackKind:
        return StackKind.BOOTSTRAP

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        entries: list[AssetEntry] = []

        if stack.entry:
            # Check for compiled CSS output
            output_paths = [
                stack.entry.replace(".scss", ".css"),
                stack.entry.replace(".scss", ".min.css"),
                "assets/static/css/bootstrap.css",
                "static/css/bootstrap.css",
            ]
            for path in output_paths:
                full_path = self._resolve_path(path, context)
                if full_path:
                    entries.append(AssetEntry(
                        url=self._make_url(path, context),
                        type=AssetType.CSS,
                        layer=stack.layer,
                        source="bootstrap",
                        weight=0,
                    ))
                    # Check for RTL variant
                    if stack.rtl:
                        rtl_path = path.replace(".css", ".rtl.css")
                        rtl_full = self._resolve_path(rtl_path, context)
                        if rtl_full:
                            entries.append(AssetEntry(
                                url=self._make_url(rtl_path, context),
                                type=AssetType.CSS,
                                layer=stack.layer,
                                source="bootstrap:rtl",
                                weight=0,
                                condition="rtl",
                            ))
                    break

        return entries

    def validate(self, stack: AssetStack, context: PipelineContext) -> list[str]:
        warnings = []
        if stack.entry:
            full_path = self._resolve_path(stack.entry, context)
            if not full_path:
                warnings.append(f"Bootstrap entry not found: {stack.entry}")
        return warnings


# ── SCSS Pipeline ────────────────────────────────────────────────────


class ScssPipeline(BasePipeline):
    """Pipeline for generic Sass/SCSS compilation."""

    @property
    def kind(self) -> StackKind:
        return StackKind.SCSS

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        entries: list[AssetEntry] = []

        if stack.entry:
            output_path = stack.entry.replace(".scss", ".css").replace(".sass", ".css")
            full_path = self._resolve_path(output_path, context)
            if full_path:
                entries.append(AssetEntry(
                    url=self._make_url(output_path, context),
                    type=AssetType.CSS,
                    layer=stack.layer,
                    source="scss",
                    weight=0,
                ))

        return entries


# ── Gulp Pipeline ────────────────────────────────────────────────────


class GulpPipeline(BasePipeline):
    """Pipeline for legacy Gulp manifests."""

    @property
    def kind(self) -> StackKind:
        return StackKind.GULP

    def get_manifest_path(self, stack: AssetStack, context: PipelineContext) -> Path | None:
        if stack.manifest:
            return self._resolve_path(stack.manifest, context)
        return None

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        manifest_path = self.get_manifest_path(stack, context)
        if not manifest_path or not manifest_path.exists():
            if stack.optional:
                return []
            return []

        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

        entries: list[AssetEntry] = []
        if isinstance(payload, dict):
            for key, value in payload.items():
                if isinstance(value, str):
                    entries.append(AssetEntry(
                        url=self._make_url(value, context),
                        type=AssetType.CSS if value.endswith(".css") else AssetType.JS,
                        layer=stack.layer,
                        source=f"gulp:{key}",
                        weight=0,
                    ))
                elif isinstance(value, list):
                    for v in value:
                        if isinstance(v, str):
                            entries.append(AssetEntry(
                                url=self._make_url(v, context),
                                type=AssetType.CSS if v.endswith(".css") else AssetType.JS,
                                layer=stack.layer,
                                source=f"gulp:{key}",
                                weight=0,
                            ))
        return entries


# ── CDN Pipeline ─────────────────────────────────────────────────────


class CDNPipeline(BasePipeline):
    """Pipeline for external CDN URLs with SRI/CSP support."""

    @property
    def kind(self) -> StackKind:
        return StackKind.CDN

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        entries: list[AssetEntry] = []

        for asset in stack.assets:
            if asset.url.startswith(("http://", "https://", "//")):
                # External URL - ensure SRI and crossorigin
                entry = AssetEntry(
                    url=asset.url,
                    type=asset.type,
                    layer=asset.layer,
                    integrity=asset.integrity,
                    crossorigin=asset.crossorigin or "anonymous",
                    nonce=asset.nonce or context.csp_nonce,
                    source="cdn",
                    weight=asset.weight,
                )
                entries.append(entry)

        return entries

    def validate(self, stack: AssetStack, context: PipelineContext) -> list[str]:
        warnings = []
        for asset in stack.assets:
            if asset.url.startswith(("http://", "https://", "//")):
                if not asset.integrity:
                    warnings.append(f"CDN asset missing SRI integrity: {asset.url}")
        return warnings


# ── Component Pipeline ───────────────────────────────────────────────


class ComponentPipeline(BasePipeline):
    """Pipeline for co-located component assets (from component manifest)."""

    @property
    def kind(self) -> StackKind:
        return StackKind.COMPONENT

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        # This pipeline is primarily used by the StackResolver's component layer
        # which merges entries from the analyzer/skeleton system
        return stack.assets


# ── Inline Pipeline ──────────────────────────────────────────────────


class InlinePipeline(BasePipeline):
    """Pipeline for inline CSS/JS."""

    @property
    def kind(self) -> StackKind:
        return StackKind.INLINE

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        return stack.assets


# ── Package Pipeline ─────────────────────────────────────────────────


class PackagePipeline(BasePipeline):
    """Pipeline for workspace packages (e.g., @operits/design-system, fusion-js)."""

    @property
    def kind(self) -> StackKind:
        return StackKind.PACKAGE

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        entries: list[AssetEntry] = []

        for asset in stack.assets:
            if asset.url.startswith("@"):
                # Package reference - resolve via node_modules or workspace
                pkg_name = asset.url.split("/")[0] if "/" in asset.url else asset.url
                resolved_url = self._resolve_package_asset(pkg_name, asset.url, context)
                if resolved_url:
                    entries.append(AssetEntry(
                        url=resolved_url,
                        type=asset.type,
                        layer=asset.layer,
                        source=f"package:{pkg_name}",
                        weight=asset.weight,
                    ))
            else:
                entries.append(asset)

        return entries

    def _resolve_package_asset(self, pkg_name: str, original_url: str, context: PipelineContext) -> str | None:
        """Resolve a package asset to a public URL."""
        # Check workspace packages first
        workspace_packages = getattr(settings, "FUSION_WORKSPACE_PACKAGES", {}) or {}
        if pkg_name in workspace_packages:
            pkg_path = workspace_packages[pkg_name]
            relative = original_url[len(pkg_name):].lstrip("/")
            return self._make_url(f"{pkg_path}/{relative}", context)

        # Fallback: try node_modules
        node_modules = context.base_dir / "node_modules" / pkg_name
        if node_modules.exists():
            relative = original_url[len(pkg_name):].lstrip("/")
            return self._make_url(f"node_modules/{pkg_name}/{relative}", context)

        return None


# ── Remote Manifest Pipeline ─────────────────────────────────────────


class RemoteManifestPipeline(BasePipeline):
    """Pipeline for fetching manifest from remote URL at runtime."""

    @property
    def kind(self) -> StackKind:
        return StackKind.REMOTE_MANIFEST

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        # This pipeline is meant for runtime fetching via the API
        # At build time, it returns empty; the API handles the fetch
        return []


# ── Django Static Pipeline ───────────────────────────────────────────


class DjangoStaticPipeline(BasePipeline):
    """Pipeline for Django staticfiles storage (ManifestStaticFilesStorage)."""

    @property
    def kind(self) -> StackKind:
        return StackKind.DJANGO_STATIC

    def get_manifest_path(self, stack: AssetStack, context: PipelineContext) -> Path | None:
        if context.static_root:
            return context.static_root / "staticfiles.json"
        return None

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        manifest_path = self.get_manifest_path(stack, context)
        if not manifest_path or not manifest_path.exists():
            return []

        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []

        entries: list[AssetEntry] = []
        paths = payload.get("paths", {}) if isinstance(payload, dict) else {}
        for logical, hashed in paths.items():
            if isinstance(hashed, str):
                entries.append(AssetEntry(
                    url=self._make_url(hashed, context),
                    type=AssetType.CSS if hashed.endswith(".css") else AssetType.JS,
                    layer=stack.layer,
                    source="django-static",
                    weight=0,
                ))
        return entries


# ── Stack Pipeline (Composite) ───────────────────────────────────────


class StackPipeline(BasePipeline):
    """Pipeline for composite stacks that extend other stacks.

    This handles the `extends` mechanism where a stack of kind="stack"
    composes multiple other stacks.
    """

    @property
    def kind(self) -> StackKind:
        return StackKind.STACK

    def resolve(self, stack: AssetStack, context: PipelineContext) -> list[AssetEntry]:
        # StackPipeline doesn't directly resolve - the StackResolver handles
        # the `extends` expansion. This pipeline is a marker.
        return stack.assets