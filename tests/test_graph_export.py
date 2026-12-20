"""Tests for read-only graph export (PL-181)."""

from __future__ import annotations

import json

import pytest

from django_fusion.fragments.analyzer.graph_export import (
    ComponentGraph,
    GraphEdge,
    GraphExportError,
    GraphNode,
    export_graph,
    graph_from_views,
)
from django_fusion.routes.contracts import ActionSpec, ViewSpec


def _view(name: str = "items", actions: tuple[ActionSpec, ...] = ()) -> ViewSpec:
    return ViewSpec(
        name=name,
        adapter="ui-viewset",
        route_name=name,
        methods=frozenset({"GET", "POST"}),
        response_modes=frozenset({"html", "json"}),
        actions=actions,
        metadata=(("safe_key", "value"),),
    )


def test_graph_from_views_projects_actions():
    view = _view("items", actions=(ActionSpec(name="create", methods=frozenset({"POST"})),))
    graph = graph_from_views([view])
    ids = graph.node_ids()
    assert "items" in ids
    assert "items.create" in ids
    edges = {(e.source, e.target) for e in graph.edges}
    assert ("items", "items.create") in edges


def test_secret_metadata_excluded():
    view = ViewSpec(
        name="secret-view",
        adapter="api",
        metadata=(("api_key", "leak"), ("safe", "ok")),
    )
    graph = graph_from_views([view])
    node = next(n for n in graph.nodes if n.id == "secret-view")
    keys = {k for k, _ in node.metadata}
    assert "api_key" not in keys
    assert "safe" in keys


def test_stable_json_output():
    graph = ComponentGraph(
        nodes=[GraphNode(id="b", kind="view"), GraphNode(id="a", kind="view")],
        edges=[GraphEdge(source="a", target="b")],
    )
    first = export_graph(graph, "json")
    second = export_graph(graph, "json")
    assert first == second
    data = json.loads(first)
    assert len(data["nodes"]) == 2


def test_mermaid_output():
    graph = ComponentGraph(
        nodes=[GraphNode(id="a", kind="view", label="A"), GraphNode(id="b", kind="action", label="B")],
        edges=[GraphEdge(source="a", target="b", kind="calls")],
    )
    out = export_graph(graph, "mermaid")
    assert out.startswith("graph TD")
    assert "a" in out and "b" in out


def test_dot_output():
    graph = ComponentGraph(
        nodes=[GraphNode(id="a", kind="view"), GraphNode(id="b", kind="view")],
        edges=[GraphEdge(source="a", target="b")],
    )
    out = export_graph(graph, "dot")
    assert out.startswith("digraph G {")
    assert "->" in out
    assert out.rstrip().endswith("}")


def test_unknown_reference_rejected():
    graph = ComponentGraph(
        nodes=[GraphNode(id="a", kind="view")],
        edges=[GraphEdge(source="a", target="missing")],
    )
    with pytest.raises(GraphExportError, match="unknown target"):
        export_graph(graph, "json")


def test_cycle_rejected():
    graph = ComponentGraph(
        nodes=[GraphNode(id="a", kind="view"), GraphNode(id="b", kind="view")],
        edges=[GraphEdge(source="a", target="b"), GraphEdge(source="b", target="a")],
    )
    with pytest.raises(GraphExportError, match="cycle"):
        export_graph(graph, "json")


def test_unsupported_format():
    graph = ComponentGraph(nodes=[GraphNode(id="a", kind="view")])
    with pytest.raises(GraphExportError, match="unsupported"):
        export_graph(graph, "yaml")


def test_duplicate_node_ids_rejected():
    graph = ComponentGraph(
        nodes=[GraphNode(id="a", kind="view"), GraphNode(id="a", kind="view")]
    )
    with pytest.raises(GraphExportError, match="duplicate"):
        export_graph(graph, "json")
