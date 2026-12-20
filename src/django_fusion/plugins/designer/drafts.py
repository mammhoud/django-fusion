"""Reviewable draft generation from validated metadata (PL-182).

Drafts are AI-assisted, review-gated projections. They never write project
files, never apply changes, and never persist anything. Every draft carries
explicit validation and review/approval metadata.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from django_fusion.routes.contracts import ViewSpec


class DraftValidationError(ValueError):
    """Raised when metadata cannot produce a valid draft."""


@dataclass
class Draft:
    kind: str  # "view" | "form" | "table" | "workflow"
    name: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    requires_review: bool = True
    approved: bool = False
    validation_errors: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "name": self.name,
            "content": self.content,
            "metadata": self.metadata,
            "requires_review": self.requires_review,
            "approved": self.approved,
            "validation_errors": list(self.validation_errors),
        }


def _validate_view_spec(spec: ViewSpec) -> list[str]:
    errors: list[str] = []
    if not spec.name or not spec.name.strip():
        errors.append("view name must be non-empty")
    if not spec.methods:
        errors.append("view must declare at least one HTTP method")
    if not spec.response_modes:
        errors.append("view must declare at least one response mode")
    return errors


def generate_view_draft(spec: ViewSpec, *, graph: str | None = None) -> Draft:
    """Generate a reviewable view draft from a validated ViewSpec.

    Never writes files; the caller must review and approve explicitly.
    """
    errors = _validate_view_spec(spec)
    actions = "\n".join(
        f"    # action: {a.name} methods={','.join(sorted(a.methods))}" for a in spec.actions
    )
    lines = [
        f"# Draft view: {spec.name}",
        f"# adapter: {spec.adapter}",
        f"# methods: {','.join(sorted(spec.methods))}",
        f"# response modes: {','.join(sorted(spec.response_modes))}",
    ]
    if spec.route_name:
        lines.append(f"# route_name: {spec.route_name}")
    if actions:
        lines.append(actions)
    if graph:
        lines.append(f"# graph export:\n{graph}")
    return Draft(
        kind="view",
        name=spec.name,
        content="\n".join(lines),
        metadata={
            "source": "validated-metadata",
            "spec": spec.to_dict(),
            "has_graph": graph is not None,
        },
        requires_review=True,
        validation_errors=tuple(errors),
    )


def generate_form_draft(name: str, fields: Iterable[str]) -> Draft:
    """Generate a reviewable form draft from an explicit field list."""
    field_list = [str(f).strip() for f in fields if str(f).strip()]
    errors: list[str] = []
    if not name or not name.strip():
        errors.append("form name must be non-empty")
    if not field_list:
        errors.append("form must declare at least one field")
    lines = [
        f"# Draft form: {name}",
        "from django import forms",
        "",
        f"class {name.title().replace('_', '')}Form(forms.Form):",
    ]
    for field_name in field_list:
        lines.append(f"    {field_name} = None  # TODO: replace with field")
    return Draft(
        kind="form",
        name=name,
        content="\n".join(lines),
        metadata={"fields": field_list, "source": "validated-metadata"},
        requires_review=True,
        validation_errors=tuple(errors),
    )


def generate_table_draft(name: str, columns: Iterable[str]) -> Draft:
    """Generate a reviewable table draft from an explicit column list."""
    column_list = [str(c).strip() for c in columns if str(c).strip()]
    errors: list[str] = []
    if not name or not name.strip():
        errors.append("table name must be non-empty")
    if not column_list:
        errors.append("table must declare at least one column")
    lines = [
        f"# Draft table: {name}",
        "# columns: " + ", ".join(column_list),
    ]
    return Draft(
        kind="table",
        name=name,
        content="\n".join(lines),
        metadata={"columns": column_list, "source": "validated-metadata"},
        requires_review=True,
        validation_errors=tuple(errors),
    )


def generate_workflow_draft(name: str, steps: Iterable[str]) -> Draft:
    """Generate a reviewable workflow configuration draft."""
    step_list = [str(s).strip() for s in steps if str(s).strip()]
    errors: list[str] = []
    if not name or not name.strip():
        errors.append("workflow name must be non-empty")
    if len(step_list) < 1:
        errors.append("workflow must declare at least one step")
    lines = [
        f"# Draft workflow: {name}",
        "# steps (deterministic order):",
    ]
    for i, step in enumerate(step_list, 1):
        lines.append(f"#   {i}. {step}")
    return Draft(
        kind="workflow",
        name=name,
        content="\n".join(lines),
        metadata={"steps": step_list, "source": "validated-metadata"},
        requires_review=True,
        validation_errors=tuple(errors),
    )


__all__ = [
    "Draft",
    "DraftValidationError",
    "generate_form_draft",
    "generate_table_draft",
    "generate_view_draft",
    "generate_workflow_draft",
]