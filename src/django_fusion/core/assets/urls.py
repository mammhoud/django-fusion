"""URL patterns for the canonical django-fusion asset manifest API."""

from django.urls import path

from .views import (
    AssetsBottomView,
    AssetsManifestView,
    AssetsTopView,
    ComponentAssetDetailView,
    ComponentAssetsView,
    PageAssetsView,
    AssetStacksView,
    AssetStackDetailView,
    AssetManifestV2View,
    AssetPresetsView,
    AssetStackResolveView,
)

app_name = "fusion-assets"

urlpatterns = [
    # Legacy v1 endpoints
    path("top/", AssetsTopView.as_view(), name="assets-top"),
    path("bottom/", AssetsBottomView.as_view(), name="assets-bottom"),
    path("manifest/", AssetsManifestView.as_view(), name="assets-manifest"),
    # Phase 3 — per-component asset endpoints
    path("components/", ComponentAssetsView.as_view(), name="component-assets"),
    path(
        "components/<path:component_name>/",
        ComponentAssetDetailView.as_view(),
        name="component-asset-detail",
    ),
    path(
        "page/<path:page_path>/",
        PageAssetsView.as_view(),
        name="page-assets",
    ),
    # v2 Stack-based endpoints (REC-01)
    path("stacks/", AssetStacksView.as_view(), name="asset-stacks"),
    path("stacks/<str:stack_name>/", AssetStackDetailView.as_view(), name="asset-stack-detail"),
    path("manifest/v2/", AssetManifestV2View.as_view(), name="asset-manifest-v2"),
    path("presets/", AssetPresetsView.as_view(), name="asset-presets"),
    path("resolve/", AssetStackResolveView.as_view(), name="asset-stack-resolve"),
]
