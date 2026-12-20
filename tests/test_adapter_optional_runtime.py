"""Tests for adapter registration and optional runtime behavior (PL-172)."""

from __future__ import annotations

import pytest

from django_fusion.plugins.adapters import (
    AdapterRegistry,
    OptionalAdapterUnavailableError,
)
from django_fusion.routes.contracts import AdapterCapabilities, AdapterSpec
from django_fusion.routes.route_adapters import (
    API_ADAPTER,
    register_default_adapters,
)


def test_default_adapters_register():
    registry = AdapterRegistry()
    register_default_adapters(registry)
    names = {spec.name for spec in registry.adapters()}
    assert {"ui-viewset", "fusion-component", "fusion-forms", "fusion-tables", "django-api"} <= names


def test_api_adapter_is_django_native():
    assert API_ADAPTER.name == "django-api"
    assert API_ADAPTER.kind == "api"
    assert API_ADAPTER.optional_extra is None
    assert "openapi" in API_ADAPTER.capabilities.features
    assert "json" in API_ADAPTER.capabilities.response_modes


def test_missing_rust_backend_reports_optional_extra():
    registry = AdapterRegistry()
    register_default_adapters(registry)
    registry.register_adapter(
        AdapterSpec(
            name="rust-http",
            version="1.0.0",
            kind="transport",
            capabilities=AdapterCapabilities(
                methods=frozenset({"GET"}),
                response_modes=frozenset({"html", "json"}),
                features={"http-server"},
            ),
            description="Optional Rust HTTP backend",
            module="django_fusion_nonexistent_rust_backend.server",
            optional_extra="rust",
        )
    )
    with pytest.raises(OptionalAdapterUnavailableError, match="rust"):
        registry.select_adapter(name="rust-http")


def test_missing_optional_api_extra_reports_clearly():
    registry = AdapterRegistry()
    registry.register_adapter(
        AdapterSpec(
            name="optional-api",
            version="1.0.0",
            kind="api",
            capabilities=AdapterCapabilities(methods=frozenset({"GET"}), response_modes=frozenset({"json"})),
            module="nonexistent_optional_api_pkg",
            optional_extra="some-api-extra",
        )
    )
    with pytest.raises(OptionalAdapterUnavailableError, match="some-api-extra"):
        registry.select_adapter(kind="api")


def test_base_install_imports_without_optional_runtimes(monkeypatch):
    import importlib

    # Ensure no optional runtime module is required by core adapter imports.
    importlib.import_module("django_fusion.routes.contracts")
    importlib.import_module("django_fusion.routes.io_contracts")
    importlib.import_module("django_fusion.plugins.adapters")
    importlib.import_module("django_fusion.plugins.apis.router")
    importlib.import_module("django_fusion.core.adapters")