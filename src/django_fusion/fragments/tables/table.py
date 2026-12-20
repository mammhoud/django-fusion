from django.db.models import Model
from django.views.generic import ListView

try:
    import django_tables2 as tables
except Exception:  # optional dependency
    tables = None  # type: ignore[assignment]


if tables is not None:

    class BaseTable(tables.Table):
        check_box = tables.columns.CheckBoxColumn()
        model: Model = None

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            if hasattr(self.model, "category"):
                self.base_columns["category"] = tables.Column(
                    accessor="category", verbose_name="Category", orderable=True
                )

else:  # pragma: no cover - optional extra missing

    class BaseTable:  # type: ignore[no-redef]
        """Placeholder when django-tables2 extra is not installed."""

        def __init__(self, *args, **kwargs):
            raise RuntimeError("BaseTable requires the optional django-tables2 dependency.")


class TableView(ListView):
    """Generic list view backed by django-tables2."""
    table_class = None
    template_name = None

    def get_table(self):
        qs = self.get_queryset()
        if self.table_class:
            return self.table_class(qs)
        return None

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["table"] = self.get_table()
        return ctx



from dataclasses import dataclass, field as dc_field
from typing import Any, Callable
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe


@dataclass
class TableColumn:
    key: str
    label: str | None = None
    formatter: Callable[[Any], str] | None = None
    align: str = "left"
    trusted: bool = False  # explicit opt-in for HTML cells


@dataclass
class NativeTable:
    """Minimal native table renderer (no django-tables2 dependency)."""

    columns: list[TableColumn] = dc_field(default_factory=list)
    rows: list[dict[str, Any]] = dc_field(default_factory=list)
    empty_message: str = "No records found."
    row_actions: dict[str, dict[str, str]] = dc_field(default_factory=dict)  # {key: {"label":..., "url":..., "confirm":...}}

    def _format_cell(self, col: TableColumn, value: Any) -> str:
        if col.formatter is not None:
            value = col.formatter(value)
        if col.trusted:
            return str(value) if value is not None else ""
        text = "" if value is None else str(value)
        return escape(text)

    def render_header(self) -> str:
        ths = [
            format_html('<th align="{}">{}</th>', col.align, escape(col.label or col.key))
            for col in self.columns
        ]
        return "<tr>{}</tr>".format("".join(ths))

    def render_row(self, row: dict[str, Any]) -> str:
        tds = [
            format_html('<td align="{}">{}</td>', col.align, mark_safe(self._format_cell(col, row.get(col.key))))
            for col in self.columns
        ]
        if self.row_actions:
            actions = []
            for key, action in self.row_actions.items():
                actions.append(
                    format_html(
                        '<a href="{}" data-action="{}">{}</a>',
                        escape(action.get("url", "#")),
                        escape(key),
                        escape(action.get("label", key)),
                    )
                )
            tds.append(format_html("<td>{}</td>", " ".join(actions)))
        return "<tr>{}</tr>".format("".join(tds))

    def render_empty(self) -> str:
        return format_html('<div class="table-empty">{}</div>', escape(self.empty_message))

    def render(self) -> str:
        if not self.rows:
            return self.render_empty()
        header = self.render_header()
        body = "".join(self.render_row(row) for row in self.rows)
        return f'<table class="native-table"><thead>{header}</thead><tbody>{body}</tbody></table>'
