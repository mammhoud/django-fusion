"""Tests for the requests-inspired HTTP client facade (PL-183)."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from django_fusion.core.http_client import (
    Client,
    HttpClientBackendUnavailableError,
    HttpClientConnectionError,
    HttpClientError,
    HttpClientTimeoutError,
    HttpResponseError,
    HttpResponseTooLargeError,
    Response,
    UNSAFE_METHODS,
)


class StubBackend:
    """In-memory backend for deterministic facade tests."""

    def __init__(self, response: Response | None = None, raises: Exception | None = None):
        self.response = response or Response(status_code=200, content=b"ok")
        self.raises = raises
        self.calls: list[dict] = []
        self.closed = False

    def request(self, method, url, *, timeout, verify, follow_redirects, headers, data, json=None):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "timeout": timeout,
                "verify": verify,
                "follow_redirects": follow_redirects,
                "headers": dict(headers or {}),
                "data": data,
                "json": json,
            }
        )
        if self.raises is not None:
            raise self.raises
        return self.response

    def close(self):
        self.closed = True


def _client(backend=None, **kwargs):
    return Client(base_url=kwargs.pop("base_url", "https://example.test"), backend=backend or StubBackend(), **kwargs)


class TestLifecycle:
    def test_context_manager_closes_backend(self):
        backend = StubBackend()
        with _client(backend) as client:
            client.get("/x")
        assert backend.closed is True

    def test_double_close_is_safe(self):
        backend = StubBackend()
        client = _client(backend)
        client.close()
        client.close()
        assert backend.closed is True

    def test_request_after_close_raises(self):
        client = _client(StubBackend())
        client.close()
        with pytest.raises(HttpClientError, match="closed"):
            client.get("/x")

    def test_base_url_validation(self):
        with pytest.raises(HttpClientError, match="http"):
            Client(base_url="ftp://x", backend=StubBackend())

    def test_timeout_validation(self):
        with pytest.raises(HttpClientError, match="timeout"):
            Client(base_url="https://x", timeout=0, backend=StubBackend())


class TestRequests:
    def test_get_builds_url_and_forwards_options(self):
        backend = StubBackend(Response(status_code=200, content=b"hi"))
        client = _client(backend, timeout=2.5, verify=False, follow_redirects=True)
        resp = client.get("/health", headers={"X-Test": "1"})
        assert resp.status_code == 200
        call = backend.calls[0]
        assert call["url"] == "https://example.test/health"
        assert call["timeout"] == 2.5
        assert call["verify"] is False
        assert call["follow_redirects"] is True
        assert call["headers"]["X-Test"] == "1"

    def test_absolute_url_bypasses_base(self):
        backend = StubBackend()
        client = _client(backend)
        client.get("https://other.test/x")
        assert backend.calls[0]["url"] == "https://other.test/x"

    def test_relative_url_without_base_raises(self):
        client = Client(base_url="", backend=StubBackend())
        with pytest.raises(HttpClientError, match="base_url"):
            client.get("/x")

    def test_post_sends_data(self):
        backend = StubBackend(Response(status_code=201, content=b"{}"))
        client = _client(backend)
        client.post("/items", json={"a": 1})
        assert backend.calls[0]["json"] == {"a": 1}

    def test_raise_for_status(self):
        backend = StubBackend(Response(status_code=500, content=b"err"))
        client = _client(backend)
        with pytest.raises(HttpResponseError) as exc:
            client.get("/x", raise_for_status=True)
        assert exc.value.status_code == 500

    def test_response_too_large(self):
        backend = StubBackend(Response(status_code=200, content=b"x" * 100))
        client = _client(backend, max_response_bytes=10)
        with pytest.raises(HttpResponseTooLargeError):
            client.get("/x")

    def test_timeout_error_mapping(self):
        client = _client(StubBackend(raises=HttpClientTimeoutError("slow")))
        with pytest.raises(HttpClientTimeoutError):
            client.get("/x")

    def test_connection_error_mapping(self):
        client = _client(StubBackend(raises=HttpClientConnectionError("down")))
        with pytest.raises(HttpClientConnectionError):
            client.get("/x")

    def test_unsafe_methods_not_retried(self):
        backend = StubBackend(raises=HttpClientConnectionError("down"))
        client = _client(backend)
        for method in ("post", "put", "patch", "delete"):
            backend.calls.clear()
            with pytest.raises(HttpClientConnectionError):
                getattr(client, method)("/x")
            assert len(backend.calls) == 1  # no automatic retry

    def test_unsafe_methods_constant(self):
        assert UNSAFE_METHODS == {"POST", "PUT", "PATCH", "DELETE"}


class TestResponse:
    def test_json_and_ok(self):
        resp = Response(status_code=200, content=b'{"a": 1}')
        assert resp.json() == {"a": 1}
        assert resp.ok is True

    def test_iter_bytes(self):
        resp = Response(status_code=200, content=b"abcdef")
        chunks = list(resp.iter_bytes(chunk_size=2))
        assert chunks == [b"ab", b"cd", b"ef"]

    def test_streaming_cleanup_via_close(self):
        # Response is a value object; cleanup is the client lifecycle.
        backend = StubBackend()
        client = _client(backend)
        list(client.get("/x").iter_bytes())
        client.close()
        assert backend.closed is True


class TestHttpxBackendOptional:
    def test_backend_unavailable_raises_clear_error(self, monkeypatch):
        import builtins

        real_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "httpx":
                raise ImportError("no httpx")
            return real_import(name, *args, **kwargs)

        monkeypatch.setattr(builtins, "__import__", fake_import)
        with pytest.raises(HttpClientBackendUnavailableError, match="httpx"):
            Client(base_url="https://x")  # no backend injected -> httpx required

    def test_httpx_backend_contract_when_installed(self):
        pytest.importorskip("httpx")
        from django_fusion.core.http_client import HttpxBackend

        backend = HttpxBackend()
        assert hasattr(backend, "request")
        assert hasattr(backend, "close")
        backend.close()


@pytest.fixture
def local_server():
    """Minimal local HTTP server for lifecycle/connection-reuse checks."""
    requests_seen: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # silence
            pass

        def do_GET(self):
            requests_seen.append(self.path)
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "/target")
                self.end_headers()
                return
            body = json.dumps({"path": self.path}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}", requests_seen
    server.shutdown()
    server.server_close()


class TestLocalServerIntegration:
    def test_lifecycle_and_connection_reuse(self, local_server):
        base, seen = local_server
        pytest.importorskip("httpx")
        from django_fusion.core.http_client import HttpxBackend

        backend = HttpxBackend()
        client = Client(base_url=base, backend=backend, timeout=5.0, allow_private_ips=True)
        with client:
            r1 = client.get("/a")
            r2 = client.get("/b")
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r1.json() == {"path": "/a"}
        assert seen == ["/a", "/b"]

    def test_redirect_policy(self, local_server):
        base, seen = local_server
        pytest.importorskip("httpx")
        from django_fusion.core.http_client import HttpxBackend

        backend = HttpxBackend()
        client = Client(base_url=base, backend=backend, follow_redirects=False, allow_private_ips=True)
        resp = client.get("/redirect")
        assert resp.status_code == 302
        client.close()


class TestClientMetrics:
    def test_metrics_track_requests_and_latency(self):
        backend = StubBackend(Response(status_code=200, content=b"hello"))
        client = _client(backend)
        client.get("/a")
        client.get("/b")
        snap = client.metrics.snapshot()
        assert snap["requests"] == 2
        assert snap["errors"] == 0
        assert snap["bytes_recv"] == 10
        assert snap["latency_p50_ms"] >= 0

    def test_metrics_record_timeout_and_connection_errors(self):
        client = _client(StubBackend(raises=HttpClientTimeoutError("t")))
        with pytest.raises(HttpClientTimeoutError):
            client.get("/x")
        snap = client.metrics.snapshot()
        assert snap["timeouts"] == 1
        assert snap["errors"] == 1

    def test_metrics_record_too_large(self):
        backend = StubBackend(Response(status_code=200, content=b"x" * 100))
        client = _client(backend, max_response_bytes=10)
        with pytest.raises(HttpResponseTooLargeError):
            client.get("/x")
        assert client.metrics.snapshot()["too_large"] == 1

    def test_metrics_snapshot_is_json_serializable_and_non_secret(self):
        import json as json_lib

        backend = StubBackend(Response(status_code=200, content=b"ok"))
        client = _client(backend)
        client.get("/secret-path", headers={"Authorization": "Bearer SUPERSECRET"})
        snap = client.metrics.snapshot()
        blob = json_lib.dumps(snap)
        assert "SUPERSECRET" not in blob
        assert "secret-path" not in blob


class TestSSRFProtection:
    """Tests for SSRF (Server-Side Request Forgery) protection."""

    def test_blocks_localhost_ipv4(self):
        backend = StubBackend(Response(status_code=200, content=b"ok"))
        client = _client(backend)
        with pytest.raises(HttpClientConnectionError, match="SSRF protection"):
            client.get("http://127.0.0.1:8080/")

    def test_blocks_private_rfc1918_10(self):
        backend = StubBackend(Response(status_code=200, content=b"ok"))
        client = _client(backend)
        with pytest.raises(HttpClientConnectionError, match="SSRF protection"):
            client.get("http://10.0.0.1:8080/")

    def test_blocks_private_rfc1918_172(self):
        backend = StubBackend(Response(status_code=200, content=b"ok"))
        client = _client(backend)
        with pytest.raises(HttpClientConnectionError, match="SSRF protection"):
            client.get("http://172.16.0.1:8080/")

    def test_blocks_private_rfc1918_192(self):
        backend = StubBackend(Response(status_code=200, content=b"ok"))
        client = _client(backend)
        with pytest.raises(HttpClientConnectionError, match="SSRF protection"):
            client.get("http://192.168.1.1:8080/")

    def test_blocks_link_local(self):
        backend = StubBackend(Response(status_code=200, content=b"ok"))
        client = _client(backend)
        with pytest.raises(HttpClientConnectionError, match="SSRF protection"):
            client.get("http://169.254.169.254/")

    def test_blocks_metadata_hostname(self):
        backend = StubBackend(Response(status_code=200, content=b"ok"))
        client = _client(backend)
        with pytest.raises(HttpClientConnectionError, match="SSRF protection"):
            client.get("http://metadata.google.internal/")

    def test_allows_public_ips(self):
        backend = StubBackend(Response(status_code=200, content=b"ok"))
        client = _client(backend)
        # This should not raise (Google DNS)
        url = client._url("http://8.8.8.8/")
        assert url == "http://8.8.8.8/"

    def test_allow_private_ips_bypasses_protection(self):
        backend = StubBackend(Response(status_code=200, content=b"ok"))
        client = _client(backend, allow_private_ips=True)
        # Should not raise when allow_private_ips=True
        url = client._url("http://127.0.0.1:8080/")
        assert url == "http://127.0.0.1:8080/"

    def test_blocks_ipv6_loopback(self):
        backend = StubBackend(Response(status_code=200, content=b"ok"))
        client = _client(backend)
        with pytest.raises(HttpClientConnectionError, match="SSRF protection"):
            client.get("http://[::1]:8080/")

    def test_blocks_ipv6_ula(self):
        backend = StubBackend(Response(status_code=200, content=b"ok"))
        client = _client(backend)
        with pytest.raises(HttpClientConnectionError, match="SSRF protection"):
            client.get("http://[fd00::1]:8080/")
