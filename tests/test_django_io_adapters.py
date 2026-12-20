"""Tests for Django request/response boundary adapters."""

from __future__ import annotations

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import RequestFactory

from django_fusion.core.adapters import DjangoRequestAdapter, DjangoResponseAdapter, error_to_contract
from django_fusion.routes.contracts import ContractError
from django_fusion.routes.io_contracts import (
    FileResponseContract,
    FragmentResponse,
    HtmlResponse,
    JsonResponseContract,
    PermissionErrorResponse,
    RedirectResponse,
    RequestLimits,
    SseResponse,
    StreamResponse,
    ValidationErrorResponse,
)


class TestDjangoRequestAdapter:
    def test_to_context_basic(self):
        rf = RequestFactory()
        request = rf.get("/items/?page=2")
        adapter = DjangoRequestAdapter()
        ctx = adapter.to_context(request, route_name="items-list", response_mode="html")
        assert ctx.method == "GET"
        assert ctx.path == "/items/"
        assert ctx.route_name == "items-list"
        assert ctx.response_mode == "html"
        assert ctx.query_string == "page=2"

    def test_to_context_post(self):
        rf = RequestFactory()
        request = rf.post("/items/", {"name": "x"})
        adapter = DjangoRequestAdapter()
        ctx = adapter.to_context(request, route_name="items-create")
        assert ctx.method == "POST"
        assert ctx.route_name == "items-create"

    def test_to_context_uses_resolver_match(self):
        rf = RequestFactory()
        request = rf.get("/items/")

        class Match:
            url_name = "items-list"
            view_name = "app:items-list"

        request.resolver_match = Match()
        adapter = DjangoRequestAdapter()
        ctx = adapter.to_context(request)
        assert ctx.route_name == "items-list"

    def test_to_context_request_id_from_header(self):
        rf = RequestFactory()
        request = rf.get("/items/", HTTP_X_REQUEST_ID="req-123")
        adapter = DjangoRequestAdapter()
        ctx = adapter.to_context(request, route_name="items")
        assert ctx.request_id == "req-123"

    def test_to_context_no_secrets_in_metadata(self):
        rf = RequestFactory()
        request = rf.get("/items/", HTTP_AUTHORIZATION="Bearer secret", HTTP_COOKIE="session=abc")
        adapter = DjangoRequestAdapter()
        ctx = adapter.to_context(request, route_name="items")
        d = ctx.to_dict()
        assert "authorization" not in str(d).lower()
        assert "cookie" not in str(d).lower()
        assert "secret" not in str(d).lower()

    def test_read_body_within_limit(self):
        rf = RequestFactory()
        request = rf.post("/items/", data=b"hello", content_type="application/octet-stream")
        adapter = DjangoRequestAdapter(limits=RequestLimits(max_body_bytes=1024))
        assert adapter.read_body(request) == b"hello"

    def test_read_body_over_limit_raises(self):
        rf = RequestFactory()
        request = rf.post("/items/", data=b"x" * 100, content_type="application/octet-stream")
        adapter = DjangoRequestAdapter(limits=RequestLimits(max_body_bytes=10))
        with pytest.raises(ValueError, match="exceeds limit"):
            adapter.read_body(request)

    def test_read_body_over_limit_by_content_length(self):
        rf = RequestFactory()
        request = rf.post("/items/", data=b"ok", content_type="application/octet-stream")
        request.META["CONTENT_LENGTH"] = "999999"
        adapter = DjangoRequestAdapter(limits=RequestLimits(max_body_bytes=10))
        with pytest.raises(ValueError, match="exceeds limit"):
            adapter.read_body(request)


class TestDjangoResponseAdapter:
    def test_html_response(self):
        adapter = DjangoResponseAdapter()
        resp = adapter.render(HtmlResponse(content="<h1>Hi</h1>", status=200))
        assert resp.status_code == 200
        assert b"<h1>Hi</h1>" in resp.content
        assert "text/html" in resp["Content-Type"]

    def test_fragment_response(self):
        adapter = DjangoResponseAdapter()
        resp = adapter.render(FragmentResponse(content="<div>x</div>", target="#main", status=200))
        assert resp.status_code == 200
        assert resp["X-Fragment-Target"] == "#main"
        assert b"<div>x</div>" in resp.content

    def test_json_response(self):
        adapter = DjangoResponseAdapter()
        resp = adapter.render(JsonResponseContract(payload={"ok": True, "n": 1}, status=201))
        assert resp.status_code == 201
        import json
        assert json.loads(resp.content) == {"ok": True, "n": 1}

    def test_redirect_response(self):
        adapter = DjangoResponseAdapter()
        resp = adapter.render(RedirectResponse(location="/login/", status=302))
        assert resp.status_code == 302
        assert resp["Location"] == "/login/"

    def test_validation_error_response(self):
        adapter = DjangoResponseAdapter()
        resp = adapter.render(ValidationErrorResponse(errors=(("name", "required"),), status=400))
        assert resp.status_code == 400
        import json
        data = json.loads(resp.content)
        assert data["error"] == "validation_error"
        assert data["errors"]["name"] == "required"

    def test_permission_error_response(self):
        adapter = DjangoResponseAdapter()
        resp = adapter.render(PermissionErrorResponse(message="Nope", status=403))
        assert resp.status_code == 403
        import json
        assert json.loads(resp.content)["error"] == "permission_denied"

    def test_file_response_streams_and_closes(self):
        class CloseableBytes:
            def __init__(self, data: bytes):
                self._data = data
                self.closed = False
                self.pos = 0

            def read(self, n=-1):
                if self.pos >= len(self._data):
                    return b""
                if n < 0:
                    n = len(self._data) - self.pos
                chunk = self._data[self.pos : self.pos + n]
                self.pos += n
                return chunk

            def close(self):
                self.closed = True

        content = CloseableBytes(b"hello file")
        adapter = DjangoResponseAdapter()
        resp = adapter.render(FileResponseContract(filename="test.txt", content=content))
        assert resp.status_code == 200
        assert resp["Content-Disposition"] == 'attachment; filename="test.txt"'
        body = b"".join(resp.streaming_content)
        assert body == b"hello file"
        # StreamingHttpResponse.close() triggers request_finished DB signal in this test env;
        # verify the contract cleanup via the iterator's close protocol instead.
        if hasattr(resp.streaming_content, "close"):
            resp.streaming_content.close()
        assert content.closed is True

    def test_stream_response_closes(self):
        class CloseableIter:
            def __init__(self):
                self.closed = False

            def __iter__(self):
                yield b"a"
                yield b"b"

            def close(self):
                self.closed = True

        stream = CloseableIter()
        adapter = DjangoResponseAdapter()
        resp = adapter.render(StreamResponse(stream=stream, content_type="text/plain"))
        assert b"".join(resp.streaming_content) == b"ab"
        if hasattr(resp.streaming_content, "close"):
            resp.streaming_content.close()
        assert stream.closed is True

    def test_sse_response(self):
        adapter = DjangoResponseAdapter()
        resp = adapter.render(SseResponse(events=["hello", "world"], event_name="msg"))
        assert resp.status_code == 200
        assert resp["Content-Type"].startswith("text/event-stream")
        body = b"".join(resp.streaming_content)
        assert b"event: msg" in body
        assert b"data: hello" in body
        assert b"data: world" in body

    def test_sse_response_closes(self):
        closed = []

        class Events:
            def __iter__(self):
                yield "one"

            def close(self):
                closed.append(True)

        adapter = DjangoResponseAdapter()
        resp = adapter.render(SseResponse(events=Events()))
        list(resp.streaming_content)
        if hasattr(resp.streaming_content, "close"):
            resp.streaming_content.close()
        assert closed == [True]

    def test_header_safety_strips_hop_by_hop(self):
        adapter = DjangoResponseAdapter()
        resp = adapter.render(
            HtmlResponse(
                content="ok",
                headers=(("X-Ok", "1"), ("Connection", "keep-alive"), ("Keep-Alive", "timeout=5")),
            )
        )
        assert resp["X-Ok"] == "1"
        assert "Connection" not in resp
        assert "Keep-Alive" not in resp

    def test_unsupported_contract_raises(self):
        adapter = DjangoResponseAdapter()
        with pytest.raises(TypeError):
            adapter.render(object())  # type: ignore[arg-type]


class TestErrorToContract:
    def test_permission_denied(self):
        contract = error_to_contract(PermissionDenied("nope"))
        assert isinstance(contract, PermissionErrorResponse)
        assert contract.status == 403

    def test_validation_error_dict(self):
        contract = error_to_contract(ValidationError({"name": ["required"]}))
        assert isinstance(contract, ValidationErrorResponse)
        assert contract.status == 400
        assert ("name", "required") in contract.errors

    def test_validation_error_messages(self):
        contract = error_to_contract(ValidationError(["bad"]))
        assert isinstance(contract, ValidationErrorResponse)
        assert ("__all__", "bad") in contract.errors

    def test_contract_error(self):
        contract = error_to_contract(ContractError("bad input"))
        assert isinstance(contract, ValidationErrorResponse)
        assert contract.status == 400

    def test_unknown_error_is_sanitized(self):
        contract = error_to_contract(RuntimeError("secret stack"))
        assert isinstance(contract, JsonResponseContract)
        assert contract.status == 500
        assert contract.payload == {"error": "internal_error"}