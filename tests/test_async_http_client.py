"""Tests for async HTTP client facade (PL-017).

These tests verify that:
1. All async methods (arequest, aget, apost, aput, apatch, adelete) work
2. Both HttpxBackend and RustHttpBackend support async
3. aclose() properly closes connections
4. Context manager works with async

All requests go to a local, in-process HTTP server — no external network.
"""

from __future__ import annotations

import pytest
import pytest_asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from django_fusion.core.http_client import Client, HttpxBackend, HttpClientError
from django_fusion.core.http_client_rust import RustHttpBackend


@pytest.fixture
def _local_server():
    """Serve a JSON echo payload on a free local port (no external network)."""

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            self._respond_json({"ok": True})

        def do_POST(self):
            self._respond_json({"ok": True})

        def do_PUT(self):
            self._respond_json({"ok": True})

        def do_PATCH(self):
            self._respond_json({"ok": True})

        def do_DELETE(self):
            self._respond_json({"ok": True})

        def _respond_json(self, payload):
            import json as _json

            body = _json.dumps(payload).encode()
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


class TestAsyncHttpxBackend:
    """Async tests for HttpxBackend."""

    @pytest_asyncio.fixture
    async def client(self, _local_server):
        client = Client(base_url=_local_server, backend=HttpxBackend(), allow_private_ips=True)
        yield client
        await client.aclose()

    @pytest.mark.asyncio
    async def test_aget(self, client):
        resp = await client.aget("/echo", timeout=5)
        assert resp.status_code == 200
        data = resp.json()
        assert "ok" in data

    @pytest.mark.asyncio
    async def test_apost(self, client):
        resp = await client.apost("/echo", json={"key": "value"}, timeout=5)
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_aput(self, client):
        resp = await client.aput("/echo", json={"key": "value"}, timeout=5)
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_apatch(self, client):
        resp = await client.apatch("/echo", json={"key": "value"}, timeout=5)
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_adelete(self, client):
        resp = await client.adelete("/echo", timeout=5)
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_arequest(self, client):
        resp = await client.arequest("GET", "/echo", timeout=5)
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_context_manager(self, _local_server):
        async with Client(base_url=_local_server, backend=HttpxBackend(), allow_private_ips=True) as client:
            resp = await client.aget("/echo", timeout=5)
            assert resp.status_code == 200


class TestAsyncRustBackend:
    """Async tests for RustHttpBackend."""

    @pytest_asyncio.fixture
    async def client(self, _local_server):
        client = Client(base_url=_local_server, backend=RustHttpBackend(), allow_private_ips=True)
        yield client
        await client.aclose()

    @pytest.mark.asyncio
    async def test_aget(self, client):
        resp = await client.aget("/echo", timeout=5)
        assert resp.status_code == 200
        data = resp.json()
        assert "ok" in data

    @pytest.mark.asyncio
    async def test_apost(self, client):
        resp = await client.apost("/echo", json={"key": "value"}, timeout=5)
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_aput(self, client):
        resp = await client.aput("/echo", json={"key": "value"}, timeout=5)
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_apatch(self, client):
        resp = await client.apatch("/echo", json={"key": "value"}, timeout=5)
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_adelete(self, client):
        resp = await client.adelete("/echo", timeout=5)
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_arequest(self, client):
        resp = await client.arequest("GET", "/echo", timeout=5)
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_context_manager(self, _local_server):
        async with Client(base_url=_local_server, backend=RustHttpBackend(), allow_private_ips=True) as client:
            resp = await client.aget("/echo", timeout=5)
            assert resp.status_code == 200


class TestAsyncErrorHandling:
    """Async error handling tests."""

    @pytest.mark.asyncio
    async def test_timeout_error(self, _local_server):
        async with Client(base_url=_local_server, backend=HttpxBackend(), allow_private_ips=True) as client:
            with pytest.raises(Exception):
                await client.aget("/echo", timeout=0.0001)

    @pytest.mark.asyncio
    async def test_invalid_url_error(self):
        async with Client(backend=HttpxBackend()) as client:
            with pytest.raises(Exception):
                await client.aget(
                    "http://invalid-domain-that-does-not-exist-12345.com", timeout=1
                )

    @pytest.mark.asyncio
    async def test_request_after_close_raises(self):
        client = Client(backend=HttpxBackend(), allow_private_ips=True)
        await client.aclose()
        with pytest.raises(HttpClientError, match="client is closed"):
            await client.aget("http://127.0.0.1:1", timeout=1)


class TestAsyncMetrics:
    """Async metrics tracking tests."""

    @pytest.mark.asyncio
    async def test_metrics_tracked(self, _local_server):
        async with Client(base_url=_local_server, backend=HttpxBackend(), allow_private_ips=True) as client:
            await client.aget("/echo", timeout=5)
            metrics = client.metrics.snapshot()
            assert metrics["requests"] >= 1
            assert metrics["errors"] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
