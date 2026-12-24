//! PyO3 bindings for the Rust ASGI server.
//!
//! Exports `ServerConfig`, `ServerState`, `run`, and `shutdown` to Python as
//! the module `django_fusion_rust_server`. The bridge calls the Python-side
//! ASGI app through `spawn_blocking` (PL-202 decision): each Python
//! `handle()` call runs on the blocking thread pool with the GIL held, so the
//! Tokio runtime never blocks on Python.

use crate::{AsgiBridge, AsgiError, AsgiResponse, ServerConfig, ServerState, ResponseCache};
use async_trait::async_trait;
use bytes::Bytes;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyModule};
use std::pin::Pin;
use std::sync::Arc;

/// Python-facing ServerConfig.
#[pyclass(name = "ServerConfig")]
#[derive(Debug, Clone)]
pub struct PyServerConfig {
    #[pyo3(get, set)]
    pub host: String,
    #[pyo3(get, set)]
    pub port: u16,
    #[pyo3(get, set)]
    pub max_body_bytes: usize,
    #[pyo3(get, set)]
    pub max_concurrency: usize,
    #[pyo3(get, set)]
    pub shutdown_timeout_seconds: u64,
    // New fields for HTTP/2 and cache
    #[pyo3(get, set)]
    pub http2: bool,
    #[pyo3(get, set)]
    pub tls_cert_path: Option<String>,
    #[pyo3(get, set)]
    pub tls_key_path: Option<String>,
    #[pyo3(get, set)]
    pub cache_ttl_seconds: u64,
    #[pyo3(get, set)]
    pub cache_max_entries: usize,
    // WebSocket (M2) - off by default
    #[pyo3(get, set)]
    pub websocket: bool,
}

#[pymethods]
impl PyServerConfig {
    #[new]
    #[pyo3(signature = (
        host="127.0.0.1",
        port=8000,
        max_body_bytes=10_485_760,
        max_concurrency=256,
        shutdown_timeout_seconds=30,
        http2=false,
        tls_cert_path=None,
        tls_key_path=None,
        cache_ttl_seconds=60,
        cache_max_entries=1000,
        websocket=false,
    ))]
    fn new(
        host: &str,
        port: u16,
        max_body_bytes: usize,
        max_concurrency: usize,
        shutdown_timeout_seconds: u64,
        http2: bool,
        tls_cert_path: Option<String>,
        tls_key_path: Option<String>,
        cache_ttl_seconds: u64,
        cache_max_entries: usize,
        websocket: bool,
    ) -> Self {
        Self {
            host: host.to_string(),
            port,
            max_body_bytes,
            max_concurrency,
            shutdown_timeout_seconds,
            http2,
            tls_cert_path,
            tls_key_path,
            cache_ttl_seconds,
            cache_max_entries,
            websocket,
        }
    }
}

/// Internal conversion to the Rust-side config.
impl PyServerConfig {
    pub fn to_rust(&self) -> ServerConfig {
        ServerConfig {
            max_body_bytes: self.max_body_bytes,
            max_concurrency: self.max_concurrency,
            shutdown_timeout: std::time::Duration::from_secs(self.shutdown_timeout_seconds),
            bind: format!("{}:{}", self.host, self.port).parse().expect("valid bind address"),
            http2: self.http2,
            tls_cert_path: self.tls_cert_path.clone(),
            tls_key_path: self.tls_key_path.clone(),
            cache_ttl_seconds: self.cache_ttl_seconds,
            cache_max_entries: self.cache_max_entries,
            websocket: self.websocket,
        }
    }
}

/// Python-facing ServerState.
#[pyclass(name = "ServerState")]
#[derive(Clone)]
pub struct PyServerState {
    pub inner: Arc<ServerState>,
}

#[pymethods]
impl PyServerState {
    #[new]
    fn new(config: &PyServerConfig) -> Self {
        Self {
            inner: Arc::new(ServerState::new(&config.to_rust())),
        }
    }

    fn attach_bridge(&self, py_bridge: PyObject) -> PyResult<()> {
        let bridge = AsyncPyAsgiBridge::new(py_bridge);
        let arc: Arc<dyn AsgiBridge> = Arc::new(bridge);
        self.inner.attach_bridge(arc);
        Ok(())
    }

    fn attach_ws_bridge(&self, py_bridge: PyObject) -> PyResult<()> {
        #[cfg(feature = "websocket")]
        return self.attach_ws_bridge_impl(py_bridge);
        
        #[cfg(not(feature = "websocket"))]
        {
            Err(pyo3::exceptions::PyNotImplementedError::new_err(
                "WebSocket support not enabled. Reinstall with the 'websocket' feature."
            ))
        }
    }

    #[cfg(feature = "websocket")]
    fn attach_ws_bridge_impl(&self, py_bridge: PyObject) -> PyResult<()> {
        let bridge = AsyncPyWebSocketBridge::new(py_bridge);
        let arc: Arc<dyn crate::WebSocketBridge> = Arc::new(bridge);
        self.inner.attach_ws_bridge(arc);
        Ok(())
    }

    fn shutdown(&self) -> PyResult<()> {
        let _ = self.inner.shutdown_tx.send(());
        Ok(())
    }
}

/// Async bridge that uses pyo3_async_runtimes to run Python async handlers
/// directly on the Tokio runtime (PL-001 decision).
///
/// This allows Python ASGI apps to stream responses by running async handlers
/// on the Tokio thread with the GIL held via future_into_py.
struct AsyncPyAsgiBridge {
    py_bridge: PyObject,
}

impl AsyncPyAsgiBridge {
    fn new(py_bridge: PyObject) -> Self {
        Self { py_bridge }
    }
}

#[async_trait]
impl AsgiBridge for AsyncPyAsgiBridge {
    async fn handle(
        &self,
        method: String,
        path: String,
        query_string: String,
        headers: Vec<(String, String)>,
        body: Bytes,
    ) -> Result<AsgiResponse, AsgiError> {
        let py_bridge = Python::with_gil(|py| self.py_bridge.clone_ref(py));
        let body_bytes = body.to_vec();

        // Use pyo3_async_runtimes::tokio::run to run the Python async handler on the Python event loop
        // run() returns PyResult<T> directly, avoiding lifetime issues with future_into_py
        let any = Python::with_gil(|py| {
            pyo3_async_runtimes::tokio::run(py, async move {
                Python::with_gil(|py| -> PyResult<PyObject> {
                    let handle_method = py_bridge.bind(py).getattr("handle")?;
                    let args = (method, path, query_string, headers, body_bytes);
                    let result = handle_method.call1(args)?;

                    if result.get_type().name()? == "coroutine" {
                        let asyncio = py.import_bound("asyncio")?;
                        let awaited = asyncio.call_method1("run", (result,))?;
                        let dict = awaited.downcast_into::<pyo3::types::PyDict>()?;
                        Ok(dict.to_object(py))
                    } else {
                        let dict = result.downcast_into::<pyo3::types::PyDict>()?;
                        Ok(dict.to_object(py))
                    }
                }).map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
            })
        }).map_err(|e| AsgiError::AppError(e.to_string()))?;

        // Downcast to PyDict and extract AsgiResponse
        let response = Python::with_gil(|py| -> PyResult<AsgiResponse> {
            let any_bound = any.bind(py);
            let dict = any_bound.downcast::<pyo3::types::PyDict>()?;
            extract_response(dict)
        }).map_err(|e| AsgiError::AppError(e.to_string()))?;
        Ok(response)
    }
}

fn extract_response(dict: &Bound<'_, pyo3::types::PyDict>) -> PyResult<AsgiResponse> {
    let status = dict
        .get_item("status")?
        .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("missing status"))?
        .extract()?;
    let headers = dict
        .get_item("headers")?
        .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("missing headers"))?
        .extract::<Vec<(String, String)>>()?;
    let body_chunks = dict
        .get_item("body_chunks")?
        .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("missing body_chunks"))?
        .extract::<Vec<Vec<u8>>>()?;
    Ok(AsgiResponse {
        status,
        headers,
        body_chunks: body_chunks.into_iter().map(Bytes::from).collect(),
    })
}

/// WebSocket bridge that awaits Python coroutines directly via pyo3-async-runtimes (PL-001 decision).
#[cfg(feature = "websocket")]
struct AsyncPyWebSocketBridge {
    py_bridge: PyObject,
}

#[cfg(feature = "websocket")]
impl AsyncPyWebSocketBridge {
    fn new(py_bridge: PyObject) -> Self {
        Self { py_bridge }
    }
}

#[cfg(feature = "websocket")]
#[async_trait]
impl crate::WebSocketBridge for AsyncPyWebSocketBridge {
    async fn handle(
        &self,
        event: crate::WebSocketEvent,
    ) -> Result<crate::WebSocketResponse, crate::AsgiError> {
        let py_bridge = Python::with_gil(|py| self.py_bridge.clone_ref(py));

        // Convert event to dict
        let event_dict = Python::with_gil(|py| -> PyResult<pyo3::Py<pyo3::types::PyDict>> {
            let dict = pyo3::types::PyDict::new_bound(py);
            match event {
                crate::WebSocketEvent::Connect { path, query_string, headers } => {
                    dict.set_item("type", "connect")?;
                    dict.set_item("path", path)?;
                    dict.set_item("query_string", query_string)?;
                    dict.set_item("headers", headers)?;
                }
                crate::WebSocketEvent::Receive { text, bytes } => {
                    dict.set_item("type", "receive")?;
                    if let Some(t) = text {
                        dict.set_item("text", t)?;
                    }
                    if let Some(b) = bytes {
                        dict.set_item("bytes", b)?;
                    }
                }
                crate::WebSocketEvent::Disconnect { code } => {
                    dict.set_item("type", "disconnect")?;
                    dict.set_item("code", code)?;
                }
            }
            Ok(dict.unbind())
        }).map_err(|e| crate::AsgiError::AppError(e.to_string()))?;

        // Use pyo3_async_runtimes::tokio::run to run the Python async handler on the Python event loop
        let event_dict_py = event_dict;
        let any = Python::with_gil(|py| {
            pyo3_async_runtimes::tokio::run(py, async move {
                Python::with_gil(|py| -> PyResult<PyObject> {
                    let handle_method = py_bridge.bind(py).getattr("handle")?;
                    let result = handle_method.call1((event_dict_py.bind(py),))?;

                    // Check if result is a coroutine
                    if result.get_type().name()? == "coroutine" {
                        let asyncio = py.import_bound("asyncio")?;
                        let awaited = asyncio.call_method1("run", (result,))?;
                        let dict = awaited.downcast_into::<pyo3::types::PyDict>()?;
                        Ok(dict.to_object(py))
                    } else {
                        let dict = result.downcast_into::<pyo3::types::PyDict>()?;
                        Ok(dict.to_object(py))
                    }
                }).map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e.to_string()))
            })
        }).map_err(|e| crate::AsgiError::AppError(e.to_string()))?;

        // Downcast to PyDict and extract WebSocketResponse
        let response = Python::with_gil(|py| -> PyResult<crate::WebSocketResponse> {
            let any_bound = any.bind(py);
            let dict = any_bound.downcast::<pyo3::types::PyDict>()?;
            extract_ws_response(dict)
        }).map_err(|e| crate::AsgiError::AppError(e.to_string()))?;
        Ok(response)
    }
}

fn extract_ws_response(dict: &Bound<'_, pyo3::types::PyDict>) -> PyResult<crate::WebSocketResponse> {
    let close = dict
        .get_item("close")?
        .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("missing close"))?
        .extract()?;
    let close_code = dict
        .get_item("close_code")?
        .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("missing close_code"))?
        .extract()?;
    let text = dict
        .get_item("text")?
        .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("missing text"))?
        .extract()?;
    let bytes = dict
        .get_item("bytes")?
        .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("missing bytes"))?
        .extract()?;
    Ok(crate::WebSocketResponse {
        close,
        close_code,
        text,
        bytes,
    })
}

/// Runs the server on a dedicated Tokio runtime and blocks the calling thread.
/// Called from Python as `rust.run(config, state)`.
///
/// The GIL is released for the duration of the call (`allow_threads`), so the
/// Python thread is not blocked while the server runs. The Tokio multi-thread
/// runtime drives the HTTP server on its own worker threads.
#[pyfunction]
pub fn run(config: PyServerConfig, state: Py<PyServerState>, py: Python<'_>) -> PyResult<()> {
    let config = config.to_rust();
    let state = state.borrow(py).inner.clone();
    py.allow_threads(|| {
        let rt = tokio::runtime::Builder::new_multi_thread()
            .enable_all()
            .build()
            .expect("Failed to create Tokio runtime");
        // Block until the server stops (graceful shutdown, OS signal, or
        // error) so the calling thread — and thus the Python process — can
        // exit cleanly. Returning here is what makes `ServerHandle.shutdown()`
        // and SIGTERM/SIGINT actually terminate the runtime.
        let result = rt.block_on(crate::run_inner(config, state));
        eprintln!("rust server run_inner result: {:?}", result);
        if let Err(e) = result {
            eprintln!("rust server error: {e}");
        }
        eprintln!("rust server: stopped");
        Ok(())
    })
}

/// Register routes from Django URL patterns (JSON array).
/// Each route: {"path": str, "methods": [str], "route_name": str}
/// Only static paths are inserted into the trie; dynamic paths are ignored.
#[pyfunction]
pub fn register_routes(state: Py<PyServerState>, routes_json: &str, py: Python<'_>) -> PyResult<bool> {
    let state = state.borrow(py).inner.clone();
    let routes: Vec<PyRoute> = serde_json::from_str(routes_json)
        .map_err(|e| pyo3::exceptions::PyValueError::new_err(format!("Invalid JSON: {e}")))?;
    
    let mut trie = state.route_trie.lock().unwrap();
    for route in routes {
        if route.methods.contains(&"GET".to_string()) || route.methods.contains(&"get".to_string()) {
            trie.insert(&route.path, &route.route_name);
        }
    }
    
    Ok(true)
}

#[derive(serde::Deserialize)]
struct PyRoute {
    path: String,
    methods: Vec<String>,
    route_name: String,
}

/// Set default cache TTL in seconds.
#[pyfunction]
pub fn cache_set_ttl(state: Py<PyServerState>, seconds: u64, py: Python<'_>) -> PyResult<()> {
    let state = state.borrow(py).inner.clone();
    let mut cache = state.response_cache.lock().unwrap();
    *cache = ResponseCache::new(cache.max_entries(), seconds);
    Ok(())
}

/// Set max cache entries (triggers eviction if over capacity).
#[pyfunction]
pub fn cache_set_max_entries(state: Py<PyServerState>, max_entries: usize, py: Python<'_>) -> PyResult<()> {
    let state = state.borrow(py).inner.clone();
    let mut cache = state.response_cache.lock().unwrap();
    *cache = ResponseCache::new(max_entries, cache.default_ttl_secs());
    Ok(())
}

/// Invalidate cache entries matching pattern (substring match on key).
/// Returns number of entries removed.
#[pyfunction]
pub fn cache_invalidate(state: Py<PyServerState>, pattern: &str, py: Python<'_>) -> PyResult<usize> {
    let state = state.borrow(py).inner.clone();
    let mut cache = state.response_cache.lock().unwrap();
    Ok(cache.invalidate(pattern))
}

/// Get cache statistics.
#[pyfunction]
pub fn cache_stats(state: Py<PyServerState>, py: Python<'_>) -> PyResult<PyObject> {
    let state = state.borrow(py).inner.clone();
    let stats = state.response_cache.lock().unwrap().stats();
    let dict = PyDict::new_bound(py);
    dict.set_item("entries", stats.entries)?;
    dict.set_item("hits", stats.hits)?;
    dict.set_item("misses", stats.misses)?;
    dict.set_item("evictions", stats.evictions)?;
    Ok(dict.to_object(py))
}

/// Snapshot of non-secret server metrics for the Python side (PL-207).
#[pyfunction]
pub fn get_metrics(state: Py<PyServerState>, py: Python<'_>) -> PyResult<PyObject> {
    let state = state.borrow(py).inner.clone();
    let uptime = state
        .started_at
        .elapsed()
        .unwrap_or(std::time::Duration::from_secs(0));
    let payload = pyo3::types::PyDict::new_bound(py);
    payload.set_item("active_connections", state.in_flight.load(std::sync::atomic::Ordering::Relaxed))?;
    payload.set_item(
        "requests_total",
        state.requests_total.load(std::sync::atomic::Ordering::Relaxed),
    )?;
    payload.set_item(
        "bytes_received",
        state.bytes_received.load(std::sync::atomic::Ordering::Relaxed),
    )?;
    payload.set_item(
        "bytes_sent",
        state.bytes_sent.load(std::sync::atomic::Ordering::Relaxed),
    )?;
    payload.set_item(
        "errors_total",
        state.errors_total.load(std::sync::atomic::Ordering::Relaxed),
    )?;
    payload.set_item("uptime_seconds", uptime.as_secs_f64())?;
    Ok(payload.to_object(py))
}

/// Exported Python classes and functions.
#[pymodule]
fn django_fusion_rust_server(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<PyServerConfig>()?;
    m.add_class::<PyServerState>()?;
    m.add_function(wrap_pyfunction!(run, m)?)?;
    m.add_function(wrap_pyfunction!(get_metrics, m)?)?;
    m.add_function(wrap_pyfunction!(register_routes, m)?)?;
    m.add_function(wrap_pyfunction!(cache_set_ttl, m)?)?;
    m.add_function(wrap_pyfunction!(cache_set_max_entries, m)?)?;
    m.add_function(wrap_pyfunction!(cache_invalidate, m)?)?;
    m.add_function(wrap_pyfunction!(cache_stats, m)?)?;
    Ok(())
}