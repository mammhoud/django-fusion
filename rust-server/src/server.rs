//! Hyper HTTP/1.1 Server Implementation for django-fusion ASGI server.
//!
//! Implements PL-203 (Hyper HTTP/1.1 Server Implementation),
//! PL-204 (Cancellation, Disconnect & Backpressure), and
//! PL-205 (Bounded Concurrency & Graceful Shutdown).
//!
//! Hyper 1.x API notes:
//! - `hyper::server::conn::http1::Builder` serves connections.
//! - `tokio_util::compat::TokioIo` adapts `tokio::net::TcpStream` to AsyncRead/AsyncWrite.
//! - `http_body_util::{Full, BodyExt}` for body streaming.
//! - `hyper::service::service_fn` builds the request service.

use crate::{AsgiBridge, AsgiError, ServerConfig, ServerState};
use bytes::Bytes;
use http_body_util::{BodyExt, Full};
use hyper::server::conn::http1;
use hyper::service::service_fn;
use hyper::{Request, Response, StatusCode};
use hyper_util::rt::TokioIo;
use std::convert::Infallible;
use std::sync::Arc;
use std::sync::atomic::Ordering;
use tokio::net::TcpListener;
use tokio::sync::broadcast;
use tokio::task::JoinSet;
use tracing::{error, info, warn};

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
        info!("HTTP/1.1 server listening on {}", config.bind);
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
                    // Notify the connection tasks to finish their current
                    // request and close (hyper graceful shutdown).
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

        // The accept loop is done; stop watching for OS signals.
        os_watcher.abort();

        // Graceful drain: wait for in-flight connections to finish, bounded by
        // `config.shutdown_timeout`. Force-close anything still open past it.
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
                    // Bounded concurrency: reject with 503 when the semaphore
                    // is saturated instead of queueing without limit.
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
        );
    tokio::pin!(conn);

    let result = tokio::select! {
        res = conn.as_mut() => res,
        // Shutdown signalled: let the current request finish, then close.
        _ = shutdown_rx.recv() => {
            tracing::debug!("graceful shutdown: disabling keep-alive");
            conn.as_mut().graceful_shutdown();
            conn.as_mut().await
        }
    };

    state.in_flight.fetch_sub(1, Ordering::Relaxed);
    result.map_err(ServerError::Hyper)
}

/// Process a single HTTP request through the ASGI bridge.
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

    let bridge = state.get_bridge();

    let response = match bridge.handle(method, path, query_string, headers, Bytes::from(body_bytes)).await {
        Ok(asgi) => {
            let body_len_out = asgi.body_chunks.iter().map(|c| c.len()).sum::<usize>() as u64;
            state
                .bytes_sent
                .fetch_add(body_len_out, std::sync::atomic::Ordering::Relaxed);
            let mut builder = Response::builder().status(asgi.status);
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
        // Just verify the server object can be constructed.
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

    /// A body whose stream fails immediately, simulating a client that drops
    /// the connection mid-upload (PL-004).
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
        // A dropped connection is surfaced as Disconnected, not TooLarge.
        let result = read_body_limited(DisconnectBody, 100).await;
        assert_eq!(result, Err(BodyReadError::Disconnected));
    }
}
