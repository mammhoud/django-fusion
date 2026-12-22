"""GuideIndex — introspected view over the recipe registry."""

from __future__ import annotations

from typing import Any

from django_fusion.guide.registry import collect_recipes
from django_fusion.guide.recipe import Recipe


class GuideIndex:
    """Every recipe, searchable by id, title, capability, or body."""

    def __init__(self, recipes: list[Recipe] | None = None) -> None:
        self._recipes = collect_recipes() if recipes is None else list(recipes)

    def all(self) -> list[Recipe]:
        return list(self._recipes)

    def get(self, id: str) -> Recipe | None:
        for recipe in self._recipes:
            if recipe.id == id:
                return recipe
        return None

    def search(self, query: str) -> list[Recipe]:
        q = query.strip().lower()
        if not q:
            return []
        return [
            recipe
            for recipe in self._recipes
            if q in recipe.id.lower()
            or q in recipe.title.lower()
            or q in recipe.why.lower()
            or any(q in cap.lower() for cap in recipe.capabilities)
        ]

    def for_capability(self, capability: str) -> list[Recipe]:
        return [recipe for recipe in self._recipes if capability in recipe.capabilities]

    def capabilities(self) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for recipe in self._recipes:
            for cap in recipe.capabilities:
                result.setdefault(cap, []).append(recipe.id)
        return result

    def check(self) -> dict[str, Any]:
        failures: list[str] = []
        namespace = {"recipe": None}
        try:
            from django_fusion.dx.fusion import fusion  # noqa: PLC0415

            namespace["fusion"] = fusion
        except Exception:  # noqa: BLE001
            pass
        for recipe in self._recipes:
            namespace["recipe"] = recipe
            for check in recipe.checks:
                try:
                    if not eval(check, namespace):  # noqa: S307
                        failures.append(f"{recipe.id}: check failed: {check}")
                except Exception as exc:  # noqa: BLE001
                    failures.append(f"{recipe.id}: check error: {check} ({exc})")
        return {"ok": not failures, "failures": failures}
