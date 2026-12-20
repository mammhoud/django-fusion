"""Tests for query pagination/filter allowlists (PL-178)."""

from __future__ import annotations

import pytest

from django_fusion.routes.models.crud import (
    paginate_queryset,
    validate_filter_fields,
    validate_ordering_field,
    validate_search_fields,
)


def _list_data(n: int):
    return list(range(n))


def test_page_size_bounded():
    page = paginate_queryset(_list_data(100), page=1, per_page=1000, max_per_page=100)
    assert page.paginator.per_page == 100
    assert len(page.object_list) == 100


def test_invalid_page_falls_back_to_last():
    page = paginate_queryset(_list_data(10), page=99, per_page=5)
    assert page.number == page.paginator.num_pages


def test_invalid_per_page_defaults():
    page = paginate_queryset(_list_data(10), page=1, per_page="bad", max_per_page=100)
    assert page.paginator.per_page == 25


def test_lazy_queryset_not_materialized_until_slice():
    calls = {"count": 0, "evaluated": False}

    class FakeQS(list):
        def __init__(self, data):
            super().__init__(data)

        def __getitem__(self, item):
            calls["evaluated"] = True
            return super().__getitem__(item)

    qs = FakeQS(range(50))
    paginator_module = __import__("django.core.paginator", fromlist=["Paginator"])
    paginator = paginator_module.Paginator(qs, 10)
    # construction should not call __getitem__
    assert calls["evaluated"] is False
    page = paginator.page(2)
    list(page.object_list)
    assert calls["evaluated"] is True


def test_ordering_allowlist():
    allowed = {"name", "-name", "created"}
    assert validate_ordering_field("name", allowed) == "name"
    assert validate_ordering_field("-created", allowed) == "-created"
    with pytest.raises(ValueError):
        validate_ordering_field("secret", allowed)
    with pytest.raises(ValueError):
        validate_ordering_field("__gt", allowed)


def test_filter_allowlist():
    allowed = {"status", "category"}
    assert validate_filter_fields({"status": "ok"}, allowed) == {"status": "ok"}
    with pytest.raises(ValueError):
        validate_filter_fields({"status": "ok", "secret": "x"}, allowed)


def test_search_field_allowlist():
    allowed = {"name", "description"}
    assert validate_search_fields(["name"], allowed) == ["name"]
    with pytest.raises(ValueError):
        validate_search_fields(["secret"], allowed)
