"""Serializable, strictly validated schema records for page blueprints."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping

from django_fusion.routes.contracts import ContractError, validate_methods

_IDENTIFIER_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")
_FIELD_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_PROVIDER_RE = re.compile(r"^[a-z][a-z0-9_-]*$")
_STACK_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class BlueprintValidationError(ContractError):
    """Raised when blueprint data is malformed or violates a contract."""

    def __init__(self, errors: str | list[str] | tuple[str, ...]) -> None:
        if isinstance(errors, str):
            self.errors = (errors,)
        else:
            self.errors = tuple(str(item) for item in errors)
        super().__init__("; ".join(self.errors) or "invalid blueprint")


def _check_unknown(data: Mapping[str, Any], allowed: set[str], owner: str) -> None:
    unknown = set(data) - allowed
    if unknown:
        raise BlueprintValidationError(
            f"{owner} has unknown key(s): {', '.join(sorted(unknown))}"
        )


def validate_identifier(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BlueprintValidationError(f"{field_name} must be a non-empty string")
    text = value.strip()
    if not _IDENTIFIER_RE.match(text):
        raise BlueprintValidationError(f"{field_name} is not a valid identifier: {value!r}")
    return text


def validate_field_name(value: Any, field_name: str = "field") -> str:
    if not isinstance(value, str) or not value.strip():
        raise BlueprintValidationError(f"{field_name} must be a non-empty string")
    text = value.strip()
    if not _FIELD_RE.match(text):
        raise BlueprintValidationError(f"{field_name} is not a valid field name: {value!r}")
    return text


def validate_provider_name(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BlueprintValidationError("provider must be a non-empty string")
    text = value.strip().lower()
    if not _PROVIDER_RE.match(text):
        raise BlueprintValidationError(f"invalid provider name: {value!r}")
    return text


def _string_tuple(value: Any, field_name: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, (str, bytes)) or not hasattr(value, "__iter__"):
        raise BlueprintValidationError(f"{field_name} must be an iterable of strings")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise BlueprintValidationError(f"{field_name} entries must be non-empty strings")
        result.append(item.strip())
    return tuple(result)


def _field_tuple(value: Any, field_name: str) -> tuple[str, ...]:
    return tuple(validate_field_name(item, field_name) for item in _string_tuple(value, field_name))


def _pairs(value: Any, field_name: str, *, stringify: bool = True) -> tuple[tuple[str, Any], ...]:
    if value is None:
        return ()
    if isinstance(value, Mapping):
        items = value.items()
    else:
        items = value
    merged: dict[str, Any] = {}
    try:
        for key, item in items:
            text_key = str(key).strip()
            if not text_key:
                raise BlueprintValidationError(f"{field_name} keys must be non-empty")
            merged[text_key] = str(item) if stringify else item
    except (TypeError, ValueError) as exc:
        raise BlueprintValidationError(f"{field_name} must contain (key, value) pairs") from exc
    return tuple(sorted(merged.items()))


def _validate_stack_name(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise BlueprintValidationError("asset stack names must be non-empty strings")
    text = name.strip()
    if not _STACK_RE.match(text) or ".." in text:
        raise BlueprintValidationError(f"unsafe asset stack name: {name!r}")
    return text


def freeze_value(value: Any) -> Any:
    """Freeze JSON-like values so descriptor props remain hashable/immutable."""
    if isinstance(value, Mapping):
        return tuple(
            (str(key), freeze_value(item))
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        )
    if isinstance(value, (list, tuple)):
        return tuple(freeze_value(item) for item in value)
    if isinstance(value, (str, int, float, bool, type(None))):
        return value
    return str(value)


def thaw_value(value: Any) -> Any:
    """Convert a frozen value back into plain JSON-serializable data."""
    if isinstance(value, tuple):
        if value and all(
            isinstance(item, tuple) and len(item) == 2 and isinstance(item[0], str)
            for item in value
        ):
            return {key: thaw_value(item) for key, item in value}
        return [thaw_value(item) for item in value]
    return value


@dataclass(frozen=True)
class RegionSpec:
    """Named layout region inside a page."""

    name: str
    kind: str = "main"
    order: int = 0
    optional: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", validate_identifier(self.name, "region.name"))
        object.__setattr__(self, "kind", validate_identifier(self.kind, "region.kind"))
        if isinstance(self.order, bool) or not isinstance(self.order, int):
            raise BlueprintValidationError("region.order must be an integer")
        if not isinstance(self.optional, bool):
            raise BlueprintValidationError("region.optional must be a boolean")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "order": self.order,
            "optional": self.optional,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RegionSpec":
        if not isinstance(data, Mapping):
            raise BlueprintValidationError("region must be a mapping")
        _check_unknown(data, {"name", "kind", "order", "optional"}, "region")
        return cls(**dict(data))


@dataclass(frozen=True)
class ComponentPlacement:
    """One component reference placed into a region."""

    name: str
    region: str = "main"
    props: tuple[tuple[str, Any], ...] = ()
    slots: tuple[tuple[str, str], ...] = ()
    order: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", validate_identifier(self.name, "component.name"))
        object.__setattr__(self, "region", validate_identifier(self.region, "component.region"))
        if isinstance(self.order, bool) or not isinstance(self.order, int):
            raise BlueprintValidationError("component.order must be an integer")
        raw_props = self.props
        if isinstance(raw_props, Mapping):
            frozen_props = freeze_value(raw_props)
        elif isinstance(raw_props, (tuple, list)):
            frozen_props = tuple(
                sorted(
                    ((str(pair[0]), freeze_value(pair[1])) for pair in raw_props),
                    key=lambda pair: pair[0],
                )
            )
        elif raw_props is None:
            frozen_props = ()
        else:
            raise BlueprintValidationError("component.props must be a mapping or pairs")
        object.__setattr__(self, "props", frozen_props)
        object.__setattr__(self, "slots", _pairs(self.slots, "component.slots"))

    def props_dict(self) -> dict[str, Any]:
        return {key: thaw_value(value) for key, value in self.props}

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "region": self.region,
            "props": self.props_dict(),
            "slots": dict(self.slots),
            "order": self.order,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ComponentPlacement":
        if not isinstance(data, Mapping):
            raise BlueprintValidationError("component placement must be a mapping")
        _check_unknown(
            data, {"name", "region", "props", "slots", "order"}, "component placement"
        )
        return cls(**dict(data))


@dataclass(frozen=True)
class DataSourceSpec:
    """Declarative description of a request-scoped data source."""

    name: str
    source: str
    fields: tuple[str, ...] = ()
    select_related: tuple[str, ...] = ()
    prefetch_related: tuple[str, ...] = ()
    max_rows: int = 50
    scope_field: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", validate_identifier(self.name, "data_source.name"))
        object.__setattr__(self, "source", validate_identifier(self.source, "data_source.source"))
        object.__setattr__(self, "fields", _field_tuple(self.fields, "data_source.fields"))
        object.__setattr__(
            self,
            "select_related",
            _string_tuple(self.select_related, "data_source.select_related"),
        )
        object.__setattr__(
            self,
            "prefetch_related",
            _string_tuple(self.prefetch_related, "data_source.prefetch_related"),
        )
        if isinstance(self.max_rows, bool) or not isinstance(self.max_rows, int):
            raise BlueprintValidationError("data_source.max_rows must be an integer")
        if not 1 <= self.max_rows <= 500:
            raise BlueprintValidationError("data_source.max_rows must be between 1 and 500")
        if self.scope_field is not None:
            object.__setattr__(
                self, "scope_field", validate_field_name(self.scope_field, "data_source.scope_field")
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "source": self.source,
            "fields": list(self.fields),
            "select_related": list(self.select_related),
            "prefetch_related": list(self.prefetch_related),
            "max_rows": self.max_rows,
            "scope_field": self.scope_field,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DataSourceSpec":
        if not isinstance(data, Mapping):
            raise BlueprintValidationError("data source must be a mapping")
        _check_unknown(
            data,
            {
                "name",
                "source",
                "fields",
                "select_related",
                "prefetch_related",
                "max_rows",
                "scope_field",
            },
            "data source",
        )
        return cls(**dict(data))


@dataclass(frozen=True)
class ActionDeclaration:
    """Serializable action metadata attached to a page or resource."""

    name: str
    label: str = ""
    permission: str | None = None
    methods: frozenset[str] = field(default_factory=lambda: frozenset({"POST"}))
    confirmation: str | None = None
    idempotent: bool = False
    handler: str | None = None
    style: str = "default"

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", validate_identifier(self.name, "action.name"))
        object.__setattr__(self, "methods", validate_methods(self.methods))
        for attr in ("permission", "confirmation", "handler", "label", "style"):
            value = getattr(self, attr)
            if value is not None:
                if not isinstance(value, str):
                    raise BlueprintValidationError(f"action.{attr} must be a string")
                if attr in {"permission", "handler"} and not value.strip():
                    raise BlueprintValidationError(f"action.{attr} must be non-empty when set")
        if not isinstance(self.idempotent, bool):
            raise BlueprintValidationError("action.idempotent must be a boolean")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "permission": self.permission,
            "methods": sorted(self.methods),
            "confirmation": self.confirmation,
            "idempotent": self.idempotent,
            "handler": self.handler,
            "style": self.style,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ActionDeclaration":
        if not isinstance(data, Mapping):
            raise BlueprintValidationError("action must be a mapping")
        _check_unknown(
            data,
            {
                "name",
                "label",
                "permission",
                "methods",
                "confirmation",
                "idempotent",
                "handler",
                "style",
            },
            "action",
        )
        return cls(**dict(data))


@dataclass(frozen=True)
class NavigationItem:
    """Static page navigation item, optionally with nested children."""

    label: str
    href: str
    children: tuple["NavigationItem", ...] = ()
    visible: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.label, str) or not self.label.strip():
            raise BlueprintValidationError("navigation.label must be a non-empty string")
        if not isinstance(self.href, str) or not self.href.strip():
            raise BlueprintValidationError("navigation.href must be a non-empty string")
        if any(ch in self.href for ch in ("\n", "\r", "\x00")):
            raise BlueprintValidationError("navigation.href contains control characters")
        if self.href.strip().lower().startswith("javascript:"):
            raise BlueprintValidationError("navigation.href must not use javascript: URLs")
        if not isinstance(self.visible, bool):
            raise BlueprintValidationError("navigation.visible must be a boolean")
        children = tuple(self.children)
        for child in children:
            if not isinstance(child, NavigationItem):
                raise BlueprintValidationError("navigation.children must contain NavigationItem")
        object.__setattr__(self, "children", children)

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "href": self.href,
            "children": [child.to_dict() for child in self.children],
            "visible": self.visible,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "NavigationItem":
        if not isinstance(data, Mapping):
            raise BlueprintValidationError("navigation item must be a mapping")
        _check_unknown(data, {"label", "href", "children", "visible"}, "navigation item")
        raw = dict(data)
        if "children" in raw:
            children = raw["children"]
            if not isinstance(children, (list, tuple)):
                raise BlueprintValidationError("navigation.children must be a list")
            raw["children"] = tuple(cls.from_dict(item) for item in children)
        return cls(**raw)


@dataclass(frozen=True)
class AssetSpec:
    """Named asset stacks selected by a page."""

    stacks: tuple[str, ...] = ()
    layout: str | None = None

    def __post_init__(self) -> None:
        stacks = tuple(_validate_stack_name(item) for item in _string_tuple(self.stacks, "assets.stacks"))
        # Preserve first occurrence while de-duplicating.
        deduped: list[str] = []
        for item in stacks:
            if item not in deduped:
                deduped.append(item)
        object.__setattr__(self, "stacks", tuple(deduped))
        if self.layout is not None:
            object.__setattr__(
                self, "layout", validate_identifier(self.layout, "assets.layout")
            )

    def to_dict(self) -> dict[str, Any]:
        return {"stacks": list(self.stacks), "layout": self.layout}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AssetSpec":
        if not isinstance(data, Mapping):
            raise BlueprintValidationError("assets must be a mapping")
        _check_unknown(data, {"stacks", "layout"}, "assets")
        return cls(**dict(data))


__all__ = [
    "ActionDeclaration",
    "AssetSpec",
    "BlueprintValidationError",
    "ComponentPlacement",
    "DataSourceSpec",
    "NavigationItem",
    "RegionSpec",
    "freeze_value",
    "thaw_value",
    "validate_field_name",
    "validate_identifier",
    "validate_provider_name",
]
