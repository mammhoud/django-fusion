//! Optional Rust Hyper/Tokio ASGI server for django-fusion.
//!
//! This crate drives the Django ASGI application through a Python bridge over
//! HTTP/1.1. Django middleware, auth, sessions, CSRF, ORM and application
//! lifecycle stay in Python; this server only handles the HTTP transport and
//! ASGI scope/event plumbing.
//!
//! Conformance scope (HTTP/1.1 first): request/response cycle, body limits,
//! uploads, streaming, disconnect/cancellation, bounded concurrency and
//! graceful shutdown. WebSocket and HTTP/2 are intentionally gated behind
//! HTTP/1.1 conformance (see plan follow-up PL-211/PL-212).

mod server;
pub use server::{run_inner, HttpServer, RouteTrie, ResponseCache, CacheStats};

use async_trait::async_trait;
use bytes::Bytes;
use std::sync::Arc;
use std::time::Duration;

/// The ASGI bridge contract implemented on the Python side.
#[async_trait]
pub trait AsgiBridge: Send + Sync {
    async fn handle(
        &self,
        method: String,
        path: String,
        query_string: String,
        headers: Vec<(String, String)>,
        body: Bytes,
    ) -> Result<AsgiResponse, AsgiError>;
}

/// A decoded ASGI response ready for HTTP/1.1 serialisation.
#[derive(Debug, Clone)]
pub struct AsgiResponse {
    pub status: u16,
    pub headers: Vec<(String, String)>,
    pub body_chunks: Vec<Bytes>,
}

/// Errors surfaced by the bridge.
#[derive(Debug, Clone, thiserror::Error)]
pub enum AsgiError {
    #[error("Django ASGI app not attached")]
    AppNotAttached,
    #[error("ASGI app error: {0}")]
    AppError(String),
    #[error("client disconnected")]
    ClientDisconnected,
}

/// WebSocket ASGI event types (M2).
#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
#[serde(tag = "type")]
pub enum WebSocketEvent {
    Connect {
        path: String,
        query_string: String,
        headers: Vec<(String, String)>,
    },
    Receive {
        text: Option<String>,
        bytes: Option<Vec<u8>>,
    },
    Disconnect {
        code: u16,
    },
}

/// WebSocket ASGI response from Python.
#[derive(Debug, Clone)]
pub struct WebSocketResponse {
    pub close: bool,
    pub close_code: Option<u16>,
    pub text: Option<String>,
    pub bytes: Option<Vec<u8>>,
}

/// WebSocket bridge contract implemented on the Python side.
#[cfg(feature = "websocket")]
#[async_trait]
pub trait WebSocketBridge: Send + Sync {
    async fn handle(
        &self,
        event: WebSocketEvent,
    ) -> Result<WebSocketResponse, AsgiError>;
}

/// Implement AsgiBridge for Box<dyn AsgiBridge> to allow dynamic dispatch.
#[async_trait]
impl AsgiBridge for Box<dyn AsgiBridge> {
    async fn handle(
        &self,
        method: String,
        path: String,
        query_string: String,
        headers: Vec<(String, String)>,
        body: Bytes,
    ) -> Result<AsgiResponse, AsgiError> {
        (**self).handle(method, path, query_string, headers, body).await
    }
}

/// Implement AsgiBridge for Arc<dyn AsgiBridge> to allow dynamic dispatch.
#[async_trait]
impl AsgiBridge for Arc<dyn AsgiBridge> {
    async fn handle(
        &self,
        method: String,
        path: String,
        query_string: String,
        headers: Vec<(String, String)>,
        body: Bytes,
    ) -> Result<AsgiResponse, AsgiError> {
        (**self).handle(method, path, query_string, headers, body).await
    }
}

/// A placeholder bridge used until the Python ASGI app is attached.
pub struct UnattachedBridge;

#[async_trait]
impl AsgiBridge for UnattachedBridge {
    async fn handle(
        &self,
        _method: String,
        _path: String,
        _query_string: String,
        _headers: Vec<(String, String)>,
        _body: Bytes,
    ) -> Result<AsgiResponse, AsgiError> {
        Err(AsgiError::AppNotAttached)
    }
}

/// Server configuration with bounded defaults.
#[derive(Debug, Clone)]
pub struct ServerConfig {
    pub max_body_bytes: usize,
    pub max_concurrency: usize,
    pub shutdown_timeout: Duration,
    pub bind: std::net::SocketAddr,
    // HTTP/2 (M1) - off by default
    pub http2: bool,
    pub tls_cert_path: Option<String>,
    pub tls_key_path: Option<String>,
    // Response cache configuration
    pub cache_ttl_seconds: u64,
    pub cache_max_entries: usize,
    // WebSocket (M2) - off by default
    pub websocket: bool,
}

impl Default for ServerConfig {
    fn default() -> Self {
        Self {
            max_body_bytes: 10 * 1024 * 1024,
            max_concurrency: 256,
            shutdown_timeout: Duration::from_secs(30),
            bind: "127.0.0.1:8000".parse().expect("valid default bind"),
            http2: false,
            tls_cert_path: None,
            tls_key_path: None,
            cache_ttl_seconds: 60,
            cache_max_entries: 1000,
            websocket: false,
        }
    }
}

/// Shared server state.
pub struct ServerState {
    pub bridge: std::sync::Mutex<Option<Arc<dyn AsgiBridge>>>,
    #[cfg(feature = "websocket")]
    pub ws_bridge: std::sync::Mutex<Option<Arc<dyn WebSocketBridge>>>,
    pub semaphore: Arc<tokio::sync::Semaphore>,
    pub in_flight: std::sync::atomic::AtomicU64,
    pub shutdown_tx: tokio::sync::broadcast::Sender<()>,
    pub requests_total: std::sync::atomic::AtomicU64,
    pub bytes_received: std::sync::atomic::AtomicU64,
    pub bytes_sent: std::sync::atomic::AtomicU64,
    pub errors_total: std::sync::atomic::AtomicU64,
    pub started_at: std::time::SystemTime,
    pub route_trie: std::sync::Mutex<RouteTrie>,
    pub response_cache: std::sync::Mutex<ResponseCache>,
}

impl ServerState {
    pub fn new(config: &ServerConfig) -> Self {
        let (shutdown_tx, _) = tokio::sync::broadcast::channel(16);
        Self {
            bridge: std::sync::Mutex::new(None),
            #[cfg(feature = "websocket")]
            ws_bridge: std::sync::Mutex::new(None),
            semaphore: Arc::new(tokio::sync::Semaphore::new(config.max_concurrency)),
            in_flight: std::sync::atomic::AtomicU64::new(0),
            shutdown_tx,
            requests_total: std::sync::atomic::AtomicU64::new(0),
            bytes_received: std::sync::atomic::AtomicU64::new(0),
            bytes_sent: std::sync::atomic::AtomicU64::new(0),
            errors_total: std::sync::atomic::AtomicU64::new(0),
            started_at: std::time::SystemTime::now(),
            route_trie: std::sync::Mutex::new(RouteTrie::new()),
            response_cache: std::sync::Mutex::new(ResponseCache::new(
                config.cache_max_entries,
                config.cache_ttl_seconds,
            )),
        }
    }

    pub fn attach_bridge(&self, bridge: Arc<dyn AsgiBridge>) {
        let mut guard = self.bridge.lock().expect("bridge mutex poisoned");
        *guard = Some(bridge);
    }

    #[cfg(feature = "websocket")]
    pub fn attach_ws_bridge(&self, bridge: Arc<dyn WebSocketBridge>) {
        let mut guard = self.ws_bridge.lock().expect("ws bridge mutex poisoned");
        *guard = Some(bridge);
    }

    fn get_bridge(&self) -> Option<Arc<dyn AsgiBridge>> {
        let guard = self.bridge.lock().ok()?;
        guard.clone()
    }

    #[cfg(feature = "websocket")]
    fn get_ws_bridge(&self) -> Option<Arc<dyn WebSocketBridge>> {
        let guard = self.ws_bridge.lock().ok()?;
        guard.clone()
    }
}

// ---------------------------------------------------------------------------
// PyO3 bindings
// ---------------------------------------------------------------------------

mod pyo3_bindings;

pub use pyo3_bindings::{run, PyServerConfig, PyServerState};
