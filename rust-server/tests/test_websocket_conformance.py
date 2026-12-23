"""WebSocket conformance tests (M2) - PL-005.

These tests verify that the Rust server correctly handles WebSocket
handshake, message exchange, and close handshake per RFC 6455.
"""

import pytest
import asyncio
import json
import websockets
import threading
import time
import os
import sys

# Add the django-fusion package to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

try:
    import django_fusion_rust_server as rust
    RUST_SERVER_AVAILABLE = True
except ImportError:
    RUST_SERVER_AVAILABLE = False


class TestWebSocketBridge:
    """Test WebSocket bridge that echoes messages back."""

    def __init__(self):
        pass

    def handle(self, event: dict) -> dict:
        """Handle WebSocket event and return response (synchronous for PyO3 bridge)."""
        event_type = event.get("type")

        if event_type == "connect":
            # Accept connection
            return {
                "close": False,
                "close_code": None,
                "text": None,
                "bytes": None
            }
        elif event_type == "receive":
            text = event.get("text")
            bytes_data = event.get("bytes")

            if text is not None:
                return {
                    "close": False,
                    "close_code": None,
                    "text": f"echo: {text}",
                    "bytes": None
                }
            elif bytes_data is not None:
                # bytes_data comes as list of ints from JSON, convert to bytes
                if isinstance(bytes_data, list):
                    bytes_data = bytes(bytes_data)
                return {
                    "close": False,
                    "close_code": None,
                    "text": None,
                    "bytes": b"echo: " + bytes_data
                }
        elif event_type == "disconnect":
            return {
                "close": True,
                "close_code": event.get("code", 1000),
                "text": None,
                "bytes": None
            }

        return {
            "close": True,
            "close_code": 1003,
            "text": None,
            "bytes": None
        }


@pytest.mark.skipif(not RUST_SERVER_AVAILABLE, reason="Rust server not available")
class TestWebSocketConformance:
    """WebSocket conformance tests."""

    @pytest.fixture(scope="class")
    def server_url(self):
        """Start the server on a background thread and return its URL."""
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        config = rust.ServerConfig(
            host="127.0.0.1",
            port=port,
            max_body_bytes=10_485_760,
            max_concurrency=256,
            shutdown_timeout_seconds=30,
            http2=False,
            tls_cert_path=None,
            tls_key_path=None,
            cache_ttl_seconds=60,
            cache_max_entries=1000,
            websocket=True,
        )

        state = rust.ServerState(config)
        # Attach our test WebSocket bridge
        state.attach_ws_bridge(TestWebSocketBridge())

        thread = threading.Thread(target=rust.run, args=(config, state), daemon=True)
        thread.start()

        # Wait for server to start
        time.sleep(1.0)

        yield f"ws://127.0.0.1:{port}"

        # Shutdown
        state.shutdown()
        thread.join(timeout=5.0)

    @pytest.mark.asyncio
    async def test_websocket_handshake(self, server_url):
        """Test successful WebSocket handshake (RFC 6455 Section 4)."""
        async with websockets.connect(server_url) as ws:
            # Send a text message
            await ws.send("hello")
            response = await ws.recv()
            assert response == "echo: hello"

    @pytest.mark.asyncio
    async def test_websocket_binary_message(self, server_url):
        """Test binary WebSocket message handling."""
        async with websockets.connect(server_url) as ws:
            await ws.send(b"binary data")
            response = await ws.recv()
            assert response == b"echo: binary data"

    @pytest.mark.asyncio
    async def test_websocket_ping_pong(self, server_url):
        """Test WebSocket ping/pong (RFC 6455 Section 5.5.2)."""
        async with websockets.connect(server_url) as ws:
            pong_waiter = await ws.ping(b"test-payload")
            await pong_waiter  # Should not timeout

    @pytest.mark.asyncio
    async def test_websocket_close_handshake(self, server_url):
        """Test WebSocket close handshake (RFC 6455 Section 5.5.1)."""
        async with websockets.connect(server_url) as ws:
            await ws.close(code=1000, reason="test close")
            # Connection should close cleanly

    @pytest.mark.asyncio
    async def test_concurrent_websocket_connections(self, server_url):
        """Test multiple concurrent WebSocket connections."""
        async def connect_and_send(i):
            async with websockets.connect(server_url) as ws:
                await ws.send(f"message {i}")
                response = await ws.recv()
                return response

        # Connect 10 clients concurrently
        tasks = [connect_and_send(i) for i in range(10)]
        responses = await asyncio.gather(*tasks)

        for i, resp in enumerate(responses):
            assert resp == f"echo: message {i}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])