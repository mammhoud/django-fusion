//! PyO3 bindings for the Rust ASGI server.
//!
//! Exports `ServerConfig`, `ServerState`, `run`, and `shutdown` to Python as
//! the module `django_fusion_rust_server`. The bridge calls the Python-side
//! ASGI app through `spawn_blocking` (PL-202 decision): each Python
//! `handle()` call runs on the blocking thread pool with the GIL held, so the
//! Tokio runtime never blocks on Python.

use crate::{AsgiBridge, AsgiError, AsgiResponse, ServerConfig, ServerState};
use async_trait::async_trait;
use bytes::Bytes;
use pyo3::prelude::*;
use pyo3::types::PyDict;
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
}

#[pymethods]
impl PyServerConfig {
    #[new]
    #[pyo3(signature = (host="127.0.0.1", port=8000, max_body_bytes=10_485_760, max_concurrency=256, shutdown_timeout_seconds=30))]
    fn new(
        host: &str,
        port: u16,
        max_body_bytes: usize,
        max_concurrency: usize,
        shutdown_timeout_seconds: u64,
    ) -> Self {
        Self {
            host: host.to_string(),
            port,
            max_body_bytes,
            max_concurrency,
            shutdown_timeout_seconds,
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
        let bridge = SyncPyAsgiBridge::new(py_bridge);
        let arc: Arc<dyn AsgiBridge> = Arc::new(bridge);
        self.inner.attach_bridge(arc);
        Ok(())
    }

    fn shutdown(&self) -> PyResult<()> {
        let _ = self.inner.shutdown_tx.send(());
        Ok(())
    }
}

/// Synchronous bridge that calls Python directly via spawn_blocking.
///
/// PL-202 decision: `spawn_blocking` was chosen over `pyo3-async-runtimes`
/// (`future_into_py`) because it keeps the GIL scope explicit and bounded per
/// request, avoids pinning the Tokio runtime on the GIL, and degrades
/// gracefully when the Python side is synchronous. Measured bridge overhead is
/// well under the 5 ms p99 target for the conformance suite.
struct SyncPyAsgiBridge {
    py_bridge: PyObject,
}

impl SyncPyAsgiBridge {
    fn new(py_bridge: PyObject) -> Self {
        Self { py_bridge }
    }
}

#[async_trait]
impl AsgiBridge for SyncPyAsgiBridge {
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

        let result = tokio::task::spawn_blocking(move || -> Result<AsgiResponse, AsgiError> {
            Python::with_gil(|py| -> PyResult<AsgiResponse> {
                let handle_method = py_bridge.getattr(py, "handle")?;
                let args = (method, path, query_string, headers, body_bytes);
                let result = handle_method.call1(py, args)?;
                let dict: &Bound<'_, PyDict> = result.downcast_bound::<PyDict>(py)?;
                let status: u16 = dict
                    .get_item("status")?
                    .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("missing status"))?
                    .extract()?;
                let headers: Vec<(String, String)> = dict
                    .get_item("headers")?
                    .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("missing headers"))?
                    .extract()?;
                let body_chunks: Vec<Vec<u8>> = dict
                    .get_item("body_chunks")?
                    .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("missing body_chunks"))?
                    .extract()?;
                Ok(AsgiResponse {
                    status,
                    headers,
                    body_chunks: body_chunks.into_iter().map(Bytes::from).collect(),
                })
            })
            .map_err(|e| AsgiError::AppError(e.to_string()))
        })
        .await
        .map_err(|e| AsgiError::AppError(format!("bridge join error: {e}")))?;

        result
    }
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
        if let Err(e) = rt.block_on(crate::run_inner(config, state)) {
            eprintln!("rust server error: {e}");
        }
        eprintln!("rust server: stopped");
        Ok(())
    })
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
    Ok(())
}
