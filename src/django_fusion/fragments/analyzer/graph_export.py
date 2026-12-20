"""Read-only component/action graph export (Mermaid, DOT, JSON).

Graphs are projections of registered metadata (component specs, view specs,
action specs) — never a second router. Exports use stable IDs, validated
edges, and reject cycles and unknown references. Graph data excludes runtime
objects, callable details and secrets.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Iterable

from django_fusion.routes.contracts import ViewSpec


class GraphExportError(ValueError):
    """Raised when a graph projection is invalid or a format is unsupported."""


@dataclass(frozen=True)
class GraphNode:
    id: str
    kind: str  # "component" | "view" | "action"
    label: str = ""
    metadata: tuple[tuple[str, str], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class GraphEdge:
    source: str
    target: str
    kind: str = "depends"  # "depends" | "renders" | "calls"

    def to_dict(self) -> dict[str, str]:
        return {"source": self.source, "target": self.target, "kind": self.kind}


@dataclass
class ComponentGraph:
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)

    def add_node(self, node: GraphNode) -> None:
        self.nodes.append(node)

    def add_edge(self, edge: GraphEdge) -> None:
        self.edges.append(edge)

    def node_ids(self) -> set[str]:
        return {n.id for n in self.nodes}

    def validate(self) -> None:
        ids = self.node_ids()
        seen: set[str] = set()
        for node in self.nodes:
            if node.id in seen:
                raise GraphExportError(f"duplicate node id: {node.id!r}")
            seen.add(node.id)
        for edge in self.edges:
            if edge.source not in ids:
                raise GraphExportError(f"unknown source node: {edge.source!r}")
            if edge.target not in ids:
                raise GraphExportError(f"unknown target node: {edge.target!r}")
        if self._has_cycle():
            raise GraphExportError("graph contains a cycle")

    def _has_cycle(self) -> bool:
        adjacency: dict[str, list[str]] = {n.id: [] for n in self.nodes}
        for edge in self.edges:
            adjacency.setdefault(edge.source, []).append(edge.target)
        WHITE, GRAY, BLACK = 0, 1, 2
        color: dict[str, int] = {nid: WHITE for nid in adjacency}

        def visit(nid: str) -> bool:
            color[nid] = GRAY
            for nxt in adjacency.get(nid, []):
                if color.get(nxt, WHITE) == GRAY:
                    return True
                if color.get(nxt, WHITE) == WHITE and visit(nxt):
                    return True
            color[nid] = BLACK
            return False

        return any(color[nid] == WHITE and visit(nid) for nid in adjacency)


def graph_from_views(views: Iterable[ViewSpec]) -> ComponentGraph:
    """Project ViewSpecs (with their actions) onto a component graph."""
    graph = ComponentGraph()
    for view in views:
        graph.add_node(
            GraphNode(
                id=view.name,
                kind="view",
                label=view.name,
                metadata=tuple(
                    (k, v)
                    for k, v in view.get_metadata().items()
                    if not _is_secret_key(k)
                ),
            )
        )
        for action in view.actions:
            action_id = f"{view.name}.{action.name}"
            graph.add_node(
                GraphNode(
                    id=action_id,
                    kind="action",
                    label=action.name,
                    metadata=(("methods", ",".join(sorted(action.methods))),),
                )
            )
            graph.add_edge(GraphEdge(source=view.name, target=action_id, kind="calls"))
    graph.validate()
    return graph


_SECRET_KEY_HINTS = ("secret", "token", "password", "api_key", "apikey", "authorization", "cookie")


def _is_secret_key(key: str) -> bool:
    lowered = key.lower()
    return any(hint in lowered for hint in _SECRET_KEY_HINTS)


def _safe_label(value: str) -> str:
    # Mermaid/DOT labels: strip quotes/newlines to avoid injection.
    return value.replace('"', "'").replace("\n", " ").strip()


def export_graph(graph: ComponentGraph, format: str = "mermaid") -> str:
    """Export a validated graph as mermaid, dot or json."""
    graph.validate()
    fmt = format.strip().lower()
    if fmt == "json":
        return json.dumps(
            {
                "nodes": [n.to_dict() for n in graph.nodes],
                "edges": [e.to_dict() for e in graph.edges],
            },
            sort_keys=True,
        )
    if fmt == "mermaid":
        lines = ["graph TD"]
        for node in graph.nodes:
            lines.append(f'    {_mermaid_id(node.id)}["{_safe_label(node.label or node.id)}"]')
        for edge in graph.edges:
            arrow = "-->" if edge.kind == "depends" else "-.->"
            lines.append(f"    {_mermaid_id(edge.source)} {arrow} {_mermaid_id(edge.target)}")
        return "\n".join(lines)
    if fmt == "dot":
        lines = ["digraph G {"]
        for node in graph.nodes:
            lines.append(
                f'    {_dot_id(node.id)} [label="{_safe_label(node.label or node.id)}"];'
            )
        for edge in graph.edges:
            lines.append(
                f'    {_dot_id(edge.source)} -> {_dot_id(edge.target)} [label="{_safe_label(edge.kind)}"];'
            )
        lines.append("}")
        return "\n".join(lines)
    raise GraphExportError(f"unsupported graph format: {format!r}")


def _mermaid_id(node_id: str) -> str:
    return node_id.replace("-", "_").replace(".", "__").replace("/", "_")


def _dot_id(node_id: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in node_id)
    if safe and safe[0].isdigit():
        safe = "_" + safe
    return safe


__all__ = [
    "ComponentGraph",
    "GraphEdge",
    "GraphExportError",
    "GraphNode",
    "export_graph",
    "graph_from_views",
]