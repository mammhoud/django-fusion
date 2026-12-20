"""Declarative view, action and adapter contracts.

The metadata in this module is immutable, serializable and free of runtime
objects. Django URL resolution stays the dispatch authority; adapters project
existing viewset/component registrations onto these specs for discovery,
validation and documentation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Protocol, runtime_checkable

HTTP_METHODS: frozenset[str] = frozenset(
    {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
)
RESPONSE_MODES: frozenset[str] = frozenset(
    {"html", "fragment", "json", "redirect", "error", "file", "stream", "sse"}
)
ADAPTER_KINDS: frozenset[str] = frozenset(
    {"ui", "api", "component", "forms", "tables", "transport", "wagtail"}
)


class ContractError(ValueError):
    """Raised when declarative metadata violates a contract rule."""


def validate_methods(methods: Any) -> frozenset[str]:
    """Return methods normalized to an upper-case frozenset.

    Unknown or empty method sets are rejected instead of silently accepted.
    """
    if isinstance(methods, str):
        methods = [methods]
    try:
        normalized = frozenset(str(item).strip().upper() for item in methods)
    except TypeError as exc:  # pragma: no cover - defensive
        raise ContractError("methods must be an iterable of HTTP methods") from exc
    if not normalized:
        raise ContractError("at least one HTTP method is required")
    invalid = normalized - HTTP_METHODS
    if invalid:
        raise ContractError(
            f"unsupported HTTP method(s): {', '.join(sorted(invalid))}"
        )
    return normalized


def validate_response_mode(mode: str) -> str:
    """Validate one response mode name and return it."""
    if not isinstance(mode, str) or not mode.strip():
        raise ContractError("response mode must be a non-empty string")
    normalized = mode.strip().lower()
    if normalized not in RESPONSE_MODES:
        raise ContractError(f"unsupported response mode: {mode!r}")
    return normalized


def validate_response_modes(modes: Any) -> frozenset[str]:
    """Validate and normalize a set of response modes."""
    if isinstance(modes, str):
        modes = [modes]
    try:
        normalized = frozenset(validate_response_mode(item) for item in modes)
    except TypeError as exc:  # pragma: no cover - defensive
        raise ContractError("response_modes must be an iterable of modes") from exc
    if not normalized:
        raise ContractError("at least one response mode is required")
    return normalized


def _validate_name(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"{field_name} must be a non-empty string")
    if any(ch.isspace() for ch in value):
        raise ContractError(f"{field_name} must not contain whitespace: {value!r}")
    return value.strip()


@dataclass(frozen=True)
class AdapterCapabilities:
    """Capabilities advertised by one adapter implementation."""

    methods: frozenset[str] = field(default_factory=lambda: frozenset({"GET"}))
    response_modes: frozenset[str] = field(
        default_factory=lambda: frozenset({"html"})
    )
    features: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        object.__setattr__(self, "methods", validate_methods(self.methods))
        object.__setattr__(
            self, "response_modes", validate_response_modes(self.response_modes)
        )
        if isinstance(self.features, str):
            features = {self.features}
        else:
            features = set(self.features)
        object.__setattr__(
            self,
            "features",
            frozenset(str(item).strip() for item in features if str(item).strip()),
        )

    def supports(
        self,
        *,
        method: str | None = None,
        response_mode: str | None = None,
        feature: str | None = None,
    ) -> bool:
        """Return whether this capability set satisfies every supplied filter."""
        if method is not None and method.strip().upper() not in self.methods:
            return False
        if response_mode is not None:
            try:
                mode = validate_response_mode(response_mode)
            except ContractError:
                return False
            if mode not in self.response_modes:
                return False
        if feature is not None and feature not in self.features:
            return False
        return True

    def to_dict(self) -> dict[str, Any]:
        return {
            "methods": sorted(self.methods),
            "response_modes": sorted(self.response_modes),
            "features": sorted(self.features),
        }


@dataclass(frozen=True)
class AdapterSpec:
    """Declarative description of an adapter family."""

    name: str
    version: str
    kind: str
    capabilities: AdapterCapabilities
    description: str = ""
    module: str | None = None
    optional_extra: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _validate_name(self.name, "name"))
        object.__setattr__(self, "version", _validate_name(self.version, "version"))
        normalized_kind = _validate_name(self.kind, "kind").lower()
        if normalized_kind not in ADAPTER_KINDS:
            raise ContractError(f"unsupported adapter kind: {self.kind!r}")
        object.__setattr__(self, "kind", normalized_kind)
        if not isinstance(self.capabilities, AdapterCapabilities):
            raise ContractError("capabilities must be an AdapterCapabilities instance")
        if self.optional_extra is not None:
            object.__setattr__(
                self,
                "optional_extra",
                _validate_name(self.optional_extra, "optional_extra"),
            )
        if self.module is not None:
            object.__setattr__(self, "module", _validate_name(self.module, "module"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "kind": self.kind,
            "capabilities": self.capabilities.to_dict(),
            "description": self.description,
            "module": self.module,
            "optional_extra": self.optional_extra,
        }


@dataclass(frozen=True)
class ActionSpec:
    """Declarative action metadata attached to a view or route."""

    name: str
    methods: frozenset[str] = field(default_factory=lambda: frozenset({"POST"}))
    permission: str | None = None
    input_schema: str | None = None
    response_mode: str = "html"
    workflow: str | None = None
    idempotent: bool = False
    transaction: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _validate_name(self.name, "name"))
        object.__setattr__(self, "methods", validate_methods(self.methods))
        object.__setattr__(
            self, "response_mode", validate_response_mode(self.response_mode)
        )
        for attr in ("permission", "input_schema", "workflow"):
            value = getattr(self, attr)
            if value is not None:
                object.__setattr__(self, attr, _validate_name(value, attr))

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "methods": sorted(self.methods),
            "permission": self.permission,
            "input_schema": self.input_schema,
            "response_mode": self.response_mode,
            "workflow": self.workflow,
            "idempotent": self.idempotent,
            "transaction": self.transaction,
        }


@dataclass(frozen=True)
class ViewSpec:
    """Declarative metadata projected from a viewset or component."""

    name: str
    adapter: str
    route_name: str | None = None
    methods: frozenset[str] = field(default_factory=lambda: frozenset({"GET"}))
    response_modes: frozenset[str] = field(
        default_factory=lambda: frozenset({"html"})
    )
    actions: tuple[ActionSpec, ...] = ()
    permission: str | None = None
    description: str = ""
    metadata: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _validate_name(self.name, "name"))
        object.__setattr__(self, "adapter", _validate_name(self.adapter, "adapter"))
        if self.route_name is not None:
            object.__setattr__(
                self, "route_name", _validate_name(self.route_name, "route_name")
            )
        methods = validate_methods(self.methods)
        modes = validate_response_modes(self.response_modes)
        object.__setattr__(self, "methods", methods)
        object.__setattr__(self, "response_modes", modes)
        if self.permission is not None:
            object.__setattr__(
                self, "permission", _validate_name(self.permission, "permission")
            )

        actions = tuple(self.actions)
        seen: set[str] = set()
        for action in actions:
            if not isinstance(action, ActionSpec):
                raise ContractError("actions must be ActionSpec instances")
            if action.name in seen:
                raise ContractError(f"duplicate action name: {action.name!r}")
            seen.add(action.name)
            if not action.methods <= methods:
                raise ContractError(
                    f"action {action.name!r} uses methods outside the view contract"
                )
            if action.response_mode not in modes:
                raise ContractError(
                    f"action {action.name!r} response mode is outside the view contract"
                )
        object.__setattr__(self, "actions", actions)

        plugins = {}
        for item in self.metadata:
            try:
                key, value = item
            except (TypeError, ValueError) as exc:
                raise ContractError("metadata must contain (key, value) pairs") from exc
            plugins[str(key)] = str(value)
        object.__setattr__(self, "metadata", tuple(sorted(plugins.items())))

    def get_metadata(self) -> dict[str, str]:
        return dict(self.metadata)

    def get_action(self, name: str) -> ActionSpec | None:
        for action in self.actions:
            if action.name == name:
                return action
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "adapter": self.adapter,
            "route_name": self.route_name,
            "methods": sorted(self.methods),
            "response_modes": sorted(self.response_modes),
            "actions": [action.to_dict() for action in self.actions],
            "permission": self.permission,
            "description": self.description,
            "metadata": dict(self.metadata),
        }


@runtime_checkable
class ViewAdapter(Protocol):
    """Protocol implemented by view/component/UI adapters."""

    spec: AdapterSpec

    def supports(self, target: Any) -> bool:
        """Return whether this adapter understands *target*."""
        ...

    def compile(self, target: Any) -> ViewSpec:
        """Project *target* onto an immutable :class:`ViewSpec`."""
        ...


class HandlerResolutionError(ContractError):
    """Raised when an action has no registered callable handler."""


def resolve_handler(
    handlers: Mapping[str, Any], action: ActionSpec | str
) -> Callable[..., Any]:
    """Resolve a registered callable handler for *action*.

    Only callables already present in the supplied mapping are accepted. The
    action name is never imported, evaluated, or resolved as a dotted Python
    import path.
    """
    name = action.name if isinstance(action, ActionSpec) else str(action)
    if not name or any(ch.isspace() for ch in name):
        raise HandlerResolutionError(f"invalid action handler key: {name!r}")
    if not hasattr(handlers, "get"):
        raise HandlerResolutionError("handlers must be a mapping of name -> callable")
    handler = handlers.get(name)
    if handler is None:
        raise HandlerResolutionError(f"no handler registered for action {name!r}")
    if not callable(handler):
        raise HandlerResolutionError(
            f"handler for action {name!r} is not callable: {type(handler).__name__}"
        )
    return handler


__all__ = [
    "ADAPTER_KINDS",
    "HTTP_METHODS",
    "RESPONSE_MODES",
    "ActionSpec",
    "AdapterCapabilities",
    "AdapterSpec",
    "ContractError",
    "HandlerResolutionError",
    "ViewAdapter",
    "ViewSpec",
    "resolve_handler",
    "validate_methods",
    "validate_response_mode",
    "validate_response_modes",
]
