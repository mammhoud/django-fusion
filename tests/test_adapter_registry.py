"""Tests for adapter registry and deterministic capability selection."""

from __future__ import annotations

import pytest

from django_fusion.plugins.adapters import (
    AdapterRegistry,
    AmbiguousAdapterError,
    CapabilityMismatchError,
    DuplicateAdapterError,
    OptionalAdapterUnavailableError,
    get_adapter_registry,
)
from django_fusion.routes.contracts import AdapterCapabilities, AdapterSpec


class TestAdapterRegistry:
    def test_register_and_get_adapter(self):
        registry = AdapterRegistry()
        spec = AdapterSpec(
            name="test-adapter",
            version="1.0.0",
            kind="ui",
            capabilities=AdapterCapabilities(),
        )
        registry.register_adapter(spec)
        assert registry.get_adapter("test-adapter") is spec

    def test_duplicate_raises(self):
        registry = AdapterRegistry()
        spec = AdapterSpec(name="test", version="1", kind="ui", capabilities=AdapterCapabilities())
        registry.register_adapter(spec)
        with pytest.raises(DuplicateAdapterError):
            registry.register_adapter(spec)

    def test_unregister(self):
        registry = AdapterRegistry()
        spec = AdapterSpec(name="test", version="1", kind="ui", capabilities=AdapterCapabilities())
        registry.register_adapter(spec)
        registry.unregister_adapter("test")
        assert registry.get_adapter("test") is None

    def test_clear(self):
        registry = AdapterRegistry()
        registry.register_adapter(AdapterSpec(name="a", version="1", kind="ui", capabilities=AdapterCapabilities()))
        registry.register_adapter(AdapterSpec(name="b", version="1", kind="ui", capabilities=AdapterCapabilities()))
        registry.clear()
        assert registry.adapters() == []

    def test_adapters_sorted(self):
        registry = AdapterRegistry()
        registry.register_adapter(AdapterSpec(name="z", version="1", kind="ui", capabilities=AdapterCapabilities()))
        registry.register_adapter(AdapterSpec(name="a", version="1", kind="ui", capabilities=AdapterCapabilities()))
        names = [s.name for s in registry.adapters()]
        assert names == ["a", "z"]


class TestAdapterAvailability:
    def test_required_adapter_available(self):
        registry = AdapterRegistry()
        spec = AdapterSpec(name="req", version="1", kind="ui", capabilities=AdapterCapabilities())
        assert registry.is_available(spec) is True

    def test_optional_adapter_with_no_module_unavailable(self):
        registry = AdapterRegistry()
        spec = AdapterSpec(
            name="opt",
            version="1",
            kind="api",
            capabilities=AdapterCapabilities(),
            optional_extra="nonexistent_extra",
            module="nonexistent.module",
        )
        assert registry.is_available(spec) is False

    def test_optional_adapter_with_real_module_available(self):
        registry = AdapterRegistry()
        spec = AdapterSpec(
            name="api",
            version="1",
            kind="api",
            capabilities=AdapterCapabilities(),
            optional_extra="test",
            module="django_fusion.routes.contracts",  # exists
        )
        assert registry.is_available(spec) is True


class TestSelectAdapterByName:
    def test_select_by_name(self):
        registry = AdapterRegistry()
        spec = AdapterSpec(name="by-name", version="1", kind="ui", capabilities=AdapterCapabilities())
        registry.register_adapter(spec)
        result = registry.select_adapter(name="by-name")
        assert result is spec

    def test_select_nonexistent_by_name_raises(self):
        registry = AdapterRegistry()
        with pytest.raises(CapabilityMismatchError, match="not registered"):
            registry.select_adapter(name="missing")

    def test_select_unavailable_optional_by_name_raises(self):
        registry = AdapterRegistry()
        spec = AdapterSpec(
            name="unavail",
            version="1",
            kind="api",
            capabilities=AdapterCapabilities(),
            optional_extra="missing",
            module="nonexistent.module",
        )
        registry.register_adapter(spec)
        with pytest.raises(OptionalAdapterUnavailableError, match="optional extra"):
            registry.select_adapter(name="unavail")


class TestSelectAdapterByCapabilities:
    def test_select_by_kind(self):
        registry = AdapterRegistry()
        registry.register_adapter(AdapterSpec(name="ui1", version="1", kind="ui", capabilities=AdapterCapabilities()))
        registry.register_adapter(AdapterSpec(name="api1", version="1", kind="api", capabilities=AdapterCapabilities()))
        result = registry.select_adapter(kind="api")
        assert result.name == "api1"

    def test_select_by_method(self):
        registry = AdapterRegistry()
        ui_caps = AdapterCapabilities(methods=frozenset({"GET"}))
        api_caps = AdapterCapabilities(methods=frozenset({"GET", "POST"}))
        registry.register_adapter(AdapterSpec(name="ui", version="1", kind="ui", capabilities=ui_caps))
        registry.register_adapter(AdapterSpec(name="api", version="1", kind="api", capabilities=api_caps))
        result = registry.select_adapter(method="POST")
        assert result.name == "api"

    def test_select_by_response_mode(self):
        registry = AdapterRegistry()
        html_caps = AdapterCapabilities(response_modes=frozenset({"html"}))
        json_caps = AdapterCapabilities(response_modes=frozenset({"json"}))
        registry.register_adapter(AdapterSpec(name="html", version="1", kind="ui", capabilities=html_caps))
        registry.register_adapter(AdapterSpec(name="json", version="1", kind="api", capabilities=json_caps))
        result = registry.select_adapter(response_mode="json")
        assert result.name == "json"

    def test_select_by_feature(self):
        registry = AdapterRegistry()
        caps1 = AdapterCapabilities(features={"pagination"})
        caps2 = AdapterCapabilities(features={"search"})
        registry.register_adapter(AdapterSpec(name="paged", version="1", kind="ui", capabilities=caps1))
        registry.register_adapter(AdapterSpec(name="search", version="1", kind="ui", capabilities=caps2))
        result = registry.select_adapter(feature="pagination")
        assert result.name == "paged"

    def test_select_combined(self):
        registry = AdapterRegistry()
        caps1 = AdapterCapabilities(
            methods=frozenset({"GET"}),
            response_modes=frozenset({"html"}),
            features={"pagination"},
        )
        caps2 = AdapterCapabilities(
            methods=frozenset({"GET", "POST"}),
            response_modes=frozenset({"html", "json"}),
            features={"pagination", "filtering"},
        )
        registry.register_adapter(AdapterSpec(name="basic", version="1", kind="ui", capabilities=caps1))
        registry.register_adapter(AdapterSpec(name="advanced", version="1", kind="ui", capabilities=caps2))
        result = registry.select_adapter(method="POST", response_mode="json", feature="filtering")
        assert result.name == "advanced"

    def test_no_match_raises(self):
        registry = AdapterRegistry()
        registry.register_adapter(AdapterSpec(name="a", version="1", kind="ui", capabilities=AdapterCapabilities()))
        with pytest.raises(CapabilityMismatchError):
            registry.select_adapter(kind="api")

    def test_only_unavailable_optionals_raises_with_extras(self):
        registry = AdapterRegistry()
        spec = AdapterSpec(
            name="opt",
            version="1",
            kind="api",
            capabilities=AdapterCapabilities(),
            optional_extra="missing_extra",
            module="nonexistent.module",
        )
        registry.register_adapter(spec)
        with pytest.raises(OptionalAdapterUnavailableError, match="missing_extra"):
            registry.select_adapter(kind="api")

    def test_ambiguous_raises(self):
        registry = AdapterRegistry()
        caps = AdapterCapabilities(methods=frozenset({"GET"}), response_modes=frozenset({"html"}))
        registry.register_adapter(AdapterSpec(name="a", version="1", kind="ui", capabilities=caps))
        registry.register_adapter(AdapterSpec(name="b", version="1", kind="ui", capabilities=caps))
        with pytest.raises(AmbiguousAdapterError, match="ambiguous adapter selection"):
            registry.select_adapter(kind="ui")

    def test_ambiguous_with_one_unavailable_does_not_raise(self):
        registry = AdapterRegistry()
        caps = AdapterCapabilities()
        registry.register_adapter(AdapterSpec(name="avail", version="1", kind="ui", capabilities=caps))
        registry.register_adapter(AdapterSpec(
            name="unavail", version="1", kind="ui", capabilities=caps,
            optional_extra="missing", module="nonexistent.module",
        ))
        result = registry.select_adapter(kind="ui")
        assert result.name == "avail"


class TestDiagnostics:
    def test_diagnostics_serializable(self):
        registry = AdapterRegistry()
        spec = AdapterSpec(
            name="diag",
            version="1.2.3",
            kind="api",
            capabilities=AdapterCapabilities(
                methods=frozenset({"GET", "POST"}),
                response_modes=frozenset({"json"}),
                features={"a", "b"},
            ),
            description="Test API",
            module="test.module",
            optional_extra="test_extra",
        )
        registry.register_adapter(spec)
        diag = registry.diagnostics()
        assert diag["total"] == 1
        assert diag["adapters"][0]["name"] == "diag"
        assert diag["adapters"][0]["version"] == "1.2.3"
        assert diag["adapters"][0]["kind"] == "api"
        assert "available" in diag["adapters"][0]
        assert set(diag["adapters"][0]["capabilities"]["methods"]) == {"GET", "POST"}
        assert set(diag["adapters"][0]["capabilities"]["features"]) == {"a", "b"}


class TestGlobalRegistry:
    def test_get_adapter_registry_returns_instance(self):
        registry = get_adapter_registry()
        assert isinstance(registry, AdapterRegistry)

    def test_global_registry_is_singleton(self):
        r1 = get_adapter_registry()
        r2 = get_adapter_registry()
        assert r1 is r2