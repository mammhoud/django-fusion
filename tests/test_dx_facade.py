"""Tests for the fusion facade, guide registry, and builder contract (REC-04)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import django_fusion
from django_fusion.dx.buildable import Builder
from django_fusion.dx.builders.alpine import AlpineBuilder
from django_fusion.dx.builders.htmx import HtmxBuilder
from django_fusion.guide import GuideIndex, collect_recipes, get_recipe


def test_facade_exported_from_package_root():
    assert django_fusion.fusion is not None


def test_facade_htmx_chain():
    builder = django_fusion.fusion.htmx.post("/cart/add").target("#cart").swap("outerHTML")
    assert isinstance(builder, HtmxBuilder)
    assert builder.attrs == {
        "hx-post": "/cart/add",
        "hx-target": "#cart",
        "hx-swap": "outerHTML",
    }
    html = str(builder)
    assert 'hx-post="/cart/add"' in html
    assert 'hx-target="#cart"' in html
    assert 'hx-swap="outerHTML"' in html


def test_facade_alpine_chain():
    builder = django_fusion.fusion.alpine.data({"open": False}).on("click", "open = !open")
    assert isinstance(builder, AlpineBuilder)
    assert "x-data" in builder.attrs
    assert "x-on:click" in builder.attrs
    assert "x-data=" in str(builder)
    assert 'x-on:click="open = !open"' in str(builder)


def test_guide_index_lists_recipes():
    index = GuideIndex()
    ids = [recipe.id for recipe in index.all()]
    assert "htmx.search" in ids
    assert "alpine.toggle" in ids


def test_guide_get_and_search():
    assert get_recipe("htmx.search") is not None
    index = GuideIndex()
    found = index.search("search")
    assert any(recipe.id == "htmx.search" for recipe in found)
    by_capability = index.for_capability("alpine")
    assert any(recipe.id == "alpine.toggle" for recipe in by_capability)


def test_recipe_as_dict():
    recipe = get_recipe("alpine.toggle")
    data = recipe.as_dict()
    assert data["id"] == "alpine.toggle"
    assert "why" in data


def test_collect_recipes():
    assert len(collect_recipes()) >= 2


def test_builder_contract():
    builder = HtmxBuilder({"hx-get": "/x"})
    assert isinstance(builder, Builder)
    assert builder.dict() == {"hx-get": "/x"}
    assert 'hx-get="/x"' in builder.__html__()


def test_builder_option_is_immutable():
    base = HtmxBuilder({"hx-get": "/x"})
    changed = base.option("hx-target", "#a")
    assert "hx-target" not in base.attrs
    assert "hx-target" in changed.attrs


def test_builder_validation_errors():
    with pytest.raises(ValueError):
        HtmxBuilder().target("<script>")
    with pytest.raises(ValueError):
        HtmxBuilder().swap("bogus")
    with pytest.raises(ValueError):
        HtmxBuilder().trigger('bad "quote"')


def test_recipe_corpus_meets_dod():
    """REQ-05: the executable corpus ships 40+ recipes (cheatsheet-and-cookbook DoD)."""
    assert len(collect_recipes()) >= 40


def test_cookbook_ids_match_registry():
    """REQ-06: every DF-037 row maps to a registered recipe id and vice versa."""
    cookbook = Path(__file__).resolve().parent.parent / "docs" / "37-cookbook.md"
    text = cookbook.read_text(encoding="utf-8")
    ids_in_cookbook = set(re.findall(r"^\| `([a-z][a-z0-9_.]*)` \|", text, re.MULTILINE))
    registry_ids = {recipe.id for recipe in collect_recipes()}
    assert ids_in_cookbook == registry_ids


def test_guide_checks_pass():
    """The whole corpus's executable checks must pass (fusion_guide --check)."""
    report = GuideIndex().check()
    assert report["ok"], report["failures"]
