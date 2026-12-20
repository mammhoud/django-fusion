"""Optional Rust reqwest outbound client backend (PL-184).

Loads the compiled ``django_fusion_rust_client`` extension only when the
``rust-client`` extra is installed. When the module is absent, importing this
adapter raises :class:`RustBackendUnavailableError`; callers should fall back
to the HTTPX backend (``django_fusion.core.http_client.HttpxBackend``).

The Rust backend implements the same :class:`~django_fusion.core.http_client.HttpBackend`
contract, so it is a drop-in transport for :class:`~django_fusion.core.http_client.Client`.
"""

from __future__ import annotations

import importlib
from typing import Any, Mapping

from django_fusion.core.http_client import (
    HttpClientBackendUnavailableError,
    HttpClientConnectionError,
    HttpClientTimeoutError,
    Response,
)

_MODULE_NAME = "django_fusion_rust_client"


class RustBackendUnavailableError(HttpClientBackendUnavailableError):
    """Raised when the compiled Rust client extension is not available."""


def _load_module():
    try:
        return importlib.import_module(_MODULE_NAME)
    except ImportError as exc:  # pragma: no cover - optional extra
        raise RustBackendUnavailableError(
            "Rust client backend requires the compiled 'django_fusion_rust_client' "
            "extension (install the django-fusion[rust-client] extra and build the "
            "wheel). Falling back to the HTTPX backend is recommended."
        ) from exc


class RustHttpBackend:
    """``HttpBackend`` implementation backed by the Rust reqwest extension."""

    def __init__(self) -> None:
        self._module = _load_module()

    @property
    def version(self) -> str:
        return getattr(self._module, "__version__", "0.0.0")

    def request(
        self,
        method: str,
        url: str,
        *,
        timeout: float,
        verify: bool,
        follow_redirects: bool,
        headers: Mapping[str, str] | None,
        data: Any,
        json: Any,
    ) -> Response:
        import time

        body: bytes | None = None
        if json is not None:
            import json as json_lib

            body = json_lib.dumps(json).encode("utf-8")
            headers = dict(headers or {})
            headers.setdefault("Content-Type", "application/json")
        elif data is not None:
            body = data if isinstance(data, bytes) else str(data).encode("utf-8")

        start = time.monotonic()
        try:
            status, header_pairs, content = self._module.request(
                method,
                url,
                float(timeout),
                body,
                dict(headers or {}),
                bool(verify),
            )
        except OSError as exc:  # timeout/connection surface as IOError from Rust
            message = str(exc)
            if "timed out" in message.lower() or "timeout" in message.lower():
                raise HttpClientTimeoutError(message) from exc
            raise HttpClientConnectionError(message) from exc
        except Exception as exc:  # noqa: BLE001 - normalize unexpected Rust errors
            raise HttpClientConnectionError(str(exc)) from exc

        return Response(
            status_code=int(status),
            content=bytes(content),
            headers=tuple((str(k), str(v)) for k, v in header_pairs),
            url=url,
            elapsed_seconds=time.monotonic() - start,
        )

    def close(self) -> None:
        # The Rust client creates per-request clients; nothing to close.
        return None


def is_rust_backend_available() -> bool:
    """Return True when the compiled Rust extension can be imported."""
    try:
        _load_module()
        return True
    except RustBackendUnavailableError:
        return False


__all__ = [
    "RustBackendUnavailableError",
    "RustHttpBackend",
    "is_rust_backend_available",
]