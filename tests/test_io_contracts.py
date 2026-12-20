"""Tests for request, response and HTML I/O contract types."""

from __future__ import annotations

import pytest

from django_fusion.routes.io_contracts import (
    FileResponseContract,
    FragmentResponse,
    HOP_BY_HOP_HEADERS,
    HtmlResponse,
    JsonResponseContract,
    PermissionErrorResponse,
    RedirectResponse,
    RequestContext,
    RequestLimits,
    ResponseContractError,
    ResponseVariant,
    SseResponse,
    StreamResponse,
    ValidationErrorResponse,
    _header_dict,
    sanitize_headers,
    validate_header_name,
    validate_header_value,
    validate_status,
)


class TestValidateStatus:
    def test_valid_statuses(self):
        assert validate_status(200) == 200
        assert validate_status(201) == 201
        assert validate_status(302) == 302
        assert validate_status(400) == 400
        assert validate_status(500) == 500

    def test_informational_allowed(self):
        assert validate_status(100, allow_informational=True) == 100

    def test_informational_not_allowed_by_default(self):
        with pytest.raises(ResponseContractError):
            validate_status(100)

    def test_too_low_raises(self):
        with pytest.raises(ResponseContractError):
            validate_status(199)

    def test_too_high_raises(self):
        with pytest.raises(ResponseContractError):
            validate_status(600)

    def test_bool_rejected(self):
        with pytest.raises(ResponseContractError):
            validate_status(True)

    def test_non_int_rejected(self):
        with pytest.raises(ResponseContractError):
            validate_status("200")


class TestValidateHeaderName:
    def test_valid_names(self):
        assert validate_header_name("Content-Type") == "Content-Type"
        assert validate_header_name("X-Custom-Header") == "X-Custom-Header"
        assert validate_header_name("ETag") == "ETag"

    def test_invalid_names(self):
        with pytest.raises(ResponseContractError):
            validate_header_name("Invalid Header")
        with pytest.raises(ResponseContractError):
            validate_header_name("Header:Name")
        with pytest.raises(ResponseContractError):
            validate_header_name("")

    def test_control_chars_rejected(self):
        with pytest.raises(ResponseContractError):
            validate_header_name("Header\x00Name")


class TestValidateHeaderValue:
    def test_valid_values(self):
        assert validate_header_value("text/html") == "text/html"
        assert validate_header_value("") == ""
        assert validate_header_value("a,b,c") == "a,b,c"

    def test_cr_rejected(self):
        with pytest.raises(ResponseContractError, match="CR"):
            validate_header_value("line1\rline2")

    def test_lf_rejected(self):
        with pytest.raises(ResponseContractError, match="LF"):
            validate_header_value("line1\nline2")

    def test_nul_rejected(self):
        with pytest.raises(ResponseContractError, match="NUL"):
            validate_header_value("value\x00")


class TestSanitizeHeaders:
    def test_mapping_input(self):
        result = sanitize_headers({"Content-Type": "text/html", "X-Custom": "value"})
        assert ("content-type", "text/html") in result
        assert ("x-custom", "value") in result

    def test_iterable_input(self):
        result = sanitize_headers([("Content-Type", "text/html"), ("X-Custom", "value")])
        assert ("content-type", "text/html") in result
        assert ("x-custom", "value") in result

    def test_none_input(self):
        result = sanitize_headers(None)
        assert result == ()

    def test_hop_by_hop_stripped(self):
        for hop in HOP_BY_HOP_HEADERS:
            result = sanitize_headers({hop: "value", "X-Keep": "yes"})
            assert all(h != hop for h, _ in result)
            assert ("x-keep", "yes") in result

    def test_connection_header_strips_named(self):
        result = sanitize_headers({
            "Connection": "keep-alive, X-Custom",
            "X-Custom": "value",
            "X-Keep": "yes",
        })
        assert all(h != "x-custom" for h, _ in result)
        assert ("x-keep", "yes") in result

    def test_duplicate_headers_combined(self):
        result = sanitize_headers([("X-Test", "a"), ("X-Test", "b")])
        d = _header_dict(result)
        assert d["x-test"] == "a, b"


class TestRequestLimits:
    def test_defaults(self):
        limits = RequestLimits()
        assert limits.max_body_bytes == 1_048_576
        assert limits.max_header_bytes == 65_536
        assert limits.max_upload_bytes == 10_485_760
        assert limits.max_page_size == 100

    def test_custom_limits(self):
        limits = RequestLimits(max_body_bytes=2000, max_page_size=50)
        assert limits.max_body_bytes == 2000
        assert limits.max_page_size == 50

    def test_zero_or_negative_raises(self):
        with pytest.raises(ResponseContractError):
            RequestLimits(max_body_bytes=0)
        with pytest.raises(ResponseContractError):
            RequestLimits(max_body_bytes=-1)
        with pytest.raises(ResponseContractError):
            RequestLimits(max_page_size=0)

    def test_bool_rejected(self):
        with pytest.raises(ResponseContractError):
            RequestLimits(max_body_bytes=True)


class TestRequestContext:
    def test_minimal_valid(self):
        ctx = RequestContext(
            method="GET",
            path="/items/",
            route_name="items-list",
        )
        assert ctx.method == "GET"
        assert ctx.path == "/items/"
        assert ctx.route_name == "items-list"
        assert ctx.response_mode == "html"

    def test_full_context(self):
        ctx = RequestContext(
            method="POST",
            path="/items/1/",
            route_name="items-detail",
            response_mode="json",
            request_id="req-123",
            query_string="page=2",
            metadata=(("user", "admin"), ("trace", "abc")),
        )
        assert ctx.method == "POST"
        assert ctx.response_mode == "json"
        assert ctx.request_id == "req-123"
        assert ctx.query_string == "page=2"
        assert ctx.get_metadata() == {"trace": "abc", "user": "admin"}

    def test_method_normalized(self):
        ctx = RequestContext(method="get", path="/", route_name="home")
        assert ctx.method == "GET"

    def test_invalid_path_raises(self):
        with pytest.raises(ResponseContractError, match="must start with"):
            RequestContext(method="GET", path="items/", route_name="items")

    def test_path_with_query_raises(self):
        with pytest.raises(ResponseContractError, match="must not include query"):
            RequestContext(method="GET", path="/items/?page=1", route_name="items")

    def test_path_with_fragment_raises(self):
        with pytest.raises(ResponseContractError, match="must not include query"):
            RequestContext(method="GET", path="/items/#section", route_name="items")

    def test_control_chars_in_path_raises(self):
        with pytest.raises(ResponseContractError, match="control characters"):
            RequestContext(method="GET", path="/\x00items/", route_name="items")

    def test_empty_route_name_raises(self):
        with pytest.raises(ResponseContractError, match="non-empty string"):
            RequestContext(method="GET", path="/", route_name="")

    def test_invalid_response_mode_raises(self):
        from django_fusion.routes.contracts import ContractError
        with pytest.raises(ContractError):
            RequestContext(method="GET", path="/", route_name="home", response_mode="xml")

    def test_invalid_request_id_raises(self):
        with pytest.raises(ResponseContractError):
            RequestContext(method="GET", path="/", route_name="home", request_id="")
        with pytest.raises(ResponseContractError):
            RequestContext(method="GET", path="/", route_name="home", request_id="bad\x00id")

    def test_control_chars_in_query_string_raises(self):
        with pytest.raises(ResponseContractError):
            RequestContext(method="GET", path="/", route_name="home", query_string="a\x00b")

    def test_metadata_normalized(self):
        ctx = RequestContext(method="GET", path="/", route_name="home", metadata=(("b", "2"), ("a", "1")))
        assert ctx.get_metadata() == {"a": "1", "b": "2"}

    def test_to_dict(self):
        ctx = RequestContext(method="GET", path="/items/", route_name="items", request_id="req-1")
        d = ctx.to_dict()
        assert d["method"] == "GET"
        assert d["path"] == "/items/"
        assert d["route_name"] == "items"
        assert d["request_id"] == "req-1"
        assert "query_string" not in d

    def test_log_dict_omits_query_string(self):
        ctx = RequestContext(method="GET", path="/", route_name="home", query_string="secret=1")
        d = ctx.log_dict()
        assert "query_string" not in d


class TestHtmlResponse:
    def test_defaults(self):
        resp = HtmlResponse()
        assert resp.content == ""
        assert resp.status == 200
        assert resp.content_type == "text/html; charset=utf-8"

    def test_custom_content(self):
        resp = HtmlResponse(content="<html>test</html>")
        assert resp.content == "<html>test</html>"

    def test_non_string_content_raises(self):
        with pytest.raises(ResponseContractError, match="must be a string"):
            HtmlResponse(content=123)

    def test_status_validation(self):
        with pytest.raises(ResponseContractError):
            HtmlResponse(status=99)
        with pytest.raises(ResponseContractError):
            HtmlResponse(status=600)

    def test_header_dict_property(self):
        resp = HtmlResponse(headers=(("X-Test", "a"), ("X-Test", "b")))
        d = resp.header_dict
        assert d["x-test"] == "a, b"


class TestFragmentResponse:
    def test_defaults(self):
        resp = FragmentResponse()
        assert resp.content == ""
        assert resp.target is None

    def test_with_target(self):
        resp = FragmentResponse(content="<div>test</div>", target="#content")
        assert resp.target == "#content"

    def test_empty_target_raises(self):
        with pytest.raises(ResponseContractError, match="non-empty string"):
            FragmentResponse(target="")

    def test_non_string_content_raises(self):
        with pytest.raises(ResponseContractError):
            FragmentResponse(content=123)


class TestJsonResponseContract:
    def test_defaults(self):
        resp = JsonResponseContract()
        assert resp.payload is None

    def test_with_payload(self):
        resp = JsonResponseContract(payload={"key": "value", "count": 42})
        assert resp.payload == {"key": "value", "count": 42}

    def test_status_validation(self):
        with pytest.raises(ResponseContractError):
            JsonResponseContract(status=99)


class TestRedirectResponse:
    def test_valid_redirect(self):
        resp = RedirectResponse(location="/login/")
        assert resp.location == "/login/"
        assert resp.status == 302

    def test_custom_status(self):
        resp = RedirectResponse(location="/login/", status=307)
        assert resp.status == 307

    def test_empty_location_raises(self):
        with pytest.raises(ResponseContractError, match="non-empty"):
            RedirectResponse(location="")

    def test_control_chars_in_location_raises(self):
        with pytest.raises(ResponseContractError):
            RedirectResponse(location="/bad\x00path")

    def test_non_3xx_status_raises(self):
        with pytest.raises(ResponseContractError, match="3xx range"):
            RedirectResponse(location="/login/", status=200)
        with pytest.raises(ResponseContractError, match="3xx range"):
            RedirectResponse(location="/login/", status=400)


class TestValidationErrorResponse:
    def test_defaults(self):
        resp = ValidationErrorResponse()
        assert resp.errors == ()
        assert resp.message == "Invalid input"
        assert resp.status == 400

    def test_from_mapping(self):
        resp = ValidationErrorResponse(errors={"field1": "error1", "field2": "error2"})
        assert resp.errors == (("field1", "error1"), ("field2", "error2"))

    def test_from_iterable(self):
        resp = ValidationErrorResponse(errors=[("field1", "error1"), ("field2", "error2")])
        assert resp.errors == (("field1", "error1"), ("field2", "error2"))

    def test_invalid_format_raises(self):
        with pytest.raises(ResponseContractError, match="must contain"):
            ValidationErrorResponse(errors=[("only_one",)])


class TestPermissionErrorResponse:
    def test_defaults(self):
        resp = PermissionErrorResponse()
        assert resp.message == "Forbidden"
        assert resp.status == 403


class TestFileResponseContract:
    def test_valid(self):
        resp = FileResponseContract(filename="report.pdf", content=b"data")
        assert resp.filename == "report.pdf"
        assert resp.content == b"data"
        assert resp.content_type == "application/octet-stream"

    def test_empty_filename_raises(self):
        with pytest.raises(ResponseContractError, match="non-empty string"):
            FileResponseContract(filename="")

    def test_path_separator_in_filename_raises(self):
        with pytest.raises(ResponseContractError, match="path separators"):
            FileResponseContract(filename="path/to/file.pdf")
        with pytest.raises(ResponseContractError, match="path separators"):
            FileResponseContract(filename="path\\to\\file.pdf")
        with pytest.raises(ResponseContractError, match="path separators"):
            FileResponseContract(filename="../escape.pdf")

    def test_iter_chunks_bytes(self):
        resp = FileResponseContract(filename="test.txt", content=b"hello world")
        chunks = list(resp.iter_chunks(chunk_size=5))
        assert chunks == [b"hello", b" worl", b"d"]

    def test_iter_chunks_string(self):
        resp = FileResponseContract(filename="test.txt", content="hello")
        chunks = list(resp.iter_chunks(chunk_size=3))
        assert chunks == [b"hel", b"lo"]

    def test_iter_chunks_iterable(self):
        def gen():
            yield "a"
            yield "b"
        resp = FileResponseContract(filename="test.txt", content=gen())
        chunks = list(resp.iter_chunks())
        assert chunks == [b"a", b"b"]

    def test_close_calls_content_close(self):
        class Closeable:
            def __init__(self):
                self.closed = False
            def close(self):
                self.closed = True
        content = Closeable()
        resp = FileResponseContract(filename="test.txt", content=content)
        resp.close()
        assert content.closed is True

    def test_invalid_chunk_size_raises(self):
        resp = FileResponseContract(filename="test.txt", content=b"data")
        with pytest.raises(ResponseContractError, match="positive"):
            list(resp.iter_chunks(chunk_size=0))


class TestStreamResponse:
    def test_defaults(self):
        resp = StreamResponse()
        assert resp.stream is None
        assert resp.content_type == "application/octet-stream"

    def test_iter_stream(self):
        resp = StreamResponse(stream=iter(["a", "b", "c"]))
        chunks = list(resp)
        assert chunks == [b"a", b"b", b"c"]

    def test_close_calls_stream_close(self):
        class CloseableIter:
            def __init__(self):
                self.closed = False
            def __iter__(self):
                yield "x"
            def close(self):
                self.closed = True
        stream = CloseableIter()
        resp = StreamResponse(stream=stream)
        list(resp)  # consume
        resp.close()
        assert stream.closed is True

    def test_on_close_called(self):
        called = []
        resp = StreamResponse(stream=iter(["x"]), on_close=lambda: called.append(True))
        list(resp)
        resp.close()
        assert called == [True]

    def test_non_iterable_stream_raises(self):
        with pytest.raises(ResponseContractError, match="must be iterable"):
            StreamResponse(stream="not iterable")


class TestSseResponse:
    def test_defaults(self):
        resp = SseResponse()
        assert resp.events is None
        assert resp.content_type == "text/event-stream"

    def test_iter_events(self):
        resp = SseResponse(events=iter(["event1", "event2"]))
        events = list(resp)
        assert events == ["event1", "event2"]

    def test_close_calls_events_close(self):
        class CloseableEvents:
            def __init__(self):
                self.closed = False
            def __iter__(self):
                yield "x"
            def close(self):
                self.closed = True
        events = CloseableEvents()
        resp = SseResponse(events=events)
        list(resp)
        resp.close()
        assert events.closed is True

    def test_on_close_called(self):
        called = []
        resp = SseResponse(events=iter(["x"]), on_close=lambda: called.append(True))
        list(resp)
        resp.close()
        assert called == [True]

    def test_non_iterable_events_raises(self):
        with pytest.raises(ResponseContractError, match="must be iterable"):
            SseResponse(events="not iterable")

    def test_event_name_control_chars_rejected(self):
        with pytest.raises(ResponseContractError):
            SseResponse(event_name="bad\x00name")


class TestResponseVariant:
    def test_all_types_are_variants(self):
        variants: list[ResponseVariant] = [
            HtmlResponse(),
            FragmentResponse(),
            JsonResponseContract(),
            RedirectResponse(location="/"),
            ValidationErrorResponse(),
            PermissionErrorResponse(),
            FileResponseContract(filename="x.txt"),
            StreamResponse(),
            SseResponse(),
        ]
        for v in variants:
            assert isinstance(v, (HtmlResponse, FragmentResponse, JsonResponseContract, 
                                 RedirectResponse, ValidationErrorResponse, PermissionErrorResponse,
                                 FileResponseContract, StreamResponse, SseResponse))


class TestHopByHopHeaders:
    def test_contains_expected(self):
        assert "connection" in HOP_BY_HOP_HEADERS
        assert "keep-alive" in HOP_BY_HOP_HEADERS
        assert "transfer-encoding" in HOP_BY_HOP_HEADERS
        assert "upgrade" in HOP_BY_HOP_HEADERS