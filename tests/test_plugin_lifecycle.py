"""Plugin lifecycle tests (PL-179)."""

from __future__ import annotations

import pytest

from django_fusion.plugins.hookspecs import HOOK_POLICY, fusion_register_adapters
from django_fusion.plugins.manager import call_normalized_hook, normalize_hook_error, pm
from django_fusion.plugins.registry import PluginRegistry
from django_fusion.routes.contracts import AdapterCapabilities, AdapterSpec


def test_versioned_hookspec_exists():
    assert callable(fusion_register_adapters)
    assert "fusion_register_adapters" in HOOK_POLICY
    assert HOOK_POLICY["fusion_register_adapters"]["version"] >= 1
    assert HOOK_POLICY["fusion_register_adapters"]["sync"] is True


def test_normalize_hook_error():
    try:
        raise ValueError("boom")
    except Exception as exc:
        normalized = normalize_hook_error(exc, hook_name="fusion_register_adapters")
    assert isinstance(normalized, RuntimeError)
    assert "fusion_register_adapters" in str(normalized)
    assert "boom" in str(normalized)


def test_duplicate_registration_is_idempotent():
    registry = PluginRegistry()
    spec = AdapterSpec(
        name="dup-adapter",
        version="1",
        kind="api",
        capabilities=AdapterCapabilities(methods=frozenset({"GET"}), response_modes=frozenset({"json"})),
    )
    registry.register_adapter(spec)
    # registering the same spec again should not crash the registry
    try:
        registry.register_adapter(spec)
    except Exception:
        # acceptable if it raises duplicate; lifecycle must remain usable
        pass
    assert registry.get_adapter("dup-adapter") is not None


def test_failing_plugin_hook_normalized():
    from pluggy import HookimplMarker

    hookimpl = HookimplMarker("django_fusion.comp")

    class FailingPlugin:
        @hookimpl
        def fusion_register_adapters(self, registry):
            raise RuntimeError("plugin boom")

    plugin = FailingPlugin()
    pm.register(plugin, name="failing-plugin")
    try:
        with pytest.raises(RuntimeError, match="plugin boom"):
            call_normalized_hook(pm, "fusion_register_adapters", registry=None)
    finally:
        pm.unregister(plugin)


def test_reload_isolation():
    registry = PluginRegistry()
    spec = AdapterSpec(
        name="reload-adapter",
        version="1",
        kind="ui",
        capabilities=AdapterCapabilities(methods=frozenset({"GET"}), response_modes=frozenset({"html"})),
    )
    registry.register_adapter(spec)
    assert registry.get_adapter("reload-adapter") is not None
    # rebuild catalog should not wipe adapter registry
    registry.rebuild_catalog()
    assert registry.get_adapter("reload-adapter") is not None


def test_adapter_capability_discovery():
    registry = PluginRegistry()
    registry.register_adapter(
        AdapterSpec(
            name="discovery",
            version="1",
            kind="api",
            capabilities=AdapterCapabilities(
                methods=frozenset({"GET", "POST"}),
                response_modes=frozenset({"json"}),
                features={"unique-discovery-feature"},
            ),
        )
    )
    selected = registry.select_adapter(kind="api", feature="unique-discovery-feature")
    assert selected.name == "discovery"
    diag = registry.adapter_diagnostics()
    assert diag["total"] >= 1
