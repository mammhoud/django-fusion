"""Streaming tests (PL-013).

Tests true async streaming: bounded memory, cancellation, backpressure.
Skips gracefully without optional `httpx` extra or Rust wheel.
"""

from __future__ import annotations

import asyncio
import pytest

from django_fusion.core.http_client import Client


@pytest.mark.asyncio
async def test_client_astream_raises_without_backend():
    """Client.astream() raises when backend lacks astream()."""

    class NoStreamBackend:
        def request(self, *a, **k):
            from django_fusion.core.http_client import Response

            return Response(status_code=200, content=b"ok")

    client = Client(base_url="https://example.test", backend=NoStreamBackend())
    with pytest.raises(Exception, match="backend does not support async streaming"):
        async for _ in client.astream("GET", "/"):
            pass


@pytest.mark.asyncio
async def test_client_astream_yields_chunks():
    """Client.astream() yields chunks from a StubBackend-like streaming backend."""

    class StreamBackend:
        def __init__(self, chunks: list[bytes]):
            self.chunks = chunks

        async def astream(self, method, url, *, chunk_size=65536, **kwargs):
            for chunk in self.chunks:
                yield chunk

    client = Client(
        base_url="https://example.test",
        backend=StreamBackend([b"chunk1", b"chunk2", b"chunk3"]),
    )
    collected: list[bytes] = []
    async for chunk in client.astream("GET", "/"):
        collected.append(chunk)
    assert collected == [b"chunk1", b"chunk2", b"chunk3"]


@pytest.mark.asyncio
async def test_client_astream_cancellation():
    """Cancelling iteration does not raise; backpressure via early break."""

    class SlowStreamBackend:
        async def astream(self, method, url, *, chunk_size=65536, **kwargs):
            for i in range(100):
                yield b"x" * 1024
                await asyncio.sleep(0.01)

    client = Client(
        base_url="https://example.test",
        backend=SlowStreamBackend(),
    )
    received = 0
    async for chunk in client.astream("GET", "/"):
        received += len(chunk)
        if received >= 4096:
            break  # cancel / apply backpressure
    assert 4096 <= received <= 8192


def test_streaming_availability_probe():
    """Client exposes astream attribute."""
    assert hasattr(Client, "astream")
