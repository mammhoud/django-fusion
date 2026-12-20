"""Tests for deterministic workflow engine (PL-180)."""

from __future__ import annotations

import pytest

from django_fusion.services.workflows import (
    WorkflowEngine,
    WorkflowNode,
    WorkflowValidationError,
)

# The engine wraps execution in transaction.atomic(); the suite's sqlite
# in-memory DB is prepared by tests/_django_settings.py (migrate --run-syncdb).
pytestmark = pytest.mark.django_db


def _node(nid: str, value: int, deps: tuple[str, ...] = (), **kw) -> WorkflowNode:
    def handler(payload, outputs=None, **kwargs):
        return value

    return WorkflowNode(id=nid, handler=handler, depends_on=deps, **kw)


def test_deterministic_topological_order():
    nodes = [
        _node("c", 3, deps=("a", "b")),
        _node("a", 1),
        _node("b", 2, deps=("a",)),
    ]
    engine = WorkflowEngine(nodes, name="test")
    assert engine.execution_order == ["a", "b", "c"]


def test_duplicate_ids_rejected():
    with pytest.raises(WorkflowValidationError, match="duplicate"):
        WorkflowEngine([_node("a", 1), _node("a", 2)])


def test_unknown_dependency_rejected():
    with pytest.raises(WorkflowValidationError, match="unknown node"):
        WorkflowEngine([_node("a", 1, deps=("missing",))])


def test_cycle_rejected():
    with pytest.raises(WorkflowValidationError, match="cycle"):
        WorkflowEngine([_node("a", 1, deps=("b",)), _node("b", 2, deps=("a",))])


def test_node_limit_enforced():
    nodes = [_node(f"n{i}", i) for i in range(6)]
    with pytest.raises(WorkflowValidationError, match="max node limit"):
        WorkflowEngine(nodes, max_nodes=5)


def test_successful_run_and_outputs():
    engine = WorkflowEngine([_node("a", 1), _node("b", 2, deps=("a",))], name="test")
    result = engine.run({})
    assert result.status == "completed"
    assert result.outputs == {"a": 1, "b": 2}
    events = [e.event for e in result.trace]
    assert events.count("start") == 2
    assert events.count("completed") == 2


def test_failure_rolls_back_and_normalizes():
    def failing(payload, outputs=None, **kwargs):
        raise ValueError("boom")

    nodes = [
        _node("a", 1),
        WorkflowNode(id="b", handler=failing, depends_on=("a",)),
    ]
    engine = WorkflowEngine(nodes, name="test")
    result = engine.run({})
    assert result.status == "failed"
    assert "boom" in result.error
    failed = [e for e in result.trace if e.event == "failed"]
    assert failed and failed[0].node_id == "b"


def test_non_idempotent_node_failure_marked():
    def failing(payload, outputs=None, **kwargs):
        raise ValueError("boom")

    nodes = [
        WorkflowNode(id="a", handler=failing, idempotent=False),
    ]
    engine = WorkflowEngine(nodes, name="test")
    result = engine.run({})
    assert result.status == "failed"
    assert "not idempotent" in result.error


def test_idempotency_key_skips_completed():
    engine = WorkflowEngine([_node("a", 1)], name="test")
    completed: set[str] = set()
    first = engine.run({}, idempotency_key="k1", completed_keys=completed)
    assert first.status == "completed"
    second = engine.run({}, idempotency_key="k1", completed_keys=completed)
    assert second.status == "skipped_idempotent"


def test_after_commit_side_effect_runs_after_transaction():
    side_effects: list[str] = []

    def notify(payload, outputs=None, **kwargs):
        side_effects.append("notified")
        return "ok"

    engine = WorkflowEngine(
        [WorkflowNode(id="n", handler=notify, after_commit=True)],
        name="test",
    )
    result = engine.run({})
    assert result.status == "completed"
    assert side_effects == ["notified"]
    assert any(e.event == "after_commit" for e in result.trace)


def test_trace_events_have_required_fields():
    engine = WorkflowEngine([_node("a", 1)], name="test")
    result = engine.run({})
    for event in result.trace:
        d = event.to_dict()
        assert set(d.keys()) == {"workflow", "node_id", "event", "timestamp", "detail"}
        assert d["workflow"] == "test"


def test_no_eval_of_string_handlers():
    # The engine only accepts callables; strings are rejected at registration.
    with pytest.raises(WorkflowValidationError, match="callable"):
        WorkflowNode(id="bad", handler="os.system('rm -rf /')")  # type: ignore[arg-type]


def test_inspect_engine_read_only():
    from django_fusion.services.workflows import inspect_engine

    engine = WorkflowEngine(
        [_node("a", 1), _node("b", 2, deps=("a",), after_commit=True, idempotent=False)],
        name="inspect-me",
    )
    info = inspect_engine(engine)
    assert info["name"] == "inspect-me"
    assert info["valid"] is True
    assert info["execution_order"] == ["a", "b"]
    assert info["node_count"] == 2
    b_node = next(n for n in info["nodes"] if n["id"] == "b")
    assert b_node["after_commit"] is True
    assert b_node["idempotent"] is False
    assert b_node["depends_on"] == ["a"]
    # No handler/callable leaked.
    assert all("handler" not in n for n in info["nodes"])


def test_format_trace_and_dict():
    from django_fusion.services.workflows import format_trace, trace_as_dict

    engine = WorkflowEngine([_node("a", 1)], name="trace-me")
    result = engine.run({})
    text = format_trace(result)
    assert "workflow: trace-me" in text
    assert "status: completed" in text
    assert "a: start" in text
    as_dict = trace_as_dict(result)
    assert isinstance(as_dict, dict)
    assert as_dict["status"] == "completed"
