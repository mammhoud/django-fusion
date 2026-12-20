"""Tests for declarative ViewSpec, ActionSpec, AdapterSpec and capability contracts."""

from __future__ import annotations

import pytest

from django_fusion.routes.contracts import (
    ActionSpec,
    AdapterCapabilities,
    AdapterSpec,
    ContractError,
    HTTP_METHODS,
    RESPONSE_MODES,
    ViewAdapter,
    ViewSpec,
    validate_methods,
    validate_response_mode,
    validate_response_modes,
)


class TestValidateMethods:
    def test_single_method_string(self):
        result = validate_methods("GET")
        assert result == frozenset({"GET"})

    def test_methods_iterable(self):
        result = validate_methods(["get", "post", "PUT"])
        assert result == frozenset({"GET", "POST", "PUT"})

    def test_empty_raises(self):
        with pytest.raises(ContractError, match="at least one HTTP method"):
            validate_methods([])

    def test_invalid_method_raises(self):
        with pytest.raises(ContractError, match="unsupported HTTP method"):
            validate_methods(["GET", "INVALID"])

    def test_non_iterable_raises(self):
        with pytest.raises(ContractError, match="must be an iterable"):
            validate_methods(123)


class TestValidateResponseMode:
    def test_valid_mode(self):
        assert validate_response_mode("html") == "html"
        assert validate_response_mode("JSON") == "json"
        assert validate_response_mode("Fragment") == "fragment"

    def test_invalid_mode_raises(self):
        with pytest.raises(ContractError, match="unsupported response mode"):
            validate_response_mode("xml")

    def test_empty_raises(self):
        with pytest.raises(ContractError, match="non-empty string"):
            validate_response_mode("")


class TestValidateResponseModes:
    def test_valid_modes(self):
        result = validate_response_modes(["html", "json"])
        assert result == frozenset({"html", "json"})

    def test_single_mode(self):
        result = validate_response_modes("html")
        assert result == frozenset({"html"})

    def test_empty_raises(self):
        with pytest.raises(ContractError, match="at least one response mode"):
            validate_response_modes([])

    def test_invalid_mode_raises(self):
        with pytest.raises(ContractError, match="unsupported response mode"):
            validate_response_modes(["html", "invalid"])


class TestAdapterCapabilities:
    def test_defaults(self):
        caps = AdapterCapabilities()
        assert caps.methods == frozenset({"GET"})
        assert caps.response_modes == frozenset({"html"})
        assert caps.features == frozenset()

    def test_custom_capabilities(self):
        caps = AdapterCapabilities(
            methods=frozenset({"GET", "POST"}),
            response_modes=frozenset({"html", "json"}),
            features={"pagination", "filtering"},
        )
        assert caps.methods == frozenset({"GET", "POST"})
        assert caps.response_modes == frozenset({"html", "json"})
        assert caps.features == frozenset({"pagination", "filtering"})

    def test_supports_method(self):
        caps = AdapterCapabilities(methods=frozenset({"GET", "POST"}))
        assert caps.supports(method="GET")
        assert caps.supports(method="post")
        assert not caps.supports(method="DELETE")

    def test_supports_response_mode(self):
        caps = AdapterCapabilities(response_modes=frozenset({"html", "json"}))
        assert caps.supports(response_mode="html")
        assert caps.supports(response_mode="JSON")
        assert not caps.supports(response_mode="fragment")

    def test_supports_feature(self):
        caps = AdapterCapabilities(features={"pagination"})
        assert caps.supports(feature="pagination")
        assert not caps.supports(feature="search")

    def test_supports_combined(self):
        caps = AdapterCapabilities(
            methods=frozenset({"GET", "POST"}),
            response_modes=frozenset({"html", "json"}),
            features={"pagination"},
        )
        assert caps.supports(method="GET", response_mode="html", feature="pagination")
        assert not caps.supports(method="GET", response_mode="fragment", feature="pagination")

    def test_to_dict(self):
        caps = AdapterCapabilities(
            methods=frozenset({"GET", "POST"}),
            response_modes=frozenset({"html"}),
            features={"a", "b"},
        )
        d = caps.to_dict()
        assert d["methods"] == ["GET", "POST"]
        assert d["response_modes"] == ["html"]
        assert set(d["features"]) == {"a", "b"}

    def test_invalid_method_in_init_raises(self):
        with pytest.raises(ContractError):
            AdapterCapabilities(methods=frozenset({"INVALID"}))

    def test_invalid_response_mode_in_init_raises(self):
        with pytest.raises(ContractError):
            AdapterCapabilities(response_modes=frozenset({"xml"}))


class TestAdapterSpec:
    def test_minimal_valid(self):
        spec = AdapterSpec(
            name="test-adapter",
            version="1.0.0",
            kind="ui",
            capabilities=AdapterCapabilities(),
        )
        assert spec.name == "test-adapter"
        assert spec.kind == "ui"
        assert spec.optional_extra is None

    def test_all_kinds_accepted(self):
        for kind in ("ui", "api", "component", "forms", "tables", "transport", "wagtail"):
            spec = AdapterSpec(
                name=f"test-{kind}",
                version="1",
                kind=kind,
                capabilities=AdapterCapabilities(),
            )
            assert spec.kind == kind

    def test_invalid_kind_raises(self):
        with pytest.raises(ContractError, match="unsupported adapter kind"):
            AdapterSpec(name="x", version="1", kind="invalid", capabilities=AdapterCapabilities())

    def test_optional_extra_validated(self):
        spec = AdapterSpec(
            name="test",
            version="1",
            kind="api",
            capabilities=AdapterCapabilities(),
            optional_extra="custom-extra",
        )
        assert spec.optional_extra == "custom-extra"

    def test_invalid_optional_extra_raises(self):
        with pytest.raises(ContractError, match="must not contain whitespace"):
            AdapterSpec(
                name="test",
                version="1",
                kind="api",
                capabilities=AdapterCapabilities(),
                optional_extra="my extra",
            )

    def test_module_validated(self):
        spec = AdapterSpec(
            name="test",
            version="1",
            kind="api",
            capabilities=AdapterCapabilities(),
            module="django_fusion.plugins.apis.router",
        )
        assert spec.module == "django_fusion.plugins.apis.router"

    def test_to_dict(self):
        spec = AdapterSpec(
            name="test",
            version="1.2.3",
            kind="api",
            capabilities=AdapterCapabilities(
                methods=frozenset({"GET"}),
                response_modes=frozenset({"json"}),
            ),
            description="Test API",
            module="test.module",
            optional_extra="test_extra",
        )
        d = spec.to_dict()
        assert d["name"] == "test"
        assert d["version"] == "1.2.3"
        assert d["kind"] == "api"
        assert d["capabilities"]["methods"] == ["GET"]
        assert d["description"] == "Test API"
        assert d["module"] == "test.module"
        assert d["optional_extra"] == "test_extra"


class TestActionSpec:
    def test_minimal_valid(self):
        action = ActionSpec(name="create")
        assert action.name == "create"
        assert action.methods == frozenset({"POST"})
        assert action.response_mode == "html"
        assert action.idempotent is False
        assert action.transaction is True

    def test_full_spec(self):
        action = ActionSpec(
            name="update",
            methods=frozenset({"PUT", "PATCH"}),
            permission="change_item",
            input_schema="ItemUpdateSchema",
            response_mode="json",
            workflow="item-update",
            idempotent=True,
            transaction=False,
        )
        assert action.methods == frozenset({"PUT", "PATCH"})
        assert action.permission == "change_item"
        assert action.input_schema == "ItemUpdateSchema"
        assert action.response_mode == "json"
        assert action.workflow == "item-update"
        assert action.idempotent is True
        assert action.transaction is False

    def test_invalid_response_mode_raises(self):
        with pytest.raises(ContractError):
            ActionSpec(name="x", response_mode="xml")

    def test_invalid_methods_raises(self):
        with pytest.raises(ContractError):
            ActionSpec(name="x", methods=frozenset({"INVALID"}))

    def test_whitespace_in_name_raises(self):
        with pytest.raises(ContractError):
            ActionSpec(name="my action")

    def test_to_dict(self):
        action = ActionSpec(
            name="delete",
            methods=frozenset({"DELETE"}),
            permission="delete_item",
        )
        d = action.to_dict()
        assert d["name"] == "delete"
        assert d["methods"] == ["DELETE"]
        assert d["permission"] == "delete_item"
        assert d["idempotent"] is False
        assert d["transaction"] is True


class TestViewSpec:
    def test_minimal_valid(self):
        view = ViewSpec(name="item-list", adapter="ui-viewset")
        assert view.name == "item-list"
        assert view.adapter == "ui-viewset"
        assert view.methods == frozenset({"GET"})
        assert view.response_modes == frozenset({"html"})

    def test_full_spec(self):
        view = ViewSpec(
            name="item-detail",
            adapter="api-viewset",
            route_name="items-detail",
            methods=frozenset({"GET", "PUT", "DELETE"}),
            response_modes=frozenset({"html", "json"}),
            actions=(
                ActionSpec(name="update", methods=frozenset({"PUT"})),
                ActionSpec(name="delete", methods=frozenset({"DELETE"})),
            ),
            permission="view_item",
            description="Item detail view",
            metadata=(("key", "value"),),
        )
        assert view.route_name == "items-detail"
        assert view.methods == frozenset({"GET", "PUT", "DELETE"})
        assert view.response_modes == frozenset({"html", "json"})
        assert len(view.actions) == 2
        assert view.get_action("update") is not None
        assert view.get_action("delete") is not None
        assert view.get_action("nonexistent") is None
        assert view.permission == "view_item"
        assert view.get_metadata() == {"key": "value"}

    def test_action_methods_must_be_subset_of_view_methods(self):
        with pytest.raises(ContractError, match="action.*uses methods outside the view contract"):
            ViewSpec(
                name="test",
                adapter="test",
                methods=frozenset({"GET"}),
                actions=(ActionSpec(name="post-action", methods=frozenset({"POST"})),),
            )

    def test_action_response_mode_must_be_subset_of_view_modes(self):
        # Also need to include POST method to avoid "methods outside contract" error first
        with pytest.raises(ContractError, match="action.*response mode is outside the view contract"):
            ViewSpec(
                name="test",
                adapter="test",
                methods=frozenset({"GET", "POST"}),
                response_modes=frozenset({"html"}),
                actions=(ActionSpec(name="json-action", methods=frozenset({"POST"}), response_mode="json"),),
            )

    def test_duplicate_action_names_raises(self):
        # Need methods to include POST to get past method validation first
        with pytest.raises(ContractError, match="duplicate action name"):
            ViewSpec(
                name="test",
                adapter="test",
                methods=frozenset({"GET", "POST"}),
                actions=(
                    ActionSpec(name="doit", methods=frozenset({"POST"})),
                    ActionSpec(name="doit", methods=frozenset({"POST"})),
                ),
            )

    def test_invalid_metadata_raises(self):
        with pytest.raises(ContractError, match="metadata must contain"):
            ViewSpec(name="test", adapter="test", metadata=(("key",),))

    def test_metadata_normalized_to_dict(self):
        view = ViewSpec(name="test", adapter="test", metadata=(("b", "2"), ("a", "1")))
        assert view.get_metadata() == {"a": "1", "b": "2"}

    def test_to_dict(self):
        view = ViewSpec(
            name="item-list",
            adapter="ui-viewset",
            route_name="items",
            methods=frozenset({"GET", "POST"}),
            response_modes=frozenset({"html", "fragment"}),
            actions=(ActionSpec(name="create", methods=frozenset({"POST"})),),
        )
        d = view.to_dict()
        assert d["name"] == "item-list"
        assert d["adapter"] == "ui-viewset"
        assert d["route_name"] == "items"
        assert d["methods"] == ["GET", "POST"]
        assert d["response_modes"] == ["fragment", "html"]
        assert len(d["actions"]) == 1
        assert d["actions"][0]["name"] == "create"


class TestViewAdapterProtocol:
    def test_protocol_exists(self):
        assert ViewAdapter is not None

    def test_can_implement_protocol(self):
        class MyAdapter:
            spec = AdapterSpec(
                name="my-adapter",
                version="1",
                kind="ui",
                capabilities=AdapterCapabilities(),
            )

            def supports(self, target):
                return True

            def compile(self, target):
                return ViewSpec(name="test", adapter="my-adapter")

        adapter = MyAdapter()
        assert isinstance(adapter, ViewAdapter)
        assert adapter.spec.name == "my-adapter"


class TestConstants:
    def test_http_methods_constant(self):
        assert "GET" in HTTP_METHODS
        assert "POST" in HTTP_METHODS
        assert "PUT" in HTTP_METHODS
        assert "DELETE" in HTTP_METHODS

    def test_response_modes_constant(self):
        assert "html" in RESPONSE_MODES
        assert "fragment" in RESPONSE_MODES
        assert "json" in RESPONSE_MODES
        assert "redirect" in RESPONSE_MODES
        assert "error" in RESPONSE_MODES


class TestHandlerResolution:
    def test_resolve_handler_valid(self):
        def handler():
            return "ok"

        result = resolve_handler({"my_action": handler}, "my_action")
        assert result is handler

    def test_resolve_handler_from_action_spec(self):
        def handler():
            return "ok"

        action = ActionSpec(name="my_action")
        result = resolve_handler({"my_action": handler}, action)
        assert result is handler

    def test_resolve_handler_missing_raises(self):
        with pytest.raises(HandlerResolutionError, match="no handler registered"):
            resolve_handler({}, "missing")

    def test_resolve_handler_non_callable_raises(self):
        with pytest.raises(HandlerResolutionError, match="not callable"):
            resolve_handler({"action": "not a function"}, "action")

    def test_resolve_handler_invalid_name_raises(self):
        with pytest.raises(HandlerResolutionError, match="invalid action handler key"):
            resolve_handler({}, "invalid name")


# Import resolve_handler for tests
from django_fusion.routes.contracts import HandlerResolutionError, resolve_handler