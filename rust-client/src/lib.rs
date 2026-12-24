//! Optional Rust reqwest outbound client backend for django-fusion.
//!
//! Exposes a small API used by the Python adapter in
//! `django_fusion/core/http_client_rust.py`. The Python side owns the
//! `HttpBackend` protocol contract; this crate only performs the HTTP call.
//!
//! Key design: persistent Tokio runtime + pooled reqwest Client to avoid
//! per-request runtime/client creation overhead (measured 20 errors vs httpx 2
//! under 20-way concurrency in PL-184 performance report).
//!
//! Security:
//! - SSRF guard resolves DNS and rejects private/link-local/metadata targets
//!   before sending, unless disabled or the host is explicitly allow-listed.
//! - TLS verification is configurable (verify certs, verify hostname, custom
//!   CA bundle) per client configuration; the default pooled client is reused
//!   for the secure default configuration.

use futures_util::{Stream, StreamExt};
use once_cell::sync::Lazy;
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyDict};
use reqwest::Client as ReqwestClient;
use std::collections::HashMap;
use std::net::{IpAddr, Ipv4Addr, Ipv6Addr};
use std::pin::Pin;
use std::str::FromStr;
use std::sync::{Arc, Mutex};
use std::time::Duration;
use tokio::runtime::Runtime;
use url::Host;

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

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
struct ClientKey {
    verify_tls: bool,
    verify_hostname: bool,
    ca_bundle: Option<String>,
}

static CLIENTS: Lazy<Mutex<HashMap<ClientKey, ReqwestClient>>> =
    Lazy::new(|| Mutex::new(HashMap::new()));

fn build_client(key: &ClientKey) -> Result<ReqwestClient, String> {
    let mut builder = ReqwestClient::builder()
        .pool_max_idle_per_host(16)
        .pool_idle_timeout(Duration::from_secs(90))
        .tcp_keepalive(Duration::from_secs(60));
    if !key.verify_tls {
        builder = builder.danger_accept_invalid_certs(true);
    }
    if !key.verify_hostname {
        builder = builder.danger_accept_invalid_hostnames(true);
    }
    if let Some(path) = &key.ca_bundle {
        let pem = std::fs::read(path)
            .map_err(|e| format!("failed to read tls_ca_bundle '{path}': {e}"))?;
        let certs = reqwest::Certificate::from_pem_bundle(&pem)
            .map_err(|e| format!("invalid tls_ca_bundle '{path}': {e}"))?;
        if certs.is_empty() {
            return Err(format!("tls_ca_bundle '{path}' contains no certificates"));
        }
        for cert in certs {
            builder = builder.add_root_certificate(cert);
        }
    }
    builder
        .build()
        .map_err(|e| format!("failed to build reqwest client: {e}"))
}

fn client_for(
    verify_tls: bool,
    verify_hostname: bool,
    ca_bundle: Option<String>,
) -> Result<ReqwestClient, String> {
    // Fast path: the secure default reuses the global pooled client.
    if verify_tls && verify_hostname && ca_bundle.is_none() {
        return Ok(HTTP_CLIENT.clone());
    }
    let key = ClientKey {
        verify_tls,
        verify_hostname,
        ca_bundle,
    };
    let mut cache = CLIENTS.lock().unwrap();
    if let Some(existing) = cache.get(&key) {
        return Ok(existing.clone());
    }
    let client = build_client(&key)?;
    cache.insert(key, client.clone());
    Ok(client)
}

/// Whether a host is allowed by the explicit `allowed_hosts` allow-list.
/// Supports exact hostnames (case-insensitive) and a leading wildcard
/// (`*.example.com` matches `api.example.com` but not `example.com`).
fn host_allowed(host: &str, allowed_hosts: Option<&[String]>) -> bool {
    let Some(hosts) = allowed_hosts else {
        return false;
    };
    let host_lower = host.trim_end_matches('.').to_ascii_lowercase();
    for entry in hosts {
        let pattern = entry.trim().trim_end_matches('.').to_ascii_lowercase();
        if pattern.is_empty() {
            continue;
        }
        if let Some(suffix) = pattern.strip_prefix("*.") {
            if host_lower.ends_with(suffix)
                && host_lower.len() > suffix.len()
                && host_lower.as_bytes()[host_lower.len() - suffix.len() - 1] == b'.'
            {
                return true;
            }
        } else if host_lower == pattern {
            return true;
        }
    }
    false
}

fn is_metadata_host(host: &str) -> bool {
    matches!(
        host.trim_end_matches('.').to_ascii_lowercase().as_str(),
        "metadata.google.internal" | "metadata" | "instance-data"
    )
}

fn is_metadata_ip(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(v4) => v4 == Ipv4Addr::new(169, 254, 169, 254),
        IpAddr::V6(v6) => {
            // AWS IMDS IPv6 endpoint (fd00:ec2::254).
            v6 == Ipv6Addr::new(0xfd00, 0x0ec2, 0, 0, 0, 0, 0, 0x0254)
        }
    }
}

fn is_private_ipv4(v4: Ipv4Addr) -> bool {
    let o = v4.octets();
    // RFC 1918, loopback, link-local, unspecified, CGNAT, and broadcast/reserved.
    o[0] == 10
        || (o[0] == 172 && (16..=31).contains(&o[1]))
        || (o[0] == 192 && o[1] == 168)
        || o[0] == 127
        || (o[0] == 169 && o[1] == 254)
        || o[0] == 0
        || (o[0] == 100 && (64..=127).contains(&o[1]))
        || o[0] >= 224
}

fn is_private_ipv6(v6: Ipv6Addr) -> bool {
    if let Some(v4) = v6.to_ipv4_mapped() {
        return is_private_ipv4(v4);
    }
    let seg = v6.segments();
    v6 == Ipv6Addr::LOCALHOST
        || v6 == Ipv6Addr::UNSPECIFIED
        || (seg[0] & 0xfe00) == 0xfc00 // fc00::/7 unique local
        || (seg[0] & 0xffc0) == 0xfe80 // fe80::/10 link-local
}

fn is_private_ip(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(v4) => is_private_ipv4(v4),
        IpAddr::V6(v6) => is_private_ipv6(v6),
    }
}

#[derive(Clone)]
struct SecurityConfig {
    block_private_ips: bool,
    block_metadata_endpoints: bool,
    allowed_hosts: Vec<String>,
}

impl SecurityConfig {
    fn new(
        block_private_ips: bool,
        block_metadata_endpoints: bool,
        allowed_hosts: Option<Vec<String>>,
    ) -> Self {
        Self {
            block_private_ips,
            block_metadata_endpoints,
            allowed_hosts: allowed_hosts.unwrap_or_default(),
        }
    }
}

/// Synchronous validation for literal hosts/metadata names and malformed URLs.
/// DNS-dependent checks happen in `check_url_security_async`.
fn validate_url_sync(url_str: &str, security: &SecurityConfig) -> Result<url::Url, String> {
    let url = url::Url::parse(url_str).map_err(|e| format!("invalid URL: {e}"))?;
    match url.scheme() {
        "http" | "https" => {}
        other => return Err(format!("unsupported URL scheme: {other}")),
    }
    let host = url
        .host_str()
        .ok_or_else(|| "invalid URL: missing host".to_string())?;
    if host.is_empty() {
        return Err("invalid URL: missing host".to_string());
    }
    let host_unbracketed = host.trim_start_matches('[').trim_end_matches(']');
    let allowed = host_allowed(host_unbracketed, Some(&security.allowed_hosts));
    if allowed {
        return Ok(url);
    }
    if security.block_metadata_endpoints && is_metadata_host(host_unbracketed) {
        return Err(format!(
            "SSRF protection: access to metadata endpoint '{host_unbracketed}' is blocked"
        ));
    }
    if let Ok(ip) = IpAddr::from_str(host_unbracketed) {
        if security.block_metadata_endpoints && is_metadata_ip(ip) {
            return Err(format!(
                "SSRF protection: access to metadata IP '{ip}' is blocked"
            ));
        }
        if security.block_private_ips && is_private_ip(ip) {
            return Err(format!(
                "SSRF protection: access to private IP '{ip}' is blocked"
            ));
        }
    }
    Ok(url)
}

async fn resolve_host_ips(host: Host<&str>, port: u16) -> Result<Vec<IpAddr>, String> {
    match host {
        Host::Ipv4(v4) => Ok(vec![IpAddr::V4(v4)]),
        Host::Ipv6(v6) => Ok(vec![IpAddr::V6(v6)]),
        Host::Domain(domain) => {
            let addrs = tokio::net::lookup_host((domain, port))
                .await
                .map_err(|e| format!("SSRF protection: DNS resolution failed for '{domain}': {e}"))?;
            let ips: Vec<IpAddr> = addrs.map(|addr| addr.ip()).collect();
            if ips.is_empty() {
                return Err(format!(
                    "SSRF protection: DNS resolution returned no addresses for '{domain}'"
                ));
            }
            Ok(ips)
        }
    }
}

/// Validate URL including DNS resolution. Returns the parsed URL on success.
async fn check_url_security(url_str: &str, security: &SecurityConfig) -> Result<(), String> {
    let url = validate_url_sync(url_str, security)?;
    let host_str = url
        .host_str()
        .ok_or_else(|| "invalid URL: missing host".to_string())?;
    let host_unbracketed = host_str.trim_start_matches('[').trim_end_matches(']');
    if host_allowed(host_unbracketed, Some(&security.allowed_hosts)) {
        return Ok(());
    }
    if !security.block_private_ips && !security.block_metadata_endpoints {
        return Ok(());
    }
    let port = url.port_or_known_default().unwrap_or(80);
    let host = url
        .host()
        .ok_or_else(|| "invalid URL: missing host".to_string())?;
    let ips = resolve_host_ips(host, port).await?;
    for ip in ips {
        if security.block_metadata_endpoints && is_metadata_ip(ip) {
            return Err(format!(
                "SSRF protection: host '{host_unbracketed}' resolves to metadata IP '{ip}', blocked"
            ));
        }
        if security.block_private_ips && is_private_ip(ip) {
            return Err(format!(
                "SSRF protection: host '{host_unbracketed}' resolves to private IP '{ip}', blocked"
            ));
        }
    }
    Ok(())
}

fn method_builder(client: &ReqwestClient, method: &str, url: &str) -> Result<reqwest::RequestBuilder, String> {
    match method {
        "GET" => Ok(client.get(url)),
        "POST" => Ok(client.post(url)),
        "PUT" => Ok(client.put(url)),
        "PATCH" => Ok(client.patch(url)),
        "DELETE" => Ok(client.delete(url)),
        "HEAD" => Ok(client.head(url)),
        other => Err(format!("unsupported method: {other}")),
    }
}

fn apply_request_options(
    mut builder: reqwest::RequestBuilder,
    timeout: Duration,
    headers: Option<HashMap<String, String>>,
    body: Option<Vec<u8>>,
) -> reqwest::RequestBuilder {
    builder = builder.timeout(timeout);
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
    if let Some(b) = body {
        builder = builder.body(b);
    }
    builder
}

fn error_chain(e: &reqwest::Error) -> String {
    let mut msg = format!("request failed: {e}");
    let mut source = std::error::Error::source(e);
    while let Some(err) = source {
        msg.push_str(&format!(" <- {err}"));
        source = err.source();
    }
    msg
}

/// Result of one outbound request: (status_code, headers, body_bytes).
#[pyfunction]
#[pyo3(signature = (
    method,
    url,
    timeout_seconds,
    body = None,
    headers = None,
    verify_tls = true,
    block_private_ips = true,
    block_metadata_endpoints = true,
    allowed_hosts = None,
    verify_tls_hostname = true,
    tls_ca_bundle = None,
))]
fn request(
    py: Python<'_>,
    method: &str,
    url: &str,
    timeout_seconds: f64,
    body: Option<&[u8]>,
    headers: Option<HashMap<String, String>>,
    verify_tls: bool,
    block_private_ips: bool,
    block_metadata_endpoints: bool,
    allowed_hosts: Option<Vec<String>>,
    verify_tls_hostname: bool,
    tls_ca_bundle: Option<String>,
) -> PyResult<(u16, Vec<(String, String)>, Vec<u8>)> {
    // Own every borrowed value so the blocking call can run with the GIL
    // released. Holding the GIL across `block_on` starves the tokio worker
    // threads and makes requests time out.
    let method = method.to_uppercase();
    let url = url.to_string();
    let owned_body: Option<Vec<u8>> = body.map(|b| b.to_vec());
    let owned_headers = headers;
    let security = SecurityConfig::new(
        block_private_ips,
        block_metadata_endpoints,
        allowed_hosts,
    );

    let result = py.allow_threads(move || -> Result<(u16, Vec<(String, String)>, Vec<u8>), String> {
        let timeout = Duration::from_secs_f64(timeout_seconds.max(0.001));

        RUNTIME.block_on(async {
            check_url_security(&url, &security).await?;
            let client = client_for(verify_tls, verify_tls_hostname, tls_ca_bundle)?;
            let builder = method_builder(&client, &method, &url)?;
            let builder = apply_request_options(builder, timeout, owned_headers, owned_body);

            let response = builder.send().await.map_err(|e| error_chain(&e))?;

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

type ByteStream = Pin<Box<dyn Stream<Item = reqwest::Result<bytes::Bytes>> + Send>>;

struct StreamConfig {
    method: String,
    url: String,
    timeout_seconds: f64,
    body: Option<Vec<u8>>,
    headers: Option<HashMap<String, String>>,
    verify_tls: bool,
    verify_tls_hostname: bool,
    tls_ca_bundle: Option<String>,
    security: SecurityConfig,
}

enum StreamState {
    New(StreamConfig),
    Streaming(ByteStream),
    Busy,
    Done,
    Failed(String),
}

/// Python async iterator yielding response body chunks from `reqwest::Response::bytes_stream()`.
#[pyclass(name = "StreamRequest")]
struct PyStreamRequest {
    state: Arc<Mutex<StreamState>>,
}

#[pymethods]
impl PyStreamRequest {
    fn __aiter__(slf: PyRef<'_, Self>) -> PyRef<'_, Self> {
        slf
    }

    fn __anext__<'a>(&self, py: Python<'a>) -> PyResult<Bound<'a, PyAny>> {
        let state = Arc::clone(&self.state);
        pyo3_async_runtimes::tokio::future_into_py::<_, PyObject>(py, async move {
            // Take the current state while awaiting without holding the lock.
            let current = {
                let mut guard = state.lock().unwrap();
                std::mem::replace(&mut *guard, StreamState::Busy)
            };
            let mut stream: ByteStream = match current {
                StreamState::Streaming(stream) => stream,
                StreamState::New(cfg) => {
                    let timeout = Duration::from_secs_f64(cfg.timeout_seconds.max(0.001));
                    let result = async {
                        check_url_security(&cfg.url, &cfg.security).await?;
                        let client = client_for(
                            cfg.verify_tls,
                            cfg.verify_tls_hostname,
                            cfg.tls_ca_bundle.clone(),
                        )?;
                        let builder = method_builder(&client, &cfg.method, &cfg.url)?;
                        let builder = apply_request_options(
                            builder,
                            timeout,
                            cfg.headers.clone(),
                            cfg.body.clone(),
                        );
                        let response = builder.send().await.map_err(|e| error_chain(&e))?;
                        Ok::<ByteStream, String>(Box::pin(response.bytes_stream()))
                    }
                    .await;
                    match result {
                        Ok(stream) => stream,
                        Err(message) => {
                            let mut guard = state.lock().unwrap();
                            *guard = StreamState::Failed(message.clone());
                            return Err(pyo3::exceptions::PyIOError::new_err(message));
                        }
                    }
                }
                StreamState::Failed(message) => {
                    let mut guard = state.lock().unwrap();
                    *guard = StreamState::Failed(message.clone());
                    return Err(pyo3::exceptions::PyIOError::new_err(message));
                }
                StreamState::Done => {
                    return Err(pyo3::exceptions::PyStopAsyncIteration::new_err(()));
                }
                StreamState::Busy => {
                    let mut guard = state.lock().unwrap();
                    *guard = StreamState::Busy;
                    return Err(pyo3::exceptions::PyRuntimeError::new_err(
                        "stream is already being polled",
                    ));
                }
            };

            let next = stream.next().await;
            let mut guard = state.lock().unwrap();
            let still_active = matches!(*guard, StreamState::Busy);
            match next {
                Some(Ok(bytes)) => {
                    if still_active {
                        *guard = StreamState::Streaming(stream);
                    }
                    drop(guard);
                    Python::with_gil(|py| Ok(PyBytes::new_bound(py, &bytes).into()))
                }
                Some(Err(e)) => {
                    let message = format!("read body: {e}");
                    if still_active {
                        *guard = StreamState::Failed(message.clone());
                    }
                    drop(guard);
                    Err(pyo3::exceptions::PyIOError::new_err(message))
                }
                None => {
                    if still_active {
                        *guard = StreamState::Done;
                    }
                    drop(guard);
                    Err(pyo3::exceptions::PyStopAsyncIteration::new_err(()))
                }
            }
        })
    }

    /// Drop the underlying response stream and mark the iterator exhausted.
    fn close(&self) {
        let mut guard = self.state.lock().unwrap();
        *guard = StreamState::Done;
    }
}

#[pyfunction]
#[pyo3(signature = (
    method,
    url,
    timeout_seconds,
    body = None,
    headers = None,
    verify_tls = true,
    block_private_ips = true,
    block_metadata_endpoints = true,
    allowed_hosts = None,
    verify_tls_hostname = true,
    tls_ca_bundle = None,
))]
fn stream_request(
    method: &str,
    url: &str,
    timeout_seconds: f64,
    body: Option<&[u8]>,
    headers: Option<HashMap<String, String>>,
    verify_tls: bool,
    block_private_ips: bool,
    block_metadata_endpoints: bool,
    allowed_hosts: Option<Vec<String>>,
    verify_tls_hostname: bool,
    tls_ca_bundle: Option<String>,
) -> PyResult<PyStreamRequest> {
    let config = StreamConfig {
        method: method.to_uppercase(),
        url: url.to_string(),
        timeout_seconds,
        body: body.map(|b| b.to_vec()),
        headers,
        verify_tls,
        verify_tls_hostname,
        tls_ca_bundle,
        security: SecurityConfig::new(block_private_ips, block_metadata_endpoints, allowed_hosts),
    };
    Ok(PyStreamRequest {
        state: Arc::new(Mutex::new(StreamState::New(config))),
    })
}

/// Health probe used by the Python contract tests to confirm the module loaded.
#[pyfunction]
fn ping() -> PyResult<&'static str> {
    Ok("pong")
}

/// Expose parsed security helpers to Python tests as a small diagnostic surface.
#[pyfunction]
fn classify_ip(ip: &str) -> PyResult<PyObject> {
    Python::with_gil(|py| {
        let parsed = IpAddr::from_str(ip)
            .map_err(|e| pyo3::exceptions::PyValueError::new_err(format!("invalid IP: {e}")))?;
        let dict = PyDict::new_bound(py);
        dict.set_item("private", is_private_ip(parsed))?;
        dict.set_item("metadata", is_metadata_ip(parsed))?;
        Ok(dict.into())
    })
}

#[pymodule]
fn django_fusion_rust_client(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(request, m)?)?;
    m.add_function(wrap_pyfunction!(stream_request, m)?)?;
    m.add_function(wrap_pyfunction!(ping, m)?)?;
    m.add_function(wrap_pyfunction!(classify_ip, m)?)?;
    m.add_class::<PyStreamRequest>()?;
    m.add("__version__", "0.2.0")?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn private_cidrs_are_blocked() {
        for ip in [
            "10.0.0.1",
            "10.255.255.255",
            "172.16.0.1",
            "172.31.255.255",
            "192.168.0.1",
            "192.168.255.255",
            "127.0.0.1",
            "169.254.1.1",
            "::1",
            "fe80::1",
            "fc00::1",
            "fd00::1",
            "::ffff:127.0.0.1",
        ] {
            assert!(is_private_ip(IpAddr::from_str(ip).unwrap()), "{ip} should be private");
        }
    }

    #[test]
    fn public_ips_are_not_private() {
        for ip in ["8.8.8.8", "1.1.1.1", "93.184.216.34", "2606:4700:4700::1111"] {
            assert!(!is_private_ip(IpAddr::from_str(ip).unwrap()), "{ip} should be public");
        }
    }

    #[test]
    fn metadata_ips_and_hosts_are_detected() {
        assert!(is_metadata_ip(IpAddr::from_str("169.254.169.254").unwrap()));
        assert!(is_metadata_ip(IpAddr::from_str("fd00:ec2::254").unwrap()));
        assert!(!is_metadata_ip(IpAddr::from_str("169.254.1.1").unwrap()));
        assert!(is_metadata_host("metadata.google.internal"));
        assert!(is_metadata_host("METADATA"));
        assert!(is_metadata_host("instance-data"));
        assert!(!is_metadata_host("example.com"));
    }

    #[test]
    fn allowed_hosts_exact_and_wildcard() {
        let allowed = vec!["localhost".to_string(), "*.internal.test".to_string()];
        assert!(host_allowed("localhost", Some(&allowed)));
        assert!(host_allowed("api.internal.test", Some(&allowed)));
        assert!(!host_allowed("internal.test", Some(&allowed)));
        assert!(!host_allowed("evil.internal.test", Some(&vec!["*.test".to_string()])) == false);
        assert!(!host_allowed("example.com", Some(&allowed)));
        assert!(!host_allowed("localhost", None));
    }

    #[test]
    fn sync_validation_blocks_literals_and_metadata() {
        let sec = SecurityConfig::new(true, true, None);
        assert!(validate_url_sync("http://10.0.0.1/", &sec).is_err());
        assert!(validate_url_sync("http://169.254.169.254/latest/meta-data", &sec).is_err());
        assert!(validate_url_sync("http://metadata.google.internal/", &sec).is_err());
        assert!(validate_url_sync("http://[::1]:8080/", &sec).is_err());
        assert!(validate_url_sync("http://8.8.8.8/", &sec).is_ok());
        assert!(validate_url_sync("not-a-url", &sec).is_err());
        assert!(validate_url_sync("http://[::1/", &sec).is_err());
        assert!(validate_url_sync("file:///etc/passwd", &sec).is_err());
    }

    #[test]
    fn sync_validation_respects_toggles_and_allowlist() {
        let off = SecurityConfig::new(false, false, None);
        assert!(validate_url_sync("http://10.0.0.1/", &off).is_ok());
        assert!(validate_url_sync("http://169.254.169.254/", &off).is_ok());

        let metadata_only = SecurityConfig::new(false, true, None);
        assert!(validate_url_sync("http://10.0.0.1/", &metadata_only).is_ok());
        assert!(validate_url_sync("http://169.254.169.254/", &metadata_only).is_err());

        let allowed = SecurityConfig::new(true, true, Some(vec!["127.0.0.1".to_string()]));
        assert!(validate_url_sync("http://127.0.0.1:8080/", &allowed).is_ok());
    }
}
