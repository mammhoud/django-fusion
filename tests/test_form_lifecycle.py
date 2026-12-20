"""Form lifecycle tests (PL-174)."""

from __future__ import annotations

from django import forms

from django_fusion.fragments.forms.forms import (
    FormLifecycle,
    build_formset,
    generate_idempotency_token,
)


class ItemForm(forms.Form):
    name = forms.CharField(max_length=50)
    qty = forms.IntegerField(min_value=1)


class UploadForm(forms.Form):
    name = forms.CharField(max_length=50)
    attachment = forms.FileField(required=False)


def test_unbound_and_bound_state():
    lifecycle = FormLifecycle(ItemForm)
    unbound = lifecycle.bind()
    assert not unbound.is_bound
    assert unbound.is_valid() is False  # unbound

    bound = lifecycle.bind(data={"name": "x", "qty": "2"})
    assert bound.is_bound
    assert bound.is_valid() is True
    assert bound.cleaned_data["name"] == "x"


def test_prefix_and_initial():
    lifecycle = FormLifecycle(ItemForm, prefix="item", initial={"name": "default", "qty": 1})
    form = lifecycle.bind()
    assert form.prefix == "item"
    assert form.initial["name"] == "default"
    bound = lifecycle.bind(data={"item-name": "ok", "item-qty": "3"})
    assert bound.is_valid() is True
    assert bound.cleaned_data["qty"] == 3


def test_invalid_submission_errors_escaped_by_django():
    lifecycle = FormLifecycle(ItemForm)
    form = lifecycle.bind(data={"name": "", "qty": "bad"})
    assert not form.is_valid()
    assert "name" in form.errors
    assert "qty" in form.errors


def test_formset_build_and_validation():
    ItemFormSet = forms.formset_factory(ItemForm, extra=1)
    formset = build_formset(ItemFormSet, data={
        "form-TOTAL_FORMS": "1",
        "form-INITIAL_FORMS": "0",
        "form-MIN_NUM_FORMS": "0",
        "form-MAX_NUM_FORMS": "1000",
        "form-0-name": "A",
        "form-0-qty": "1",
    })
    assert formset.is_valid()
    assert formset.cleaned_data[0]["name"] == "A"


def test_file_upload_binding():
    from django.core.files.uploadedfile import SimpleUploadedFile

    lifecycle = FormLifecycle(UploadForm)
    f = SimpleUploadedFile("t.txt", b"hello", content_type="text/plain")
    form = lifecycle.bind(data={"name": "doc"}, files={"attachment": f})
    assert form.is_valid()
    assert form.cleaned_data["attachment"].name == "t.txt"


def test_idempotency_token_generation_and_check():
    token1 = generate_idempotency_token()
    token2 = generate_idempotency_token()
    assert token1 != token2
    assert len(token1) >= 16
    lifecycle = FormLifecycle(ItemForm, idempotency_token=token1)
    assert lifecycle.idempotency_token == token1
    # same token should be detected as duplicate when seen
    seen = set()
    assert lifecycle.check_idempotency(seen) is True
    assert lifecycle.check_idempotency(seen) is False
