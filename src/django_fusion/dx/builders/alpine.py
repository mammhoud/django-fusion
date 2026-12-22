"""Alpine attribute builders for the facade (fusion.alpine)."""

from __future__ import annotations

from typing import Any

from django_fusion.dx.buildable import Builder


class AlpineBuilder(Builder):
    def data(self, state: dict[str, Any]) -> "AlpineBuilder":
        clone = self.clone()
        clone._attrs["x-data"] = state
        return clone

    def on(self, event: str, expr: str) -> "AlpineBuilder":
        clone = self.clone()
        clone._attrs[f"x-on:{event}"] = expr
        return clone

    def model(self, name: str) -> "AlpineBuilder":
        return self.option(f"x-model:{name}", True)

    def cloak(self) -> "AlpineBuilder":
        return self.option("x-cloak", True)

    def bind(self, param: str) -> "AlpineBuilder":
        return self.option(f"x-bind:{param}", True)
