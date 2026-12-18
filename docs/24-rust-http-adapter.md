# Native Rust HTTP Server and Client for Django Fusion

> Repository: [mammhoud/django-fusion](https://github.com/mammhoud/django-fusion)  
> Target branch: generic  
> Document ID: DF-024  
> Status: Expanded implementation blueprint  
> Last updated: 2026-12-18

## 1. Executive summary

This document defines three complementary first-party capabilities for django-fusion:

1. **API framework:** provide a Django-native API layer for routing, typed inputs, validation, authentication, permissions, serialization, OpenAPI, and optional CRUD helpers.
2. **Inbound server:** build and maintain the Rust HTTP/ASGI server inside django-fusion itself. Django remains the ASGI application and owns its Python lifecycle.
3. **Outbound client:** expose a Requests-inspired Python API backed by Rust reqwest, Tokio, and PyO3.

`django-bolt` is deprecated as a django-fusion integration target. New work must not depend on it, extend it, or require it at runtime. The Rust server and client capabilities belong to django-fusion.

They must remain separate adapters. An incoming Django HttpRequest is not the same thing as an outgoing HTTP client request.

### Recommended decision

- Remove django-bolt completely from django-fusion. This includes its optional dependency extra, bridge modules, imports, exports, settings, plugin registrations, runtime hooks, documentation, tests, and CI references. Do not retain a compatibility shim or runtime dependency inside django-fusion. If downstream projects need a transition period, document their migration separately; the django-fusion package itself must become Bolt-free.
- Build a first-party API framework that preserves the useful developer experience of the existing Bolt integration without importing or depending on django-bolt.
- Build the inbound Rust HTTP/ASGI server as a first-party django-fusion component.
- Build the outbound client as a first-party Rust component using reqwest and Tokio, exposed through the django-fusion package.
- Keep the API framework, inbound server, and outbound client as independently usable layers with explicit contracts.
- Keep Django's HttpRequest, HttpResponse, middleware, authentication, sessions, uploads, ORM, and Wagtail lifecycle in Python.
- Keep a Python-only ASGI deployment path available as a fallback. The native server is an optional acceleration/runtime feature, not a mandatory install dependency.
- Measure performance against HTTPX and the existing deployment before making performance claims.

This is an implementation blueprint. It does not claim that the extension, benchmarks, or compatibility matrix have already been implemented.

## 2. Repository audit and constraints

The repository was checked on the generic branch. Relevant observed facts:

- Python requirement: >=3.11.
- Package version observed: 2.0.2.
- Build backend: setuptools.
- The current package metadata contains a legacy `bolt` extra declaring django-bolt, msgspec, and PyJWT. DF-024 requires removing this extra and auditing each dependency independently. Keep msgspec or PyJWT only if non-Bolt code demonstrably requires it; do not remove shared dependencies blindly.
- Canonical source is under src/django_fusion/.
- Tests are self-contained under tests/.
- Documentation uses stable DF-0NN identifiers.
- AGENTS.md requires django-fusion to remain a standalone reusable package with no product vocabulary or monorepo paths.

### Hard boundaries

1. No concrete product models, site branding, deployment secrets, or workspace paths in the package.
2. Optional integrations must not break a base installation.
3. Do not silently replace the root setuptools build backend.
4. Do not claim all Django middleware and third-party packages work under a new server until tested.
5. Do not move ORM work into Rust without measured evidence.
6. Do not create a Tokio runtime or connection pool per request.
7. Never block the ASGI event loop with synchronous native calls.

## 3. Scope

### Included

- Rust outbound HTTP client using reqwest.
- PyO3 bindings and a Python facade.
- Async API, connection pooling, timeouts, size limits, retries for safe operations, streaming, and structured errors.
- Django request/response conversion helpers.
- First-party Django-native API framework: route registration, typed request parsing, validation, authentication and permissions integration, serialization, OpenAPI generation, and optional CRUD/ViewSet abstractions.
- First-party Rust HTTP/ASGI server owned by django-fusion.
- First-party Rust outbound HTTP client owned by django-fusion.
- WebSocket and SSE support only through explicit protocol adapters with conformance tests. Treat WebSockets as a separately gated capability; do not claim support until ASGI WebSocket conformance and disconnect tests pass.
- Tests, benchmarks, packaging, documentation, and migration guidance.

### Excluded from the first release

- Replacing Django ORM, middleware, auth, sessions, or Wagtail.
- Replacing Django's standard URL resolver or requiring every Django view to use the new API framework.
- Moving business logic, ORM execution, authentication policy, or permission decisions into Rust.
- Reimplementing the complete requests package and all its extension points.
- Automatic retries for arbitrary POST requests.
- An implicit proxy that forwards every Django request to another service.
- Any unverified requests-per-second claim.

## 4. Architecture

~~~text
                         INBOUND
Client ──HTTP──> django-fusion Rust server (Hyper)
                         |
                         v
                 Django application
                 ├── middleware
                 ├── auth / sessions
                 ├── Wagtail
                 ├── django-fusion routes
                 └── views / services

                         OUTBOUND
Django view / service
        |
        v
django_fusion.core.http.Client
        |
        v
Python facade and validation
        |
        v
optional PyO3 extension: django_fusion_rust
        |
        v
reqwest + Tokio + Hyper
        |
        v
External HTTP services
~~~

The API framework, inbound server, and outbound client are separate first-party capabilities. The API framework must work on ordinary Django ASGI/WSGI deployments; the Rust server is optional. A deployment may enable the API framework, Rust server, and Rust client independently. The standard Python ASGI server remains a supported fallback.

### Why separate adapters?

An incoming Django request has application-server lifecycle, middleware, upload, session, and authentication semantics. An outgoing request has connection pooling, TLS, retries, and response-stream semantics. Combining them creates unnecessary conversions and unclear ownership.

Public concepts:

- `Router` / `API` / route decorators: register API endpoints without requiring django-bolt.
- Typed request models and validation adapters: parse path, query, headers, and bodies with predictable error responses.
- Authentication and permission adapters: integrate Django auth and provide extension points without moving policy into Rust.
- `Schema` / OpenAPI generator: produce a documented API contract from registered routes and schemas.
- Optional `ViewSet` / CRUD helpers: reduce repetitive model API code while retaining Django ORM ownership.
- `DjangoRequestAdapter`: extracts an explicit, bounded snapshot from an inbound request.
- `Client`: sends outbound HTTP requests.
- `DjangoResponseAdapter`: converts normalized response data into a Django response.

## 5. Technology choices

| Layer | Technology | Responsibility |
|---|---|---|
| API framework | Python-first, Django-native interfaces | Routing, validation, auth adapters, serialization, OpenAPI, optional CRUD |
| Inbound server | Hyper + Tokio + first-party ASGI bridge | Rust-powered HTTP/1.1 and HTTP/2 serving |
| Outbound HTTP | reqwest | HTTP client and connection pool |
| Async runtime | Tokio | Async execution |
| Python bindings | PyO3 | Native extension boundary |
| Extension packaging | Maturin | Separate Rust distribution |
| Serialization | serde | Rust-side typed data |
| Python fallback | HTTPX | Baseline and portable fallback |
| Tests | pytest + cargo test | Cross-boundary validation |

## 6. Proposed repository layout

Keep the current django-fusion package on setuptools. Build the native extension as a separate distribution named django-fusion-rust, imported as django_fusion_rust.

~~~text
django-fusion/
├── docs/
│   └── 24-rust-http-adapter.md
├── src/django_fusion/
│   ├── core/
│   │   └── http/
│   │       ├── __init__.py
│   │       ├── client.py
│   │       ├── config.py
│   │       ├── exceptions.py
│   │       ├── django.py
│   │       └── backends/
│   │           ├── __init__.py
│   │           ├── python.py
│   │           └── rust.py
│   └── plugins/
│       ├── server/               # first-party Rust server integration
│       └── apis/                 # framework API integration
├── rust-http/
│   ├── Cargo.toml
│   ├── pyproject.toml
│   └── src/
│       ├── lib.rs
│       ├── client.rs
│       └── response.rs
└── tests/
    ├── core/http/
    │   ├── test_client.py
    │   ├── test_django_adapter.py
    │   ├── test_fallback.py
    │   └── test_streaming.py
    └── benchmarks/
        └── http_client.py
~~~

## 7. Rust extension

### 7.1 Cargo manifest

File: rust-http/Cargo.toml

~~~toml
[package]
name = "django-fusion-rust"
version = "0.1.0"
edition = "2021"
rust-version = "1.78"
description = "First-party Rust HTTP server and client for django-fusion"
license = "MIT"

[lib]
name = "django_fusion_rust"
crate-type = ["cdylib"]

[dependencies]
pyo3 = { version = "0.23", features = ["extension-module"] }
pyo3-async-runtimes = { version = "0.23", features = ["tokio-runtime"] }
reqwest = { version = "0.12", default-features = false, features = [
  "rustls-tls", "http2", "charset", "json", "stream"
] }
tokio = { version = "1", features = ["rt-multi-thread", "sync", "time"] }
~~~

Pin compatible versions in the lockfile. Upgrade PyO3 and pyo3-async-runtimes together and verify compatibility.

### 7.2 Maturin project

File: rust-http/pyproject.toml

~~~toml
[build-system]
requires = ["maturin>=1.7,<2"]
build-backend = "maturin"

[project]
name = "django-fusion-rust"
version = "0.1.0"
requires-python = ">=3.11"
description = "Rust HTTP engine for django-fusion"
license = { text = "MIT" }

[tool.maturin]
features = ["pyo3/extension-module"]
module-name = "django_fusion_rust"
~~~

This is a separate build project. Do not replace the root project's setuptools backend.

### 7.3 Response object

File: rust-http/src/response.rs

~~~rust
use pyo3::prelude::*;
use std::collections::BTreeMap;

/// An HTTP response returned by the native client.
///
/// The body remains bytes. Python decides whether to decode it as text or JSON.
#[pyclass]
pub struct NativeResponse {
    #[pyo3(get)]
    pub status_code: u16,
    #[pyo3(get)]
    pub headers: BTreeMap<String, String>,
    body: Vec<u8>,
}

#[pymethods]
impl NativeResponse {
    /// Return the response body as Python bytes.
    fn content<'py>(&self, py: Python<'py>) -> Bound<'py, PyBytes> {
        PyBytes::new_bound(py, &self.body)
    }

    /// Decode the response body as UTF-8.
    fn text(&self) -> PyResult<String> {
        String::from_utf8(self.body.clone())
            .map_err(|error| pyo3::exceptions::PyValueError::new_err(error.to_string()))
    }

    /// Return the response body length.
    fn body_length(&self) -> usize {
        self.body.len()
    }
}

impl NativeResponse {
    pub(crate) fn new(
        status_code: u16,
        headers: BTreeMap<String, String>,
        body: Vec<u8>,
    ) -> Self {
        Self { status_code, headers, body }
    }
}
~~~

### 7.4 Async HTTP client

File: rust-http/src/client.rs

~~~rust
use crate::response::NativeResponse;
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3_async_runtimes::tokio::future_into_py;
use reqwest::{Client as ReqwestClient, Method};
use std::collections::BTreeMap;
use std::time::Duration;

/// Reusable async HTTP client with one persistent reqwest connection pool.
#[pyclass]
pub struct HttpClient {
    client: ReqwestClient,
}

#[pymethods]
impl HttpClient {
    /// Build a pooled client.
    ///
    /// Args:
    ///     timeout_ms: Total request timeout.
    ///     connect_timeout_ms: Connection establishment timeout.
    ///     pool_idle_timeout_ms: Idle connection lifetime.
    #[new]
    #[pyo3(signature = (
        timeout_ms=15000,
        connect_timeout_ms=3000,
        pool_idle_timeout_ms=90000
    ))]
    fn new(
        timeout_ms: u64,
        connect_timeout_ms: u64,
        pool_idle_timeout_ms: u64,
    ) -> PyResult<Self> {
        if timeout_ms == 0 || connect_timeout_ms == 0 {
            return Err(PyValueError::new_err("timeouts must be greater than zero"));
        }

        let client = ReqwestClient::builder()
            .timeout(Duration::from_millis(timeout_ms))
            .connect_timeout(Duration::from_millis(connect_timeout_ms))
            .pool_idle_timeout(Duration::from_millis(pool_idle_timeout_ms))
            .pool_max_idle_per_host(16)
            .http2_adaptive_window(true)
            .build()
            .map_err(|error| PyRuntimeError::new_err(error.to_string()))?;

        Ok(Self { client })
    }

    /// Execute a request and return an awaitable Python object.
    ///
    /// This first version buffers the response body. True streaming is a later
    /// phase and must not be simulated by slicing a fully buffered body.
    #[pyo3(signature = (method, url, headers=None, body=None))]
    fn request<'py>(
        &self,
        py: Python<'py>,
        method: String,
        url: String,
        headers: Option<BTreeMap<String, String>>,
        body: Option<Vec<u8>>,
    ) -> PyResult<Bound<'py, PyAny>> {
        let method = Method::from_bytes(method.as_bytes())
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        let client = self.client.clone();

        future_into_py(py, async move {
            let mut request = client.request(method, &url);

            if let Some(headers) = headers {
                for (name, value) in headers {
                    request = request.header(name, value);
                }
            }

            if let Some(body) = body {
                request = request.body(body);
            }

            let response = request.send().await
                .map_err(|error| PyRuntimeError::new_err(error.to_string()))?;

            let status = response.status().as_u16();
            let headers = response.headers()
                .iter()
                .filter_map(|(name, value)| {
                    value.to_str().ok().map(|value| {
                        (name.as_str().to_owned(), value.to_owned())
                    })
                })
                .collect::<BTreeMap<_, _>>();

            let body = response.bytes().await
                .map_err(|error| PyRuntimeError::new_err(error.to_string()))?
                .to_vec();

            Python::with_gil(|py| {
                Py::new(py, NativeResponse::new(status, headers, body))
            })
        })
    }
}
~~~

File: rust-http/src/lib.rs

~~~rust
mod client;
mod response;

use pyo3::prelude::*;

#[pymodule]
fn django_fusion_rust(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<client::HttpClient>()?;
    module.add_class::<response::NativeResponse>()?;
    Ok(())
}
~~~

Implementation caveats:

- Compile this against the selected PyO3 versions. Treat snippets as an implementation starting point, not a substitute for compile-time verification.
- Add typed mapping for timeout, DNS, connect, TLS, protocol, and body errors before stabilizing the API.
- Validate URL schemes and apply an outbound-host policy when URLs can be user-controlled. This is required for SSRF protection.
- Default to no redirects, enforce request/response size limits, and never log secrets or body contents.
- Add explicit cancellation and resource cleanup tests.
- Do not create a Tokio runtime per request. Use the async runtime integration and a reusable reqwest client.

## 8. Python API

The Python facade is the stable public contract. It selects Rust when installed and configured, otherwise HTTPX can be used as a fallback.

### 8.1 Exceptions

File: src/django_fusion/core/http/exceptions.py

~~~python
"""HTTP client exceptions exposed by django-fusion."""

class FusionHTTPError(Exception):
    """Base exception for outbound HTTP failures."""


class FusionHTTPTimeout(FusionHTTPError):
    """Raised when an outbound request exceeds its timeout."""


class FusionHTTPConnectionError(FusionHTTPError):
    """Raised when DNS, connection, or TLS setup fails."""


class FusionHTTPResponseError(FusionHTTPError):
    """Raised when response handling fails."""


class FusionHTTPBackendUnavailable(FusionHTTPError):
    """Raised when a requested optional backend is unavailable."""
~~~

### 8.2 Configuration

File: src/django_fusion/core/http/config.py

~~~python
"""Typed configuration for the optional HTTP client."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HTTPClientConfig:
    """Immutable configuration for one reusable outbound HTTP client.

    Attributes:
        backend: auto, rust, or httpx.
        timeout: Total request timeout in seconds.
        connect_timeout: Connection establishment timeout in seconds.
        max_connections: Maximum concurrent connections.
        max_keepalive_connections: Maximum idle pooled connections.
        follow_redirects: Whether redirects are followed.
        verify_tls: Whether TLS certificates are verified.
    """

    backend: str = "auto"
    timeout: float = 15.0
    connect_timeout: float = 3.0
    max_connections: int = 100
    max_keepalive_connections: int = 20
    follow_redirects: bool = False
    verify_tls: bool = True

    def __post_init__(self) -> None:
        """Reject invalid configuration early."""
        if self.backend not in {"auto", "rust", "httpx"}:
            raise ValueError("backend must be auto, rust, or httpx")
        if self.timeout <= 0 or self.connect_timeout <= 0:
            raise ValueError("timeouts must be greater than zero")
        if self.max_connections < 1:
            raise ValueError("max_connections must be positive")
        if not 0 <= self.max_keepalive_connections <= self.max_connections:
            raise ValueError("invalid keepalive connection limit")
~~~

### 8.3 Public client contract

File: src/django_fusion/core/http/client.py

~~~python
"""Public outbound HTTP client facade."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .config import HTTPClientConfig
from .exceptions import FusionHTTPBackendUnavailable


@dataclass(slots=True)
class Response:
    """Backend-independent HTTP response."""

    status_code: int
    headers: Mapping[str, str]
    content: bytes

    @property
    def text(self) -> str:
        """Decode response bytes as UTF-8."""
        return self.content.decode("utf-8")

    def json(self) -> Any:
        """Decode a JSON response."""
        import json
        return json.loads(self.content)

    @property
    def ok(self) -> bool:
        """Return whether the response status is 2xx."""
        return 200 <= self.status_code < 300

    def raise_for_status(self) -> None:
        """Raise when the response is not successful."""
        if not self.ok:
            from .exceptions import FusionHTTPResponseError
            raise FusionHTTPResponseError(
                f"HTTP request failed with status {self.status_code}"
            )


class Client:
    """Reusable async HTTP client with an optional Rust backend.

    Create one client per application/service lifecycle and reuse it.
    Do not construct a new client for every Django view.
    """

    def __init__(self, config: HTTPClientConfig | None = None) -> None:
        """Initialize the selected backend lazily."""
        self.config = config or HTTPClientConfig()
        self._backend = self._build_backend()

    def _build_backend(self):
        """Select Rust when available, otherwise use HTTPX in auto mode."""
        backend = self.config.backend

        if backend in {"auto", "rust"}:
            try:
                from .backends.rust import RustBackend
                return RustBackend(self.config)
            except ImportError:
                if backend == "rust":
                    raise FusionHTTPBackendUnavailable(
                        "Install the django-fusion Rust HTTP extra."
                    ) from None

        from .backends.python import HTTPXBackend
        return HTTPXBackend(self.config)

    async def request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        content: bytes | None = None,
        json: Any = None,
    ) -> Response:
        """Send an asynchronous request using the selected backend."""
        import json as json_module

        request_headers = dict(headers or {})
        body = content
        if json is not None:
            body = json_module.dumps(json, separators=(",", ":")).encode("utf-8")
            request_headers.setdefault("content-type", "application/json")

        return await self._backend.request(
            method, url, headers=request_headers, body=body
        )

    async def get(self, url: str, **kwargs: Any) -> Response:
        """Send GET."""
        return await self.request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs: Any) -> Response:
        """Send POST."""
        return await self.request("POST", url, **kwargs)

    async def put(self, url: str, **kwargs: Any) -> Response:
        """Send PUT."""
        return await self.request("PUT", url, **kwargs)

    async def patch(self, url: str, **kwargs: Any) -> Response:
        """Send PATCH."""
        return await self.request("PATCH", url, **kwargs)

    async def delete(self, url: str, **kwargs: Any) -> Response:
        """Send DELETE."""
        return await self.request("DELETE", url, **kwargs)

    async def aclose(self) -> None:
        """Close the backend connection pool."""
        await self._backend.aclose()

    async def __aenter__(self) -> "Client":
        """Return this client as an async context manager."""
        return self

    async def __aexit__(self, *_: object) -> None:
        """Close this client when leaving the context."""
        await self.aclose()
~~~

The facade defines the first API contract. The backend implementations, tests, and exact PyO3 method signature must be completed and verified before release.

### 8.4 Rust backend

File: src/django_fusion/core/http/backends/rust.py

~~~python
"""Adapter for the optional PyO3 extension."""

from typing import Mapping

from django_fusion.core.http.client import Response
from django_fusion.core.http.config import HTTPClientConfig


class RustBackend:
    """Use the native Rust extension for outbound requests."""

    def __init__(self, config: HTTPClientConfig) -> None:
        """Create one persistent native client."""
        from django_fusion_rust import HttpClient

        self._client = HttpClient(
            timeout_ms=int(config.timeout * 1000),
            connect_timeout_ms=int(config.connect_timeout * 1000),
            pool_idle_timeout_ms=90_000,
        )

    async def request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str],
        body: bytes | None,
    ) -> Response:
        """Execute without blocking the active asyncio loop."""
        native = await self._client.request(method, url, dict(headers), body)
        return Response(
            status_code=native.status_code,
            headers=native.headers,
            content=bytes(native.content()),
        )

    async def aclose(self) -> None:
        """Release resources when explicit native close is implemented."""
        return None
~~~

Verify the actual PyO3-generated call signature in an extension smoke test. The Python facade must not expose Rust-specific types.

### 8.5 HTTPX fallback

File: src/django_fusion/core/http/backends/python.py

~~~python
"""HTTPX fallback for installations without the Rust extension."""

from typing import Mapping

import httpx

from django_fusion.core.http.client import Response
from django_fusion.core.http.config import HTTPClientConfig


class HTTPXBackend:
    """Async HTTPX implementation of the shared backend contract."""

    def __init__(self, config: HTTPClientConfig) -> None:
        """Create a reusable HTTPX connection pool."""
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(
                config.timeout,
                connect=config.connect_timeout,
            ),
            limits=httpx.Limits(
                max_connections=config.max_connections,
                max_keepalive_connections=config.max_keepalive_connections,
            ),
            follow_redirects=config.follow_redirects,
            verify=config.verify_tls,
        )

    async def request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str],
        body: bytes | None,
    ) -> Response:
        """Send a request and normalize its response."""
        response = await self._client.request(
            method, url, headers=headers, content=body
        )
        return Response(
            status_code=response.status_code,
            headers=dict(response.headers),
            content=response.content,
        )

    async def aclose(self) -> None:
        """Close the HTTPX connection pool."""
        await self._client.aclose()
~~~

Declare HTTPX as an optional dependency for this fallback. Do not make an undeclared optional import a hidden requirement.

## 9. Django request/response adapters

File: src/django_fusion/core/http/django.py

~~~python
"""Explicit adapters between Django HTTP objects and plain data."""

from dataclasses import dataclass
from typing import Mapping

from django.http import HttpRequest, HttpResponse, JsonResponse


@dataclass(frozen=True, slots=True)
class DjangoRequestSnapshot:
    """Bounded immutable request metadata for processing outside Django."""

    method: str
    path: str
    query_string: str
    headers: Mapping[str, str]
    content_type: str
    body: bytes


class DjangoRequestAdapter:
    """Extract a deliberate snapshot from a Django HttpRequest.

    This does not replace middleware, authentication, sessions, uploads,
    request streaming, or the ASGI scope.
    """

    @staticmethod
    def from_django(
        request: HttpRequest,
        *,
        max_body_bytes: int = 1_048_576,
    ) -> DjangoRequestSnapshot:
        """Copy bounded request metadata and body bytes."""
        content_length = request.META.get("CONTENT_LENGTH")
        if content_length and int(content_length) > max_body_bytes:
            raise ValueError("request body exceeds configured limit")

        body = request.body
        if len(body) > max_body_bytes:
            raise ValueError("request body exceeds configured limit")

        headers = {
            key.removeprefix("HTTP_").replace("_", "-").lower(): value
            for key, value in request.META.items()
            if key.startswith("HTTP_")
        }

        return DjangoRequestSnapshot(
            method=request.method,
            path=request.path,
            query_string=request.META.get("QUERY_STRING", ""),
            headers=headers,
            content_type=request.content_type or "",
            body=body,
        )


class DjangoResponseAdapter:
    """Build Django responses from normalized application data."""

    @staticmethod
    def json(data: object, *, status: int = 200) -> JsonResponse:
        """Return JSON using Django's standard response machinery."""
        return JsonResponse(data, safe=not isinstance(data, list), status=status)

    @staticmethod
    def bytes(
        body: bytes,
        *,
        status: int = 200,
        content_type: str = "application/octet-stream",
        headers: Mapping[str, str] | None = None,
    ) -> HttpResponse:
        """Build a byte response with validated headers."""
        response = HttpResponse(body, status=status, content_type=content_type)
        for name, value in (headers or {}).items():
            if any(char in name or char in value for char in ("\r", "\n")):
                raise ValueError("invalid response header")
            response[name] = value
        return response
~~~

Important: request.body can materialize the entire body and may conflict with prior stream consumption. This adapter is opt-in and bounded. Multipart uploads must remain under Django's upload-handler lifecycle rather than being copied wholesale into Rust.

## 10. First-party API framework (replacement for Bolt API features)

The API framework is a Python-first layer owned by django-fusion. It must work with Django's normal ASGI/WSGI deployment and must not require the Rust server or Rust client. Rust may accelerate transport, but it must not own route semantics or application policy.

### 10.1 Public API design

Define and document a small, stable surface before implementation. Candidate shape (illustrative; validate against existing django-fusion naming conventions):

~~~python
from django_fusion.api import API, Router

api = API(title="Example API", version="1.0.0")
router = Router(prefix="/users", tags=["users"])

@router.get("/{user_id}")
async def get_user(user_id: int):
    ...

api.include_router(router)
~~~

The final API must be designed after auditing existing django-fusion APIs. Do not copy Bolt names or internals merely for familiarity.

### 10.2 Required capabilities

- Route registration for HTTP methods, path parameters, route names, prefixes, and tags.
- Typed parsing for path, query, headers, cookies, and JSON/body inputs.
- Validation errors with a stable, documented JSON error format and correct HTTP status codes.
- Sync and async Django handlers, with clear rules for sync ORM access and async safety.
- Django authentication integration and pluggable authentication backends (session, token/JWT, API key) without making any mechanism mandatory.
- Permission classes/hooks with explicit evaluation order and consistent denial responses.
- Serialization for primitives, mappings, dataclasses, Django model serializers/adapters, and supported schema types. Keep serialization replaceable and benchmark msgspec only if it is retained as a non-Bolt dependency.
- OpenAPI 3.x generation, operation IDs, tags, request/response schemas, auth schemes, and schema endpoint.
- Dependency injection/request-scoped dependencies only if lifecycle and cleanup semantics are fully specified.
- Optional CRUD/ViewSet helpers for common Django ORM patterns. They must be opt-in and must not hide query count, transaction, permission, or pagination behavior.
- Pagination, filtering, ordering, and exception handling as reusable optional components.
- API versioning and deprecation metadata without hard-coding a single versioning strategy.

### 10.3 Compatibility and migration

- Inventory all public Bolt features currently used by django-fusion consumers before defining parity.
- Publish a feature matrix: supported, intentionally omitted, or deferred.
- Provide migration examples from Bolt routes, request models, auth, permissions, and OpenAPI usage to the new django-fusion API.
- Do not promise source compatibility with django-bolt. Preserve django-fusion public APIs where practical and document breaking changes.
- Keep the API framework independent of the Rust server so users can migrate in stages.

### 10.4 API framework tests

Test route matching, method handling, path/query/body validation, malformed JSON, sync/async handlers, exception mapping, auth, permissions, CSRF/session interaction, schema generation, pagination, CRUD permission enforcement, ORM query behavior, and normal Django ASGI/WSGI deployment.

## 11. First-party Rust HTTP/ASGI server

The inbound server is a first-party django-fusion capability. It must implement the ASGI protocol and host the existing Django ASGI application without replacing Django middleware, authentication, sessions, ORM, Wagtail, signals, or application lifecycle.

### 11.1 Ownership

- django-fusion Rust server: TCP listeners, HTTP parsing, HTTP/1.1 and HTTP/2, connection lifecycle, keep-alive, TLS configuration hooks, graceful shutdown, request limits, and transport-level backpressure.
- ASGI bridge: translate HTTP requests into ASGI scopes/events, invoke the configured Python ASGI callable, consume ASGI response events, and propagate disconnect/cancellation events.
- Django: middleware, routing, auth, sessions, CSRF, uploads, ORM, Wagtail, streaming responses, and application behavior.

### 11.2 Rust server design

Use Tokio + Hyper (with hyper-util and http-body-util as needed) for the transport. Keep the ASGI bridge as a narrowly defined Python boundary. Do not reimplement Django routing or middleware in Rust.

The server must:

1. Load the configured Django ASGI application once per worker, not once per request.
2. Run lifespan startup/shutdown events and fail startup if application initialization fails.
3. Build a correct ASGI HTTP scope, including method, scheme, path, raw_path, query_string, headers, client, server, root_path, and HTTP version.
4. Deliver request-body chunks through `http.request` events with bounded buffering and backpressure.
5. Consume `http.response.start` and `http.response.body` events, preserving status, headers, chunk ordering, and `more_body` semantics.
6. Propagate client disconnects as `http.disconnect` and cancel outstanding work safely.
7. Support streaming without buffering entire request or response bodies.
8. Enforce header, body, connection, and concurrency limits.
9. Implement graceful shutdown and drain active requests within a configured deadline.
10. Keep the Python ASGI server fallback operational.

### 11.3 Python API and command

Expose a framework-owned server entry point, for example `django-fusion serve` or `python -m django_fusion.server`. Confirm the project's existing management-command conventions before choosing the final public command. Configuration should be typed and documented, with host, port, worker count, TLS, limits, and graceful-shutdown settings.

### 11.4 Complete django-bolt removal

Remove django-bolt from django-fusion rather than maintaining a deprecated integration. The target state is a clean package with no Bolt runtime, install-time, import-time, or documentation dependency.

Removal scope:

- Delete the `bolt` optional dependency extra and all direct django-bolt dependency declarations.
- Remove `django_fusion.plugins.apis.bolt` and any Bolt-only modules, adapters, registration code, settings, exports, and compatibility aliases.
- Search the full repository for `django_bolt`, `django-bolt`, `plugins.apis.bolt`, `bolt` extra references, and Bolt-specific symbols. Review every match rather than blindly deleting generic uses of the word “bolt”.
- Audit MCP/API modules that currently import Bolt. Replace required functionality with django-fusion-owned implementations or supported framework-native interfaces; otherwise remove the feature cleanly and document the scope change.
- Re-evaluate `msgspec` and `PyJWT` independently. Remove them if they are only used by Bolt; retain them only when another supported feature requires them, with direct tests and explicit dependency declarations.
- Remove obsolete Bolt tests and replace them with tests for the new first-party implementation. Keep regression tests for functionality that must survive the migration.
- Update README, docs index, installation instructions, examples, changelog, dependency groups, CI workflows, and lockfiles.
- Do not add a shim, warning-only module, optional extra, or hidden fallback that continues to load django-bolt.
- Document downstream migration steps for applications that previously installed the Bolt extra or imported its modules. This is migration guidance, not a compatibility layer inside django-fusion.

The final repository audit must show no active django-bolt dependency or integration reference in package code, metadata, tests, examples, or CI. Historical migration notes may mention the old integration explicitly.

### 11.5 Required integration tests

Test lifespan, middleware ordering, auth, sessions, CSRF, Wagtail routes/admin, HTMX/Unpoly fragments, SSE, WebSockets if included in the supported scope, streaming uploads/downloads, disconnects, cancellation, keep-alive, HTTP/2, limits, worker shutdown, and Python ASGI fallback.

## 12. Settings contract

Suggested settings, to be integrated through existing django-fusion configuration conventions:

~~~python
FUSION_HTTP = {
    "BACKEND": "auto",                 # auto | rust | httpx
    "TIMEOUT": 15.0,
    "CONNECT_TIMEOUT": 3.0,
    "MAX_CONNECTIONS": 100,
    "MAX_KEEPALIVE_CONNECTIONS": 20,
    "FOLLOW_REDIRECTS": False,
    "VERIFY_TLS": True,
    "MAX_RESPONSE_BYTES": 10 * 1024 * 1024,
    "MAX_REQUEST_BYTES": 1 * 1024 * 1024,
    "ALLOWED_HOSTS": [],               # optional outbound allow-list
}
~~~

Security defaults:

- TLS verification enabled.
- Redirect following disabled unless explicitly enabled.
- No automatic retries for non-idempotent methods.
- Strict request and response size limits.
- Explicit outbound host policy for user-controlled URLs.
- Never forward Django cookies, Authorization, or internal headers by default.
- Never log authorization headers, cookies, secrets, or body contents.

## 13. Retries, pooling, and concurrency

### Retry policy

Retries are opt-in and method-aware:

- Default: no retries.
- Candidate methods: GET, HEAD, OPTIONS.
- PUT/DELETE only when the caller accepts their idempotency semantics.
- POST only with an idempotency key and a remote API that honors it.
- Retry only selected transient failures and status codes.
- Use exponential backoff with jitter and a maximum elapsed-time budget.
- Respect valid Retry-After values.
- Never retry TLS certificate errors, malformed URLs, validation failures, or arbitrary 4xx responses.

### Pooling and backpressure

- One reusable client per process/application lifecycle.
- Configure maximum idle connections per host and bounded global concurrency.
- Reuse keep-alive and TLS sessions through reqwest.
- Do not instantiate a client per view.
- Use a semaphore or bounded queue to prevent unbounded task creation.
- Fail predictably when the concurrency limit is reached.
- Measure memory under load, not only requests per second.

## 14. Streaming

The first NativeResponse implementation buffers the entire body. It is suitable only for bounded API responses.

Before declaring streaming support:

1. Add a Rust stream abstraction over reqwest's byte stream.
2. Expose it as an async iterator or Python async generator.
3. Ensure cancellation drops the Rust stream.
4. Apply backpressure.
5. Enforce byte limits and idle timeouts.
6. Test client disconnects and cancellation.
7. Integrate with Django StreamingHttpResponse only where the hosting server supports the behavior correctly.

Do not simulate streaming by slicing a fully buffered body.

## 15. Errors and observability

Normalize errors into stable public exceptions:

| Failure | Public exception |
|---|---|
| Invalid URL or method | ValueError / validation error |
| DNS, connect, or TLS failure | FusionHTTPConnectionError |
| Timeout | FusionHTTPTimeout |
| Response decoding | FusionHTTPResponseError |
| Missing optional extension | FusionHTTPBackendUnavailable |
| Non-2xx response | Explicit raise_for_status() |

Observability requirements:

- Structured logs with method, host, status, elapsed time, backend, and correlation ID.
- Never log credentials, cookies, sensitive URL query strings, or body contents.
- Follow existing structlog conventions.
- Add Rust tracing spans where practical.
- Keep metric labels low-cardinality. Do not label metrics with full URLs, user IDs, or arbitrary error messages.

## 16. Testing strategy

### Python tests

- Public imports work with the base installation.
- Missing Rust extension falls back or raises the documented exception.
- HTTPX and Rust backends satisfy the same contract.
- JSON, bytes, headers, status, and error behavior.
- Timeout and connection failure mapping.
- Redirect and TLS configuration.
- Request and response size limits.
- Django request metadata extraction.
- Request body limit and consumed-body behavior.
- Header sanitization and response header validation.
- Async cancellation and client cleanup.
- Optional dependency import safety.

### Rust tests

- Client construction and invalid timeout validation.
- Method parsing and header serialization.
- Response body handling.
- Timeout and connection error mapping.
- Redirect behavior.
- Concurrent requests using one client.
- Streaming cancellation and size limits when implemented.

### Django integration tests

- Middleware ordering and request lifecycle.
- Session and authentication behavior.
- Wagtail page and admin routes.
- HTMX/Unpoly fragment responses.
- SSE and streaming.
- CSRF and security middleware.
- Graceful shutdown and lifespan behavior.
- Standard ASGI fallback remains unchanged.

Use local mock servers or deterministic test transports. The default suite must not require public internet access.

## 17. Benchmark plan

Compare identical endpoints, payloads, concurrency, connection reuse, TLS settings, and hardware. Capture a django-bolt baseline before removing it when the current repository can run it safely; treat it as a historical comparison, not a dependency of the final package. Compare equivalent API behavior, not only bare HTTP parsing.

### Baselines

1. HTTPX AsyncClient.
2. Rust reqwest through PyO3.
3. Standalone Rust reqwest benchmark as an upper-bound reference, not a fair Django comparison.
4. Existing Django ASGI deployment.
5. first-party Rust server deployment using the same Django view and middleware where supported.
6. django-bolt deployment as a pre-removal reference, using matched Django handlers and middleware where feasible.
7. django-fusion API framework on a standard Python ASGI server versus the same API framework on the first-party Rust server.

### Metrics

- Requests per second.
- P50, P95, and P99 latency.
- CPU utilization.
- RSS memory per worker.
- Allocation and response-copy overhead.
- Connection reuse rate.
- Error and timeout rate.
- Cold-start and warm-pool behavior.

### Workloads

- Small JSON response: 1 KB.
- Medium JSON response: 64 KB.
- Large response: 1 MB.
- Concurrent outbound fan-out to a controlled local server.
- Slow upstream and timeout scenario.
- Keep-alive enabled and disabled.
- TLS enabled.
- Streaming after the streaming implementation exists.

Record hardware, OS, Python/Rust versions, dependency versions, worker count, concurrency, warm-up duration, and command. Never put unverified performance numbers in README badges or marketing copy.

## 18. Packaging

Keep the root package's setuptools backend.

After the extension is published and supported wheels exist, add optional extras:

~~~toml
[project.optional-dependencies]
httpx = ["httpx>=0.27"]
rust-http = ["django-fusion-rust>=0.1.0"]
http = ["httpx>=0.27"]
~~~

If auto mode selects Rust when installed and otherwise HTTPX, the http extra should install HTTPX. The rust-http extra must not reference an unpublished distribution in a release branch.

Build wheels for supported Python/platform combinations. Start with Linux x86_64 and aarch64, macOS arm64/x86_64, and Windows x86_64 only when CI can validate them. Document Rust toolchain requirements for source builds.

## 19. Phased implementation plan

Each phase should be a separate reviewable pull request. Do not combine the server integration, outbound client, and packaging changes into one large change.

### Phase 0 — Repository audit and Bolt removal plan

Deliverables:
- Inventory every django-bolt dependency, import, module, export, setting, plugin registration, test, example, documentation entry, CI reference, and lockfile entry.
- Trace MCP/API functionality that currently depends on Bolt and decide whether to replace it with first-party django-fusion code or remove it.
- Determine whether msgspec and PyJWT are used outside Bolt; retain or remove each based on verified usage.
- Confirm supported Python/Django matrix and configuration conventions.
- Confirm extension distribution and wheel strategy.
- Add DF-024 to docs/INDEX.md and define the complete Bolt-free target state.
- Agree on API and security defaults.

Exit criteria:
- A file-by-file removal and replacement plan is approved.
- Existing tests and package build are green before changes begin.
- No assumptions are made about shared dependencies until their imports and tests are audited.

### Phase 1 — Python contract and HTTPX baseline

Deliverables:
- core/http package.
- Typed config, exceptions, Response, Client, HTTPX backend.
- Django request/response adapters.
- Tests for optional imports and lifecycle.

Exit criteria:
- Base package remains import-safe.
- HTTPX implementation passes contract tests.
- No Rust dependency is required.

### Phase 2 — Rust crate and PyO3 client

Deliverables:
- Separate rust-http crate.
- Reqwest client with persistent connection pool.
- PyO3 async API.
- Native response object and typed error mapping.
- Rust unit tests and Python extension smoke tests.

Exit criteria:
- Extension builds in CI.
- Awaiting native requests does not block the event loop.
- Multiple requests reuse one client.

### Phase 3 — Backend parity and security

Deliverables:
- RustBackend adapter.
- Backend selection and fallback.
- Host allow-list and size limits.
- Redirect/TLS policy.
- Opt-in retry policy.
- Cancellation and shutdown tests.

Exit criteria:
- Shared contract tests pass against HTTPX and Rust.
- Security tests cover SSRF-sensitive URL handling and header leakage.

### Phase 4 — First-party API framework and Bolt API replacement

Deliverables:
- Define and implement the first-party API facade, Router, typed request parsing, validation, stable error responses, authentication/permission adapters, serialization, and OpenAPI generation.
- Implement optional CRUD/ViewSet helpers only after routing and permission contracts are stable.
- Audit Bolt API usage and publish a supported/deferred/omitted feature matrix.
- Add migration examples for route declarations, schemas, auth, permissions, and OpenAPI.
- Keep the API framework usable with standard Django ASGI/WSGI servers.

Exit criteria:
- Core API framework works without the Rust server and without django-bolt.
- Routing, validation, auth, permissions, and OpenAPI have contract tests.
- No hidden dependency on Bolt types or runtime behavior remains.

### Phase 5 — First-party Rust HTTP/ASGI server and complete Bolt removal

Deliverables:
- Implement the Rust server and ASGI bridge using Tokio + Hyper without django-bolt.
- Remove the Bolt bridge, optional extra, Bolt-only imports/exports/settings/registrations, and obsolete tests.
- Replace or remove all MCP/API functionality coupled to Bolt, based on the Phase 0 audit and Phase 4 API framework.
- Remove Bolt-only dependencies and update package metadata, dependency groups, lockfiles, CI, docs index, README, and examples.
- Document downstream migration from `django-fusion[bolt]` and `django_fusion.plugins.apis.bolt` to the first-party API framework or supported Django interfaces.
- Add middleware, auth, Wagtail, fragment, SSE, streaming, lifespan, disconnect, and shutdown tests.
- Keep standard ASGI deployment as fallback.

Exit criteria:
- django-fusion has no django-bolt runtime or install-time dependency and no active Bolt integration code.
- Required API/MCP capabilities work without Bolt or are explicitly documented as removed/deferred.
- Repository-wide dependency and reference audit is clean apart from intentional historical migration documentation.
- No regression in supported Django/Wagtail behavior.

### Phase 6 — Streaming and performance

Deliverables:
- True Rust response streaming.
- Bounded concurrency and backpressure.
- Cancellation propagation.
- Reproducible benchmark suite and methodology.

Exit criteria:
- Memory remains bounded for large responses.
- Performance improvements are repeatable.
- No unsupported numerical claims.

### Phase 7 — Release and documentation

Deliverables:
- Wheels and source distribution.
- Optional extras and installation docs.
- DF-024 API reference and examples.
- Changelog and release notes.
- Compatibility matrix and migration guide.

Exit criteria:
- Clean installs work with base, HTTPX fallback, and first-party Rust server/client options independently.
- No legacy Bolt import, deprecated extra, or compatibility shim remains inside django-fusion; downstream migration is documented.
- pytest, Ruff, Rust tests, wheel build, and package checks pass.
- No PyPI publish or version bump without explicit release approval.

## 20. Small AI implementation prompts

Run one prompt per phase from the django-fusion repository root. Require the agent to inspect current source before editing.

### Prompt 0 — Audit and removal map

> Inspect AGENTS.md, PROMPTS.md, pyproject.toml, the complete django-bolt integration, MCP/API dependencies, plugin loading, config conventions, lockfiles, CI, docs, and tests. Produce a file-level plan to remove django-bolt completely from django-fusion. Identify which MCP/API capabilities must be rewritten using first-party code and which can be removed. Verify whether msgspec and PyJWT are used outside Bolt. Do not edit files. Also confirm the separate Maturin crate strategy.

### Prompt 1 — Python contract

> Implement Phase 1 of DF-024 only. Add the optional HTTP client facade, typed config, exceptions, HTTPX backend, and bounded Django request/response adapters. Preserve import safety and current setuptools packaging. Add focused tests and Python docstrings. Do not add Rust code. Do not introduce any django-bolt dependency or integration.

### Prompt 2 — Rust extension

> Implement Phase 2 of DF-024 in the isolated rust-http distribution using PyO3, pyo3-async-runtimes, Tokio, and reqwest. Keep the root django-fusion build backend unchanged. Add Rust tests, extension smoke tests, and reproducible local build instructions. Do not claim untested platform support.

### Prompt 3 — Backend parity and security

> Implement Phase 3 of DF-024. Make the Rust backend satisfy the same contract as HTTPX. Add SSRF controls, URL validation, size limits, safe redirect defaults, typed errors, cancellation tests, and opt-in idempotent retries. Do not retry POST without an idempotency policy.

### Prompt 4 — First-party API framework

> Implement Phase 4 of DF-024. Build the Django-native API framework independently of the Rust server: Router/API registration, typed path/query/header/body parsing, validation, stable errors, sync/async handlers, Django auth and permission adapters, serialization, and OpenAPI 3.x generation. Add optional CRUD/ViewSet helpers only after the core contracts are tested. Audit existing Bolt API usage and provide migration examples and a supported/deferred/omitted feature matrix. Do not import django-bolt or copy its internal implementation. Keep the API framework working on standard Django ASGI/WSGI deployments.

### Prompt 5 — First-party Rust server and complete Bolt removal

> Implement Phase 5 of DF-024 as a first-party Rust HTTP server inside django-fusion using Tokio and Hyper. Implement an ASGI-compliant bridge to Django's configured ASGI application. Remove django-bolt completely: delete its optional extra, bridge modules, Bolt-only imports/exports/settings/registrations, and Bolt-only dependencies. Integrate retained MCP/API features with the Phase 4 first-party API framework or supported framework-native interfaces; remove and document functionality that cannot be retained safely. Remove msgspec/PyJWT only if verified to be Bolt-only. Update tests, docs, lockfiles, CI, and package metadata. Do not add shims or hidden fallbacks. Preserve Django's middleware, auth, sessions, Wagtail, fragments, SSE, streaming, lifespan, disconnect, and shutdown behavior. Keep Python ASGI deployment as fallback. Add conformance, integration, and repository-wide dependency audit tests.

### Prompt 6 — Streaming and benchmarks

> Implement Phase 6 of DF-024. Add true streaming with backpressure and cancellation, then benchmark HTTPX, Rust through PyO3, and the first-party Rust server against a standard Python ASGI server under identical workloads. Record environment and methodology. Do not invent performance claims.

### Prompt 7 — Release readiness

> Complete Phase 7 of DF-024. Validate base, HTTPX, and Rust installation combinations with no django-bolt dependency or integration, and verify the API framework works independently of the Rust server. Build wheels and sdist; run Python/Rust tests, Ruff, package checks, and a repository-wide scan for active Bolt references. Verify MCP/API functionality retained after the migration. Update docs index, downstream migration guide, and changelog. Do not publish to PyPI, tag, or change the package version without explicit approval.

## 21. Definition of done

- [ ] Existing django-fusion public imports and documented behavior remain compatible where practical, with explicit migration notes for intentional breaking changes.
- [ ] Base install and Python ASGI fallback work without the Rust extension.
- [ ] The Rust server and client are implemented and maintained inside django-fusion; django-bolt is not a runtime dependency.
- [ ] Rust extension is an isolated optional distribution.
- [ ] Python facade has one stable API across supported backends.
- [ ] Django adapters are explicit, bounded, and preserve Django's lifecycle.
- [ ] Reusable clients and connection pools are used.
- [ ] ASGI event loop is never blocked by synchronous native calls.
- [ ] Retries are safe, bounded, and opt-in.
- [ ] Streaming is true streaming, not buffered chunk slicing.
- [ ] SSRF, TLS, redirects, secrets, and body-size controls are tested.
- [ ] The first-party API framework provides tested routing, typed validation, authentication/permission adapters, serialization, and OpenAPI without django-bolt.
- [ ] Optional CRUD/ViewSet helpers enforce permissions and expose predictable ORM/query behavior.
- [ ] The API framework works with standard Django ASGI/WSGI servers independently of the Rust server.
- [ ] The first-party Rust server implements the required ASGI lifecycle and is tested against the supported matrix.
- [ ] django-bolt is completely removed from django-fusion package metadata, runtime code, imports, exports, plugin registrations, settings, tests, examples, and CI.
- [ ] No Bolt compatibility shim, deprecated extra, or hidden fallback remains.
- [ ] MCP/API capabilities previously coupled to Bolt are either implemented independently or explicitly removed and documented.
- [ ] msgspec and PyJWT are retained only when verified to be required by non-Bolt functionality.
- [ ] Downstream migration guidance explains how users replace the former Bolt extra and imports.
- [ ] Benchmarks compare equivalent workloads, include API-framework overhead, and capture a pre-removal Bolt reference where feasible; results are reproducible and contain no fabricated claims.
- [ ] Docs index, changelog, tests, and package metadata are updated.
- [ ] No release or publish action occurs without approval.

## 22. References

- [django-fusion repository](https://github.com/mammhoud/django-fusion)
- [Current README](https://github.com/mammhoud/django-fusion/blob/generic/README.md)
- [Agent instructions](https://github.com/mammhoud/django-fusion/blob/generic/AGENTS.md)
- [PyO3 guide](https://pyo3.rs/)
- [Maturin guide](https://www.maturin.rs/)
- [Reqwest documentation](https://docs.rs/reqwest/latest/reqwest/)
- [Tokio documentation](https://docs.rs/tokio/latest/tokio/)
- [Django ASGI deployment](https://docs.djangoproject.com/en/stable/howto/deployment/asgi/)
- [Hyper documentation](https://docs.rs/hyper/latest/hyper/)
- [ASGI specification](https://asgi.readthedocs.io/en/latest/specs/main.html)
- [ASGI HTTP specification](https://asgi.readthedocs.io/en/latest/specs/www.html)

---

**Implementation policy:** DF-024 remains a proposal until its phases are implemented, reviewed, and tested. This document is not evidence that the code, benchmarks, or compatibility matrix already exist.


## 18. Consolidated implementation backlog from the adapter and API follow-up session

This section turns the accepted follow-up decisions into an actionable sequence. It is a plan only; do not interpret the task list as shipped code.

### 18.1 Accepted decisions

- Keep the Django-native API framework, inbound HTTP server, and outbound HTTP client as separate capabilities.
- Provide a Requests-inspired Python client facade. HTTPX is the portable Python backend and comparison baseline; reqwest/Tokio through PyO3 is the optional native backend.
- Build both inbound and outbound Rust capabilities inside the django-fusion project boundary, with the native extension distributable separately as `django-fusion-rust`.
- Deprecate the django-bolt integration immediately in project guidance, then remove every django-bolt dependency and integration from django-fusion. Do not retain a compatibility shim or Bolt runtime path in the package.
- Preserve Django as the owner of URL resolution, middleware, auth, sessions, CSRF, ORM, transactions, Wagtail and business logic.

### 18.2 Ordered work packages

| Order | Work package | Priority | Depends on | Deliverables / exit gate |
|---:|---|---|---|---|
| 0 | Repository and dependency audit | P0 | — | Inventory Bolt imports, extras, lock entries, docs, tests, CI, public exports, middleware assumptions and existing HTTP clients; capture baseline tests and benchmarks |
| 1 | Requests-inspired Python client contract | P0 | 0 | Stable `Client`, request methods, request/response types, timeout, headers, params, JSON/data/content, cookies policy, context manager, sync/async boundary, exceptions and streaming contract; contract tests |
| 2 | HTTPX backend | P0 | 1 | Portable backend, pooled lifecycle, bounded response handling, explicit redirects/proxies/TLS settings, deterministic close/aclose, no hidden global client leaks |
| 3 | Django request/response adapters | P0 | 1–2 | Explicit inbound snapshot and outbound response conversion helpers; upload/body limits, header allowlist, cancellation/disconnect semantics, streaming behavior, no implicit request proxy |
| 4 | Rust outbound client | P1 | 1–3 | reqwest + Tokio + PyO3 implementation matching the supported Python contract; backend selection and Python fallback; parity suite |
| 5 | API framework parity | P0 | 0–3 | First-party API router/decorators, typed input validation, Django auth/permission adapters, serializers, structured errors, OpenAPI and optional CRUD/ViewSet helpers; no Bolt imports |
| 6 | Security and compatibility gate | P0 | 2–5 | Django version matrix, auth/CSRF/object permission tests, SSRF and redirect policy, TLS verification, timeout/size limits, secret-safe errors, cancellation, sync/async safety |
| 7 | Rust inbound ASGI server | P2 | 3, 5, 6 | Hyper/Tokio listener and ASGI bridge, HTTP/1.1 + HTTP/2 conformance where supported, graceful shutdown, worker lifecycle, bounded concurrency and Python ASGI fallback |
| 8 | Complete django-bolt removal | P0 | 0, 5, 6 | Remove Bolt extra, imports, adapters, hooks, settings, exports, tests, docs, CI references and lockfile dependency; retain only a consumer-facing migration note if needed; clean install proves no Bolt package required |
| 9 | Streaming and protocol hardening | P1 | 4, 7, 8 | Backpressure, chunk limits, disconnect propagation, SSE tests; WebSockets only as a separately gated ASGI conformance milestone |
| 10 | Benchmarks and operational validation | P1 | 2, 4, 7, 9 | Reproducible HTTPX vs Rust client and Python ASGI vs Rust server reports; p50/p95/p99, throughput, errors, CPU/RSS, connection reuse and payload sizes |
| 11 | Release, migration and documentation | P0 | 8–10 | Separate optional wheel/build instructions, platform support matrix, upgrade notes, examples, troubleshooting and release gates |

### 18.3 Adapter contracts and ownership

| Adapter | Direction | Input | Output | Must not own |
|---|---|---|---|---|
| `DjangoRequestAdapter` | Inbound boundary | Django `HttpRequest` / ASGI scope | Explicit normalized request context | URL routing, auth policy, ORM, business logic |
| API route adapter | Inbound application | Normalized request + registered endpoint | Typed validated input and declared response | Rust runtime lifecycle or arbitrary imports |
| `DjangoResponseAdapter` | Outbound to server | Response contract | Django `HttpResponse` / streaming response | Client connection pools |
| Python HTTP client facade | Outbound boundary | URL, method, request options | Stable Python response and exceptions | Django request lifecycle |
| HTTPX backend | Outbound implementation | Client contract | Portable HTTP transport | Public API semantics |
| Rust reqwest backend | Outbound implementation | Same client contract | Native HTTP transport | Django auth/ORM or Python object policy |
| Rust ASGI server | Inbound transport | Socket HTTP events | ASGI scope/events to Django | Django application semantics |

The request and response adapters are conversion boundaries, not universal views. Do not collapse these into a single adapter class. All adapters must be registered through the existing plugin/adapter contract only after BP-005 signatures and lifecycle semantics are defined.

### 18.4 Supported client API target

The Python facade should be intentionally smaller than the full Requests API. The first supported surface should include:

- `Client` with explicit `close()`, `aclose()`, and context-manager lifecycle.
- `request(method, url, ...)` plus common verbs: `get`, `post`, `put`, `patch`, `delete`, `head`, `options`.
- Query params, headers, JSON, form data, raw bytes, timeout, TLS verification, redirects and bounded response sizes.
- Response status, headers, URL, bytes, text and JSON decoding.
- Async streaming first; sync streaming only when its lifecycle and backend parity are proven.
- Typed exceptions that do not leak credentials or full sensitive URLs.

Do not promise full Requests compatibility, implicit retries, browser cookie behavior, custom transport hooks or arbitrary adapter injection in v1. Retries must be opt-in and restricted to safe/idempotent methods unless the caller supplies an idempotency contract.

### 18.5 django-bolt removal checklist

- [ ] Search source, tests, docs, examples, workflows and packaging for `django_bolt`, `django-bolt`, Bolt-specific settings and imports.
- [ ] Identify which dependencies are used only by Bolt and remove them only after independent-use verification.
- [ ] Remove the `bolt` optional extra and update root dependency metadata and lockfiles.
- [ ] Remove Bolt bridge modules, exports, plugin registrations, settings and runtime startup hooks.
- [ ] Replace required API behavior with the first-party API framework; do not mechanically copy Bolt internals.
- [ ] Replace Bolt-specific tests with API contract and Django integration tests.
- [ ] Remove Bolt-specific CI jobs and install steps; add clean base-install and optional Rust-wheel jobs.
- [ ] Update README, docs index, API reference, support matrix, upgrade guide and examples.
- [ ] Verify source distribution and wheel metadata contain no django-bolt requirement.
- [ ] Run full test suite, type/lint checks, package build, clean-environment install, import tests and dependency audit.
- [ ] Verify no `django_bolt` import or runtime reference remains anywhere in the repository.

### 18.6 Before/after architecture

**Before:** django-fusion has a Bolt-specific optional integration and a planned native HTTP stack. API behavior risks being coupled to an external server/framework integration, while request conversion, transport and Django application semantics are not yet expressed as separate stable contracts.

**After:** django-fusion owns its Django-native API contracts; DjangoRequestAdapter and DjangoResponseAdapter define explicit conversion boundaries; the outbound Client has HTTPX and optional reqwest backends; the optional Rust ASGI server handles inbound transport; Django continues to own application behavior. django-bolt is absent from package code, extras, lockfiles and CI.

~~~mermaid
flowchart LR
  Socket[HTTP socket] --> RustServer[Optional Rust ASGI server]
  PyServer[Python ASGI server] --> ASGI[ASGI boundary]
  RustServer --> ASGI
  ASGI --> Django[Django middleware / auth / sessions]
  Django --> ReqAdapter[DjangoRequestAdapter]
  ReqAdapter --> APIRouter[First-party API router / views]
  APIRouter --> RespAdapter[DjangoResponseAdapter]
  RespAdapter --> Django
  APIRouter --> Client[Python HTTP Client facade]
  Client --> HTTPX[HTTPX backend]
  Client --> PyO3[Optional PyO3 backend]
  PyO3 --> Reqwest[reqwest + Tokio]
~~~

### 18.7 Performance decision framework

Do not assume Rust is automatically faster for the whole application. Compare equivalent workloads and report each layer separately:

- Client: HTTPX vs reqwest backend, cold and pooled connections, sync/async, small and large payloads, streaming, concurrency and TLS.
- Server: Python ASGI server vs Rust server, identical Django app, middleware, workers, DB and concurrency.
- Adapter cost: request/response conversion overhead without network or database noise.
- Application: full Django endpoint results, DB query count/time and CPU/RSS.

A Rust backend is accepted only when it provides a reproducible benefit on target workloads without unacceptable packaging, startup, memory, cancellation or compatibility costs. The Python/HTTPX path remains the fallback and correctness reference.

### 18.8 Small implementation prompts

Use these as scoped prompts for separate implementation PRs. Each prompt must begin by reading `AGENTS.md`, the relevant blueprint, and the current source/tests; inspect before editing; implement only its work package; run focused and full relevant tests; update documentation; report changed files and measured results.

1. **Audit prompt:** “Audit django-fusion for all django-bolt references and HTTP client/server integrations. Produce a file-by-file inventory, dependency graph and test/packaging baseline. Do not modify code.”
2. **Client contract prompt:** “Implement the minimal Requests-inspired `django_fusion.core.http.Client` contract with explicit lifecycle, typed responses/errors and contract tests. Do not add Rust yet.”
3. **HTTPX prompt:** “Implement the HTTPX backend behind the stable client contract, including pooling, timeouts, bounded bodies, streaming lifecycle and deterministic cleanup.”
4. **Django adapter prompt:** “Implement explicit Django request/response adapters with bounded conversion, cancellation and streaming tests. Do not implement a universal view or duplicate Django auth.”
5. **Rust client prompt:** “Implement the optional reqwest/Tokio/PyO3 backend against the existing client contract. Preserve HTTPX fallback and prove parity with shared tests.”
6. **API framework prompt:** “Replace Bolt-dependent API integration with a first-party Django-native router, validation, auth/permission adapters, serialization and OpenAPI. Keep Django as policy and ORM owner.”
7. **Bolt removal prompt:** “Remove django-bolt completely from source, extras, lockfiles, exports, hooks, tests, docs and CI. Verify clean installation and absence of all Bolt references.”
8. **Rust server prompt:** “Build the optional Hyper/Tokio ASGI server and conformance suite. Preserve standard Python ASGI deployment and do not move Django application semantics into Rust.”
9. **Benchmark prompt:** “Run reproducible HTTPX/Rust-client and Python-ASGI/Rust-server comparisons with matched environments and workloads. Publish raw data and p50/p95/p99, throughput, errors, CPU and RSS.”

## 19. Cross-links

- [BP-000 Blueprint Registry](BLUEPRINTS.md)
- [DF-033 View Architecture and Viewsets](33-view-architecture-and-viewsets-blueprint.md)
- [DF-034 Adapter Integration and Execution Plan](34-adapter-integration-and-execution-plan.md)


### 18.9 Master execution sequence

This document owns the detailed HTTP-specific contracts and tasks. Execute its work packages within the cross-workstream gates in [DF-034 Section 26](34-adapter-integration-and-execution-plan.md#26-consolidated-session-execution-plan) and [the blueprint registry](BLUEPRINTS.md#9-consolidated-session-execution-gates). In particular:

- Complete the repository/dependency audit and shared adapter/request-response contracts before implementing transport backends.
- Complete the first-party Django-native API and prove parity before removing django-bolt.
- Keep the outbound HTTPX/Rust client and inbound Rust ASGI server as independent deliverables.
- Preserve the Django-only install and standard Python ASGI deployment.
- Run matched client and server benchmarks separately; do not infer application-wide speedups from transport-only measurements.

The HTTP workstream is not complete until its own tests, package matrix, migration documentation and release gates pass. A completed document or a merged planning change is not implementation evidence.
