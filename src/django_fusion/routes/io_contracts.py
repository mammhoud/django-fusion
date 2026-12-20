"""Typed request/response contracts shared by Django adapters.

The types are transport-neutral and immutable. They describe the request
context and the response variants the adapter layer can render without owning
Django routing, authentication, ORM or middleware behaviour.
"""

from __future__ import annotations

import re
from collections.abc import Iterable as IterableABC
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator, Mapping

from .contracts import (
    ContractError,
    validate_methods,
    validate_response_mode,
)

HOP_BY_HOP_HEADERS: frozenset[str] = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailer",
        "transfer-encoding",
        "upgrade",
    }
)

_HEADER_NAME = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class ResponseContractError(ContractError):
    """Raised when a response contract receives invalid status/headers."""


def validate_status(status: int, *, allow_informational: bool = False) -> int:
    if isinstance(status, bool) or not isinstance(status, int):
        raise ResponseContractError(f"status must be an integer: {status!r}")
    minimum = 100 if allow_informational else 200
    if not minimum <= status <= 599:
        raise ResponseContractError(
            f"status must be between {minimum} and 599: {status}"
        )
    return status


def validate_header_name(name: str) -> str:
    if not isinstance(name, str) or not _HEADER_NAME.match(name):
        raise ResponseContractError(f"invalid header name: {name!r}")
    return name


def validate_header_value(value: str) -> str:
    text = str(value)
    if "\r" in text or "\n" in text or "\x00" in text:
        raise ResponseContractError("header values must not contain CR, LF or NUL")
    return text


def sanitize_headers(headers: Any = None) -> tuple[tuple[str, str], ...]:
    """Validate headers and remove hop-by-hop headers.

    Accepts a mapping or an iterable of ``(name, value)`` pairs. Names are
    lower-cased for deterministic comparison; the original value is preserved
    except that CR/LF/NUL are rejected. Any header named in a ``Connection``
    header is also stripped.
    """
    pairs: list[tuple[str, str]] = []
    if headers is None:
        raw: IterableABC[Any] = ()
    elif isinstance(headers, Mapping):
        raw = headers.items()
    else:
        raw = headers

    connection_tokens: set[str] = set()
    collected: list[tuple[str, str]] = []
    for item in raw:
        if isinstance(item, str) or not hasattr(item, "__len__"):
            raise ResponseContractError("headers must contain (name, value) pairs")
        try:
            raw_name, raw_value = item
        except (TypeError, ValueError) as exc:
            raise ResponseContractError(
                "headers must contain (name, value) pairs"
            ) from exc
        name = validate_header_name(str(raw_name)).lower()
        value = validate_header_value(raw_value)
        if name == "connection":
            connection_tokens.update(
                token.strip().lower() for token in value.split(",") if token.strip()
            )
        collected.append((name, value))

    for name, value in collected:
        if name in HOP_BY_HOP_HEADERS or name in connection_tokens:
            continue
        pairs.append((name, value))
    return tuple(pairs)


@dataclass(frozen=True)
class RequestLimits:
    """Bounds applied while reading or streaming request data."""

    max_body_bytes: int = 1_048_576
    max_header_bytes: int = 65_536
    max_upload_bytes: int = 10_485_760
    max_page_size: int = 100

    def __post_init__(self) -> None:
        for attr in (
            "max_body_bytes",
            "max_header_bytes",
            "max_upload_bytes",
            "max_page_size",
        ):
            value = getattr(self, attr)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ResponseContractError(f"{attr} must be a positive integer")


@dataclass(frozen=True)
class RequestContext:
    """Transport-neutral description of an incoming request."""

    method: str
    path: str
    route_name: str
    response_mode: str = "html"
    request_id: str | None = None
    query_string: str = ""
    metadata: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        methods = validate_methods([self.method])
        object.__setattr__(self, "method", next(iter(methods)))
        if not isinstance(self.path, str) or not self.path.startswith("/"):
            raise ResponseContractError("path must start with '/'")
        if "?" in self.path or "#" in self.path:
            raise ResponseContractError(
                "path must not include query string or fragment; use query_string"
            )
        if _CONTROL_CHARS.search(self.path):
            raise ResponseContractError("path must not contain control characters")
        if not isinstance(self.route_name, str) or not self.route_name.strip():
            raise ResponseContractError("route_name must be a non-empty string")
        object.__setattr__(
            self, "response_mode", validate_response_mode(self.response_mode)
        )
        if self.request_id is not None and (
            not isinstance(self.request_id, str)
            or not self.request_id.strip()
            or _CONTROL_CHARS.search(self.request_id)
        ):
            raise ResponseContractError("request_id must be a non-empty safe string")
        if _CONTROL_CHARS.search(str(self.query_string)):
            raise ResponseContractError("query_string must not contain control characters")
        normalized_meta = {}
        for item in self.metadata:
            try:
                key, value = item
            except (TypeError, ValueError) as exc:
                raise ResponseContractError(
                    "metadata must contain (key, value) pairs"
                ) from exc
            normalized_meta[str(key)] = str(value)
        object.__setattr__(self, "metadata", tuple(sorted(normalized_meta.items())))

    def to_dict(self) -> dict[str, Any]:
        """Serializable form containing no credentials or raw query secrets."""
        return {
            "method": self.method,
            "path": self.path,
            "route_name": self.route_name,
            "response_mode": self.response_mode,
            "request_id": self.request_id,
            "metadata": dict(self.metadata),
        }

    def get_metadata(self) -> dict[str, str]:
        """Return metadata as a plain dict."""
        return dict(self.metadata)

    def log_dict(self) -> dict[str, Any]:
        """Redacted log-safe form (omits query string secrets)."""
        result = self.to_dict()
        result.pop("query_string", None)
        return result


def _apply_response_common(
    instance: Any, status: int, headers: Any, *, allow_informational: bool = False
) -> None:
    object.__setattr__(
        instance,
        "status",
        validate_status(status, allow_informational=allow_informational),
    )
    object.__setattr__(instance, "headers", sanitize_headers(headers))


def _header_dict(headers: tuple[tuple[str, str], ...]) -> dict[str, str]:
    result: dict[str, str] = {}
    for name, value in headers:
        if name in result:
            result[name] = f"{result[name]}, {value}"
        else:
            result[name] = value
    return result


def _common_response_mixin(cls: type) -> type:
    """Add a ``header_dict`` property to a frozen response dataclass."""

    def header_dict(self: Any) -> dict[str, str]:
        return _header_dict(self.headers)

    cls.header_dict = property(header_dict)  # type: ignore[attr-defined]
    return cls


@_common_response_mixin
@dataclass(frozen=True)
class HtmlResponse:
    content: str = ""
    status: int = 200
    headers: Any = field(default_factory=tuple)
    content_type: str = "text/html; charset=utf-8"

    def __post_init__(self) -> None:
        _apply_response_common(self, self.status, self.headers)
        if not isinstance(self.content, str):
            raise ResponseContractError("HtmlResponse content must be a string")


@_common_response_mixin
@dataclass(frozen=True)
class FragmentResponse:
    content: str = ""
    target: str | None = None
    status: int = 200
    headers: Any = field(default_factory=tuple)
    content_type: str = "text/html; charset=utf-8"

    def __post_init__(self) -> None:
        _apply_response_common(self, self.status, self.headers)
        if not isinstance(self.content, str):
            raise ResponseContractError("FragmentResponse content must be a string")
        if self.target is not None and (
            not isinstance(self.target, str) or not self.target.strip()
        ):
            raise ResponseContractError("target must be a non-empty string")


@_common_response_mixin
@dataclass(frozen=True)
class JsonResponseContract:
    payload: Any = None
    status: int = 200
    headers: Any = field(default_factory=tuple)

    def __post_init__(self) -> None:
        _apply_response_common(self, self.status, self.headers)


@_common_response_mixin
@dataclass(frozen=True)
class RedirectResponse:
    location: str
    status: int = 302
    headers: Any = field(default_factory=tuple)

    def __post_init__(self) -> None:
        _apply_response_common(self, self.status, self.headers)
        if not isinstance(self.location, str) or not self.location.strip():
            raise ResponseContractError("redirect location must be non-empty")
        if _CONTROL_CHARS.search(self.location):
            raise ResponseContractError("redirect location contains control characters")
        if not 300 <= self.status <= 399:
            raise ResponseContractError("redirect status must be in the 3xx range")


@_common_response_mixin
@dataclass(frozen=True)
class ValidationErrorResponse:
    errors: tuple[tuple[str, str], ...] = ()
    message: str = "Invalid input"
    status: int = 400
    headers: Any = field(default_factory=tuple)

    def __post_init__(self) -> None:
        _apply_response_common(self, self.status, self.headers)
        if isinstance(self.errors, Mapping):
            pairs = tuple((str(k), str(v)) for k, v in self.errors.items())
        else:
            pairs = []
            for item in self.errors:
                try:
                    key, value = item
                except (TypeError, ValueError) as exc:
                    raise ResponseContractError(
                        "errors must contain (field, message) pairs"
                    ) from exc
                pairs.append((str(key), str(value)))
        object.__setattr__(self, "errors", tuple(pairs))


@_common_response_mixin
@dataclass(frozen=True)
class PermissionErrorResponse:
    message: str = "Forbidden"
    status: int = 403
    headers: Any = field(default_factory=tuple)

    def __post_init__(self) -> None:
        _apply_response_common(self, self.status, self.headers)


@_common_response_mixin
@dataclass(frozen=True)
class FileResponseContract:
    filename: str
    content: Any = None
    content_type: str = "application/octet-stream"
    status: int = 200
    headers: Any = field(default_factory=tuple)

    def __post_init__(self) -> None:
        _apply_response_common(self, self.status, self.headers)
        if not isinstance(self.filename, str) or not self.filename.strip():
            raise ResponseContractError("filename must be a non-empty string")
        if "/" in self.filename or "\\" in self.filename or ".." in self.filename:
            raise ResponseContractError("filename must not contain path separators")

    def iter_chunks(self, chunk_size: int = 65_536) -> Iterator[bytes]:
        """Yield content lazily without reading files during construction."""
        if chunk_size <= 0:
            raise ResponseContractError("chunk_size must be positive")
        content = self.content
        if content is None:
            return
        if isinstance(content, str):
            content = content.encode("utf-8")
        if isinstance(content, (bytes, bytearray, memoryview)):
            data = bytes(content)
            for offset in range(0, len(data), chunk_size):
                yield data[offset : offset + chunk_size]
            return
        if hasattr(content, "read"):
            while True:
                chunk = content.read(chunk_size)
                if not chunk:
                    break
                if isinstance(chunk, str):
                    chunk = chunk.encode("utf-8")
                yield bytes(chunk)
            return
        for chunk in content:
            yield chunk.encode("utf-8") if isinstance(chunk, str) else bytes(chunk)

    def close(self) -> None:
        content = self.content
        close = getattr(content, "close", None)
        if callable(close):
            close()


@_common_response_mixin
@dataclass(frozen=True)
class StreamResponse:
    stream: Any = None
    content_type: str = "application/octet-stream"
    status: int = 200
    headers: Any = field(default_factory=tuple)
    on_close: Callable[[], None] | None = None
    _closed: bool = field(default=False, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _apply_response_common(self, self.status, self.headers)
        if self.stream is not None and not (
            isinstance(self.stream, IterableABC) and not isinstance(self.stream, (str, bytes, bytearray))
        ):
            raise ResponseContractError("stream must be iterable")
        if self.on_close is not None and not callable(self.on_close):
            raise ResponseContractError("on_close must be callable")

    def __iter__(self) -> Iterator[bytes]:
        if self.stream is None:
            return
        for chunk in self.stream:
            yield chunk.encode("utf-8") if isinstance(chunk, str) else bytes(chunk)

    def close(self) -> None:
        if self._closed:
            return
        object.__setattr__(self, "_closed", True)
        close = getattr(self.stream, "close", None)
        if callable(close):
            close()
        if self.on_close is not None:
            self.on_close()


@_common_response_mixin
@dataclass(frozen=True)
class SseResponse:
    events: Any = None
    event_name: str | None = None
    status: int = 200
    headers: Any = field(default_factory=tuple)
    on_close: Callable[[], None] | None = None
    content_type: str = "text/event-stream"
    _closed: bool = field(default=False, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _apply_response_common(self, self.status, self.headers)
        if self.events is not None and not (
            isinstance(self.events, IterableABC) and not isinstance(self.events, (str, bytes, bytearray))
        ):
            raise ResponseContractError("events must be iterable")
        if self.on_close is not None and not callable(self.on_close):
            raise ResponseContractError("on_close must be callable")
        if self.event_name is not None and _CONTROL_CHARS.search(self.event_name):
            raise ResponseContractError("event_name must not contain control characters")

    def __iter__(self) -> Iterator[str]:
        if self.events is None:
            return
        for event in self.events:
            yield event if isinstance(event, str) else str(event)

    def close(self) -> None:
        if self._closed:
            return
        object.__setattr__(self, "_closed", True)
        close = getattr(self.events, "close", None)
        if callable(close):
            close()
        if self.on_close is not None:
            self.on_close()


ResponseVariant = (
    HtmlResponse
    | FragmentResponse
    | JsonResponseContract
    | RedirectResponse
    | ValidationErrorResponse
    | PermissionErrorResponse
    | FileResponseContract
    | StreamResponse
    | SseResponse
)


__all__ = [
    "HOP_BY_HOP_HEADERS",
    "FileResponseContract",
    "FragmentResponse",
    "HtmlResponse",
    "JsonResponseContract",
    "PermissionErrorResponse",
    "RedirectResponse",
    "RequestContext",
    "RequestLimits",
    "ResponseContractError",
    "ResponseVariant",
    "SseResponse",
    "StreamResponse",
    "ValidationErrorResponse",
    "sanitize_headers",
    "validate_header_name",
    "validate_header_value",
    "validate_status",
]
