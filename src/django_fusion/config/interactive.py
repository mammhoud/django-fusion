"""Unified HTMX + Alpine interactive configuration.

One nested, validated, preset-aware settings object replaces scattered
booleans.  ``FUSION_HTMX`` / ``FUSION_ALPINE`` remain as shorthands that merge
into ``FUSION_INTERACTIVE``.

Resolution order
----------------
1. Framework defaults.
2. Preset (``FUSION_INTERACTIVE_PRESET``).
3. ``FUSION_INTERACTIVE`` (deep merge).
4. ``FUSION_HTMX`` / ``FUSION_ALPINE`` shorthands (deep merge).
"""

from __future__ import annotations

import copy
import difflib
import importlib
import json
import warnings
from dataclasses import dataclass, field
from typing import Any

from django.conf import settings as django_settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.safestring import SafeString, mark_safe

#: Built-in HTMX extension names (also resolvable from ``htmx.org/dist/ext``).
BUILTIN_EXTENSIONS = (
    "head-support",
    "idiomorph",
    "response-targets",
    "loading-states",
    "json-enc",
    "preload",
    "sse",
    "ws",
    "multi-swap",
)

DEFAULT_HTMX_VERSION = "2.0.4"
DEFAULT_HTMX_CDN = "https://unpkg.com/htmx.org@{version}/dist/htmx.min.js"
DEFAULT_HTMX_CDN_EXT = "https://unpkg.com/htmx.org@{version}/dist/ext/{ext}.js"
VALID_SOURCES = ("cdn", "bundle", "none")
MORPH_MODES = ("idiomorph", "alpine", "none")

DEFAULT_HTMX_CONFIG: dict[str, Any] = {
    "defaultSwapStyle": "innerHTML",
    "defaultSwapDelay": 0,
    "defaultSettleDelay": 20,
    "historyCacheSize": 10,
    "refreshOnHistoryMiss": False,
    "indicatorClass": "htmx-indicator",
    "requestClass": "htmx-request",
    "includeIndicatorStyles": False,
    "timeout": 0,
    "withCredentials": False,
    "allowEval": False,
    "allowScriptTags": False,
    "globalViewTransitions": False,
    "methodsThatUseUrlParams": ["get"],
}


class _ConfigMixin:
    """Tiny validation helper shared by the nested dataclasses."""

    _prefix: str = ""

    def _unknown(self, data: dict[str, Any], known: set[str]) -> None:
        for key in data:
            if key in known:
                continue
            matches = difflib.get_close_matches(str(key), sorted(known), n=1)
            hint = f" Did you mean {matches[0]!r}?" if matches else ""
            warnings.warn(
                f"Unknown FUSION_INTERACTIVE key {self._prefix}{key!r}.{hint}",
                UserWarning,
                stacklevel=4,
            )

    def _require_type(self, path: str, value: Any, expected: type | tuple[type, ...]) -> None:
        if not isinstance(value, expected):
            raise ImproperlyConfigured(
                f"FUSION_INTERACTIVE.{path} must be {getattr(expected, '__name__', expected)}; "
                f"got {type(value).__name__}"
            )


@dataclass
class HtmxInteractionConfig(_ConfigMixin):
    enabled: bool = True
    source: str = "cdn"
    version: str = DEFAULT_HTMX_VERSION
    cdn_url: str = DEFAULT_HTMX_CDN
    integrity: str = ""
    crossorigin: str = "anonymous"
    defer: bool = True
    extensions: list[str] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=lambda: copy.deepcopy(DEFAULT_HTMX_CONFIG))
    defaults: dict[str, Any] = field(
        default_factory=lambda: {
            "swap": "innerHTML",
            "target": "this",
            "indicator": "#fusion-global-indicator",
        }
    )
    csrf: dict[str, Any] = field(
        default_factory=lambda: {
            "enabled": True,
            "header": "X-CSRFToken",
            "cookie": "csrftoken",
            "inject": "configRequest",
        }
    )
    history: dict[str, Any] = field(
        default_factory=lambda: {"enabled": True, "push": True, "replace": False}
    )
    security: dict[str, Any] = field(
        default_factory=lambda: {"nonce": None, "trusted_types": False, "allow_remote": False}
    )

    _prefix = "htmx."

    @classmethod
    def from_mapping(cls, data: dict[str, Any] | None) -> HtmxInteractionConfig:
        obj = cls()
        if not isinstance(data, dict):
            return obj
        obj._apply(data)
        return obj

    def _apply(self, data: dict[str, Any]) -> None:
        known = {
            "enabled", "source", "version", "cdn_url", "integrity", "crossorigin",
            "defer", "extensions", "config", "defaults", "csrf", "history", "security",
        }
        self._unknown(data, known)
        for key in ("enabled",):
            if key in data:
                self._require_type(f"htmx.{key}", data[key], bool)
                setattr(self, key, data[key])
        for key in ("source", "version", "cdn_url", "integrity", "crossorigin"):
            if key in data:
                self._require_type(f"htmx.{key}", data[key], str)
                setattr(self, key, str(data[key]))
        if "defer" in data:
            self._require_type("htmx.defer", data["defer"], bool)
            self.defer = data["defer"]
        if "extensions" in data:
            self._require_type("htmx.extensions", data["extensions"], (list, tuple))
            self.extensions = [str(item) for item in data["extensions"]]
        for key in ("config", "defaults", "csrf", "history", "security"):
            if key in data:
                self._require_type(f"htmx.{key}", data[key], dict)
                merged = copy.deepcopy(getattr(self, key))
                merged.update(data[key])
                setattr(self, key, merged)
        self._validate()

    def _validate(self) -> None:
        if self.source not in VALID_SOURCES:
            raise ImproperlyConfigured(
                f"FUSION_INTERACTIVE.htmx.source must be one of {VALID_SOURCES}; "
                f"got {self.source!r}"
            )
        if self.source == "cdn" and not self.cdn_url and self.enabled:
            raise ImproperlyConfigured(
                "FUSION_INTERACTIVE.htmx.source='cdn' requires htmx.cdn_url"
            )
        if self.source == "cdn" and not self.integrity:
            try:
                is_debug = bool(getattr(django_settings, "DEBUG", True))
            except Exception:  # noqa: BLE001
                is_debug = True
            if not is_debug:
                warnings.warn(
                    "FUSION_INTERACTIVE.htmx.integrity is empty in production; "
                    "add a Subresource Integrity hash for the CDN runtime.",
                    UserWarning,
                    stacklevel=5,
                )
        for extension in self.extensions:
            if not _valid_extension(extension):
                raise ImproperlyConfigured(
                    f"FUSION_INTERACTIVE.htmx.extensions entry {extension!r} is not a "
                    f"built-in extension ({', '.join(BUILTIN_EXTENSIONS)}) or an "
                    "importable dotted path"
                )

    def cdn_script_url(self) -> str:
        try:
            return self.cdn_url.format(version=self.version)
        except (KeyError, ValueError):
            return self.cdn_url

    def extension_url(self, extension: str) -> str | None:
        if extension in BUILTIN_EXTENSIONS:
            return DEFAULT_HTMX_CDN_EXT.format(version=self.version, ext=extension)
        return None

    def as_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "source": self.source,
            "version": self.version,
            "cdn_url": self.cdn_script_url(),
            "extensions": list(self.extensions),
            "config": copy.deepcopy(self.config),
            "defaults": copy.deepcopy(self.defaults),
            "csrf": copy.deepcopy(self.csrf),
            "history": copy.deepcopy(self.history),
        }


def _valid_extension(extension: str) -> bool:
    if extension in BUILTIN_EXTENSIONS:
        return True
    if "." not in extension:
        return False
    module_name = extension.rsplit(".", 1)[0]
    try:
        importlib.import_module(module_name)
    except Exception:  # noqa: BLE001
        return False
    return True


@dataclass
class AlpineInteractionConfig(_ConfigMixin):
    enabled: bool = False
    source: str = "cdn"
    version: str = "3"
    csp: bool = False
    plugins: list[str] = field(default_factory=list)
    stores: dict[str, Any] = field(default_factory=dict)

    _prefix = "alpine."

    @classmethod
    def from_mapping(cls, data: dict[str, Any] | None) -> AlpineInteractionConfig:
        obj = cls()
        if not isinstance(data, dict):
            return obj
        obj._apply(data)
        return obj

    def _apply(self, data: dict[str, Any]) -> None:
        self._unknown(data, {"enabled", "source", "version", "csp", "plugins", "stores"})
        if "enabled" in data:
            self._require_type("alpine.enabled", data["enabled"], bool)
            self.enabled = data["enabled"]
        for key in ("source", "version"):
            if key in data:
                self._require_type(f"alpine.{key}", data[key], str)
                setattr(self, key, str(data[key]))
        if "csp" in data:
            self._require_type("alpine.csp", data["csp"], bool)
            self.csp = data["csp"]
        if "plugins" in data:
            self._require_type("alpine.plugins", data["plugins"], (list, tuple))
            self.plugins = [str(item) for item in data["plugins"]]
        if "stores" in data:
            self._require_type("alpine.stores", data["stores"], dict)
            self.stores = copy.deepcopy(data["stores"])
        if self.source not in VALID_SOURCES:
            raise ImproperlyConfigured(
                f"FUSION_INTERACTIVE.alpine.source must be one of {VALID_SOURCES}; "
                f"got {self.source!r}"
            )

    def as_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "source": self.source,
            "version": self.version,
            "csp": self.csp,
            "plugins": list(self.plugins),
            "stores": copy.deepcopy(self.stores),
        }


@dataclass
class BridgeConfig(_ConfigMixin):
    enabled: bool = True
    init_tree: bool = True
    destroy_tree: bool = True
    morph: str = "idiomorph"
    event_prefix: str = "fusion:"
    stores: bool = True
    magics: bool = True
    sync_vals: bool = True
    inject_csrf: bool = True
    busy_indicator: bool = True
    error_toast: bool = True
    focus: bool = True
    scroll: str = "preserve"

    _prefix = "bridge."

    @classmethod
    def from_mapping(cls, data: dict[str, Any] | None) -> BridgeConfig:
        obj = cls()
        if not isinstance(data, dict):
            return obj
        obj._apply(data)
        return obj

    def _apply(self, data: dict[str, Any]) -> None:
        known = set(self.__dataclass_fields__)
        self._unknown(data, known)
        for key, value in data.items():
            if key not in known:
                continue
            if key in ("morph", "event_prefix", "scroll"):
                self._require_type(f"bridge.{key}", value, str)
                setattr(self, key, str(value))
            else:
                self._require_type(f"bridge.{key}", value, bool)
                setattr(self, key, bool(value))
        if self.morph not in MORPH_MODES:
            raise ImproperlyConfigured(
                f"FUSION_INTERACTIVE.bridge.morph must be one of {MORPH_MODES}; "
                f"got {self.morph!r}"
            )

    def as_dict(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in self.__dataclass_fields__}


@dataclass
class AssetsConfig(_ConfigMixin):
    auto_emit: bool = True
    nonce: str | None = None
    preload: bool = True

    _prefix = "assets."

    @classmethod
    def from_mapping(cls, data: dict[str, Any] | None) -> AssetsConfig:
        obj = cls()
        if not isinstance(data, dict):
            return obj
        obj._apply(data)
        return obj

    def _apply(self, data: dict[str, Any]) -> None:
        self._unknown(data, {"auto_emit", "nonce", "preload"})
        for key in ("auto_emit", "preload"):
            if key in data:
                self._require_type(f"assets.{key}", data[key], bool)
                setattr(self, key, bool(data[key]))
        if "nonce" in data and data["nonce"] is not None:
            self._require_type("assets.nonce", data["nonce"], str)
            self.nonce = data["nonce"]

    def as_dict(self) -> dict[str, Any]:
        return {"auto_emit": self.auto_emit, "nonce": self.nonce, "preload": self.preload}


PRESETS: dict[str, dict[str, Any]] = {
    "fusion-htmx": {
        "enabled": True,
        "htmx": {"enabled": True, "source": "cdn"},
        "alpine": {"enabled": False},
        "bridge": {"enabled": False},
    },
    "fusion-alpine": {
        "enabled": True,
        "htmx": {"enabled": False},
        "alpine": {"enabled": True, "source": "cdn"},
        "bridge": {"enabled": False},
    },
    "fusion-hypermedia": {
        "enabled": True,
        "htmx": {"enabled": True, "source": "cdn"},
        "alpine": {"enabled": True, "source": "cdn"},
        "bridge": {"enabled": True},
    },
    "fusion-spa": {
        "enabled": True,
        "htmx": {"enabled": False},
        "alpine": {"enabled": True, "source": "cdn"},
        "bridge": {"enabled": False},
    },
    "fusion-desktop": {
        "enabled": True,
        "htmx": {"enabled": True, "source": "bundle"},
        "alpine": {"enabled": True, "source": "bundle"},
        "bridge": {"enabled": True},
    },
    "fusion-none": {
        "enabled": False,
        "htmx": {"enabled": False},
        "alpine": {"enabled": False},
        "bridge": {"enabled": False},
    },
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


@dataclass
class InteractiveSettings:
    """Resolved interactive runtime configuration."""

    enabled: bool = True
    htmx: HtmxInteractionConfig = field(default_factory=HtmxInteractionConfig)
    alpine: AlpineInteractionConfig = field(default_factory=AlpineInteractionConfig)
    bridge: BridgeConfig = field(default_factory=BridgeConfig)
    assets: AssetsConfig = field(default_factory=AssetsConfig)
    version: str = "1"

    def as_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "htmx": self.htmx.as_dict(),
            "alpine": self.alpine.as_dict(),
            "bridge": self.bridge.as_dict(),
            "assets": self.assets.as_dict(),
            "version": self.version,
        }

    def emit_script(self, nonce: str | None = None) -> SafeString:
        """Return the ``window.__FUSION_INTERACTIVE__`` bootstrap script."""
        payload = self.as_dict()
        # Bridge configuration only exposes what the JS layer needs.
        payload["htmx"] = {
            "enabled": self.htmx.enabled,
            "config": self.htmx.config,
            "csrf": self.htmx.csrf,
            "defaults": self.htmx.defaults,
            "extensions": self.htmx.extensions,
            "history": self.htmx.history,
            "source": self.htmx.source,
        }
        payload["alpine"] = {
            "enabled": self.alpine.enabled,
            "plugins": self.alpine.plugins,
            "stores": self.alpine.stores,
            "csp": self.alpine.csp,
            "source": self.alpine.source,
        }
        payload["bridge"] = self.bridge.as_dict()
        script_json = json.dumps(payload, default=str).replace("</", "<\\/")
        effective_nonce = nonce if nonce is not None else self.assets.nonce
        nonce_attr = ""
        if effective_nonce:
            escaped = str(effective_nonce).replace('"', "&quot;")
            nonce_attr = f' nonce="{escaped}"'
        return mark_safe(
            f"<script{nonce_attr}>window.__FUSION_INTERACTIVE__ = {script_json};</script>"
        )

    def reset(self) -> None:
        fresh = type(self).from_django()
        for name in self.__dataclass_fields__:
            setattr(self, name, getattr(fresh, name))

    @classmethod
    def from_django(cls) -> InteractiveSettings:
        raw: dict[str, Any] = {}

        preset_name = getattr(django_settings, "FUSION_INTERACTIVE_PRESET", None)
        if preset_name:
            if preset_name not in PRESETS:
                warnings.warn(
                    f"Unknown FUSION_INTERACTIVE_PRESET {preset_name!r}; "
                    f"known presets: {', '.join(sorted(PRESETS))}",
                    UserWarning,
                    stacklevel=3,
                )
            else:
                raw = _deep_merge(raw, PRESETS[str(preset_name)])

        interactive = getattr(django_settings, "FUSION_INTERACTIVE", None)
        if isinstance(interactive, dict):
            raw = _deep_merge(raw, interactive)

        # Shorthands merge last so they can override preset/base.
        htmx_shorthand = getattr(django_settings, "FUSION_HTMX", None)
        if isinstance(htmx_shorthand, dict):
            raw = _deep_merge(raw, {"htmx": htmx_shorthand})
        elif htmx_shorthand is not None:
            raw = _deep_merge(raw, {"htmx": {"enabled": bool(htmx_shorthand)}})

        alpine_shorthand = getattr(django_settings, "FUSION_ALPINE", None)
        if isinstance(alpine_shorthand, dict):
            raw = _deep_merge(raw, {"alpine": alpine_shorthand})
        elif alpine_shorthand is not None:
            raw = _deep_merge(raw, {"alpine": {"enabled": bool(alpine_shorthand)}})

        # Integrate the opt-in ALPINE_* settings from REC-02 when no explicit
        # interactive Alpine configuration was supplied.
        if not isinstance(interactive, dict) or "alpine" not in interactive:
            if not isinstance(alpine_shorthand, dict) and alpine_shorthand is None:
                try:
                    from django_fusion.config.alpine import get_alpine_settings

                    alpine = get_alpine_settings()
                    if alpine.enabled or alpine.plugins or alpine.stores:
                        raw = _deep_merge(
                            raw,
                            {
                                "alpine": {
                                    "enabled": alpine.enabled,
                                    "source": alpine.source,
                                    "version": alpine.version,
                                    "csp": alpine.csp,
                                    "plugins": list(alpine.plugins),
                                    "stores": dict(alpine.stores),
                                }
                            },
                        )
                except Exception:  # noqa: BLE001
                    pass

        enabled = bool(raw.get("enabled", True))
        htmx = HtmxInteractionConfig.from_mapping(raw.get("htmx"))
        alpine = AlpineInteractionConfig.from_mapping(raw.get("alpine"))
        bridge = BridgeConfig.from_mapping(raw.get("bridge"))
        assets = AssetsConfig.from_mapping(raw.get("assets"))

        # Top-level enabled is also reflected on each family unless explicitly
        # disabled by the family.
        if not enabled:
            htmx.enabled = False
            alpine.enabled = False
            bridge.enabled = False

        bridge_explicit = bool(
            isinstance(raw.get("bridge"), dict) and raw["bridge"].get("enabled") is True
        )
        if bridge.enabled and not (htmx.enabled and alpine.enabled):
            if bridge_explicit:
                warnings.warn(
                    "FUSION_INTERACTIVE.bridge.enabled requires both htmx.enabled and "
                    "alpine.enabled; disabling the bridge.",
                    UserWarning,
                    stacklevel=3,
                )
            bridge.enabled = False

        return cls(
            enabled=enabled,
            htmx=htmx,
            alpine=alpine,
            bridge=bridge,
            assets=assets,
        )


def _raw_signature() -> tuple[Any, ...]:
    def _freeze(value: Any) -> Any:
        if isinstance(value, dict):
            return tuple(sorted((key, _freeze(val)) for key, val in value.items()))
        if isinstance(value, (list, tuple)):
            return tuple(_freeze(item) for item in value)
        return value

    names = (
        "FUSION_INTERACTIVE_PRESET",
        "FUSION_INTERACTIVE",
        "FUSION_HTMX",
        "FUSION_ALPINE",
        "ALPINE_ENABLED",
        "ALPINE_SOURCE",
        "ALPINE_VERSION",
        "ALPINE_CSP",
        "ALPINE_PLUGINS",
        "ALPINE_STORES",
        "DEBUG",
    )
    values = []
    for name in names:
        try:
            values.append(_freeze(getattr(django_settings, name, None)))
        except Exception:  # noqa: BLE001
            values.append(None)
    return tuple(values)


_settings: InteractiveSettings | None = None
_raw_signature_cache: tuple[Any, ...] | None = None


def get_interactive_settings() -> InteractiveSettings:
    """Return the process-wide interactive settings singleton.

    Refreshes automatically when the relevant Django settings change (so
    ``override_settings`` works without manual resets).
    """
    global _settings, _raw_signature_cache
    signature = _raw_signature()
    if _settings is None:
        _settings = InteractiveSettings.from_django()
    elif signature != _raw_signature_cache:
        _settings = InteractiveSettings.from_django()
    _raw_signature_cache = signature
    return _settings


def reset_interactive_settings() -> InteractiveSettings:
    """Force a reload and return the singleton (test helper)."""
    global _settings, _raw_signature_cache
    _settings = InteractiveSettings.from_django()
    _raw_signature_cache = _raw_signature()
    return _settings


def resolve_interactive_settings() -> InteractiveSettings:
    """Public alias returning the resolved interactive settings object."""
    return get_interactive_settings()


__all__ = [
    "AssetsConfig",
    "AlpineInteractionConfig",
    "BridgeConfig",
    "BUILTIN_EXTENSIONS",
    "DEFAULT_HTMX_CDN",
    "DEFAULT_HTMX_CONFIG",
    "DEFAULT_HTMX_VERSION",
    "HtmxInteractionConfig",
    "InteractiveSettings",
    "MORPH_MODES",
    "PRESETS",
    "VALID_SOURCES",
    "get_interactive_settings",
    "reset_interactive_settings",
    "resolve_interactive_settings",
]
