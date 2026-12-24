"""Deterministic page composition compiler."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Iterable, Mapping

from django_fusion.page.blueprint import (
    PageBlueprint,
    require_valid_blueprint,
    validate_blueprint,
)
from django_fusion.page.schemas import BlueprintValidationError


@dataclass(frozen=True)
class ExecutionPlan:
    """Request-independent plan derived from a validated blueprint."""

    blueprint: PageBlueprint
    provider: str
    layout: str
    component_names: tuple[str, ...]
    data_source_names: tuple[str, ...]
    action_names: tuple[str, ...]
    navigation: tuple[Any, ...]
    asset_stacks: tuple[str, ...]
    bindings: tuple[tuple[str, Any], ...] = ()

    def with_bindings(self, bindings: Mapping[str, Any] | None) -> "ExecutionPlan":
        if not bindings:
            return self
        return replace(self, bindings=tuple(sorted(bindings.items(), key=lambda item: item[0])))

    def bindings_dict(self) -> dict[str, Any]:
        return dict(self.bindings)

    def to_dict(self) -> dict[str, Any]:
        payload = self.blueprint.to_dict()
        payload["plan"] = {
            "provider": self.provider,
            "layout": self.layout,
            "components": list(self.component_names),
            "data_sources": list(self.data_source_names),
            "actions": list(self.action_names),
            "asset_stacks": list(self.asset_stacks),
        }
        return payload


def compile_page(blueprint: PageBlueprint, *, registry: Any | None = None) -> ExecutionPlan:
    """Compile a blueprint to its canonical execution plan."""
    if not isinstance(blueprint, PageBlueprint):
        raise TypeError("compile_page expects a PageBlueprint")
    errors = validate_blueprint(blueprint, registry=registry)
    if errors:
        raise BlueprintValidationError(errors)
    return ExecutionPlan(
        blueprint=blueprint,
        provider=blueprint.provider,
        layout=blueprint.layout,
        component_names=tuple(component.name for component in blueprint.components),
        data_source_names=tuple(source.name for source in blueprint.data_sources),
        action_names=tuple(action.name for action in blueprint.actions),
        navigation=blueprint.navigation,
        asset_stacks=blueprint.assets.stacks,
    )


def compose_page(declaration: Any, *, registry: Any | None = None) -> PageBlueprint:
    """Normalize a builder/blueprint/mapping declaration into a blueprint."""
    from django_fusion.page.builder import PageBuilder

    if isinstance(declaration, PageBlueprint):
        blueprint = declaration
    elif isinstance(declaration, PageBuilder):
        blueprint = declaration.blueprint()
    elif isinstance(declaration, Mapping):
        blueprint = PageBlueprint.from_dict(declaration)
    else:
        raise TypeError(
            "compose_page expects a PageBlueprint, PageBuilder or mapping"
        )
    return require_valid_blueprint(blueprint, registry=registry)


class PageComposer:
    """Small stateful facade over deterministic composition."""

    def __init__(self, *, registry: Any | None = None) -> None:
        self.registry = registry

    def blueprint(self, declaration: Any) -> PageBlueprint:
        return compose_page(declaration, registry=self.registry)

    def compile(self, declaration: Any) -> ExecutionPlan:
        blueprint = self.blueprint(declaration)
        from django_fusion.page.renderer import get_provider

        provider = get_provider(blueprint.provider)
        errors = validate_blueprint(blueprint, registry=self.registry, provider=provider)
        if errors:
            raise BlueprintValidationError(errors)
        return compile_page(blueprint)

    def compose(self, declarations: Iterable[Any]) -> list[PageBlueprint]:
        return [self.blueprint(item) for item in declarations]


__all__ = ["ExecutionPlan", "PageComposer", "compile_page", "compose_page"]
