"""Tests for Designer draft generation from validated metadata (PL-182)."""

from __future__ import annotations

import json

import pytest

from django_fusion.fragments.analyzer.graph_export import ComponentGraph, GraphNode, export_graph
from django_fusion.plugins.designer.drafts import (
    generate_form_draft,
    generate_table_draft,
    generate_view_draft,
    generate_workflow_draft,
)
from django_fusion.plugins.designer.handlers import (
    designer_generate_form_draft,
    designer_generate_table_draft,
    designer_generate_view_draft,
    designer_generate_workflow_draft,
)
from django_fusion.routes.contracts import ActionSpec, ViewSpec


def _view() -> ViewSpec:
    return ViewSpec(
        name="items",
        adapter="ui-viewset",
        route_name="items",
        methods=frozenset({"GET", "POST"}),
        response_modes=frozenset({"html", "json"}),
        actions=(ActionSpec(name="create", methods=frozenset({"POST"})),),
        metadata=(("safe", "value"),),
    )


def test_valid_view_draft_requires_review():
    draft = generate_view_draft(_view())
    assert draft.requires_review is True
    assert draft.approved is False
    assert draft.validation_errors == ()
    assert "items" in draft.content


def test_view_draft_includes_graph():
    graph = ComponentGraph(nodes=[GraphNode(id="items", kind="view")])
    graph_json = export_graph(graph, "json")
    draft = generate_view_draft(_view(), graph=graph_json)
    assert draft.metadata["has_graph"] is True
    assert "graph export" in draft.content


def test_invalid_metadata_rejected_at_spec_level():
    from django_fusion.routes.contracts import ContractError

    with pytest.raises(ContractError):
        ViewSpec(name="x", adapter="api", methods=frozenset(), response_modes=frozenset())


def test_empty_name_view_draft_errors():
    # Bypass ViewSpec validation by constructing a minimal object-like spec is not
    # possible; instead test form/table/workflow empty-name rejection.
    draft = generate_form_draft("", ["name"])
    assert draft.requires_review is True
    assert any("name" in e for e in draft.validation_errors)


def test_form_draft():
    draft = generate_form_draft("contact", ["name", "email"])
    assert draft.kind == "form"
    assert "name" in draft.content
    assert draft.validation_errors == ()


def test_table_draft():
    draft = generate_table_draft("items", ["id", "name"])
    assert draft.kind == "table"
    assert "id" in draft.content


def test_workflow_draft():
    draft = generate_workflow_draft("publish", ["validate", "persist", "notify"])
    assert draft.kind == "workflow"
    assert draft.metadata["steps"] == ["validate", "persist", "notify"]


def test_no_write_behavior(tmp_path):
    before = set(tmp_path.iterdir())
    generate_view_draft(_view())
    generate_form_draft("x", ["a"])
    generate_table_draft("x", ["a"])
    generate_workflow_draft("x", ["a"])
    assert set(tmp_path.iterdir()) == before


def test_handler_wrappers_return_dicts():
    out = designer_generate_view_draft(_view())
    assert isinstance(out, dict)
    assert out["requires_review"] is True
    assert out["kind"] == "view"

    assert designer_generate_form_draft("contact", ["name"])["kind"] == "form"
    assert designer_generate_table_draft("items", ["id"])["kind"] == "table"
    assert designer_generate_workflow_draft("pub", ["a"])["kind"] == "workflow"


def test_draft_serializable():
    draft = generate_view_draft(_view())
    data = draft.to_dict()
    json.dumps(data)  # must be JSON-serializable
    assert "spec" in data["metadata"]
