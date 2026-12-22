"""Tests for the HTMX response helper set and SSE extensions (REC-03 §4)."""

from __future__ import annotations

import json

import pytest
from django.http import HttpResponse

from django_fusion.plugins.htmx import (
    SSEMixin,
    ServerSentEvent,
    location,
    no_content,
    oob,
    push_url,
    redirect,
    refresh,
    replace_url,
    reselect,
    reswap,
    retarget,
    set_header,
    set_status,
    stop_polling,
    trigger_client_event,
    vary_on_htmx,
)


def _response() -> HttpResponse:
    return HttpResponse("ok")


class TestResponseHelpers:
    def test_url_and_redirect_helpers(self):
        r = push_url(_response(), "/a/")
        assert r["HX-Push-Url"] == "/a/"
        assert push_url(_response(), False)["HX-Push-Url"] == "false"
        assert replace_url(_response(), "/b/")["HX-Replace-Url"] == "/b/"
        assert redirect(_response(), "/c/")["HX-Redirect"] == "/c/"
        assert refresh(_response())["HX-Refresh"] == "true"

    def test_location_json(self):
        r = location(_response(), "/next/", target="#main", swap="outerHTML", values={"q": "a"})
        payload = json.loads(r["HX-Location"])
        assert payload["path"] == "/next/"
        assert payload["target"] == "#main"
        assert payload["swap"] == "outerHTML"
        assert payload["values"] == {"q": "a"}

    def test_reswap_retarget_reselect_validation(self):
        assert reswap(_response(), "innerHTML show:top")["HX-Reswap"] == "innerHTML show:top"
        with pytest.raises(ValueError):
            reswap(_response(), "bogus")
        assert retarget(_response(), "#main")["HX-Retarget"] == "#main"
        with pytest.raises(ValueError):
            retarget(_response(), "<script>")
        assert reselect(_response(), "#part")["HX-Reselect"] == "#part"

    def test_trigger_client_event_merges(self):
        r = _response()
        trigger_client_event(r, "notify", {"message": "one"})
        trigger_client_event(r, "notify", {"level": "error"})
        trigger_client_event(r, "other", after="settle")
        assert json.loads(r["HX-Trigger"]) == {"notify": {"message": "one", "level": "error"}}
        assert json.loads(r["HX-Trigger-After-Settle"]) == {"other": {}}
        with pytest.raises(ValueError):
            trigger_client_event(r, "bad event")

    def test_status_helpers(self):
        assert stop_polling(_response()).status_code == 286
        assert no_content(_response()).status_code == 204
        assert set_status(_response(), 201).status_code == 201
        with pytest.raises(ValueError):
            set_status(_response(), 999)

    def test_headers_and_vary(self):
        r = vary_on_htmx(_response())
        assert "HX-Request" in r.headers["Vary"]
        r2 = set_header(_response(), "HX-Trigger", "{}")
        assert r2["HX-Trigger"] == "{}"
        with pytest.raises(ValueError):
            set_header(_response(), "X-Custom", "1")

    def test_oob_marker(self):
        rendered = str(oob("<div id='x'>hi</div>"))
        assert 'hx-swap-oob="true"' in rendered
        rendered2 = str(oob("<li>row</li>", swap="outerHTML", selector="#list"))
        assert 'hx-swap-oob="outerHTML:#list"' in rendered2


class TestSSEExtensions:
    def test_close_and_reconnect(self):
        mixin = SSEMixin()
        close_event = mixin.close()
        assert close_event.event == "close"
        reconnect = mixin.reconnect(2500)
        assert b"retry: 2500" in reconnect.encode()
        with pytest.raises(ValueError):
            mixin.reconnect(0)

    def test_send_fragment_swap_and_oob(self):
        mixin = SSEMixin()
        response = mixin.send_fragment("#x", html="<div>hi</div>", swap="outerHTML", oob=True)
        chunks = list(response.streaming_content)
        text = b"".join(chunks).decode()
        assert "event: fragment" in text
        assert "hx-swap-oob" in text
        assert '"swap": "outerHTML"' in text

    def test_sse_stream_generator(self):
        mixin = SSEMixin()
        events = [ServerSentEvent(event="a", data={"x": 1}), ServerSentEvent(event="b", data={"y": 2})]
        response = mixin.sse_stream(events)
        text = b"".join(response.streaming_content).decode()
        assert "event: a" in text and "event: b" in text
