"""Optional Rust reqwest outbound client backend (PL-184).

Loads the compiled ``django_fusion_rust_client`` extension only when the
``rust-client`` extra is installed. When the module is absent, importing this
adapter raises :class:`RustBackendUnavailableError`; callers should fall back
to the HTTPX backend (``django_fusion.core.http_client.HttpxBackend``).

The Rust backend implements the same :class:`~django_fusion.core.http_client.HttpBackend`
and :class:`~django_fusion.core.http_client.AsyncHttpBackend` contracts, so it is
a drop-in transport for :class:`~django_fusion.core.http_client.Client`.

Key design: persistent Tokio runtime + pooled reqwest Client (PL-014). The Rust
extension uses a global Runtime and Client to avoid per-request creation overhead.
Streaming (PL-008/PL-011) uses reqwest's ``bytes_stream()`` exposed as a Python
async iterator, so the Python event loop is never blocked while awaiting chunks.
"""

from __future__ import annotations

import importlib
import inspect
import time
from typing import Any, AsyncIterator, Mapping

from django_fusion.core.http_client import (
    AsyncHttpBackend,
    HttpClientBackendUnavailableError,
    HttpClientConnectionError,
    HttpClientError,
    HttpClientTimeoutError,
    HTTPClientConfig,
    HttpBackend,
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


def _normalize_error(exc: BaseException) -> Exception:
    message = str(exc)
    if "timed out" in message.lower() or "timeout" in message.lower():
        return HttpClientTimeoutError(message)
    return HttpClientConnectionError(message)


def _encode_request(
    headers: Mapping[str, str] | None, data: Any, json: Any
) -> tuple[bytes | None, dict[str, str]]:
    encoded_headers = dict(headers or {})
    body: bytes | None = None
    if json is not None:
        import json as json_lib

        body = json_lib.dumps(json).encode("utf-8")
        encoded_headers.setdefault("Content-Type", "application/json")
    elif data is not None:
        body = data if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
        if isinstance(body, bytearray):
            body = bytes(body)
    return body, encoded_headers


class RustHttpBackend:
    """``HttpBackend`` / ``AsyncHttpBackend`` implementation backed by the Rust reqwest extension.

    Uses the global pooled client in the Rust extension (persistent Tokio runtime +
    reqwest Client pool). This avoids the per-request overhead that caused high
    error rates in earlier versions.
    """

    def __init__(self, config: HTTPClientConfig | None = None) -> None:
        self._module = _load_module()
        self._config = config or HTTPClientConfig()
        # Rust client 0.2+ exposes stream_request and the extended security/TLS
        # request signature. Older 0.1 wheels only accept six positional args.
        self._extended_api = hasattr(self._module, "stream_request") or getattr(
            self._module, "__version__", "0.0.0"
        ) != "0.1.0"

    @property
    def version(self) -> str:
        return getattr(self._module, "__version__", "0.0.0")

    def configure(self, config: HTTPClientConfig) -> None:
        """Update the security/TLS policy applied to subsequent requests."""
        self._config = config

    def _request_call(
        self,
        method: str,
        url: str,
        timeout: float,
        verify: bool,
        body: bytes | None,
        headers: dict[str, str],
    ) -> tuple[tuple[Any, ...], dict[str, Any]]:
        args = (method, url, float(timeout), body, headers, bool(verify))
        if not self._extended_api:
            if self._config.tls_ca_bundle is not None or not self._config.tls_verify_hostname:
                raise HttpClientError(
                    "Rust client extension must be rebuilt for tls_ca_bundle / "
                    "tls_verify_hostname support (found version "
                    f"{self.version})"
                )
            return args, {}
        kwargs = {
            "block_private_ips": self._config.block_private_ips,
            "block_metadata_endpoints": self._config.block_metadata_endpoints,
            "allowed_hosts": (
                list(self._config.allowed_hosts) if self._config.allowed_hosts else None
            ),
            "verify_tls_hostname": self._config.tls_verify_hostname,
            "tls_ca_bundle": self._config.tls_ca_bundle,
        }
        return args, kwargs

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
        body, encoded_headers = _encode_request(headers, data, json)
        args, kwargs = self._request_call(
            method, url, timeout, verify, body, encoded_headers
        )

        start = time.monotonic()
        try:
            status, header_pairs, content = self._module.request(*args, **kwargs)
        except OSError as exc:  # timeout/connection surface as IOError from Rust
            raise _normalize_error(exc) from exc
        except HttpClientError:
            raise
        except Exception as exc:  # noqa: BLE001 - normalize unexpected Rust errors
            raise HttpClientConnectionError(str(exc)) from exc

        return Response(
            status_code=int(status),
            content=bytes(content),
            headers=tuple((str(k), str(v)) for k, v in header_pairs),
            url=url,
            elapsed_seconds=time.monotonic() - start,
        )

    async def arequest(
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
        """Async request using the same pooled Rust client.

        Note: The Rust extension's legacy `request` function is synchronous
        (runs on Tokio runtime via block_on), so we run it in a thread pool to
        avoid blocking the Python async loop. Streaming uses the native async
        iterator and does not go through the thread pool.
        """
        import asyncio

        body, encoded_headers = _encode_request(headers, data, json)
        args, kwargs = self._request_call(
            method, url, timeout, verify, body, encoded_headers
        )

        start = time.monotonic()
        loop = asyncio.get_running_loop()
        try:
            status, header_pairs, content = await loop.run_in_executor(
                None,
                lambda: self._module.request(*args, **kwargs),
            )
        except OSError as exc:  # timeout/connection surface as IOError from Rust
            raise _normalize_error(exc) from exc
        except HttpClientError:
            raise
        except Exception as exc:  # noqa: BLE001 - normalize unexpected Rust errors
            raise HttpClientConnectionError(str(exc)) from exc

        return Response(
            status_code=int(status),
            content=bytes(content),
            headers=tuple((str(k), str(v)) for k, v in header_pairs),
            url=url,
            elapsed_seconds=time.monotonic() - start,
        )

    async def astream(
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
        chunk_size: int = 65536,
    ) -> AsyncIterator[bytes]:
        """Yield response chunks from the Rust reqwest ``bytes_stream()`` iterator.

        ``chunk_size`` is advisory for the Rust backend (reqwest yields frame
        chunks as they arrive); the parameter is accepted for backend parity.
        """
        if not hasattr(self._module, "stream_request"):
            raise HttpClientError(
                "Rust client extension does not expose stream_request(); rebuild "
                "the django-fusion[rust-client] wheel"
            )
        body, encoded_headers = _encode_request(headers, data, json)
        args, kwargs = self._request_call(
            method, url, timeout, verify, body, encoded_headers
        )
        stream: Any = None
        try:
            stream = self._module.stream_request(*args, **kwargs)
            if inspect.isawaitable(stream):
                stream = await stream
            async for chunk in stream:
                if chunk:
                    yield bytes(chunk)
        except OSError as exc:
            raise _normalize_error(exc) from exc
        except HttpClientError:
            raise
        except Exception as exc:  # noqa: BLE001 - normalize unexpected Rust errors
            raise HttpClientConnectionError(str(exc)) from exc
        finally:
            close = getattr(stream, "close", None)
            if callable(close):
                try:
                    close()
                except Exception:
                    pass

    def close(self) -> None:
        # The Rust client uses a global pooled client; nothing to close per instance.
        return None

    async def aclose(self) -> None:
        # No per-instance resources to clean up.
        return None


def is_rust_backend_available() -> bool:
    """Return True when the compiled Rust extension can be imported."""
    try:
        _load_module()
        return True
    except RustBackendUnavailableError:
        return False


__all__ = [
    "AsyncHttpBackend",
    "HttpBackend",
    "RustBackendUnavailableError",
    "RustHttpBackend",
    "is_rust_backend_available",
]
