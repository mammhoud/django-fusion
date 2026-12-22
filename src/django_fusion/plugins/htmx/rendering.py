"""HTMX fragment-vs-full rendering strategy decision."""

from __future__ import annotations

from typing import Literal

from django.http import HttpRequest

from .core import HtmxDetails, is_htmx_request

RenderStrategy = Literal["full", "fragment", "oob", "boosted", "history"]


def render_strategy(request: HttpRequest | None) -> RenderStrategy:
    """Decide how a request should be rendered.

    Rules (first match wins):

    * No ``HX-Request`` → ``"full"``.
    * ``HX-History-Restore-Request: true`` → ``"full"``.
    * ``HX-Boosted: true`` → ``"full"``.
    * OOB swap markers/header → ``"oob"``.
    * ``HX-Target`` present → ``"fragment"``.
    * Otherwise HTMX request → ``"fragment"``.
    """
    if request is None or not is_htmx_request(request):
        return "full"
    details = HtmxDetails(request)
    if details.history_restore:
        return "full"
    if details.boosted:
        return "full"
    if details.is_oob:
        return "oob"
    if details.target is not None:
        return "fragment"
    return "fragment"


__all__ = ["RenderStrategy", "render_strategy"]
