"""Shared renderer/provider protocol for the page engine.

The protocol is intentionally thin: existing Django, HTMX, Unpoly, JSON and
Wagtail render paths stay in their own modules and are wrapped by provider
adapters that implement this interface.  No second rendering pipeline is
introduced here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, runtime_checkable

from django_fusion.routes.contracts import AdapterCapabilities, ContractError
from django_fusion.routes.io_contracts import ResponseVariant


class ProviderError(ContractError):
    """Base error raised by page provider selection/rendering."""


class UnknownProviderError(ProviderError):
    """Raised when a page requests a provider that is not registered."""


class UnsupportedProviderModeError(ProviderError):
    """Raised when a provider does not support the requested response mode."""


@dataclass(frozen=True)
class PageRenderContext:
    """Immutable request-scoped input passed to a provider."""

    request: Any
    blueprint: Any
    response_mode: str = "html"
    target: str | None = None
    data: tuple[tuple[str, Any], ...] = ()
    assets: tuple[tuple[str, Any], ...] = ()
    metadata: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    request_id: str | None = None

    def data_dict(self) -> dict[str, Any]:
        return dict(self.data)

    def assets_dict(self) -> dict[str, Any]:
        return dict(self.assets)

    def metadata_dict(self) -> dict[str, str]:
        return dict(self.metadata)


@runtime_checkable
class RendererProvider(Protocol):
    """Protocol implemented by every page provider adapter."""

    name: str
    capabilities: AdapterCapabilities
    asset_ownership: str

    def supports(self, response_mode: str) -> bool:
        """Return whether *response_mode* is supported."""
        ...

    def render(self, context: PageRenderContext) -> ResponseVariant:
        """Render *context* to a typed response contract."""
        ...


class BasePageProvider:
    """Small shared implementation for provider adapters."""

    name: str = ""
    capabilities: AdapterCapabilities = AdapterCapabilities(
        methods=frozenset({"GET", "HEAD"}),
        response_modes=frozenset({"html"}),
        features=frozenset({"assets", "context"}),
    )
    #: ``"provider"`` owns asset injection, ``"page"`` expects the page shell
    #: to emit them, ``"none"`` leaves assets to the host application.
    asset_ownership: str = "page"

    def supports(self, response_mode: str) -> bool:
        return bool(self.capabilities.supports(response_mode=response_mode))

    def render(self, context: PageRenderContext) -> ResponseVariant:  # pragma: no cover
        raise NotImplementedError

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<{type(self).__name__} name={self.name!r}>"


#: Provider name -> callable returning a provider instance.
_PROVIDER_FACTORIES: dict[str, Any] = {}


def register_provider_factory(name: str, factory: Any) -> None:
    normalized = str(name).strip().lower()
    if not normalized:
        raise ProviderError("provider name must be non-empty")
    if not callable(factory):
        raise ProviderError("provider factory must be callable")
    _PROVIDER_FACTORIES[normalized] = factory


def register_provider(provider: RendererProvider) -> RendererProvider:
    if not isinstance(provider, RendererProvider):
        raise ProviderError("expected a RendererProvider instance")
    name = str(provider.name).strip().lower()
    if not name:
        raise ProviderError("provider name must be non-empty")
    _PROVIDER_FACTORIES[name] = lambda provider=provider: provider
    return provider


def _builtin_factories() -> dict[str, Any]:
    from django_fusion.page.providers import builtin_provider_factories

    return builtin_provider_factories()


def get_provider(name: str) -> RendererProvider:
    normalized = str(name or "").strip().lower()
    factory = _PROVIDER_FACTORIES.get(normalized)
    if factory is None:
        factory = _builtin_factories().get(normalized)
    if factory is None:
        raise UnknownProviderError(f"unknown page provider: {name!r}")
    provider = factory()
    if not isinstance(provider, RendererProvider):
        raise ProviderError(f"provider factory for {name!r} returned an invalid object")
    return provider


def available_providers() -> list[str]:
    names = set(_PROVIDER_FACTORIES) | set(_builtin_factories())
    return sorted(names)


__all__ = [
    "BasePageProvider",
    "PageRenderContext",
    "ProviderError",
    "RendererProvider",
    "UnknownProviderError",
    "UnsupportedProviderModeError",
    "available_providers",
    "get_provider",
    "register_provider",
    "register_provider_factory",
]
