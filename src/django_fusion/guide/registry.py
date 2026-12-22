"""Recipe registry — collects :class:`Recipe` objects from ``recipes/``."""

from __future__ import annotations

import importlib
from pathlib import Path

from django_fusion.guide.recipe import Recipe


def _iter_recipe_modules():
    package_path = Path(__file__).parent / "recipes"
    if not package_path.is_dir():
        return
    for path in sorted(package_path.glob("*.py")):
        if path.name.startswith("_"):
            continue
        yield path.stem


def collect_recipes() -> list[Recipe]:
    """Import every recipe module and return its ``RECIPES`` list."""
    recipes: list[Recipe] = []
    for module_name in _iter_recipe_modules():
        module = importlib.import_module(f"django_fusion.guide.recipes.{module_name}")
        for recipe in getattr(module, "RECIPES", []):
            recipes.append(recipe)
    return recipes


def get_recipe(id: str) -> Recipe | None:
    for recipe in collect_recipes():
        if recipe.id == id:
            return recipe
    return None


def get_recipes_by_capability(capability: str) -> list[Recipe]:
    return [recipe for recipe in collect_recipes() if capability in recipe.capabilities]


_REGISTRY: list[Recipe] | None = None


def registry() -> list[Recipe]:
    """Return the cached registry (collects once per process)."""
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = collect_recipes()
    return list(_REGISTRY)
