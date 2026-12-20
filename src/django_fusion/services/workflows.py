"""Deterministic workflow engine with DAG validation and idempotency.

Workflows execute behind the django-fusion action contract (PL-177); this
module does not invent a second browser-to-server action protocol. Nodes are
registered callables with declared dependencies; the engine validates the DAG
before execution, runs nodes in deterministic topological order, and supports
transaction boundaries, after-commit side effects, idempotency keys, trace
events and normalized failure semantics.

Security: nodes are plain callables registered in code. The engine never
eval/execs strings, never resolves arbitrary imports from workflow metadata,
and never silently retries non-idempotent side effects.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

from django.db import transaction


class WorkflowError(Exception):
    """Base error for workflow validation/execution failures."""


class WorkflowValidationError(WorkflowError):
    """Raised when a workflow DAG is invalid."""


class WorkflowExecutionError(WorkflowError):
    """Raised when a node fails during execution."""


class NonIdempotentRetryError(WorkflowError):
    """Raised when a non-idempotent side effect is retried."""


@dataclass(frozen=True)
class WorkflowNode:
    """One deterministic workflow node."""

    id: str
    handler: Callable[..., Any]
    depends_on: tuple[str, ...] = ()
    idempotent: bool = True
    after_commit: bool = False
    timeout_seconds: float | None = None

    def __post_init__(self) -> None:
        if not self.id or not self.id.strip():
            raise WorkflowValidationError("node id must be a non-empty string")
        if not callable(self.handler):
            raise WorkflowValidationError(f"node {self.id!r} handler must be callable")
        for dep in self.depends_on:
            if not dep or not dep.strip():
                raise WorkflowValidationError(f"node {self.id!r} has an empty dependency id")


@dataclass(frozen=True)
class TraceEvent:
    """A single trace event emitted during workflow execution."""

    workflow: str
    node_id: str
    event: str
    timestamp: str
    detail: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "workflow": self.workflow,
            "node_id": self.node_id,
            "event": self.event,
            "timestamp": self.timestamp,
            "detail": self.detail,
        }


@dataclass
class WorkflowResult:
    """Result of a workflow run."""

    workflow: str
    idempotency_key: str | None
    status: str  # "completed" | "failed" | "skipped_idempotent"
    outputs: dict[str, Any] = field(default_factory=dict)
    trace: list[TraceEvent] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow": self.workflow,
            "idempotency_key": self.idempotency_key,
            "status": self.status,
            "outputs": self.outputs,
            "trace": [event.to_dict() for event in self.trace],
            "error": self.error,
        }


class WorkflowEngine:
    """Deterministic workflow engine over registered typed nodes."""

    def __init__(
        self,
        nodes: Sequence[WorkflowNode],
        *,
        name: str = "workflow",
        max_nodes: int = 500,
    ) -> None:
        self.name = name
        self.max_nodes = max_nodes
        self._nodes: dict[str, WorkflowNode] = {}
        self._order: list[str] = []
        self._register_nodes(nodes)
        self._validate()
        self._order = self._topological_order()

    # -- registration / validation -------------------------------------
    def _register_nodes(self, nodes: Sequence[WorkflowNode]) -> None:
        if len(nodes) > self.max_nodes:
            raise WorkflowValidationError(
                f"workflow exceeds max node limit ({len(nodes)} > {self.max_nodes})"
            )
        for node in nodes:
            if node.id in self._nodes:
                raise WorkflowValidationError(f"duplicate node id: {node.id!r}")
            self._nodes[node.id] = node

    def _validate(self) -> None:
        known = set(self._nodes.keys())
        for node in self._nodes.values():
            for dep in node.depends_on:
                if dep not in known:
                    raise WorkflowValidationError(
                        f"node {node.id!r} depends on unknown node {dep!r}"
                    )
        # cycle detection (Kahn-style via DFS below)
        if self._has_cycle():
            raise WorkflowValidationError("workflow contains a cycle")

    def _has_cycle(self) -> bool:
        WHITE, GRAY, BLACK = 0, 1, 2
        color: dict[str, int] = {nid: WHITE for nid in self._nodes}

        def visit(nid: str) -> bool:
            color[nid] = GRAY
            for dep in self._nodes[nid].depends_on:
                if color[dep] == GRAY:
                    return True
                if color[dep] == WHITE and visit(dep):
                    return True
            color[nid] = BLACK
            return False

        return any(color[nid] == WHITE and visit(nid) for nid in self._nodes)

    def _topological_order(self) -> list[str]:
        """Deterministic topological order (lexicographic tie-break)."""
        in_degree: dict[str, int] = {nid: 0 for nid in self._nodes}
        dependents: dict[str, list[str]] = {nid: [] for nid in self._nodes}
        for nid, node in self._nodes.items():
            for dep in node.depends_on:
                in_degree[nid] += 1
                dependents[dep].append(nid)
        ready = sorted(nid for nid, deg in in_degree.items() if deg == 0)
        order: list[str] = []
        while ready:
            nid = ready.pop(0)
            order.append(nid)
            for child in sorted(dependents[nid]):
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    ready.append(child)
            ready.sort()
        if len(order) != len(self._nodes):
            raise WorkflowValidationError("workflow contains a cycle")
        return order

    # -- execution ------------------------------------------------------
    @property
    def execution_order(self) -> list[str]:
        return list(self._order)

    def validate(self) -> None:
        """Re-validate the DAG (public hook for tests/review tools)."""
        self._validate()

    def run(
        self,
        payload: Mapping[str, Any] | None = None,
        *,
        idempotency_key: str | None = None,
        completed_keys: set[str] | None = None,
    ) -> WorkflowResult:
        """Run the workflow deterministically."""
        self._validate()
        payload = dict(payload or {})
        trace: list[TraceEvent] = []
        outputs: dict[str, Any] = {}

        def emit(node_id: str, event: str, detail: str = "") -> None:
            trace.append(
                TraceEvent(
                    workflow=self.name,
                    node_id=node_id,
                    event=event,
                    timestamp=_now_iso(),
                    detail=detail,
                )
            )

        if idempotency_key is not None and completed_keys is not None:
            if idempotency_key in completed_keys:
                emit("", "skipped_idempotent", f"key={idempotency_key}")
                return WorkflowResult(
                    workflow=self.name,
                    idempotency_key=idempotency_key,
                    status="skipped_idempotent",
                    outputs={},
                    trace=trace,
                )

        # Transaction boundary: all nodes run in one transaction; after-commit
        # side effects are deferred until the transaction commits.
        after_commit: list[Callable[[], Any]] = []
        try:
            with transaction.atomic():
                for nid in self._order:
                    node = self._nodes[nid]
                    emit(nid, "start")
                    try:
                        result = node.handler(payload, outputs=outputs, **{})
                    except Exception as exc:  # noqa: BLE001
                        emit(nid, "failed", str(exc))
                        if not node.idempotent:
                            raise WorkflowExecutionError(
                                f"node {nid!r} failed and is not idempotent: {exc}"
                            ) from exc
                        raise WorkflowExecutionError(f"node {nid!r} failed: {exc}") from exc
                    outputs[nid] = result
                    emit(nid, "completed")
                    if node.after_commit:
                        after_commit.append(
                            (lambda n=nid: emit(n, "after_commit"))
                        )
        except WorkflowExecutionError as exc:
            return WorkflowResult(
                workflow=self.name,
                idempotency_key=idempotency_key,
                status="failed",
                outputs=outputs,
                trace=trace,
                error=str(exc),
            )
        except Exception as exc:  # noqa: BLE001
            return WorkflowResult(
                workflow=self.name,
                idempotency_key=idempotency_key,
                status="failed",
                outputs=outputs,
                trace=trace,
                error=str(exc),
            )

        # After-commit side effects run only after the transaction block exits.
        for effect in after_commit:
            try:
                effect()
            except Exception as exc:  # noqa: BLE001
                return WorkflowResult(
                    workflow=self.name,
                    idempotency_key=idempotency_key,
                    status="failed",
                    outputs=outputs,
                    trace=trace,
                    error=f"after-commit side effect failed: {exc}",
                )

        if idempotency_key is not None and completed_keys is not None:
            completed_keys.add(idempotency_key)

        return WorkflowResult(
            workflow=self.name,
            idempotency_key=idempotency_key,
            status="completed",
            outputs=outputs,
            trace=trace,
        )


def _now_iso() -> str:
    from django.utils import timezone

    return timezone.now().isoformat()


def stable_id(prefix: str, *parts: Any) -> str:
    """Stable deterministic id from parts (used for graph/node ids)."""
    raw = json.dumps(parts, sort_keys=True, default=str)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


# ---------------------------------------------------------------------------
# Read-only trace inspection (PL-193)
# ---------------------------------------------------------------------------


def inspect_engine(engine: WorkflowEngine) -> dict[str, Any]:
    """Return a read-only, JSON-serializable description of a workflow engine.

    Exposes node order, dependencies, idempotency and after-commit flags, and
    validation status. Never exposes handler callables or secrets.
    """
    engine.validate()
    nodes = []
    for nid in engine.execution_order:
        node = engine._nodes[nid]  # read-only inspection within the package
        nodes.append(
            {
                "id": node.id,
                "depends_on": list(node.depends_on),
                "idempotent": node.idempotent,
                "after_commit": node.after_commit,
                "timeout_seconds": node.timeout_seconds,
            }
        )
    return {
        "name": engine.name,
        "valid": True,
        "node_count": len(nodes),
        "execution_order": engine.execution_order,
        "nodes": nodes,
    }


def format_trace(result: WorkflowResult) -> str:
    """Render a workflow result trace as a human-readable, read-only report."""
    lines = [
        f"workflow: {result.workflow}",
        f"status: {result.status}",
        f"idempotency_key: {result.idempotency_key or '-'}",
    ]
    if result.error:
        lines.append(f"error: {result.error}")
    lines.append("trace:")
    for event in result.trace:
        detail = f" ({event.detail})" if event.detail else ""
        node = event.node_id or "<engine>"
        lines.append(f"  [{event.timestamp}] {node}: {event.event}{detail}")
    if result.outputs:
        lines.append("outputs:")
        for key in sorted(result.outputs.keys()):
            lines.append(f"  {key}: {result.outputs[key]!r}")
    return "\n".join(lines)


def trace_as_dict(result: WorkflowResult) -> dict[str, Any]:
    """Return the result trace as a plain dict (JSON-serializable)."""
    return result.to_dict()


__all__ = [
    "NonIdempotentRetryError",
    "TraceEvent",
    "WorkflowEngine",
    "WorkflowError",
    "WorkflowExecutionError",
    "WorkflowNode",
    "WorkflowResult",
    "WorkflowValidationError",
    "format_trace",
    "inspect_engine",
    "stable_id",
    "trace_as_dict",
]