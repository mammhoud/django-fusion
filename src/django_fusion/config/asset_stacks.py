"""Asset Stack data structures for django-fusion.

This module defines the core data types for the pluggable asset pipeline system:
- AssetEntry: A single asset (CSS/JS/font/preconnect/inline)
- ResolvedAssets: The final resolved top/bottom asset buckets
- AssetManifest v2: The unified manifest format
- AssetStack: A named stack definition with kind, pipeline, and layer
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Literal



class AssetType(str, Enum):
    """Type of asset entry."""
    CSS = "css"
    JS = "js"
    FONT = "font"
    PRECONNECT = "preconnect"
    INLINE_CSS = "inline_css"
    INLINE_JS = "inline_js"
    MODULEPRELOAD = "modulepreload"
    PRELOAD = "preload"


class AssetLayer(int, Enum):
    """Asset layer ordering (lower = earlier in output)."""
    RESET = 0
    TOKENS = 10
    FRAMEWORK = 20
    THEME = 30
    LAYOUT = 40
    PAGE = 50
    COMPONENT = 60
    OVERRIDE = 70
    VENDOR = 80  # for vendor chunks
    FONT_LAYER = 90  # for font/preconnect grouping


class StackKind(str, Enum):
    """Kind of asset stack - determines which pipeline adapter to use."""
    STATIC = "static"           # Explicit URL lists (existing FUSION_ASSETS)
    WEBPACK = "webpack"         # Webpack bundle tracker (bundles.json)
    VITE = "vite"               # Vite manifest (.vite/manifest.json)
    ASTRO = "astro"             # Astro build output (dist/_astro/, manifest.json)
    TAILWIND = "tailwind"       # Tailwind CSS (v4 CSS-first or v3 config)
    BOOTSTRAP = "bootstrap"     # Bootstrap SCSS/CSS (+ RTL)
    SCSS = "scss"               # Generic Sass entry
    GULP = "gulp"               # Legacy Gulp manifest
    CDN = "cdn"                 # External CDN URLs with integrity/crossorigin
    COMPONENT = "component"     # Co-located component assets
    INLINE = "inline"           # Inline CSS/JS
    PACKAGE = "package"         # Workspace packages (@operits/design-system, fusion-js)
    REMOTE_MANIFEST = "remote-manifest"  # Fetch JSON manifest at runtime
    DJANGO_STATIC = "django-static"      # Django staticfiles storage manifest
    STACK = "stack"             # Composite stack (extends other stacks)


class ServingMode(str, Enum):
    """Serving mode for the project."""
    DJANGO_TEMPLATE = "django-template"
    ASTRO_STATIC = "astro-static"
    ASTRO_SSR = "astro-ssr"
    VITE_SPA = "vite-spa"
    TAURI_DESKTOP = "tauri-desktop"
    HYBRID = "hybrid"


class Environment(str, Enum):
    """Environment for asset resolution."""
    DEV = "dev"
    PREVIEW = "preview"
    PROD = "prod"
    TEST = "test"


@dataclass(slots=True)
class AssetEntry:
    """A single asset entry in the resolved manifest.

    Attributes:
        url: The asset URL (absolute, root-relative, or external)
        type: Asset type (css, js, font, preconnect, inline_css, inline_js, modulepreload)
        layer: Ordering layer (lower = earlier)
        media: Media query for CSS (e.g., "print", "screen")
        integrity: Subresource Integrity hash (SRI)
        crossorigin: Cross-origin attribute ("anonymous", "use-credentials", None)
        nonce: CSP nonce for inline scripts/styles
        defer: Add defer attribute to script
        async_attr: Add async attribute to script
        module: Load as ES module (type="module")
        nomodule: Fallback for non-module browsers
        preload: Emit as preload link (rel="preload")
        prefetch: Emit as prefetch link (rel="prefetch")
        weight: Secondary ordering weight within layer
        source: Origin identifier (stack name, "webpack", "vite", etc.)
        condition: Optional condition for inclusion (e.g., "dark", "rtl", "mobile")
        replace: If True, this entry replaces any existing entry with same URL at a later layer
        fetchpriority: Fetch priority hint ("high", "low", "auto")
    """
    url: str
    type: AssetType
    layer: AssetLayer = AssetLayer.COMPONENT
    media: str | None = None
    integrity: str | None = None
    crossorigin: str | None = None
    nonce: str | None = None
    defer: bool = False
    async_attr: bool = False
    module: bool = False
    nomodule: bool = False
    preload: bool = False
    prefetch: bool = False
    weight: int = 0
    source: str = ""
    condition: str | None = None
    replace: bool = False
    fetchpriority: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for JSON output."""
        return {k: v for k, v in asdict(self).items() if v is not None and v != "" and v is not False}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AssetEntry:
        """Deserialize from dictionary."""
        # Handle enum conversions
        if "type" in data and isinstance(data["type"], str):
            data["type"] = AssetType(data["type"])
        if "layer" in data and isinstance(data["layer"], (str, int)):
            if isinstance(data["layer"], str):
                data["layer"] = AssetLayer[data["layer"].upper()]
            else:
                data["layer"] = AssetLayer(data["layer"])
        return cls(**data)


@dataclass(slots=True)
class ResolvedAssets:
    """The fully resolved asset buckets for a page/render.

    This is the shape returned by the asset API and template tags.
    """
    top: dict[str, list[AssetEntry]] = field(default_factory=lambda: {
        "preconnect": [],
        "fonts": [],
        "css": [],
        "preload": [],
        "inline_css": [],
    })
    bottom: dict[str, list[AssetEntry]] = field(default_factory=lambda: {
        "js": [],
        "modulepreload": [],
        "inline_js": [],
    })

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the format expected by template tags and API."""
        result = {"top": {}, "bottom": {}}
        for bucket, entries in self.top.items():
            result["top"][bucket] = [e.to_dict() for e in entries]
        for bucket, entries in self.bottom.items():
            result["bottom"][bucket] = [e.to_dict() for e in entries]
        return result

    def to_legacy_format(self) -> dict[str, Any]:
        """Convert to legacy format (lists of URL strings) for backwards compatibility."""
        result = {"top": {}, "bottom": {}}
        for bucket, entries in self.top.items():
            result["top"][bucket] = [e.url for e in entries]
        for bucket, entries in self.bottom.items():
            result["bottom"][bucket] = [e.url for e in entries]
        return result


@dataclass(slots=True)
class AssetStack:
    """Definition of an asset stack.

    A stack is a named, ordered set of assets plus a kind that selects
    a pipeline adapter. Stacks can extend other stacks via `extends`.
    """
    name: str
    kind: StackKind = StackKind.STATIC
    # For kind="stack": list of stack names to extend (depth-first)
    extends: list[str] = field(default_factory=list)
    # For static/CDN/inline kinds: explicit asset entries
    assets: list[AssetEntry] = field(default_factory=list)
    # Pipeline-specific configuration
    pipeline: str | None = None  # "vite" | "cli" | "postcss" | "webpack" (for tailwind)
    entry: str | None = None     # Entry point (e.g., "styles/globals.css")
    content: list[str] = field(default_factory=list)  # Content globs for Tailwind
    preflight: bool = True       # Include Tailwind preflight
    layer: AssetLayer = AssetLayer.FRAMEWORK  # Default layer for this stack's assets
    stats_file: str | None = None  # For webpack: path to bundles.json
    manifest: str | None = None   # For vite/astro: path to manifest.json
    rtl: bool = False             # Include RTL variant
    variants: dict[str, list[AssetEntry]] = field(default_factory=dict)  # light/dark/brand/rtl
    conditions: dict[str, list[str]] = field(default_factory=dict)  # condition -> stack names
    optional: bool = False        # If True, missing manifest/stack warns but doesn't fail
    scope: Literal["global", "layout", "page", "component"] = "global"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary."""
        result = asdict(self)
        result["kind"] = self.kind.value
        result["layer"] = self.layer.value
        # Convert AssetEntry lists to dicts
        result["assets"] = [a.to_dict() for a in self.assets]
        result["variants"] = {
            k: [a.to_dict() for a in v] for k, v in self.variants.items()
        }
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AssetStack:
        """Deserialize from dictionary.

        Unknown keys are ignored so preset/pipeline-specific configuration can
        live beside a stack without breaking deserialization of the whole stack
        map. Non-``false`` defaults are filled in by the dataclass.
        """
        from dataclasses import fields as _fields

        data = dict(data)
        if "kind" in data and isinstance(data["kind"], str):
            data["kind"] = StackKind(data["kind"])
        if "layer" in data and isinstance(data["layer"], (str, int)):
            if isinstance(data["layer"], str):
                data["layer"] = AssetLayer[data["layer"].upper()]
            else:
                data["layer"] = AssetLayer(data["layer"])
        if "assets" in data:
            data["assets"] = [AssetEntry.from_dict(a) for a in data["assets"]]
        if "variants" in data:
            data["variants"] = {
                k: [AssetEntry.from_dict(a) for a in v]
                for k, v in data["variants"].items()
            }
        known = {f.name for f in _fields(cls)}
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered)


@dataclass(slots=True)
class AssetManifestV2:
    """Unified Asset Manifest v2 - the canonical output format.

    This manifest is written by collectstatic/sync_assets and consumed by
    both Django template tags and the Astro frontend via assets_api().
    """
    version: int = 2
    generated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    env: Environment = Environment.PROD
    preset: str | None = None
    stacks: dict[str, dict[str, Any]] = field(default_factory=dict)  # stack definitions
    resolved: ResolvedAssets = field(default_factory=ResolvedAssets)
    sources: dict[str, str] = field(default_factory=dict)  # source name -> path
    serving_mode: ServingMode = ServingMode.DJANGO_TEMPLATE
    approach: str = "render"  # "render" | "data-api" | "hybrid"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for JSON output."""
        result = asdict(self)
        result["env"] = self.env.value
        result["serving_mode"] = self.serving_mode.value
        result["stacks"] = {k: v for k, v in self.stacks.items()}
        result["resolved"] = self.resolved.to_dict()
        return result

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(self.to_dict(), default=str)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AssetManifestV2:
        """Deserialize from dictionary."""
        if "env" in data and isinstance(data["env"], str):
            data["env"] = Environment(data["env"])
        if "serving_mode" in data and isinstance(data["serving_mode"], str):
            data["serving_mode"] = ServingMode(data["serving_mode"])
        if "resolved" in data and isinstance(data["resolved"], dict):
            # Convert legacy format to ResolvedAssets
            resolved = ResolvedAssets()
            for section in ("top", "bottom"):
                for bucket, entries in data["resolved"].get(section, {}).items():
                    if isinstance(entries, list):
                        if entries and isinstance(entries[0], dict):
                            # Already AssetEntry dicts
                            getattr(resolved, section)[bucket] = [
                                AssetEntry.from_dict(e) for e in entries
                            ]
                        else:
                            # Legacy URL strings
                            for url in entries:
                                entry = AssetEntry(url=url, type=AssetType.CSS if section == "top" else AssetType.JS)
                                getattr(resolved, section)[bucket].append(entry)
            data["resolved"] = resolved
        if "stacks" in data:
            data["stacks"] = {
                k: v if isinstance(v, dict) else v
                for k, v in data["stacks"].items()
            }
        return cls(**data)

    @classmethod
    def load(cls, path: Path | str) -> AssetManifestV2 | None:
        """Load manifest from file."""
        path_obj = Path(path)
        if not path_obj.exists():
            return None
        try:
            data = json.loads(path_obj.read_text(encoding="utf-8"))
            if data.get("version") == 2:
                return cls.from_dict(data)
            # Legacy v1 manifest - convert
            return cls.from_legacy_v1(data)
        except (json.JSONDecodeError, OSError):
            return None

    @classmethod
    def from_legacy_v1(cls, data: dict[str, Any]) -> AssetManifestV2:
        """Convert legacy v1 manifest to v2."""
        manifest = cls(version=1, env=Environment.PROD)
        # Convert top/bottom URL lists to ResolvedAssets
        for section in ("top", "bottom"):
            for bucket, urls in data.get(section, {}).items():
                if isinstance(urls, list):
                    for url in urls:
                        entry = AssetEntry(
                            url=url,
                            type=AssetType.CSS if section == "top" and bucket in ("css", "fonts", "preconnect", "inline_css") else AssetType.JS,
                            source="legacy"
                        )
                        getattr(manifest.resolved, section)[bucket].append(entry)
        # Copy other fields
        for key in ("components", "webpack", "fusion_render_first"):
            if key in data:
                manifest.stacks[key] = data[key]
        return manifest


# Default layer weights (can be overridden via FUSION_ASSET_LAYERS)
DEFAULT_LAYER_WEIGHTS: dict[AssetLayer, int] = {
    AssetLayer.RESET: 0,
    AssetLayer.TOKENS: 10,
    AssetLayer.FRAMEWORK: 20,
    AssetLayer.THEME: 30,
    AssetLayer.LAYOUT: 40,
    AssetLayer.PAGE: 50,
    AssetLayer.COMPONENT: 60,
    AssetLayer.OVERRIDE: 70,
    AssetLayer.VENDOR: 80,
    AssetLayer.FONT_LAYER: 90,
}


def get_layer_weights() -> dict[AssetLayer, int]:
    """Get layer weights from Django settings or defaults."""
    weights = DEFAULT_LAYER_WEIGHTS.copy()
    try:
        from django.conf import settings
        custom = getattr(settings, "FUSION_ASSET_LAYERS", None)
        if custom and isinstance(custom, dict):
            for k, v in custom.items():
                if isinstance(k, str):
                    layer = AssetLayer[k.upper()] if k.upper() in AssetLayer.__members__ else None
                else:
                    layer = AssetLayer(k)
                if layer:
                    weights[layer] = int(v)
    except Exception:
        pass
    return weights