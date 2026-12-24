"""Python launcher contract for the optional Rust ASGI server (PL-185, PL-206).

The Rust Hyper/Tokio server (``rust-server/``) drives the Django ASGI
application through a Python bridge. This module owns the Python side: it
attaches the Django ASGI app to the server bridge and starts the server.

Django middleware, auth, sessions, CSRF, ORM and application lifecycle stay in
Python; the Rust server only handles HTTP/1.1 transport and ASGI
scope/event plumbing. Standard Python ASGI (uvicorn/daphne) remains fully
supported — the Rust server is an optional extra.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import threading
from dataclasses import dataclass
from typing import Any, Optional

_RUST_MODULE = "django_fusion_rust_server"

# The live PyO3 `ServerState` of the most recently launched Rust server, so
# `get_rust_server_metrics()` can be polled without re-plumbing the handle
# (PL-007). `None` when no Rust server has been launched.
_ACTIVE_RUST_STATE: Any = None


class RustServerUnavailableError(RuntimeError):
    """Raised when the compiled Rust ASGI server extension is not available."""


@dataclass(frozen=True)
class ServerLaunchConfig:
    host: str = "127.0.0.1"
    port: int = 8000
    max_body_bytes: int = 10 * 1024 * 1024
    max_concurrency: int = 256
    shutdown_timeout_seconds: float = 30.0
    # Rust-specific options
    rust_routes: Optional[list[dict]] = None  # Static routes for RouteTrie
    http2: bool = False  # Enable HTTP/2 (requires http2 Cargo feature + TLS)
    tls_cert_path: Optional[str] = None  # Path to TLS cert for HTTP/2
    tls_key_path: Optional[str] = None  # Path to TLS key for HTTP/2
    cache_ttl_seconds: int = 60  # Default TTL for response cache
    cache_max_entries: int = 1000  # Max entries in response cache
    # WebSocket (M2) - off by default
    websocket: bool = False  # Enable WebSocket support (requires websocket Cargo feature)


class ServerHandle:
    """Handle to a running Rust ASGI server.

    Call :meth:`shutdown` to stop the server gracefully.
    """

    def __init__(self, state: Any, thread: threading.Thread) -> None:
        self._state = state
        self._thread = thread

    def shutdown(self) -> None:
        """Signal the Rust server to shut down and wait for it to exit."""
        try:
            self._state.shutdown()
        except Exception:
            pass
        self._thread.join(timeout=5.0)

    def get_metrics(self) -> dict | None:
        """Return live Rust-server metrics from the attached server state.

        Degrades to :data:`None` when the compiled extension is not available
        or `rust.get_metrics` cannot be called.
        """
        return get_rust_server_metrics(self._state)


def is_rust_server_available() -> bool:
    """Return True when the compiled Rust ASGI server module can be found."""
    try:
        return importlib.util.find_spec(_RUST_MODULE) is not None
    except (ImportError, ValueError):
        return False


def _load_rust_module():
    if not is_rust_server_available():
        raise RustServerUnavailableError(
            "Rust ASGI server requires the compiled 'django_fusion_rust_server' "
            "extension (install the django-fusion[rust-server] extra and build "
            "the wheel). Standard Python ASGI servers remain supported."
        )
    return importlib.import_module(_RUST_MODULE)


def launch(
    config: ServerLaunchConfig | None = None,
    *,
    asgi_app: Any = None,
    use_rust: bool = False,
) -> Any:
    """Launch the ASGI server with the Django ASGI app attached.

    ``asgi_app`` defaults to ``django.core.asgi.get_asgi_application()``.

    When ``use_rust=True`` and the compiled Rust extension is available, the
    Rust Hyper/Tokio server is started on a background thread and a
    :class:`ServerHandle` is returned. When ``use_rust=False`` (the default)
    or the extension is absent, a :class:`PythonAsgiBridge` is returned so
    callers can keep using standard Python ASGI servers.

    Returns the server handle produced by the Rust runtime (or raises
    :class:`RustServerUnavailableError` when the extra is absent and
    ``use_rust=True``).
    """
    config = config or ServerLaunchConfig()

    if use_rust:
        rust = _load_rust_module()

        if asgi_app is None:
            from django.core.asgi import get_asgi_application

            asgi_app = get_asgi_application()

        # Build ServerConfig with backward compatibility for older Rust extensions
        server_config_kwargs = {
            "host": config.host,
            "port": config.port,
            "max_body_bytes": config.max_body_bytes,
            "max_concurrency": config.max_concurrency,
            "shutdown_timeout_seconds": int(config.shutdown_timeout_seconds),
            "http2": config.http2,
            "tls_cert_path": config.tls_cert_path,
            "tls_key_path": config.tls_key_path,
            "cache_ttl_seconds": config.cache_ttl_seconds,
            "cache_max_entries": config.cache_max_entries,
        }
        # Only pass websocket if the Rust extension supports it
        if config.websocket:
            try:
                # Probe if the Rust extension accepts websocket parameter
                rust.ServerConfig(**server_config_kwargs, websocket=True)
                server_config_kwargs["websocket"] = True
            except TypeError:
                # Rust extension doesn't support websocket yet
                pass
        server_config = rust.ServerConfig(**server_config_kwargs)
        state = rust.ServerState(server_config)
        state.attach_bridge(PythonAsgiBridge(asgi_app))

        # Attach WebSocket bridge if enabled
        if config.websocket:
            state.attach_ws_bridge(PythonAsgiBridge(asgi_app))

        # Register static routes for RouteTrie short-circuit
        if config.rust_routes:
            routes_json = json.dumps(config.rust_routes)
            rust.register_routes(state, routes_json)

        global _ACTIVE_RUST_STATE
        _ACTIVE_RUST_STATE = state

        thread = threading.Thread(target=rust.run, args=(server_config, state), daemon=True)
        thread.start()
        return ServerHandle(state, thread)

    return PythonAsgiBridge(asgi_app)


def get_rust_server_metrics(state: Any = None) -> dict | None:
    """Return non-secret metrics for the running Rust server, if available.

    ``state`` may be a :class:`ServerHandle`, a raw PyO3 ``ServerState``, or
    omitted to read the most recently launched Rust server. The live counters
    come from `rust.get_metrics(state)`. Degrades to :data:`None` when the
    compiled extension is absent or no Rust server state is available.
    """
    try:
        import django_fusion_rust_server as rust
    except ImportError:
        return None
    if state is None:
        state = _ACTIVE_RUST_STATE
    elif isinstance(state, ServerHandle):
        state = state._state
    if state is None:
        return None
    try:
        return rust.get_metrics(state)
    except Exception:
        return None


class PythonAsgiBridge:
    """Adapter that runs a Python ASGI app for each Rust-forwarded request.

    This is the Python side of the bridge contract. It converts the decoded
    HTTP/1.1 request into an ASGI scope, runs the application, and returns the
    response events. It is intentionally thin: all Django behavior lives in
    the ASGI app itself.

    The handle method is async to support true async streaming (PL-006).
    """

    def __init__(self, asgi_app: Any) -> None:
        self.asgi_app = asgi_app

    async def handle(
        self,
        method: str,
        path: str,
        query_string: str,
        headers: list[tuple[str, str]],
        body: bytes,
    ) -> dict[str, Any]:
        # PyO3 may hand ``Vec<u8>`` across as a list of ints; normalize to
        # bytes so ASGI apps see the contract types.
        if not isinstance(body, (bytes, bytearray)):
            body = bytes(body)
        if not isinstance(query_string, (bytes, bytearray)):
            query_string = str(query_string).encode()
        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": method,
            "path": path,
            "query_string": query_string,
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers],
        }

        status: int | None = None
        response_headers: list[tuple[bytes, bytes]] = []
        body_chunks: list[bytes] = []

        async def receive() -> dict[str, Any]:
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message: dict[str, Any]) -> None:
            nonlocal status, response_headers
            if message["type"] == "http.response.start":
                status = message["status"]
                response_headers = list(message.get("headers", []))
            elif message["type"] == "http.response.body":
                body_chunks.append(message.get("body", b""))

        await self.asgi_app(scope, receive, send)

        if status is None:
            raise RuntimeError("ASGI app did not send http.response.start")

        return {
            "status": status,
            "headers": [(k.decode(), v.decode()) for k, v in response_headers],
            "body_chunks": body_chunks,
        }

    def handle_sync(
        self,
        method: str,
        path: str,
        query_string: str,
        headers: list[tuple[str, str]],
        body: bytes,
    ) -> dict[str, Any]:
        """Synchronous wrapper for backward compatibility.

        Runs the async handle() via asyncio.run(). Intended for non-async
        contexts (tests, legacy callers). Deprecated: prefer async handle().
        """
        import asyncio
        import warnings

        warnings.warn(
            "PythonAsgiBridge.handle_sync() is deprecated; use async handle() instead",
            DeprecationWarning,
            stacklevel=2,
        )
        return asyncio.run(self.handle(method, path, query_string, headers, body))

    async def handle_websocket(self, event: dict[str, Any]) -> dict[str, Any]:
        """Handle WebSocket ASGI events from the Rust server.

        This method is called via the WebSocket bridge for connect, receive,
        and disconnect events. It runs the Django ASGI app with a WebSocket
        scope and returns the response.
        """
        event_type = event.get("type")

        if event_type == "connect":
            path = event.get("path", "/")
            query_string = event.get("query_string", "")
            headers = event.get("headers", [])

            scope = {
                "type": "websocket",
                "asgi": {"version": "3.0", "spec_version": "2.3"},
                "path": path,
                "query_string": query_string.encode(),
                "headers": [(k.lower().encode(), v.encode()) for k, v in headers],
            }

            # For connect, we just need to run the app to accept or reject
            # the connection. The app should send websocket.accept or websocket.close
            response: dict[str, Any] = {"close": False, "close_code": None, "text": None, "bytes": None}

            async def receive() -> dict[str, Any]:
                return {"type": "websocket.connect"}

            async def send(message: dict[str, Any]) -> None:
                if message["type"] == "websocket.accept":
                    response["close"] = False
                elif message["type"] == "websocket.close":
                    response["close"] = True
                    response["close_code"] = message.get("code", 1000)
                elif message["type"] == "websocket.send":
                    if message.get("text") is not None:
                        response["text"] = message["text"]
                    elif message.get("bytes") is not None:
                        response["bytes"] = message["bytes"]

            await self.asgi_app(scope, receive, send)

            return response

        elif event_type == "receive":
            # For receive, we'd need persistent state, but the current bridge
            # model is stateless per event. This is a simplified implementation.
            # Full streaming would require maintaining the connection state.
            return {"close": False, "close_code": None, "text": None, "bytes": None}

        elif event_type == "disconnect":
            code = event.get("code", 1000)
            # Handle disconnect - no response expected
            return {"close": True, "close_code": code, "text": None, "bytes": None}

        return {"close": True, "close_code": 1003, "text": None, "bytes": None}


__all__ = [
    "PythonAsgiBridge",
    "RustServerUnavailableError",
    "ServerHandle",
    "ServerLaunchConfig",
    "get_rust_server_metrics",
    "is_rust_server_available",
    "launch",
]