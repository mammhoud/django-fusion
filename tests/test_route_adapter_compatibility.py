"""Tests for route adapter compatibility — ViewSpec compilation from existing route classes."""

from __future__ import annotations

import pytest

from django_fusion.routes.contracts import (
    AdapterCapabilities,
    AdapterSpec,
)
from django_fusion.routes.core.base import Viewset, route
from django_fusion.routes.core.sites import Application, Module
from django_fusion.routes.components.routable import RoutableComponent
from django_fusion.routes.components.fragments import FragmentComponent
from django_fusion.routes.route_adapters import (
    compile_viewset_spec,
    compile_route_spec,
    compile_component_spec,
    get_all_view_specs,
    register_default_adapters,
    UI_VIEWSET_ADAPTER,
    COMPONENT_ADAPTER,
    FORMS_ADAPTER,
    TABLES_ADAPTER,
)
from django_fusion.plugins.adapters import AdapterRegistry


class DummyViewset(Viewset):
    route_name = "dummy"
    app_name = "dummy"
    permission_required = "view_dummy"

    def list(self):
        pass

    def create(self):
        pass

    def retrieve(self):
        pass

    def update(self):
        pass

    def destroy(self):
        pass


class DummyApplication(Application):
    route_name = "app"
    app_name = "app"
    viewsets = []


class DummyModule(Module):
    route_name = "module"
    app_name = "module"


class DummyRoutableComponent(RoutableComponent):
    route_name = "routable"
    route_path = "routable/"
    title = "Routable"
    fragment_name = "components.routable"


class DummyFragmentComponent(FragmentComponent):
    route_name = "fragment"
    route_path = "fragment/"
    fragment_name = "blog.fragments.post_list"
    htmx_only = True
    paginate_by = 10


class TestCompileViewsetSpec:
    def test_viewset_basic(self):
        spec = compile_viewset_spec(DummyViewset())
        assert spec.name == "DummyViewset"
        assert spec.adapter == "ui-viewset"
        assert spec.route_name == "dummy"
        assert "GET" in spec.methods
        assert "html" in spec.response_modes
        assert spec.permission == "view_dummy"
        assert len(spec.actions) > 0

    def test_application(self):
        spec = compile_viewset_spec(DummyApplication())
        assert spec.name == "DummyApplication"
        assert spec.adapter == "ui-viewset"

    def test_module(self):
        spec = compile_viewset_spec(DummyModule())
        assert spec.name == "DummyModule"
        assert spec.adapter == "ui-viewset"

    def test_routable_component(self):
        spec = compile_viewset_spec(DummyRoutableComponent())
        assert spec.name == "DummyRoutableComponent"
        assert spec.adapter == "fusion-component"
        assert spec.route_name == "routable"
        assert "html" in spec.response_modes

    def test_fragment_component(self):
        spec = compile_viewset_spec(DummyFragmentComponent())
        assert spec.name == "DummyFragmentComponent"
        assert spec.adapter == "fusion-forms"
        assert "fragment" in spec.response_modes
        assert "GET" in spec.methods
        assert spec.get_metadata().get("fragment_name") == "blog.fragments.post_list"
        assert spec.get_metadata().get("paginate_by") == "10"

    def test_viewset_with_model(self):
        class ModelViewset(Viewset):
            route_name = "model"
            app_name = "model"
            model = None  # type: ignore

        # We can't easily test with a real model without DB setup, but we can
        # verify the code path exists
        spec = compile_viewset_spec(ModelViewset())
        assert spec.name == "ModelViewset"


class TestCompileRouteSpec:
    def test_route_compilation(self):
        viewset = DummyViewset()
        route_obj = route("items/", viewset)
        spec = compile_route_spec(route_obj)
        assert "items" in spec.name
        assert spec.adapter == "ui-viewset"
        assert spec.route_name == "dummy"  # from the viewset


class TestCompileComponentSpec:
    def test_routable_component(self):
        comp = DummyRoutableComponent()
        spec = compile_component_spec(comp)
        assert spec.name == "DummyRoutableComponent"
        assert spec.adapter == "fusion-component"

    def test_fragment_component(self):
        comp = DummyFragmentComponent()
        spec = compile_component_spec(comp)
        assert spec.name == "DummyFragmentComponent"
        assert spec.adapter == "fusion-forms"


class TestGetAllViewSpecs:
    def test_collects_from_viewset_tree(self):
        class ChildViewset(Viewset):
            app_name = "child"
            route_name = "child"

        class ParentViewset(Viewset):
            app_name = "parent"
            child_path = route("items/", ChildViewset())

        parent = ParentViewset()
        specs = get_all_view_specs(parent)
        # Should have parent and the routed child
        names = {s.name for s in specs}
        assert "ParentViewset" in names
        assert any("ChildViewset" in n for n in names)


class TestAdapterSpecs:
    def test_ui_viewset_adapter(self):
        assert UI_VIEWSET_ADAPTER.name == "ui-viewset"
        assert UI_VIEWSET_ADAPTER.kind == "ui"
        assert "GET" in UI_VIEWSET_ADAPTER.capabilities.methods
        assert "POST" in UI_VIEWSET_ADAPTER.capabilities.methods
        assert "html" in UI_VIEWSET_ADAPTER.capabilities.response_modes
        assert "fragment" in UI_VIEWSET_ADAPTER.capabilities.response_modes
        assert "pagination" in UI_VIEWSET_ADAPTER.capabilities.features

    def test_component_adapter(self):
        assert COMPONENT_ADAPTER.name == "fusion-component"
        assert COMPONENT_ADAPTER.kind == "component"
        assert "GET" in COMPONENT_ADAPTER.capabilities.methods
        assert "POST" in COMPONENT_ADAPTER.capabilities.methods
        assert "html" in COMPONENT_ADAPTER.capabilities.response_modes
        assert "fragment" in COMPONENT_ADAPTER.capabilities.response_modes

    def test_forms_adapter(self):
        assert FORMS_ADAPTER.name == "fusion-forms"
        assert FORMS_ADAPTER.kind == "forms"
        assert "GET" in FORMS_ADAPTER.capabilities.methods
        assert "POST" in FORMS_ADAPTER.capabilities.methods
        assert "html" in FORMS_ADAPTER.capabilities.response_modes
        assert "fragment" in FORMS_ADAPTER.capabilities.response_modes
        assert "htmx" in FORMS_ADAPTER.capabilities.features

    def test_tables_adapter(self):
        assert TABLES_ADAPTER.name == "fusion-tables"
        assert TABLES_ADAPTER.kind == "tables"
        assert "GET" in TABLES_ADAPTER.capabilities.methods
        assert "html" in TABLES_ADAPTER.capabilities.response_modes
        assert "fragment" in TABLES_ADAPTER.capabilities.response_modes
        assert "pagination" in TABLES_ADAPTER.capabilities.features


class TestRegisterDefaultAdapters:
    def test_register_and_select(self):
        registry = AdapterRegistry()
        register_default_adapters(registry)

        # Should be able to select each
        ui = registry.select_adapter(name="ui-viewset")
        assert ui.name == "ui-viewset"

        comp = registry.select_adapter(name="fusion-component")
        assert comp.name == "fusion-component"

        forms = registry.select_adapter(name="fusion-forms")
        assert forms.name == "fusion-forms"

        tables = registry.select_adapter(name="fusion-tables")
        assert tables.name == "fusion-tables"

    def test_select_by_capabilities(self):
        registry = AdapterRegistry()
        register_default_adapters(registry)

        # Select by kind
        ui = registry.select_adapter(kind="ui")
        assert ui.name == "ui-viewset"

        comp = registry.select_adapter(kind="component")
        assert comp.name == "fusion-component"

        forms = registry.select_adapter(kind="forms")
        assert forms.name == "fusion-forms"

        tables = registry.select_adapter(kind="tables")
        assert tables.name == "fusion-tables"

        # Select by method - POST is ambiguous across ui/component/forms
        with pytest.raises(Exception, match="ambiguous"):
            registry.select_adapter(method="POST")

        # Narrow POST selection by kind
        post_forms = registry.select_adapter(method="POST", kind="forms")
        assert post_forms.name == "fusion-forms"

        # Select by response mode - json is available on ui/forms/tables
        json_forms = registry.select_adapter(response_mode="json", kind="forms")
        assert json_forms.name == "fusion-forms"

        # Select by feature
        htmx = registry.select_adapter(feature="htmx", kind="forms")
        assert htmx.name == "fusion-forms"

    def test_ambiguous_raises(self):
        registry = AdapterRegistry()
        # Register two with same capabilities
        registry.register_adapter(AdapterSpec(
            name="a", version="1", kind="ui",
            capabilities=AdapterCapabilities(methods=frozenset({"GET"}), response_modes=frozenset({"html"})),
        ))
        registry.register_adapter(AdapterSpec(
            name="b", version="1", kind="ui",
            capabilities=AdapterCapabilities(methods=frozenset({"GET"}), response_modes=frozenset({"html"})),
        ))
        with pytest.raises(Exception, match="ambiguous"):
            registry.select_adapter(kind="ui")


class TestCompatibilityWithResolver:
    def test_viewset_urls_property(self):
        """Verify Viewset.urls returns valid patterns."""
        viewset = DummyViewset()
        patterns, app_name, namespace = viewset.urls
        assert isinstance(patterns, list)
        assert len(patterns) > 0
        assert app_name == "dummy"
        assert namespace == "dummy"

    def test_routable_component_urls_property(self):
        """Verify RoutableComponent.urls returns valid patterns."""
        comp = DummyRoutableComponent()
        patterns, app_name, namespace = comp.urls
        assert isinstance(patterns, list)
        assert len(patterns) == 1
        assert app_name is None or app_name == ""

    def test_fragment_component_urls_property(self):
        """Verify FragmentComponent.urls returns valid patterns."""
        comp = DummyFragmentComponent()
        patterns, app_name, namespace = comp.urls
        assert isinstance(patterns, list)
        assert len(patterns) == 1