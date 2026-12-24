"""Tests for the 12 workspace asset preset definitions."""

from __future__ import annotations

import pytest
from django.test import override_settings

from django_fusion.config import PRESET_CATALOG, apply_preset, get_preset, list_presets
from django_fusion.config.asset_pipeline import (
    PipelineContext,
    StackResolver,
    get_pipeline_registry,
)

EXPECTED_PRESETS = {
    "fusion-default",
    "webpack-bootstrap",
    "webpack-tailwind4",
    "webpack-vue-tailwind4",
    "astro-alpine-tailwind4",
    "astro-react-tailwind4",
    "astro-ssr-tailwind4",
    "vite-react-pwa",
    "vite-tailwind4",
    "gulp-bootstrap",
    "tauri-desktop",
    "django-fusion-components",
}


def test_catalog_contains_all_documented_presets():
    assert set(PRESET_CATALOG) == EXPECTED_PRESETS
    assert len(PRESET_CATALOG) == 12
    assert list_presets() == sorted(EXPECTED_PRESETS)


def test_get_preset_returns_defensive_copy_and_none_for_unknown():
    preset = get_preset("fusion-default")
    assert preset is not None
    preset["stacks"]["base"]["assets"].append({"url": "/x.css"})
    # Mutating the copy must not leak into the catalog.
    assert PRESET_CATALOG["fusion-default"]["stacks"]["base"]["assets"] == []
    assert get_preset("does-not-exist") is None


def test_apply_preset_merges_and_project_settings_win():
    settings_dict = {
        "default_stacks": ["custom"],
        "stacks": {"base": {"kind": "static", "assets": [{"url": "/static/custom.css", "type": "css"}]}},
    }
    merged = apply_preset(settings_dict, "webpack-bootstrap")
    # Project-provided values take precedence.
    assert merged["default_stacks"] == ["custom"]
    assert merged["stacks"]["base"]["assets"] == [{"url": "/static/custom.css", "type": "css"}]
    # Missing preset keys are filled in.
    assert "bootstrap" in merged["stacks"]
    assert "webpack" in merged["stacks"]
    assert merged["serving_mode"] == "django-template"
    # The returned mapping is the same object (documented in-place behavior).
    assert merged is settings_dict


def test_apply_preset_raises_for_unknown_name():
    with pytest.raises(ValueError, match="Unknown preset"):
        apply_preset({}, "not-a-preset")


@pytest.mark.parametrize("name", sorted(EXPECTED_PRESETS))
def test_every_preset_stack_references_exist_and_resolve(name):
    preset = get_preset(name)
    assert preset is not None

    stacks = preset["stacks"]
    referenced = set(preset["default_stacks"])
    for mapping_name in ("layout_stacks", "page_stacks"):
        for stack_names in preset[mapping_name].values():
            referenced.update(stack_names)
    assert referenced - set(stacks) == set(), f"{name} references unknown stacks"

    with override_settings(
        FUSION_ASSET_STACKS=stacks,
        FUSION_DEFAULT_STACKS=preset["default_stacks"],
        FUSION_LAYOUT_STACKS=preset["layout_stacks"],
        FUSION_PAGE_STACKS=preset["page_stacks"],
    ):
        resolver = StackResolver(get_pipeline_registry())
        context = PipelineContext(serving_mode=preset["serving_mode"], env="prod")
        result = resolver.resolve(
            stacks=[],
            context=context,
            default_stacks=preset["default_stacks"],
        )

    assert result.errors == []
    assert not any("Unknown stack" in w for w in result.warnings)


def test_static_preset_assets_resolve_in_layer_order():
    preset = get_preset("webpack-bootstrap")
    assert preset is not None
    with override_settings(
        FUSION_ASSET_STACKS=preset["stacks"],
        FUSION_DEFAULT_STACKS=preset["default_stacks"],
    ):
        resolver = StackResolver(get_pipeline_registry())
        context = PipelineContext(serving_mode="django-template", env="prod")
        result = resolver.resolve(
            stacks=[],
            context=context,
            default_stacks=preset["default_stacks"],
        )

        urls = [entry.url for entry in result.entries]
        assert urls == ["https://fonts.googleapis.com", "https://fonts.gstatic.com"]

        # Admin layout adds the override-layer stack.
        layout_result = resolver.resolve(
            stacks=[],
            context=context,
            layout_stacks=preset["layout_stacks"]["admin"],
        )
        assert "/static/css/admin.css" in [entry.url for entry in layout_result.entries]


def test_vite_react_pwa_preset_resolves_preload_assets():
    preset = get_preset("vite-react-pwa")
    assert preset is not None
    with override_settings(
        FUSION_ASSET_STACKS=preset["stacks"],
        FUSION_DEFAULT_STACKS=preset["default_stacks"],
    ):
        resolver = StackResolver(get_pipeline_registry())
        context = PipelineContext(serving_mode="vite-spa", env="prod")
        result = resolver.resolve(stacks=[], context=context, default_stacks=["pwa"])

    urls = [entry.url for entry in result.entries]
    assert "/manifest.webmanifest" in urls
    assert "/icons/icon-192.png" in urls
    resolved = resolver.to_resolved_assets(result.entries)
    assert [e.url for e in resolved.top["preload"]] == urls


def test_tauri_desktop_preset_condition_filters_desktop_stack():
    preset = get_preset("tauri-desktop")
    assert preset is not None
    with override_settings(
        FUSION_ASSET_STACKS=preset["stacks"],
        FUSION_DEFAULT_STACKS=preset["default_stacks"],
    ):
        resolver = StackResolver(get_pipeline_registry())
        desktop_ctx = PipelineContext(serving_mode="tauri-desktop", env="prod")
        desktop_result = resolver.resolve(stacks=[], context=desktop_ctx, default_stacks=["desktop"])
        web_ctx = PipelineContext(serving_mode="django-template", env="prod")
        web_result = resolver.resolve(stacks=[], context=web_ctx, default_stacks=["desktop"])

    assert [e.url for e in desktop_result.entries] == ["tauri://localhost/__FUSION_DESKTOP__"]
    assert web_result.entries == []
