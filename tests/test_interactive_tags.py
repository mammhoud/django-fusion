"""Tests for HTMX/Alpine/interactive template tags (REC-03 §8)."""

from __future__ import annotations

import html

import pytest
from django.template import Context, Engine
from django.test import override_settings

from django_fusion.config.interactive import reset_interactive_settings


@pytest.fixture(autouse=True)
def clean_settings():
    reset_interactive_settings()
    yield
    reset_interactive_settings()


def _render(source: str, context: dict | None = None) -> str:
    engine = Engine(libraries={"components": "django_fusion.comp.tags.components"})
    return engine.from_string("{% load components %}" + source).render(
        Context(context or {})
    )


class TestHtmxTags:
    def test_attribute_tags(self):
        assert _render('{% hx_target "#main" %}') == 'hx-target="#main"'
        assert _render('{% hx_swap "outerHTML" %}') == 'hx-swap="outerHTML"'
        assert _render('{% hx_trigger "click changed delay:300ms" %}') == 'hx-trigger="click changed delay:300ms"'
        assert _render('{% hx_include "#form" %}') == 'hx-include="#form"'
        assert _render('{% hx_indicator "#spin" %}') == 'hx-indicator="#spin"'
        assert _render('{% hx_disabled "this" %}') == 'hx-disabled-elt="this"'
        assert _render('{% hx_confirm "Sure?" %}') == 'hx-confirm="Sure?"'
        assert _render('{% hx_prompt "Name?" %}') == 'hx-prompt="Name?"'
        assert _render('{% hx_on "click" "go()" %}') == 'hx-on:click="go()"'

    def test_method_tags_and_escaping(self):
        out = _render('{% hx_get "/items/?a=1&b=2" target="#list" swap="innerHTML" %}')
        assert 'hx-get="/items/?a=1&amp;b=2"' in out
        assert 'hx-target="#list"' in out
        assert _render('{% hx_post "/save/" %}') == 'hx-post="/save/"'
        assert _render('{% hx_put "/save/" %}') == 'hx-put="/save/"'
        assert _render('{% hx_delete "/item/1/" %}') == 'hx-delete="/item/1/"'

    def test_vals_json(self):
        out = _render('{% hx_vals payload %}', {"payload": {"q": "x"}})
        assert out == 'hx-vals="{&quot;q&quot;:&quot;x&quot;}"'
        assert html.unescape(out) == 'hx-vals="{"q":"x"}"'

    def test_action_composes_bundle_and_meta(self):
        out = _render(
            '{% action "post" "/cart/add/" target="#cart" swap="outerHTML" '
            'indicator="#spin" confirm="Add?" csrf=False attrs=extra args=call action="add" sse_target="#cart" %}',
            {"extra": {"class": "btn"}, "call": {"id": 7}},
        )
        assert 'hx-post="/cart/add/"' in out
        assert 'hx-target="#cart"' in out
        assert 'hx-swap="outerHTML"' in out
        assert 'hx-indicator="#spin"' in out
        assert 'hx-confirm="Add?"' in out
        assert 'data-fusion-action="add"' in out
        assert 'data-fusion-sse-target="#cart"' in out
        raw = html.unescape(out)
        assert 'data-fusion-attrs="{"class":"btn"}"' in raw
        assert 'data-fusion-args="{"id":7}"' in raw

    def test_action_rejects_bad_method_and_selector(self):
        with pytest.raises(Exception):
            _render('{% action "trace" "/x/" %}')
        with pytest.raises(Exception):
            _render('{% hx_target "<script>" %}')

    def test_csrf_tag_and_action_csrf(self):
        ctx = {"csrf_token": "tok123"}
        out = _render("{% htmx_csrf %}", ctx)
        assert 'name="csrfmiddlewaretoken"' in out
        assert 'value="tok123"' in out
        assert "hx-headers" in out
        action_out = _render('{% action "post" "/save/" %}', ctx)
        assert "X-CSRFToken" in action_out
        assert "tok123" in action_out


class TestInteractiveTags:
    def test_htmx_assets_emits_script_and_dedupes(self):
        with override_settings(
            FUSION_INTERACTIVE={
                "htmx": {"enabled": True, "version": "2.0.9", "extensions": ["sse"]},
                "alpine": {"enabled": False},
            }
        ):
            out = _render("{% htmx_assets %}{% htmx_assets %}")
        assert out.count("htmx.min.js") == 1
        assert "2.0.9" in out
        assert "ext/sse.js" in out
        assert out.count("window.__FUSION_INTERACTIVE__") == 1

    def test_interactive_assets_emits_both_and_dedupes(self):
        with override_settings(
            FUSION_INTERACTIVE_PRESET="fusion-hypermedia",
            FUSION_INTERACTIVE={
                "alpine": {"enabled": True, "version": "3", "source": "cdn"},
                "bridge": {"enabled": True},
            },
        ):
            out = _render("{% interactive_assets %}{% interactive_assets %}")
        assert out.count("htmx.min.js") == 1
        assert out.count("alpinejs@3") == 1
        assert out.count("window.__FUSION_INTERACTIVE__") == 1

    def test_interactive_config_has_nonce(self):
        with override_settings(FUSION_INTERACTIVE={"assets": {"nonce": "n1"}}):
            out = _render("{% interactive_config %}")
        assert '<script nonce="n1">' in out
        assert "window.__FUSION_INTERACTIVE__" in out

    def test_interactive_block_renders_defaults(self):
        out = _render(
            '{% interactive target="#main" swap="outerHTML" prefix="cart" %}'
            "<span>body</span>{% endinteractive %}"
        )
        assert 'data-fusion-interactive' in out
        assert 'data-fusion-target="#main"' in out
        assert 'data-fusion-swap="outerHTML"' in out
        assert "body" in out

    def test_filters(self):
        out = _render('{{ payload|json_attr }}', {"payload": {"a": 1}})
        assert out == "{&quot;a&quot;:1}"
        out_url = _render('{{ url|htmx_url }}', {"url": "/a/?x=1&y=2"})
        assert out_url == "/a/?x=1&amp;y=2"

    def test_tags_are_loaded_from_library(self):
        engine = Engine(libraries={"components": "django_fusion.comp.tags.components"})
        lib = engine.template_libraries["components"]
        for name in (
            "htmx_assets", "htmx_config", "htmx_csrf", "hx_get", "hx_post",
            "action", "interactive_assets", "interactive_config", "interactive",
            "json_attr", "htmx_url",
        ):
            assert name in lib.tags or name in lib.filters, name
