"""Read-only descriptor adapters over existing component/fragment registries.

The specialized registries remain separate and authoritative.  These adapters
only expose deterministic discovery and descriptor projection for page
validation and diagnostics.
"""

from __future__ import annotations

from typing import Any, Iterator, Protocol, runtime_checkable

from django_fusion.page.descriptors import ComponentDescriptor


@runtime_checkable
class RegistryAdapter(Protocol):
    """Narrow read-only discovery protocol shared by registry adapters."""

    def names(self) -> list[str]: ...

    def get(self, name: str) -> Any | None: ...

    def descriptor(self, name: str) -> ComponentDescriptor | None: ...

    def descriptors(self) -> list[ComponentDescriptor]: ...


class ComponentRegistryAdapter:
    """Read-only adapter for ``django_fusion.comp``'s ComponentRegistry."""

    def __init__(self, registry: Any | None = None) -> None:
        self._registry = registry

    def _resolve(self) -> Any:
        if self._registry is None:
            from django_fusion.comp._init import components

            self._registry = components
        return self._registry

    def _mapping(self) -> dict[str, Any]:
        registry = self._resolve()
        mapping = getattr(registry, "_components", None)
        return mapping if isinstance(mapping, dict) else {}

    def names(self) -> list[str]:
        return sorted(self._mapping())

    def get(self, name: str) -> Any | None:
        return self._mapping().get(name)

    def descriptor(self, name: str) -> ComponentDescriptor | None:
        component = self.get(name)
        if component is None:
            return None
        template_name = None
        template = getattr(component, "template", None)
        origin = getattr(getattr(template, "template", None), "origin", None)
        candidate = getattr(origin, "name", None)
        if isinstance(candidate, str) and candidate:
            template_name = candidate
        assets: list[str] = []
        for asset in getattr(component, "assets", ()) or ():
            asset_path = getattr(asset, "path", None)
            if asset_path is not None:
                assets.append(str(asset_path))
        return ComponentDescriptor(
            name=str(getattr(component, "name", name)),
            kind="component",
            template=template_name,
            assets=tuple(sorted(set(assets))),
            providers=("django", "htmx", "unpoly"),
        )

    def descriptors(self) -> list[ComponentDescriptor]:
        result = []
        for name in self.names():
            item = self.descriptor(name)
            if item is not None:
                result.append(item)
        return result

    def __contains__(self, name: object) -> bool:
        return name in self._mapping()

    def __iter__(self) -> Iterator[str]:
        return iter(self.names())


class FragmentRegistryAdapter:
    """Read-only adapter for the fragment component registry."""

    def __init__(self, registry_module: Any | None = None) -> None:
        self._module = registry_module

    def _resolve(self) -> Any:
        if self._module is None:
            from django_fusion.fragments import registry as module

            self._module = module
        return self._module

    def _mapping(self) -> dict[str, Any]:
        module = self._resolve()
        mapping = getattr(module, "_component_registry", None)
        return mapping if isinstance(mapping, dict) else {}

    def names(self) -> list[str]:
        return sorted(self._mapping())

    def get(self, name: str) -> Any | None:
        return self._mapping().get(name)

    def descriptor(self, name: str) -> ComponentDescriptor | None:
        component = self.get(name)
        if component is None:
            return None
        template_name = getattr(component, "template_name", None)
        return ComponentDescriptor(
            name=name,
            kind="fragment",
            template=template_name if isinstance(template_name, str) else None,
            providers=("django", "htmx", "unpoly"),
        )

    def descriptors(self) -> list[ComponentDescriptor]:
        result = []
        for name in self.names():
            item = self.descriptor(name)
            if item is not None:
                result.append(item)
        return result

    def __contains__(self, name: object) -> bool:
        return name in self._mapping()

    def __iter__(self) -> Iterator[str]:
        return iter(self.names())


class PageRegistryView:
    """Combined read-only view: components first, then fragments."""

    def __init__(
        self,
        components: ComponentRegistryAdapter | None = None,
        fragments: FragmentRegistryAdapter | None = None,
    ) -> None:
        self.components = components or ComponentRegistryAdapter()
        self.fragments = fragments or FragmentRegistryAdapter()

    def names(self) -> list[str]:
        return sorted(set(self.components.names()) | set(self.fragments.names()))

    def get(self, name: str) -> Any | None:
        return self.components.get(name) or self.fragments.get(name)

    def descriptor(self, name: str) -> ComponentDescriptor | None:
        return self.components.descriptor(name) or self.fragments.descriptor(name)

    def has(self, name: str) -> bool:
        return name in self.components or name in self.fragments

    def descriptors(self) -> list[ComponentDescriptor]:
        result: dict[str, ComponentDescriptor] = {}
        for item in (*self.components.descriptors(), *self.fragments.descriptors()):
            result.setdefault(item.name, item)
        return [result[name] for name in sorted(result)]


__all__ = [
    "ComponentRegistryAdapter",
    "FragmentRegistryAdapter",
    "PageRegistryView",
    "RegistryAdapter",
]
