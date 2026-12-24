"""Stable immutable descriptors for page composition primitives.

Descriptors describe *what* a component/fragment provides without owning the
underlying registry storage.  Existing component and fragment registries keep
their specialized registration, discovery and resolution semantics; adapters
project their entries onto these immutable records for validation and
documentation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping

from django_fusion.routes.contracts import ContractError

DESCRIPTOR_KINDS: frozenset[str] = frozenset({"component", "fragment", "include"})
DESCRIPTOR_LIFECYCLES: frozenset[str] = frozenset({"active", "experimental", "deprecated"})
KNOWN_PROVIDERS: frozenset[str] = frozenset({"django", "htmx", "unpoly", "json", "wagtail"})

_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")


class DescriptorError(ContractError):
    """Raised when a component/page descriptor is malformed."""


def validate_descriptor_name(value: Any, field_name: str = "name") -> str:
    if not isinstance(value, str) or not value.strip():
        raise DescriptorError(f"{field_name} must be a non-empty string")
    normalized = value.strip()
    if not _NAME_RE.match(normalized):
        raise DescriptorError(
            f"{field_name} must start with a letter and contain only "
            f"letters, digits, '.', '_' or '-': {value!r}"
        )
    return normalized


def _string_tuple(value: Any, field_name: str) -> tuple[str, ...]:
    if isinstance(value, (str, bytes)) or not hasattr(value, "__iter__"):
        raise DescriptorError(f"{field_name} must be an iterable of strings")
    result: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise DescriptorError(f"{field_name} entries must be non-empty strings")
        text = item.strip()
        if text in seen:
            raise DescriptorError(f"duplicate {field_name} entry: {text!r}")
        seen.add(text)
        result.append(text)
    return tuple(result)


def _freeze_metadata(metadata: Any) -> tuple[tuple[str, str], ...]:
    if metadata is None:
        return ()
    if isinstance(metadata, Mapping):
        items = metadata.items()
    else:
        items = metadata
    frozen: dict[str, str] = {}
    try:
        for key, value in items:
            text_key = str(key).strip()
            if not text_key:
                raise DescriptorError("metadata keys must be non-empty")
            frozen[text_key] = str(value)
    except (TypeError, ValueError) as exc:
        raise DescriptorError("metadata must contain (key, value) pairs") from exc
    return tuple(sorted(frozen.items()))


@dataclass(frozen=True)
class ComponentDescriptor:
    """Immutable description of one renderable component/fragment."""

    name: str
    kind: str = "component"
    template: str | None = None
    props: tuple[str, ...] = ()
    schema: tuple[tuple[str, str], ...] = ()
    slots: tuple[str, ...] = ()
    providers: tuple[str, ...] = ("django",)
    assets: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    lifecycle: str = "active"
    metadata: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", validate_descriptor_name(self.name, "name"))
        kind = str(self.kind).strip().lower()
        if kind not in DESCRIPTOR_KINDS:
            raise DescriptorError(f"unsupported component kind: {self.kind!r}")
        object.__setattr__(self, "kind", kind)
        if self.template is not None:
            if not isinstance(self.template, str) or not self.template.strip():
                raise DescriptorError("template must be a non-empty string or None")
            if ".." in self.template or "\\" in self.template:
                raise DescriptorError("template must be a safe relative template name")
            object.__setattr__(self, "template", self.template.strip())

        object.__setattr__(self, "props", _string_tuple(self.props, "props"))
        object.__setattr__(self, "slots", _string_tuple(self.slots, "slots"))
        object.__setattr__(self, "assets", _string_tuple(self.assets, "assets"))
        object.__setattr__(
            self, "permissions", _string_tuple(self.permissions, "permissions")
        )

        providers = _string_tuple(self.providers, "providers")
        if not providers:
            raise DescriptorError("providers must declare at least one provider")
        unknown = [item for item in providers if item not in KNOWN_PROVIDERS]
        if unknown:
            raise DescriptorError(
                f"unsupported provider(s): {', '.join(sorted(unknown))}"
            )
        object.__setattr__(self, "providers", providers)

        lifecycle = str(self.lifecycle).strip().lower()
        if lifecycle not in DESCRIPTOR_LIFECYCLES:
            raise DescriptorError(f"unsupported lifecycle: {self.lifecycle!r}")
        object.__setattr__(self, "lifecycle", lifecycle)

        if self.schema and not isinstance(self.schema, Mapping):
            try:
                object.__setattr__(self, "schema", tuple(self.schema))
            except TypeError as exc:  # pragma: no cover - defensive
                raise DescriptorError("schema must contain (field, type) pairs") from exc
        schema_items: dict[str, str] = {}
        try:
            for key, value in dict(self.schema).items():
                text_key = str(key).strip()
                if not text_key:
                    raise DescriptorError("schema field names must be non-empty")
                schema_items[text_key] = str(value)
        except (TypeError, ValueError) as exc:
            raise DescriptorError("schema must contain (field, type) pairs") from exc
        object.__setattr__(self, "schema", tuple(sorted(schema_items.items())))
        object.__setattr__(self, "metadata", _freeze_metadata(self.metadata))

    def supports(self, provider: str) -> bool:
        return provider in self.providers

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "template": self.template,
            "props": list(self.props),
            "schema": dict(self.schema),
            "slots": list(self.slots),
            "providers": list(self.providers),
            "assets": list(self.assets),
            "permissions": list(self.permissions),
            "lifecycle": self.lifecycle,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ComponentDescriptor":
        if not isinstance(data, Mapping):
            raise DescriptorError("descriptor data must be a mapping")
        allowed = {
            "name",
            "kind",
            "template",
            "props",
            "schema",
            "slots",
            "providers",
            "assets",
            "permissions",
            "lifecycle",
            "metadata",
        }
        unknown = set(data) - allowed
        if unknown:
            raise DescriptorError(
                f"unknown descriptor key(s): {', '.join(sorted(unknown))}"
            )
        return cls(**dict(data))


__all__ = [
    "DESCRIPTOR_KINDS",
    "DESCRIPTOR_LIFECYCLES",
    "KNOWN_PROVIDERS",
    "ComponentDescriptor",
    "DescriptorError",
    "validate_descriptor_name",
]
