"""Conformance tests for the optional Rust ASGI server (PL-185, PL-208).

These tests skip cleanly when the compiled Rust server extension is absent.
The Python bridge contract is exercised with a plain ASGI callable so the
conformance surface is covered even without the Rust wheel.

When the compiled extension *is* present, `TestRustServerConformance` spins up
a live Rust Hyper/Tokio server (via `launch(use_rust=True)` in a subprocess)
and exercises the HTTP/1.1 conformance surface against it.
"""

from __future__ import annotations

import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from urllib import request as urlrequest
from urllib.error import HTTPError

import pytest

from django_fusion.core.asgi_server import (
    PythonAsgiBridge,
    RustServerUnavailableError,
    ServerLaunchConfig,
    is_rust_server_available,
)


def test_availability_probe_does_not_raise():
    assert isinstance(is_rust_server_available(), bool)


def test_launch_config_defaults_are_bounded():
    config = ServerLaunchConfig()
    assert config.max_body_bytes > 0
    assert config.max_concurrency > 0
    assert config.shutdown_timeout_seconds > 0


def test_launch_raises_clear_error_when_rust_absent(monkeypatch):
    import django_fusion.core.asgi_server as mod

    monkeypatch.setattr(mod, "is_rust_server_available", lambda: False)
    with pytest.raises(RustServerUnavailableError, match="rust"):
        mod.launch(ServerLaunchConfig(), use_rust=True)


def _simple_asgi_app(status: int = 200, body: bytes = b"hello"):
    async def app(scope, receive, send):
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [(b"content-type", b"text/plain")],
            }
        )
        await send({"type": "http.response.body", "body": body})

    return app


class TestPythonBridgeContract:
    def test_bridge_returns_status_headers_body(self):
        bridge = PythonAsgiBridge(_simple_asgi_app(status=201, body=b"created"))
        result = bridge.handle("POST", "/items", "a=1", [("Content-Type", "text/plain")], b"name=x")
        assert result["status"] == 201
        assert result["body_chunks"] == [b"created"]
        assert any(k == "content-type" for k, _ in result["headers"])

    def test_bridge_scope_carries_request(self):
        captured = {}

        async def app(scope, receive, send):
            captured["scope"] = scope
            msg = await receive()
            captured["body"] = msg["body"]
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        bridge = PythonAsgiBridge(app)
        bridge.handle("GET", "/health", "", [("X-Test", "1")], b"")
        assert captured["scope"]["method"] == "GET"
        assert captured["scope"]["path"] == "/health"
        assert captured["scope"]["headers"] == [(b"x-test", b"1")]

    def test_bridge_app_not_sending_start_raises(self):
        async def broken(scope, receive, send):
            return  # never sends response.start

        bridge = PythonAsgiBridge(broken)
        with pytest.raises(RuntimeError, match="http.response.start"):
            bridge.handle("GET", "/", "", [], b"")


# ---------------------------------------------------------------------------
# Live-Rust-server conformance suite (PL-208).
# ---------------------------------------------------------------------------

_RUST_SERVER_SCRIPT = """
import asyncio
import django_fusion_rust_server as rust
from django_fusion.core.asgi_server import PythonAsgiBridge
import sys

port = int(sys.argv[1])
max_concurrency = int(sys.argv[2]) if len(sys.argv) > 2 else 256
shutdown_timeout = int(sys.argv[3]) if len(sys.argv) > 3 else 10

status_map = {
    "/": 200,
    "/ok": 200,
    "/created": 201,
    "/no-content": 204,
    "/error": 500,
}

async def app(scope, receive, send):
    path = scope["path"]
    if path == "/slow":
        # Hold the request (and its concurrency permit) briefly so tests can
        # saturate the semaphore or have an in-flight request during shutdown.
        await asyncio.sleep(1.0)
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/plain")]})
        await send({"type": "http.response.body", "body": b"slow done"})
        return
    if path == "/error":
        await send({"type": "http.response.start", "status": 500, "headers": [(b"content-type", b"text/plain")]})
        await send({"type": "http.response.body", "body": b"server error"})
        return
    if path == "/no-content":
        await send({"type": "http.response.start", "status": 204, "headers": [], "body": b""})
        return
    status = status_map.get(path, 404)
    body = f"hello from {path}".encode()
    await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"text/plain")]})
    await send({"type": "http.response.body", "body": body})

bridge = PythonAsgiBridge(app)
config = rust.ServerConfig("127.0.0.1", port, 10_485_760, max_concurrency, shutdown_timeout)
state = rust.ServerState(config)
state.attach_bridge(bridge)
rust.run(config, state)
"""


def _start_rust_server(
    port: int,
    max_concurrency: int | None = None,
    shutdown_timeout: int | None = None,
) -> subprocess.Popen:
    """Start the live Rust ASGI server as a subprocess on `port`."""
    args = [sys.executable, "-c", _RUST_SERVER_SCRIPT, str(port)]
    if max_concurrency is not None or shutdown_timeout is not None:
        args.append(str(max_concurrency if max_concurrency is not None else 256))
    if shutdown_timeout is not None:
        args.append(str(shutdown_timeout))
    proc = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    # Wait for the port to open.
    deadline = time.time() + 10
    while time.time() < deadline:
        if proc.poll() is not None:
            out, err = proc.communicate()
            raise RuntimeError(
                f"Rust server exited early (code {proc.returncode}):\n"
                f"stdout: {out.decode(errors='replace')}\nstderr: {err.decode(errors='replace')}"
            )
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(0.5)
        result = sock.connect_ex(("127.0.0.1", port))
        sock.close()
        if result == 0:
            return proc
        time.sleep(0.1)
    proc.terminate()
    raise RuntimeError(f"Rust server did not start on port {port} within 10s")


def _free_port() -> int:
    """Return a currently-free TCP port on localhost."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _http_get(port: int, path: str, timeout: float = 5.0):
    """GET `path` from the server on `port`; return (status, headers, body)."""
    try:
        with urlrequest.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as resp:
            return resp.status, resp.headers, resp.read()
    except HTTPError as exc:
        return exc.code, exc.headers, exc.read()


def _stop(proc: subprocess.Popen) -> None:
    """Terminate a server subprocess, escalating to kill if needed."""
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


@pytest.fixture(scope="class")
def rust_server_port():
    """Spin up a live Rust server on a free port for the conformance class."""
    if not is_rust_server_available():
        pytest.skip("rust-server extra not installed")
    port = _free_port()

    proc = _start_rust_server(port)
    yield port
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.mark.skipif(not is_rust_server_available(), reason="rust-server extra not installed")
class TestRustServerConformance:
    """HTTP/1.1 conformance surface; runs against a live Rust server."""

    def _get(self, port, path):
        try:
            with urlrequest.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as resp:
                return resp.status, resp.headers, resp.read()
        except HTTPError as exc:
            # urllib raises HTTPError for 4xx/5xx; surface the error response.
            return exc.code, exc.headers, exc.read()

    def test_hello_world(self, rust_server_port):
        status, headers, body = self._get(rust_server_port, "/")
        assert status == 200
        assert body == b"hello from /"

    def test_status_variants(self, rust_server_port):
        status, _, body = self._get(rust_server_port, "/ok")
        assert status == 200
        status, _, body = self._get(rust_server_port, "/created")
        assert status == 201
        status, _, _ = self._get(rust_server_port, "/no-content")
        assert status == 204

    def test_not_found(self, rust_server_port):
        status, _, _ = self._get(rust_server_port, "/does-not-exist")
        assert status == 404

    def test_server_error(self, rust_server_port):
        status, _, body = self._get(rust_server_port, "/error")
        assert status == 500
        assert b"server error" in body

    def test_headers_carried(self, rust_server_port):
        # /ok returns content-type text/plain
        status, headers, _ = self._get(rust_server_port, "/ok")
        assert status == 200
        content_type = headers.get("content-type", "")
        assert "text/plain" in content_type

    def test_client_disconnect_mid_body(self, rust_server_port):
        # PL-004: a client that drops the connection mid-body must cancel the
        # request without crashing the server or wedging a worker.
        port = rust_server_port
        sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        try:
            sock.sendall(
                b"POST /upload HTTP/1.1\r\n"
                b"Host: 127.0.0.1\r\n"
                b"Content-Length: 4096\r\n"
                b"Content-Type: application/octet-stream\r\n"
                b"\r\n"
                b"partial-body"  # only 12 of the promised 4096 bytes arrive
            )
            # Force an abrupt TCP reset (RST) so the server observes a true
            # client disconnect rather than a graceful EOF with a short body.
            sock.setsockopt(
                socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)
            )
        finally:
            sock.close()

        # Give the server a moment to observe the disconnect and cancel the
        # request (the ASGI app is never invoked for a cancelled request).
        time.sleep(0.2)

        # The server must still be healthy: a disconnected request must not
        # take the process down or poison its connection handling. A crashed
        # server would refuse this follow-up connection.
        status, _, body = self._get(port, "/")
        assert status == 200
        assert body == b"hello from /"
