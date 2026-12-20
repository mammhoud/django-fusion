//! Optional Rust reqwest outbound client backend for django-fusion.
//!
//! Exposes a small synchronous API used by the Python adapter in
//! `django_fusion/core/http_client_rust.py`. The Python side owns the
//! `HttpBackend` protocol contract; this crate only performs the HTTP call.

use pyo3::prelude::*;
use std::collections::HashMap;
use std::time::Duration;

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
    // Own every borrowed value so the blocking call can run with the GIL
    // released. Holding the GIL across ``block_on`` starves the tokio worker
    // threads and makes requests time out.
    let method = method.to_uppercase();
    let url = url.to_string();
    let owned_body: Option<Vec<u8>> = body.map(|b| b.to_vec());

    let result = py.allow_threads(move || -> Result<(u16, Vec<(String, String)>, Vec<u8>), String> {
        let rt = tokio::runtime::Runtime::new().map_err(|e| format!("tokio runtime: {e}"))?;
        let timeout = Duration::from_secs_f64(timeout_seconds.max(0.001));

        rt.block_on(async {
            let client = reqwest::Client::builder()
                .timeout(timeout)
                .tls_built_in_root_certs(verify_tls)
                .build()
                .map_err(|e| format!("client build: {e}"))?;

            let mut builder = match method.as_str() {
                "GET" => client.get(&url),
                "POST" => client.post(&url),
                "PUT" => client.put(&url),
                "PATCH" => client.patch(&url),
                "DELETE" => client.delete(&url),
                "HEAD" => client.head(&url),
                other => return Err(format!("unsupported method: {other}")),
            };

            if let Some(h) = headers {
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
