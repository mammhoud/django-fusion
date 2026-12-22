from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any

from django import template
from django.template.context import Context
from django.utils.html import conditional_escape
from django.utils.safestring import SafeString, mark_safe

from django_fusion.comp.tags.tags.block import METADATA_ARGUMENTS, BlockNode
from django_fusion.comp.tags.tags.prop import PropNode

if TYPE_CHECKING:
    from django_fusion.comp._init import Component


class AttrMode(str, Enum):
    """Rendering mode for an attribute value."""

    HTML = "html"
    JSON = "json"
    RAW = "raw"


_ATTR_NAME_RE = re.compile(r"^[@:A-Za-z_][\w:.@\-]*$")
_JSON_ATTR_NAMES = frozenset(
    {
        "hx-vals",
        "hx-headers",
        "hx-on",
        "x-data",
        "x-bind",
        "x-on",
        "hx-location",
    }
)
_VAR_ONLY_RE = re.compile(r"^\s*\{\{\s*([\w.]+)\s*\}\}\s*$")
_NUMBER_RE = re.compile(r"^-?\d+(?:\.\d+)?$")


def _coerce_mode(mode: str | AttrMode | None) -> AttrMode | None:
    if mode is None:
        return None
    if isinstance(mode, AttrMode):
        return mode
    try:
        return AttrMode(str(mode).lower())
    except ValueError as exc:
        raise ValueError(f"Unknown attribute mode: {mode!r}") from exc


def parse_attr_name(name: str) -> tuple[str, AttrMode | None]:
    """Split ``name__json`` / ``name__raw`` suffixes, returning (base, mode)."""
    if not isinstance(name, str) or not name:
        raise template.TemplateSyntaxError("Attribute name must be a non-empty string")
    explicit: AttrMode | None = None
    base = name
    if base.endswith("__json"):
        explicit = AttrMode.JSON
        base = base[: -len("__json")]
    elif base.endswith("__raw"):
        explicit = AttrMode.RAW
        base = base[: -len("__raw")]
    return base, explicit


def normalize_attr_name(name: str) -> str:
    """Apply the canonical attribute-name grammar.

    * single ``_`` → ``-``
    * ``__`` → ``:``
    * ``___`` → ``.``
    * ``at_`` prefix → ``@``
    * literal ``@`` / ``:`` names pass through unchanged
    * invalid names raise :class:`django.template.TemplateSyntaxError`
    """
    base, _explicit = parse_attr_name(name)
    if base.startswith("at_"):
        base = "@" + base[3:]
    dot_token = "\x00DOT\x00"
    base = base.replace("___", dot_token)
    base = base.replace("__", ":")
    base = base.replace("_", "-")
    base = base.replace(dot_token, ".")
    if not _ATTR_NAME_RE.match(base):
        raise template.TemplateSyntaxError(f"Invalid attribute name: {name!r}")
    return base


def _is_json_attr(normalized: str) -> bool:
    if normalized in _JSON_ATTR_NAMES:
        return True
    if normalized.startswith("data-") and "json" in normalized.split("-"):
        return True
    return False


def _encode_json(value: Any) -> str:
    if isinstance(value, (set, frozenset)):
        value = list(value)
    return json.dumps(value, default=str, separators=(",", ":"))


def resolve_param(
    name: str,
    value: Any,
    mode: str | AttrMode | None = None,
) -> str:
    """Resolve one attribute name/value pair to an HTML attribute string.

    This is the single grammar code path used by :class:`Param`.  ``mode`` is
    ``"html"`` (escape + boolean omission), ``"json"`` (JSON-encode mappings
    and sequences), or ``"raw"`` (trusted, no escaping).
    """
    raw_base, explicit = parse_attr_name(name)
    normalized = normalize_attr_name(raw_base)
    effective = explicit or _coerce_mode(mode) or AttrMode.HTML

    if value is None or value is False:
        return ""

    if effective is AttrMode.RAW:
        if value is True:
            return normalized
        return f'{normalized}="{value}"'

    if value is True:
        return normalized

    if effective is AttrMode.HTML and _is_json_attr(normalized):
        if isinstance(value, (dict, list, tuple, set, frozenset)):
            effective = AttrMode.JSON

    if effective is AttrMode.JSON and isinstance(value, (dict, list, tuple, set, frozenset)):
        raw_text = _encode_json(value)
        escaped = conditional_escape(raw_text)
    else:
        raw_text = str(value)
        escaped = conditional_escape(raw_text)

    return f'{normalized}="{escaped}"'


@dataclass
class Params:
    attrs: list[Param] = field(default_factory=list)
    props: list[Param] = field(default_factory=list)
    metadata: list[Param] = field(default_factory=list)

    def render_props(self, component: Component, context: Context) -> dict[str, Any]:
        """Resolve component props without mutating the bound parameters."""
        if component.nodelist is None:
            return {}

        props: list[Param] = []
        for node in component.nodelist:
            if not isinstance(node, PropNode):
                continue

            value = Value(node.default)
            for attr in self.attrs:
                if node.name == attr.name and attr.value.resolve(context) is not None:
                    value = attr.value
                    break
            props.append(Param(name=node.name, value=value))

        return {prop.name: prop.render_prop(context) for prop in props}

    def render_metadata(self, context: Context) -> dict[str, Any]:
        return {param.name: param.value.resolve(context) for param in self.metadata}

    def render_attrs(
        self,
        context: Context,
        *,
        exclude: set[str] | frozenset[str] = frozenset(),
        extra: tuple[Param, ...] = (),
    ) -> SafeString:
        """Render attributes from a fresh per-render view of the params."""
        attrs = [attr for attr in self.attrs if attr.name not in exclude]
        rendered = [
            text
            for text in (attr.render_attr(context) for attr in (*attrs, *extra))
            if text
        ]
        return mark_safe(" ".join(rendered))

    @classmethod
    def from_node(cls, node: BlockNode) -> Params:
        params = [Param.from_bit(bit) for bit in node.attrs]
        metadata = [param for param in params if param.name in METADATA_ARGUMENTS]
        attrs = [param for param in params if param.name not in METADATA_ARGUMENTS]
        return cls(attrs=attrs, props=[], metadata=metadata)


@dataclass
class Param:
    name: str
    value: Value

    def render_attr(self, context: Context) -> str:
        value = self.value.resolve(context)
        return resolve_param(self.name, value)

    def render_prop(self, context: Context) -> str | bool | None:
        return self.value.resolve(context)

    @classmethod
    def from_bit(cls, bit: str) -> Param:
        if "=" in bit:
            name, raw_value = bit.split("=", 1)
            value = Value(raw_value.strip())
        else:
            name, value = bit, Value(True)
        return cls(name, value)


@dataclass
class Value:
    raw: str | bool | None

    def resolve(self, context: Context | dict[str, Any]) -> Any:
        if self.raw is None:
            return None

        if isinstance(self.raw, bool):
            return self.raw

        if self.is_quoted:
            inner = self.raw[1:-1]
            match = _VAR_ONLY_RE.match(inner)
            if match:
                try:
                    return template.Variable(match.group(1)).resolve(context)
                except template.VariableDoesNotExist:
                    return inner
            return inner

        raw_str = str(self.raw).strip()
        if raw_str == "False":
            return False
        if raw_str == "True":
            return True
        if raw_str == "None":
            return None
        if raw_str and _NUMBER_RE.match(raw_str):
            try:
                return int(raw_str) if "." not in raw_str else float(raw_str)
            except ValueError:
                pass

        try:
            return template.Variable(raw_str).resolve(context)
        except template.VariableDoesNotExist:
            return raw_str

    @property
    def is_quoted(self) -> bool:
        if not isinstance(self.raw, str) or len(self.raw) < 2:
            return False
        return self.raw.startswith(("'", '"')) and self.raw.endswith(self.raw[0])


__all__ = [
    "AttrMode",
    "Param",
    "Params",
    "Value",
    "normalize_attr_name",
    "parse_attr_name",
    "resolve_param",
]
