"""Requests-inspired HTTP client facade with an optional HTTPX backend.

Deliberately limited API: explicit lifecycle, pooling, timeouts, TLS
verification, redirect policy, bounded responses, structured errors, and
streaming iterator cleanup. This is NOT full Requests compatibility.

Unsafe methods (POST/PUT/PATCH/DELETE) are never retried automatically.
HTTPX is optional; when absent, backend selection raises a clear error and
callers may inject their own backend implementing :class:`HttpBackend`.

Provides both sync and async APIs. Async methods delegate to
``httpx.AsyncClient`` when the HTTPX backend is used, or to an async-capable
custom backend implementing ``AsyncHttpBackend``.

SSRF Protection:
- Blocks RFC 1918 private ranges (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16)
- Blocks metadata endpoints (169.254.169.254, [fd00::]/8)
- Blocks localhost (127.0.0.0/8, ::1)
- Enforces redirect policy to prevent SSRF via redirects
"""

from __future__ import annotations

import ipaddress
import socket
import time
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Iterator, Mapping, Protocol
from urllib.parse import urlparse

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
DEFAULT_MAX_RESPONSE_BYTES = 10 * 1024 * 1024

# SSRF Protection: Private/Reserved IP ranges to block
_PRIVATE_IPV4_NETWORKS = [
    ipaddress.ip_network("10.0.0.0/8"),        # RFC 1918
    ipaddress.ip_network("172.16.0.0/12"),     # RFC 1918
    ipaddress.ip_network("192.168.0.0/16"),    # RFC 1918
    ipaddress.ip_network("127.0.0.0/8"),       # Loopback
    ipaddress.ip_network("169.254.0.0/16"),    # Link-local
    ipaddress.ip_network("0.0.0.0/8"),         # "This" network
    ipaddress.ip_network("100.64.0.0/10"),     # Carrier-grade NAT (RFC 6598)
    ipaddress.ip_network("192.0.0.0/24"),      # IETF protocol assignments
    ipaddress.ip_network("198.18.0.0/15"),     # Benchmarking
    ipaddress.ip_network("224.0.0.0/4"),       # Multicast
    ipaddress.ip_network("240.0.0.0/4"),       # Reserved
]

_PRIVATE_IPV6_NETWORKS = [
    ipaddress.ip_network("::/128"),          # Unspecified
    ipaddress.ip_network("::1/128"),         # Loopback
    ipaddress.ip_network("fe80::/10"),       # Link-local
    ipaddress.ip_network("fc00::/7"),        # Unique local (ULA)
    ipaddress.ip_network("fd00::/8"),        # ULA (metadata)
]

_METADATA_HOSTNAMES = {
    "169.254.169.254",           # AWS/GCP/Azure metadata
    "metadata.google.internal",  # GCP metadata
    "metadata",                  # Generic metadata
    "instance-data",             # Azure metadata
}

_METADATA_IPS = {
    ipaddress.ip_address("169.254.169.254"),  # AWS/GCP/Azure IMDS (IPv4)
    ipaddress.ip_address("fd00:ec2::254"),    # AWS IMDS (IPv6)
}


def _is_private_ip(host: str) -> bool:
    """Check if a hostname resolves to a private/internal IP address.

    This performs DNS resolution and checks against known private ranges.
    """
    try:
        # Try to parse as IP directly first
        ip = ipaddress.ip_address(host)
        return _is_ip_private(ip)
    except ValueError:
        # It's a hostname, resolve it
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                ip_str = info[4][0]
                try:
                    ip = ipaddress.ip_address(ip_str)
                    if _is_ip_private(ip):
                        return True
                except ValueError:
                    continue
        except (socket.gaierror, OSError):
            # DNS resolution failed - could be internal DNS, treat as suspicious
            # but allow it to fail at connection time rather than block here
            pass
    return False


def _is_metadata_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True for cloud instance-metadata IP addresses."""
    return ip in _METADATA_IPS


def _is_ip_private(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Check if an IP address is in a private/reserved range."""
    if isinstance(ip, ipaddress.IPv4Address):
        return any(ip in net for net in _PRIVATE_IPV4_NETWORKS)
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        return _is_ip_private(mapped)
    return any(ip in net for net in _PRIVATE_IPV6_NETWORKS)


def _normalize_hostname(hostname: str) -> str:
    return hostname.strip().strip("[]").lower().rstrip(".")


def _host_in_allowlist(hostname: str, allowed_hosts: tuple[str, ...]) -> bool:
    host = _normalize_hostname(hostname)
    for entry in allowed_hosts:
        pattern = _normalize_hostname(entry)
        if not pattern:
            continue
        if pattern.startswith("*."):
            suffix = pattern[2:]
            if suffix and host.endswith("." + suffix):
                return True
        elif host == pattern:
            return True
    return False


def _check_ssrf_config(
    url: str,
    config: "HTTPClientConfig",
    *,
    allow_private: bool = False,
) -> None:
    """Validate a URL against the SSRF policy in *config*.

    Preserves the legacy ``allow_private=True`` full bypass used by
    ``_check_ssrf`` while supporting independent private-IP and metadata
    endpoint controls plus an explicit host allow-list.
    """
    if allow_private:
        return

    parsed = urlparse(url)
    hostname = parsed.hostname or ""
    if not hostname:
        return
    if _host_in_allowlist(hostname, config.allowed_hosts):
        return

    normalized = _normalize_hostname(hostname)

    if config.block_metadata_endpoints and normalized in _METADATA_HOSTNAMES:
        raise HttpClientConnectionError(
            f"SSRF protection: access to metadata endpoint '{normalized}' is blocked"
        )

    try:
        ip = ipaddress.ip_address(normalized)
    except ValueError:
        ip = None

    if ip is not None:
        if config.block_metadata_endpoints and _is_metadata_ip(ip):
            raise HttpClientConnectionError(
                f"SSRF protection: access to metadata endpoint '{normalized}' is blocked"
            )
        if (
            config.block_private_ips
            and not _is_metadata_ip(ip)
            and _is_ip_private(ip)
        ):
            raise HttpClientConnectionError(
                f"SSRF protection: access to private IP '{ip}' is blocked"
            )
        return

    if not (config.block_private_ips or config.block_metadata_endpoints):
        return

    try:
        infos = socket.getaddrinfo(normalized, None)
    except (socket.gaierror, OSError):
        # Let the connection surface DNS failures; do not weaken literal-IP
        # checks above.
        return

    for info in infos:
        ip_str = str(info[4][0]).split("%", 1)[0]
        try:
            resolved = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if config.block_metadata_endpoints and _is_metadata_ip(resolved):
            raise HttpClientConnectionError(
                f"SSRF protection: hostname '{normalized}' resolves to metadata endpoint, blocked"
            )
        if (
            config.block_private_ips
            and not _is_metadata_ip(resolved)
            and _is_ip_private(resolved)
        ):
            raise HttpClientConnectionError(
                f"SSRF protection: hostname '{normalized}' resolves to private IP, blocked"
            )


def _check_ssrf(url: str, allow_private: bool = False) -> None:
    """Validate URL against SSRF protection rules.

    Raises HttpClientConnectionError if the URL targets a private/internal address.
    """
    _check_ssrf_config(url, HTTPClientConfig(), allow_private=allow_private)


class HttpClientError(Exception):
    """Base error for the HTTP client facade."""


class HttpClientBackendUnavailableError(HttpClientError):
    """Raised when no backend is available (e.g. HTTPX extra missing)."""


class HttpClientTimeoutError(HttpClientError):
    """Raised when a request times out."""


class HttpClientConnectionError(HttpClientError):
    """Raised when the connection fails (including SSRF blocks)."""


class HttpResponseTooLargeError(HttpClientError):
    """Raised when a response exceeds the configured byte limit."""


class HttpResponseError(HttpClientError):
    """Raised by ``raise_for_status`` for 4xx/5xx responses."""

    def __init__(self, message: str, *, status_code: int, response: "Response | None" = None):
        super().__init__(message)
        self.status_code = status_code
        self.response = response


@dataclass(frozen=True)
class HTTPClientConfig:
    """Transport and SSRF/TLS policy for outbound HTTP clients.

    Defaults are secure: private/reserved IP ranges and cloud metadata
    endpoints are blocked, TLS certificate and hostname verification are on,
    and no host is implicitly allow-listed. Use ``allowed_hosts`` for narrow
    internal-service exceptions instead of disabling private-IP blocking.

    ``verify=False`` remains available for compatibility, but combining it
    with ``tls_ca_bundle`` is rejected because a custom trust root would be
    silently ignored.
    """

    timeout: float = 5.0
    verify: bool = True
    follow_redirects: bool = False
    max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES
    block_private_ips: bool = True
    block_metadata_endpoints: bool = True
    allowed_hosts: tuple[str, ...] = ()
    tls_verify_hostname: bool = True
    tls_ca_bundle: str | None = None

    def __post_init__(self) -> None:
        if self.timeout <= 0:
            raise HttpClientError("timeout must be positive")
        if self.max_response_bytes <= 0:
            raise HttpClientError("max_response_bytes must be positive")
        allowed = self.allowed_hosts or ()
        if isinstance(allowed, str):
            allowed = (allowed,)
        normalized: list[str] = []
        for entry in allowed:
            if not isinstance(entry, str) or not entry.strip():
                raise HttpClientError("allowed_hosts entries must be non-empty strings")
            host = entry.strip()
            if "://" in host or "/" in host or any(ch.isspace() for ch in host):
                raise HttpClientError(f"invalid allowed_hosts entry: {entry!r}")
            if "*" in host:
                if not host.startswith("*.") or host.count("*") != 1 or len(host) <= 2:
                    raise HttpClientError(
                        f"invalid allowed_hosts wildcard pattern: {entry!r} "
                        "(only a leading '*.domain' wildcard is supported)"
                    )
            normalized.append(host.rstrip(".").lower())
        object.__setattr__(self, "allowed_hosts", tuple(normalized))
        if self.tls_ca_bundle is not None:
            if not isinstance(self.tls_ca_bundle, str) or not self.tls_ca_bundle.strip():
                raise HttpClientError("tls_ca_bundle must be a non-empty path")
            if not self.verify:
                raise HttpClientError("tls_ca_bundle requires verify=True")


@dataclass(frozen=True)
class Response:
    status_code: int
    content: bytes = b""
    headers: tuple[tuple[str, str], ...] = ()
    url: str = ""
    elapsed_seconds: float = 0.0

    def json(self) -> Any:
        import json

        return json.loads(self.content.decode("utf-8"))

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 400

    def raise_for_status(self) -> "Response":
        if not self.ok:
            raise HttpResponseError(
                f"HTTP {self.status_code} for {self.url}",
                status_code=self.status_code,
                response=self,
            )
        return self

    def iter_bytes(self, chunk_size: int = 65536) -> Iterator[bytes]:
        for offset in range(0, len(self.content), chunk_size):
            yield self.content[offset : offset + chunk_size]


class HttpBackend(Protocol):
    """Contract implemented by synchronous HTTP transport backends."""

    def request(
        self,
        method: str,
        url: str,
        *,
        timeout: float,
        verify: bool,
        follow_redirects: bool,
        headers: Mapping[str, str] | None,
        data: Any,
        json: Any,
    ) -> Response: ...

    def close(self) -> None: ...


class AsyncHttpBackend(Protocol):
    """Contract implemented by asynchronous HTTP transport backends."""

    async def arequest(
        self,
        method: str,
        url: str,
        *,
        timeout: float,
        verify: bool,
        follow_redirects: bool,
        headers: Mapping[str, str] | None,
        data: Any,
        json: Any,
    ) -> Response: ...

    async def astream(
        self,
        method: str,
        url: str,
        *,
        timeout: float,
        verify: bool,
        follow_redirects: bool,
        headers: Mapping[str, str] | None,
        data: Any,
        json: Any,
        chunk_size: int = 65536,
    ) -> AsyncIterator[bytes]:
        """Yield response body chunks without buffering the full response.

        Backends that cannot stream should leave this default in place; the
        ``Client.astream()`` facade converts the resulting error into an
        ``HttpClientError`` (or propagates ``NotImplementedError``).
        """
        raise NotImplementedError("backend does not support async streaming")
        yield b""  # pragma: no cover - keeps this an async generator

    async def aclose(self) -> None: ...


class HttpxBackend:
    """HTTPX-backed transport (optional dependency)."""

    def __init__(self, config: HTTPClientConfig | None = None) -> None:
        try:
            import httpx
        except ImportError as exc:  # pragma: no cover - optional extra
            raise HttpClientBackendUnavailableError(
                "HTTPX backend requires the optional 'httpx' dependency. "
                "Install it or inject a custom backend implementing HttpBackend."
            ) from exc
        self._httpx = httpx
        self._config = config or HTTPClientConfig()
        self._client: Any = None
        self._async_client: Any = None
        self._build_clients()

    def configure(self, config: HTTPClientConfig) -> None:
        """Replace the TLS/security config, rebuilding underlying clients."""
        old_client = self._client
        self._config = config
        self._build_clients()
        if old_client is not None:
            try:
                old_client.close()
            except Exception:
                pass

    def _ssl_context(self, config: HTTPClientConfig) -> Any:
        import ssl

        if not config.verify:
            return False
        if config.tls_ca_bundle is None and config.tls_verify_hostname:
            return True
        context = ssl.create_default_context(cafile=config.tls_ca_bundle)
        if not config.tls_verify_hostname:
            context.check_hostname = False
        return context

    def _build_clients(self) -> None:
        verify_arg = self._ssl_context(self._config)
        self._client = self._httpx.Client(verify=verify_arg, follow_redirects=False)
        self._async_client = self._httpx.AsyncClient(verify=verify_arg, follow_redirects=False)

    # --- sync methods ---
    def request(
        self,
        method: str,
        url: str,
        *,
        timeout: float,
        verify: bool,
        follow_redirects: bool,
        headers: Mapping[str, str] | None,
        data: Any,
        json: Any,
    ) -> Response:
        start = time.monotonic()
        try:
            # NOTE: httpx controls TLS verification at the client/transport
            # level, not per-request. The effective policy comes from the
            # backend's HTTPClientConfig (configured by Client or explicitly).
            raw = self._client.request(
                method,
                url,
                timeout=timeout,
                follow_redirects=follow_redirects,
                headers=dict(headers or {}),
                data=data,
                json=json,
            )
        except self._httpx.TimeoutException as exc:
            raise HttpClientTimeoutError(str(exc)) from exc
        except self._httpx.HTTPError as exc:
            raise HttpClientConnectionError(str(exc)) from exc
        return Response(
            status_code=raw.status_code,
            content=raw.content,
            headers=tuple(raw.headers.items()),
            url=str(raw.url),
            elapsed_seconds=time.monotonic() - start,
        )

    def close(self) -> None:
        self._client.close()
        # Note: async client closed via aclose()

    # --- async methods ---
    async def arequest(
        self,
        method: str,
        url: str,
        *,
        timeout: float,
        verify: bool,
        follow_redirects: bool,
        headers: Mapping[str, str] | None,
        data: Any,
        json: Any,
    ) -> Response:
        start = time.monotonic()
        try:
            raw = await self._async_client.request(
                method,
                url,
                timeout=timeout,
                follow_redirects=follow_redirects,
                headers=dict(headers or {}),
                data=data,
                json=json,
            )
        except self._httpx.TimeoutException as exc:
            raise HttpClientTimeoutError(str(exc)) from exc
        except self._httpx.HTTPError as exc:
            raise HttpClientConnectionError(str(exc)) from exc
        return Response(
            status_code=raw.status_code,
            content=raw.content,
            headers=tuple(raw.headers.items()),
            url=str(raw.url),
            elapsed_seconds=time.monotonic() - start,
        )

    async def astream(
        self,
        method: str,
        url: str,
        *,
        timeout: float,
        verify: bool,
        follow_redirects: bool,
        headers: Mapping[str, str] | None,
        data: Any,
        json: Any,
        chunk_size: int = 65536,
    ) -> AsyncIterator[bytes]:
        """Stream response chunks with httpx ``AsyncClient.stream()``."""
        try:
            async with self._async_client.stream(
                method,
                url,
                timeout=timeout,
                follow_redirects=follow_redirects,
                headers=dict(headers or {}),
                data=data,
                json=json,
            ) as raw:
                async for chunk in raw.aiter_bytes(chunk_size=max(1, int(chunk_size))):
                    if chunk:
                        yield chunk
        except self._httpx.TimeoutException as exc:
            raise HttpClientTimeoutError(str(exc)) from exc
        except self._httpx.HTTPError as exc:
            raise HttpClientConnectionError(str(exc)) from exc

    async def aclose(self) -> None:
        await self._async_client.aclose()
        self._client.close()


@dataclass
class ClientMetrics:
    """Non-secret, read-only observability snapshot for a :class:`Client`.

    Tracks request/error counts, latency statistics and byte totals. It never
    records URLs with secrets, headers, bodies or credentials.
    """

    requests: int = 0
    errors: int = 0
    timeouts: int = 0
    connection_errors: int = 0
    too_large: int = 0
    bytes_recv: int = 0
    bytes_sent: int = 0
    _latencies_ms: list[float] = field(default_factory=list, repr=False)

    def record(self, *, latency_ms: float, bytes_recv: int = 0, bytes_sent: int = 0) -> None:
        self.requests += 1
        self.bytes_recv += bytes_recv
        self.bytes_sent += bytes_sent
        if len(self._latencies_ms) < 1000:  # bounded sample window
            self._latencies_ms.append(latency_ms)

    def record_error(self, kind: str) -> None:
        self.errors += 1
        if kind == "timeout":
            self.timeouts += 1
        elif kind == "connection":
            self.connection_errors += 1
        elif kind == "too_large":
            self.too_large += 1

    def snapshot(self) -> dict[str, Any]:
        lat = self._latencies_ms
        return {
            "requests": self.requests,
            "errors": self.errors,
            "timeouts": self.timeouts,
            "connection_errors": self.connection_errors,
            "too_large": self.too_large,
            "bytes_recv": self.bytes_recv,
            "bytes_sent": self.bytes_sent,
            "latency_p50_ms": round(_pct(lat, 50), 3),
            "latency_p95_ms": round(_pct(lat, 95), 3),
            "latency_p99_ms": round(_pct(lat, 99), 3),
        }


def _pct(samples: list[float], pct: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    k = (len(ordered) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return ordered[f]
    return ordered[f] + (ordered[c] - ordered[f]) * (k - f)


@dataclass
class Client:
    """Requests-inspired facade with explicit lifecycle and bounded responses.

    Supports both sync and async usage. For async, use the ``async with``
    context manager or ``await client.aclose()``.

    SSRF Protection:
    - By default, blocks RFC 1918 private ranges, localhost, link-local,
      and metadata endpoints (169.254.169.254)
    - Set ``allow_private_ips=True`` to disable (for internal service communication)
    """

    base_url: str = ""
    timeout: float = 5.0
    verify: bool = True
    follow_redirects: bool = False
    max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES
    allow_private_ips: bool = False  # SSRF protection bypass for trusted internal calls
    block_private_ips: bool = True
    block_metadata_endpoints: bool = True
    allowed_hosts: tuple[str, ...] = ()
    tls_verify_hostname: bool = True
    tls_ca_bundle: str | None = None
    config: HTTPClientConfig | None = None
    backend: HttpBackend | AsyncHttpBackend | None = None
    _closed: bool = field(default=False, init=False, repr=False)
    _async_mode: bool = field(default=False, init=False, repr=False)
    metrics: ClientMetrics = field(default_factory=ClientMetrics, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.base_url and not self.base_url.startswith(("http://", "https://")):
            raise HttpClientError("base_url must be an http(s) URL")

        if self.config is not None:
            config = self.config
            self.timeout = config.timeout
            self.verify = config.verify
            self.follow_redirects = config.follow_redirects
            self.max_response_bytes = config.max_response_bytes
            self.block_private_ips = config.block_private_ips
            self.block_metadata_endpoints = config.block_metadata_endpoints
            self.allowed_hosts = tuple(config.allowed_hosts)
            self.tls_verify_hostname = config.tls_verify_hostname
            self.tls_ca_bundle = config.tls_ca_bundle
        else:
            config = HTTPClientConfig(
                timeout=self.timeout,
                verify=self.verify,
                follow_redirects=self.follow_redirects,
                max_response_bytes=self.max_response_bytes,
                block_private_ips=self.block_private_ips,
                block_metadata_endpoints=self.block_metadata_endpoints,
                allowed_hosts=tuple(self.allowed_hosts or ()),
                tls_verify_hostname=self.tls_verify_hostname,
                tls_ca_bundle=self.tls_ca_bundle,
            )

        if self.allow_private_ips:
            # Legacy explicit bypass: equivalent to disabling both SSRF gates.
            config = HTTPClientConfig(
                timeout=config.timeout,
                verify=config.verify,
                follow_redirects=config.follow_redirects,
                max_response_bytes=config.max_response_bytes,
                block_private_ips=False,
                block_metadata_endpoints=False,
                allowed_hosts=config.allowed_hosts,
                tls_verify_hostname=config.tls_verify_hostname,
                tls_ca_bundle=config.tls_ca_bundle,
            )

        if self.timeout <= 0:
            raise HttpClientError("timeout must be positive")
        if self.max_response_bytes <= 0:
            raise HttpClientError("max_response_bytes must be positive")

        self._config = config
        if self.backend is None:
            self.backend = HttpxBackend(config=config)
        elif hasattr(self.backend, "configure") and callable(self.backend.configure):
            self.backend.configure(config)
        # Store for _url method's SSRF check
        self._allow_private_ips = self.allow_private_ips

    # -- sync lifecycle ---------------------------------------------------
    def __enter__(self) -> "Client":
        self._async_mode = False
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.backend is not None:
            self.backend.close()

    # -- async lifecycle --------------------------------------------------
    async def __aenter__(self) -> "Client":
        self._async_mode = True
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.backend is not None:
            if hasattr(self.backend, "aclose"):
                await self.backend.aclose()
            else:
                self.backend.close()

    def _url(self, url: str) -> str:
        if url.startswith(("http://", "https://")):
            full_url = url
        else:
            if not self.base_url:
                raise HttpClientError("relative URL requires base_url")
            full_url = self.base_url.rstrip("/") + "/" + url.lstrip("/")
        # SSRF protection check
        _check_ssrf_config(
            full_url,
            getattr(self, "_config", HTTPClientConfig()),
            allow_private=getattr(self, "_allow_private_ips", False),
        )
        return full_url

    # -- sync requests ----------------------------------------------------
    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        data: Any = None,
        json: Any = None,
        timeout: float | None = None,
        raise_for_status: bool = False,
        _attempt: int = 0,
    ) -> Response:
        if self._closed:
            raise HttpClientError("client is closed")
        method = method.upper()
        full_url = self._url(url)
        assert self.backend is not None
        if not hasattr(self.backend, "request"):
            # Backend only supports async; caller should use arequest()
            raise HttpClientError("backend does not support sync request()")
        start = time.monotonic()
        try:
            response = self.backend.request(
                method,
                full_url,
                timeout=timeout if timeout is not None else self.timeout,
                verify=self.verify,
                follow_redirects=self.follow_redirects,
                headers=headers,
                data=data,
                json=json,
            )
        except HttpClientTimeoutError:
            self.metrics.record_error("timeout")
            raise
        except HttpClientConnectionError:
            self.metrics.record_error("connection")
            raise
        latency_ms = (time.monotonic() - start) * 1000
        if len(response.content) > self.max_response_bytes:
            self.metrics.record_error("too_large")
            raise HttpResponseTooLargeError(
                f"response exceeds limit ({len(response.content)} > {self.max_response_bytes})"
            )
        sent = 0
        if data is not None:
            sent += len(data) if isinstance(data, (bytes, bytearray)) else len(str(data).encode("utf-8"))
        if json is not None:
            import json as _json

            sent += len(_json.dumps(json).encode("utf-8"))
        self.metrics.record(latency_ms=latency_ms, bytes_recv=len(response.content), bytes_sent=sent)
        if raise_for_status:
            response.raise_for_status()
        return response

    def get(self, url: str, **kwargs: Any) -> Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> Response:
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs: Any) -> Response:
        return self.request("PUT", url, **kwargs)

    def patch(self, url: str, **kwargs: Any) -> Response:
        return self.request("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs: Any) -> Response:
        return self.request("DELETE", url, **kwargs)

    # -- async requests ---------------------------------------------------
    async def arequest(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        data: Any = None,
        json: Any = None,
        timeout: float | None = None,
        raise_for_status: bool = False,
    ) -> Response:
        if self._closed:
            raise HttpClientError("client is closed")
        method = method.upper()
        full_url = self._url(url)
        assert self.backend is not None
        if not hasattr(self.backend, "arequest"):
            raise HttpClientError("backend does not support async requests")
        start = time.monotonic()
        try:
            response = await self.backend.arequest(
                method,
                full_url,
                timeout=timeout if timeout is not None else self.timeout,
                verify=self.verify,
                follow_redirects=self.follow_redirects,
                headers=headers,
                data=data,
                json=json,
            )
        except HttpClientTimeoutError:
            self.metrics.record_error("timeout")
            raise
        except HttpClientConnectionError:
            self.metrics.record_error("connection")
            raise
        latency_ms = (time.monotonic() - start) * 1000
        if len(response.content) > self.max_response_bytes:
            self.metrics.record_error("too_large")
            raise HttpResponseTooLargeError(
                f"response exceeds limit ({len(response.content)} > {self.max_response_bytes})"
            )
        sent = 0
        if data is not None:
            sent += len(data) if isinstance(data, (bytes, bytearray)) else len(str(data).encode("utf-8"))
        if json is not None:
            import json as _json

            sent += len(_json.dumps(json).encode("utf-8"))
        self.metrics.record(latency_ms=latency_ms, bytes_recv=len(response.content), bytes_sent=sent)
        if raise_for_status:
            response.raise_for_status()
        return response

    async def aget(self, url: str, **kwargs: Any) -> Response:
        return await self.arequest("GET", url, **kwargs)

    async def apost(self, url: str, **kwargs: Any) -> Response:
        return await self.arequest("POST", url, **kwargs)

    async def aput(self, url: str, **kwargs: Any) -> Response:
        return await self.arequest("PUT", url, **kwargs)

    async def apatch(self, url: str, **kwargs: Any) -> Response:
        return await self.arequest("PATCH", url, **kwargs)

    async def adelete(self, url: str, **kwargs: Any) -> Response:
        return await self.arequest("DELETE", url, **kwargs)

    # -- async streaming --------------------------------------------------
    async def astream(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        data: Any = None,
        json: Any = None,
        timeout: float | None = None,
        chunk_size: int = 65536,
    ) -> AsyncIterator[bytes]:
        """Stream response body chunks from the configured backend.

        No full response is buffered; consumers can stop iterating to apply
        backpressure and cancel the underlying request. ``max_response_bytes``
        applies to buffered ``request()``/``arequest()`` responses only.
        """
        if self._closed:
            raise HttpClientError("client is closed")
        method = method.upper()
        full_url = self._url(url)
        assert self.backend is not None
        if not hasattr(self.backend, "astream"):
            raise HttpClientError("backend does not support async streaming")

        sent = 0
        if data is not None:
            sent += len(data) if isinstance(data, (bytes, bytearray)) else len(str(data).encode("utf-8"))
        if json is not None:
            import json as _json

            sent += len(_json.dumps(json).encode("utf-8"))

        start = time.monotonic()
        received = 0
        kwargs: dict[str, Any] = {
            "timeout": timeout if timeout is not None else self.timeout,
            "verify": self.verify,
            "follow_redirects": self.follow_redirects,
            "headers": headers,
            "data": data,
            "json": json,
        }
        try:
            try:
                stream = self.backend.astream(
                    method, full_url, chunk_size=chunk_size, **kwargs
                )
            except TypeError as exc:
                if "chunk_size" not in str(exc):
                    raise
                stream = self.backend.astream(method, full_url, **kwargs)
            async for chunk in stream:
                received += len(chunk)
                yield chunk
        except HttpClientTimeoutError:
            self.metrics.record_error("timeout")
            raise
        except HttpClientConnectionError:
            self.metrics.record_error("connection")
            raise
        else:
            latency_ms = (time.monotonic() - start) * 1000
            self.metrics.record(
                latency_ms=latency_ms,
                bytes_recv=received,
                bytes_sent=sent,
            )


__all__ = [
    "AsyncHttpBackend",
    "Client",
    "ClientMetrics",
    "HTTPClientConfig",
    "HttpBackend",
    "HttpClientBackendUnavailableError",
    "HttpClientConnectionError",
    "HttpClientError",
    "HttpClientTimeoutError",
    "HttpResponseError",
    "HttpResponseTooLargeError",
    "HttpxBackend",
    "Response",
    "UNSAFE_METHODS",
]