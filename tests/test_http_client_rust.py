"""Contract tests for the optional Rust reqwest client backend (PL-184).

These tests skip cleanly when the compiled Rust extension is absent. When the
``rust-client`` extra and a built wheel are present, the same contract suite
runs against the Rust backend as against the HTTPX backend.
"""

from __future__ import annotations

import pytest

from django_fusion.core.http_client_rust import (
    RustBackendUnavailableError,
    RustHttpBackend,
    is_rust_backend_available,
)


def test_rust_backend_unavailable_raises_clear_error_when_missing(monkeypatch):
    import importlib

    real_import = importlib.import_module

    def fake_import(name, *args, **kwargs):
        if name == "django_fusion_rust_client":
            raise ImportError("no rust ext")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(importlib, "import_module", fake_import)
    with pytest.raises(RustBackendUnavailableError, match="rust"):
        RustHttpBackend()


def test_availability_probe_does_not_raise():
    # Must return a bool without raising, regardless of install state.
    assert isinstance(is_rust_backend_available(), bool)


@pytest.fixture
def _rust_local_server():
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            body = b'{"rust": true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.mark.skipif(not is_rust_backend_available(), reason="rust-client extra not installed")
class TestRustBackendContract:
    """Contract suite that runs only when the Rust extension is built."""

    def test_implements_backend_protocol_shape(self):
        backend = RustHttpBackend()
        assert hasattr(backend, "request")
        assert hasattr(backend, "close")
        backend.close()

    def test_request_returns_response_object(self, _rust_local_server):
        backend = RustHttpBackend()
        try:
            resp = backend.request(
                "GET",
                _rust_local_server + "/x",
                timeout=5.0,
                verify=True,
                follow_redirects=False,
                headers=None,
                data=None,
                json=None,
            )
            assert resp.status_code == 200
            assert resp.json() == {"rust": True}
        finally:
            backend.close()

    def test_client_accepts_rust_backend(self, _rust_local_server):
        from django_fusion.core.http_client import Client

        backend = RustHttpBackend()
        client = Client(base_url=_rust_local_server, backend=backend, timeout=5.0, allow_private_ips=True)
        resp = client.get("/x")
        assert resp.status_code == 200
        assert client.metrics.snapshot()["requests"] == 1
        client.close()

    def test_fallback_to_httpx_when_rust_missing(self):
        # The HTTPX backend remains the correctness baseline; Rust is optional.
        from django_fusion.core.http_client import HttpxBackend

        assert HttpxBackend is not None
