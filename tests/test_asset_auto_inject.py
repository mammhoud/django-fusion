"""Tests for FUSION_ASSETS_AUTO_INJECT and the asset context processor."""

from __future__ import annotations

import copy

from django.conf import settings
from django.template import Context, RequestContext, engines
from django.test import override_settings

from django_fusion.config.assets import get_assets_auto_inject_setting
from django_fusion.contrib.assets.context_processors import fusion_assets_context

STACKS = {
    "base": {
        "kind": "static",
        "layer": "reset",
        "assets": [
            {"url": "/static/css/base.css", "type": "css", "layer": "reset"},
            {"url": "/static/js/base.js", "type": "js", "layer": "reset"},
        ],
    },
    "theme": {
        "kind": "static",
        "layer": "theme",
        "assets": [
            {"url": "/static/css/theme.css", "type": "css", "layer": "theme"},
            {"url": "/static/js/theme.js", "type": "js", "layer": "theme"},
        ],
    },
}


def test_auto_inject_setting_defaults_true():
    assert get_assets_auto_inject_setting() is True


def _template_settings() -> list[dict]:
    """TEMPLATES config that registers the fusion_assets tag library."""
    configured = copy.deepcopy(settings.TEMPLATES)
    configured[0]["OPTIONS"].setdefault("libraries", {})[
        "fusion_assets"
    ] = "django_fusion.comp.tags.fusion_assets"
    return configured


def _render(source: str, context: Context) -> str:
    return engines["django"].engine.from_string(source).render(context)


def test_context_processor_injects_default_stacks(rf):
    request = rf.get("/")
    with override_settings(FUSION_ASSETS_AUTO_INJECT=True, FUSION_DEFAULT_STACKS=["base", "theme"]):
        context = fusion_assets_context(request)
    assert context == {"fusion_assets": {"default_stacks": ["base", "theme"]}}


def test_context_processor_disabled_returns_empty(rf):
    request = rf.get("/")
    with override_settings(FUSION_ASSETS_AUTO_INJECT=False, FUSION_DEFAULT_STACKS=["base", "theme"]):
        assert fusion_assets_context(request) == {}
    with override_settings(FUSION_ASSETS_AUTO_INJECT=True, FUSION_DEFAULT_STACKS=[]):
        assert fusion_assets_context(request) == {}


def test_template_tags_use_context_injected_default_stacks(rf):
    request = rf.get("/")
    source = (
        "{% load fusion_assets %}"
        "<head>{% asset_stack_top %}</head>"
        "<body>{% asset_stack_bottom %}</body>"
    )
    with override_settings(
        FUSION_ASSETS_AUTO_INJECT=True,
        FUSION_DEFAULT_STACKS=["base", "theme"],
        FUSION_ASSET_STACKS=STACKS,
        FUSION_ASSETS={},
        TEMPLATES=_template_settings(),
    ):
        context = RequestContext(request, processors=[fusion_assets_context])
        html = _render(source, context)

    assert '<link rel="stylesheet" href="/static/css/base.css"' in html
    assert '<link rel="stylesheet" href="/static/css/theme.css"' in html
    assert '<script src="/static/js/base.js"' in html
    assert '<script src="/static/js/theme.js"' in html
    # Reset/theme layer ordering: base before theme.
    assert html.index("base.css") < html.index("theme.css")


def test_template_tags_render_nothing_when_auto_inject_disabled(rf):
    request = rf.get("/")
    source = "{% load fusion_assets %}{% asset_stack_top %}{% asset_stack_bottom %}"
    with override_settings(
        FUSION_ASSETS_AUTO_INJECT=False,
        FUSION_DEFAULT_STACKS=["base"],
        FUSION_ASSET_STACKS=STACKS,
        FUSION_ASSETS={},
        TEMPLATES=_template_settings(),
    ):
        context = RequestContext(request, processors=[fusion_assets_context])
        html = _render(source, context)

    assert html.strip() == ""


def test_explicit_stack_names_override_injected_defaults():
    source = (
        '{% load fusion_assets %}{% asset_stack_top "theme" %}'
        '{% asset_stack_bottom "theme" %}'
    )
    with override_settings(
        FUSION_ASSET_STACKS=STACKS,
        FUSION_DEFAULT_STACKS=[],
        FUSION_ASSETS={},
        TEMPLATES=_template_settings(),
    ):
        html = _render(source, Context({"fusion_assets": {"default_stacks": ["base"]}}))

    assert "/static/css/theme.css" in html
    assert "/static/js/theme.js" in html
    assert "base.css" not in html
    assert "base.js" not in html
