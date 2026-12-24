"""Fluent, immutable page declaration builder.

No data source, template or registry is evaluated at declaration/import time.
``blueprint()`` produces a serializable, request-independent definition;
``compile()`` validates it against provider capabilities and returns the
deterministic execution plan.
"""

from __future__ import annotations

from typing import Any, Callable, Iterable, Mapping

from django_fusion.page.blueprint import (
    PageBlueprint,
    require_valid_blueprint,
    validate_blueprint,
)
from django_fusion.page.schemas import (
    ActionDeclaration,
    AssetSpec,
    BlueprintValidationError,
    ComponentPlacement,
    DataSourceSpec,
    NavigationItem,
    RegionSpec,
    validate_identifier,
    validate_provider_name,
)


class PageBuilder:
    """Immutable-ish fluent builder for :class:`PageBlueprint`."""

    def __init__(
        self,
        name: str,
        *,
        title: str = "",
        layout: str = "default",
        provider: str = "django",
        template: str | None = None,
        regions: Iterable[RegionSpec] | None = None,
        components: Iterable[ComponentPlacement] = (),
        data_sources: Iterable[DataSourceSpec] = (),
        actions: Iterable[ActionDeclaration] = (),
        navigation: Iterable[NavigationItem] = (),
        assets: AssetSpec | Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | Iterable[tuple[str, Any]] | None = None,
        permissions: Iterable[str] = (),
        source_bindings: Mapping[str, Any] | None = None,
    ) -> None:
        self._name = validate_identifier(name, "name")
        self._title = str(title)
        self._layout = validate_identifier(layout, "layout")
        self._provider = validate_provider_name(provider)
        self._template = template
        self._regions = tuple(regions) if regions is not None else (RegionSpec("main"),)
        self._components = tuple(components)
        self._data_sources = tuple(data_sources)
        self._actions = tuple(actions)
        self._navigation = tuple(navigation)
        if assets is None:
            self._assets = AssetSpec()
        elif isinstance(assets, AssetSpec):
            self._assets = assets
        else:
            self._assets = AssetSpec.from_dict(dict(assets))
        self._metadata = tuple(metadata.items()) if isinstance(metadata, Mapping) else tuple(metadata or ())
        self._permissions = tuple(permissions)
        self._source_bindings = dict(source_bindings or {})

    # ------------------------------------------------------------------
    # Copy helper
    # ------------------------------------------------------------------

    def _copy(self, **changes: Any) -> "PageBuilder":
        values = {
            "name": self._name,
            "title": self._title,
            "layout": self._layout,
            "provider": self._provider,
            "template": self._template,
            "regions": self._regions,
            "components": self._components,
            "data_sources": self._data_sources,
            "actions": self._actions,
            "navigation": self._navigation,
            "assets": self._assets,
            "metadata": self._metadata,
            "permissions": self._permissions,
            "source_bindings": self._source_bindings,
        }
        values.update(changes)
        return PageBuilder(**values)

    # ------------------------------------------------------------------
    # Fluent declaration methods
    # ------------------------------------------------------------------

    def title(self, value: str) -> "PageBuilder":
        return self._copy(title=value)

    def layout(self, value: str) -> "PageBuilder":
        return self._copy(layout=validate_identifier(value, "layout"))

    def provider(self, value: str) -> "PageBuilder":
        return self._copy(provider=validate_provider_name(value))

    def template(self, value: str | None) -> "PageBuilder":
        return self._copy(template=value)

    def region(
        self,
        name: str,
        *,
        kind: str = "main",
        order: int | None = None,
        optional: bool = False,
    ) -> "PageBuilder":
        existing = {region.name for region in self._regions if region.name != name}
        position = len(self._regions) if order is None else order
        region = RegionSpec(name=name, kind=kind, order=position, optional=optional)
        # Preserve ordering by order value, then name.
        raw = [item for item in self._regions if item.name != name] + [region]
        return self._copy(regions=tuple(raw))

    def component(
        self,
        name: str,
        *,
        region: str = "main",
        props: Mapping[str, Any] | Iterable[tuple[str, Any]] | None = None,
        slots: Mapping[str, str] | Iterable[tuple[str, str]] | None = None,
        order: int | None = None,
    ) -> "PageBuilder":
        placement = ComponentPlacement(
            name=name,
            region=region,
            props=props or (),
            slots=slots or (),
            order=len(self._components) if order is None else order,
        )
        return self._copy(components=(*self._components, placement))

    def data(
        self,
        name: str,
        source: str,
        *,
        fields: Iterable[str] = (),
        select_related: Iterable[str] = (),
        prefetch_related: Iterable[str] = (),
        max_rows: int = 50,
        scope_field: str | None = None,
        binding: Any | None = None,
    ) -> "PageBuilder":
        spec = DataSourceSpec(
            name=name,
            source=source,
            fields=tuple(fields),
            select_related=tuple(select_related),
            prefetch_related=tuple(prefetch_related),
            max_rows=max_rows,
            scope_field=scope_field,
        )
        bindings = dict(self._source_bindings)
        if binding is not None:
            bindings[name] = binding
        return self._copy(data_sources=(*self._data_sources, spec), source_bindings=bindings)

    def action(
        self,
        name: str,
        *,
        handler: Callable[..., Any] | str | None = None,
        permission: str | None = None,
        confirmation: str | None = None,
        methods: Iterable[str] = ("POST",),
        idempotent: bool = False,
        label: str = "",
        style: str = "default",
    ) -> "PageBuilder":
        handler_ref = handler if isinstance(handler, str) else (
            f"{handler.__module__}.{handler.__qualname__}" if callable(handler) else None
        )
        # Keep the callable in a separate runtime binding rather than the
        # serializable blueprint; handler names are metadata only.
        binding_key = f"action:{name}"
        bindings = dict(self._source_bindings)
        if callable(handler):
            bindings[binding_key] = handler
        declaration = ActionDeclaration(
            name=name,
            label=label,
            permission=permission,
            methods=frozenset(methods),
            confirmation=confirmation,
            idempotent=idempotent,
            handler=handler_ref,
            style=style,
        )
        return self._copy(actions=(*self._actions, declaration), source_bindings=bindings)

    def navigation(
        self,
        label: str,
        href: str,
        *,
        children: Iterable[NavigationItem | Mapping[str, Any]] = (),
        visible: bool = True,
    ) -> "PageBuilder":
        normalized = tuple(
            child if isinstance(child, NavigationItem) else NavigationItem.from_dict(child)
            for child in children
        )
        item = NavigationItem(label=label, href=href, children=normalized, visible=visible)
        return self._copy(navigation=(*self._navigation, item))

    def assets(self, *stacks: str, layout: str | None = None) -> "PageBuilder":
        current = self._assets.stacks
        merged = (*current, *stacks)
        spec = AssetSpec(stacks=merged, layout=layout if layout is not None else self._assets.layout)
        return self._copy(assets=spec)

    def asset_layout(self, layout: str) -> "PageBuilder":
        return self._copy(assets=AssetSpec(stacks=self._assets.stacks, layout=layout))

    def meta(self, key: str, value: Any) -> "PageBuilder":
        merged = dict(self._metadata)
        merged[str(key)] = str(value)
        return self._copy(metadata=merged)

    def metadata(self, **values: Any) -> "PageBuilder":
        builder = self
        for key, value in values.items():
            builder = builder.meta(key, value)
        return builder

    def permission(self, *permissions: str) -> "PageBuilder":
        return self._copy(permissions=(*self._permissions, *permissions))

    # ------------------------------------------------------------------
    # Compilation
    # ------------------------------------------------------------------

    def blueprint(self) -> PageBlueprint:
        """Build the canonical immutable blueprint."""
        return PageBlueprint(
            name=self._name,
            title=self._title,
            layout=self._layout,
            provider=self._provider,
            template=self._template,
            regions=self._regions,
            components=self._components,
            data_sources=self._data_sources,
            actions=self._actions,
            navigation=self._navigation,
            assets=self._assets,
            metadata=self._metadata,
            permissions=self._permissions,
        )

    def compile(self, *, registry: Any | None = None) -> Any:
        """Validate provider/blueprint and return a deterministic plan."""
        from django_fusion.page.composer import compile_page
        from django_fusion.page.renderer import get_provider

        blueprint = self.blueprint()
        provider = get_provider(blueprint.provider)
        errors = validate_blueprint(blueprint, registry=registry, provider=provider)
        if errors:
            raise BlueprintValidationError(errors)
        plan = compile_page(blueprint)
        return plan.with_bindings(self._source_bindings)

    def as_view(self, *, registry: Any | None = None) -> Any:
        """Return a Django view callable that renders this page."""
        from django_fusion.page.view import PageView

        plan = self.compile(registry=registry)
        return PageView.as_view(plan=plan)
