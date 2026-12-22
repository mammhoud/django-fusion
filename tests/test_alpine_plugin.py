"""Tests for the opt-in Alpine.js plugin package, tags, and asset resolver."""

from __future__ import annotations

import html
import warnings

import pytest
from django.template import Context, Engine
from django.test import override_settings

from django_fusion.plugins import plugins
from django_fusion.plugins.alpine import (
    alpine_attrs,
    get_alpine_settings,
    normalize_alpine_attr_name,
    reset_alpine_settings,
    resolve_alpine_assets,
    x_cloak,
    x_data,
    x_on,
    x_show,
)


def _render(source: str, context: dict | None = None) -> str:
    engine = Engine(
        libraries={"components": "django_fusion.comp.tags.components"},
    )
    template = engine.from_string("{% load components %}" + source)
    return template.render(Context(context or {}))


class TestAlpineCatalog:
    def test_recommend_alpine_returns_plugin(self):
        specs = plugins.recommend("alpine")
        assert any(spec.name == "django_fusion.plugins.alpine" for spec in specs)

    def test_plugin_is_available(self):
        assert plugins.is_available("django_fusion.plugins.alpine")


class TestAlpineAttributeHelpers:
    def test_x_data_json_encodes_and_escapes_quotes(self):
        rendered = str(x_data(open=False, title='a "quote"'))
        assert rendered.startswith('x-data="')
        payload = html.unescape(rendered[len('x-data="'):-1])
        assert payload == '{"open": false, "title": "a \\"quote\\""}'

    def test_x_on_preserves_colon(self):
        assert "x-on:click=" in str(x_on("click", "open = !open"))

    def test_x_show_and_cloak(self):
        assert str(x_show("open")) == 'x-show="open"'
        assert str(x_cloak()) == "x-cloak"

    def test_attribute_name_grammar(self):
        assert normalize_alpine_attr_name("x_data") == "x-data"
        assert normalize_alpine_attr_name("x_on__click") == "x-on:click"
        assert normalize_alpine_attr_name("x_on__click___outside") == "x-on:click.outside"
        assert normalize_alpine_attr_name("at_click") == "@click"
        assert normalize_alpine_attr_name("@click") == "@click"
        assert normalize_alpine_attr_name(":class") == ":class"
        assert normalize_alpine_attr_name("x-on:click") == "x-on:click"

    def test_alpine_attrs_merges_builders(self):
        rendered = str(alpine_attrs(x_on__click="open = true", x_show="open", x_cloak=True, hidden=False))
        assert "x-on:click=" in rendered
        assert "x-show=" in rendered
        assert "x-cloak" in rendered
        assert "hidden" not in rendered

    def test_invalid_attribute_name_raises(self):
        with pytest.raises(ValueError):
            normalize_alpine_attr_name("bad name")


class TestAlpineAssetResolution:
    def test_disabled_emits_nothing(self):
        with override_settings(ALPINE_ENABLED=False):
            assert resolve_alpine_assets() == {}
            assert _render("{% fusion_alpine_assets %}") == ""

    def test_cdn_mode_emits_deferred_script(self):
        with override_settings(
            ALPINE_ENABLED=True,
            ALPINE_SOURCE="cdn",
            ALPINE_VERSION="3.14.1",
        ):
            asset = resolve_alpine_assets()
            assert asset["source"] == "cdn"
            assert "alpinejs@3.14.1/dist/cdn.min.js" in asset["url"]
            out = _render("{% fusion_alpine_assets %}")
            assert "<script" in out and " defer" in out

    def test_csp_build_selects_csp_cdn(self):
        with override_settings(ALPINE_ENABLED=True, ALPINE_SOURCE="cdn", ALPINE_CSP=True):
            asset = resolve_alpine_assets()
            assert "@alpinejs/csp@3" in asset["url"]

    def test_integrity_and_crossorigin_emitted_only_when_set(self):
        with override_settings(
            ALPINE_ENABLED=True,
            ALPINE_SOURCE="cdn",
            ALPINE_INTEGRITY="sha384-abc",
            ALPINE_CROSSORIGIN="anonymous",
        ):
            out = _render("{% fusion_alpine_assets %}")
            assert 'integrity="sha384-abc"' in out
            assert 'crossorigin="anonymous"' in out
        with override_settings(
            ALPINE_ENABLED=True,
            ALPINE_SOURCE="cdn",
            ALPINE_INTEGRITY="",
            ALPINE_CROSSORIGIN="",
        ):
            out = _render("{% fusion_alpine_assets %}")
            assert "integrity=" not in out
            assert "crossorigin=" not in out

    def test_bundle_mode_resolves_manifest_chunk(self):
        with override_settings(
            ALPINE_ENABLED=True,
            ALPINE_SOURCE="bundle",
            ALPINE_BUNDLE_ENTRY="alpine",
            FUSION_PIPELINE={"enabled": False, "webpack": {"enabled": False}, "components": {"enabled": False}},
            FUSION_ASSETS={"top": {}, "bottom": {"js": ["/static/bundles/js/alpine.abc123.js"]}},
        ):
            asset = resolve_alpine_assets()
            assert asset["source"] == "bundle"
            assert asset["url"] == "/static/bundles/js/alpine.abc123.js"
            out = _render("{% fusion_alpine_assets %}")
            assert "/static/bundles/js/alpine.abc123.js" in out

    def test_bundle_mode_missing_chunk_warns_and_emits_nothing(self):
        with override_settings(
            ALPINE_ENABLED=True,
            ALPINE_SOURCE="bundle",
            ALPINE_BUNDLE_ENTRY="alpine",
            FUSION_PIPELINE={"enabled": False, "webpack": {"enabled": False}, "components": {"enabled": False}},
            FUSION_ASSETS={"top": {}, "bottom": {"js": ["/static/bundles/js/app.abc.js"]}},
        ):
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                out = _render("{% fusion_alpine_assets %}")
            assert out == ""
            assert any(issubclass(w.category, UserWarning) for w in caught)

    def test_url_override_wins_over_settings(self):
        with override_settings(ALPINE_ENABLED=False):
            asset = resolve_alpine_assets(url="https://example.test/alpine.js")
            assert asset["url"] == "https://example.test/alpine.js"
            out = _render('{% fusion_alpine_assets url="https://example.test/alpine.js" %}')
            assert "https://example.test/alpine.js" in out

    def test_source_none_emits_nothing(self):
        with override_settings(ALPINE_ENABLED=True, ALPINE_SOURCE="none"):
            assert _render("{% fusion_alpine_assets %}") == ""

    def test_asset_emission_is_idempotent(self):
        with override_settings(ALPINE_ENABLED=True, ALPINE_SOURCE="cdn"):
            out = _render("{% fusion_alpine_assets %}{% fusion_alpine_assets %}")
            assert out.count("<script") == 1


class TestAlpineTemplateTagsAndConfig:
    def test_fusion_alpine_config_emits_when_enabled(self):
        with override_settings(
            ALPINE_ENABLED=True,
            ALPINE_PLUGINS=["persist"],
            ALPINE_STORES={"cart": {"count": 2}},
        ):
            out = _render("{% fusion_alpine_config %}{% fusion_alpine_config %}")
            assert out.count("window.__FUSION_ALPINE__") == 1
            assert "persist" in out and "cart" in out

    def test_x_on_tag_with_attrs_and_args_meta(self):
        out = _render(
            '{% x_on "click" "open = true" attrs=attrs args=args %}',
            {"attrs": {"aria-label": "Toggle"}, "args": {"id": 7}},
        )
        assert "x-on:click=" in out
        assert "data-fusion-attrs=" in out
        assert "data-fusion-args=" in out
        decoded = html.unescape(out)
        assert '"aria-label": "Toggle"' in decoded
        assert '"id": 7' in decoded

    def test_x_data_tag_accepts_mapping_and_kwargs(self):
        out = _render("{% x_data state theme=\"dark\" %}", {"state": {"open": True}})
        decoded = html.unescape(out)
        assert '"open": true' in decoded
        assert '"theme": "dark"' in decoded

    def test_x_cloak_and_show_tags(self):
        out = _render('{% x_cloak %}{% x_show "open" %}')
        assert "x-cloak" in out
        assert 'x-show="open"' in out


class TestAlpineSettingsReset:
    def test_reset_reflects_changed_settings(self):
        settings = get_alpine_settings()
        with override_settings(ALPINE_ENABLED=True, ALPINE_SOURCE="bundle"):
            settings.reset()
            assert settings.enabled is True
            assert settings.source == "bundle"
        reset_alpine_settings()
        assert get_alpine_settings().enabled is False


class TestSseAlpineStoreExtension:
    def test_send_alpine_store_event(self):
        from django_fusion.plugins.htmx import SSEMixin

        response = SSEMixin().send_alpine_store_event("#cart", "cart", {"count": 3})
        content = b"".join(response.streaming_content).decode()
        assert "event: alpine-store" in content
        assert '"store": "cart"' in content
        assert '"count": 3' in content
