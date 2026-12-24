"""Package-level configuration — constants, conf helpers, and logging setup.

Modules
-------
config.conf                  App settings with defaults (config.params dataclasses).
config.conf_utils            Utility functions for reading conf values safely.
config.constants             Package-wide constants (cache key prefixes, timeouts).
config.logging               Structured logging configuration helpers.
config.loader       Enhanced Dynaconf integration for Django.
config.project      Layered project config (YAML + dotenv + env) with
                    base-URL priority resolution (front/back roads).
config.project      staticfiles_plan() static-files read/output/deploy reference.
config.assets          Unified component/webpack/static asset pipeline options.
config.asset_stacks    Asset stack data structures (AssetEntry, ResolvedAssets, AssetManifestV2).
config.asset_pipeline  Pluggable asset pipeline protocol, registry, and resolver.
config.asset_pipelines Built-in pipeline adapters (webpack, vite, astro, tailwind, etc.).
config.manifest        Component and merged webpack asset manifests.
config.presets         Workspace presets for asset stacks (fusion-default, webpack-tailwind4, etc.).

Dynaconf Features
-----------------
Enhanced multi-environment configuration with:
  - YAML-based settings with environment overrides
  - Environment variable interpolation
  - Type validation with Pydantic
  - Secure secret management via .env
  - Model and template registries

Usage::

    from django_fusion.config.params import Params
    from django_fusion.config.constants import CACHE_KEY_PREFIX
    from django_fusion.config.loader import load_dynaconf_settings
    
    # Load Dynaconf configuration
    settings = load_dynaconf_settings(config_dir="configs/")
    settings.load()
    
    # Access settings
    DEBUG = settings.DJANGO.debug
    MODELS = settings.MODELS.registry
"""

# Workspace presets for asset stacks (pure data, no Django import)
from .presets import (  # noqa: E402
    PRESET_CATALOG,
    apply_preset,
    get_preset,
    list_presets,
)

# Alpine runtime settings (opt-in; see config.alpine)
from .alpine import (  # noqa: E402
    AlpineSettings,
    get_alpine_settings,
    reset_alpine_settings,
)

# Unified HTMX + Alpine interactive settings (see config.interactive)
from .interactive import (  # noqa: E402
    InteractiveSettings,
    get_interactive_settings,
    reset_interactive_settings,
)

__all__ = [
    "PRESET_CATALOG",
    "AlpineSettings",
    "InteractiveSettings",
    "apply_preset",
    "get_alpine_settings",
    "get_interactive_settings",
    "get_preset",
    "reset_alpine_settings",
    "list_presets",
    "reset_interactive_settings",
]
