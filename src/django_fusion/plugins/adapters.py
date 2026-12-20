"""Adapter registry and deterministic capability selection.

The registry stores :class:`~django_fusion.routes.contracts.AdapterSpec`
metadata keyed by stable adapter ID. Optional adapters are never imported to
check availability; ``importlib.util.find_spec`` is used only to report whether
their module can be found.
"""

from __future__ import annotations

import importlib.util
from threading import Lock
from typing import Any

from django_fusion.routes.contracts import AdapterSpec, ContractError


class AdapterRegistryError(ContractError):
    """Base error for adapter registry operations."""


class DuplicateAdapterError(AdapterRegistryError):
    """Raised when an adapter ID is registered more than once."""


class CapabilityMismatchError(AdapterRegistryError):
    """Raised when no adapter satisfies the requested capabilities."""


class AmbiguousAdapterError(AdapterRegistryError):
    """Raised when more than one available adapter matches a selection."""


class OptionalAdapterUnavailableError(CapabilityMismatchError):
    """Raised when only unavailable optional adapters satisfy a selection."""


def _module_available(module: str | None) -> bool:
    if not module:
        return True
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


class AdapterRegistry:
    """In-memory registry of declarative adapter specifications."""

    def __init__(self) -> None:
        self._adapters: dict[str, AdapterSpec] = {}
        self._lock = Lock()

    def register_adapter(self, spec: AdapterSpec) -> AdapterSpec:
        if not isinstance(spec, AdapterSpec):
            raise AdapterRegistryError("register_adapter expects an AdapterSpec")
        with self._lock:
            if spec.name in self._adapters:
                raise DuplicateAdapterError(
                    f"adapter {spec.name!r} is already registered"
                )
            self._adapters[spec.name] = spec
        return spec

    def unregister_adapter(self, name: str) -> None:
        with self._lock:
            self._adapters.pop(name, None)

    def clear(self) -> None:
        with self._lock:
            self._adapters.clear()

    def adapters(self) -> list[AdapterSpec]:
        with self._lock:
            return [self._adapters[name] for name in sorted(self._adapters)]

    def get_adapter(self, name: str) -> AdapterSpec | None:
        with self._lock:
            return self._adapters.get(name)

    def is_available(self, spec: AdapterSpec) -> bool:
        """Report optional availability without importing the adapter module."""
        if spec.optional_extra is None:
            return True
        return _module_available(spec.module)

    def select_adapter(
        self,
        *,
        name: str | None = None,
        kind: str | None = None,
        method: str | None = None,
        response_mode: str | None = None,
        feature: str | None = None,
    ) -> AdapterSpec:
        """Select exactly one adapter or fail with a clear error.

        Unavailable optional adapters are excluded from the choice. If every
        matching adapter is an unavailable optional adapter, the selection
        raises :class:`OptionalAdapterUnavailableError` naming the extras.
        """
        if name is not None:
            spec = self.get_adapter(name)
            if spec is None:
                raise CapabilityMismatchError(f"adapter {name!r} is not registered")
            if not self.is_available(spec):
                raise OptionalAdapterUnavailableError(
                    f"adapter {name!r} requires optional extra "
                    f"{spec.optional_extra!r}"
                )
            return spec

        normalized_kind = kind.strip().lower() if isinstance(kind, str) else kind
        candidates = []
        for spec in self.adapters():
            if normalized_kind is not None and spec.kind != normalized_kind:
                continue
            if not spec.capabilities.supports(
                method=method, response_mode=response_mode, feature=feature
            ):
                continue
            candidates.append(spec)

        if not candidates:
            filters = []
            if normalized_kind:
                filters.append(f"kind={normalized_kind}")
            if method:
                filters.append(f"method={method}")
            if response_mode:
                filters.append(f"response_mode={response_mode}")
            if feature:
                filters.append(f"feature={feature}")
            raise CapabilityMismatchError(
                "no adapter matches " + ", ".join(filters or ["the requested selection"])
            )

        available = [spec for spec in candidates if self.is_available(spec)]
        if not available:
            extras = sorted(
                {spec.optional_extra for spec in candidates if spec.optional_extra}
            )
            raise OptionalAdapterUnavailableError(
                "matching adapters require optional extras: " + ", ".join(extras)
            )
        if len(available) > 1:
            names = ", ".join(spec.name for spec in available)
            raise AmbiguousAdapterError(
                f"ambiguous adapter selection: {names}; narrow the capabilities or pass name"
            )
        return available[0]

    def diagnostics(self) -> dict[str, Any]:
        """Serializable, non-secret snapshot of registered adapters."""
        rows = []
        for spec in self.adapters():
            row = spec.to_dict()
            row["available"] = self.is_available(spec)
            rows.append(row)
        return {"total": len(rows), "adapters": rows}


#: Process-wide default adapter registry.
_default_registry: AdapterRegistry | None = None


def get_adapter_registry() -> AdapterRegistry:
    global _default_registry
    if _default_registry is None:
        _default_registry = AdapterRegistry()
    return _default_registry


__all__ = [
    "AdapterRegistry",
    "AdapterRegistryError",
    "AmbiguousAdapterError",
    "CapabilityMismatchError",
    "DuplicateAdapterError",
    "OptionalAdapterUnavailableError",
    "get_adapter_registry",
]
