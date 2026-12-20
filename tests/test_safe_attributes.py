"""Tests for structured safe HTML/ARIA/HTMX/Alpine attributes (PL-176)."""

from __future__ import annotations

import pytest

from django_fusion.comp.attributes import (
    AttributeSpec,
    SafeAttributes,
    SafeAttributesError,
    render_attributes,
)


def test_render_basic_html_attributes():
    attrs = SafeAttributes({
        "class": "btn",
        "id": "submit",
        "disabled": True,
    })
    rendered = render_attributes(attrs)
    assert 'class="btn"' in rendered
    assert 'id="submit"' in rendered
    assert "disabled" in rendered


def test_render_escapes_values():
    attrs = SafeAttributes({"title": "<script>"})
    rendered = render_attributes(attrs)
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered


def test_aria_allowed():
    attrs = SafeAttributes({"aria-label": "Close", "aria-expanded": "false"})
    rendered = render_attributes(attrs)
    assert 'aria-label="Close"' in rendered
    assert 'aria-expanded="false"' in rendered


def test_data_hooks_allowed():
    attrs = SafeAttributes({"data-controller": "modal", "data-target": "#x"})
    rendered = render_attributes(attrs)
    assert 'data-controller="modal"' in rendered


def test_htmx_allowed():
    attrs = SafeAttributes({"hx-get": "/x/", "hx-target": "#main", "hx-swap": "innerHTML"})
    rendered = render_attributes(attrs)
    assert 'hx-get="/x/"' in rendered
    assert 'hx-target="#main"' in rendered


def test_alpine_allowed_registered_expression():
    attrs = SafeAttributes({
        "x-data": "{}",
        "@click": "increment",
        ":class": "active",
    }, trusted_alpine={"@click", ":class", "x-data"})
    rendered = render_attributes(attrs)
    assert "@click" in rendered
    assert ":class" in rendered
    assert "x-data" in rendered


def test_alpine_rejected_when_untrusted():
    attrs = SafeAttributes({"@click": "alert(1)"})
    with pytest.raises(SafeAttributesError):
        render_attributes(attrs)


def test_unknown_or_unsafe_attribute_rejected():
    attrs = SafeAttributes({"onclick": "alert(1)"})
    with pytest.raises(SafeAttributesError):
        render_attributes(attrs)


def test_boolean_false_removed():
    attrs = SafeAttributes({"disabled": False, "class": "x"})
    rendered = render_attributes(attrs)
    assert "disabled" not in rendered


def test_attribute_spec_validation():
    spec = AttributeSpec("hx-get")
    assert spec.family == "hx"
    with pytest.raises(SafeAttributesError):
        AttributeSpec("onclick")
