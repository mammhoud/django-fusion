"""Tests for native table rendering and optional django-tables2 adapter (PL-175)."""

from __future__ import annotations

import pytest

from django_fusion.fragments.tables.table import NativeTable, TableColumn


def test_escape_user_content_by_default():
    table = NativeTable(
        columns=[TableColumn(key="name", label="Name")],
        rows=[{"name": "<script>alert(1)</script>"}],
    )
    html = table.render()
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_trusted_html_opt_in():
    table = NativeTable(
        columns=[TableColumn(key="body", label="Body", trusted=True)],
        rows=[{"body": "<b>trusted</b>"}],
    )
    html = table.render()
    assert "<b>trusted</b>" in html


def test_formatter_and_empty_state():
    table = NativeTable(
        columns=[TableColumn(key="price", label="Price", formatter=lambda v: f"${v:.2f}")],
        rows=[],
    )
    html = table.render()
    assert "No records found." in html
    assert "<table" not in html


def test_row_actions():
    table = NativeTable(
        columns=[TableColumn(key="name")],
        rows=[{"name": "x"}],
        row_actions={"edit": {"label": "Edit", "url": "/items/1/edit/"}},
    )
    html = table.render()
    assert '/items/1/edit/' in html
    assert "Edit" in html


def test_header_escaping():
    table = NativeTable(
        columns=[TableColumn(key="x", label="<Head>")],
        rows=[{"x": "y"}],
    )
    html = table.render_header()
    assert "&lt;Head&gt;" in html


def test_django_tables2_optional_skip():
    try:
        import django_tables2  # noqa: F401
    except Exception:
        from django_fusion.fragments.tables.table import BaseTable

        with pytest.raises(RuntimeError, match="django-tables2"):
            BaseTable()
    else:
        pytest.skip("django-tables2 installed")
