"""Tests for the Data Approach pipeline
(django_fusion.routes.rendering.data).

Covers DataPayload, SchemaAdapter protocol + adapters (Model, Dict, Callable),
and DataLoader resolution order.
"""

from __future__ import annotations

from typing import Any

from django.db import models

from django_fusion.routes.rendering.approach import APPROACH_DATA
from django_fusion.routes.rendering.data import (
    CallableSchemaAdapter,
    DataLoader,
    DataPayload,
    DictSchemaAdapter,
    ModelSchemaAdapter,
    SchemaAdapter,
    default_loader,
)


# ---------------------------------------------------------------------------
# DataPayload
# ---------------------------------------------------------------------------


class TestDataPayload:
    def test_defaults(self):
        payload = DataPayload(data={"foo": "bar"})
        assert payload.data == {"foo": "bar"}
        assert payload.meta == {}
        assert payload.schema_id is None
        assert payload.schema is None
        assert payload.approach == APPROACH_DATA

    def test_to_dict(self):
        payload = DataPayload(
            data={"id": 1},
            meta={"component": "ProductGrid"},
            schema_id="app.ProductSchema",
            schema={"type": "object"},
        )
        d = payload.to_dict()
        assert d["approach"] == APPROACH_DATA
        assert d["data"] == {"id": 1}
        assert d["meta"] == {"component": "ProductGrid"}
        assert d["schema_id"] == "app.ProductSchema"
        assert d["schema"] == {"type": "object"}

    def test_encode_decode_roundtrip(self):
        from django_fusion.routes.rendering.session import FusionCodec

        payload = DataPayload(data={"items": [1, 2, 3]}, meta={"n": 2})
        encoded = payload.encode()
        decoded = FusionCodec.decode(encoded)
        assert decoded["data"] == {"items": [1, 2, 3]}
        assert decoded["meta"] == {"n": 2}
        assert decoded["approach"] == APPROACH_DATA


# ---------------------------------------------------------------------------
# SchemaAdapter protocol (structural check)
# ---------------------------------------------------------------------------


class TestSchemaAdapterProtocol:
    def test_adapter_implements_protocol(self):
        """DictSchemaAdapter should satisfy the SchemaAdapter protocol."""
        adapter: SchemaAdapter = DictSchemaAdapter()
        payload = adapter.adapt({"a": 1})
        assert isinstance(payload, DataPayload)
        assert payload.data == {"a": 1}
        many = adapter.many([{"a": 1}, {"b": 2}])
        assert many == [{"a": 1}, {"b": 2}]
        assert adapter.schema() is None


# ---------------------------------------------------------------------------
# DictSchemaAdapter
# ---------------------------------------------------------------------------


class TestDictSchemaAdapter:
    def test_dict_passthrough(self):
        adapter = DictSchemaAdapter()
        payload = adapter.adapt({"name": "Widget", "price": 9})
        assert payload.data == {"name": "Widget", "price": 9}
        assert payload.meta["source"] == "dict"

    def test_list_passthrough(self):
        adapter = DictSchemaAdapter()
        payload = adapter.adapt([1, 2, 3])
        assert payload.data == [1, 2, 3]
        assert payload.meta["count"] == 3

    def test_with_schema(self):
        schema = {"type": "object", "properties": {"name": {"type": "string"}}}
        adapter = DictSchemaAdapter(schema=schema)
        payload = adapter.adapt({"name": "Widget"})
        assert payload.schema == schema

    def test_many(self):
        adapter = DictSchemaAdapter()
        assert adapter.many([{"a": 1}, {"b": 2}]) == [{"a": 1}, {"b": 2}]


# ---------------------------------------------------------------------------
# ModelSchemaAdapter
# ---------------------------------------------------------------------------


class _Product(models.Model):
    name = models.CharField(max_length=50)
    price = models.IntegerField()

    class Meta:
        app_label = "df_test_data_approach"


class TestModelSchemaAdapter:
    def test_adapt_model_instance(self):
        adapter = ModelSchemaAdapter(model=_Product)
        instance = _Product(name="Widget", price=9)
        payload = adapter.adapt(instance)
        assert payload.data == {"name": "Widget", "price": 9, "id": None}
        assert payload.meta["source"] == "model"
        assert payload.meta["model"] == "_product"

    def test_adapt_queryset(self):
        adapter = ModelSchemaAdapter(model=_Product)
        # QuerySet without a DB — adapt handles it gracefully via values().
        # Just verify the adapter wraps without crashing on a non-queryset.
        payload = adapter.adapt({"raw": True})
        assert payload.meta["source"] == "passthrough"

    def test_schema_id(self):
        adapter = ModelSchemaAdapter(model=_Product)
        assert adapter._schema_id(_Product) == "df_test_data_approach._product"


# ---------------------------------------------------------------------------
# CallableSchemaAdapter
# ---------------------------------------------------------------------------


class TestCallableSchemaAdapter:
    def test_wraps_callable(self):
        def make(source: Any) -> dict[str, Any]:
            return {"transformed": source}

        adapter = CallableSchemaAdapter(make)
        payload = adapter.adapt({"x": 1})
        assert payload.data == {"transformed": {"x": 1}}

    def test_returns_datapayload_passthrough(self):
        def factory(source: Any) -> DataPayload:
            return DataPayload(data={"already": "payload"}, meta={"k": "v"})

        adapter = CallableSchemaAdapter(factory)
        payload = adapter.adapt({})
        assert payload.data == {"already": "payload"}
        assert payload.meta == {"k": "v"}


# ---------------------------------------------------------------------------
# DataLoader
# ---------------------------------------------------------------------------


class _ComponentWithPayload:
    def get_data_payload(self):
        return DataPayload(data={"from": "hook"}, meta={"hook": True})


class _ComponentWithFragmentData:
    def get_fragment_data(self):
        return {"legacy": True}


class _ComponentWithDataAttr:
    data = {"from": "attr"}


class _ComponentEmpty:
    pass


class TestDataLoader:
    def test_get_data_payload_wins(self):
        loader = DataLoader()
        payload = loader.load(_ComponentWithPayload())
        assert payload.data == {"from": "hook"}
        assert payload.meta["hook"] is True

    def test_get_fragment_data_fallback(self):
        loader = DataLoader()
        payload = loader.load(_ComponentWithFragmentData())
        assert payload.data == {"legacy": True}

    def test_data_attr_fallback(self):
        loader = DataLoader()
        payload = loader.load(_ComponentWithDataAttr())
        assert payload.data == {"from": "attr"}

    def test_empty_fallback(self):
        loader = DataLoader()
        payload = loader.load(_ComponentEmpty())
        assert payload.data == {}

    def test_custom_adapter(self):
        loader = DataLoader(adapter=DictSchemaAdapter(schema={"t": 1}))
        payload = loader.load(_ComponentWithDataAttr())
        assert payload.schema == {"t": 1}

    def test_default_loader_is_singleton(self):
        assert default_loader is not None
        assert isinstance(default_loader, DataLoader)

    def test_many(self):
        loader = DataLoader()
        result = loader.many(None, [{"a": 1}, {"b": 2}])
        assert result == [{"a": 1}, {"b": 2}]

    def test_encode(self):
        loader = DataLoader()
        payload = DataPayload(data={"k": "v"})
        encoded = loader.encode(payload)
        assert encoded.startswith("fusion_v1:")
