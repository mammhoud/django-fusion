"""Opt-in Alpine.js runtime settings.

The master switch defaults to *off*: attribute helpers still render ``x-*``
attributes, but the asset tag emits nothing and no runtime is assumed.  Sites
opt in with ``ALPINE_ENABLED = True`` and pick how the runtime reaches the page
with ``ALPINE_SOURCE`` (``cdn`` | ``bundle`` | ``none``).

Runtime selection order:

1. Per-call tag argument (``source=`` / ``url=``).
2. ``ALPINE_SOURCE``.
3. Fallback ``"cdn"`` when enabled, ``"none"`` when disabled.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from django.conf import settings as django_settings

DEFAULT_VERSION = "3"
DEFAULT_CDN = "https://cdn.jsdelivr.net/npm/alpinejs@{version}/dist/cdn.min.js"
DEFAULT_CDN_CSP = "https://cdn.jsdelivr.net/npm/@alpinejs/csp@{version}/dist/cdn.min.js"
VALID_SOURCES = ("cdn", "bundle", "none")


def _raw_settings() -> tuple[Any, ...]:
    """Read the raw Django settings involved in the Alpine contract."""
    get = lambda name, default: getattr(django_settings, name, default)  # noqa: E731
    return (
        get("ALPINE_ENABLED", False),
        get("ALPINE_SOURCE", "cdn"),
        get("ALPINE_VERSION", DEFAULT_VERSION),
        get("ALPINE_CSP", False),
        get("ALPINE_DEFER", True),
        get("ALPINE_CDN", DEFAULT_CDN),
        get("ALPINE_CDN_CSP", DEFAULT_CDN_CSP),
        get("ALPINE_INTEGRITY", ""),
        get("ALPINE_CROSSORIGIN", "anonymous"),
        get("ALPINE_BUNDLE_ENTRY", "alpine"),
        get("ALPINE_BUNDLE_URL", ""),
        get("ALPINE_BUNDLE_CSP_URL", ""),
        get("ALPINE_PLUGINS", []),
        get("ALPINE_STORES", {}),
    )


@dataclass
class AlpineSettings:
    """Resolved Alpine runtime configuration."""

    enabled: bool = False
    source: str = "cdn"
    version: str = DEFAULT_VERSION
    csp: bool = False
    defer: bool = True
    cdn: str = DEFAULT_CDN
    cdn_csp: str = DEFAULT_CDN_CSP
    integrity: str = ""
    crossorigin: str = "anonymous"
    bundle_entry: str = "alpine"
    bundle_url: str = ""
    bundle_csp_url: str = ""
    plugins: list[str] = field(default_factory=list)
    stores: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_django(cls) -> "AlpineSettings":
        values = _raw_settings()
        instance = cls(
            enabled=bool(values[0]),
            source=str(values[1] or "cdn").strip().lower(),
            version=str(values[2] or DEFAULT_VERSION),
            csp=bool(values[3]),
            defer=bool(values[4]),
            cdn=str(values[5] or DEFAULT_CDN),
            cdn_csp=str(values[6] or DEFAULT_CDN_CSP),
            integrity=str(values[7] or ""),
            crossorigin=str(values[8] or ""),
            bundle_entry=str(values[9] or "alpine"),
            bundle_url=str(values[10] or ""),
            bundle_csp_url=str(values[11] or ""),
            plugins=list(values[12] or []),
            stores=dict(values[13] or {}),
        )
        return instance

    def reset(self) -> None:
        """Reload every field from the current Django settings."""
        fresh = type(self).from_django()
        for name in self.__dataclass_fields__:
            setattr(self, name, getattr(fresh, name))

    def resolve_source(self, source: str | None = None, url: str | None = None) -> str:
        """Resolve the effective runtime source for a tag call."""
        if url:
            return "url"
        if not self.enabled:
            return "none"
        candidate = (source or self.source or "cdn").strip().lower()
        if candidate not in VALID_SOURCES:
            return "cdn"
        return candidate

    def cdn_url(self, csp: bool | None = None) -> str:
        """Return the version-pinned CDN URL for the selected build."""
        use_csp = self.csp if csp is None else bool(csp)
        template = self.cdn_csp if use_csp else self.cdn
        try:
            return template.format(version=self.version)
        except (KeyError, ValueError):
            return template


_settings: AlpineSettings | None = None
_raw_signature: tuple[Any, ...] | None = None


def get_alpine_settings() -> AlpineSettings:
    """Return the process-wide Alpine settings singleton.

    The singleton refreshes itself automatically when Django settings change
    (including ``override_settings`` in tests), so callers never see stale
    configuration while still sharing one mutable object.  ``reset()`` is kept
    for explicit, manual refreshes.
    """
    global _settings, _raw_signature
    signature = _raw_settings()
    if _settings is None:
        _settings = AlpineSettings.from_django()
    elif signature != _raw_signature:
        _settings.reset()
    _raw_signature = signature
    return _settings


def reset_alpine_settings() -> AlpineSettings:
    """Force a reload and return the singleton (test helper)."""
    global _settings, _raw_signature
    _settings = AlpineSettings.from_django()
    _raw_signature = _raw_settings()
    return _settings


def resolve_alpine_settings() -> AlpineSettings:
    """Public alias returning the resolved settings object."""
    return get_alpine_settings()


__all__ = [
    "AlpineSettings",
    "DEFAULT_CDN",
    "DEFAULT_CDN_CSP",
    "DEFAULT_VERSION",
    "VALID_SOURCES",
    "get_alpine_settings",
    "reset_alpine_settings",
    "resolve_alpine_settings",
]
