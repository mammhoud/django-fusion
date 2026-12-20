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
import threading
from dataclasses import dataclass
from typing import Any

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

        server_config = rust.ServerConfig(
            config.host,
            config.port,
            config.max_body_bytes,
            config.max_concurrency,
            int(config.shutdown_timeout_seconds),
        )
        state = rust.ServerState(server_config)
        state.attach_bridge(PythonAsgiBridge(asgi_app))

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
    """

    def __init__(self, asgi_app: Any) -> None:
        self.asgi_app = asgi_app

    def handle(
        self,
        method: str,
        path: str,
        query_string: str,
        headers: list[tuple[str, str]],
        body: bytes,
    ) -> dict[str, Any]:
        import asyncio

        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": method,
            "path": path,
            "query_string": query_string.encode(),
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

        asyncio.run(self.asgi_app(scope, receive, send))

        if status is None:
            raise RuntimeError("ASGI app did not send http.response.start")

        return {
            "status": status,
            "headers": [(k.decode(), v.decode()) for k, v in response_headers],
            "body_chunks": body_chunks,
        }


__all__ = [
    "PythonAsgiBridge",
    "RustServerUnavailableError",
    "ServerHandle",
    "ServerLaunchConfig",
    "get_rust_server_metrics",
    "is_rust_server_available",
    "launch",
]
