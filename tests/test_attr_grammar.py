"""Tests for the canonical attribute/argument grammar (REC-03 §3)."""

from __future__ import annotations

import html

import pytest
from django.template import Context, Engine, TemplateSyntaxError
from django.utils.safestring import mark_safe

from django_fusion.config.params import (
    AttrMode,
    Param,
    Value,
    normalize_attr_name,
    resolve_param,
)


def _render(source: str, context: dict | None = None) -> str:
    engine = Engine(libraries={"components": "django_fusion.comp.tags.components"})
    return engine.from_string("{% load components %}" + source).render(
        Context(context or {})
    )


class TestNameGrammar:
    def test_single_underscore_to_dash(self):
        assert normalize_attr_name("hx_get") == "hx-get"
        assert normalize_attr_name("data_id") == "data-id"

    def test_colon_and_dot_mapping(self):
        assert normalize_attr_name("x_on__click") == "x-on:click"
        assert normalize_attr_name("x_on__click___outside") == "x-on:click.outside"
        assert normalize_attr_name("x_bind__disabled") == "x-bind:disabled"

    def test_at_prefix_and_literals(self):
        assert normalize_attr_name("at_click") == "@click"
        assert normalize_attr_name("@click") == "@click"
        assert normalize_attr_name(":class") == ":class"
        assert normalize_attr_name("x-on:click") == "x-on:click"

    def test_invalid_name_raises(self):
        with pytest.raises(TemplateSyntaxError):
            normalize_attr_name("bad name")
        with pytest.raises(TemplateSyntaxError):
            normalize_attr_name("x<y")


class TestValueGrammar:
    def test_boolean_and_none_matrix(self):
        assert resolve_param("hidden", True) == "hidden"
        assert resolve_param("hidden", False) == ""
        assert resolve_param("hidden", None) == ""
        assert resolve_param("tabindex", 0) == 'tabindex="0"'
        assert resolve_param("tabindex", 1) == 'tabindex="1"'
        assert resolve_param("title", "") == 'title=""'

    def test_escaping(self):
        assert resolve_param("title", 'He said "hi"') == 'title="He said &quot;hi&quot;"'
        assert resolve_param("title", mark_safe('<b>ok</b>')) == 'title="<b>ok</b>"'

    def test_json_aware_attributes(self):
        payload = {"items": [1, 2], "q": 'a "quote"'}
        rendered = resolve_param("hx_vals", payload)
        assert rendered.startswith('hx-vals="')
        raw = html.unescape(rendered[len('hx-vals="'):-1])
        assert raw == '{"items":[1,2],"q":"a \\"quote\\""}'
        rendered_x = resolve_param("x_data", payload)
        assert rendered_x.startswith('x-data="')

    def test_explicit_json_and_raw_modes(self):
        assert html.unescape(resolve_param("title__json", {"a": 1})) == 'title="{"a":1}"'
        assert resolve_param("title__raw", "<b>x</b>") == 'title="<b>x</b>"'
        assert resolve_param("title", "plain", mode=AttrMode.RAW) == 'title="plain"'

    def test_js_prefix_is_honoured(self):
        rendered = resolve_param("hx_vals", "js:{q: 1}")
        assert rendered == 'hx-vals="js:{q: 1}"'

    def test_quoted_value_resolves_variable_fast_path(self):
        value = Value('"{{ payload }}"')
        assert value.resolve(Context({"payload": {"a": 1}})) == {"a": 1}
        assert Value('"literal"').resolve(Context({})) == "literal"

    def test_quoted_literal_with_spaces(self):
        assert Value('"He said hi"').resolve(Context({})) == "He said hi"


class TestTemplateIntegration:
    def test_false_attribute_omitted_in_comp_grammar(self):
        param = Param.from_bit("x_cloak=False")
        assert param.render_attr(Context({})) == ""

    def test_template_quoted_variable_json(self):
        out = _render('{% hx_vals payload %}', {"payload": {"a": 1}})
        assert html.unescape(out) == 'hx-vals="{"a":1}"'

    def test_invalid_attr_name_in_comp_raises(self):
        param = Param("bad name", Value(True))
        with pytest.raises(TemplateSyntaxError):
            param.render_attr(Context({}))
