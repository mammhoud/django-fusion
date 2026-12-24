"""Immutable, serializable page blueprint definition and validation."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Mapping

from django_fusion.page.schemas import (
    ActionDeclaration,
    AssetSpec,
    BlueprintValidationError,
    ComponentPlacement,
    DataSourceSpec,
    NavigationItem,
    RegionSpec,
    validate_field_name,
    validate_identifier,
    validate_provider_name,
)

_SCHEMA_VERSION = "1"
_DEFAULT_REGION = RegionSpec(name="main", kind="main", order=0)
_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")


def _string_metadata(value: Any) -> tuple[tuple[str, str], ...]:
    if value is None:
        return ()
    if isinstance(value, Mapping):
        items = value.items()
    else:
        items = value
    result: dict[str, str] = {}
    try:
        for key, item in items:
            text_key = str(key).strip()
            if not text_key:
                raise BlueprintValidationError("metadata keys must be non-empty")
            result[text_key] = str(item)
    except (TypeError, ValueError) as exc:
        raise BlueprintValidationError("metadata must contain (key, value) pairs") from exc
    return tuple(sorted(result.items()))


@dataclass(frozen=True)
class PageBlueprint:
    """Canonical page definition independent of request state."""

    name: str
    title: str = ""
    version: str = _SCHEMA_VERSION
    layout: str = "default"
    provider: str = "django"
    template: str | None = None
    regions: tuple[RegionSpec, ...] = (_DEFAULT_REGION,)
    components: tuple[ComponentPlacement, ...] = ()
    data_sources: tuple[DataSourceSpec, ...] = ()
    actions: tuple[ActionDeclaration, ...] = ()
    navigation: tuple[NavigationItem, ...] = ()
    assets: AssetSpec = field(default_factory=AssetSpec)
    metadata: tuple[tuple[str, str], ...] = ()
    permissions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", validate_identifier(self.name, "name"))
        if not isinstance(self.title, str):
            raise BlueprintValidationError("title must be a string")
        if not isinstance(self.version, str) or not self.version.strip():
            raise BlueprintValidationError("version must be a non-empty string")
        object.__setattr__(self, "version", self.version.strip())
        object.__setattr__(self, "layout", validate_identifier(self.layout, "layout"))
        object.__setattr__(self, "provider", validate_provider_name(self.provider))
        if self.template is not None:
            if not isinstance(self.template, str) or not self.template.strip():
                raise BlueprintValidationError("template must be a non-empty string or None")
            if ".." in self.template or "\\" in self.template:
                raise BlueprintValidationError("template must be a safe relative template name")
            object.__setattr__(self, "template", self.template.strip())

        regions = tuple(self.regions)
        if not regions:
            raise BlueprintValidationError("at least one region is required")
        for region in regions:
            if not isinstance(region, RegionSpec):
                raise BlueprintValidationError("regions must contain RegionSpec instances")
        region_names = [region.name for region in regions]
        duplicates = sorted({name for name in region_names if region_names.count(name) > 1})
        if duplicates:
            raise BlueprintValidationError(
                f"duplicate region name(s): {', '.join(duplicates)}"
            )
        object.__setattr__(
            self, "regions", tuple(sorted(regions, key=lambda region: (region.order, region.name)))
        )
        region_set = {region.name for region in regions}

        components = tuple(self.components)
        seen_components: set[str] = set()
        for component in components:
            if not isinstance(component, ComponentPlacement):
                raise BlueprintValidationError("components must contain ComponentPlacement instances")
            if component.name in seen_components:
                raise BlueprintValidationError(
                    f"duplicate component placement: {component.name!r}"
                )
            seen_components.add(component.name)
            if component.region not in region_set:
                raise BlueprintValidationError(
                    f"component {component.name!r} targets unknown region {component.region!r}"
                )
        region_order = {
            region.name: (region.order, region.name) for region in self.regions
        }
        object.__setattr__(
            self,
            "components",
            tuple(
                sorted(
                    components,
                    key=lambda item: (
                        region_order[item.region][0],
                        item.order,
                        item.name,
                    ),
                )
            ),
        )

        data_sources = tuple(self.data_sources)
        seen_sources: set[str] = set()
        for source in data_sources:
            if not isinstance(source, DataSourceSpec):
                raise BlueprintValidationError("data_sources must contain DataSourceSpec instances")
            if source.name in seen_sources:
                raise BlueprintValidationError(f"duplicate data source: {source.name!r}")
            seen_sources.add(source.name)
        object.__setattr__(self, "data_sources", tuple(sorted(data_sources, key=lambda s: s.name)))

        actions = tuple(self.actions)
        seen_actions: set[str] = set()
        for action in actions:
            if not isinstance(action, ActionDeclaration):
                raise BlueprintValidationError("actions must contain ActionDeclaration instances")
            if action.name in seen_actions:
                raise BlueprintValidationError(f"duplicate action: {action.name!r}")
            seen_actions.add(action.name)
        object.__setattr__(self, "actions", tuple(sorted(actions, key=lambda a: a.name)))

        navigation = tuple(self.navigation)
        seen_nav: set[tuple[str, str]] = set()
        for item in navigation:
            if not isinstance(item, NavigationItem):
                raise BlueprintValidationError("navigation must contain NavigationItem instances")
            key = (item.label, item.href)
            if key in seen_nav:
                raise BlueprintValidationError(
                    f"duplicate navigation item: {item.label!r} -> {item.href!r}"
                )
            seen_nav.add(key)
        object.__setattr__(self, "navigation", navigation)

        if isinstance(self.assets, Mapping):
            object.__setattr__(self, "assets", AssetSpec.from_dict(self.assets))
        elif not isinstance(self.assets, AssetSpec):
            raise BlueprintValidationError("assets must be an AssetSpec")
        object.__setattr__(self, "metadata", _string_metadata(self.metadata))

        permissions = self.permissions
        if isinstance(permissions, str):
            permissions = (permissions,)
        normalized_perms = []
        for permission in tuple(permissions):
            if not isinstance(permission, str) or not permission.strip():
                raise BlueprintValidationError("permissions must contain non-empty strings")
            normalized_perms.append(permission.strip())
        object.__setattr__(self, "permissions", tuple(sorted(set(normalized_perms))))

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "name": self.name,
            "title": self.title,
            "layout": self.layout,
            "provider": self.provider,
            "template": self.template,
            "regions": [region.to_dict() for region in self.regions],
            "components": [component.to_dict() for component in self.components],
            "data_sources": [source.to_dict() for source in self.data_sources],
            "actions": [action.to_dict() for action in self.actions],
            "navigation": [item.to_dict() for item in self.navigation],
            "assets": self.assets.to_dict(),
            "metadata": dict(self.metadata),
            "permissions": list(self.permissions),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PageBlueprint":
        if not isinstance(data, Mapping):
            raise BlueprintValidationError("page blueprint must be a mapping")
        allowed = {
            "version",
            "name",
            "title",
            "layout",
            "provider",
            "template",
            "regions",
            "components",
            "data_sources",
            "actions",
            "navigation",
            "assets",
            "metadata",
            "permissions",
        }
        unknown = set(data) - allowed
        if unknown:
            raise BlueprintValidationError(
                f"page blueprint has unknown key(s): {', '.join(sorted(unknown))}"
            )
        if "name" not in data:
            raise BlueprintValidationError("page blueprint requires a name")
        raw = dict(data)
        raw["regions"] = tuple(RegionSpec.from_dict(item) for item in raw.get("regions", ()))
        if not raw["regions"]:
            raw["regions"] = (_DEFAULT_REGION,)
        raw["components"] = tuple(
            ComponentPlacement.from_dict(item) for item in raw.get("components", ())
        )
        raw["data_sources"] = tuple(
            DataSourceSpec.from_dict(item) for item in raw.get("data_sources", ())
        )
        raw["actions"] = tuple(
            ActionDeclaration.from_dict(item) for item in raw.get("actions", ())
        )
        raw["navigation"] = tuple(
            NavigationItem.from_dict(item) for item in raw.get("navigation", ())
        )
        if "assets" in raw:
            raw["assets"] = AssetSpec.from_dict(raw["assets"])
        return cls(**raw)

    @classmethod
    def from_json(cls, payload: str) -> "PageBlueprint":
        try:
            data = json.loads(payload)
        except (TypeError, ValueError) as exc:
            raise BlueprintValidationError(f"invalid blueprint JSON: {exc}") from exc
        return cls.from_dict(data)

    def metadata_dict(self) -> dict[str, str]:
        return dict(self.metadata)

    def region_names(self) -> list[str]:
        return [region.name for region in self.regions]

    def component_names(self) -> list[str]:
        return [component.name for component in self.components]


def validate_blueprint(
    blueprint: PageBlueprint,
    *,
    registry: Any | None = None,
    provider: Any | None = None,
) -> list[str]:
    """Validate *blueprint* against registries/providers.

    Returns a list of human-readable errors (empty when valid).  Raises
    :class:`TypeError` for non-blueprint input so callers cannot silently
    validate arbitrary mappings.
    """
    if not isinstance(blueprint, PageBlueprint):
        raise TypeError("validate_blueprint expects a PageBlueprint instance")
    errors: list[str] = []

    if registry is not None:
        descriptor_for = getattr(registry, "descriptor", None)
        for component in blueprint.components:
            descriptor = None
            if callable(descriptor_for):
                descriptor = descriptor_for(component.name)
            if descriptor is None:
                errors.append(f"component not registered: {component.name}")
                continue
            provider_support = getattr(descriptor, "supports", None)
            if callable(provider_support) and not provider_support(blueprint.provider):
                errors.append(
                    f"component {component.name!r} does not support provider "
                    f"{blueprint.provider!r}"
                )

    if provider is not None:
        provider_name = getattr(provider, "name", None)
        if provider_name is not None and provider_name != blueprint.provider:
            errors.append(
                f"provider mismatch: blueprint requests {blueprint.provider!r}, "
                f"got {provider_name!r}"
            )
        capabilities = getattr(provider, "capabilities", None)
        if capabilities is not None:
            required_mode = "json" if blueprint.provider == "json" else "html"
            if not capabilities.supports(response_mode=required_mode):
                errors.append(
                    f"provider {blueprint.provider!r} does not support response mode "
                    f"{required_mode!r}"
                )
            if blueprint.actions and not capabilities.supports(feature="actions"):
                errors.append(
                    f"provider {blueprint.provider!r} does not support actions"
                )
            if blueprint.data_sources and not capabilities.supports(feature="data"):
                errors.append(
                    f"provider {blueprint.provider!r} does not support data sources"
                )

    return errors


def require_valid_blueprint(
    blueprint: PageBlueprint,
    *,
    registry: Any | None = None,
    provider: Any | None = None,
) -> PageBlueprint:
    errors = validate_blueprint(blueprint, registry=registry, provider=provider)
    if errors:
        raise BlueprintValidationError(errors)
    return blueprint


__all__ = [
    "PageBlueprint",
    "require_valid_blueprint",
    "validate_blueprint",
]
