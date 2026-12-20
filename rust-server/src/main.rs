//! Entry point for the optional Rust Hyper/Tokio ASGI server.
//!
//! The Python launcher in `django_fusion/core/asgi_server.py` is the
//! supported way to start this server; this binary exists for standalone
//! conformance runs and diagnostics.

use django_fusion_rust_server::{run_inner, ServerConfig, ServerState};
use std::sync::Arc;

#[tokio::main]
async fn main() -> std::io::Result<()> {
    let config = ServerConfig::default();
    let state = Arc::new(ServerState::new(&config));
    eprintln!(
        "django-fusion ASGI server starting on {} (max_body={}, max_concurrency={})",
        config.bind, config.max_body_bytes, config.max_concurrency
    );
    run_inner(config, state).await
}
