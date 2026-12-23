//! Optional Rust reqwest outbound client backend for django-fusion.
//!
//! Exposes a small synchronous API used by the Python adapter in
//! `django_fusion/core/http_client_rust.py`. The Python side owns the
//! `HttpBackend` protocol contract; this crate only performs the HTTP call.
//!
//! Key design: persistent Tokio runtime + pooled reqwest Client to avoid
//! per-request runtime/client creation overhead (measured 20 errors vs httpx 2
//! under 20-way concurrency in PL-184 performance report).

use once_cell::sync::Lazy;
use pyo3::prelude::*;
use reqwest::Client as ReqwestClient;
use std::collections::HashMap;
use std::time::Duration;
use tokio::runtime::Runtime;

/// Global Tokio runtime — created once at module load.
/// This avoids the per-request runtime creation that caused high error rates.
static RUNTIME: Lazy<Runtime> = Lazy::new(|| {
    tokio::runtime::Builder::new_multi_thread()
        .enable_all()
        .build()
        .expect("Failed to create Tokio runtime for django_fusion_rust_client")
});

/// Global pooled reqwest client — reused across all requests.
/// Connection pooling, keep-alive, and TLS session reuse depend on this.
static HTTP_CLIENT: Lazy<ReqwestClient> = Lazy::new(|| {
    ReqwestClient::builder()
        .pool_max_idle_per_host(16)
        .pool_idle_timeout(Duration::from_secs(90))
        .tcp_keepalive(Duration::from_secs(60))
        .build()
        .expect("Failed to create pooled reqwest Client")
});

/// Result of one outbound request: (status_code, headers, body_bytes).
#[pyfunction]
#[pyo3(signature = (method, url, timeout_seconds, body = None, headers = None, verify_tls = true))]
fn request(
    py: Python<'_>,
    method: &str,
    url: &str,
    timeout_seconds: f64,
    body: Option<&[u8]>,
    headers: Option<HashMap<String, String>>,
    verify_tls: bool,
) -> PyResult<(u16, Vec<(String, String)>, Vec<u8>)> {
    // verify_tls is kept for API compatibility but the global pooled client
    // uses built-in root certs; per-request TLS config is not supported.
    let _ = verify_tls;
    // Own every borrowed value so the blocking call can run with the GIL
    // released. Holding the GIL across `block_on` starves the tokio worker
    // threads and makes requests time out.
    let method = method.to_uppercase();
    let url = url.to_string();
    let owned_body: Option<Vec<u8>> = body.map(|b| b.to_vec());
    let owned_headers = headers;

    let result = py.allow_threads(move || -> Result<(u16, Vec<(String, String)>, Vec<u8>), String> {
        let timeout = Duration::from_secs_f64(timeout_seconds.max(0.001));

        RUNTIME.block_on(async {
            // Use the global pooled client with per-request timeout override
            let mut builder = match method.as_str() {
                "GET" => HTTP_CLIENT.get(&url),
                "POST" => HTTP_CLIENT.post(&url),
                "PUT" => HTTP_CLIENT.put(&url),
                "PATCH" => HTTP_CLIENT.patch(&url),
                "DELETE" => HTTP_CLIENT.delete(&url),
                "HEAD" => HTTP_CLIENT.head(&url),
                other => return Err(format!("unsupported method: {other}")),
            };

            builder = builder.timeout(timeout);

            if let Some(h) = owned_headers {
                let mut header_map = reqwest::header::HeaderMap::new();
                for (k, v) in h {
                    if let (Ok(name), Ok(value)) = (
                        reqwest::header::HeaderName::from_bytes(k.as_bytes()),
                        reqwest::header::HeaderValue::from_str(&v),
                    ) {
                        header_map.insert(name, value);
                    }
                }
                builder = builder.headers(header_map);
            }
            if let Some(b) = owned_body {
                builder = builder.body(b);
            }

            let response = builder.send().await.map_err(|e| {
                // Surface the full error chain so the Python side can diagnose
                // connection/TLS/DNS failures instead of a generic message.
                let mut msg = format!("request failed: {e}");
                let mut source = std::error::Error::source(&e);
                while let Some(err) = source {
                    msg.push_str(&format!(" <- {err}"));
                    source = err.source();
                }
                msg
            })?;

            let status = response.status().as_u16();
            let header_pairs: Vec<(String, String)> = response
                .headers()
                .iter()
                .map(|(k, v)| (k.as_str().to_string(), v.to_str().unwrap_or("").to_string()))
                .collect();
            let bytes = response
                .bytes()
                .await
                .map_err(|e| format!("read body: {e}"))?
                .to_vec();

            Ok::<(u16, Vec<(String, String)>, Vec<u8>), String>((status, header_pairs, bytes))
        })
    });

    match result {
        Ok(value) => Ok(value),
        Err(message) => Err(pyo3::exceptions::PyIOError::new_err(message)),
    }
}

/// Health probe used by the Python contract tests to confirm the module loaded.
#[pyfunction]
fn ping() -> PyResult<&'static str> {
    Ok("pong")
}

#[pymodule]
fn django_fusion_rust_client(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(request, m)?)?;
    m.add_function(wrap_pyfunction!(ping, m)?)?;
    m.add("__version__", "0.1.0")?;
    Ok(())
}