"""Generate Asset Manifest v2 (stack-based)."""

from __future__ import annotations

from argparse import ArgumentParser
from typing import Any, final

from django_fusion.management.commands.base import BaseCommand

from django_fusion.config.manifest import (
    generate_asset_manifest_v2,
    save_asset_manifest_v2,
)
from django_fusion.config.assets import get_default_stacks_setting, get_asset_env_setting


@final
class Command(BaseCommand):
    help: str = "Generates a v2 stack-based asset manifest"

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument(
            "--output",
            type=str,
            default=None,
            help=(
                "Path where the manifest file should be saved. Defaults to "
                "STATIC_ROOT/assets/manifest.json"
            ),
        )
        parser.add_argument(
            "--page",
            type=str,
            default=None,
            help="Page template path for page-specific stacks",
        )
        parser.add_argument(
            "--layout",
            type=str,
            default=None,
            help="Layout name for layout-specific stacks",
        )
        parser.add_argument(
            "--preset",
            type=str,
            default=None,
            help="Preset name",
        )
        parser.add_argument(
            "--env",
            type=str,
            choices=["dev", "preview", "prod", "test"],
            default=None,
            help="Environment (default: from FUSION_ASSET_ENV or DEBUG)",
        )
        parser.add_argument(
            "--check",
            action="store_true",
            help="Validate existing manifest instead of generating",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["check"]:
            # Validate existing manifest
            self._check_manifest()
            return

        # Generate v2 manifest
        page = options["page"]
        layout = options["layout"]
        preset = options["preset"]
        env = options["env"]

        page_stacks = [page] if page else None
        layout_stacks = [layout] if layout else None

        manifest = generate_asset_manifest_v2(
            page_stacks=page_stacks,
            layout_stacks=layout_stacks,
            preset=preset,
            env=env,
        )

        output_path = options["output"]
        saved_path = save_asset_manifest_v2(manifest, output_path)

        self.stdout.write(
            self.style.SUCCESS(
                f"Asset Manifest v2 generated successfully at {saved_path}"
            )
        )

        # Print summary
        top_count = sum(len(v) for v in manifest.resolved.top.values())
        bottom_count = sum(len(v) for v in manifest.resolved.bottom.values())
        self.stdout.write(f"  Stacks defined: {len(manifest.stacks)}")
        self.stdout.write(f"  Top assets: {top_count}")
        self.stdout.write(f"  Bottom assets: {bottom_count}")
        self.stdout.write(f"  Preset: {manifest.preset or 'none'}")
        self.stdout.write(f"  Env: {manifest.env.value}")

    def _check_manifest(self) -> None:
        """Validate existing v2 manifest."""
        from django_fusion.config.manifest import load_asset_manifest_v2
        from django_fusion.config.asset_pipeline import get_pipeline_registry, PipelineContext, StackResolver
        from django_fusion.config.assets import get_asset_stacks_settings, get_default_stacks_setting

        manifest = load_asset_manifest_v2()
        if not manifest:
            self.stdout.write(self.style.ERROR("No v2 manifest found"))
            return

        # Validate all stacks
        registry = get_pipeline_registry()
        resolver = StackResolver(registry)
        context = PipelineContext()

        all_stacks = resolver._get_all_stack_definitions()
        warnings: list[str] = []
        errors: list[str] = []

        self.stdout.write(f"Checking {len(all_stacks)} configured stacks...")

        for name, stack in all_stacks.items():
            # Validate stack
            stack_warnings = registry.validate_stack(stack, context)
            warnings.extend([f"[{name}] {w}" for w in stack_warnings])

            # Check if stack has pipeline adapter
            pipeline = registry.get(stack.kind)
            if pipeline is None:
                errors.append(f"[{name}] No pipeline adapter for kind: {stack.kind.value}")

        # Check default stacks exist
        default_stacks = get_default_stacks_setting()
        for name in default_stacks:
            if name not in all_stacks:
                warnings.append(f"Default stack '{name}' not found in FUSION_ASSET_STACKS")

        # Print results
        if warnings:
            self.stdout.write(self.style.WARNING(f"\nWarnings ({len(warnings)}):"))
            for w in warnings:
                self.stdout.write(f"  - {w}")

        if errors:
            self.stdout.write(self.style.ERROR(f"\nErrors ({len(errors)}):"))
            for e in errors:
                self.stdout.write(f"  - {e}")

        if not warnings and not errors:
            self.stdout.write(self.style.SUCCESS("All checks passed!"))

        # Check manifest file integrity
        from pathlib import Path
        from django_fusion.config.asset_stacks import AssetManifestV2
        from django.conf import settings

        manifest_path = getattr(settings, "FUSION_ASSET_MANIFEST_PATH", None)
        if manifest_path:
            path = Path(manifest_path)
        else:
            static_root = getattr(settings, "STATIC_ROOT", None)
            if static_root:
                path = Path(static_root) / "assets" / "manifest.json"
            else:
                path = Path("assets/manifest.json")

        if path.exists():
            self.stdout.write(f"\nManifest file: {path} ({path.stat().st_size} bytes)")
            loaded = AssetManifestV2.load(path)
            if loaded:
                self.stdout.write(self.style.SUCCESS("Manifest file is valid JSON v2"))
            else:
                self.stdout.write(self.style.ERROR("Manifest file is invalid or not v2"))
        else:
            self.stdout.write(self.style.WARNING(f"\nManifest file not found at {path}"))