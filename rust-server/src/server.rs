//! Hyper HTTP/1.1 Server Implementation for django-fusion ASGI server.
//!
//! Implements PL-203 (Hyper HTTP/1.1 Server Implementation),
//! PL-204 (Cancellation, Disconnect & Backpressure), and
//! PL-205 (Bounded Concurrency & Graceful Shutdown).
//!
//! Hyper 1.x API notes:
//! - `hyper::server::conn::http1::Builder` serves connections.
//! - `hyper_util::rt::TokioIo` adapts `tokio::net::TcpStream` to AsyncRead/AsyncWrite.
//! - `http_body_util::{Full, BodyExt}` for body streaming.
//! - `hyper::service::service_fn` builds the request service.

use crate::{AsgiBridge, AsgiError, AsgiResponse, ServerConfig, ServerState};
use bytes::Bytes;
use http_body_util::{BodyExt, Full};
use hyper::server::conn::http1;
use hyper::service::service_fn;
use hyper::{Request, Response, StatusCode, header::UPGRADE};
use hyper_util::rt::TokioIo;
use std::collections::HashMap;
use std::convert::Infallible;
use std::sync::Arc;
use std::sync::atomic::Ordering;
use std::sync::Mutex;
use std::time::{Duration, Instant};
use tokio::net::TcpListener;
use tokio::sync::broadcast;
use tokio::task::JoinSet;
use tracing::{error, info, warn};

// WebSocket (M2) - optional feature
#[cfg(feature = "websocket")]
use {
    futures_util::{SinkExt, StreamExt},
    hyper_tungstenite,
    hyper_tungstenite::tungstenite::Message,
    hyper_tungstenite::tungstenite::protocol::CloseFrame,
};

// ============================================================================
// Route Trie — static path matching for short-circuit routing
// ============================================================================

/// A trie node for matching static path segments.
#[derive(Debug, Default)]
struct TrieNode {
    children: HashMap<String, TrieNode>,
    route_id: Option<String>,
}

/// RouteTrie matches static paths only (no dynamic segments).
/// Dynamic patterns (containing `{`, `}`, `:`, `<`, `>`, `*`) fall through to Django.
#[derive(Debug, Default)]
pub struct RouteTrie {
    root: TrieNode,
}

impl RouteTrie {
    pub fn new() -> Self {
        Self::default()
    }

    /// Insert a static path pattern. Returns false if pattern contains dynamic segments.
    pub fn insert(&mut self, path: &str, route_id: &str) -> bool {
        if Self::has_dynamic_segments(path) {
            return false; // Dynamic patterns not supported in trie
        }
        let segments: Vec<&str> = Self::split_path(path);
        let mut node = &mut self.root;
        for segment in segments {
            node = node.children.entry(segment.to_string()).or_default();
        }
        node.route_id = Some(route_id.to_string());
        true
    }

    /// Lookup a path in the trie. Returns the route_id if exact match found.
    pub fn lookup(&self, path: &str) -> Option<String> {
        let segments: Vec<&str> = Self::split_path(path);
        let mut node = &self.root;
        for segment in segments {
            match node.children.get(segment) {
                Some(child) => node = child,
                None => return None,
            }
        }
        node.route_id.clone()
    }

    /// Split a path into segments, preserving trailing slash as an empty segment.
    /// Root "/" becomes [""] (single empty segment).
    fn split_path(path: &str) -> Vec<&str> {
        let mut segments: Vec<&str> = path.split('/').collect();
        // Absolute paths always start with empty segment from leading '/'
        // Remove the leading empty segment
        if segments.first() == Some(&"") {
            segments.remove(0);
        }
        // If path is just "/", we get [""] after removing leading empty
        // If path ends with "/", we keep the trailing empty segment
        segments
    }

    fn has_dynamic_segments(path: &str) -> bool {
        path.chars().any(|c| matches!(c, '{' | '}' | ':' | '<' | '>' | '*'))
    }
}

// ============================================================================
// Response Cache — bounded short-circuit cache for GET responses
// ============================================================================

/// Cache entry with TTL.
#[derive(Debug, Clone)]
struct CacheEntry {
    data: Vec<u8>,
    expires_at: Instant,
}

/// Statistics for the response cache.
#[derive(Debug, Clone, Default)]
pub struct CacheStats {
    pub entries: usize,
    pub hits: u64,
    pub misses: u64,
    pub evictions: u64,
}

/// Bounded LRU cache with TTL for short-circuit responses.
/// Key format: "METHOD|path|query_hash"
pub struct ResponseCache {
    map: Mutex<HashMap<String, CacheEntry>>,
    access_order: Mutex<Vec<String>>, // MRU at end
    max_entries: usize,
    default_ttl: Duration,
    hits: std::sync::atomic::AtomicU64,
    misses: std::sync::atomic::AtomicU64,
    evictions: std::sync::atomic::AtomicU64,
}

impl ResponseCache {
    pub fn new(max_entries: usize, default_ttl_secs: u64) -> Self {
        Self {
            map: Mutex::new(HashMap::new()),
            access_order: Mutex::new(Vec::new()),
            max_entries,
            default_ttl: Duration::from_secs(default_ttl_secs),
            hits: std::sync::atomic::AtomicU64::new(0),
            misses: std::sync::atomic::AtomicU64::new(0),
            evictions: std::sync::atomic::AtomicU64::new(0),
        }
    }

    /// Get cached response if present and not expired.
    pub fn get(&self, key: &str) -> Option<Vec<u8>> {
        let mut map = self.map.lock().unwrap();
        if let Some(entry) = map.get(key) {
            if Instant::now() < entry.expires_at {
                // Move to MRU
                self.touch_key(key);
                self.hits.fetch_add(1, Ordering::Relaxed);
                return Some(entry.data.clone());
            } else {
                // Expired
                map.remove(key);
                self.remove_from_lru(key);
            }
        }
        self.misses.fetch_add(1, Ordering::Relaxed);
        None
    }

    /// Insert a response into the cache.
    pub fn insert(&self, key: String, data: Vec<u8>, ttl_secs: Option<u64>) {
        let ttl = ttl_secs.map(Duration::from_secs).unwrap_or(self.default_ttl);
        let expires_at = Instant::now() + ttl;

        let mut map = self.map.lock().unwrap();
        let mut order = self.access_order.lock().unwrap();

        // Evict if at capacity and key is new
        if !map.contains_key(&key) && map.len() >= self.max_entries {
            self.evict_lru(&mut map, &mut order);
        }

        map.insert(key.clone(), CacheEntry { data, expires_at });
        order.push(key);
    }

    /// Invalidate entries matching pattern (substring match on key).
    pub fn invalidate(&self, pattern: &str) -> usize {
        let mut map = self.map.lock().unwrap();

        let keys_to_remove: Vec<String> = map
            .keys()
            .filter(|k| k.contains(pattern))
            .cloned()
            .collect();

        for key in &keys_to_remove {
            map.remove(key);
            self.remove_from_lru(key);
        }

        keys_to_remove.len()
    }

    /// Get cache statistics.
    pub fn stats(&self) -> CacheStats {
        let map = self.map.lock().unwrap();
        CacheStats {
            entries: map.len(),
            hits: self.hits.load(Ordering::Relaxed),
            misses: self.misses.load(Ordering::Relaxed),
            evictions: self.evictions.load(Ordering::Relaxed),
        }
    }

    /// Get max entries (for cache recreation).
    pub fn max_entries(&self) -> usize {
        self.max_entries
    }

    /// Get default TTL in seconds (for cache recreation).
    pub fn default_ttl_secs(&self) -> u64 {
        self.default_ttl.as_secs()
    }

    fn touch_key(&self, key: &str) {
        let mut order = self.access_order.lock().unwrap();
        if let Some(pos) = order.iter().position(|k| k == key) {
            let k = order.remove(pos);
            order.push(k);
        }
    }

    fn remove_from_lru(&self, key: &str) {
        let mut order = self.access_order.lock().unwrap();
        if let Some(pos) = order.iter().position(|k| k == key) {
            order.remove(pos);
        }
    }

    fn evict_lru(&self, map: &mut HashMap<String, CacheEntry>, order: &mut Vec<String>) {
        if let Some(lru_key) = order.first().cloned() {
            map.remove(&lru_key);
            order.remove(0);
            self.evictions.fetch_add(1, Ordering::Relaxed);
        }
    }
}

// ============================================================================
// Server Errors
// ============================================================================

/// Server errors.
#[derive(Debug, thiserror::Error)]
pub enum ServerError {
    #[error("bind error: {0}")]
    Bind(#[from] std::io::Error),
    #[error("hyper error: {0}")]
    Hyper(#[from] hyper::Error),
    #[error("bridge error: {0}")]
    Bridge(#[from] crate::AsgiError),
}

/// Outcome of streaming the request body through the limit check.
///
/// PL-004: a client that drops the connection mid-body must be told apart
/// from a request that simply exceeds the configured body limit, so the
/// server can cancel the request instead of treating it as a 413.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BodyReadError {
    /// The request body exceeded `max_body_bytes`.
    TooLarge,
    /// The client closed the connection (or the body stream failed) before
    /// the full body arrived — the request is cancelled, not completed.
    Disconnected,
}

/// HTTP Server using Hyper 1.x with Tokio.
pub struct HttpServer {
    config: ServerConfig,
    listener: TcpListener,
    state: Arc<ServerState>,
}

impl HttpServer {
    /// Create a new HTTP server bound to the configured address.
    pub async fn new(config: ServerConfig, state: Arc<ServerState>) -> Result<Self, ServerError> {
        let listener = TcpListener::bind(config.bind).await?;
        if config.http2 {
            #[cfg(feature = "http2")]
            {
                info!("HTTP/2 server listening on {} (TLS)", config.bind);
            }
            #[cfg(not(feature = "http2"))]
            {
                warn!("http2=true but 'http2' Cargo feature not enabled; falling back to HTTP/1.1");
            }
        } else {
            info!("HTTP/1.1 server listening on {}", config.bind);
        }
        Ok(Self { config, listener, state })
    }

    /// Serve HTTP/1.1 connections until a shutdown signal is received.
    ///
    /// PL-005: stops on a programmatic shutdown (`ServerState::shutdown`) or an
    /// OS signal (`SIGTERM`/`SIGINT` on Unix, Ctrl+C elsewhere). It then stops
    /// accepting, drains in-flight connections (bounded by
    /// `config.shutdown_timeout`), and force-closes any stragglers.
    pub async fn serve(self) -> Result<(), ServerError> {
        let state = Arc::clone(&self.state);
        let config = self.config.clone();
        let listener = self.listener;

        let mut join_set: JoinSet<()> = JoinSet::new();
        let mut shutdown_rx = state.shutdown_tx.subscribe();

        // OS shutdown-signal watcher: reports SIGTERM/SIGINT (Unix) or Ctrl+C
        // (elsewhere) on a channel so the accept loop can select on it.
        let (os_tx, mut os_rx) = tokio::sync::mpsc::channel::<()>(1);
        let os_watcher = tokio::spawn(async move {
            wait_for_os_signal().await;
            let _ = os_tx.send(()).await;
        });

        loop {
            tokio::select! {
                biased;
                _ = shutdown_rx.recv() => {
                    info!("Programmatic shutdown received");
                    break;
                }
                _ = os_rx.recv() => {
                    info!("OS shutdown signal received; draining in-flight connections");
                    let _ = state.shutdown_tx.send(());
                    break;
                }
                result = listener.accept() => {
                    match result {
                        Ok((stream, _addr)) => {
                            let state = Arc::clone(&state);
                            let config = config.clone();
                            let conn_shutdown_rx = state.shutdown_tx.subscribe();
                            join_set.spawn(async move {
                                if let Err(e) =
                                    serve_connection(stream, state, config, conn_shutdown_rx).await
                                {
                                    error!("connection error: {e}");
                                }
                            });
                        }
                        Err(e) => {
                            error!("accept error: {e}");
                        }
                    }
                }
            }
        }

        info!("Server accept loop exited");

        os_watcher.abort();

        let drain = async {
            while join_set.join_next().await.is_some() {}
        };
        match tokio::time::timeout(config.shutdown_timeout, drain).await {
            Ok(_) => info!("All connections drained gracefully"),
            Err(_) => {
                warn!(
                    "Drain timed out after {:?}; force-closing remaining connections",
                    config.shutdown_timeout
                );
                join_set.shutdown().await;
            }
        }

        info!("Server stopped gracefully");
        Ok(())
    }
}

/// Wait for an OS shutdown signal: `SIGTERM` or `SIGINT` on Unix, Ctrl+C
/// elsewhere. Resolves once when any of them is first received.
async fn wait_for_os_signal() {
    #[cfg(unix)]
    {
        use tokio::signal::unix::{signal, SignalKind};
        let mut sigterm =
            signal(SignalKind::terminate()).expect("failed to register SIGTERM handler");
        let mut sigint =
            signal(SignalKind::interrupt()).expect("failed to register SIGINT handler");
        tokio::select! {
            _ = sigterm.recv() => { tracing::debug!("SIGTERM received"); }
            _ = sigint.recv() => { tracing::debug!("SIGINT received"); }
        }
    }
    #[cfg(not(unix))]
    {
        let _ = tokio::signal::ctrl_c().await;
    }
}

/// Serve a single TCP connection over HTTP/1.1.
///
/// PL-005: bounds concurrent in-flight requests with the shared
/// `state.semaphore` and answers 503 when it is saturated. `shutdown_rx`
/// triggers a graceful stop — the current request finishes, keep-alive is
/// disabled, and the connection closes.
async fn serve_connection(
    stream: tokio::net::TcpStream,
    state: Arc<ServerState>,
    config: ServerConfig,
    mut shutdown_rx: broadcast::Receiver<()>,
) -> Result<(), ServerError> {
    state.in_flight.fetch_add(1, Ordering::Relaxed);

    let io = TokioIo::new(stream);
    let conn_state = Arc::clone(&state);
    let conn = http1::Builder::new()
        .keep_alive(true)
        .serve_connection(
            io,
            service_fn(move |req: Request<hyper::body::Incoming>| {
                let state = Arc::clone(&conn_state);
                let config = config.clone();
                async move {
                    let _permit = match state.semaphore.clone().try_acquire_owned() {
                        Ok(p) => p,
                        Err(_) => {
                            tracing::debug!("concurrency limit reached; returning 503");
                            return Ok::<_, Infallible>(service_unavailable());
                        }
                    };
                    let response = process_request(req, &state, &config).await;
                    Ok::<_, Infallible>(response)
                }
            }),
        )
        .with_upgrades();
    tokio::pin!(conn);

    let result = tokio::select! {
        res = conn.as_mut() => res,
        _ = shutdown_rx.recv() => {
            tracing::debug!("graceful shutdown: disabling keep-alive");
            conn.as_mut().graceful_shutdown();
            conn.as_mut().await
        }
    };

    state.in_flight.fetch_sub(1, Ordering::Relaxed);
    result.map_err(ServerError::Hyper)
}

/// Process a single HTTP request through the ASGI bridge, with optional
/// route trie short-circuit and response cache.
async fn process_request(
    req: Request<hyper::body::Incoming>,
    state: &Arc<ServerState>,
    config: &ServerConfig,
) -> Response<Full<Bytes>> {
    let method = req.method().as_str().to_string();
    let path = req.uri().path().to_string();
    let query_string = req.uri().query().unwrap_or("").to_string();
    let headers: Vec<(String, String)> = req
        .headers()
        .iter()
        .map(|(k, v)| (k.as_str().to_string(), v.to_str().unwrap_or("").to_string()))
        .collect();

    // Check for WebSocket upgrade request (M2)
    #[cfg(feature = "websocket")]
    {
        if config.websocket
            && method == "GET"
            && hyper_tungstenite::is_upgrade_request(&req)
        {
            return handle_websocket_upgrade(req, state, config, path, query_string, headers).await;
        }
    }

    let body_len = req
        .headers()
        .get("content-length")
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.parse::<u64>().ok())
        .unwrap_or(0);

    // Enforce body limit while reading (streaming-safe).
    // PL-004: a dropped connection cancels the request (400) rather than being
    // misreported as an oversized body (413).
    let body_bytes = match read_body_limited(req.into_body(), config.max_body_bytes).await {
        Ok(b) => b,
        Err(BodyReadError::TooLarge) => return payload_too_large(),
        Err(BodyReadError::Disconnected) => {
            tracing::debug!("client disconnected mid-body; request cancelled");
            return client_disconnected();
        }
    };

    state
        .requests_total
        .fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    state
        .bytes_received
        .fetch_add(body_len, std::sync::atomic::Ordering::Relaxed);

    // Short-circuit: check route trie for static path match
    let route_id = {
        let trie = state.route_trie.lock().unwrap();
        trie.lookup(&path)
    };
    
    if let Some(route_id) = route_id {
        // Only cache GET requests
        if method == "GET" {
            let cache_key = format!("{}|{}|{}", method, path, hash_query(&query_string));
            
            // Check cache
            let cached_body = {
                let cache = state.response_cache.lock().unwrap();
                cache.get(&cache_key)
            };
            
            if let Some(cached_body) = cached_body {
                let mut builder = Response::builder().status(StatusCode::OK);
                builder = builder.header("X-Served-By", "rust");
                builder = builder.header("X-Cache", "HIT");
                builder = builder.header("X-Route-ID", route_id);
                let body = Full::new(Bytes::from(cached_body));
                return builder.body(body).unwrap_or_else(|_| service_unavailable());
            }

            // Cache miss: call Django bridge, then cache response
            let Some(bridge) = state.get_bridge() else {
                return service_unavailable();
            };
            let response = match bridge.handle(method.clone(), path.clone(), query_string, headers, Bytes::from(body_bytes)).await {
                Ok(asgi) => {
                    let body_len_out = asgi.body_chunks.iter().map(|c| c.len()).sum::<usize>() as u64;
                    state
                        .bytes_sent
                        .fetch_add(body_len_out, std::sync::atomic::Ordering::Relaxed);
                    let body_bytes_vec = asgi.body_chunks.concat();
                    
                    // Cache the response
                    {
                        let mut cache = state.response_cache.lock().unwrap();
                        cache.insert(cache_key, body_bytes_vec.clone(), None);
                    }
                    
                    let mut builder = Response::builder().status(asgi.status);
                    builder = builder.header("X-Served-By", "rust");
                    builder = builder.header("X-Cache", "MISS");
                    builder = builder.header("X-Route-ID", route_id);
                    for (k, v) in asgi.headers {
                        builder = builder.header(k, v);
                    }
                    let body = Full::new(Bytes::from(body_bytes_vec));
                    builder.body(body).unwrap_or_else(|_| service_unavailable())
                }
                Err(AsgiError::AppNotAttached) => service_unavailable(),
                Err(AsgiError::ClientDisconnected) => client_disconnected(),
                Err(AsgiError::AppError(msg)) => {
                    state
                        .errors_total
                        .fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    let mut res = Response::new(Full::new(Bytes::from(format!("ASGI app error: {msg}"))));
                    *res.status_mut() = StatusCode::INTERNAL_SERVER_ERROR;
                    res
                }
            };
            return response;
        }
    }

    // No trie match or non-GET: normal Django bridge path
    let Some(bridge) = state.get_bridge() else {
        return service_unavailable();
    };
    let response = match bridge.handle(method, path, query_string, headers, Bytes::from(body_bytes)).await {
        Ok(asgi) => {
            let body_len_out = asgi.body_chunks.iter().map(|c| c.len()).sum::<usize>() as u64;
            state
                .bytes_sent
                .fetch_add(body_len_out, std::sync::atomic::Ordering::Relaxed);
            let mut builder = Response::builder().status(asgi.status);
            builder = builder.header("X-Served-By", "django");
            for (k, v) in asgi.headers {
                builder = builder.header(k, v);
            }
            let body = Full::new(Bytes::from(asgi.body_chunks.concat()));
            builder.body(body).unwrap_or_else(|_| service_unavailable())
        }
        Err(AsgiError::AppNotAttached) => service_unavailable(),
        Err(AsgiError::ClientDisconnected) => client_disconnected(),
        Err(AsgiError::AppError(msg)) => {
            state
                .errors_total
                .fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            let mut res = Response::new(Full::new(Bytes::from(format!("ASGI app error: {msg}"))));
            *res.status_mut() = StatusCode::INTERNAL_SERVER_ERROR;
            res
        }
    };

    response
}

/// Simple hash for query string to use in cache key.
fn hash_query(query: &str) -> u64 {
    use std::collections::hash_map::DefaultHasher;
    use std::hash::{Hash, Hasher};
    let mut hasher = DefaultHasher::new();
    query.hash(&mut hasher);
    hasher.finish()
}

/// Handle WebSocket upgrade request (M2).
#[cfg(feature = "websocket")]
async fn handle_websocket_upgrade(
    mut req: Request<hyper::body::Incoming>,
    state: &Arc<ServerState>,
    config: &ServerConfig,
    path: String,
    query_string: String,
    headers: Vec<(String, String)>,
) -> Response<Full<Bytes>> {
    use crate::{WebSocketBridge, WebSocketEvent, WebSocketResponse};
    use hyper_tungstenite::upgrade;
    use hyper::{StatusCode, Version};
    use hyper::header::{CONNECTION, UPGRADE, SEC_WEBSOCKET_ACCEPT, SEC_WEBSOCKET_KEY, SEC_WEBSOCKET_VERSION};
    use base64::{Engine as _, engine::general_purpose};
    use sha1::{Digest, Sha1};

    // Validate WebSocket version
    let ws_version = req.headers().get(SEC_WEBSOCKET_VERSION).and_then(|v| v.to_str().ok());
    if ws_version != Some("13") {
        let mut res = Response::new(Full::new(Bytes::from("WebSocket version 13 required")));
        *res.status_mut() = StatusCode::BAD_REQUEST;
        return res;
    }

    // Get WebSocket key for handshake
    let ws_key = match req.headers().get(SEC_WEBSOCKET_KEY).and_then(|v| v.to_str().ok()) {
        Some(key) => key,
        None => {
            let mut res = Response::new(Full::new(Bytes::from("Sec-WebSocket-Key required")));
            *res.status_mut() = StatusCode::BAD_REQUEST;
            return res;
        }
    };

    // Compute accept key for fallback
    let accept_key = {
        let mut hasher = Sha1::new();
        hasher.update(ws_key.as_bytes());
        hasher.update(b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11");
        let result = hasher.finalize();
        general_purpose::STANDARD.encode(result)
    };

    // Use hyper-tungstenite's upgrade function to handle the handshake properly
    // This returns (response, websocket_future)
    let (mut response, ws_future) = match upgrade(&mut req, None) {
        Ok((resp, fut)) => (resp, fut),
        Err(e) => {
            tracing::error!("WebSocket upgrade failed: {}", e);
            let mut res = Response::new(Full::new(Bytes::from("WebSocket upgrade failed")));
            *res.status_mut() = StatusCode::INTERNAL_SERVER_ERROR;
            return res;
        }
    };

    // Spawn WebSocket handler task
    let state = Arc::clone(state);
    tokio::spawn(async move {
        match ws_future.await {
            Ok(ws_stream) => {
                if let Err(e) = handle_websocket_connection_from_stream(ws_stream, state, path, query_string, headers).await {
                    tracing::error!("WebSocket connection error: {}", e);
                }
            }
            Err(e) => {
                tracing::error!("WebSocket handshake failed: {}", e);
            }
        }
    });

    // Ensure response has correct headers
    *response.status_mut() = StatusCode::SWITCHING_PROTOCOLS;
    *response.version_mut() = Version::HTTP_11;
    // hyper-tungstenite should set these, but ensure they're present
    if !response.headers().contains_key(CONNECTION) {
        response.headers_mut().insert(CONNECTION, "upgrade".parse().unwrap());
    }
    if !response.headers().contains_key(UPGRADE) {
        response.headers_mut().insert(UPGRADE, "websocket".parse().unwrap());
    }
    if !response.headers().contains_key(SEC_WEBSOCKET_ACCEPT) {
        response.headers_mut().insert(SEC_WEBSOCKET_ACCEPT, accept_key.parse().unwrap());
    }

    eprintln!("DEBUG: Sending 101 response");
    response
}

/// Handle WebSocket connection from hyper-tungstenite stream (M2).
#[cfg(feature = "websocket")]
async fn handle_websocket_connection_from_stream(
    ws_stream: hyper_tungstenite::WebSocketStream<hyper_util::rt::TokioIo<hyper::upgrade::Upgraded>>,
    state: Arc<ServerState>,
    path: String,
    query_string: String,
    headers: Vec<(String, String)>,
) -> Result<(), Box<dyn std::error::Error + Send + Sync>> {
    use crate::{WebSocketBridge, WebSocketEvent, WebSocketResponse};
    use hyper_tungstenite::tungstenite::Message;
    use futures_util::{SinkExt, StreamExt};
    use hyper_tungstenite::tungstenite::protocol::CloseFrame;
    use bytes::Bytes;

    let (mut ws_sender, mut ws_receiver) = ws_stream.split();

    // Get WebSocket bridge
    let Some(ws_bridge) = state.get_ws_bridge() else {
        return Err("WebSocket bridge not attached".into());
    };

    // Send connect event
    let connect_event = WebSocketEvent::Connect {
        path: path.clone(),
        query_string: query_string.clone(),
        headers: headers.clone(),
    };

    let connect_response = ws_bridge.handle(connect_event).await?;

    // Send any initial response from connect
    if let Some(text) = connect_response.text {
        ws_sender.send(Message::Text(text.into())).await?;
    }
    if let Some(bytes) = connect_response.bytes {
        ws_sender.send(Message::Binary(Bytes::from(bytes))).await?;
    }
    if connect_response.close {
        if let Some(code) = connect_response.close_code {
            ws_sender.send(Message::Close(Some(CloseFrame {
                code: code.into(),
                reason: "".into(),
            }))).await?;
        }
        return Ok(());
    }

    // Main WebSocket loop
    loop {
        tokio::select! {
            msg = ws_receiver.next() => {
                match msg {
                    Some(Ok(Message::Text(text))) => {
                        let event = WebSocketEvent::Receive {
                            text: Some(text.to_string()),
                            bytes: None,
                        };
                        let response = ws_bridge.handle(event).await?;
                        if let Some(text) = response.text {
                            ws_sender.send(Message::Text(text.into())).await?;
                        }
                        if let Some(bytes) = response.bytes {
                            ws_sender.send(Message::Binary(Bytes::from(bytes))).await?;
                        }
                        if response.close {
                            if let Some(code) = response.close_code {
                                ws_sender.send(Message::Close(Some(CloseFrame {
                                    code: code.into(),
                                    reason: "".into(),
                                }))).await?;
                            }
                            break;
                        }
                    }
                    Some(Ok(Message::Binary(bytes))) => {
                        let event = WebSocketEvent::Receive {
                            text: None,
                            bytes: Some(bytes.to_vec()),
                        };
                        let response = ws_bridge.handle(event).await?;
                        if let Some(text) = response.text {
                            ws_sender.send(Message::Text(text.into())).await?;
                        }
                        if let Some(bytes) = response.bytes {
                            ws_sender.send(Message::Binary(Bytes::from(bytes))).await?;
                        }
                        if response.close {
                            if let Some(code) = response.close_code {
                                ws_sender.send(Message::Close(Some(CloseFrame {
                                    code: code.into(),
                                    reason: "".into(),
                                }))).await?;
                            }
                            break;
                        }
                    }
                    Some(Ok(Message::Ping(data))) => {
                        ws_sender.send(Message::Pong(data)).await?;
                    }
                    Some(Ok(Message::Pong(_))) => {
                        // Ignore pong
                    }
                    Some(Ok(Message::Close(frame))) => {
                        let code = frame.map(|f| f.code.into()).unwrap_or(1000);
                        let event = WebSocketEvent::Disconnect { code };
                        let _ = ws_bridge.handle(event).await;
                        break;
                    }
                    Some(Err(e)) => {
                        tracing::error!("WebSocket error: {}", e);
                        let event = WebSocketEvent::Disconnect { code: 1011 };
                        let _ = ws_bridge.handle(event).await;
                        break;
                    }
                    None => {
                        // Stream ended
                        let event = WebSocketEvent::Disconnect { code: 1000 };
                        let _ = ws_bridge.handle(event).await;
                        break;
                    }
                    Some(Ok(_)) => {
                        // Ignore other message types (Frame, etc.)
                    }
                }
            }
        }
    }

    Ok(())
}

/// Read the full request body, rejecting anything over `limit` bytes.
///
/// PL-004: streams frames and enforces the limit incrementally (backpressure —
/// the body is never buffered past `limit`). A frame error means the client
/// dropped the connection, surfaced as [`BodyReadError::Disconnected`] so the
/// caller can cancel the request rather than reporting 413.
async fn read_body_limited<B>(
    mut body: B,
    limit: usize,
) -> Result<Vec<u8>, BodyReadError>
where
    B: http_body::Body<Data = Bytes> + Unpin,
{
    let mut out: Vec<u8> = Vec::new();
    while let Some(frame_result) = body.frame().await {
        let frame = frame_result.map_err(|_| BodyReadError::Disconnected)?;
        if let Ok(data) = frame.into_data() {
            out.extend_from_slice(&data);
            if out.len() > limit {
                return Err(BodyReadError::TooLarge);
            }
        }
    }
    Ok(out)
}

pub fn service_unavailable() -> Response<Full<Bytes>> {
    let mut res = Response::new(Full::new(Bytes::from("service unavailable")));
    *res.status_mut() = StatusCode::SERVICE_UNAVAILABLE;
    res
}

pub fn payload_too_large() -> Response<Full<Bytes>> {
    let mut res = Response::new(Full::new(Bytes::from("payload too large")));
    *res.status_mut() = StatusCode::PAYLOAD_TOO_LARGE;
    res
}

pub fn client_disconnected() -> Response<Full<Bytes>> {
    let mut res = Response::new(Full::new(Bytes::from("client disconnected")));
    *res.status_mut() = StatusCode::BAD_REQUEST;
    res
}

/// Entry point used by both the standalone binary and the PyO3 `run` binding.
pub async fn run_inner(config: ServerConfig, state: Arc<ServerState>) -> std::io::Result<()> {
    let server = match HttpServer::new(config, state).await {
        Ok(s) => s,
        Err(e) => return Err(std::io::Error::new(std::io::ErrorKind::Other, e)),
    };
    match server.serve().await {
        Ok(()) => Ok(()),
        Err(e) => Err(std::io::Error::new(std::io::ErrorKind::Other, e)),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{ServerConfig, ServerState, UnattachedBridge};
    use bytes::Bytes;
    use std::sync::Arc;

    #[tokio::test]
    async fn test_server_creation() {
        let config = ServerConfig::default();
        let state = Arc::new(ServerState::new(&config));
        let _bridge = Arc::new(UnattachedBridge) as Arc<dyn AsgiBridge>;
        let server = HttpServer::new(config, state).await;
        assert!(server.is_ok());
    }

    #[tokio::test]
    async fn test_read_body_limited() {
        let body = Full::new(Bytes::from("hello world"));
        let result = read_body_limited(body, 20).await;
        assert!(result.is_ok());
        assert_eq!(result.unwrap(), b"hello world");

        let body = Full::new(Bytes::from("hello world"));
        let result = read_body_limited(body, 5).await;
        assert_eq!(result, Err(BodyReadError::TooLarge));
    }

    struct DisconnectBody;

    impl http_body::Body for DisconnectBody {
        type Data = Bytes;
        type Error = std::io::Error;

        fn poll_frame(
            self: std::pin::Pin<&mut Self>,
            _cx: &mut std::task::Context<'_>,
        ) -> std::task::Poll<Option<Result<http_body::Frame<Bytes>, std::io::Error>>> {
            std::task::Poll::Ready(Some(Err(std::io::Error::new(
                std::io::ErrorKind::ConnectionReset,
                "client disconnected",
            ))))
        }
    }

    #[tokio::test]
    async fn test_read_body_limited_disconnect() {
        let result = read_body_limited(DisconnectBody, 100).await;
        assert_eq!(result, Err(BodyReadError::Disconnected));
    }

    // ============================================================================
    // RouteTrie Tests
    // ============================================================================

    #[tokio::test]
    async fn test_route_trie_insert_lookup() {
        let mut trie = RouteTrie::new();
        assert!(trie.insert("/healthz", "health"));
        assert!(trie.insert("/status", "status"));
        assert!(trie.insert("/api/v1/ping", "api_ping"));
        
        assert_eq!(trie.lookup("/healthz"), Some("health".into()));
        assert_eq!(trie.lookup("/status"), Some("status".into()));
        assert_eq!(trie.lookup("/api/v1/ping"), Some("api_ping".into()));
    }

    #[tokio::test]
    async fn test_route_trie_miss() {
        let mut trie = RouteTrie::new();
        trie.insert("/healthz", "health");
        
        assert_eq!(trie.lookup("/healthz/"), None); // trailing slash
        assert_eq!(trie.lookup("/unknown"), None);
        assert_eq!(trie.lookup("/health"), None); // prefix
        assert_eq!(trie.lookup(""), None);
    }

    #[tokio::test]
    async fn test_route_trie_dynamic_fallthrough() {
        let mut trie = RouteTrie::new();
        // Dynamic patterns return false on insert
        assert!(!trie.insert("/users/{id}", "users_detail"));
        assert!(!trie.insert("/api/:version", "api_version"));
        assert!(!trie.insert("/foo*bar", "wildcard"));
        
        // Lookup returns None for dynamic patterns
        assert_eq!(trie.lookup("/users/123"), None);
        assert_eq!(trie.lookup("/api/v1"), None);
    }

    #[tokio::test]
    async fn test_route_trie_case_sensitive() {
        let mut trie = RouteTrie::new();
        trie.insert("/Healthz", "health");
        
        assert_eq!(trie.lookup("/Healthz"), Some("health".into()));
        assert_eq!(trie.lookup("/healthz"), None); // different case
    }

    #[tokio::test]
    async fn test_route_trie_empty() {
        let trie = RouteTrie::new();
        assert_eq!(trie.lookup("/anything"), None);
    }

    #[tokio::test]
    async fn test_route_trie_overlapping_prefixes() {
        let mut trie = RouteTrie::new();
        trie.insert("/api", "api_root");
        trie.insert("/api/v1", "api_v1");
        trie.insert("/api/v1/users", "api_users");
        
        assert_eq!(trie.lookup("/api"), Some("api_root".into()));
        assert_eq!(trie.lookup("/api/v1"), Some("api_v1".into()));
        assert_eq!(trie.lookup("/api/v1/users"), Some("api_users".into()));
        assert_eq!(trie.lookup("/api/v2"), None);
    }

    // ============================================================================
    // ResponseCache Tests
    // ============================================================================

    #[tokio::test]
    async fn test_cache_hit_miss() {
        let cache = ResponseCache::new(100, 60);
        cache.insert("GET|/healthz|".into(), b"OK".to_vec(), None);
        assert_eq!(cache.get("GET|/healthz|"), Some(b"OK".to_vec()));
        assert_eq!(cache.get("GET|/missing|"), None);
    }

    #[tokio::test]
    async fn test_cache_ttl_expiry() {
        let cache = ResponseCache::new(100, 1); // 1 second TTL
        cache.insert("GET|/healthz|".into(), b"OK".to_vec(), None);
        assert_eq!(cache.get("GET|/healthz|"), Some(b"OK".to_vec()));
        std::thread::sleep(std::time::Duration::from_secs(2));
        assert_eq!(cache.get("GET|/healthz|"), None); // expired
    }

    #[tokio::test]
    async fn test_cache_invalidation() {
        let cache = ResponseCache::new(100, 60);
        cache.insert("GET|/healthz|".into(), b"OK".to_vec(), None);
        cache.insert("GET|/status|".into(), b"OK".to_vec(), None);
        assert_eq!(cache.invalidate("/healthz"), 1);
        assert_eq!(cache.get("GET|/healthz|"), None);
        assert_eq!(cache.get("GET|/status|"), Some(b"OK".to_vec()));
    }

    #[tokio::test]
    async fn test_cache_lru_eviction() {
        let cache = ResponseCache::new(2, 60); // max 2 entries
        cache.insert("GET|/a|".into(), b"A".to_vec(), None);
        cache.insert("GET|/b|".into(), b"B".to_vec(), None);
        cache.insert("GET|/c|".into(), b"C".to_vec(), None); // evicts /a
        assert_eq!(cache.get("GET|/a|"), None);
        assert_eq!(cache.get("GET|/b|"), Some(b"B".to_vec()));
        assert_eq!(cache.get("GET|/c|"), Some(b"C".to_vec()));
    }

    #[tokio::test]
    async fn test_cache_stats() {
        let cache = ResponseCache::new(100, 60);
        cache.insert("GET|/a|".into(), b"A".to_vec(), None);
        cache.get("GET|/a|"); // hit
        cache.get("GET|/missing|"); // miss
        let stats = cache.stats();
        assert_eq!(stats.entries, 1);
        assert_eq!(stats.hits, 1);
        assert_eq!(stats.misses, 1);
    }
}