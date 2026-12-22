"""Tests for the Data Approach components
(django_fusion.routes.components.data).

Covers DataApproachMixin (approach resolution, data payload, dispatch),
DataApproachComponent, DataApproachFragment, and the FusionDualModeMixin
backwards-compat alias.
"""

from __future__ import annotations

from django.test import RequestFactory
from django.http import HttpRequest
import pytest

from django_fusion.routes.components.data import (
    DataApproachComponent,
    DataApproachFragment,
    DataApproachMixin,
)
from django_fusion.routes.components.dual_mode import FusionDualModeMixin
from django_fusion.routes.rendering.approach import (
    APPROACH_DATA,
    APPROACH_RENDER,
)
from django_fusion.routes.rendering.data import DataPayload


class _StubViewset(DataApproachMixin):
    """Minimal DataApproachMixin instance (no RoutableComponent MRO needed)."""

    route_name = "stub"
    route_path = "stub/"

    def __init__(self, request: HttpRequest | None = None, **kwargs):
        self.request = request
        self.kwargs = kwargs
        super().__init__(**kwargs)

    def get_fragment_name(self) -> str | None:
        return "components.stub"

    def get_module_context(self):
        return None


class _DataComponent(_StubViewset):
    fusion_approach = "data"

    def get_data_payload(self):
        return DataPayload(
            data={"items": [1, 2, 3]},
            meta={"action": "refresh", "attrs": {"class": "grid"}},
        )


class _RenderComponent(_StubViewset):
    fusion_approach = "render"

    def get_data_payload(self):
        return DataPayload(data={"should": "not be used"})


class _ForceDataComponent(_StubViewset):
    fusion_approach = "render"
    force_data = True

    def get_data_payload(self):
        return DataPayload(data={"forced": "data"})


class _ForceRenderComponent(_StubViewset):
    fusion_approach = "data"
    force_render = True

    def get_data_payload(self):
        return DataPayload(data={"forced": "render"})


@pytest.fixture
def rf() -> RequestFactory:
    return RequestFactory()


# ---------------------------------------------------------------------------
# DataApproachMixin approach resolution
# ---------------------------------------------------------------------------


class TestDataApproachMixinApproach:
    def test_data_approach(self, rf):
        comp = _DataComponent(request=rf.get("/"))
        assert comp.get_effective_approach() == APPROACH_DATA
        assert comp.is_data_approach()
        assert not comp.is_render_approach()

    def test_render_approach(self, rf):
        comp = _RenderComponent(request=rf.get("/"))
        assert comp.get_effective_approach() == APPROACH_RENDER
        assert comp.is_render_approach()
        assert not comp.is_data_approach()

    def test_force_data_overrides_render(self, rf):
        comp = _ForceDataComponent(request=rf.get("/"))
        assert comp.get_effective_approach() == APPROACH_DATA

    def test_force_render_overrides_data(self, rf):
        comp = _ForceRenderComponent(request=rf.get("/"))
        assert comp.get_effective_approach() == APPROACH_RENDER

    def test_header_override(self, rf):
        comp = _RenderComponent(
            request=rf.get("/", HTTP_X_FUSION_APPROACH="data")
        )
        assert comp.get_effective_approach() == APPROACH_DATA

    def test_session_override(self, rf):
        request = rf.get("/")
        request.session = {"fusion_approach": "data"}
        comp = _RenderComponent(request=request)
        assert comp.get_effective_approach() == APPROACH_DATA


# ---------------------------------------------------------------------------
# Data payload + meta
# ---------------------------------------------------------------------------


class TestDataApproachMixinPayload:
    def test_get_data_payload(self, rf):
        comp = _DataComponent(request=rf.get("/"))
        payload = comp.get_data_payload()
        assert isinstance(payload, DataPayload)
        assert payload.data == {"items": [1, 2, 3]}
        assert payload.meta["action"] == "refresh"
        assert payload.meta["attrs"] == {"class": "grid"}

    def test_get_data_meta(self, rf):
        comp = _DataComponent(request=rf.get("/"))
        meta = comp.get_data_meta()
        assert meta["component"] == "_DataComponent"
        assert meta["approach"] == APPROACH_DATA
        assert meta["fragment_name"] == "components.stub"
        assert "language" in meta


# ---------------------------------------------------------------------------
# DataApproachComponent / DataApproachFragment
# ---------------------------------------------------------------------------


class TestDataApproachComponentAndFragment:
    def test_component_is_mixin_subclass(self):
        assert issubclass(DataApproachComponent, DataApproachMixin)

    def test_fragment_is_mixin_subclass(self):
        assert issubclass(DataApproachFragment, DataApproachMixin)


# ---------------------------------------------------------------------------
# FusionDualModeMixin backwards-compat alias
# ---------------------------------------------------------------------------


class TestFusionDualModeMixinAlias:
    def test_maps_bool_to_approach(self, rf):
        comp = FusionDualModeMixin()
        comp.fusion_render_first = True
        assert comp.get_fusion_approach() == APPROACH_RENDER
        comp.fusion_render_first = False
        assert comp.get_fusion_approach() == APPROACH_DATA

    def test_canonical_wins_over_legacy(self, rf):
        comp = FusionDualModeMixin()
        comp.fusion_approach = "data"
        comp.fusion_render_first = True
        assert comp.get_fusion_approach() == APPROACH_DATA

    def test_force_flags_map(self, rf):
        comp = FusionDualModeMixin()
        comp.force_render_first = True
        comp.force_data_mode = False
        # force_render maps to render
        assert comp.get_effective_approach(request=rf.get("/")) == APPROACH_RENDER
