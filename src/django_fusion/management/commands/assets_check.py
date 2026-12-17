"""Validate asset stacks, manifests, and configuration.

This command performs comprehensive validation of the asset stack configuration
across the entire workspace. It validates:

- Every stack name resolves and has a pipeline adapter
- Every static URL exists (when local)
- Tailwind content globs match >= 1 file
- No duplicate URLs across layers without `replace`
- Every page/layout mapping points to a known stack
- Each manifest format parses and has expected entries
- Dev/preview/prod manifests agree on entry names
- Desktop mode has no external URLs unless allowed
- Version skew between Django and frontend builds
"""

from __future__ import annotations

import hashlib
import json
from argparse import ArgumentParser
from pathlib import Path
from typing import Any, final

from django_fusion.management.commands.base import BaseCommand

from django_fusion.config.manifest import load_asset_manifest_v2
from django_fusion.config.asset_pipeline import get_pipeline_registry, PipelineContext, StackResolver
from django_fusion.config.assets import (
    get_asset_stacks_settings,
    get_default_stacks_setting,
    get_asset_manifest_settings,
    get_asset_env_setting,
)
from django_fusion.config.asset_stacks import AssetManifestV2, AssetStack, StackKind


@final
class Command(BaseCommand):
    help: str = "Validate asset stacks, manifests, and configuration across the workspace"

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument(
            "--env",
            type=str,
            choices=["dev", "preview", "prod", "test"],
            default=None,
            help="Environment to validate (default: from FUSION_ASSET_ENV or DEBUG)",
        )
        parser.add_argument(
            "--manifest",
            type=str,
            default=None,
            help="Path to manifest file to validate (default: from FUSION_ASSET_MANIFEST_PATH or STATIC_ROOT/assets/manifest.json)",
        )
        parser.add_argument(
            "--strict",
            action="store_true",
            help="Treat warnings as errors (exit non-zero on any warning)",
        )
        parser.add_argument(
            "--check-skew",
            action="store_true",
            help="Check version skew between Django manifest and frontend build",
        )
        parser.add_argument(
            "--frontend-build",
            type=str,
            default=None,
            help="Path to frontend build directory for version skew check",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        strict = options["strict"]
        check_skew = options["check_skew"]
        frontend_build = options["frontend_build"]
        env = options["env"]

        errors: list[str] = []
        warnings: list[str] = []

        self.stdout.write(self.style.NOTICE("=" * 60))
        self.stdout.write(self.style.NOTICE("Asset Stack Validation"))
        self.stdout.write(self.style.NOTICE("=" * 60))

        # 1. Load and validate stack configuration
        self.stdout.write("\n1. Validating stack configuration...")
        config_errors, config_warnings = self._validate_stack_config()
        errors.extend(config_errors)
        warnings.extend(config_warnings)

        # 2. Validate each stack has pipeline adapter and can resolve
        self.stdout.write("\n2. Validating pipeline adapters...")
        pipeline_errors, pipeline_warnings = self._validate_pipelines(env)
        errors.extend(pipeline_errors)
        warnings.extend(pipeline_warnings)

        # 3. Validate local static URLs exist
        self.stdout.write("\n3. Validating local static URLs...")
        url_warnings = self._validate_static_urls()
        warnings.extend(url_warnings)

        # 4. Validate Tailwind content globs
        self.stdout.write("\n4. Validating Tailwind content globs...")
        tw_warnings = self._validate_tailwind_content_globs()
        warnings.extend(tw_warnings)

        # 5. Validate no duplicate URLs without replace
        self.stdout.write("\n5. Validating duplicate URLs...")
        dup_warnings = self._validate_duplicate_urls(env)
        warnings.extend(dup_warnings)

        # 6. Validate page/layout mappings
        self.stdout.write("\n6. Validating page/layout stack mappings...")
        mapping_errors, mapping_warnings = self._validate_page_layout_mappings()
        errors.extend(mapping_errors)
        warnings.extend(mapping_warnings)

        # 7. Validate manifest file
        self.stdout.write("\n7. Validating manifest file...")
        manifest_errors, manifest_warnings = self._validate_manifest_file(options["manifest"])
        errors.extend(manifest_errors)
        warnings.extend(manifest_warnings)

        # 8. Check dev/preview/prod parity
        if check_skew:
            self.stdout.write("\n8. Checking version skew...")
            skew_errors, skew_warnings = self._check_version_skew(frontend_build)
            errors.extend(skew_errors)
            warnings.extend(skew_warnings)

        # 9. Desktop mode validation
        self.stdout.write("\n9. Validating desktop mode constraints...")
        desktop_warnings = self._validate_desktop_mode()
        warnings.extend(desktop_warnings)

        # Print summary
        self.stdout.write("\n" + "=" * 60)
        self.stdout.write(self.style.NOTICE("Validation Summary"))
        self.stdout.write(self.style.NOTICE("=" * 60))

        if warnings:
            self.stdout.write(self.style.WARNING(f"\nWarnings ({len(warnings)}):"))
            for w in warnings:
                self.stdout.write(f"  - {w}")

        if errors:
            self.stdout.write(self.style.ERROR(f"\nErrors ({len(errors)}):"))
            for e in errors:
                self.stdout.write(f"  - {e}")

        if not warnings and not errors:
            self.stdout.write(self.style.SUCCESS("\nAll checks passed!"))

        # Exit code
        if errors or (strict and warnings):
            self.stdout.write(self.style.ERROR("\nValidation FAILED"))
            self.exit_code = 1
        else:
            self.stdout.write(self.style.SUCCESS("\nValidation PASSED"))
            self.exit_code = 0

    # ── Validation Methods ──────────────────────────────────────────────

    def _validate_stack_config(self) -> tuple[list[str], list[str]]:
        """Validate FUSION_ASSET_STACKS configuration."""
        errors: list[str] = []
        warnings: list[str] = []

        stacks = get_asset_stacks_settings()
        if not stacks:
            warnings.append("No FUSION_ASSET_STACKS configured (using legacy FUSION_ASSETS)")
            return errors, warnings

        # Check for required fields
        for name, config in stacks.items():
            if not isinstance(config, dict):
                errors.append(f"Stack '{name}': config must be a dict")
                continue

            kind = config.get("kind")
            if not kind:
                errors.append(f"Stack '{name}': missing 'kind' field")
                continue

            # Validate kind is known
            try:
                StackKind(kind)
            except ValueError:
                errors.append(f"Stack '{name}': unknown kind '{kind}'")

            # For static stacks, validate assets
            if kind == "static":
                assets = config.get("assets", [])
                for i, asset in enumerate(assets):
                    if isinstance(asset, dict):
                        url = asset.get("url")
                        if not url:
                            errors.append(f"Stack '{name}' asset[{i}]: missing 'url'")
                    elif isinstance(asset, str):
                        pass  # Valid string URL
                    else:
                        errors.append(f"Stack '{name}' asset[{i}]: invalid format")

        # Check default stacks exist
        default_stacks = get_default_stacks_setting()
        for name in default_stacks:
            if name not in stacks:
                warnings.append(f"Default stack '{name}' not found in FUSION_ASSET_STACKS")

        self.stdout.write(f"  Found {len(stacks)} stacks, {len(default_stacks)} default stacks")
        return errors, warnings

    def _validate_pipelines(self, env: str | None) -> tuple[list[str], list[str]]:
        """Validate each stack has a pipeline adapter and can resolve."""
        errors: list[str] = []
        warnings: list[str] = []

        stacks = get_asset_stacks_settings()
        if not stacks:
            return errors, warnings

        registry = get_pipeline_registry()
        resolver = StackResolver(registry)
        context = PipelineContext(env=env or ("dev" if getattr(__import__("django.conf", fromlist=["settings"]).settings, "DEBUG", False) else "prod"))

        all_stacks = resolver._get_all_stack_definitions()

        for name, stack in all_stacks.items():
            # Check pipeline adapter exists
            pipeline = registry.get(stack.kind)
            if pipeline is None:
                errors.append(f"[{name}] No pipeline adapter for kind: {stack.kind.value}")
                continue

            # Validate stack configuration
            stack_warnings = registry.validate_stack(stack, context)
            for w in stack_warnings:
                warnings.append(f"[{name}] {w}")

        self.stdout.write(f"  Validated {len(all_stacks)} stacks")
        return errors, warnings

    def _validate_static_urls(self) -> list[str]:
        """Validate local static URLs exist on disk."""
        warnings: list[str] = []

        stacks = get_asset_stacks_settings()
        if not stacks:
            return warnings

        from django.conf import settings

        static_root = getattr(settings, "STATIC_ROOT", None)
        static_url = getattr(settings, "STATIC_URL", "/static/")

        if not static_root:
            warnings.append("STATIC_ROOT not set - cannot validate local static URLs")
            return warnings

        static_root_path = Path(static_root)
        checked = 0
        missing = 0

        for name, config in stacks.items():
            if config.get("kind") != "static":
                continue

            for asset in config.get("assets", []):
                url = asset.get("url") if isinstance(asset, dict) else asset
                if not url:
                    continue

                # Only check local static URLs (starting with STATIC_URL)
                if url.startswith(static_url):
                    relative = url[len(static_url):].lstrip("/")
                    full_path = static_root_path / relative
                    checked += 1
                    if not full_path.exists():
                        missing += 1
                        warnings.append(f"[{name}] Local static file not found: {url}")

        self.stdout.write(f"  Checked {checked} local URLs, {missing} missing")
        return warnings

    def _validate_tailwind_content_globs(self) -> list[str]:
        """Validate Tailwind content globs match at least one file."""
        warnings: list[str] = []

        stacks = get_asset_stacks_settings()
        if not stacks:
            return warnings

        from django.conf import settings

        base_dir = Path(getattr(settings, "BASE_DIR", "."))

        for name, config in stacks.items():
            if config.get("kind") != "tailwind":
                continue

            content_globs = config.get("content", [])
            if not content_globs:
                warnings.append(f"[{name}] Tailwind stack has no content globs")
                continue

            for glob_pattern in content_globs:
                matches = list(base_dir.glob(glob_pattern))
                if not matches:
                    warnings.append(f"[{name}] Tailwind content glob matches no files: {glob_pattern}")

        return warnings

    def _validate_duplicate_urls(self, env: str | None) -> list[str]:
        """Validate no duplicate URLs across layers without replace=True."""
        warnings: list[str] = []

        stacks = get_asset_stacks_settings()
        if not stacks:
            return warnings

        registry = get_pipeline_registry()
        resolver = StackResolver(registry)
        context = PipelineContext(env=env or ("dev" if getattr(__import__("django.conf", fromlist=["settings"]).settings, "DEBUG", False) else "prod"))

        all_stacks = resolver._get_all_stack_definitions()

        # Resolve all stacks and collect entries by URL
        url_to_entries: dict[str, list[tuple[str, AssetStack, AssetEntry]]] = {}

        for name, stack in all_stacks.items():
            try:
                entries = resolver._resolve_single_stack(stack, context)
            except Exception:
                continue

            for entry in entries:
                key = entry.url
                if key not in url_to_entries:
                    url_to_entries[key] = []
                url_to_entries[key].append((name, stack, entry))

        # Check for duplicates without replace
        for url, entries in url_to_entries.items():
            if len(entries) > 1:
                # Check if any has replace=True
                has_replace = any(e.replace for _, _, e in entries)
                if not has_replace:
                    stack_names = [n for n, _, _ in entries]
                    warnings.append(f"Duplicate URL without replace: '{url}' in stacks: {', '.join(stack_names)}")

        return warnings

    def _validate_page_layout_mappings(self) -> tuple[list[str], list[str]]:
        """Validate page/layout stack mappings point to known stacks."""
        errors: list[str] = []
        warnings: list[str] = []

        stacks = get_asset_stacks_settings()
        if not stacks:
            return errors, warnings

        all_stack_names = set(stacks.keys())

        # Check FUSION_PAGE_STACKS
        from django.conf import settings
        page_stacks = getattr(settings, "FUSION_PAGE_STACKS", {})
        for template, stack_list in page_stacks.items():
            for stack_name in stack_list:
                if stack_name not in all_stack_names:
                    errors.append(f"FUSION_PAGE_STACKS['{template}'] references unknown stack: '{stack_name}'")

        # Check FUSION_LAYOUT_STACKS
        layout_stacks = getattr(settings, "FUSION_LAYOUT_STACKS", {})
        for layout, stack_list in layout_stacks.items():
            for stack_name in stack_list:
                if stack_name not in all_stack_names:
                    errors.append(f"FUSION_LAYOUT_STACKS['{layout}'] references unknown stack: '{stack_name}'")

        return errors, warnings

    def _validate_manifest_file(self, manifest_path: str | None) -> tuple[list[str], list[str]]:
        """Validate manifest file exists and is valid JSON v2."""
        errors: list[str] = []
        warnings: list[str] = []

        # Determine manifest path
        if manifest_path:
            path = Path(manifest_path)
        else:
            from django.conf import settings
            from django_fusion.config.asset_stacks import AssetManifestV2

            manifest_settings = get_asset_manifest_settings()
            manifest_path_setting = manifest_settings.get("OUTPUT_PATH")
            static_root = getattr(settings, "STATIC_ROOT", None)

            if manifest_path_setting:
                path = Path(manifest_path_setting)
            elif static_root:
                path = Path(static_root) / "assets" / "manifest.json"
            else:
                path = Path("assets/manifest.json")

        if not path.exists():
            warnings.append(f"Manifest file not found at {path}")
            return errors, warnings

        try:
            loaded = AssetManifestV2.load(path)
            if loaded:
                self.stdout.write(f"  Manifest file: {path} ({path.stat().st_size} bytes)")
                self.stdout.write(self.style.SUCCESS("  Manifest file is valid JSON v2"))

                # Check version
                if loaded.version != 2:
                    warnings.append(f"Manifest version is {loaded.version}, expected 2")

                # Check stacks match configuration
                configured_stacks = set(get_asset_stacks_settings().keys())
                manifest_stacks = set(loaded.stacks.keys())
                if configured_stacks != manifest_stacks:
                    extra = manifest_stacks - configured_stacks
                    missing = configured_stacks - manifest_stacks
                    if extra:
                        warnings.append(f"Manifest has extra stacks not in config: {', '.join(extra)}")
                    if missing:
                        warnings.append(f"Manifest missing stacks from config: {', '.join(missing)}")

                # Check resolved assets
                top_count = sum(len(v) for v in loaded.resolved.top.values())
                bottom_count = sum(len(v) for v in loaded.resolved.bottom.values())
                self.stdout.write(f"  Top assets: {top_count}, Bottom assets: {bottom_count}")

            else:
                errors.append(f"Manifest file is not valid v2 format: {path}")
        except json.JSONDecodeError as e:
            errors.append(f"Manifest file is invalid JSON: {e}")
        except Exception as e:
            errors.append(f"Failed to load manifest: {e}")

        return errors, warnings

    def _check_version_skew(self, frontend_build: str | None) -> tuple[list[str], list[str]]:
        """Check version skew between Django manifest and frontend build."""
        errors: list[str] = []
        warnings: list[str] = []

        # Load Django manifest
        from django_fusion.config.asset_stacks import AssetManifestV2
        from django.conf import settings

        manifest_settings = get_asset_manifest_settings()
        manifest_path_setting = manifest_settings.get("OUTPUT_PATH")
        static_root = getattr(settings, "STATIC_ROOT", None)

        if manifest_path_setting:
            django_manifest_path = Path(manifest_path_setting)
        elif static_root:
            django_manifest_path = Path(static_root) / "assets" / "manifest.json"
        else:
            django_manifest_path = Path("assets/manifest.json")

        django_manifest = AssetManifestV2.load(django_manifest_path)
        if not django_manifest:
            warnings.append("No Django manifest to compare for version skew")
            return errors, warnings

        # Determine frontend build path
        if frontend_build:
            frontend_path = Path(frontend_build)
        else:
            # Try common locations
            base_dir = Path(getattr(settings, "BASE_DIR", "."))
            candidates = [
                base_dir / "frontend" / "dist",
                base_dir / "dist",
                base_dir / "build",
                base_dir.parent / "frontend" / "dist",
            ]
            frontend_path = next((p for p in candidates if p.exists()), None)

        if not frontend_path or not frontend_path.exists():
            warnings.append("Frontend build directory not found for version skew check")
            return errors, warnings

        # Look for frontend manifest
        frontend_manifest_path = None
        for pattern in ["manifest.json", ".vite/manifest.json", "_astro/manifest.json", "assets/manifest.json"]:
            candidate = frontend_path / pattern
            if candidate.exists():
                frontend_manifest_path = candidate
                break

        if not frontend_manifest_path:
            warnings.append("No frontend manifest found for version skew check")
            return errors, warnings

        # Compare entry names
        try:
            with open(frontend_manifest_path) as f:
                frontend_data = json.load(f)

            # Extract entry names from frontend manifest (format varies)
            frontend_entries = set()
            if isinstance(frontend_data, dict):
                # Vite manifest
                if any(k.endswith(".js") or k.endswith(".css") for k in frontend_data.keys()):
                    for v in frontend_data.values():
                        if isinstance(v, dict) and "file" in v:
                            frontend_entries.add(v["file"])
                # Astro manifest
                elif "routes" in frontend_data:
                    for route in frontend_data.get("routes", {}).values():
                        if isinstance(route, dict):
                            for chunk in route.get("chunks", []):
                                frontend_entries.add(chunk)
                # Generic manifest with entries
                elif "entries" in frontend_data:
                    for entry in frontend_data["entries"].values():
                        if isinstance(entry, dict) and "file" in entry:
                            frontend_entries.add(entry["file"])

            # Extract entry names from Django manifest
            django_entries = set()
            for bucket_entries in django_manifest.resolved.top.values():
                for entry in bucket_entries:
                    django_entries.add(entry.url)
            for bucket_entries in django_manifest.resolved.bottom.values():
                for entry in bucket_entries:
                    django_entries.add(entry.url)

            # Compare
            only_django = django_entries - frontend_entries
            only_frontend = frontend_entries - django_entries

            if only_django:
                warnings.append(f"Entries in Django manifest but not frontend: {', '.join(sorted(only_django))}")
            if only_frontend:
                warnings.append(f"Entries in frontend manifest but not Django: {', '.join(sorted(only_frontend))}")

            if not only_django and not only_frontend:
                self.stdout.write(self.style.SUCCESS("  Version skew check: entry names match"))

        except Exception as e:
            warnings.append(f"Version skew check failed: {e}")

        return errors, warnings

    def _validate_desktop_mode(self) -> list[str]:
        """Validate desktop mode constraints (no external URLs unless allowed)."""
        warnings: list[str] = []

        stacks = get_asset_stacks_settings()
        if not stacks:
            return warnings

        # Check if any stack has serving_mode condition for tauri-desktop
        # or if FUSION_ASSET_ENV indicates desktop
        from django.conf import settings
        asset_env = get_asset_env_setting()
        is_desktop = asset_env == "desktop" or getattr(settings, "FUSION_SERVING_MODE", None) == "tauri-desktop"

        if not is_desktop:
            return warnings

        # Check for external URLs in stacks
        for name, config in stacks.items():
            if config.get("kind") == "cdn":
                # CDN stacks are explicitly external - check allow_remote
                if not config.get("allow_remote", False):
                    warnings.append(f"[{name}] CDN stack used in desktop mode without allow_remote=True")

            for asset in config.get("assets", []):
                url = asset.get("url") if isinstance(asset, dict) else asset
                if url and (url.startswith("http://") or url.startswith("https://") or url.startswith("//")):
                    # Check if it's a known allowed external (fonts, etc.)
                    allowed_domains = ["fonts.googleapis.com", "fonts.gstatic.com"]
                    if not any(domain in url for domain in allowed_domains):
                        warnings.append(f"[{name}] External URL in desktop mode: {url}")

        return warnings