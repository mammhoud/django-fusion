"""HTMX request builders for the facade (fusion.htmx)."""

from __future__ import annotations

from django_fusion.dx.buildable import Builder, validate_selector, validate_swap, validate_trigger, validate_url


class HtmxBuilder(Builder):
    """Chainable builder for one HTMX request."""

    def get(self, url: str) -> "HtmxBuilder":
        return self.option("hx-get", validate_url(url))

    def post(self, url: str) -> "HtmxBuilder":
        return self.option("hx-post", validate_url(url))

    def put(self, url: str) -> "HtmxBuilder":
        return self.option("hx-put", validate_url(url))

    def delete(self, url: str) -> "HtmxBuilder":
        return self.option("hx-delete", validate_url(url))

    def target(self, selector: str) -> "HtmxBuilder":
        return self.option("hx-target", validate_selector(selector))

    def swap(self, spec: str) -> "HtmxBuilder":
        return self.option("hx-swap", validate_swap(spec))

    def trigger(self, expr: str) -> "HtmxBuilder":
        return self.option("hx-trigger", validate_trigger(expr))

    def indicator(self, selector: str) -> "HtmxBuilder":
        return self.option("hx-indicator", validate_selector(selector))

    def include(self, selector: str) -> "HtmxBuilder":
        return self.option("hx-include", validate_selector(selector))

    def confirm(self, message: str) -> "HtmxBuilder":
        return self.option("hx-confirm", message)

    def prompt(self, message: str) -> "HtmxBuilder":
        return self.option("hx-prompt", message)

    def disabled_on_request(self) -> "HtmxBuilder":
        return self.option("hx-disabled-elt", "true")

    def csrf(self, token: str = "token") -> "HtmxBuilder":
        return self.option("hx-headers", {token: "x"})

    def push_url(self, url) -> "HtmxBuilder":
        return self.option("hx-push-url", url)


class HtmxRequest(Builder):
    """A ready HTMX request builder."""

    def url(self, url: str) -> "HtmxRequest":
        return self.option("hx-get", validate_url(url))
