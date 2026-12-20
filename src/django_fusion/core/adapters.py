"""Django request/response boundary adapters.

These adapters convert between Django's HttpRequest/HttpResponse objects and
django-fusion's transport-neutral contracts. They own conversion only — not
auth policy, ORM, routing, or middleware behavior.
"""

from __future__ import annotations

from typing import Iterator

from django.http import (
    HttpRequest,
    HttpResponse,
    JsonResponse as DjangoJsonResponse,
    StreamingHttpResponse,
)

from django_fusion.routes.contracts import ContractError
from django_fusion.routes.io_contracts import (
    FileResponseContract,
    FragmentResponse,
    HtmlResponse,
    JsonResponseContract,
    PermissionErrorResponse,
    RedirectResponse,
    RequestContext,
    RequestLimits,
    ResponseVariant,
    SseResponse,
    StreamResponse,
    ValidationErrorResponse,
    sanitize_headers,
)


class DjangoRequestAdapter:
    """Convert a Django HttpRequest into a transport-neutral RequestContext."""

    def __init__(self, limits: RequestLimits | None = None) -> None:
        self.limits = limits or RequestLimits()

    def to_context(
        self,
        request: HttpRequest,
        *,
        route_name: str = "",
        response_mode: str = "html",
        request_id: str | None = None,
    ) -> RequestContext:
        """Build a RequestContext from a Django request.

        Only safe, non-secret fields are extracted. Headers/cookies/body/auth
        are not copied into the context.
        """
        method = (getattr(request, "method", "GET") or "GET").upper()
        path = getattr(request, "path", "/") or "/"
        if not path.startswith("/"):
            path = "/" + path
        # Derive route name from resolver match when not provided
        if not route_name:
            match = getattr(request, "resolver_match", None)
            if match is not None:
                route_name = getattr(match, "url_name", None) or getattr(match, "view_name", None) or ""
        if not route_name:
            route_name = "unknown"

        # Request ID from common headers/attrs (no secrets)
        if request_id is None:
            request_id = (
                getattr(request, "request_id", None)
                or request.META.get("HTTP_X_REQUEST_ID")
                or request.META.get("HTTP_X_CORRELATION_ID")
            )
        if isinstance(request_id, str):
            request_id = request_id.strip() or None
        else:
            request_id = None

        query_string = getattr(request, "META", {}).get("QUERY_STRING", "") or ""
        # Don't include query string value in context by default? The contract stores it
        # but to_dict/log_dict omit secrets; keep it but callers should not log raw.
        # Truncate to limit.
        max_qs = 4096
        if len(query_string) > max_qs:
            query_string = query_string[:max_qs]

        metadata: list[tuple[str, str]] = []
        content_type = getattr(request, "content_type", None)
        if content_type:
            metadata.append(("content_type", str(content_type)[:256]))
        if getattr(request, "is_secure", lambda: False)():
            metadata.append(("secure", "true"))

        return RequestContext(
            method=method,
            path=path,
            route_name=route_name,
            response_mode=response_mode,
            request_id=request_id,
            query_string=query_string,
            metadata=tuple(metadata),
        )

    def read_body(self, request: HttpRequest) -> bytes:
        """Read request body with size limit. Raises ValueError on overflow."""
        # Prefer content_length check when available
        content_length = getattr(request, "META", {}).get("CONTENT_LENGTH")
        if content_length:
            try:
                length = int(content_length)
            except (TypeError, ValueError):
                length = None
            if length is not None and length > self.limits.max_body_bytes:
                raise ValueError(
                    f"request body exceeds limit ({length} > {self.limits.max_body_bytes})"
                )
        body = request.body
        if len(body) > self.limits.max_body_bytes:
            raise ValueError(
                f"request body exceeds limit ({len(body)} > {self.limits.max_body_bytes})"
            )
        return body


class DjangoResponseAdapter:
    """Convert typed response contracts into Django HttpResponse objects."""

    def render(self, contract: ResponseVariant, context: RequestContext | None = None) -> HttpResponse:
        """Render a response contract to a Django response."""
        if isinstance(contract, HtmlResponse):
            return self._render_html(contract)
        if isinstance(contract, FragmentResponse):
            return self._render_fragment(contract)
        if isinstance(contract, JsonResponseContract):
            return self._render_json(contract)
        if isinstance(contract, RedirectResponse):
            return self._render_redirect(contract)
        if isinstance(contract, ValidationErrorResponse):
            return self._render_validation_error(contract)
        if isinstance(contract, PermissionErrorResponse):
            return self._render_permission_error(contract)
        if isinstance(contract, FileResponseContract):
            return self._render_file(contract)
        if isinstance(contract, StreamResponse):
            return self._render_stream(contract)
        if isinstance(contract, SseResponse):
            return self._render_sse(contract)
        raise TypeError(f"unsupported response contract type: {type(contract).__name__}")

    def _apply_headers(self, response: HttpResponse, headers: tuple[tuple[str, str], ...]) -> None:
        # headers are already sanitized by the contract; apply defensively
        for name, value in sanitize_headers(headers):
            # Django uses Content-Type/Content-Length specially; set_header is fine
            if name.lower() == "content-type":
                response["Content-Type"] = value
            else:
                response[name] = value

    def _render_html(self, contract: HtmlResponse) -> HttpResponse:
        response = HttpResponse(
            contract.content,
            status=contract.status,
            content_type=contract.content_type,
        )
        self._apply_headers(response, contract.headers)
        return response

    def _render_fragment(self, contract: FragmentResponse) -> HttpResponse:
        response = HttpResponse(
            contract.content,
            status=contract.status,
            content_type=contract.content_type,
        )
        if contract.target:
            response["X-Fragment-Target"] = contract.target
        self._apply_headers(response, contract.headers)
        return response

    def _render_json(self, contract: JsonResponseContract) -> HttpResponse:
        response = DjangoJsonResponse(
            contract.payload,
            status=contract.status,
            safe=False,
            json_dumps_params={"ensure_ascii": False},
        )
        self._apply_headers(response, contract.headers)
        return response

    def _render_redirect(self, contract: RedirectResponse) -> HttpResponse:
        response = HttpResponse(status=contract.status)
        response["Location"] = contract.location
        self._apply_headers(response, contract.headers)
        return response

    def _render_validation_error(self, contract: ValidationErrorResponse) -> HttpResponse:
        payload = {
            "error": "validation_error",
            "message": contract.message,
            "errors": {k: v for k, v in contract.errors},
        }
        response = DjangoJsonResponse(payload, status=contract.status, json_dumps_params={"ensure_ascii": False})
        self._apply_headers(response, contract.headers)
        return response

    def _render_permission_error(self, contract: PermissionErrorResponse) -> HttpResponse:
        payload = {"error": "permission_denied", "message": contract.message}
        response = DjangoJsonResponse(payload, status=contract.status, json_dumps_params={"ensure_ascii": False})
        self._apply_headers(response, contract.headers)
        return response

    def _render_file(self, contract: FileResponseContract) -> HttpResponse:
        # Use StreamingHttpResponse to avoid eager reads; contract.iter_chunks() is lazy.
        chunks = contract.iter_chunks()

        def _closing_iterator() -> Iterator[bytes]:
            try:
                for chunk in chunks:
                    yield chunk
            finally:
                contract.close()

        response = StreamingHttpResponse(_closing_iterator(), content_type=contract.content_type, status=contract.status)
        response["Content-Disposition"] = f'attachment; filename="{contract.filename}"'
        self._apply_headers(response, contract.headers)
        return response

    def _render_stream(self, contract: StreamResponse) -> HttpResponse:
        def _closing_iterator() -> Iterator[bytes]:
            try:
                for chunk in contract:
                    yield chunk
            finally:
                contract.close()

        response = StreamingHttpResponse(_closing_iterator(), content_type=contract.content_type, status=contract.status)
        self._apply_headers(response, contract.headers)
        return response

    def _render_sse(self, contract: SseResponse) -> HttpResponse:
        def _event_iterator() -> Iterator[bytes]:
            try:
                for event in contract:
                    text = event if isinstance(event, str) else str(event)
                    # Normalize to SSE frame; caller may pass preformatted frames.
                    if text.startswith("data:") or text.startswith(":"):
                        payload = text
                    else:
                        lines = text.splitlines() or [""]
                        parts = []
                        if contract.event_name:
                            parts.append(f"event: {contract.event_name}")
                        for line in lines:
                            parts.append(f"data: {line}")
                        parts.append("")
                        payload = "\n".join(parts)
                    if not payload.endswith("\n\n"):
                        payload = payload.rstrip("\n") + "\n\n"
                    yield payload.encode("utf-8")
            finally:
                contract.close()

        response = StreamingHttpResponse(_event_iterator(), content_type=contract.content_type, status=contract.status)
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        self._apply_headers(response, contract.headers)
        return response


def error_to_contract(exc: Exception) -> ResponseVariant:
    """Map common exceptions to safe response contracts."""
    from django.core.exceptions import PermissionDenied, ValidationError

    if isinstance(exc, PermissionDenied):
        return PermissionErrorResponse(message=str(exc) or "Forbidden", status=403)
    if isinstance(exc, ValidationError):
        if hasattr(exc, "message_dict"):
            errors = tuple((k, "; ".join(v)) for k, v in exc.message_dict.items())
        elif hasattr(exc, "messages"):
            errors = tuple(("__all__", m) for m in exc.messages)
        else:
            errors = (("__all__", str(exc)),)
        return ValidationErrorResponse(errors=errors, message="Invalid input", status=400)
    if isinstance(exc, (ContractError, ValueError)):
        return ValidationErrorResponse(errors=(("__all__", str(exc)),), message="Invalid input", status=400)
    # Unknown errors should not leak details
    return JsonResponseContract(payload={"error": "internal_error"}, status=500)


__all__ = [
    "DjangoRequestAdapter",
    "DjangoResponseAdapter",
    "error_to_contract",
]