"""Layout resolution bridged to existing layout templates and stacks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django_fusion.routes.contracts import ContractError

_LAYOUT_TEMPLATE_CANDIDATES = (
    "fusion/layouts/{name}.html",
    "layouts/{name}.html",
)


class LayoutError(ContractError):
    """Raised when a page layout cannot be resolved."""


@dataclass(frozen=True)
class LayoutResolution:
    name: str
    template_name: str | None
    stacks: tuple[str, ...] = ()
    source: str = "default"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "template_name": self.template_name,
            "stacks": list(self.stacks),
            "source": self.source,
        }


def _settings_layout_stacks() -> dict[str, Any]:
    try:
        from django.conf import settings

        return dict(getattr(settings, "FUSION_LAYOUT_STACKS", {}) or {})
    except Exception:
        return {}


def _template_exists(template_name: str) -> bool:
    try:
        from django.template.loader import select_template

        select_template([template_name])
        return True
    except Exception:
        return False


def resolve_layout(name: str, *, settings_stacks: dict[str, Any] | None = None) -> LayoutResolution:
    """Resolve a layout using existing templates and ``FUSION_LAYOUT_STACKS``."""
    if not isinstance(name, str) or not name.strip():
        raise LayoutError("layout name must be non-empty")
    normalized = name.strip()
    if any(ch.isspace() for ch in normalized) or "/" in normalized or ".." in normalized:
        raise LayoutError(f"unsafe layout name: {name!r}")
    stacks_map = settings_stacks if settings_stacks is not None else _settings_layout_stacks()
    raw_stacks = stacks_map.get(normalized, ())
    if isinstance(raw_stacks, str):
        stacks = (raw_stacks,)
    else:
        stacks = tuple(str(item) for item in (raw_stacks or ()))

    template_name = None
    for candidate in _LAYOUT_TEMPLATE_CANDIDATES:
        resolved = candidate.format(name=normalized)
        if _template_exists(resolved):
            template_name = resolved
            break

    source = "settings" if normalized in stacks_map else "default"
    if template_name is None and not stacks and normalized != "default":
        # Unknown layout still resolves deterministically to no template/stacks;
        # validation callers can decide whether that is an error.
        source = "unresolved"
    return LayoutResolution(
        name=normalized,
        template_name=template_name,
        stacks=stacks,
        source=source,
    )


__all__ = ["LayoutError", "LayoutResolution", "resolve_layout"]
