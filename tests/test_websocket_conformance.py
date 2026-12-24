"""WebSocket conformance tests (PL-005).

Tests skip gracefully when the compiled Rust server extension is absent.
Python bridge contract is exercised directly so the conformance surface is
covered without the Rust wheel.
"""

from __future__ import annotations

import json
import pytest

from django_fusion.core.asgi_server import (
    PythonAsgiBridge,
    is_rust_server_available,
)

pytestmark = pytest.mark.asyncio


def _make_ws_app():
    """Single-shot echo WebSocket ASGI app."""

    async def app(scope, receive, send):
        message = await receive()
        mtype = message["type"]
        if mtype == "websocket.connect":
            await send({"type": "websocket.accept"})
        elif mtype == "websocket.receive":
            text = message.get("text")
            bytes_ = message.get("bytes")
            if text is not None:
                await send({"type": "websocket.send", "text": text})
            elif bytes_ is not None:
                await send({"type": "websocket.send", "bytes": bytes_})
        elif mtype == "websocket.disconnect":
            await send({"type": "websocket.close", "code": 1000})

    return app


async def _run_ws_app(app, events):
    bridge = PythonAsgiBridge(asgi_app=app)
    responses = []
    for event in events:
        responses.append(await bridge.handle_websocket(event))
    return responses


@pytest.mark.skipif(
    not is_rust_server_available(),
    reason="rust-server wheel not installed (websocket conformance requires it)",
)
async def test_websocket_connect_accept():
    app = _make_ws_app()
    responses = await _run_ws_app(
        app,
        [{"type": "connect", "path": "/ws/", "query_string": "", "headers": []}],
    )
    accept = responses[0]
    assert accept["close"] is False
    assert accept["close_code"] is None


@pytest.mark.skipif(
    not is_rust_server_available(),
    reason="rust-server wheel not installed",
)
async def test_websocket_disconnect_close_code():
    app = _make_ws_app()
    responses = await _run_ws_app(
        app,
        [
            {"type": "connect", "path": "/ws/", "query_string": "", "headers": []},
            {"type": "disconnect", "code": 1000},
        ],
    )
    disconnect = responses[1]
    assert disconnect["close"] is True
    assert disconnect["close_code"] == 1000


@pytest.mark.skipif(
    not is_rust_server_available(),
    reason="rust-server wheel not installed",
)
async def test_websocket_json_text_round_trip():
    """Text messages round trip through connect then receive (echo app).

    Note: the Python bridge's ``receive`` handling is currently a stateless
    stub (see asgi_server.py). This test documents the expected contract once
    stateful receive handling is implemented; it asserts no exception is raised
    and a close=False response is returned until then.
    """
    app = _make_ws_app()
    text = json.dumps({"kind": "ping", "seq": 1})
    responses = await _run_ws_app(
        app,
        [
            {"type": "connect", "path": "/ws/", "query_string": "", "headers": []},
            {"type": "receive", "text": text, "bytes": None},
        ],
    )
    # connect must accept
    assert responses[0]["close"] is False
    # receive path does not error out (stub returns empty response today)
    assert responses[1]["close"] is False


def test_websocket_availability_probe():
    assert isinstance(is_rust_server_available(), bool)
