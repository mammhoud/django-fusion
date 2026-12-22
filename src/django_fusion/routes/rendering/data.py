"""Data Approach pipeline for django-fusion.

The JSON path as a named pipeline. A component that chooses the ``data``
approach returns a :class:`DataPayload` shaped by a :class:`SchemaAdapter`
and produced by a :class:`DataLoader`.

The envelope is::

    {
      "status": 200,
      "message": "Success",
      "data": {
        "approach": "data",
        "encoded": "fusion_v1:…",
        "schema": {"id": "product.ProductSchema", "version": 1},
        "data": { "…": "…" },
        "meta": { "component": "…", "language": "en", "module": {…} }
      }
    }

Custom actions are carried in ``meta`` via ``action`` / ``attrs`` / ``args`` /
``sse_target`` so the bridge / SSE layer can dispatch them.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

from django.db.models import Model, QuerySet

from django_fusion.routes.rendering.approach import APPROACH_DATA
from django_fusion.routes.rendering.session import FusionCodec

__all__ = [
    "DataPayload",
    "SchemaAdapter",
    "ModelSchemaAdapter",
    "DictSchemaAdapter",
    "CallableSchemaAdapter",
    "DataLoader",
    "default_loader",
]

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class DataPayload:
    """A serialisable data-approach payload.

    * ``data`` — the raw serialisable payload.
    * ``meta`` — metadata merged into the response envelope.
    * ``schema_id`` — optional dotted schema identifier (e.g. ``"app.ModelSchema"``).
    * ``schema`` — optional schema object / type / dict.
    * ``approach`` — always ``"data"`` for this payload type.
    """

    data: Any
    meta: dict[str, Any] = field(default_factory=dict)
    schema_id: str | None = None
    schema: Any | None = None
    approach: str = APPROACH_DATA

    def encode(
        self, encoder_class: type[json.JSONEncoder] | None = None
    ) -> str:
        """Encode to a version-prefixed base64 string via :class:`FusionCodec`."""
        from django_fusion.routes.rendering.session import (
            FusionJSONEncoder,
        )

        return FusionCodec.encode(
            self.to_dict(), version="1", encoder_class=encoder_class or FusionJSONEncoder
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialise to a plain dict for the response envelope."""
        return {
            "approach": self.approach,
            "data": self.data,
            "meta": dict(self.meta),
            "schema_id": self.schema_id,
            "schema": self.schema,
        }


class SchemaAdapter(Protocol):
    """Adapts a data source into a :class:`DataPayload`.

    Implementations wrap ORM models, raw dicts, or arbitrary callables so the
    data-approach component never needs to know the source shape.
    """

    def adapt(self, source: Any) -> DataPayload:
        """Return a :class:`DataPayload` for *source*."""
        ...

    def many(self, sources: Iterable[Any]) -> list[dict[str, Any]]:
        """Return a list of adapted dicts for *sources*."""
        ...

    def schema(self) -> dict | type | None:
        """Return the JSON-schema-like descriptor, or ``None``."""
        ...


class ModelSchemaAdapter:
    """Wrap a Django model class or queryset via :mod:`django_fusion.plugins.apis.schemas`.

    Falls back to ``values()`` dictionaries when the schema plugin is unavailable.
    """

    def __init__(self, model: type[Model] | None = None, schema: Any | None = None):
        self.model = model
        self._schema = schema

    def adapt(self, source: Any) -> DataPayload:
        if isinstance(source, QuerySet):
            data = list(source.values())
            return DataPayload(
                data=data,
                meta={"count": len(data), "source": "queryset"},
                schema_id=self._schema_id(source.model if self.model is None else self.model),
                schema=self._schema,
            )
        if isinstance(source, Model):
            data = {f.name: getattr(source, f.name) for f in source._meta.fields}
            return DataPayload(
                data=data,
                meta={"source": "model", "model": source._meta.model_name},
                schema_id=self._schema_id(type(source)),
                schema=self._schema,
            )
        return DataPayload(data=source, meta={"source": "passthrough"})

    def many(self, sources: Iterable[Any]) -> list[dict[str, Any]]:
        return [self.adapt(s).data for s in sources]

    def schema(self) -> dict | type | None:
        return self._schema

    @staticmethod
    def _schema_id(model: type[Model]) -> str:
        return f"{model._meta.app_label}.{model._meta.model_name}"


class DictSchemaAdapter:
    """Pass-through adapter for plain dicts / lists with an optional JSON schema."""

    def __init__(self, schema: dict | None = None):
        self._schema = schema

    def adapt(self, source: Any) -> DataPayload:
        if isinstance(source, dict):
            return DataPayload(data=source, meta={"source": "dict"}, schema=self._schema)
        if isinstance(source, (list, tuple)):
            return DataPayload(
                data=list(source), meta={"source": "list", "count": len(source)}
            )
        return DataPayload(data=source, meta={"source": "passthrough"})

    def many(self, sources: Iterable[Any]) -> list[dict[str, Any]]:
        return [self.adapt(s).data if isinstance(s, dict) else s for s in sources]

    def schema(self) -> dict | None:
        return self._schema


class CallableSchemaAdapter:
    """Wrap an arbitrary callable (component method, lambda, service) as an adapter."""

    def __init__(self, func):
        self.func = func

    def adapt(self, source: Any) -> DataPayload:
        result = self.func(source)
        if isinstance(result, DataPayload):
            return result
        return DataPayload(data=result, meta={"source": "callable"})

    def many(self, sources: Iterable[Any]) -> list[dict[str, Any]]:
        return [self.adapt(s).data for s in sources]

    def schema(self) -> None:
        return None


class DataLoader:
    """Resolve and load data into a :class:`DataPayload`.

    Resolution order in :meth:`load`:

    1. ``component.get_data_payload()`` if present.
    2. ``component.get_fragment_data()`` (legacy dual-mode hook).
    3. ``component.data`` attribute / queryset → adapter.
    4. Fall back to an empty payload.
    """

    def __init__(self, adapter: SchemaAdapter | None = None):
        self.adapter = adapter or DictSchemaAdapter()

    def load(self, component: Any, request: Any | None = None) -> DataPayload:
        """Build a :class:`DataPayload` from *component*."""
        # 1. Explicit payload hook.
        get_payload = getattr(component, "get_data_payload", None)
        if callable(get_payload):
            try:
                payload = get_payload()
                if isinstance(payload, DataPayload):
                    return payload
                return DataPayload(data=payload, meta={"source": "get_data_payload"})
            except Exception:  # noqa: BLE001 - fall through to next resolution
                pass

        # 2. Legacy fragment-data hook.
        get_fragment_data = getattr(component, "get_fragment_data", None)
        if callable(get_fragment_data):
            try:
                data = get_fragment_data()
                return DataPayload(data=data, meta={"source": "get_fragment_data"})
            except Exception:  # noqa: BLE001
                pass

        # 3. ``component.data`` attribute (Model / QuerySet / dict / list).
        data_attr = getattr(component, "data", None)
        if data_attr is not None:
            return self.adapter.adapt(data_attr)

        # 4. Empty fallback.
        return DataPayload(data={}, meta={"source": "empty"})

    def encode(self, payload: DataPayload) -> str:
        """Encode *payload* to a version-prefixed base64 string."""
        return payload.encode()

    def many(self, component: Any, sources: Iterable[Any]) -> list[dict[str, Any]]:
        """Adapt many sources using the loader's adapter."""
        return self.adapter.many(sources)


default_loader = DataLoader()
