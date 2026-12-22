"""Executable guide: Recipe model + registry + GuideIndex."""

from django_fusion.guide.index import GuideIndex
from django_fusion.guide.recipe import Recipe
from django_fusion.guide.registry import collect_recipes, get_recipe, registry

__all__ = ["GuideIndex", "Recipe", "collect_recipes", "get_recipe", "registry"]
