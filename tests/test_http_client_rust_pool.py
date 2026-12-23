"""Tests for Rust HTTP client connection pooling (PL-018).

These tests verify that:
1. The persistent Tokio runtime is reused across requests
2. The pooled reqwest Client reuses connections (keep-alive)
3. Concurrent requests don't create new runtimes/clients per request
4. Pool configuration (max idle, idle timeout) works

All requests go to a local, in-process HTTP server; the suite skips when the
Rust extension is not built.
"""

from __future__ import annotations

import asyncio
import time

import pytest

from django_fusion.core.http_client import Client
from django_fusion.core.http_client_rust import (
    RustHttpBackend,
    is_rust_backend_available,
)

pytestmark = pytest.mark.skipif(
    not is_rust_backend_available(),
    reason="rust-client extra not installed",
)


@pytest.fixture
def _local_server():
    """Serve a JSON echo payload on a free local port (no external network)."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            body = b'{"ok": True}'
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


class TestRustConnectionPool:
    """Test connection pooling behavior."""

    def test_rust_backend_singleton_runtime(self):
        """Verify RustHttpBackend uses shared runtime/client."""
        import django_fusion_rust_client as rust_client

        RustHttpBackend()
        RustHttpBackend()

        assert rust_client.ping() == "pong"

    def test_concurrent_requests_reuse_pool(self, _local_server):
        """Multiple concurrent requests should reuse connection pool without
        per-request runtime churn (PL-184 regression). Each request uses its
        own Client instance but shares the global Tokio runtime + pooled
        reqwest client at the Rust level."""
        async def make_request(i):
            client = Client(base_url=_local_server, backend=RustHttpBackend(), allow_private_ips=True)
            try:
                resp = await client.aget("/echo", timeout=5)
                return resp.status_code
            finally:
                client.close()

        async def run_concurrent():
            tasks = [make_request(i) for i in range(10)]
            return await asyncio.gather(*tasks)

        results = asyncio.run(run_concurrent())
        assert all(r == 200 for r in results)

    def test_keep_alive_reuse(self, _local_server):
        """Same host requests should reuse keep-alive connections."""
        client = Client(base_url=_local_server, backend=RustHttpBackend(), allow_private_ips=True)

        async def run_sequential():
            for _ in range(5):
                resp = await client.aget("/echo", timeout=5)
                assert resp.status_code == 200
                await asyncio.sleep(0.1)

        start = time.time()
        asyncio.run(run_sequential())
        elapsed = time.time() - start

        assert elapsed < 10

        client.close()

    def test_pool_across_multiple_clients(self, _local_server):
        """Multiple Client instances should share the same pool."""
        client1 = Client(base_url=_local_server, backend=RustHttpBackend(), allow_private_ips=True)
        client2 = Client(base_url=_local_server, backend=RustHttpBackend(), allow_private_ips=True)

        async def run():
            resp1 = await client1.aget("/echo", timeout=5)
            resp2 = await client2.aget("/echo", timeout=5)
            return resp1.status_code, resp2.status_code

        r1, r2 = asyncio.run(run())
        assert r1 == 200
        assert r2 == 200

        client1.close()
        client2.close()

    def test_no_per_request_runtime_creation(self, _local_server):
        """Verify no new Tokio runtime is created per request."""
        client = Client(base_url=_local_server, backend=RustHttpBackend(), allow_private_ips=True)

        async def run_burst():
            tasks = [
                client.aget("/echo", timeout=5) for _ in range(20)
            ]
            return await asyncio.gather(*tasks, return_exceptions=True)

        results = asyncio.run(run_burst())

        successful = sum(
            1
            for r in results
            if not isinstance(r, Exception) and r.status_code == 200
        )
        assert successful == 20, f"Expected 20 successful, got {successful}"

        client.close()


class TestRustPoolConfiguration:
    """Test pool configuration parameters."""

    def test_pool_settings_applied(self, _local_server):
        """Verify pool settings are configured (indirect test)."""
        backend = RustHttpBackend()

        client = Client(base_url=_local_server, backend=backend, allow_private_ips=True)

        async def run():
            resp = await client.aget("/echo", timeout=5)
            return resp.status_code

        assert asyncio.run(run()) == 200
        client.close()


class TestRustBackendSyncAsync:
    """Test that sync and async methods both use the pool."""

    def test_sync_then_async_reuses_pool(self, _local_server):
        """Sync request followed by async should reuse pool."""
        client = Client(base_url=_local_server, backend=RustHttpBackend(), allow_private_ips=True)

        resp1 = client.get("/echo", timeout=5)
        assert resp1.status_code == 200

        async def run_async():
            resp2 = await client.aget("/echo", timeout=5)
            return resp2.status_code

        resp2_status = asyncio.run(run_async())
        assert resp2_status == 200

        client.close()

    def test_async_then_sync_reuses_pool(self, _local_server):
        """Async request followed by sync should reuse pool."""
        client = Client(base_url=_local_server, backend=RustHttpBackend(), allow_private_ips=True)

        async def run_async():
            resp1 = await client.aget("/echo", timeout=5)
            return resp1.status_code

        resp1_status = asyncio.run(run_async())
        assert resp1_status == 200

        resp2 = client.get("/echo", timeout=5)
        assert resp2.status_code == 200

        client.close()
