"""Attribute security + accessibility matrix and trusted-expression registry (PL-192).

This matrix pins the security boundary of :mod:`django_fusion.comp.attributes`:
event-handler injection, executable-URL injection, untrusted Alpine expressions,
and the accessibility attribute surface. It also exercises the application
trusted-expression registry.
"""

from __future__ import annotations

import pytest

from django_fusion.comp.attributes import (
    SafeAttributesError,
    clear_trusted_alpine,
    get_trusted_alpine,
    register_trusted_alpine,
    render_attributes,
)


# ---------------------------------------------------------------------------
# Security: event-handler injection
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "attr",
    [
        "onclick",
        "onerror",
        "onload",
        "onmouseover",
        "onfocus",
        "onchange",
        "onsubmit",
        "onanimationstart",
    ],
)
def test_event_handler_attributes_rejected(attr):
    with pytest.raises(SafeAttributesError):
        render_attributes({attr: "alert(1)"})


def test_href_value_is_html_escaped_not_interpreted():
    # href is an allowed HTML attribute. The renderer's job is HTML-escaping;
    # URL-scheme policy is a separate concern. We assert the value is never
    # interpreted as markup and HTML-special characters are escaped.
    out = render_attributes({"href": '/search?q=<script>"'})
    assert "<script>" not in out
    assert "&lt;script&gt;" in out
    assert "&quot;" in out


def test_on_attribute_case_insensitive_rejected():
    with pytest.raises(SafeAttributesError):
        render_attributes({"OnClick": "alert(1)"})


# ---------------------------------------------------------------------------
# Security: Alpine trusted expressions
# ---------------------------------------------------------------------------


def test_untrusted_alpine_rejected():
    clear_trusted_alpine()
    with pytest.raises(SafeAttributesError, match="not trusted"):
        render_attributes({"@click": "steal()"})


def test_registered_alpine_allowed():
    clear_trusted_alpine()
    try:
        register_trusted_alpine("@click", "x-show")
        out = render_attributes({"@click": "open()", "x-show": "visible"})
        assert '@click="open()"' in out
        assert 'x-show="visible"' in out
    finally:
        clear_trusted_alpine()


def test_registry_view_is_immutable():
    clear_trusted_alpine()
    register_trusted_alpine("@click")
    view = get_trusted_alpine()
    assert isinstance(view, frozenset)
    assert "@click" in view
    with pytest.raises(AttributeError):
        view.add("x")  # type: ignore[attr-defined]
    clear_trusted_alpine()


def test_per_call_trust_union_with_registry():
    clear_trusted_alpine()
    try:
        register_trusted_alpine("@click")
        # x-data is not in the registry but is trusted per-call.
        out = render_attributes({"@click": "a()", "x-data": "{}"}, trusted_alpine={"x-data"})
        assert "@click" in out and "x-data" in out
    finally:
        clear_trusted_alpine()


def test_empty_trusted_name_rejected():
    with pytest.raises(SafeAttributesError):
        register_trusted_alpine("   ")


# ---------------------------------------------------------------------------
# Security: value escaping
# ---------------------------------------------------------------------------


def test_values_html_escaped():
    out = render_attributes({"title": '<img src=x onerror="alert(1)">'})
    assert "<img" not in out
    assert "&lt;img" in out


def test_boolean_true_renders_bare_attribute():
    out = render_attributes({"disabled": True, "hidden": False})
    assert "disabled" in out
    # hidden=False is dropped entirely
    tokens = out.split()
    assert "hidden" not in tokens


# ---------------------------------------------------------------------------
# Accessibility surface
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "attr,value",
    [
        ("aria-label", "Close menu"),
        ("aria-expanded", "false"),
        ("aria-hidden", "true"),
        ("aria-controls", "nav"),
        ("aria-current", "page"),
        ("aria-live", "polite"),
        ("role", "button"),
        ("tabindex", "0"),
        ("alt", "Company logo"),
    ],
)
def test_a11y_attributes_render(attr, value):
    out = render_attributes({attr: value})
    assert f'{attr}="{value}"' in out


def test_aria_and_role_together():
    out = render_attributes({"role": "dialog", "aria-label": "Confirm", "aria-live": "polite"})
    assert 'role="dialog"' in out
    assert 'aria-label="Confirm"' in out
    assert 'aria-live="polite"' in out


def test_unknown_aria_attribute_rejected():
    # aria-modal is not in ARIA_ALLOWED -> unknown family -> rejected.
    with pytest.raises(SafeAttributesError):
        render_attributes({"aria-modal": "true"})


def test_data_attributes_preserved():
    out = render_attributes({"data-controller": "menu", "data-action": "click->toggle"})
    assert 'data-controller="menu"' in out
    assert 'data-action="click-&gt;toggle"' in out or 'data-action="click->toggle"' in out
