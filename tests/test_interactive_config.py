"""Tests for FUSION_INTERACTIVE config resolution and validation (REC-03 §2)."""

from __future__ import annotations

import warnings

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings

from django_fusion.config.interactive import (
    PRESETS,
    get_interactive_settings,
    reset_interactive_settings,
)


@pytest.fixture(autouse=True)
def clean_settings():
    reset_interactive_settings()
    yield
    reset_interactive_settings()


def test_defaults_and_as_dict():
    settings = get_interactive_settings()
    data = settings.as_dict()
    assert set(data) >= {"enabled", "htmx", "alpine", "bridge", "assets", "version"}
    assert data["htmx"]["enabled"] is True
    assert data["alpine"]["enabled"] is False
    assert data["htmx"]["config"]["allowEval"] is False


def test_presets():
    assert "fusion-hypermedia" in PRESETS
    with override_settings(FUSION_INTERACTIVE_PRESET="fusion-hypermedia"):
        settings = get_interactive_settings()
        assert settings.htmx.enabled and settings.alpine.enabled and settings.bridge.enabled
    with override_settings(FUSION_INTERACTIVE_PRESET="fusion-none"):
        settings = get_interactive_settings()
        assert not settings.htmx.enabled and not settings.alpine.enabled and not settings.bridge.enabled
    with override_settings(FUSION_INTERACTIVE_PRESET="fusion-desktop"):
        settings = get_interactive_settings()
        assert settings.htmx.source == "bundle"
        assert settings.alpine.source == "bundle"


def test_deep_merge_and_shorthand():
    with override_settings(
        FUSION_INTERACTIVE_PRESET="fusion-hypermedia",
        FUSION_INTERACTIVE={"htmx": {"version": "2.0.9", "config": {"timeout": 5000}}},
        FUSION_HTMX={"defer": False},
    ):
        settings = get_interactive_settings()
        assert settings.htmx.version == "2.0.9"
        assert settings.htmx.config["timeout"] == 5000
        assert settings.htmx.config["allowEval"] is False
        assert settings.htmx.defer is False

    with override_settings(FUSION_HTMX=False, FUSION_ALPINE=True):
        settings = get_interactive_settings()
        assert settings.htmx.enabled is False
        assert settings.alpine.enabled is True


def test_unknown_key_warns_with_hint():
    with override_settings(FUSION_INTERACTIVE={"htmx": {"enabeld": True}}):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            reset_interactive_settings()
        messages = [str(item.message) for item in caught]
        assert any("enabeld" in msg and "enabled" in msg for msg in messages)


def test_wrong_type_raises():
    with override_settings(FUSION_INTERACTIVE={"htmx": {"extensions": "sse"}}):
        with pytest.raises(ImproperlyConfigured, match="htmx.extensions"):
            reset_interactive_settings()


def test_invalid_morph_and_extension_raise():
    with override_settings(FUSION_INTERACTIVE={"bridge": {"morph": "magic"}}):
        with pytest.raises(ImproperlyConfigured, match="bridge.morph"):
            reset_interactive_settings()
    with override_settings(FUSION_INTERACTIVE={"htmx": {"extensions": ["nope"]}}):
        with pytest.raises(ImproperlyConfigured, match="extensions"):
            reset_interactive_settings()


def test_bridge_disabled_when_runtime_missing():
    with override_settings(
        FUSION_INTERACTIVE={"htmx": {"enabled": True}, "alpine": {"enabled": False}, "bridge": {"enabled": True}}
    ):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            settings = reset_interactive_settings()
        assert settings.bridge.enabled is False
        assert any("bridge.enabled" in str(item.message) for item in caught)


def test_emit_script_and_nonce():
    with override_settings(
        FUSION_INTERACTIVE={"assets": {"nonce": "abc123"}},
    ):
        settings = get_interactive_settings()
        script = str(settings.emit_script())
        assert script.startswith('<script nonce="abc123">')
        assert "window.__FUSION_INTERACTIVE__" in script
        assert "allowEval" in script
        assert str(settings.emit_script(nonce="override")).startswith('<script nonce="override">')
        assert settings.reset() is None
