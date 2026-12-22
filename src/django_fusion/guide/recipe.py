"""Recipe model for the executable guide."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Recipe:
    """One executable guide entry.

    Attributes:
        id: Stable identifier (``htmx.search``).
        title: Human title.
        capabilities: Keywords used by ``fusion.guide.search`` / filters.
        why: One-line rationale.
        server: Server-side description (Python / template).
        client: Client-side (Alpine / HTMX) description.
        template: A Django template snippet.
        url: URL pattern snippet.
        checks: Executable assertion strings (run by ``check``).
        pitfalls: Known gotchas.
    """

    id: str
    title: str
    capabilities: tuple[str, ...]
    why: str
    server: str = ""
    client: str = ""
    template: str = ""
    url: str = ""
    checks: tuple[str, ...] = field(default_factory=tuple)
    pitfalls: tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "capabilities": list(self.capabilities),
            "why": self.why,
            "server": self.server,
            "client": self.client,
            "template": self.template,
            "url": self.url,
            "checks": list(self.checks),
            "pitfalls": list(self.pitfalls),
        }
