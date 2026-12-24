"""Page resolvers bridging existing layout, asset and navigation contracts."""

from __future__ import annotations

from django_fusion.page.resolvers.assets import (
    AssetResolution,
    resolve_page_assets,
)
from django_fusion.page.resolvers.data import (
    DataResolution,
    DataResolver,
    DataSourceError,
    DataSourceRegistration,
)
from django_fusion.page.resolvers.layout import LayoutResolution, resolve_layout
from django_fusion.page.resolvers.navigation import (
    NavigationResolution,
    resolve_navigation,
)

__all__ = [
    "AssetResolution",
    "DataResolution",
    "DataResolver",
    "DataSourceError",
    "DataSourceRegistration",
    "LayoutResolution",
    "NavigationResolution",
    "resolve_layout",
    "resolve_navigation",
    "resolve_page_assets",
]
