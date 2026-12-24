"""Request-scoped, bounded data-source resolution.

Declarations never evaluate querysets, call services or import handlers at
import/declaration time.  Resolution is explicit, tenant scope is applied
before pagination, relation loading is opt-in, and serialization requires an
explicit field allowlist or serializer.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Callable, Iterable, Mapping
from uuid import UUID

from django_fusion.routes.contracts import ContractError

HARD_MAX_ROWS = 500
DEFAULT_MAX_ROWS = 50


class DataSourceError(ContractError):
    """Raised for invalid or unsafe data-source access."""


def _is_queryset(value: Any) -> bool:
    return (
        hasattr(value, "model")
        and hasattr(value, "filter")
        and hasattr(value, "order_by")
        and hasattr(value, "values")
    )


def _json_scalar(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return str(value)
    if isinstance(value, UUID):
        return str(value)
    if hasattr(value, "pk"):
        return value.pk
    if isinstance(value, Mapping):
        return {str(key): _json_scalar(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_json_scalar(item) for item in value]
    return str(value)


def serialize_row(obj: Any, fields: Iterable[str]) -> dict[str, Any]:
    """Serialize *obj* using only the explicit field allowlist."""
    row: dict[str, Any] = {}
    for name in fields:
        if not isinstance(name, str) or not name:
            raise DataSourceError("serialization fields must be non-empty strings")
        if isinstance(obj, Mapping):
            value = obj.get(name)
        else:
            value = getattr(obj, name, None)
        row[name] = _json_scalar(value)
    return row


@dataclass(frozen=True)
class DataSourceRegistration:
    """Runtime binding for one declarative data source."""

    name: str
    source: Any
    fields: tuple[str, ...] = ()
    select_related: tuple[str, ...] = ()
    prefetch_related: tuple[str, ...] = ()
    max_rows: int = DEFAULT_MAX_ROWS
    scope_field: str | None = None
    scope: Callable[..., Any] | None = None
    serializer: Callable[[Any], Mapping[str, Any]] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise DataSourceError("data source name must be non-empty")
        if self.source is None:
            raise DataSourceError(f"data source {self.name!r} has no source")
        fields = tuple(str(item) for item in self.fields)
        seen: set[str] = set()
        for item in fields:
            if not item or item.startswith("_") or "." in item:
                raise DataSourceError(
                    f"invalid serialization field for {self.name!r}: {item!r}"
                )
            if item in seen:
                raise DataSourceError(f"duplicate field {item!r} for {self.name!r}")
            seen.add(item)
        object.__setattr__(self, "fields", fields)
        if isinstance(self.max_rows, bool) or not isinstance(self.max_rows, int):
            raise DataSourceError("max_rows must be an integer")
        if not 1 <= self.max_rows <= HARD_MAX_ROWS:
            raise DataSourceError(
                f"max_rows must be between 1 and {HARD_MAX_ROWS}"
            )


@dataclass(frozen=True)
class DataResolution:
    """Bounded, serialized result of one resolved data source."""

    name: str
    rows: tuple[dict[str, Any], ...]
    count: int
    truncated: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "rows": list(self.rows),
            "count": self.count,
            "truncated": self.truncated,
        }


def _accepts_request(source: Callable[..., Any]) -> bool:
    try:
        signature = inspect.signature(source)
    except (TypeError, ValueError):
        return False
    for parameter in signature.parameters.values():
        if parameter.kind in (
            inspect.Parameter.VAR_KEYWORD,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            inspect.Parameter.KEYWORD_ONLY,
        ):
            if parameter.name == "request":
                return True
            if parameter.kind is inspect.Parameter.VAR_KEYWORD:
                return True
    return False


def _call_source(source: Callable[..., Any], request: Any) -> Any:
    if _accepts_request(source):
        return source(request=request)
    return source()


def _tenant_id_from_request(request: Any) -> Any:
    if request is None:
        return None
    user = getattr(request, "user", None)
    profile = getattr(user, "profile", None)
    tenant_id = getattr(profile, "workspace_id", None)
    if tenant_id is not None:
        return tenant_id
    return getattr(request, "tenant_id", None)


def _apply_scope(
    queryset: Any,
    registration: DataSourceRegistration,
    request: Any,
) -> Any:
    if registration.scope is not None:
        scoped = registration.scope(queryset, request)
        if scoped is None:
            raise DataSourceError(
                f"scope callback for {registration.name!r} returned None"
            )
        return scoped
    if registration.scope_field:
        tenant_id = _tenant_id_from_request(request)
        if tenant_id is not None:
            return queryset.filter(**{registration.scope_field: tenant_id})
    return queryset


def _apply_relations(queryset: Any, registration: DataSourceRegistration) -> Any:
    if registration.select_related:
        queryset = queryset.select_related(*registration.select_related)
    if registration.prefetch_related:
        queryset = queryset.prefetch_related(*registration.prefetch_related)
    return queryset


class DataResolver:
    """Resolve registered data sources lazily and within bounds."""

    def __init__(self, registrations: Iterable[DataSourceRegistration] = ()) -> None:
        self._registrations: dict[str, DataSourceRegistration] = {}
        for registration in registrations:
            self.register(registration)

    def register(self, registration: DataSourceRegistration) -> DataSourceRegistration:
        if not isinstance(registration, DataSourceRegistration):
            raise DataSourceError("register expects a DataSourceRegistration")
        if registration.name in self._registrations:
            raise DataSourceError(
                f"data source {registration.name!r} is already registered"
            )
        self._registrations[registration.name] = registration
        return registration

    def register_source(
        self,
        name: str,
        source: Any,
        *,
        fields: Iterable[str] = (),
        select_related: Iterable[str] = (),
        prefetch_related: Iterable[str] = (),
        max_rows: int = DEFAULT_MAX_ROWS,
        scope_field: str | None = None,
        scope: Callable[..., Any] | None = None,
        serializer: Callable[[Any], Mapping[str, Any]] | None = None,
    ) -> DataSourceRegistration:
        registration = DataSourceRegistration(
            name=name,
            source=source,
            fields=tuple(fields),
            select_related=tuple(select_related),
            prefetch_related=tuple(prefetch_related),
            max_rows=max_rows,
            scope_field=scope_field,
            scope=scope,
            serializer=serializer,
        )
        return self.register(registration)

    def names(self) -> list[str]:
        return sorted(self._registrations)

    def get(self, name: str) -> DataSourceRegistration | None:
        return self._registrations.get(name)

    def resolve(
        self,
        name: str,
        *,
        request: Any = None,
        max_rows: int | None = None,
        serializer: Callable[[Any], Mapping[str, Any]] | None = None,
        fields: Iterable[str] | None = None,
    ) -> DataResolution:
        registration = self._registrations.get(name)
        if registration is None:
            raise DataSourceError(f"unknown data source: {name!r}")
        limit = registration.max_rows if max_rows is None else max_rows
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise DataSourceError("max_rows must be a positive integer")
        limit = min(limit, HARD_MAX_ROWS)
        selected_fields = registration.fields if fields is None else tuple(fields)
        row_serializer = serializer or registration.serializer

        source = registration.source
        if callable(source) and not _is_queryset(source):
            value = _call_source(source, request)
        else:
            value = source

        if _is_queryset(value):
            queryset = value.all() if hasattr(value, "all") else value
            queryset = _apply_scope(queryset, registration, request)
            queryset = _apply_relations(queryset, registration)
            if not getattr(queryset, "ordered", False):
                queryset = queryset.order_by("pk")
            total = queryset.count()
            rows_raw = list(queryset[:limit])
            rows = self._serialize_many(
                rows_raw, selected_fields, row_serializer, name
            )
            return DataResolution(
                name=name, rows=tuple(rows), count=total, truncated=total > limit
            )

        if isinstance(value, Mapping):
            raw_rows = [value]
        elif isinstance(value, (str, bytes)):
            raise DataSourceError(
                f"data source {name!r} must return rows or a queryset, not a string"
            )
        elif isinstance(value, Iterable):
            raw_rows = list(value)
        else:
            raw_rows = [value]

        total = len(raw_rows)
        truncated = total > limit
        raw_rows = raw_rows[:limit]
        rows = self._serialize_many(raw_rows, selected_fields, row_serializer, name)
        return DataResolution(
            name=name, rows=tuple(rows), count=total, truncated=truncated
        )

    def _serialize_many(
        self,
        values: Iterable[Any],
        fields: tuple[str, ...],
        serializer: Callable[[Any], Mapping[str, Any]] | None,
        name: str,
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for value in values:
            if serializer is not None:
                payload = serializer(value)
                if not isinstance(payload, Mapping):
                    raise DataSourceError(
                        f"serializer for {name!r} must return a mapping"
                    )
                rows.append(
                    {str(key): _json_scalar(item) for key, item in payload.items()}
                )
                continue
            if not fields:
                if isinstance(value, Mapping):
                    rows.append(
                        {str(key): _json_scalar(item) for key, item in value.items()}
                    )
                    continue
                raise DataSourceError(
                    f"data source {name!r} requires explicit fields or a serializer"
                )
            rows.append(serialize_row(value, fields))
        return rows

    def resolve_all(self, *, request: Any = None) -> dict[str, DataResolution]:
        return {
            name: self.resolve(name, request=request)
            for name in self.names()
        }

    # ------------------------------------------------------------------
    # Blueprint integration
    # ------------------------------------------------------------------

    @classmethod
    def from_blueprint(
        cls,
        blueprint: Any,
        bindings: Mapping[str, Any] | None = None,
        *,
        serializers: Mapping[str, Callable[[Any], Mapping[str, Any]]] | None = None,
        scopes: Mapping[str, Callable[..., Any]] | None = None,
    ) -> "DataResolver":
        bindings = bindings or {}
        serializers = serializers or {}
        scopes = scopes or {}
        resolver = cls()
        for spec in getattr(blueprint, "data_sources", ()):
            source = bindings.get(spec.name)
            if source is None and callable(bindings.get(spec.source)):
                source = bindings[spec.source]
            if source is None:
                continue
            resolver.register_source(
                spec.name,
                source,
                fields=spec.fields,
                select_related=spec.select_related,
                prefetch_related=spec.prefetch_related,
                max_rows=spec.max_rows,
                scope_field=spec.scope_field,
                scope=scopes.get(spec.name),
                serializer=serializers.get(spec.name),
            )
        return resolver


__all__ = [
    "DEFAULT_MAX_ROWS",
    "HARD_MAX_ROWS",
    "DataResolution",
    "DataResolver",
    "DataSourceError",
    "DataSourceRegistration",
    "serialize_row",
]
