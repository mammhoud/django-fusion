"""Tests for the canonical Fusion Approach resolver
(django_fusion.routes.rendering.approach).

Covers: approach constants, coerce_approach, header_approach, session_approach,
route_approach, negotiate_mixed, resolve_approach, resolve_approach_setting,
and backwards-compatible legacy shims in render_mode.
"""

from __future__ import annotations

from django.test import RequestFactory, override_settings
import pytest

from django_fusion.routes.rendering.approach import (
    APPROACH_DATA,
    APPROACH_MIXED,
    APPROACH_RENDER,
    coerce_approach,
    header_approach,
    negotiate_mixed,
    resolve_approach,
    resolve_approach_setting,
    route_approach,
    session_approach,
)
from django_fusion.routes.rendering.render_mode import (
    header_render_first,
    resolve_render_first,
    resolve_render_first_setting,
    resolve_render_mode,
    resolve_render_mode_setting,
    session_render_first,
)


@pytest.fixture
def rf() -> RequestFactory:
    return RequestFactory()


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


class TestApproachConstants:
    def test_values(self):
        assert APPROACH_RENDER == "render"
        assert APPROACH_DATA == "data"
        assert APPROACH_MIXED == "mixed"


# ---------------------------------------------------------------------------
# coerce_approach
# ---------------------------------------------------------------------------


class TestCoerceApproach:
    def test_canonical_strings(self):
        assert coerce_approach("render") == APPROACH_RENDER
        assert coerce_approach("data") == APPROACH_DATA
        assert coerce_approach("mixed") == APPROACH_MIXED

    def test_case_insensitive(self):
        assert coerce_approach("RENDER") == APPROACH_RENDER
        assert coerce_approach("Data") == APPROACH_DATA

    def test_booleans(self):
        assert coerce_approach(True) == APPROACH_RENDER
        assert coerce_approach(False) == APPROACH_DATA

    def test_booleanish_strings(self):
        assert coerce_approach("true") == APPROACH_RENDER
        assert coerce_approach("1") == APPROACH_RENDER
        assert coerce_approach("yes") == APPROACH_RENDER
        assert coerce_approach("on") == APPROACH_RENDER
        assert coerce_approach("false") == APPROACH_DATA
        assert coerce_approach("0") == APPROACH_DATA
        assert coerce_approach("no") == APPROACH_DATA
        assert coerce_approach("off") == APPROACH_DATA

    def test_invalid(self):
        assert coerce_approach(None) is None
        assert coerce_approach("nonsense") is None
        assert coerce_approach("") is None


# ---------------------------------------------------------------------------
# header_approach
# ---------------------------------------------------------------------------


class TestHeaderApproach:
    def test_none_request(self):
        assert header_approach(None) is None

    def test_new_header_render(self, rf):
        request = rf.get("/", HTTP_X_FUSION_APPROACH="render")
        assert header_approach(request) == APPROACH_RENDER

    def test_new_header_data(self, rf):
        request = rf.get("/", HTTP_X_FUSION_APPROACH="data")
        assert header_approach(request) == APPROACH_DATA

    def test_new_header_mixed(self, rf):
        request = rf.get("/", HTTP_X_FUSION_APPROACH="mixed")
        assert header_approach(request) == APPROACH_MIXED

    def test_legacy_header_true(self, rf):
        request = rf.get("/", HTTP_X_FUSION_RENDER_FIRST="true")
        assert header_approach(request) == APPROACH_RENDER

    def test_legacy_header_false(self, rf):
        request = rf.get("/", HTTP_X_FUSION_RENDER_FIRST="false")
        assert header_approach(request) == APPROACH_DATA

    def test_missing_header(self, rf):
        assert header_approach(rf.get("/")) is None

    def test_malformed_header_is_ignored(self, rf):
        request = rf.get("/", HTTP_X_FUSION_APPROACH="wat")
        assert header_approach(request) is None

    def test_new_header_wins_over_legacy(self, rf):
        request = rf.get(
            "/",
            HTTP_X_FUSION_APPROACH="data",
            HTTP_X_FUSION_RENDER_FIRST="true",
        )
        assert header_approach(request) == APPROACH_DATA


# ---------------------------------------------------------------------------
# session_approach
# ---------------------------------------------------------------------------


class TestSessionApproach:
    def test_none_request(self):
        assert session_approach(None) is None

    def test_no_session_attribute(self, rf):
        assert session_approach(rf.get("/")) is None

    def test_no_stored_value(self, rf):
        request = rf.get("/")
        request.session = {}
        assert session_approach(request) is None

    def test_explicit_render(self, rf):
        request = rf.get("/")
        request.session = {"fusion_approach": "render"}
        assert session_approach(request) == APPROACH_RENDER

    def test_explicit_data(self, rf):
        request = rf.get("/")
        request.session = {"fusion_approach": "data"}
        assert session_approach(request) == APPROACH_DATA

    def test_legacy_session_true(self, rf):
        request = rf.get("/")
        request.session = {"fusion_render_first": True}
        assert session_approach(request) == APPROACH_RENDER

    def test_legacy_session_false(self, rf):
        request = rf.get("/")
        request.session = {"fusion_render_first": False}
        assert session_approach(request) == APPROACH_DATA

    def test_new_session_wins_over_legacy(self, rf):
        request = rf.get("/")
        request.session = {"fusion_approach": "data", "fusion_render_first": True}
        assert session_approach(request) == APPROACH_DATA


# ---------------------------------------------------------------------------
# route_approach
# ---------------------------------------------------------------------------


class TestRouteApproach:
    def test_none_request(self):
        assert route_approach(None) is None

    def test_longest_prefix_wins(self, rf):
        with override_settings(
            FUSION_APPROACH_ROUTES={
                "/": "render",
                "/courses/": "mixed",
                "/courses/deep/": "data",
            }
        ):
            request = rf.get("/courses/deep/lesson/")
            assert route_approach(request) == APPROACH_DATA

    def test_legacy_setting_name(self, rf):
        with override_settings(
            FUSION_RENDER_MODE_ROUTES={"/courses/": "mixed"}
        ):
            request = rf.get("/courses/x/")
            assert route_approach(request) == APPROACH_MIXED

    def test_no_match(self, rf):
        with override_settings(FUSION_APPROACH_ROUTES={"/courses/": "mixed"}):
            assert route_approach(rf.get("/blog/")) is None

    def test_missing_setting(self, rf):
        with override_settings():
            assert route_approach(rf.get("/anything/")) is None

    def test_invalid_route_value_ignored(self, rf):
        with override_settings(FUSION_APPROACH_ROUTES={"/courses/": "nonsense"}):
            assert route_approach(rf.get("/courses/x/")) is None


# ---------------------------------------------------------------------------
# negotiate_mixed
# ---------------------------------------------------------------------------


class TestNegotiateMixed:
    def test_json_client_gets_data(self, rf):
        request = rf.get("/", HTTP_ACCEPT="application/json")
        assert negotiate_mixed(APPROACH_MIXED, request) == APPROACH_DATA

    def test_browser_gets_render(self, rf):
        assert negotiate_mixed(APPROACH_MIXED, rf.get("/", HTTP_ACCEPT="text/html")) == APPROACH_RENDER

    def test_non_mixed_unchanged(self, rf):
        assert negotiate_mixed(APPROACH_RENDER, rf.get("/")) == APPROACH_RENDER
        assert negotiate_mixed(APPROACH_DATA, rf.get("/", HTTP_ACCEPT="application/json")) == APPROACH_DATA


# ---------------------------------------------------------------------------
# resolve_approach
# ---------------------------------------------------------------------------


class TestResolveApproach:
    def test_force_render_wins(self, rf):
        request = rf.get("/", HTTP_X_FUSION_APPROACH="data")
        assert resolve_approach(request, force_render=True) == APPROACH_RENDER

    def test_force_data_wins(self, rf):
        request = rf.get("/", HTTP_X_FUSION_APPROACH="render")
        assert resolve_approach(request, force_data=True) == APPROACH_DATA

    def test_header_beats_session(self, rf):
        request = rf.get("/", HTTP_X_FUSION_APPROACH="render")
        request.session = {"fusion_approach": "data"}
        assert resolve_approach(request) == APPROACH_RENDER

    def test_session_beats_default(self, rf):
        request = rf.get("/")
        request.session = {"fusion_approach": "data"}
        assert resolve_approach(request, default="render") == APPROACH_DATA

    def test_default_beats_setting(self, rf):
        with override_settings(FUSION_APPROACH="data"):
            assert resolve_approach(rf.get("/"), default="render") == APPROACH_RENDER

    def test_setting_fallback(self, rf):
        with override_settings(FUSION_APPROACH="render"):
            assert resolve_approach(rf.get("/")) == APPROACH_RENDER
        with override_settings(FUSION_APPROACH="data"):
            assert resolve_approach(rf.get("/")) == APPROACH_DATA

    def test_setting_default_when_nothing_configured(self, rf):
        with override_settings(FUSION_APPROACH=None, FUSION_RENDER_FIRST=None):
            assert resolve_approach(rf.get("/"), setting_default="render") == APPROACH_RENDER
            assert resolve_approach(rf.get("/")) == APPROACH_DATA

    def test_legacy_bool_setting(self, rf):
        with override_settings(FUSION_RENDER_FIRST=True):
            assert resolve_approach(rf.get("/")) == APPROACH_RENDER
        with override_settings(FUSION_RENDER_FIRST=False):
            assert resolve_approach(rf.get("/")) == APPROACH_DATA

    def test_route_override(self, rf):
        with override_settings(FUSION_APPROACH_ROUTES={"/courses/": "mixed"}):
            assert resolve_approach(rf.get("/courses/x/"), negotiate=False) == APPROACH_MIXED


# ---------------------------------------------------------------------------
# resolve_approach_setting
# ---------------------------------------------------------------------------


class TestResolveApproachSetting:
    def test_canonical_string(self):
        with override_settings(FUSION_APPROACH="mixed"):
            assert resolve_approach_setting() == APPROACH_MIXED

    def test_legacy_bool_fallback(self):
        with override_settings(FUSION_RENDER_FIRST=True):
            assert resolve_approach_setting() == APPROACH_RENDER

    def test_legacy_verbose_name(self):
        with override_settings(FUSION_RENDER_FIRST_DEFAULT=False):
            assert resolve_approach_setting() == APPROACH_DATA

    def test_default(self):
        with override_settings():
            assert resolve_approach_setting(default="render") == APPROACH_RENDER


# ---------------------------------------------------------------------------
# Backwards-compatible render_mode shims
# ---------------------------------------------------------------------------


class TestLegacyRenderModeShims:
    def test_header_render_first(self, rf):
        request = rf.get("/", HTTP_X_FUSION_RENDER_FIRST="true")
        assert header_render_first(request) is True
        request = rf.get("/", HTTP_X_FUSION_RENDER_FIRST="false")
        assert header_render_first(request) is False

    def test_session_render_first(self, rf):
        request = rf.get("/")
        request.session = {"fusion_render_first": True}
        assert session_render_first(request) is True
        request = rf.get("/")
        request.session = {"fusion_render_first": False}
        assert session_render_first(request) is False

    def test_resolve_render_first_force_render(self, rf):
        assert resolve_render_first(rf.get("/"), force_render_first=True) is True
        assert resolve_render_first(rf.get("/"), force_data_mode=True) is False

    def test_resolve_render_first_header(self, rf):
        request = rf.get("/", HTTP_X_FUSION_RENDER_FIRST="true")
        assert resolve_render_first(request) is True

    def test_resolve_render_first_session(self, rf):
        request = rf.get("/")
        request.session = {"fusion_render_first": False}
        assert resolve_render_first(request) is False

    def test_resolve_render_first_default(self, rf):
        assert resolve_render_first(rf.get("/"), default=True) is True
        assert resolve_render_first(rf.get("/"), default=False) is False

    def test_resolve_render_first_setting(self, rf):
        with override_settings(FUSION_RENDER_FIRST=True):
            assert resolve_render_first(rf.get("/")) is True

    def test_resolve_render_mode(self, rf):
        with override_settings(FUSION_RENDER_MODE="mixed"):
            assert resolve_render_mode(rf.get("/"), negotiate=False) == APPROACH_MIXED
        with override_settings(FUSION_RENDER_MODE="render"):
            assert resolve_render_mode(rf.get("/")) == APPROACH_RENDER

    def test_resolve_render_mode_header_wins(self, rf):
        with override_settings(FUSION_RENDER_MODE="data"):
            request = rf.get("/", HTTP_X_FUSION_RENDER_MODE="render")
            assert resolve_render_mode(request) == APPROACH_RENDER

    def test_resolve_render_mode_negotiate(self, rf):
        with override_settings(FUSION_RENDER_MODE="mixed"):
            assert resolve_render_mode(rf.get("/", HTTP_ACCEPT="application/json")) == APPROACH_DATA
            assert resolve_render_mode(rf.get("/", HTTP_ACCEPT="text/html")) == APPROACH_RENDER

    def test_resolve_render_mode_setting(self, rf):
        with override_settings(FUSION_RENDER_MODE="render"):
            assert resolve_render_mode_setting() == APPROACH_RENDER

    def test_legacy_render_first_setting(self, rf):
        with override_settings(FUSION_RENDER_FIRST=True):
            assert resolve_render_first_setting() is True
        with override_settings(FUSION_RENDER_FIRST=False):
            assert resolve_render_first_setting() is False
