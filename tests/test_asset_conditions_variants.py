"""Tests for asset stack conditions and variant resolution."""

from __future__ import annotations

from django.test import override_settings

from django_fusion.config.asset_pipeline import (
    PipelineContext,
    StackResolver,
    get_pipeline_registry,
)
from django_fusion.config.asset_stacks import (
    AssetEntry,
    AssetStack,
    AssetType,
)

# ── Helpers ────────────────────────────────────────────────────────────


def _entry(url: str, asset_type: AssetType = AssetType.CSS, **extra) -> AssetEntry:
    return AssetEntry(url=url, type=asset_type, **extra)


def _stack(**kwargs) -> AssetStack:
    return AssetStack(name=kwargs.pop("name", "test"), **kwargs)


# ── Condition checks ───────────────────────────────────────────────────


def test_stack_without_conditions_always_matches():
    resolver = StackResolver(get_pipeline_registry())
    assert resolver._check_conditions(_stack(), PipelineContext()) is True


def test_page_condition_matches_any_listed_value():
    stack = _stack(conditions={"page": ["pages/home.html", "pages/dashboard.html"]})
    resolver = StackResolver(get_pipeline_registry())
    assert resolver._check_conditions(stack, PipelineContext(page="pages/home.html")) is True
    assert resolver._check_conditions(stack, PipelineContext(page="pages/other.html")) is False
    assert resolver._check_conditions(stack, PipelineContext(page=None)) is False


def test_all_condition_types_match_and_missing_context_fails():
    stack = _stack(
        conditions={
            "language": ["en", "fr"],
            "direction": ["ltr"],
            "tenant": ["acme"],
            "template_path": ["base.html"],
            "serving_mode": ["django-template"],
            "theme": ["forest"],
            "brand": ["acme"],
        }
    )
    resolver = StackResolver(get_pipeline_registry())
    matching = PipelineContext(
        language="en",
        direction="ltr",
        tenant="acme",
        template_path="base.html",
        serving_mode="django-template",
        theme="forest",
        brand="acme",
    )
    assert resolver._check_conditions(stack, matching) is True
    # AND logic: one mismatched condition fails the whole stack.
    assert resolver._check_conditions(stack, PipelineContext(
        language="de",
        direction="ltr",
        tenant="acme",
        template_path="base.html",
        serving_mode="django-template",
        theme="forest",
        brand="acme",
    )) is False
    # Missing context for a required condition fails closed.
    assert resolver._check_conditions(stack, PipelineContext(language="en")) is False


def test_scalar_condition_value_is_supported():
    stack = _stack(conditions={"direction": "rtl"})
    resolver = StackResolver(get_pipeline_registry())
    assert resolver._check_conditions(stack, PipelineContext(direction="rtl")) is True
    assert resolver._check_conditions(stack, PipelineContext(direction="ltr")) is False


# ── Variants ───────────────────────────────────────────────────────────


def test_variant_priority_and_selection():
    stack = _stack(
        variants={
            "dark": [_entry("/static/css/dark.css")],
            "rtl": [_entry("/static/css/rtl.css")],
            "brand": [_entry("/static/css/brand.css")],
            "tenant": [_entry("/static/css/tenant.css")],
            "light": [_entry("/static/css/light.css")],
        }
    )
    resolver = StackResolver(get_pipeline_registry())

    # Explicit variant wins over everything else.
    ctx = PipelineContext(
        variant="brand",
        dark_mode=False,
        direction="rtl",
        tenant="acme",
        brand="other",
    )
    assert resolver._get_variant_entries(stack, ctx) == [_entry("/static/css/brand.css")]

    # Dark mode maps to "dark"; False maps to "light".
    assert resolver._get_variant_entries(stack, PipelineContext(dark_mode=True)) == [_entry("/static/css/dark.css")]
    assert resolver._get_variant_entries(stack, PipelineContext(dark_mode=False)) == [_entry("/static/css/light.css")]

    # RTL direction.
    assert resolver._get_variant_entries(stack, PipelineContext(direction="rtl")) == [_entry("/static/css/rtl.css")]
    # Theme/brand/tenant lookup.
    assert resolver._get_variant_entries(stack, PipelineContext(brand="brand")) == [_entry("/static/css/brand.css")]
    assert resolver._get_variant_entries(stack, PipelineContext(tenant="acme")) == [_entry("/static/css/tenant.css")]
    # No context => no variant match.
    assert resolver._get_variant_entries(stack, PipelineContext()) is None
    # Stack without variants returns None.
    assert resolver._get_variant_entries(_stack(), PipelineContext(variant="dark")) is None


def test_resolver_applies_conditions_and_variants():
    stacks = {
        "base": {
            "kind": "static",
            "layer": "reset",
            "assets": [{"url": "/static/css/base.css", "type": "css", "layer": "reset"}],
        },
        "rtl": {
            "kind": "static",
            "layer": "theme",
            "conditions": {"direction": ["rtl"], "language": ["ar"]},
            "assets": [{"url": "/static/css/rtl-only.css", "type": "css", "layer": "theme"}],
        },
        "themed": {
            "kind": "static",
            "layer": "theme",
            "assets": [{"url": "/static/css/base-theme.css", "type": "css", "layer": "theme"}],
            "variants": {
                "dark": [{"url": "/static/css/dark-theme.css", "type": "css", "layer": "theme"}],
            },
        },
    }
    with override_settings(FUSION_ASSET_STACKS=stacks):
        resolver = StackResolver(get_pipeline_registry())

        ltr = resolver.resolve(
            stacks=[],
            context=PipelineContext(direction="ltr", language="en"),
            default_stacks=["base", "rtl", "themed"],
        )
        assert [e.url for e in ltr.entries] == ["/static/css/base.css", "/static/css/base-theme.css"]

        rtl = resolver.resolve(
            stacks=[],
            context=PipelineContext(direction="rtl", language="ar", dark_mode=True),
            default_stacks=["base", "rtl", "themed"],
        )
        assert [e.url for e in rtl.entries] == [
            "/static/css/base.css",
            "/static/css/rtl-only.css",
            "/static/css/dark-theme.css",
        ]


# ── Serialization details ──────────────────────────────────────────────


def test_asset_stack_from_dict_ignores_unknown_keys_and_parses_preload():
    stack = AssetStack.from_dict({
        "name": "desktop",
        "kind": "static",
        "layer": "override",
        "server_entry": "dist/server/entry.mjs",
        "assets": [{"url": "/manifest.webmanifest", "type": "preload", "layer": "override"}],
    })
    assert stack.name == "desktop"
    assert stack.assets[0].type == AssetType.PRELOAD
    assert stack.to_dict()["assets"][0]["type"] == "preload"
